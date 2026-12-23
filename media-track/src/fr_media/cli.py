"""Typer CLI entry point (`fr-pipe`) for the French Media Immersion Companion Track."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path
from typing import Literal, Optional

import typer
from rich.console import Console
from rich.table import Table

from fr_media.config import load_config
from fr_media.db import LedgerDB
from fr_media.pos_map import FrenchLemmatizer, LexiqueIndex, extract_tutoring_sentences
from fr_media.stage1_asr import (
    extract_audio_and_embedded_srt,
    run_colab_batch,
    run_mlx_local,
)
from fr_media.stage2_diff import apply_diff, prepare_diff
from fr_media.stage3_filter import apply_filter, prepare_filter
from fr_media.stage4_guide import apply_guide, prepare_guide, run_curation
from fr_media.stage5_media import build_chunk_media
from fr_media.stage5_reader import build_scene_reader, serve_episode_reader
from fr_media.stage6_anki import (
    AnkiConnectClient,
    AnkiConnectError,
    export_chunk_ankiconnect,
    export_chunk_apkg,
    sync_known_from_anki,
)

app = typer.Typer(
    name="fr-pipe",
    help="Local-first French TV/Movie Immersion Companion Pipeline.",
    no_args_is_help=True,
)
console = Console()


@app.command()
def init(
    from_tutoring: bool = typer.Option(
        True,
        "--from-tutoring/--no-from-tutoring",
        help="Seed SQLite ledger from sessions/class-*/anki/*.tsv in french-learning.",
    ),
    tutoring_status: Literal["learning", "known"] = typer.Option(
        "learning",
        "--tutoring-status",
        help="Initial ledger status for Class 1/2 tutoring lemmas ('learning' until mature in Anki, or 'known').",
    ),
    seed_top_n: int = typer.Option(
        0,
        "--seed-top-n",
        help="Optionally seed top-N highest-frequency Lexique 3.83 lemmas as known.",
    ),
) -> None:
    """Verify local tools/models, build Lexique 3.83 cache, initialize SQLite, and seed lemmas."""
    cfg = load_config()
    cfg.data_dir.mkdir(parents=True, exist_ok=True)
    cfg.episodes_dir.mkdir(parents=True, exist_ok=True)

    checks = Table(title="Environment & Tool Verification")
    checks.add_column("Component")
    checks.add_column("Status")
    checks.add_column("Details")

    checks.add_row("Python", "[green]OK[/green]", sys.version.split()[0])
    for tool in ("ffmpeg", "ffprobe", "ffsubsync", "colab"):
        found = shutil.which(tool)
        checks.add_row(tool, "[green]OK[/green]" if found else "[yellow]MISSING[/yellow]", found or "not on PATH")

    try:
        import mlx_whisper  # noqa: F401

        checks.add_row("mlx-whisper", "[green]OK[/green]", "Apple Silicon MLX ready")
    except ImportError:
        checks.add_row("mlx-whisper", "[yellow]MISSING[/yellow]", "Run `uv sync --extra mlx`")

    try:
        import edge_tts

        checks.add_row("edge-tts", "[green]OK[/green]", getattr(edge_tts, "__version__", "installed"))
    except ImportError:
        checks.add_row("edge-tts", "[red]MISSING[/red]", "Install edge-tts>=7.4.2")

    anki_ok = AnkiConnectClient(cfg.anki.ankiconnect_url).is_reachable()
    checks.add_row(
        "AnkiConnect",
        "[green]ONLINE[/green]" if anki_ok else "[yellow]OFFLINE[/yellow]",
        cfg.anki.ankiconnect_url if anki_ok else "Open Anki Desktop for live sync (--apkg works anytime)",
    )

    lex = LexiqueIndex(cfg.data_dir / "lexique383.tsv")
    checks.add_row("Lexique 3.83", "[green]OK[/green]", f"{len(lex._rows_sorted):,} lemma entries cached")

    lemmatizer = FrenchLemmatizer(cfg.nlp.spacy_model)
    spacy_ok = False
    try:
        lemmatizer._ensure_loaded()
        spacy_ok = True
        checks.add_row(cfg.nlp.spacy_model, "[green]OK[/green]", "loaded")
    except Exception as exc:
        checks.add_row(cfg.nlp.spacy_model, "[red]MISSING[/red]", str(exc).splitlines()[0])

    console.print(checks)

    db = LedgerDB(cfg.db_path)
    if from_tutoring and spacy_ok:
        sentences = extract_tutoring_sentences(cfg)
        if sentences:
            tok_lists = lemmatizer.lemmatize_batch(sentences)
            pairs = [(t.lemma, t.pos) for toks in tok_lists for t in toks]
            added = db.bulk_upsert_lemmas(pairs, status=tutoring_status, source="tutoring_class")
            console.print(
                f"[green]Seeded {added} unique lemma(s) from {len(sentences)} tutoring sentences "
                f"(status='{tutoring_status}').[/green]"
            )

    if seed_top_n > 0:
        top_pairs = lex.top_lemmas(seed_top_n)
        added = db.bulk_upsert_lemmas(top_pairs, status="known", source="seed_freq")
        console.print(f"[green]Seeded {added} top-frequency Lexique 3.83 lemma(s) as 'known'.[/green]")

    stats = db.lemma_stats()
    console.print(
        f"[bold]SQLite Ledger ({cfg.db_path.name}):[/bold] "
        f"known={stats['known']}, learning={stats['learning']}, ignored={stats['ignored']}"
    )


@app.command("sync-known")
def sync_known() -> None:
    """Harvest mature cards (21+ days) from French::MediaImmersion & French Tutoring::* into SQLite."""
    cfg = load_config()
    try:
        res = sync_known_from_anki(cfg)
    except AnkiConnectError as exc:
        console.print(f"[yellow]{exc}[/yellow]")
        raise typer.Exit(code=1)
    console.print(
        f"[green]Anki maturity sync complete:[/green] "
        f"MediaImmersion +{res['media_promoted']}, French Tutoring +{res['tutoring_promoted']} "
        f"(ledger totals: known={res['total_known']}, learning={res['total_learning']})"
    )


@app.command()
def ingest(
    episode: str = typer.Option(..., "--episode", "-e", help="Episode identifier, e.g. lupin_s01e01"),
    video: Path = typer.Option(..., "--video", "-v", help="Path to source .mkv/.mp4 video"),
    srt: Optional[Path] = typer.Option(None, "--srt", help="Optional external French .srt file"),
    backend: Optional[Literal["mlx_local", "colab_cli"]] = typer.Option(None, "--backend"),
    start_offset: Optional[float] = typer.Option(None, "--start-offset", help="Skip intro theme seconds"),
    diarize: Optional[bool] = typer.Option(None, "--diarize/--no-diarize", help="Toggle pyannote diarization"),
    force: bool = typer.Option(False, "--force", help="Re-run ASR even if work/whisperx.json exists"),
) -> None:
    """Stage 1: Extract 16kHz audio + embedded French subs and run ASR into work/whisperx.json."""
    cfg = load_config()
    if diarize is not None:
        cfg.asr.diarize = diarize
    ep_dir = cfg.episode_dir(episode)
    work_dir = ep_dir / "work"
    work_dir.mkdir(parents=True, exist_ok=True)
    offset = start_offset if start_offset is not None else cfg.asr.start_offset_sec

    audio_flac, resolved_srt, duration_sec = extract_audio_and_embedded_srt(
        video, work_dir, start_offset_sec=offset, external_srt=srt, force=force
    )
    wx_path = work_dir / "whisperx.json"
    chosen_backend = backend or cfg.asr.backend

    if wx_path.exists() and not force:
        console.print(f"[green]Reusing existing {wx_path} (pass --force to re-run ASR).[/green]")
        return

    if chosen_backend == "mlx_local":
        doc = run_mlx_local(episode, audio_flac, duration_sec, cfg, work_dir, start_offset_sec=offset)
    else:
        docs = run_colab_batch([(episode, audio_flac, work_dir, offset)], cfg)
        doc = docs[0]

    LedgerDB(cfg.db_path).upsert_episode(
        episode_id=episode,
        source_video=str(video.resolve()),
        source_srt=str(resolved_srt.resolve()) if resolved_srt else None,
        asr_backend=chosen_backend,
        diarized=doc.diarized,
        chunk_count=len(doc.chunks),
        status="ingested",
    )
    console.print(
        f"[green]Stage 1 complete:[/green] {len(doc.segments)} segments across {len(doc.chunks)} chunk(s) "
        f"(diarized={doc.diarized}) -> {wx_path}"
    )


@app.command("asr-batch")
def asr_batch(
    episodes: list[Path] = typer.Option(..., "--episodes", help="Episode directories containing raw/*.mkv|mp4"),
    gpu: Optional[Literal["T4", "L4", "G4", "A100", "H100"]] = typer.Option(None, "--gpu"),
    start_offset: float = typer.Option(0.0, "--start-offset"),
) -> None:
    """Stage 1b: Run full-season ASR batch on a single warm Colab GPU session via google-colab-cli."""
    cfg = load_config()
    jobs: list[tuple[str, Path, Path, float]] = []
    meta_records: list[tuple[str, Path, Path | None]] = []

    for ep_path in episodes:
        ep_id = ep_path.name
        raw_dir = ep_path / "raw"
        videos = [p for ext in ("*.mkv", "*.mp4", "*.mov") for p in sorted(raw_dir.glob(ext))]
        if not videos:
            console.print(f"[yellow]Skipping {ep_id}: no video found in {raw_dir}[/yellow]")
            continue
        video = videos[0]
        work_dir = ep_path / "work"
        audio_flac, resolved_srt, _dur = extract_audio_and_embedded_srt(
            video, work_dir, start_offset_sec=start_offset
        )
        jobs.append((ep_id, audio_flac, work_dir, start_offset))
        meta_records.append((ep_id, video, resolved_srt))

    if not jobs:
        console.print("[red]No valid episodes found for asr-batch.[/red]")
        raise typer.Exit(code=1)

    docs = run_colab_batch(jobs, cfg, gpu_override=gpu)
    db = LedgerDB(cfg.db_path)
    for doc, (ep_id, video, resolved_srt) in zip(docs, meta_records):
        db.upsert_episode(
            episode_id=ep_id,
            source_video=str(video.resolve()),
            source_srt=str(resolved_srt.resolve()) if resolved_srt else None,
            asr_backend="colab_cli",
            diarized=doc.diarized,
            chunk_count=len(doc.chunks),
            status="ingested",
        )
    console.print(f"[green]Colab ASR batch complete for {len(docs)} episode(s).[/green]")


@app.command("prepare-diff")
def cmd_prepare_diff(
    episode: str = typer.Option(..., "--episode", "-e"),
    srt: Optional[Path] = typer.Option(None, "--srt"),
    sync_srt: bool = typer.Option(False, "--sync-srt", help="Force ffsubsync regardless of measured drift"),
    llm_backend: Optional[Literal["agent_handoff", "mlx_local", "colab_cli"]] = typer.Option(None, "--llm-backend"),
) -> None:
    """Stage 2a: Sync subtitles, pair with ASR, bypass clean matches, and stage diff adjudication task."""
    cfg = load_config()
    doc, req_path = prepare_diff(
        episode, cfg, srt_path=srt, force_sync=sync_srt, llm_backend_override=llm_backend
    )
    if req_path is None:
        console.print(
            f"[green]Stage 2 complete ({len(doc.lines)} lines; zero pending LLM tasks).[/green]"
        )
    else:
        console.print(
            f"[cyan]Stage 2 task staged:[/cyan] {req_path}\n"
            f"Prompt: {cfg.prompts_dir / 'diff_adjudicator.md'}\n"
            f"Next: complete response JSON and run `uv run fr-pipe apply-diff --episode {episode}`."
        )


@app.command("apply-diff")
def cmd_apply_diff(episode: str = typer.Option(..., "--episode", "-e")) -> None:
    """Stage 2b: Validate diff response JSON and write work/aligned_lines.json."""
    cfg = load_config()
    doc = apply_diff(episode, cfg)
    reduced = sum(1 for ln in doc.lines if ln.diff_type == "spoken_reduction")
    console.print(
        f"[green]Stage 2 finalized:[/green] {len(doc.lines)} aligned lines "
        f"({reduced} spoken reduction(s))."
    )


@app.command("prepare-filter")
def cmd_prepare_filter(
    episode: str = typer.Option(..., "--episode", "-e"),
    mode: Optional[Literal["bridge_a1_a2", "strict_i_plus_1"]] = typer.Option(None, "--mode"),
    llm_backend: Optional[Literal["agent_handoff", "mlx_local", "colab_cli"]] = typer.Option(None, "--llm-backend"),
) -> None:
    """Stage 3a: Run full-episode fr_dep_news_trf lemmatization and stage MWE extraction task."""
    cfg = load_config()
    _analysis_path, req_path = prepare_filter(
        episode, cfg, mode_override=mode, llm_backend_override=llm_backend
    )
    if req_path is None:
        console.print(
            f"[green]Stage 3a complete (ready for `apply-filter --episode {episode}`).[/green]"
        )
    else:
        console.print(
            f"[cyan]Stage 3 MWE task staged:[/cyan] {req_path}\n"
            f"Prompt: {cfg.prompts_dir / 'mwe_extractor.md'}\n"
            f"Next: complete response JSON and run `uv run fr-pipe apply-filter --episode {episode}`."
        )


@app.command("apply-filter")
def cmd_apply_filter(
    episode: str = typer.Option(..., "--episode", "-e"),
    chunk: Optional[int] = typer.Option(None, "--chunk", "-c", help="Optional chunk filter (ep_count stays full-episode)"),
    mode: Optional[Literal["bridge_a1_a2", "strict_i_plus_1"]] = typer.Option(None, "--mode"),
) -> None:
    """Stage 3b: Merge MWEs, apply dual-mode scoring & dedup, and write work/candidates.json."""
    cfg = load_config()
    doc = apply_filter(episode, cfg, chunk_idx=chunk, mode_override=mode)
    console.print(
        f"[green]Stage 3 complete ({doc.mode}):[/green] {len(doc.candidates)} card candidate(s), "
        f"{len(doc.guide_only)} guide-only footnote(s)."
    )


@app.command("prepare-guide")
def cmd_prepare_guide(
    episode: str = typer.Option(..., "--episode", "-e"),
    chunk: Optional[int] = typer.Option(None, "--chunk", "-c", help="Specific chunk (1..N); omit for the whole episode."),
    llm_backend: Optional[Literal["agent_handoff", "mlx_local", "colab_cli"]] = typer.Option(None, "--llm-backend"),
) -> None:
    """Stage 4a: Stage Companion Guide + Full Translations + 1-line glosses (whole episode by default)."""
    cfg = load_config()
    scope_idx = chunk or 0
    req_path = prepare_guide(episode, scope_idx, cfg, llm_backend_override=llm_backend)
    scope_flag = f" --chunk {scope_idx}" if scope_idx > 0 else ""
    label = f"chunk {scope_idx:02d}" if scope_idx > 0 else "full episode"
    if req_path is None:
        console.print(f"[green]Stage 4 guide generated for {episode} ({label}).[/green]")
    else:
        console.print(
            f"[cyan]Stage 4 guide task staged:[/cyan] {req_path}\n"
            f"Prompt: {cfg.prompts_dir / 'guide_and_gloss.md'}\n"
            f"Next: complete response JSON and run `uv run fr-pipe apply-guide --episode {episode}{scope_flag}`."
        )


@app.command("apply-guide")
def cmd_apply_guide(
    episode: str = typer.Option(..., "--episode", "-e"),
    chunk: Optional[int] = typer.Option(None, "--chunk", "-c", help="Specific chunk (1..N); omit for the whole episode."),
) -> None:
    """Stage 4b: Validate guide JSON, write Companion Guide Markdown and curation review_queue YAML."""
    cfg = load_config()
    scope_idx = chunk or 0
    scope_flag = f" --chunk {scope_idx}" if scope_idx > 0 else ""
    md_path, queue_path = apply_guide(episode, scope_idx, cfg)
    console.print(
        f"[green]Companion Guide written:[/green] {md_path}\n"
        f"[green]Curation queue written:[/green] {queue_path}\n"
        f"Next: run `uv run fr-pipe curate --episode {episode}{scope_flag}`."
    )


@app.command()
def curate(
    episode: str = typer.Option(..., "--episode", "-e"),
    chunk: Optional[int] = typer.Option(None, "--chunk", "-c", help="Specific chunk (1..N); omit for the whole episode."),
    approve_all: bool = typer.Option(False, "--approve-all", help="Approve all candidates non-interactively"),
    from_yaml: bool = typer.Option(False, "--from-yaml", help="Apply decisions edited in curation/review_queue_*.yaml"),
) -> None:
    """Stage 4c: Human curation gate (y approve / n skip / k mark known)."""
    cfg = load_config()
    run_curation(episode, chunk or 0, cfg, approve_all=approve_all, from_yaml=from_yaml)


@app.command("build-media")
def cmd_build_media(
    episode: str = typer.Option(..., "--episode", "-e"),
    chunk: Optional[int] = typer.Option(None, "--chunk", "-c", help="Specific chunk (1..N); omit for the whole episode."),
    video: Optional[Path] = typer.Option(None, "--video", "-v"),
    condensed: bool = typer.Option(True, "--condensed/--no-condensed"),
    force: bool = typer.Option(False, "--force"),
) -> None:
    """Stage 5: Slice boundary-clamped clips, WebP frames, SlowAudio, condensed.mp3, and HTML Episode Workbook."""
    cfg = load_config()
    scope_idx = chunk or 0
    approved_doc, line_audio_map, condensed_path = build_chunk_media(
        episode, scope_idx, cfg, source_video=video, build_condensed=condensed, force=force
    )
    scene_html, index_html = build_scene_reader(episode, scope_idx, cfg, line_audio_map=line_audio_map)
    console.print(
        f"[green]Stage 5 complete:[/green] {len(approved_doc.cards)} card media set(s), "
        f"Workbook -> {scene_html} (entry: {index_html})"
        + (f", condensed -> {condensed_path}" if condensed_path else "")
    )


@app.command()
def export(
    episode: str = typer.Option(..., "--episode", "-e"),
    chunk: Optional[int] = typer.Option(None, "--chunk", "-c", help="Specific chunk (1..N); omit for the whole episode."),
    apkg: bool = typer.Option(False, "--apkg", help="Export portable offline .apkg via genanki"),
    ankiconnect: bool = typer.Option(True, "--ankiconnect/--no-ankiconnect", help="Push live via AnkiConnect"),
    sync_known_first: bool = typer.Option(
        True,
        "--sync-known/--no-sync-known",
        help="Automatically harvest mature cards from Anki into SQLite before exporting",
    ),
) -> None:
    """Stage 6: Auto-launch Anki (macOS), sync mature cards, and push approved cards (with .apkg fallback)."""
    cfg = load_config()
    scope_idx = chunk or 0
    did_live = False
    if ankiconnect:
        try:
            if sync_known_first:
                sync_res = sync_known_from_anki(cfg)
                console.print(
                    f"[green]Anki maturity sync:[/green] MediaImmersion +{sync_res['media_promoted']}, "
                    f"French Tutoring +{sync_res['tutoring_promoted']}"
                )
            res = export_chunk_ankiconnect(episode, scope_idx, cfg)
            did_live = True
            web_note = " · AnkiWeb synced" if res.get("ankiweb_synced") else ""
            upd_note = f", updated={res['updated']}" if res.get("updated") else ""
            console.print(
                f"[green]AnkiConnect export complete:[/green] added={res['added']}{upd_note}, "
                f"skipped_existing={res['skipped']}{web_note}"
            )
        except AnkiConnectError as exc:
            console.print(f"[yellow]{exc} — falling back to portable .apkg export.[/yellow]")
            apkg = True

    if apkg or not did_live:
        apkg_path = export_chunk_apkg(episode, scope_idx, cfg)
        console.print(f"[green]Portable Anki package written:[/green] {apkg_path}")


@app.command()
def serve(
    episode: str = typer.Option(..., "--episode", "-e"),
    port: int = typer.Option(8766, "--port", "-p"),
) -> None:
    """Serve the local interactive HTML Scene Reader on 127.0.0.1."""
    cfg = load_config()
    serve_episode_reader(episode, cfg, port=port)


@app.command()
def status() -> None:
    """Show SQLite vocabulary ledger stats and all tracked episodes."""
    cfg = load_config()
    db = LedgerDB(cfg.db_path)
    stats = db.lemma_stats()
    console.print(
        f"[bold]Vocabulary Ledger:[/bold] known={stats['known']} · learning={stats['learning']} · ignored={stats['ignored']}"
    )
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT episode_id, asr_backend, diarized, chunk_count, status, created_at FROM episodes ORDER BY created_at DESC"
        ).fetchall()
    tbl = Table(title="Tracked Episodes")
    for col in ("Episode", "ASR Backend", "Diarized", "Chunks", "Status", "Created"):
        tbl.add_column(col)
    for r in rows:
        tbl.add_row(
            r["episode_id"],
            r["asr_backend"] or "-",
            "yes" if r["diarized"] else "no",
            str(r["chunk_count"]),
            r["status"],
            str(r["created_at"]),
        )
    console.print(tbl)


if __name__ == "__main__":
    app()
