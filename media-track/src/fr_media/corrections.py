"""Durable transcript corrections for subtitle-free episodes (curation/transcript_corrections.json)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from fr_media.backup import DataSafetyError, atomic_write_text, safe_write_text
from fr_media.models import (
    AlignedEpisodeDocument,
    AlignedLine,
    TranscriptCorrection,
    TranscriptCorrections,
)

CORRECTIONS_FILENAME = "transcript_corrections.json"
TEXT_FIELDS = ("diff_type", "adjudicated_verbatim", "standard_written", "reduction_notes")
FIXED_FIELDS = ("line_id", "seg_id", "chunk_idx", "start", "end", "speaker", "asr_text")


def corrections_path(ep_dir: Path) -> Path:
    return ep_dir / "curation" / CORRECTIONS_FILENAME


def base_path(ep_dir: Path) -> Path:
    """Uncorrected Stage 2 output the current aligned_lines.json was derived from."""
    return ep_dir / "work" / "aligned_lines_base.json"


def written_path(ep_dir: Path) -> Path:
    """Exact copy of aligned_lines.json as last written by the pipeline."""
    return ep_dir / "work" / "aligned_lines_written.json"


def is_audio_only(doc: AlignedEpisodeDocument) -> bool:
    return not doc.srt_source and not any(ln.srt_text for ln in doc.lines)


def read_doc(path: Path) -> AlignedEpisodeDocument:
    return AlignedEpisodeDocument.model_validate_json(path.read_text(encoding="utf-8"))


def load_corrections(ep_dir: Path, episode_id: str) -> TranscriptCorrections | None:
    path = corrections_path(ep_dir)
    if not path.exists():
        return None
    store = TranscriptCorrections.model_validate_json(path.read_text(encoding="utf-8"))
    if store.episode_id != episode_id:
        raise DataSafetyError(f"{path} belongs to '{store.episode_id}', expected '{episode_id}'.")
    return store


def save_corrections(ep_dir: Path, store: TranscriptCorrections) -> None:
    store.corrections.sort(key=lambda c: (c.start, c.seg_id))
    text = store.model_dump_json(indent=2)
    path = corrections_path(ep_dir)
    if path.exists() and path.read_text(encoding="utf-8") == text:
        return
    safe_write_text(path, text)


def correction_from_line(line: AlignedLine, origin: str, *, drop: bool = False) -> TranscriptCorrection:
    return TranscriptCorrection(
        seg_id=line.seg_id,
        line_id=line.line_id,
        start=line.start,
        asr_text=line.asr_text,
        diff_type=line.diff_type,
        adjudicated_verbatim=line.adjudicated_verbatim,
        standard_written=line.standard_written,
        reduction_notes=list(line.reduction_notes),
        drop=drop,
        origin=origin,  # type: ignore[arg-type]
    )


def _same_text(a: AlignedLine, b: AlignedLine) -> bool:
    return all(getattr(a, f) == getattr(b, f) for f in TEXT_FIELDS)


def _match(corr: TranscriptCorrection, lines: list[AlignedLine], by_seg: dict[str, AlignedLine]):
    line = by_seg.get(corr.seg_id)
    if line is not None and line.asr_text == corr.asr_text:
        return line
    # Segment ids can shift when ASR is re-run; accept identical text nearby.
    near = [ln for ln in lines if ln.asr_text == corr.asr_text and abs(ln.start - corr.start) <= 2.0]
    return min(near, key=lambda ln: abs(ln.start - corr.start)) if near else None


def apply_corrections(
    base: AlignedEpisodeDocument, store: TranscriptCorrections | None, *, force: bool = False
) -> AlignedEpisodeDocument:
    doc = base.model_copy(deep=True)
    if store is None:
        return doc
    by_seg = {ln.seg_id: ln for ln in doc.lines}
    dropped: set[str] = set()
    unmatched: list[str] = []
    for corr in store.corrections:
        line = _match(corr, doc.lines, by_seg)
        if line is None:
            if not corr.drop:
                unmatched.append(corr.line_id or corr.seg_id)
            continue
        if corr.drop:
            dropped.add(line.line_id)
            continue
        line.diff_type = corr.diff_type
        line.adjudicated_verbatim = corr.adjudicated_verbatim or line.adjudicated_verbatim
        line.standard_written = corr.standard_written or corr.adjudicated_verbatim or line.standard_written
        line.reduction_notes = list(corr.reduction_notes)
    if unmatched and not force:
        raise DataSafetyError(
            f"{len(unmatched)} stored transcript correction(s) no longer match the ASR output "
            f"({', '.join(unmatched[:5])}). aligned_lines.json was left untouched. Update "
            f"curation/{CORRECTIONS_FILENAME} or pass --force to skip them (they stay in the file)."
        )
    doc.lines = [ln for ln in doc.lines if ln.line_id not in dropped]
    return doc


def upsert_correction(store: TranscriptCorrections, corr: TranscriptCorrection) -> None:
    store.corrections = [
        c for c in store.corrections if not (c.seg_id == corr.seg_id and c.asr_text == corr.asr_text)
    ]
    store.corrections.append(corr)


def _remove_correction(store: TranscriptCorrections, line: AlignedLine) -> None:
    store.corrections = [
        c for c in store.corrections if not (c.seg_id == line.seg_id and c.asr_text == line.asr_text)
    ]


@dataclass
class CaptureResult:
    hand_edits: int = 0
    dropped: int = 0
    adjudications: int = 0
    total: int = 0


def capture_hand_edits(
    ep_dir: Path,
    episode_id: str,
    *,
    legacy_base: AlignedEpisodeDocument | None,
    legacy_draft: AlignedEpisodeDocument | None,
    dry_run: bool = False,
) -> CaptureResult:
    """
    Copy edits made directly in work/aligned_lines.json into the corrections file.
    aligned_lines.json itself is never modified.
    """
    current = read_doc(ep_dir / "work" / "aligned_lines.json")
    store = load_corrections(ep_dir, episode_id)
    result = CaptureResult()

    if base_path(ep_dir).exists() and written_path(ep_dir).exists():
        base = read_doc(base_path(ep_dir))
        written = read_doc(written_path(ep_dir))
        store = store or TranscriptCorrections(episode_id=episode_id, reviewed=True)
    else:
        if legacy_base is None or legacy_draft is None:
            raise DataSafetyError(
                f"Cannot tell which lines of {episode_id} were hand-edited: work/aligned_lines_draft.json "
                "is missing. aligned_lines.json was left untouched."
            )
        base, written = legacy_draft, legacy_base
        store = store or TranscriptCorrections(episode_id=episode_id, reviewed=True)
        draft_by_id = {ln.line_id: ln for ln in legacy_draft.lines}
        known = {c.seg_id for c in store.corrections}
        for ln in legacy_base.lines:
            orig = draft_by_id.get(ln.line_id)
            if orig is not None and not _same_text(orig, ln) and ln.seg_id not in known:
                upsert_correction(store, correction_from_line(ln, "adjudication"))
                result.adjudications += 1

    written_by_id = {ln.line_id: ln for ln in written.lines}
    base_by_id = {ln.line_id: ln for ln in base.lines}
    unsupported: list[str] = []
    for ln in current.lines:
        ref = written_by_id.get(ln.line_id)
        if ref is None:
            unsupported.append(f"{ln.line_id} (added or renumbered)")
            continue
        changed = [f for f in FIXED_FIELDS if getattr(ref, f) != getattr(ln, f)]
        if changed:
            unsupported.append(f"{ln.line_id} ({', '.join(changed)})")
    if unsupported:
        raise DataSafetyError(
            f"{episode_id}: {len(unsupported)} hand edit(s) in aligned_lines.json cannot be stored as "
            f"corrections: {'; '.join(unsupported[:5])}. aligned_lines.json was left untouched."
        )

    for ln in current.lines:
        ref = written_by_id[ln.line_id]
        if _same_text(ref, ln):
            continue
        result.hand_edits += 1
        orig = base_by_id.get(ln.line_id)
        if orig is not None and _same_text(orig, ln):
            _remove_correction(store, ln)
        else:
            upsert_correction(store, correction_from_line(ln, "hand_edit"))

    current_ids = {ln.line_id for ln in current.lines}
    for ln in written.lines:
        if ln.line_id not in current_ids:
            result.dropped += 1
            upsert_correction(store, correction_from_line(ln, "hand_edit", drop=True))

    result.total = len(store.corrections)
    if not dry_run:
        save_corrections(ep_dir, store)
        _remember(ep_dir, base, current)
    return result


def _remember(ep_dir: Path, base: AlignedEpisodeDocument, written: AlignedEpisodeDocument) -> None:
    for path, doc in ((base_path(ep_dir), base), (written_path(ep_dir), written)):
        text = doc.model_dump_json(indent=2)
        if not path.exists() or path.read_text(encoding="utf-8") != text:
            atomic_write_text(path, text)


def write_aligned(ep_dir: Path, base: AlignedEpisodeDocument, *, force: bool = False) -> AlignedEpisodeDocument:
    """Write aligned_lines.json = base + stored corrections, backing up any previous version."""
    doc = apply_corrections(base, load_corrections(ep_dir, base.episode_id), force=force)
    out = ep_dir / "work" / "aligned_lines.json"
    unchanged = False
    if out.exists():
        try:
            unchanged = read_doc(out) == doc
        except ValueError:
            unchanged = False
    if not unchanged:
        safe_write_text(out, doc.model_dump_json(indent=2))
    else:
        # Identical content: only advance mtime when needed so `run` does not repeat Stage 2.
        wx = ep_dir / "work" / "whisperx.json"
        if wx.exists() and out.stat().st_mtime < wx.stat().st_mtime:
            out.touch()
    _remember(ep_dir, base, doc)
    return doc
