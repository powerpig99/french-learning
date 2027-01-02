"""Typer CLI entry point (`fr-pipe`) for the French Media Immersion Companion Track."""

from __future__ import annotations

import functools
import shutil
import sys
from pathlib import Path
from typing import Any, Literal, Optional

import typer
from rich.console import Console
from rich.table import Table

from fr_media import corrections as corr_store
from fr_media.backup import DataSafetyError, configured_backup_dir, create_backup
from fr_media.config import load_config
from fr_media.db import LedgerDB
from fr_media.episode_settings import resolve_settings
from fr_media.models import ShardedTaskManifest, Stage4GuideManifest, TaskShardRef, WhisperXDocument
from fr_media.pos_map import FrenchLemmatizer, LexiqueIndex, extract_tutoring_sentences
from fr_media.stage1_asr import (
    extract_audio_and_embedded_srt,
    run_colab_batch,
    run_mlx_local,
)
from fr_media.stage2_diff import (
    PROOFREAD_PROMPT,
    PROOFREAD_REQUEST,
    PROOFREAD_RESPONSE,
    apply_diff,
    capture_corrections,
    prepare_diff,
    reapply_corrections,
)
from fr_media.stage3_filter import apply_filter, prepare_filter
from fr_media.stage4_guide import apply_guide, prepare_guide, run_curation, scope_suffix
from fr_media.stage5_media import _find_source_video, build_chunk_media
from fr_media.stage5_reader import build_scene_reader, serve_episode_reader
from fr_media.stage6_anki import (
    AnkiConnectClient,
    AnkiConnectError,
    AnkiUnreachableError,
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


def _guarded(fn):
    """Report data-safety refusals and mid-export Anki failures without a traceback."""

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except DataSafetyError as exc:
            console.print("Stopped to protect existing data:", style="red", end=" ")
            console.print(str(exc), markup=False)
            raise typer.Exit(code=2) from exc
        except AnkiConnectError as exc:
            console.print("Anki export failed:", style="red", end=" ")
            console.print(f"{exc}\nNo .apkg fallback was written. Fix the problem and re-run.", markup=False)
            raise typer.Exit(code=1) from exc

    return wrapper


def _export_problems(res: dict[str, int]) -> str:
    notes = ""
    if res.get("rejected"):
        notes += f", [red]rejected={res['rejected']}[/red]"
    if res.get("missing_media"):
        notes += f", [red]missing_media={res['missing_media']}[/red]"
    return notes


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
        help="Initial ledger status for tutoring lemmas ('learning' until mature in Anki, or 'known').",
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
    for tool in ("ffmpeg", "ffprobe", "cwebp", "ffsubsync", "colab"):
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
        cfg.anki.ankiconnect_url if anki_ok else "Auto-launches Anki on sync/export (--apkg works anytime)",
    )

    lex = LexiqueIndex(cfg.data_dir / "lexique383.tsv")
    checks.add_row("Lexique 3.83", "[green]OK[/green]", f"{len(lex._rows_sorted):,} lemma entries cached")

    lemmatizer = FrenchLemmatizer(cfg.nlp.spacy_model, lexique=lex)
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
def backup(
    dest: Optional[Path] = typer.Option(
        None, "--dest", help="Destination folder (default: $FR_PIPE_BACKUP_DIR, backup.dir, or data/backups)"
    ),
    keep: Optional[int] = typer.Option(None, "--keep", min=1, help="Number of archives to retain"),
) -> None:
    """Archive the SQLite ledger plus every episode's curation/ and work/ JSON into a timestamped zip."""
    cfg = load_config()
    try:
        archive = create_backup(cfg, dest=dest, keep=keep)
    except (OSError, FileNotFoundError) as exc:
        console.print(f"Backup failed: {exc}", style="red", markup=False)
        raise typer.Exit(code=1) from exc
    size_mb = archive.stat().st_size / 1_000_000
    console.print(f"[green]Backup written ({size_mb:.1f} MB):[/green] {archive}")
    if dest is None and configured_backup_dir(cfg) is None:
        console.print(
            "[yellow]This backup is on the same disk as your data. Set FR_PIPE_BACKUP_DIR or "
            "backup.dir in config.yaml to keep copies elsewhere.[/yellow]"
        )


def _ensure_raw_video_link(ep_dir: Path, video: Path) -> Path:
    """Symlink an externally supplied --video into episodes/<ep>/raw/ so resumed runs keep full video/WebP access."""
    resolved = video.expanduser().resolve()
    if not resolved.exists():
        raise FileNotFoundError(f"Video file not found: {resolved}")
    raw_dir = ep_dir / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    if _find_source_video(ep_dir) is None:
        link_path = raw_dir / resolved.name
        if link_path.is_symlink() and not link_path.exists():
            link_path.unlink()
        if not link_path.exists() and not link_path.is_symlink():
            link_path.symlink_to(resolved)
    return resolved


@app.command()
def ingest(
    episode: str = typer.Option(..., "--episode", "-e", help="Episode identifier, e.g. lupin_s01e01"),
    video: Optional[Path] = typer.Option(
        None, "--video", "-v", help="Path to source video/audio (.mkv/.mp4/.m4a/.mp3; auto-detected in episodes/<ep>/raw/ if omitted)"
    ),
    srt: Optional[Path] = typer.Option(None, "--srt", help="Optional external French .srt/.vtt file"),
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
    if video is not None:
        resolved_video = _ensure_raw_video_link(ep_dir, video)
    else:
        found = _find_source_video(ep_dir)
        if found is None or not found.exists():
            raise FileNotFoundError(
                f"No video found in {ep_dir / 'raw'}. Symlink/drop an .mkv/.mp4 there or pass --video."
            )
        resolved_video = found.resolve()
    offset = start_offset if start_offset is not None else cfg.asr.start_offset_sec

    audio_flac, resolved_srt, duration_sec = extract_audio_and_embedded_srt(
        resolved_video, work_dir, start_offset_sec=offset, external_srt=srt, force=force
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
        source_video=str(resolved_video.resolve()),
        source_srt=str(resolved_srt.resolve()) if resolved_srt else None,
        asr_backend=chosen_backend,
        diarized=doc.diarized,
        chunk_count=len(doc.chunks),
        status="ingested",
    )
    console.print(
        f"[green]Stage 1 complete:[/green] {len(doc.segments)} segments across {len(doc.chunks)} act(s) "
        f"(subtitles={resolved_srt.name if resolved_srt else 'none'}, diarized={doc.diarized}) -> {wx_path}"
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
@_guarded
def cmd_prepare_diff(
    episode: str = typer.Option(..., "--episode", "-e"),
    srt: Optional[Path] = typer.Option(None, "--srt"),
    sync_srt: bool = typer.Option(False, "--sync-srt", help="Force ffsubsync regardless of measured drift"),
    llm_backend: Optional[Literal["agent_handoff", "mlx_local", "colab_cli"]] = typer.Option(None, "--llm-backend"),
    force: bool = typer.Option(False, "--force", help="Proceed past uncapturable edits or unmatched corrections"),
    reproofread: bool = typer.Option(False, "--reproofread", help="Reopen the proofreading gate (subtitle-free only)"),
) -> None:
    """Stage 2a: Sync subtitles, pair with ASR, bypass clean matches, and stage diff or proofreading task."""
    cfg = load_config()
    doc, req_path = prepare_diff(
        episode, cfg, srt_path=srt, force_sync=sync_srt, llm_backend_override=llm_backend,
        force=force, reproofread=reproofread,
    )
    if req_path is None:
        console.print(
            f"[green]Stage 2 complete ({len(doc.lines)} lines; zero pending LLM tasks).[/green]"
        )
    elif req_path.name.endswith("_manifest.json"):
        refs = _manifest_task_refs(req_path)
        console.print(
            f"[cyan]Stage 2 sharded manifest staged ({len(refs)} shards):[/cyan] {req_path}\n"
            f"Prompt: {cfg.prompts_dir / 'diff_adjudicator.md'}\n"
            f"Next: complete each shard response JSON and run `uv run fr-pipe apply-diff --episode {episode}`."
        )
    else:
        prompt = PROOFREAD_PROMPT if req_path.name == PROOFREAD_REQUEST else "diff_adjudicator.md"
        console.print(
            f"[cyan]Stage 2 task staged:[/cyan] {req_path}\n"
            f"Prompt: {cfg.prompts_dir / prompt}\n"
            f"Next: complete response JSON and run `uv run fr-pipe apply-diff --episode {episode}`."
        )


@app.command("apply-diff")
@_guarded
def cmd_apply_diff(
    episode: str = typer.Option(..., "--episode", "-e"),
    force: bool = typer.Option(False, "--force", help="Proceed past uncapturable edits or unmatched corrections"),
) -> None:
    """Stage 2b: Validate diff or proofreading response JSON and write work/aligned_lines.json."""
    cfg = load_config()
    doc = apply_diff(episode, cfg, force=force)
    reduced = sum(1 for ln in doc.lines if ln.diff_type == "spoken_reduction")
    console.print(
        f"[green]Stage 2 finalized:[/green] {len(doc.lines)} aligned lines "
        f"({reduced} spoken reduction(s))."
    )


@app.command("capture-corrections")
@_guarded
def cmd_capture_corrections(
    episode: Optional[str] = typer.Option(None, "--episode", "-e"),
    all_episodes: bool = typer.Option(False, "--all", help="Process every subtitle-free episode"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Report what would be captured without writing"),
) -> None:
    """Save hand edits in aligned_lines.json to curation/transcript_corrections.json (aligned file untouched)."""
    cfg = load_config()
    if bool(episode) == all_episodes:
        raise typer.BadParameter("Pass either --episode or --all.")
    if episode:
        targets = [episode]
    else:
        targets = [
            p.parent.parent.name
            for p in sorted(cfg.episodes_dir.glob("*/work/aligned_lines.json"))
            if corr_store.is_audio_only(corr_store.read_doc(p))
        ]
    failed = 0
    verb = "Would capture" if dry_run else "Captured"
    for ep in targets:
        try:
            r = capture_corrections(ep, cfg, dry_run=dry_run)
        except (DataSafetyError, FileNotFoundError) as exc:
            failed += 1
            console.print(f"{ep}: {exc}", style="red", markup=False)
            continue
        console.print(
            f"[green]{verb}[/green] {ep}: {r.hand_edits} hand edit(s), {r.dropped} removal(s), "
            f"{r.adjudications} adjudication(s); {r.total} stored in total."
        )
    if not targets:
        console.print("No subtitle-free episodes found.")
    if failed:
        raise typer.Exit(code=2)


@app.command("apply-corrections")
@_guarded
def cmd_apply_corrections(episode: str = typer.Option(..., "--episode", "-e")) -> None:
    """Rebuild work/aligned_lines.json from the uncorrected transcript plus transcript_corrections.json."""
    doc = reapply_corrections(episode, load_config())
    console.print(f"[green]Corrections applied:[/green] {len(doc.lines)} aligned lines.")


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
    elif req_path.name.endswith("_manifest.json"):
        refs = _manifest_task_refs(req_path)
        console.print(
            f"[cyan]Stage 3 MWE sharded manifest staged ({len(refs)} shards):[/cyan] {req_path}\n"
            f"Prompt: {cfg.prompts_dir / 'mwe_extractor.md'}\n"
            f"Next: complete each shard response JSON and run `uv run fr-pipe apply-filter --episode {episode}`."
        )
    else:
        console.print(
            f"[cyan]Stage 3 MWE task staged:[/cyan] {req_path}\n"
            f"Prompt: {cfg.prompts_dir / 'mwe_extractor.md'}\n"
            f"Next: complete response JSON and run `uv run fr-pipe apply-filter --episode {episode}`."
        )


@app.command("apply-filter")
@_guarded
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
@_guarded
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
    elif req_path.name.endswith("_manifest.json"):
        refs = _manifest_task_refs(req_path)
        console.print(
            f"[cyan]Stage 4 axis-split manifest staged (1 overview + {len(refs) - 1} card shard(s)):[/cyan] {req_path}\n"
            f"Prompts: {cfg.prompts_dir / 'guide_macro_overview.md'} & {cfg.prompts_dir / 'guide_card_enricher.md'}\n"
            f"Next: complete overview + card shard responses and run `uv run fr-pipe apply-guide --episode {episode}{scope_flag}`."
        )
    else:
        console.print(
            f"[cyan]Stage 4 guide task staged:[/cyan] {req_path}\n"
            f"Prompt: {cfg.prompts_dir / 'guide_and_gloss.md'}\n"
            f"Next: complete response JSON and run `uv run fr-pipe apply-guide --episode {episode}{scope_flag}`."
        )


@app.command("apply-guide")
@_guarded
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
@_guarded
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
@_guarded
def cmd_build_media(
    episode: str = typer.Option(..., "--episode", "-e"),
    chunk: Optional[int] = typer.Option(None, "--chunk", "-c", help="Specific chunk (1..N); omit for the whole episode."),
    video: Optional[Path] = typer.Option(None, "--video", "-v"),
    condensed: bool = typer.Option(True, "--condensed/--no-condensed"),
    force: bool = typer.Option(False, "--force"),
    slow_tts_mode: Optional[Literal["spoken_reduction", "all", "off"]] = typer.Option(
        None, "--slow-tts-mode", help="Override SlowAudio synthesis mode ('spoken_reduction', 'all', or 'off')"
    ),
) -> None:
    """Stage 5: Slice boundary-clamped clips, WebP frames, SlowAudio, condensed.mp3, and HTML Episode Workbook."""
    cfg = load_config()
    scope_idx = chunk or 0
    if slow_tts_mode and cfg.episode_dir(episode).is_dir():
        resolve_settings(episode, cfg, slow_tts_mode=slow_tts_mode)
    approved_doc, line_audio_map, condensed_path = build_chunk_media(
        episode,
        scope_idx,
        cfg,
        source_video=video,
        build_condensed=condensed,
        force=force,
        slow_tts_mode=slow_tts_mode,
    )
    scene_html, index_html = build_scene_reader(episode, scope_idx, cfg, line_audio_map=line_audio_map)
    console.print(
        f"[green]Stage 5 complete:[/green] {len(approved_doc.cards)} card media set(s), "
        f"Workbook -> {scene_html} (entry: {index_html})"
        + (f", condensed -> {condensed_path}" if condensed_path else "")
    )


@app.command()
@_guarded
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
    deck: Optional[str] = typer.Option(
        None, "--deck", help="Target Anki deck, remembered per episode (e.g. 'French::MediaImmersion::Not a ToE')"
    ),
    card_mode: Optional[Literal["1mode", "3mode"]] = typer.Option(
        None,
        "--card-mode",
        help="'1mode' (Listening-First) or '3mode' (Recognition + Dictation + Production); remembered per episode",
    ),
    allow_mode_change: bool = typer.Option(
        False, "--allow-mode-change", help="Allow switching card mode after an earlier export"
    ),
) -> None:
    """Stage 6: Auto-launch Anki (macOS), sync mature cards, and push approved cards (with .apkg fallback)."""
    cfg = load_config()
    scope_idx = chunk or 0
    settings = resolve_settings(
        episode, cfg, deck=deck, card_mode=card_mode, allow_mode_change=allow_mode_change,
        persist=cfg.episode_dir(episode).is_dir(),
    )
    deck, card_mode = settings.deck, settings.card_mode
    did_live = False
    if ankiconnect:
        try:
            if sync_known_first:
                sync_res = sync_known_from_anki(cfg)
                console.print(
                    f"[green]Anki maturity sync:[/green] MediaImmersion +{sync_res['media_promoted']}, "
                    f"French Tutoring +{sync_res['tutoring_promoted']}"
                )
            res = export_chunk_ankiconnect(
                episode, scope_idx, cfg, deck_name=deck, card_mode=card_mode, allow_mode_change=allow_mode_change
            )
            did_live = True
            web_note = " · AnkiWeb synced" if res.get("ankiweb_synced") else ""
            upd_note = f", updated={res['updated']}" if res.get("updated") else ""
            console.print(
                f"[green]AnkiConnect export complete ({card_mode} → {deck}):[/green] added={res['added']}{upd_note}, "
                f"skipped_existing={res['skipped']}{_export_problems(res)}{web_note}"
            )
        except AnkiUnreachableError as exc:
            console.print(f"[yellow]{exc} — falling back to portable .apkg export.[/yellow]")
            apkg = True

    if apkg or not did_live:
        apkg_path = export_chunk_apkg(
            episode, scope_idx, cfg, deck_name=deck, card_mode=card_mode, allow_mode_change=allow_mode_change
        )
        console.print(f"[green]Portable Anki package written ({card_mode} → {deck}):[/green] {apkg_path}")


def _is_fresh(target: Path, dependency: Path | None = None) -> bool:
    if not target.exists():
        return False
    if dependency is not None and dependency.exists():
        return target.stat().st_mtime >= dependency.stat().st_mtime
    return True


def _manifest_task_refs(manifest_path: Path) -> list[TaskShardRef]:
    raw = manifest_path.read_text(encoding="utf-8")
    if manifest_path.name.startswith("stage4_guide_"):
        m4 = Stage4GuideManifest.model_validate_json(raw)
        return [m4.overview, *m4.card_shards]
    m = ShardedTaskManifest.model_validate_json(raw)
    return list(m.shards)


def _inspect_sharded_gate(
    manifest_path: Path, upstream_dep: Path
) -> tuple[bool, list[TaskShardRef], list[TaskShardRef]]:
    """Return (manifest_is_fresh, completed_refs, pending_refs)."""
    if not _is_fresh(manifest_path, upstream_dep):
        return False, [], []
    refs = _manifest_task_refs(manifest_path)
    completed: list[TaskShardRef] = []
    pending: list[TaskShardRef] = []
    for ref in refs:
        if _is_fresh(Path(ref.response_path), Path(ref.request_path)):
            completed.append(ref)
        else:
            pending.append(ref)
    return True, completed, pending


def _print_sharded_gate(
    title: str,
    manifest_path: Path,
    completed: list[TaskShardRef],
    pending: list[TaskShardRef],
    episode: str,
    scope_flag: str,
) -> None:
    total = len(completed) + len(pending)
    lines = [
        f"[cyan]GATE — {title} (sharded: {len(completed)}/{total} complete, {len(pending)} pending):[/cyan]",
        f"  Manifest : {manifest_path}",
    ]
    for ref in pending:
        lines.append(f"  • {ref.label} ({ref.item_count} items):")
        lines.append(f"      Request : {ref.request_path}")
        lines.append(f"      Prompt  : {ref.prompt_file}")
        lines.append(f"      Output  : {ref.response_path}")
    lines.append(f"  Resume   : uv run fr-pipe run -e {episode}{scope_flag}")
    console.print("\n".join(lines))


def run_episode_pipeline(
    episode: str,
    cfg,
    *,
    video: Path | None = None,
    srt: Path | None = None,
    chunk: int | None = None,
    mode: Literal["bridge_a1_a2", "strict_i_plus_1"] | None = None,
    backend: Literal["mlx_local", "colab_cli"] | None = None,
    llm_backend: Literal["agent_handoff", "mlx_local", "colab_cli"] | None = None,
    start_offset: float | None = None,
    approve_all: bool = False,
    from_yaml: bool = False,
    condensed: bool = True,
    do_export: bool = True,
    apkg: bool = False,
    deck: str | None = None,
    card_mode: Literal["1mode", "3mode"] | None = None,
    slow_tts_mode: str | None = None,
    allow_mode_change: bool = False,
) -> dict[str, Any]:
    """
    Resumable state-machine runner: deterministically executes all ready stages for an
    episode or movie and pauses ONLY at pending LLM reasoning or human curation gates.
    Supports both monolithic tasks and conditional mitosis manifests transparently.
    """
    ep_dir = cfg.episode_dir(episode)
    work_dir = ep_dir / "work"
    tasks_dir = work_dir / "tasks"
    curation_dir = ep_dir / "curation"
    work_dir.mkdir(parents=True, exist_ok=True)
    scope_idx = chunk or 0
    suf = scope_suffix(scope_idx)
    scope_flag = f" --chunk {scope_idx}" if scope_idx > 0 else ""

    # Remember explicit settings so the bare resume command keeps them.
    settings = resolve_settings(
        episode, cfg, deck=deck, card_mode=card_mode, slow_tts_mode=slow_tts_mode,
        allow_mode_change=allow_mode_change,
    )
    deck, card_mode = settings.deck, settings.card_mode
    if slow_tts_mode is None and cfg.media.slow_tts.enabled:
        slow_tts_mode = settings.slow_tts_mode
    if allow_mode_change:
        scope_flag += f" --card-mode {card_mode} --allow-mode-change"

    # Stage 1: Ingest (ASR) if work/whisperx.json is absent
    if video is not None and video.expanduser().exists():
        video = _ensure_raw_video_link(ep_dir, video)
    wx_path = work_dir / "whisperx.json"
    if not wx_path.exists():
        resolved_video = video or _find_source_video(ep_dir)
        if resolved_video is None or not resolved_video.exists():
            raise FileNotFoundError(
                f"No video found in {ep_dir / 'raw'}. Symlink/drop an .mkv/.mp4 there or pass --video."
            )
        offset = start_offset if start_offset is not None else cfg.asr.start_offset_sec
        audio_flac, resolved_srt, duration_sec = extract_audio_and_embedded_srt(
            resolved_video, work_dir, start_offset_sec=offset, external_srt=srt
        )
        chosen_backend = backend or cfg.asr.backend
        if chosen_backend == "mlx_local":
            doc = run_mlx_local(episode, audio_flac, duration_sec, cfg, work_dir, start_offset_sec=offset)
        else:
            doc = run_colab_batch([(episode, audio_flac, work_dir, offset)], cfg)[0]
        LedgerDB(cfg.db_path).upsert_episode(
            episode_id=episode,
            source_video=str(resolved_video.resolve()),
            source_srt=str(resolved_srt.resolve()) if resolved_srt else None,
            asr_backend=chosen_backend,
            diarized=doc.diarized,
            chunk_count=len(doc.chunks),
            status="ingested",
        )
        console.print(f"[green]Stage 1 complete:[/green] {len(doc.segments)} segments ({len(doc.chunks)} act(s)).")
    else:
        db = LedgerDB(cfg.db_path)
        with db.connect() as conn:
            ep_row = conn.execute(
                "SELECT source_video, status FROM episodes WHERE episode_id = ?", (episode,)
            ).fetchone()
        if ep_row is None or not ep_row["source_video"]:
            existing_wx = WhisperXDocument.model_validate_json(wx_path.read_text(encoding="utf-8"))
            found_video = video or _find_source_video(ep_dir)
            db.upsert_episode(
                episode_id=episode,
                source_video=str(found_video.resolve()) if found_video else "",
                asr_backend=existing_wx.backend,
                diarized=existing_wx.diarized,
                chunk_count=len(existing_wx.chunks),
                status=ep_row["status"] if ep_row is not None else "active",
            )

    # Stage 2: Subtitle Diff Adjudication (monolithic or conditional-mitosis sharded)
    aligned_path = work_dir / "aligned_lines.json"
    proof_req = tasks_dir / PROOFREAD_REQUEST
    proof_resp = tasks_dir / PROOFREAD_RESPONSE

    def _proofread_gate() -> dict[str, Any]:
        console.print(
            f"[cyan]GATE — Stage 2 Transcript Proofreading (no subtitles):[/cyan]\n"
            f"  Request : {proof_req}\n"
            f"  Prompt  : {cfg.prompts_dir / PROOFREAD_PROMPT}\n"
            f"  Output  : {proof_resp}\n"
            f"  Resume  : uv run fr-pipe run -e {episode}{scope_flag}"
        )
        return {"status": "paused", "gate": "stage2_proofread", "request": str(proof_req)}

    # An open proofreading gate is honored even when reopened on an already aligned episode.
    if _is_fresh(proof_req, wx_path) and (work_dir / "aligned_lines_draft.json").exists():
        if not _is_fresh(proof_resp, proof_req):
            return _proofread_gate()
        aligned_doc = apply_diff(episode, cfg)
        console.print(f"[green]Stage 2 proofreading applied:[/green] {len(aligned_doc.lines)} aligned lines.")
    elif not _is_fresh(aligned_path, wx_path):
        diff_manifest = tasks_dir / "stage2_diff_manifest.json"
        diff_req = tasks_dir / "stage2_diff_request.json"
        diff_resp = tasks_dir / "stage2_diff_response.json"
        m_fresh, done_refs, pending_refs = _inspect_sharded_gate(diff_manifest, wx_path)
        if m_fresh:
            if not pending_refs:
                aligned_doc = apply_diff(episode, cfg)
                console.print(f"[green]Stage 2 finalized:[/green] {len(aligned_doc.lines)} aligned lines.")
            else:
                _print_sharded_gate(
                    "Stage 2 Diff Adjudication", diff_manifest, done_refs, pending_refs, episode, scope_flag
                )
                return {
                    "status": "paused",
                    "gate": "stage2_diff",
                    "request": str(diff_manifest),
                    "pending": [r.response_path for r in pending_refs],
                }
        elif diff_req.exists() and _is_fresh(diff_req, wx_path) and _is_fresh(diff_resp, diff_req):
            aligned_doc = apply_diff(episode, cfg)
            console.print(f"[green]Stage 2 finalized:[/green] {len(aligned_doc.lines)} aligned lines.")
        else:
            aligned_doc, req_path = prepare_diff(
                episode, cfg, srt_path=srt, llm_backend_override=llm_backend
            )
            if req_path is not None:
                if req_path.name == PROOFREAD_REQUEST:
                    return _proofread_gate()
                if req_path.name.endswith("_manifest.json"):
                    _, done_refs, pending_refs = _inspect_sharded_gate(req_path, wx_path)
                    _print_sharded_gate(
                        "Stage 2 Diff Adjudication", req_path, done_refs, pending_refs, episode, scope_flag
                    )
                    return {
                        "status": "paused",
                        "gate": "stage2_diff",
                        "request": str(req_path),
                        "pending": [r.response_path for r in pending_refs],
                    }
                console.print(
                    f"[cyan]GATE — Stage 2 Diff Adjudication:[/cyan]\n"
                    f"  Request : {req_path}\n"
                    f"  Prompt  : {cfg.prompts_dir / 'diff_adjudicator.md'}\n"
                    f"  Output  : {diff_resp}\n"
                    f"  Resume  : uv run fr-pipe run -e {episode}{scope_flag}"
                )
                return {"status": "paused", "gate": "stage2_diff", "request": str(req_path)}
            console.print(f"[green]Stage 2 complete ({len(aligned_doc.lines)} lines).[/green]")

    # Stage 3: Best-effort maturity sync + Lemmatization + MWE Extraction + Dual-Mode Filtering
    cands_path = work_dir / "candidates.json"
    if not _is_fresh(cands_path, aligned_path):
        mwe_manifest = tasks_dir / "stage3_mwe_manifest.json"
        mwe_req = tasks_dir / "stage3_mwe_request.json"
        mwe_resp = tasks_dir / "stage3_mwe_response.json"
        m_fresh, done_refs, pending_refs = _inspect_sharded_gate(mwe_manifest, aligned_path)
        if m_fresh:
            if not pending_refs:
                cands_doc = apply_filter(episode, cfg, chunk_idx=chunk, mode_override=mode)
                console.print(
                    f"[green]Stage 3 complete ({cands_doc.mode}):[/green] {len(cands_doc.candidates)} candidate(s)."
                )
            else:
                _print_sharded_gate(
                    "Stage 3 MWE Extraction", mwe_manifest, done_refs, pending_refs, episode, scope_flag
                )
                return {
                    "status": "paused",
                    "gate": "stage3_mwe",
                    "request": str(mwe_manifest),
                    "pending": [r.response_path for r in pending_refs],
                }
        elif mwe_req.exists() and _is_fresh(mwe_req, aligned_path) and _is_fresh(mwe_resp, mwe_req):
            cands_doc = apply_filter(episode, cfg, chunk_idx=chunk, mode_override=mode)
            console.print(
                f"[green]Stage 3 complete ({cands_doc.mode}):[/green] {len(cands_doc.candidates)} candidate(s)."
            )
        else:
            if AnkiConnectClient(cfg.anki.ankiconnect_url).is_reachable():
                try:
                    sres = sync_known_from_anki(cfg)
                    console.print(
                        f"[green]Anki maturity sync:[/green] Media +{sres['media_promoted']}, "
                        f"Tutoring +{sres['tutoring_promoted']}"
                    )
                except AnkiConnectError:
                    pass
            _analysis, req_path = prepare_filter(
                episode, cfg, mode_override=mode, llm_backend_override=llm_backend
            )
            if req_path is not None:
                if req_path.name.endswith("_manifest.json"):
                    _, done_refs, pending_refs = _inspect_sharded_gate(req_path, aligned_path)
                    _print_sharded_gate(
                        "Stage 3 MWE Extraction", req_path, done_refs, pending_refs, episode, scope_flag
                    )
                    return {
                        "status": "paused",
                        "gate": "stage3_mwe",
                        "request": str(req_path),
                        "pending": [r.response_path for r in pending_refs],
                    }
                console.print(
                    f"[cyan]GATE — Stage 3 MWE Extraction:[/cyan]\n"
                    f"  Request : {req_path}\n"
                    f"  Prompt  : {cfg.prompts_dir / 'mwe_extractor.md'}\n"
                    f"  Output  : {mwe_resp}\n"
                    f"  Resume  : uv run fr-pipe run -e {episode}{scope_flag}"
                )
                return {"status": "paused", "gate": "stage3_mwe", "request": str(req_path)}
            cands_doc = apply_filter(episode, cfg, chunk_idx=chunk, mode_override=mode)
            console.print(
                f"[green]Stage 3 complete ({cands_doc.mode}):[/green] {len(cands_doc.candidates)} candidate(s)."
            )

    # Stage 4: Guide + Full English Translations + Curation Gate (monolithic or axis-split sharded)
    guide_manifest = tasks_dir / f"stage4_guide_{suf}_manifest.json"
    guide_req = tasks_dir / f"stage4_guide_{suf}_request.json"
    guide_resp = tasks_dir / f"stage4_guide_{suf}_response.json"
    queue_path = curation_dir / f"review_queue_{suf}.yaml"
    approved_path = curation_dir / f"approved_cards_{suf}.json"

    if not _is_fresh(queue_path, cands_path):
        m_fresh, done_refs, pending_refs = _inspect_sharded_gate(guide_manifest, cands_path)
        if m_fresh:
            if not pending_refs:
                md_path, queue_path = apply_guide(episode, scope_idx, cfg)
                console.print(f"[green]Stage 4 guide ready:[/green] {md_path}")
            else:
                _print_sharded_gate(
                    "Stage 4 Guide (Axis-Split Overview + Card Shards)",
                    guide_manifest,
                    done_refs,
                    pending_refs,
                    episode,
                    scope_flag,
                )
                return {
                    "status": "paused",
                    "gate": "stage4_guide",
                    "request": str(guide_manifest),
                    "pending": [r.response_path for r in pending_refs],
                }
        elif guide_req.exists() and _is_fresh(guide_req, cands_path) and _is_fresh(guide_resp, guide_req):
            md_path, queue_path = apply_guide(episode, scope_idx, cfg)
            console.print(f"[green]Stage 4 guide ready:[/green] {md_path}")
        else:
            req_path = prepare_guide(episode, scope_idx, cfg, llm_backend_override=llm_backend)
            if req_path is not None:
                if req_path.name.endswith("_manifest.json"):
                    _, done_refs, pending_refs = _inspect_sharded_gate(req_path, cands_path)
                    _print_sharded_gate(
                        "Stage 4 Guide (Axis-Split Overview + Card Shards)",
                        req_path,
                        done_refs,
                        pending_refs,
                        episode,
                        scope_flag,
                    )
                    return {
                        "status": "paused",
                        "gate": "stage4_guide",
                        "request": str(req_path),
                        "pending": [r.response_path for r in pending_refs],
                    }
                console.print(
                    f"[cyan]GATE — Stage 4 Guide & Full English Translations:[/cyan]\n"
                    f"  Request : {req_path}\n"
                    f"  Prompt  : {cfg.prompts_dir / 'guide_and_gloss.md'}\n"
                    f"  Output  : {guide_resp}\n"
                    f"  Resume  : uv run fr-pipe run -e {episode}{scope_flag}"
                )
                return {"status": "paused", "gate": "stage4_guide", "request": str(req_path)}

    if not _is_fresh(approved_path, queue_path):
        if from_yaml or approve_all:
            run_curation(episode, scope_idx, cfg, approve_all=approve_all, from_yaml=from_yaml)
        else:
            console.print(
                f"[cyan]GATE — Stage 4c Human Curation:[/cyan]\n"
                f"  Review queue : {queue_path}\n"
                f"  Approve YAML : uv run fr-pipe run -e {episode}{scope_flag} --from-yaml\n"
                f"  Approve all  : uv run fr-pipe run -e {episode}{scope_flag} --approve-all\n"
                f"  Interactive  : uv run fr-pipe curate -e {episode}{scope_flag}"
            )
            return {"status": "paused", "gate": "stage4_curate", "queue": str(queue_path)}

    # Stage 5: Local Media Slicing, Stills, SlowAudio, Condensed Track & Episode Workbook
    approved_doc, line_audio_map, condensed_path = build_chunk_media(
        episode,
        scope_idx,
        cfg,
        source_video=video,
        build_condensed=condensed,
        slow_tts_mode=slow_tts_mode,
    )
    scene_html, index_html = build_scene_reader(episode, scope_idx, cfg, line_audio_map=line_audio_map)
    console.print(
        f"[green]Stage 5 complete:[/green] {len(approved_doc.cards)} cards, workbook -> {scene_html}"
        + (f", condensed -> {condensed_path}" if condensed_path else "")
    )

    # Stage 6: Automatic AnkiConnect + AnkiWeb sync (with .apkg fallback)
    if do_export:
        did_live = False
        try:
            sres = sync_known_from_anki(cfg)
            console.print(
                f"[green]Anki maturity sync:[/green] Media +{sres['media_promoted']}, "
                f"Tutoring +{sres['tutoring_promoted']}"
            )
            res = export_chunk_ankiconnect(
                episode, scope_idx, cfg, deck_name=deck, card_mode=card_mode, allow_mode_change=allow_mode_change
            )
            did_live = True
            web_note = " · AnkiWeb synced" if res.get("ankiweb_synced") else ""
            upd_note = f", updated={res['updated']}" if res.get("updated") else ""
            console.print(
                f"[green]AnkiConnect export complete ({card_mode} → {deck}):[/green] added={res['added']}{upd_note}, "
                f"skipped={res['skipped']}{_export_problems(res)}{web_note}"
            )
        except AnkiUnreachableError as exc:
            console.print(f"[yellow]{exc} — falling back to portable .apkg export.[/yellow]")
            apkg = True
        if apkg or not did_live:
            apkg_path = export_chunk_apkg(
                episode, scope_idx, cfg, deck_name=deck, card_mode=card_mode, allow_mode_change=allow_mode_change
            )
            console.print(f"[green]Portable Anki package written ({card_mode} → {deck}):[/green] {apkg_path}")

    console.print(f"[bold green]Done![/bold green] Preview with: uv run fr-pipe serve -e {episode} --open")
    return {"status": "complete", "workbook": str(index_html)}


@app.command()
@_guarded
def run(
    episode: str = typer.Option(..., "--episode", "-e", help="Episode or movie identifier, e.g. lupin_s01e02"),
    video: Optional[Path] = typer.Option(None, "--video", "-v", help="Optional video/audio path (.mkv/.mp4/.m4a/.mp3; auto-detected in episodes/<ep>/raw/ if omitted)"),
    srt: Optional[Path] = typer.Option(None, "--srt", help="Optional external French .srt file"),
    chunk: Optional[int] = typer.Option(None, "--chunk", "-c", help="Optional single chunk (1..N); omit for the whole episode/movie"),
    mode: Optional[Literal["bridge_a1_a2", "strict_i_plus_1"]] = typer.Option(None, "--mode"),
    backend: Optional[Literal["mlx_local", "colab_cli"]] = typer.Option(None, "--backend"),
    llm_backend: Optional[Literal["agent_handoff", "mlx_local", "colab_cli"]] = typer.Option(None, "--llm-backend"),
    start_offset: Optional[float] = typer.Option(None, "--start-offset"),
    approve_all: bool = typer.Option(False, "--approve-all", help="Approve all curated candidates without pausing"),
    from_yaml: bool = typer.Option(False, "--from-yaml", help="Apply decisions saved in curation/review_queue_*.yaml"),
    condensed: bool = typer.Option(True, "--condensed/--no-condensed"),
    do_export: bool = typer.Option(True, "--export/--no-export", help="Run Stage 6 Anki export automatically"),
    apkg: bool = typer.Option(False, "--apkg", help="Also emit portable .apkg alongside AnkiConnect"),
    deck: Optional[str] = typer.Option(None, "--deck", help="Anki deck override (remembered per episode)"),
    card_mode: Optional[Literal["1mode", "3mode"]] = typer.Option(
        None, "--card-mode", help="Anki card template mode ('1mode' or '3mode'; remembered per episode)"
    ),
    slow_tts_mode: Optional[Literal["spoken_reduction", "all", "off"]] = typer.Option(
        None, "--slow-tts-mode", help="SlowAudio mode ('spoken_reduction', 'all', or 'off'; remembered per episode)"
    ),
    allow_mode_change: bool = typer.Option(
        False, "--allow-mode-change", help="Allow switching card mode after an earlier export"
    ),
) -> None:
    """Resumable single-command runner: advances all ready stages and pauses only at LLM or curation gates."""
    cfg = load_config()
    run_episode_pipeline(
        episode,
        cfg,
        video=video,
        srt=srt,
        chunk=chunk,
        mode=mode,
        backend=backend,
        llm_backend=llm_backend,
        start_offset=start_offset,
        approve_all=approve_all,
        from_yaml=from_yaml,
        condensed=condensed,
        do_export=do_export,
        apkg=apkg,
        deck=deck,
        card_mode=card_mode,
        slow_tts_mode=slow_tts_mode,
        allow_mode_change=allow_mode_change,
    )


@app.command()
def serve(
    episode: Optional[str] = typer.Option(None, "--episode", "-e", help="Optional episode ID to highlight/open directly"),
    port: int = typer.Option(8766, "--port", "-p"),
    open_browser: bool = typer.Option(False, "--open/--no-open", help="Open the preview URL automatically in your browser"),
) -> None:
    """Serve the workspace pages on 127.0.0.1 (Hub, Sessions, Public Notes & Local Episode Workbooks)."""
    cfg = load_config()
    serve_episode_reader(episode, cfg, port=port, open_browser=open_browser)


@app.command()
def status(
    episode: Optional[str] = typer.Option(None, "--episode", "-e", help="Inspect a single episode or all episodes"),
) -> None:
    """Show SQLite vocabulary ledger stats and per-episode pipeline progress."""
    cfg = load_config()
    db = LedgerDB(cfg.db_path)
    stats = db.lemma_stats()
    console.print(
        f"[bold]Vocabulary Ledger ({cfg.db_path.name}):[/bold] "
        f"known={stats['known']} · learning={stats['learning']} · ignored={stats['ignored']}"
    )
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT episode_id, asr_backend, chunk_count, status FROM episodes"
        ).fetchall()
    db_meta = {r["episode_id"]: r for r in rows}

    ep_dirs = (
        [cfg.episode_dir(episode)]
        if episode
        else (sorted(cfg.episodes_dir.iterdir()) if cfg.episodes_dir.exists() else [])
    )
    tbl = Table(title="Episodes")
    for col in ("Episode", "ASR", "Diffed", "Candidates", "Approved", "Workbook", "DB Status"):
        tbl.add_column(col)
    for ep_dir in ep_dirs:
        if not ep_dir.is_dir():
            continue
        w = ep_dir / "work"
        c = ep_dir / "curation"
        o = ep_dir / "output"
        meta = db_meta.get(ep_dir.name)
        tbl.add_row(
            ep_dir.name,
            "✓" if (w / "whisperx.json").exists() else "—",
            "✓" if (w / "aligned_lines.json").exists() else "—",
            "✓" if (w / "candidates.json").exists() else "—",
            "✓" if (c / "approved_cards_episode.json").exists() else "—",
            "✓" if (o / "index.html").exists() else "—",
            meta["status"] if meta is not None else "—",
        )
    console.print(tbl)


if __name__ == "__main__":
    app()
