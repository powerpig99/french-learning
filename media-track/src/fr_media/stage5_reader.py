"""Stage 5b: Local interactive HTML Episode/Scene Workbook builder and localhost preview server."""

from __future__ import annotations

import functools
import http.server
import json
import shutil
import socketserver
import webbrowser
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from rich.console import Console

from fr_media.config import PipelineConfig
from fr_media.models import (
    AlignedEpisodeDocument,
    ApprovedCardsDocument,
    CandidatesDocument,
    GuideTaskResponse,
)
from fr_media.stage4_guide import format_timestamp, scope_suffix

console = Console()


def build_scene_reader(
    episode_id: str,
    chunk_idx: int,
    cfg: PipelineConfig,
    *,
    line_audio_map: dict[str, str] | None = None,
) -> tuple[Path, Path]:
    """
    Render local interactive Episode Workbook HTML.
    - chunk_idx == 0 (whole episode): writes output/episode_workbook.html AND sets output/index.html
      directly to the unified Episode Workbook (with Act 1..N filter pills inside).
    - chunk_idx >= 1 (single chunk): writes output/scene_reader_chunkNN.html and updates output/index.html hub.
    """
    ep_dir = cfg.episode_dir(episode_id)
    work_dir = ep_dir / "work"
    curation_dir = ep_dir / "curation"
    output_dir = ep_dir / "output"
    media_dir = output_dir / "media"
    output_dir.mkdir(parents=True, exist_ok=True)

    reader_tpl_dir = cfg.templates_dir / "reader"
    for asset in ("reader.css", "reader.js"):
        shutil.copy2(reader_tpl_dir / asset, output_dir / asset)

    suf = scope_suffix(chunk_idx)
    is_whole_episode = chunk_idx == 0

    aligned = AlignedEpisodeDocument.model_validate_json(
        (work_dir / "aligned_lines.json").read_text(encoding="utf-8")
    )
    guide_path = work_dir / f"guide_{suf}.json"
    if guide_path.exists():
        guide = GuideTaskResponse.model_validate_json(guide_path.read_text(encoding="utf-8"))
    else:
        guide = GuideTaskResponse(
            episode_id=episode_id,
            chunk_idx=chunk_idx,
            scene_title=f"{episode_id} — Full Episode" if is_whole_episode else f"{episode_id} — Chunk {chunk_idx:02d}",
            scene_summary="Local episode transcript and approved Anki targets.",
        )

    approved_path = curation_dir / f"approved_cards_{suf}.json"
    approved_doc = (
        ApprovedCardsDocument.model_validate_json(approved_path.read_text(encoding="utf-8"))
        if approved_path.exists()
        else ApprovedCardsDocument(episode_id=episode_id, chunk_idx=chunk_idx, cards=[])
    )
    cards_by_line = {c.line_id: c for c in approved_doc.cards}

    cands_path = work_dir / "candidates.json"
    learner_mode = (
        CandidatesDocument.model_validate_json(cands_path.read_text(encoding="utf-8")).mode
        if cands_path.exists()
        else cfg.nlp.mode
    )

    scope_lines = list(aligned.lines) if is_whole_episode else [ln for ln in aligned.lines if ln.chunk_idx == chunk_idx]
    lines_by_id = {ln.line_id: ln for ln in scope_lines}
    rows = []
    row_by_line_id: dict[str, dict] = {}
    for ln in scope_lines:
        card = cards_by_line.get(ln.line_id)
        native_fn = (line_audio_map or {}).get(ln.line_id)
        if not native_fn and (media_dir / f"{ln.line_id}.mp3").exists():
            native_fn = f"{ln.line_id}.mp3"
        elif not native_fn and card and card.audio_file:
            native_fn = card.audio_file

        slow_rel = (
            f"media/{card.slow_audio_file}"
            if (card and card.slow_audio_file and (media_dir / card.slow_audio_file).exists())
            else ""
        )
        shot_rel = (
            f"media/{card.screenshot_file}"
            if (card and card.screenshot_file and (media_dir / card.screenshot_file).exists())
            else ""
        )
        row = {
            "line": ln,
            "timestamp": format_timestamp(ln.start),
            "card": card,
            "native_audio": f"media/{native_fn}" if native_fn else "",
            "slow_audio": slow_rel,
            "screenshot": shot_rel,
        }
        rows.append(row)
        row_by_line_id[ln.line_id] = row

    card_rows = []
    recall_payload = []
    for idx_c, card in enumerate(approved_doc.cards, start=1):
        linked = row_by_line_id.get(card.line_id)
        native_rel = (
            linked["native_audio"]
            if linked and linked["native_audio"]
            else (f"media/{card.audio_file}" if card.audio_file and (media_dir / card.audio_file).exists() else "")
        )
        slow_rel = (
            f"media/{card.slow_audio_file}"
            if card.slow_audio_file and (media_dir / card.slow_audio_file).exists()
            else ""
        )
        shot_rel = (
            f"media/{card.screenshot_file}"
            if card.screenshot_file and (media_dir / card.screenshot_file).exists()
            else ""
        )
        ts = format_timestamp(card.start)
        card_rows.append(
            {
                "num": idx_c,
                "card": card,
                "timestamp": ts,
                "native_audio": native_rel,
                "slow_audio": slow_rel,
                "screenshot": shot_rel,
            }
        )
        recall_payload.append(
            {
                "card_id": card.card_id,
                "num": idx_c,
                "chunk_idx": card.chunk_idx,
                "timestamp": ts,
                "target_display": card.target_display or card.target_lemma,
                "sentence_verbatim": card.sentence_verbatim,
                "sentence_verbatim_html": card.sentence_verbatim_html or card.sentence_verbatim,
                "sentence_standard": card.sentence_standard if card.sentence_standard != card.sentence_verbatim else "",
                "sentence_translation": card.sentence_translation,
                "gloss": card.gloss,
                "phonetic_note": card.phonetic_note,
                "native_audio": native_rel,
                "slow_audio": slow_rel,
                "screenshot": shot_rel,
                "is_mwe": card.is_mwe,
                "has_spoken_reduction": card.has_spoken_reduction,
            }
        )

    footnote_rows = []
    for fn in guide.footnotes:
        ln = lines_by_id.get(fn.line_id) if fn.line_id else None
        linked = row_by_line_id.get(fn.line_id) if fn.line_id else None
        footnote_rows.append(
            {
                "expression": fn.expression,
                "meaning": fn.meaning,
                "line_id": fn.line_id,
                "chunk_idx": ln.chunk_idx if ln else 0,
                "timestamp": format_timestamp(ln.start) if ln else "",
                "line_verbatim": ln.adjudicated_verbatim if ln else "",
                "line_standard": (ln.standard_written if ln and ln.standard_written != ln.adjudicated_verbatim else ""),
                "native_audio": linked["native_audio"] if linked else "",
            }
        )

    # Build Act metadata for Act 1..N filter pills & Episode Brief roadmap
    act_summary_map = {a.chunk_idx: a for a in guide.act_summaries}
    act_ids = sorted({ln.chunk_idx for ln in scope_lines})
    acts = []
    for aid in act_ids:
        a_lines = [ln for ln in scope_lines if ln.chunk_idx == aid]
        a_cards = [c for c in approved_doc.cards if c.chunk_idx == aid]
        a_reds = sum(1 for ln in a_lines if ln.diff_type == "spoken_reduction" or ln.reduction_notes)
        a_meta = act_summary_map.get(aid)
        acts.append(
            {
                "chunk_idx": aid,
                "span": f"{format_timestamp(a_lines[0].start)} – {format_timestamp(a_lines[-1].end)}" if a_lines else "",
                "title": a_meta.title if a_meta else f"Act {aid}",
                "summary": a_meta.summary if a_meta else "",
                "line_count": len(a_lines),
                "card_count": len(a_cards),
                "reduction_count": a_reds,
            }
        )

    chunk_span = ""
    if scope_lines:
        chunk_span = f"{format_timestamp(scope_lines[0].start)} – {format_timestamp(scope_lines[-1].end)}"
    reduction_count = sum(1 for ln in scope_lines if ln.diff_type == "spoken_reduction" or ln.reduction_notes)

    env = Environment(
        loader=FileSystemLoader(str(reader_tpl_dir)),
        autoescape=select_autoescape(["html", "xml"]),
    )
    scene_tpl = env.get_template("scene_reader.html")
    condensed_rel = "condensed.mp3" if (output_dir / "condensed.mp3").exists() else ""
    is_audio_only = bool(card_rows) and not any(r["screenshot"] for r in card_rows)
    html_text = scene_tpl.render(
        episode_id=episode_id,
        chunk_idx=chunk_idx,
        is_whole_episode=is_whole_episode,
        is_audio_only=is_audio_only,
        chunk_span=chunk_span,
        learner_mode=learner_mode,
        scene_title=guide.scene_title,
        scene_summary=guide.scene_summary,
        condensed_audio=condensed_rel,
        md_file=f"companion_guide_{suf}.md",
        acts=acts,
        lines=rows,
        cards=card_rows,
        cards_json=json.dumps(recall_payload, ensure_ascii=False),
        approved_count=len(approved_doc.cards),
        reduction_count=reduction_count,
        grammar_notes=guide.grammar_notes,
        footnotes=footnote_rows,
    )

    if is_whole_episode:
        scene_html_path = output_dir / "episode_workbook.html"
        scene_html_path.write_text(html_text, encoding="utf-8")
        index_path = output_dir / "index.html"
        index_path.write_text(html_text, encoding="utf-8")
        return scene_html_path, index_path

    scene_html_path = output_dir / f"scene_reader_chunk{chunk_idx:02d}.html"
    scene_html_path.write_text(html_text, encoding="utf-8")

    # Rebuild episode index.html listing every generated chunk
    chunks_summary = []
    for html_file in sorted(output_dir.glob("scene_reader_chunk*.html")):
        suffix = html_file.stem.replace("scene_reader_chunk", "")
        if not suffix.isdigit():
            continue
        c_num = int(suffix)
        g_file = work_dir / f"guide_chunk{c_num:02d}.json"
        a_file = curation_dir / f"approved_cards_chunk{c_num:02d}.json"
        g_obj = GuideTaskResponse.model_validate_json(g_file.read_text(encoding="utf-8")) if g_file.exists() else None
        a_obj = ApprovedCardsDocument.model_validate_json(a_file.read_text(encoding="utf-8")) if a_file.exists() else None
        chunks_summary.append(
            {
                "chunk_idx": c_num,
                "scene_title": g_obj.scene_title if g_obj else f"Chunk {c_num:02d}",
                "scene_summary": g_obj.scene_summary if g_obj else "",
                "card_count": len(a_obj.cards) if a_obj else 0,
                "html_file": html_file.name,
                "md_file": f"companion_guide_chunk{c_num:02d}.md",
            }
        )

    index_tpl = env.get_template("episode_index.html")
    index_path = output_dir / "index.html"
    index_path.write_text(
        index_tpl.render(
            episode_id=episode_id,
            condensed_audio=condensed_rel,
            chunks=chunks_summary,
        ),
        encoding="utf-8",
    )
    return scene_html_path, index_path


def serve_episode_reader(
    episode_id: str | None,
    cfg: PipelineConfig,
    *,
    port: int = 8766,
    open_browser: bool = False,
) -> None:
    """
    Serve the full workspace root on 127.0.0.1 so Root Hub, Tutoring Workbooks,
    public Media Notes, and every private local Episode Workbook share one local HTTP origin
    (avoiding Safari's file:// sandbox restrictions).
    """
    serve_root = cfg.repo_root
    if episode_id:
        ep_out = cfg.episode_dir(episode_id) / "output"
        if not ep_out.exists():
            raise FileNotFoundError(f"Output directory not found: {ep_out}. Run `build-media` or `run` first.")

    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(serve_root))
    socketserver.TCPServer.allow_reuse_address = True
    base = f"http://127.0.0.1:{port}"
    target_url = (
        f"{base}/media-track/episodes/{episode_id}/output/index.html"
        if episode_id
        else f"{base}/index.html"
    )

    with socketserver.TCPServer(("127.0.0.1", port), handler) as httpd:
        console.print(f"[green]Local Workspace Preview Server ({serve_root}) — Ctrl+C to stop[/green]")
        console.print(f"  • Course Hub & Public Notes : {base}/index.html")
        if cfg.episodes_dir.exists():
            for ep_dir in sorted(cfg.episodes_dir.iterdir()):
                idx_file = ep_dir / "output" / "index.html"
                if idx_file.exists():
                    console.print(
                        f"  • Local Episode ({ep_dir.name}) : "
                        f"{base}/media-track/episodes/{ep_dir.name}/output/index.html"
                    )
        if open_browser:
            webbrowser.open(target_url)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            console.print("\n[yellow]Local preview server stopped.[/yellow]")
