"""Stage 4: Companion Guide generation, Markdown rendering, and interactive curation gate."""

from __future__ import annotations

import html
import re
from pathlib import Path

import yaml
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt
from rich.table import Table

from fr_media.backup import DataSafetyError, auto_snapshot, safe_write_text
from fr_media.config import PipelineConfig
from fr_media.db import LedgerDB
from fr_media.llm import (
    cleanup_stale_task_files,
    dispatch_or_prepare_task,
    load_validated_response,
    split_balanced,
)
from fr_media.models import (
    AlignedEpisodeDocument,
    AlignedLine,
    ApprovedCard,
    ApprovedCardsDocument,
    CandidatesDocument,
    CardCandidate,
    CardEnrichment,
    GuideActSpan,
    GuideCardShardItem,
    GuideCardShardPayload,
    GuideCardShardResponse,
    GuideFootnoteInput,
    GuideOverviewPayload,
    GuideOverviewResponse,
    GuideTaskCard,
    GuideTaskLine,
    GuideTaskPayload,
    GuideTaskResponse,
    Stage4GuideManifest,
    TaskShardRef,
)

console = Console()
_HTML_TAG_RE = re.compile(r"<[^>]+>")


def validate_verbatim_html(sentence_verbatim: str, sentence_verbatim_html: str, card_id: str) -> str:
    """
    Verify LLM-authored sentence_verbatim_html preserves sentence_verbatim verbatim once HTML tags
    are stripped (preventing silent word drops or rewrites in Stage 5 Reader & Stage 6 Anki).
    """
    plain_verbatim = " ".join((sentence_verbatim or "").split())
    plain_html = " ".join(html.unescape(_HTML_TAG_RE.sub("", sentence_verbatim_html or "")).split())
    if plain_html != plain_verbatim:
        raise ValueError(
            f"stage4 guide response altered verbatim text on {card_id}: "
            f"sentence_verbatim_html={plain_html!r} vs sentence_verbatim={plain_verbatim!r}"
        )
    return sentence_verbatim_html


def scope_suffix(chunk_idx: int) -> str:
    """Return 'episode' for whole-episode scope (chunk_idx == 0) or 'chunkNN'."""
    return "episode" if chunk_idx == 0 else f"chunk{chunk_idx:02d}"


def format_timestamp(sec: float) -> str:
    total = max(0, int(sec))
    mins, secs = divmod(total, 60)
    hrs, mins = divmod(mins, 60)
    return f"{hrs:02d}:{mins:02d}:{secs:02d}" if hrs else f"{mins:02d}:{secs:02d}"


def _read_approved(path: Path) -> list[ApprovedCard]:
    if not path.exists():
        return []
    try:
        return ApprovedCardsDocument.model_validate_json(path.read_text(encoding="utf-8")).cards
    except ValueError as exc:
        raise DataSafetyError(
            f"Cannot read previously approved cards in {path}. Fix it or restore a copy from "
            f"{path.parent / 'backups'} before continuing: {exc}"
        ) from exc


def _load_preserved_cards(ep_dir: Path, chunk_idx: int) -> list[ApprovedCard]:
    """
    Collect cards already approved for this scope, keeping their exact card_ids.
    Stage 3 skips every approved line in the episode, so cards approved under an
    overlapping scope (per-chunk <-> whole episode) are carried forward too.
    """
    curation_dir = ep_dir / "curation"
    if not curation_dir.exists():
        return []
    own = curation_dir / f"approved_cards_{scope_suffix(chunk_idx)}.json"
    if chunk_idx == 0:
        others = sorted(curation_dir.glob("approved_cards_chunk*.json"))
    else:
        others = [curation_dir / "approved_cards_episode.json"]

    preserved: dict[str, ApprovedCard] = {c.card_id: c for c in _read_approved(own)}
    own_mtime = own.stat().st_mtime if own.exists() else None
    for p in others:
        if not p.exists():
            continue
        # An older overlapping file is superseded by this scope's own decisions.
        if own_mtime is not None and p.stat().st_mtime <= own_mtime:
            continue
        for c in _read_approved(p):
            if (chunk_idx == 0 or c.chunk_idx == chunk_idx) and c.card_id not in preserved:
                preserved[c.card_id] = c
    return sorted(preserved.values(), key=lambda c: (c.start, c.card_id))


def _resolve_scope_candidates(
    ep_dir: Path, cands_doc: CandidatesDocument, chunk_idx: int
) -> tuple[list[CardCandidate], dict[str, ApprovedCard]]:
    """
    Return the ordered candidates for this scope plus any carried-forward approved cards.
    Previously approved cards win over newly filtered candidates (deduped by card_id and line_id).
    """
    scoped = [c for c in cands_doc.candidates if chunk_idx == 0 or c.chunk_idx == chunk_idx]
    preserved_list = _load_preserved_cards(ep_dir, chunk_idx)
    if chunk_idx > 0 and not preserved_list:
        return scoped, {}

    preserved_by_id = {c.card_id: c for c in preserved_list}
    seen_cids = set(preserved_by_id.keys())
    seen_lids = {c.line_id for c in preserved_list}

    merged: list[CardCandidate] = [
        CardCandidate(**{k: getattr(c, k) for k in CardCandidate.model_fields})
        for c in preserved_list
    ]
    for cand in scoped:
        if cand.card_id in seen_cids or cand.line_id in seen_lids:
            continue
        seen_cids.add(cand.card_id)
        seen_lids.add(cand.line_id)
        merged.append(cand)
    merged.sort(key=lambda c: (c.start, c.card_id))
    return merged, preserved_by_id


def _needs_enrichment(card: ApprovedCard) -> bool:
    return not (card.sentence_translation.strip() and card.gloss.strip())


def _previous_rejections(queue_path: Path) -> dict[tuple[str, str], str]:
    """Map (line text, target lemma) to an earlier 'skip'/'known' decision in this queue."""
    if not queue_path.exists():
        return {}
    try:
        rows = (yaml.safe_load(queue_path.read_text(encoding="utf-8")) or {}).get("cards") or []
    except (yaml.YAMLError, AttributeError):
        return {}
    out: dict[tuple[str, str], str] = {}
    for row in rows:
        dec = str(row.get("decision", "")).strip().lower()
        dec = {"n": "skip", "k": "known"}.get(dec, dec)
        if dec in ("skip", "known") and row.get("sentence_verbatim"):
            out[(str(row["sentence_verbatim"]), str(row.get("target_lemma", "")))] = dec
    return out


def _build_line_context(
    line_id: str,
    lines: list[AlignedLine],
    line_pos: dict[str, int],
    radius: int = 2,
) -> tuple[str, str]:
    """Return formatted (prev_context, next_context) dialogue lines around line_id."""
    idx = line_pos.get(line_id)
    if idx is None:
        return "", ""

    def _fmt(slice_lines: list[AlignedLine]) -> str:
        parts = [
            (f"[{ln.speaker}] {ln.adjudicated_verbatim}" if ln.speaker else ln.adjudicated_verbatim)
            for ln in slice_lines
        ]
        return " / ".join(parts)

    prev_ctx = _fmt(lines[max(0, idx - radius) : idx])
    next_ctx = _fmt(lines[idx + 1 : min(len(lines), idx + 1 + radius)])
    return prev_ctx, next_ctx


def _build_act_spans(
    scope_lines: list[AlignedLine], scope_cands: list[CardCandidate]
) -> list[GuideActSpan]:
    act_ids = sorted({ln.chunk_idx for ln in scope_lines})
    spans: list[GuideActSpan] = []
    for aid in act_ids:
        a_lines = [ln for ln in scope_lines if ln.chunk_idx == aid]
        a_cands = [c for c in scope_cands if c.chunk_idx == aid]
        span_str = f"{format_timestamp(a_lines[0].start)} – {format_timestamp(a_lines[-1].end)}" if a_lines else ""
        spans.append(
            GuideActSpan(
                chunk_idx=aid,
                span=span_str,
                line_count=len(a_lines),
                card_count=len(a_cands),
            )
        )
    return spans


def prepare_guide(
    episode_id: str,
    chunk_idx: int,
    cfg: PipelineConfig,
    *,
    llm_backend_override: str | None = None,
) -> Path | None:
    """
    Build Stage 4 Companion Guide + Full Translation + Gloss task payload (chunk_idx=0 for whole title).
    When candidate count exceeds `cfg.llm.guide_card_shard_threshold` (default 80), axis-splits into
    1 macro overview task + balanced 60–80 card enrichment shards tracked via stage4_guide_<suf>_manifest.json.
    """
    ep_dir = cfg.episode_dir(episode_id)
    work_dir = ep_dir / "work"
    aligned = AlignedEpisodeDocument.model_validate_json(
        (work_dir / "aligned_lines.json").read_text(encoding="utf-8")
    )
    cands_doc = CandidatesDocument.model_validate_json(
        (work_dir / "candidates.json").read_text(encoding="utf-8")
    )

    if chunk_idx == 0:
        scope_lines = list(aligned.lines)
        scope_go = list(cands_doc.guide_only)
    else:
        scope_lines = [ln for ln in aligned.lines if ln.chunk_idx == chunk_idx]
        scope_go = [g for g in cands_doc.guide_only if g.chunk_idx == chunk_idx]

    all_cands, preserved = _resolve_scope_candidates(ep_dir, cands_doc, chunk_idx)
    # Fully enriched approved cards are reused as-is; only ask for what is missing.
    scope_cands = [
        c for c in all_cands if c.card_id not in preserved or _needs_enrichment(preserved[c.card_id])
    ]
    if preserved:
        console.print(
            f"[cyan]Keeping {len(preserved)} previously approved card(s); "
            f"{len(scope_cands)} card(s) need enrichment.[/cyan]"
        )

    suf = scope_suffix(chunk_idx)
    tasks_dir = work_dir / "tasks"
    request_path = tasks_dir / f"stage4_guide_{suf}_request.json"
    response_path = tasks_dir / f"stage4_guide_{suf}_response.json"
    manifest_path = tasks_dir / f"stage4_guide_{suf}_manifest.json"
    prompt_path = cfg.prompts_dir / "guide_and_gloss.md"

    guide_lines = [
        GuideTaskLine(
            line_id=ln.line_id,
            chunk_idx=ln.chunk_idx,
            start=ln.start,
            end=ln.end,
            speaker=ln.speaker,
            adjudicated_verbatim=ln.adjudicated_verbatim,
            standard_written=ln.standard_written,
            diff_type=ln.diff_type,
            reduction_notes=ln.reduction_notes,
        )
        for ln in scope_lines
    ]
    guide_footnotes = [
        GuideFootnoteInput(
            line_id=g.line_id,
            chunk_idx=g.chunk_idx,
            sentence_verbatim=g.sentence_verbatim,
            target_lemma=g.target_lemma,
            target_pos=g.target_pos,
        )
        for g in scope_go
    ]

    threshold = cfg.llm.guide_card_shard_threshold
    if threshold is not None and threshold > 0 and len(scope_cands) > threshold:
        ov_prompt = cfg.prompts_dir / "guide_macro_overview.md"
        ov_req = tasks_dir / f"stage4_guide_{suf}_overview_request.json"
        ov_resp = tasks_dir / f"stage4_guide_{suf}_overview_response.json"

        ov_payload = GuideOverviewPayload(
            episode_id=episode_id,
            chunk_idx=chunk_idx,
            learner_mode=cands_doc.mode,
            prompt_file=str(ov_prompt),
            expected_response_path=str(ov_resp),
            act_spans=_build_act_spans(scope_lines, all_cands),
            lines=guide_lines,
            guide_only=guide_footnotes,
        )
        ov_auto = dispatch_or_prepare_task(
            request_payload=ov_payload,
            request_path=ov_req,
            response_path=ov_resp,
            prompt_path=ov_prompt,
            response_model=GuideOverviewResponse,
            cfg=cfg,
            backend_override=llm_backend_override,
        )
        all_auto = ov_auto is not None
        overview_ref = TaskShardRef(
            shard_idx=0,
            label="overview",
            item_count=len(guide_lines),
            prompt_file=str(ov_prompt),
            request_path=str(ov_req),
            response_path=str(ov_resp),
        )

        card_prompt = cfg.prompts_dir / "guide_card_enricher.md"
        line_pos = {ln.line_id: i for i, ln in enumerate(aligned.lines)}
        card_shards_data = split_balanced(scope_cands, threshold)
        card_refs: list[TaskShardRef] = []
        keep_files: set[Path] = {manifest_path, ov_req}

        for s_idx, shard_cands in enumerate(card_shards_data, start=1):
            s_req = tasks_dir / f"stage4_guide_{suf}_cards_shard{s_idx:02d}_request.json"
            s_resp = tasks_dir / f"stage4_guide_{suf}_cards_shard{s_idx:02d}_response.json"
            keep_files.add(s_req)
            shard_items = []
            for c in shard_cands:
                prev_ctx, next_ctx = _build_line_context(c.line_id, aligned.lines, line_pos)
                shard_items.append(
                    GuideCardShardItem(
                        card_id=c.card_id,
                        line_id=c.line_id,
                        chunk_idx=c.chunk_idx,
                        sentence_verbatim=c.sentence_verbatim,
                        sentence_standard=c.sentence_standard,
                        target_lemma=c.target_lemma,
                        target_pos=c.target_pos,
                        secondary_unknowns=c.secondary_unknowns,
                        is_mwe=c.is_mwe,
                        has_spoken_reduction=c.has_spoken_reduction,
                        reduction_notes=c.reduction_notes,
                        speaker=c.speaker,
                        prev_context=prev_ctx,
                        next_context=next_ctx,
                    )
                )
            shard_payload = GuideCardShardPayload(
                episode_id=episode_id,
                chunk_idx=chunk_idx,
                shard_idx=s_idx,
                total_shards=len(card_shards_data),
                learner_mode=cands_doc.mode,
                prompt_file=str(card_prompt),
                expected_response_path=str(s_resp),
                candidates=shard_items,
            )
            shard_auto = dispatch_or_prepare_task(
                request_payload=shard_payload,
                request_path=s_req,
                response_path=s_resp,
                prompt_path=card_prompt,
                response_model=GuideCardShardResponse,
                cfg=cfg,
                backend_override=llm_backend_override,
            )
            if shard_auto is None:
                all_auto = False
            card_refs.append(
                TaskShardRef(
                    shard_idx=s_idx,
                    label=f"cards_shard{s_idx:02d}",
                    item_count=len(shard_cands),
                    prompt_file=str(card_prompt),
                    request_path=str(s_req),
                    response_path=str(s_resp),
                )
            )

        manifest = Stage4GuideManifest(
            episode_id=episode_id,
            chunk_idx=chunk_idx,
            total_cards=len(scope_cands),
            shard_threshold=threshold,
            expected_merged_response_path=str(response_path),
            overview=overview_ref,
            card_shards=card_refs,
        )
        manifest_path.write_text(manifest.model_dump_json(indent=2), encoding="utf-8")
        cleanup_stale_task_files(
            tasks_dir,
            [
                f"stage4_guide_{suf}_request.json",
                f"stage4_guide_{suf}_cards_shard*_request.json",
            ],
            keep=keep_files,
        )
        if all_auto:
            apply_guide(episode_id, chunk_idx, cfg)
            return None
        return manifest_path

    cleanup_stale_task_files(
        tasks_dir,
        [
            f"stage4_guide_{suf}_manifest.json",
            f"stage4_guide_{suf}_overview_request.json",
            f"stage4_guide_{suf}_cards_shard*_request.json",
        ],
    )
    payload = GuideTaskPayload(
        episode_id=episode_id,
        chunk_idx=chunk_idx,
        learner_mode=cands_doc.mode,
        prompt_file=str(prompt_path),
        expected_response_path=str(response_path),
        lines=guide_lines,
        candidates=[
            GuideTaskCard(
                card_id=c.card_id,
                line_id=c.line_id,
                chunk_idx=c.chunk_idx,
                sentence_verbatim=c.sentence_verbatim,
                sentence_standard=c.sentence_standard,
                target_lemma=c.target_lemma,
                target_pos=c.target_pos,
                secondary_unknowns=c.secondary_unknowns,
                is_mwe=c.is_mwe,
                has_spoken_reduction=c.has_spoken_reduction,
                reduction_notes=c.reduction_notes,
            )
            for c in scope_cands
        ],
        guide_only=guide_footnotes,
    )

    auto_resp = dispatch_or_prepare_task(
        request_payload=payload,
        request_path=request_path,
        response_path=response_path,
        prompt_path=prompt_path,
        response_model=GuideTaskResponse,
        cfg=cfg,
        backend_override=llm_backend_override,
    )
    if auto_resp is not None:
        apply_guide(episode_id, chunk_idx, cfg)
        return None
    return request_path


def render_markdown_guide(
    episode_id: str,
    chunk_idx: int,
    guide: GuideTaskResponse,
    scope_lines: list,
    enriched_cards: list[ApprovedCard],
) -> str:
    """Render output/companion_guide_{episode|chunkNN}.md."""
    heading = (
        f"# {episode_id} — Full Episode: {guide.scene_title}"
        if chunk_idx == 0
        else f"# {episode_id} — Chunk {chunk_idx:02d}: {guide.scene_title}"
    )
    md: list[str] = [
        heading,
        "",
        "## Episode Summary" if chunk_idx == 0 else "## Scene Summary",
        "",
        guide.scene_summary.strip(),
        "",
    ]

    if guide.act_summaries:
        md += ["## Act-by-Act Map", ""]
        for act in sorted(guide.act_summaries, key=lambda a: a.chunk_idx):
            md.append(f"- **Act {act.chunk_idx:02d} — {act.title}:** {act.summary}")
        md.append("")

    md += [f"## Curated Anki Targets ({len(enriched_cards)})", ""]
    for card in enriched_cards:
        ts = format_timestamp(card.start)
        act_tag = f" · Act {card.chunk_idx:02d}" if chunk_idx == 0 else ""
        md.append(f"- **`{card.target_display}`** ({ts}{act_tag}) — {card.gloss}")
        md.append(f"  - *Spoken:* {card.sentence_verbatim}")
        if card.sentence_standard and card.sentence_standard != card.sentence_verbatim:
            md.append(f"  - *Standard:* {card.sentence_standard}")
        if card.sentence_translation:
            md.append(f"  - *English:* {card.sentence_translation}")
        if card.phonetic_note:
            md.append(f"  - *Cue:* {card.phonetic_note}")

    if guide.grammar_notes:
        md += ["", "## Spoken Patterns & Grammar Notes", ""]
        for note in guide.grammar_notes:
            md.append(f"### {note.title}")
            md.append(note.explanation)
            if note.example_verbatim:
                ex = f"- *Spoken:* {note.example_verbatim}"
                if note.example_standard and note.example_standard != note.example_verbatim:
                    ex += f" → *Standard:* {note.example_standard}"
                md.append(ex)
            md.append("")

    md += ["## Transcript (Verbatim vs. Standard)", ""]
    last_act = None
    for ln in scope_lines:
        if chunk_idx == 0 and ln.chunk_idx != last_act:
            md += [f"### Act {ln.chunk_idx:02d}", ""]
            last_act = ln.chunk_idx
        ts = format_timestamp(ln.start)
        spk = f" [{ln.speaker}]" if ln.speaker else ""
        md.append(f"- **{ts}{spk}:** {ln.adjudicated_verbatim}")
        if ln.standard_written and ln.standard_written != ln.adjudicated_verbatim:
            notes = f" — *{'; '.join(ln.reduction_notes)}*" if ln.reduction_notes else ""
            md.append(f"  - Standard: {ln.standard_written}{notes}")
        elif ln.reduction_notes:
            md.append(f"  - Register / note: *{'; '.join(ln.reduction_notes)}*")

    if guide.footnotes:
        md += ["", "## One-Line Footnotes (Guide Only — Not in Anki)", ""]
        for fn in guide.footnotes:
            md.append(f"- **{fn.expression}** — {fn.meaning}")

    md.append("")
    return "\n".join(md)


def apply_guide(episode_id: str, chunk_idx: int, cfg: PipelineConfig) -> tuple[Path, Path]:
    """Validate stage4_guide response, write Companion Guide Markdown and curation review_queue YAML."""
    ep_dir = cfg.episode_dir(episode_id)
    work_dir = ep_dir / "work"
    curation_dir = ep_dir / "curation"
    output_dir = ep_dir / "output"
    curation_dir.mkdir(parents=True, exist_ok=True)
    output_dir.mkdir(parents=True, exist_ok=True)

    suf = scope_suffix(chunk_idx)
    aligned = AlignedEpisodeDocument.model_validate_json(
        (work_dir / "aligned_lines.json").read_text(encoding="utf-8")
    )
    cands_doc = CandidatesDocument.model_validate_json(
        (work_dir / "candidates.json").read_text(encoding="utf-8")
    )
    scope_lines = list(aligned.lines) if chunk_idx == 0 else [ln for ln in aligned.lines if ln.chunk_idx == chunk_idx]
    scope_cands, preserved_by_id = _resolve_scope_candidates(ep_dir, cands_doc, chunk_idx)

    tasks_dir = work_dir / "tasks"
    manifest_path = tasks_dir / f"stage4_guide_{suf}_manifest.json"
    response_path = tasks_dir / f"stage4_guide_{suf}_response.json"
    if manifest_path.exists():
        manifest = Stage4GuideManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
        overview = load_validated_response(Path(manifest.overview.response_path), GuideOverviewResponse)
        merged_by_id: dict[str, CardEnrichment] = {}
        for shard in manifest.card_shards:
            s_req = GuideCardShardPayload.model_validate_json(Path(shard.request_path).read_text(encoding="utf-8"))
            s_resp = load_validated_response(Path(shard.response_path), GuideCardShardResponse)
            shard_by_id = {e.card_id: e for e in s_resp.card_enrichments}
            expected_ids = [c.card_id for c in s_req.candidates]
            missing_shard = [cid for cid in expected_ids if cid not in shard_by_id]
            if missing_shard:
                raise ValueError(
                    f"{Path(shard.response_path).name} is missing enrichments for {len(missing_shard)} card_id(s): "
                    f"{missing_shard[:5]}"
                )
            for cid in expected_ids:
                merged_by_id[cid] = shard_by_id[cid]
        ordered_enrichments = [merged_by_id[c.card_id] for c in scope_cands if c.card_id in merged_by_id]
        guide = GuideTaskResponse(
            episode_id=episode_id,
            chunk_idx=chunk_idx,
            scene_title=overview.scene_title,
            scene_summary=overview.scene_summary,
            act_summaries=overview.act_summaries,
            card_enrichments=ordered_enrichments,
            grammar_notes=overview.grammar_notes,
            footnotes=overview.footnotes,
        )
        response_path.write_text(guide.model_dump_json(indent=2), encoding="utf-8")
    else:
        guide = load_validated_response(response_path, GuideTaskResponse)

    enrich_by_id = {e.card_id: e for e in guide.card_enrichments}
    missing = [
        c.card_id for c in scope_cands if c.card_id not in enrich_by_id and c.card_id not in preserved_by_id
    ]
    if missing:
        raise ValueError(f"stage4 guide response missing enrichments for card_id(s): {missing[:5]}")

    queue_path = curation_dir / f"review_queue_{suf}.yaml"
    rejected_before = (
        _previous_rejections(queue_path) if (curation_dir / f"approved_cards_{suf}.json").exists() else {}
    )
    lines_by_id = {ln.line_id: ln for ln in aligned.lines}
    drifted: list[str] = []

    enriched_cards: list[ApprovedCard] = []
    review_rows: list[dict[str, object]] = []
    for cand in scope_cands:
        enr = enrich_by_id.get(cand.card_id)
        prev = preserved_by_id.get(cand.card_id)
        ts = format_timestamp(cand.start)
        spk_part = f" · {cand.speaker}" if cand.speaker else ""
        source_meta = prev.source_meta if (prev and prev.source_meta) else f"{episode_id} · {ts}{spk_part}"
        if prev is not None:
            card = prev.model_copy(deep=True)
            card.source_meta = source_meta
            card.approved = True
            if enr is not None:
                for fld in ("sentence_translation", "target_display", "gloss", "phonetic_note"):
                    if not getattr(card, fld).strip():
                        setattr(card, fld, getattr(enr, fld))
                if not card.sentence_verbatim_html:
                    card.sentence_verbatim_html = validate_verbatim_html(
                        card.sentence_verbatim, enr.sentence_verbatim_html, card.card_id
                    )
            line = lines_by_id.get(card.line_id)
            if line is None or line.adjudicated_verbatim != card.sentence_verbatim:
                drifted.append(card.card_id)
            if enr is None:
                guide.card_enrichments.append(
                    CardEnrichment(
                        card_id=card.card_id,
                        sentence_verbatim_html=card.sentence_verbatim_html,
                        sentence_translation=card.sentence_translation,
                        target_display=card.target_display,
                        gloss=card.gloss,
                        phonetic_note=card.phonetic_note,
                        voice_gender=card.voice_gender,
                    )
                )
            decision = "approve"
        else:
            assert enr is not None
            verified_html = validate_verbatim_html(
                cand.sentence_verbatim, enr.sentence_verbatim_html, cand.card_id
            )
            card = ApprovedCard(
                **cand.model_dump(),
                sentence_verbatim_html=verified_html,
                sentence_translation=enr.sentence_translation,
                target_display=enr.target_display,
                gloss=enr.gloss,
                phonetic_note=enr.phonetic_note,
                voice_gender=enr.voice_gender,
                source_meta=source_meta,
            )
            decision = rejected_before.get((card.sentence_verbatim, card.target_lemma), "approve")
        enriched_cards.append(card)
        review_rows.append(
            {
                "card_id": card.card_id,
                "chunk_idx": card.chunk_idx,
                "decision": decision,  # approve | skip | known
                "target_lemma": card.target_lemma,
                "target_pos": card.target_pos,
                "target_display": card.target_display,
                "sentence_verbatim": card.sentence_verbatim,
                "sentence_standard": card.sentence_standard,
                "sentence_translation": card.sentence_translation,
                "gloss": card.gloss,
                "phonetic_note": card.phonetic_note,
                "voice_gender": card.voice_gender,
                "roi_score": card.roi_score,
            }
        )

    if drifted:
        console.print(
            f"[yellow]{len(drifted)} previously approved card(s) kept their approved text although the "
            f"transcript line changed or disappeared: {', '.join(drifted[:10])}[/yellow]"
        )

    # Persist structured guide + enriched candidates for curation and Stage 5 HTML Reader
    safe_write_text(work_dir / f"guide_{suf}.json", guide.model_dump_json(indent=2))
    safe_write_text(
        work_dir / f"enriched_{suf}.json",
        ApprovedCardsDocument(
            episode_id=episode_id, chunk_idx=chunk_idx, cards=enriched_cards
        ).model_dump_json(indent=2),
    )

    md_text = render_markdown_guide(episode_id, chunk_idx, guide, scope_lines, enriched_cards)
    md_path = output_dir / f"companion_guide_{suf}.md"
    md_path.write_text(md_text, encoding="utf-8")

    safe_write_text(
        queue_path,
        yaml.safe_dump(
            {"episode_id": episode_id, "chunk_idx": chunk_idx, "cards": review_rows},
            allow_unicode=True,
            sort_keys=False,
        ),
    )
    return md_path, queue_path


def run_curation(
    episode_id: str,
    chunk_idx: int,
    cfg: PipelineConfig,
    *,
    approve_all: bool = False,
    from_yaml: bool = False,
) -> ApprovedCardsDocument:
    """Run the fast human curation gate (interactive Rich UI, YAML batch, or approve-all)."""
    ep_dir = cfg.episode_dir(episode_id)
    suf = scope_suffix(chunk_idx)
    enriched_path = ep_dir / "work" / f"enriched_{suf}.json"
    queue_path = ep_dir / "curation" / f"review_queue_{suf}.yaml"
    if not enriched_path.exists():
        raise FileNotFoundError(
            f"Enriched file missing: {enriched_path}. Run `prepare-guide` & `apply-guide` first."
        )

    enriched_doc = ApprovedCardsDocument.model_validate_json(enriched_path.read_text(encoding="utf-8"))
    out_path = ep_dir / "curation" / f"approved_cards_{suf}.json"
    previous = {c.card_id: c for c in _read_approved(out_path)}
    db = LedgerDB(cfg.db_path)
    approved: list[ApprovedCard] = []
    # Previously approved cards that were never offered for review are kept.
    undecided: set[str] = set(previous)

    if from_yaml and queue_path.exists():
        raw_q = yaml.safe_load(queue_path.read_text(encoding="utf-8")) or {}
        decisions = {row["card_id"]: row for row in raw_q.get("cards", [])}
        for card in enriched_doc.cards:
            if card.card_id not in decisions and card.card_id in previous:
                continue
            undecided.discard(card.card_id)
            row = decisions.get(card.card_id, {"decision": "skip"})
            dec = str(row.get("decision", "skip")).strip().lower()
            if row.get("gloss"):
                card.gloss = str(row["gloss"])
            if row.get("sentence_translation"):
                card.sentence_translation = str(row["sentence_translation"])
            if row.get("phonetic_note") is not None:
                card.phonetic_note = str(row["phonetic_note"])
            if dec in ("approve", "y", "yes"):
                card.approved = True
                approved.append(card)
                db.log_card(card.card_id, episode_id, card.chunk_idx, card.target_lemma, card.target_pos, "approved")
                db.upsert_lemma(
                    card.target_lemma,
                    card.target_pos,
                    status="learning",
                    source="curated_approved",
                    first_seen_ep=episode_id,
                )
            elif dec in ("known", "k"):
                db.upsert_lemma(
                    card.target_lemma, card.target_pos, status="known", source="manual_curate", first_seen_ep=episode_id
                )
                db.log_card(card.card_id, episode_id, card.chunk_idx, card.target_lemma, card.target_pos, "rejected")
            else:
                db.log_card(card.card_id, episode_id, card.chunk_idx, card.target_lemma, card.target_pos, "rejected")
    elif approve_all:
        rejected_before = _previous_rejections(queue_path) if out_path.exists() else {}
        for card in enriched_doc.cards:
            undecided.discard(card.card_id)
            if card.card_id not in previous and (card.sentence_verbatim, card.target_lemma) in rejected_before:
                continue  # rejected in an earlier curation round
            card.approved = True
            approved.append(card)
            db.log_card(card.card_id, episode_id, card.chunk_idx, card.target_lemma, card.target_pos, "approved")
            db.upsert_lemma(
                card.target_lemma,
                card.target_pos,
                status="learning",
                source="curated_approved",
                first_seen_ep=episode_id,
            )
    else:
        total = len(enriched_doc.cards)
        label = f"{episode_id} · Full Episode" if chunk_idx == 0 else f"{episode_id} · Chunk {chunk_idx:02d}"
        console.print(
            Panel(
                f"[bold]{label}[/bold] — {total} candidates\n"
                "[green]y[/green] approve   [yellow]n[/yellow] skip   "
                "[cyan]k[/cyan] already known (updates SQLite)   [magenta]e[/magenta] edit gloss   [red]q[/red] finish early",
                title="Human Curation Gate",
            )
        )
        for i, card in enumerate(enriched_doc.cards, start=1):
            body = (
                f"[bold]{card.sentence_verbatim}[/bold]\n"
                + (
                    f"[dim]Standard: {card.sentence_standard}[/dim]\n"
                    if card.sentence_standard != card.sentence_verbatim
                    else ""
                )
                + (f"[green]English: {card.sentence_translation}[/green]\n" if card.sentence_translation else "")
                + f"\n[blue]{card.target_display}[/blue]  (Act {card.chunk_idx:02d}, freq={card.freqlemfilms2}, ep_count={card.ep_count}, score={card.roi_score})\n"
                f"Gloss: {card.gloss}"
                + (f"\n[red]Cue: {card.phonetic_note}[/red]" if card.phonetic_note else "")
            )
            console.print(Panel(body, title=f"Card {i}/{total} · {card.source_meta}"))
            choice = Prompt.ask("Decision", choices=["y", "n", "k", "e", "q"], default="y")
            if choice == "q":
                break
            undecided.discard(card.card_id)
            if choice == "e":
                card.sentence_translation = Prompt.ask("Full English translation", default=card.sentence_translation)
                card.gloss = Prompt.ask("New gloss", default=card.gloss)
                card.phonetic_note = Prompt.ask("Phonetic cue", default=card.phonetic_note)
                choice = "y"
            if choice == "y":
                card.approved = True
                approved.append(card)
                db.log_card(card.card_id, episode_id, card.chunk_idx, card.target_lemma, card.target_pos, "approved")
                db.upsert_lemma(
                    card.target_lemma,
                    card.target_pos,
                    status="learning",
                    source="curated_approved",
                    first_seen_ep=episode_id,
                )
            elif choice == "k":
                db.upsert_lemma(
                    card.target_lemma, card.target_pos, status="known", source="manual_curate", first_seen_ep=episode_id
                )
                db.log_card(card.card_id, episode_id, card.chunk_idx, card.target_lemma, card.target_pos, "rejected")
            else:
                db.log_card(card.card_id, episode_id, card.chunk_idx, card.target_lemma, card.target_pos, "rejected")

    if undecided:
        approved.extend(c for cid, c in previous.items() if cid in undecided)
        approved.sort(key=lambda c: (c.start, c.card_id))
        console.print(
            f"[cyan]Kept {len(undecided)} previously approved card(s) that had no new decision.[/cyan]"
        )

    approved_keys = {(c.target_lemma.strip().lower(), c.target_pos.strip().upper()) for c in approved}
    db.cleanup_rejected_curated_lemmas(episode_id, approved_keys, chunk_idx=chunk_idx or None)

    out_doc = ApprovedCardsDocument(episode_id=episode_id, chunk_idx=chunk_idx, cards=approved)
    safe_write_text(out_path, out_doc.model_dump_json(indent=2))
    db.update_episode_status(episode_id, "curated")
    auto_snapshot(cfg, episode_id)

    label = f"{episode_id} Full Episode" if chunk_idx == 0 else f"{episode_id} Chunk {chunk_idx:02d}"
    summary = Table(title=f"Curation Complete — {label}")
    summary.add_column("Approved")
    summary.add_column("Total Reviewed")
    summary.add_column("Saved To")
    summary.add_row(str(len(approved)), str(len(enriched_doc.cards)), str(out_path))
    console.print(summary)
    return out_doc
