"""Stage 4: Companion Guide generation, Markdown rendering, and interactive curation gate."""

from __future__ import annotations

from pathlib import Path

import yaml
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt
from rich.table import Table

from fr_media.config import PipelineConfig
from fr_media.db import LedgerDB
from fr_media.llm import dispatch_or_prepare_task, load_validated_response
from fr_media.models import (
    AlignedEpisodeDocument,
    ApprovedCard,
    ApprovedCardsDocument,
    CandidatesDocument,
    CardCandidate,
    GuideFootnoteInput,
    GuideTaskCard,
    GuideTaskLine,
    GuideTaskPayload,
    GuideTaskResponse,
)

console = Console()


def scope_suffix(chunk_idx: int) -> str:
    """Return 'episode' for whole-episode scope (chunk_idx == 0) or 'chunkNN'."""
    return "episode" if chunk_idx == 0 else f"chunk{chunk_idx:02d}"


def format_timestamp(sec: float) -> str:
    total = max(0, int(sec))
    mins, secs = divmod(total, 60)
    hrs, mins = divmod(mins, 60)
    return f"{hrs:02d}:{mins:02d}:{secs:02d}" if hrs else f"{mins:02d}:{secs:02d}"


def _load_preserved_chunk_cards(ep_dir: Path) -> list[ApprovedCard]:
    """
    When switching an episode from per-chunk curation to a unified whole-episode run,
    carry forward any previously approved per-chunk cards (preserving their exact card_ids
    so already-synced Anki notes are never duplicated and gain backfilled fields cleanly).
    """
    curation_dir = ep_dir / "curation"
    if not curation_dir.exists():
        return []
    preserved: dict[str, ApprovedCard] = {}
    for p in sorted(curation_dir.glob("approved_cards_chunk*.json")):
        try:
            doc = ApprovedCardsDocument.model_validate_json(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        for c in doc.cards:
            if c.card_id not in preserved:
                preserved[c.card_id] = c
    return sorted(preserved.values(), key=lambda c: (c.start, c.card_id))


def _resolve_scope_candidates(
    ep_dir: Path, cands_doc: CandidatesDocument, chunk_idx: int
) -> tuple[list[CardCandidate], dict[str, ApprovedCard]]:
    """
    Return the ordered candidates for this scope plus any carried-forward approved cards.
    For chunk_idx == 0 (whole episode), preserves previously approved per-chunk cards
    alongside newly filtered episode candidates (deduped by card_id and line_id).
    """
    if chunk_idx > 0:
        return [c for c in cands_doc.candidates if c.chunk_idx == chunk_idx], {}

    preserved_list = _load_preserved_chunk_cards(ep_dir)
    preserved_by_id = {c.card_id: c for c in preserved_list}
    seen_cids = set(preserved_by_id.keys())
    seen_lids = {c.line_id for c in preserved_list}

    merged: list[CardCandidate] = [
        CardCandidate(**{k: getattr(c, k) for k in CardCandidate.model_fields})
        for c in preserved_list
    ]
    for cand in cands_doc.candidates:
        if cand.card_id in seen_cids or cand.line_id in seen_lids:
            continue
        seen_cids.add(cand.card_id)
        seen_lids.add(cand.line_id)
        merged.append(cand)
    merged.sort(key=lambda c: (c.start, c.card_id))
    return merged, preserved_by_id


def prepare_guide(
    episode_id: str,
    chunk_idx: int,
    cfg: PipelineConfig,
    *,
    llm_backend_override: str | None = None,
) -> Path | None:
    """Build Stage 4 Companion Guide + Full Translation + Gloss task payload (chunk_idx=0 for whole episode)."""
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

    scope_cands, _preserved = _resolve_scope_candidates(ep_dir, cands_doc, chunk_idx)

    suf = scope_suffix(chunk_idx)
    tasks_dir = work_dir / "tasks"
    request_path = tasks_dir / f"stage4_guide_{suf}_request.json"
    response_path = tasks_dir / f"stage4_guide_{suf}_response.json"
    prompt_path = cfg.prompts_dir / "guide_and_gloss.md"

    payload = GuideTaskPayload(
        episode_id=episode_id,
        chunk_idx=chunk_idx,
        learner_mode=cands_doc.mode,
        prompt_file=str(prompt_path),
        expected_response_path=str(response_path),
        lines=[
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
        ],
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
        guide_only=[
            GuideFootnoteInput(
                line_id=g.line_id,
                chunk_idx=g.chunk_idx,
                sentence_verbatim=g.sentence_verbatim,
                target_lemma=g.target_lemma,
                target_pos=g.target_pos,
            )
            for g in scope_go
        ],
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
    response_path = work_dir / "tasks" / f"stage4_guide_{suf}_response.json"
    guide = load_validated_response(response_path, GuideTaskResponse)

    scope_lines = list(aligned.lines) if chunk_idx == 0 else [ln for ln in aligned.lines if ln.chunk_idx == chunk_idx]
    scope_cands, preserved_by_id = _resolve_scope_candidates(ep_dir, cands_doc, chunk_idx)

    enrich_by_id = {e.card_id: e for e in guide.card_enrichments}
    missing = [c.card_id for c in scope_cands if c.card_id not in enrich_by_id]
    if missing:
        raise ValueError(f"stage4 guide response missing enrichments for card_id(s): {missing[:5]}")

    enriched_cards: list[ApprovedCard] = []
    review_rows: list[dict[str, object]] = []
    for cand in scope_cands:
        enr = enrich_by_id[cand.card_id]
        prev = preserved_by_id.get(cand.card_id)
        ts = format_timestamp(cand.start)
        spk_part = f" · {cand.speaker}" if cand.speaker else ""
        source_meta = prev.source_meta if (prev and prev.source_meta) else f"{episode_id} · {ts}{spk_part}"
        card = ApprovedCard(
            **cand.model_dump(),
            sentence_verbatim_html=enr.sentence_verbatim_html,
            sentence_translation=enr.sentence_translation,
            target_display=enr.target_display,
            gloss=enr.gloss,
            phonetic_note=enr.phonetic_note,
            voice_gender=enr.voice_gender,
            source_meta=source_meta,
            audio_file=prev.audio_file if prev else "",
            slow_audio_file=prev.slow_audio_file if prev else "",
            screenshot_file=prev.screenshot_file if prev else "",
        )
        enriched_cards.append(card)
        review_rows.append(
            {
                "card_id": card.card_id,
                "chunk_idx": card.chunk_idx,
                "decision": "approve",  # approve | skip | known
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

    # Persist structured guide + enriched candidates for curation and Stage 5 HTML Reader
    (work_dir / f"guide_{suf}.json").write_text(
        guide.model_dump_json(indent=2), encoding="utf-8"
    )
    (work_dir / f"enriched_{suf}.json").write_text(
        ApprovedCardsDocument(
            episode_id=episode_id, chunk_idx=chunk_idx, cards=enriched_cards
        ).model_dump_json(indent=2),
        encoding="utf-8",
    )

    md_text = render_markdown_guide(episode_id, chunk_idx, guide, scope_lines, enriched_cards)
    md_path = output_dir / f"companion_guide_{suf}.md"
    md_path.write_text(md_text, encoding="utf-8")

    queue_path = curation_dir / f"review_queue_{suf}.yaml"
    queue_path.write_text(
        yaml.safe_dump(
            {"episode_id": episode_id, "chunk_idx": chunk_idx, "cards": review_rows},
            allow_unicode=True,
            sort_keys=False,
        ),
        encoding="utf-8",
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
    db = LedgerDB(cfg.db_path)
    approved: list[ApprovedCard] = []

    if from_yaml and queue_path.exists():
        raw_q = yaml.safe_load(queue_path.read_text(encoding="utf-8")) or {}
        decisions = {row["card_id"]: row for row in raw_q.get("cards", [])}
        for card in enriched_doc.cards:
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
            elif dec in ("known", "k"):
                db.upsert_lemma(
                    card.target_lemma, card.target_pos, status="known", source="manual_curate", first_seen_ep=episode_id
                )
                db.log_card(card.card_id, episode_id, card.chunk_idx, card.target_lemma, card.target_pos, "rejected")
            else:
                db.log_card(card.card_id, episode_id, card.chunk_idx, card.target_lemma, card.target_pos, "rejected")
    elif approve_all:
        for card in enriched_doc.cards:
            card.approved = True
            approved.append(card)
            db.log_card(card.card_id, episode_id, card.chunk_idx, card.target_lemma, card.target_pos, "approved")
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
            if choice == "e":
                card.sentence_translation = Prompt.ask("Full English translation", default=card.sentence_translation)
                card.gloss = Prompt.ask("New gloss", default=card.gloss)
                card.phonetic_note = Prompt.ask("Phonetic cue", default=card.phonetic_note)
                choice = "y"
            if choice == "y":
                card.approved = True
                approved.append(card)
                db.log_card(card.card_id, episode_id, card.chunk_idx, card.target_lemma, card.target_pos, "approved")
            elif choice == "k":
                db.upsert_lemma(
                    card.target_lemma, card.target_pos, status="known", source="manual_curate", first_seen_ep=episode_id
                )
                db.log_card(card.card_id, episode_id, card.chunk_idx, card.target_lemma, card.target_pos, "rejected")
            else:
                db.log_card(card.card_id, episode_id, card.chunk_idx, card.target_lemma, card.target_pos, "rejected")

    out_doc = ApprovedCardsDocument(episode_id=episode_id, chunk_idx=chunk_idx, cards=approved)
    out_path = ep_dir / "curation" / f"approved_cards_{suf}.json"
    out_path.write_text(out_doc.model_dump_json(indent=2), encoding="utf-8")
    db.update_episode_status(episode_id, "curated")

    label = f"{episode_id} Full Episode" if chunk_idx == 0 else f"{episode_id} Chunk {chunk_idx:02d}"
    summary = Table(title=f"Curation Complete — {label}")
    summary.add_column("Approved")
    summary.add_column("Total Reviewed")
    summary.add_column("Saved To")
    summary.add_row(str(len(approved)), str(len(enriched_doc.cards)), str(out_path))
    console.print(summary)
    return out_doc
