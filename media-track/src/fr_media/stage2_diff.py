"""Stage 2: Subtitle drift sync, WhisperX-to-SRT pairing, and zero-API spoken/written diffing."""

from __future__ import annotations

import html
import re
import shutil
import statistics
import subprocess
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import pysubs2
from rapidfuzz import fuzz
from rich.console import Console

from fr_media import corrections as corr_store
from fr_media.backup import DataSafetyError, safe_write_text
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
    DiffAdjudicationItem,
    DiffTaskBatch,
    DiffTaskItem,
    DiffTaskResponse,
    FilteredSegment,
    ProofreadLine,
    ProofreadResponse,
    ProofreadTask,
    ShardedTaskManifest,
    TaskShardRef,
    TranscriptCorrections,
    TranscriptSegment,
    WhisperXDocument,
)

console = Console()

HTML_TAG_RE = re.compile(r"<[^>]+>")
ASS_TAG_RE = re.compile(r"\{[^}]+\}")
SDH_BRACKET_RE = re.compile(r"\[[^\]]*\]|\([^)]*\)")
MUSIC_RE = re.compile(r"[♪♫]+")
SPEAKER_PREFIX_RE = re.compile(r"^[A-ZÀ-ÖØ-Þ][A-ZÀ-ÖØ-Þ0-9\s\-]{1,22}\s*:\s*")
LEADING_DASH_RE = re.compile(r"^\s*[-–—]\s*")
TRAILING_CONT_DASH_RE = re.compile(r"\s+[-–—]\s*$")
INLINE_SPEAKER_DASH_RE = re.compile(r"(?<=[.!?])\s+[-–—]\s*(?=[A-ZÀ-ÖØ-Þ])")
PUNCT_RE = re.compile(r"[^\w\s']", flags=re.UNICODE)
NE_TOKEN_RE = re.compile(r"(?:^|\s)(?:ne(?:\s|$)|n')")
SPOKEN_CONTRACT_RE = re.compile(
    r"(?:^|\s)(?:chuis|chais|t'as|t'auras|y'a|j'sais|j'suis|p'tit|p'tite|p'tet|p'tetre|d'hab|m'enfin)(?=\s|$)"
)
SPOKEN_TES_RE = re.compile(r"(?:^|\s)(?<!\btu\s)t'es(?=\s|$)")
SPOKEN_TINQUIETE_RE = re.compile(r"(?:^|\s)(?<!\bne\s)(?<!\btu\s)t'inquiete(?=\s|$)")
SPOKEN_NE_DROP_RE = re.compile(
    r"(?:^|\s)(?<!\bne\s)(?<!\bn')(?:"
    r"c'est|j'ai|j'suis|j'peux|j'sais|j'veux|j'crois|j'vais|t'as|t'es|"
    r"(?:je|tu|il|elle|on|nous|vous|ils|elles)\s+(?:(?:me|te|se|nous|vous|le|la|les|lui|leur|y|en)\s+)*"
    r"(?:suis|es|est|sommes|etes|sont|ai|as|a|avons|avez|ont|"
    r"vais|vas|va|allons|allez|vont|fais|fait|faisons|faites|font|"
    r"sais|sait|savons|savez|savent|peux|peut|pouvons|pouvez|peuvent|"
    r"veux|veut|voulons|voulez|veulent|crois|croit|pense|vois|voit|"
    r"comprends|comprend|connais|connait|demande|dis|dit|faut|tiens|tient|y\s+a)|"
    r"ca\s+(?:va|marche|fait|sert|compte|change|vaut)"
    r")\s+(?:pas|jamais|rien)(?=\s|$)"
)
WHISPER_HALLUCINATION_RE = re.compile(
    r"^\s*(?:sous-?titr(?:age|es?)\b.*|merci d'avoir regard[eé].*|applaudissements\.?|amara\.org.*)\s*$",
    flags=re.IGNORECASE,
)
SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?…])\s+")


def has_french_spoken_features(text: str) -> bool:
    """
    Detect authentic spoken French reductions (contractions like t'as/t'es/y'a/chuis/chais,
    imperative t'inquiète, or unambiguous ne-drop before pas/jamais/rien) even when both
    Whisper ASR and French subtitles transcribe the spoken form verbatim.
    Guards standard reflexive 'tu t'es' and standard 'ne ... pas'.
    """
    norm = normalize_for_match(text)
    if not norm:
        return False
    if SPOKEN_CONTRACT_RE.search(norm):
        return True
    if SPOKEN_TES_RE.search(norm):
        return True
    if SPOKEN_TINQUIETE_RE.search(norm):
        return True
    if SPOKEN_NE_DROP_RE.search(norm):
        return True
    return False


def has_french_spoken_reduction_diff(norm_asr: str, norm_srt: str) -> bool:
    """
    Detect high-signal French spoken reductions (contractions or 'ne'-drop) either when
    ASR and SRT diverge despite >=0.92 similarity OR when both keep spoken French verbatim.
    """
    if has_french_spoken_features(norm_asr) or has_french_spoken_features(norm_srt):
        return True
    if not norm_asr or not norm_srt or norm_asr == norm_srt:
        return False
    # Case 1: SRT has negation particle 'ne' / "n'" that ASR dropped
    if len(NE_TOKEN_RE.findall(norm_srt)) > len(NE_TOKEN_RE.findall(norm_asr)):
        return True
    # Case 2: ASR contains colloquial contractions absent from SRT
    asr_hits = set(SPOKEN_CONTRACT_RE.findall(norm_asr))
    srt_hits = set(SPOKEN_CONTRACT_RE.findall(norm_srt))
    if asr_hits - srt_hits:
        return True
    return False


@dataclass
class CleanCue:
    start: float
    end: float
    text: str
    raw_multiline_dialogue: bool = False
    sublines: list[str] = field(default_factory=list)


def _extract_cue_sublines(raw_text: str) -> tuple[str, bool, list[str]]:
    """Strip SDH/HTML/ASS tags, handle trailing continuation dashes & inline speaker turns."""
    text = html.unescape(raw_text or "")
    text = text.replace("\\N", "\n").replace("\\n", "\n")
    text = ASS_TAG_RE.sub("", text)
    text = HTML_TAG_RE.sub("", text)
    text = MUSIC_RE.sub(" ", text)

    # Split inline second-speaker turns like "Tu viens ? -Non." onto separate lines
    expanded_lines: list[str] = []
    for ln in text.splitlines():
        ln = ln.strip()
        if not ln:
            continue
        parts = INLINE_SPEAKER_DASH_RE.split(ln)
        if len(parts) > 1:
            expanded_lines.append(parts[0].strip())
            for p in parts[1:]:
                expanded_lines.append("-" + p.strip())
        else:
            expanded_lines.append(ln)

    dash_lines = sum(1 for ln in expanded_lines if LEADING_DASH_RE.match(ln))
    is_multi_speaker_dash = dash_lines >= 2 or (
        len(expanded_lines) >= 2 and any(LEADING_DASH_RE.match(ln) for ln in expanded_lines[1:])
    )

    cleaned_lines: list[str] = []
    sublines: list[str] = []
    for ln in expanded_lines:
        ln = SDH_BRACKET_RE.sub("", ln).strip()
        ln = SPEAKER_PREFIX_RE.sub("", ln).strip()
        ln = TRAILING_CONT_DASH_RE.sub("", ln).strip()
        plain = LEADING_DASH_RE.sub("", ln).strip()
        if not is_multi_speaker_dash:
            ln = plain
        if ln:
            cleaned_lines.append(ln)
        if plain:
            # Preserve speaker turns and also split multi-sentence turns for per-segment pairing
            for part in SENTENCE_SPLIT_RE.split(plain):
                part = part.strip()
                if part:
                    sublines.append(part)

    joined = " ".join(cleaned_lines)
    joined = re.sub(r"\s+", " ", joined).strip()
    return joined, is_multi_speaker_dash, sublines


def strip_sdh(raw_text: str) -> tuple[str, bool]:
    """Strip SDH tags, HTML/ASS markup, music symbols, and ALL-CAPS speaker prefixes."""
    joined, is_multi_speaker_dash, _sublines = _extract_cue_sublines(raw_text)
    return joined, is_multi_speaker_dash


def normalize_for_match(text: str) -> str:
    """Lowercase, strip accents and punctuation for rapidfuzz clean-match gating."""
    s = (text or "").replace("’", "'").replace("`", "'")
    s = unicodedata.normalize("NFD", s)
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    s = s.lower()
    s = PUNCT_RE.sub(" ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def load_clean_subtitles(srt_path: Path) -> list[CleanCue]:
    """Load .srt, .vtt, .ass, or .ssa subtitles cleanly (handles WebVTT X-TIMESTAMP-MAP headers)."""
    if srt_path.suffix.lower() == ".vtt":
        raw_vtt = srt_path.read_text(encoding="utf-8-sig")
        cleaned_lines = [
            ln for ln in raw_vtt.splitlines() if not ln.strip().startswith("X-TIMESTAMP-MAP=")
        ]
        subs = pysubs2.SSAFile.from_string("\n".join(cleaned_lines), format_="vtt")
    else:
        subs = pysubs2.load(str(srt_path), encoding="utf-8")
    cues: list[CleanCue] = []
    for ev in subs:
        if ev.is_comment:
            continue
        text, multi_dash, sublines = _extract_cue_sublines(ev.text)
        if not text:
            continue
        start = round(ev.start / 1000.0, 3)
        end = round(ev.end / 1000.0, 3)
        if end <= start:
            continue
        cues.append(
            CleanCue(
                start=start,
                end=end,
                text=text,
                raw_multiline_dialogue=multi_dash,
                sublines=sublines,
            )
        )
    cues.sort(key=lambda c: (c.start, c.end))
    return cues


def measure_srt_drift_ms(
    segments: list[TranscriptSegment],
    cues: list[CleanCue],
    *,
    search_window_sec: float = 3.0,
    min_anchor_similarity: float = 0.85,
) -> tuple[float | None, int]:
    """Estimate median absolute subtitle timing drift in ms using high-similarity anchor lines."""
    if not segments or not cues:
        return None, 0

    offsets_ms: list[float] = []
    for seg in segments:
        norm_seg = normalize_for_match(seg.text)
        if len(norm_seg.split()) < 3:
            continue
        best_sim = 0.0
        best_offset: float | None = None
        for cue in cues:
            if cue.end < seg.start - search_window_sec:
                continue
            if cue.start > seg.end + search_window_sec:
                break
            sim = fuzz.ratio(norm_seg, normalize_for_match(cue.text)) / 100.0
            if sim > best_sim:
                best_sim = sim
                best_offset = abs(seg.start - cue.start) * 1000.0
        if best_offset is not None and best_sim >= min_anchor_similarity:
            offsets_ms.append(best_offset)

    if len(offsets_ms) < 2:
        return None, len(offsets_ms)
    return round(statistics.median(offsets_ms), 1), len(offsets_ms)


def maybe_sync_srt(
    audio_flac: Path,
    srt_path: Path,
    work_dir: Path,
    segments: list[TranscriptSegment],
    *,
    threshold_ms: int = 250,
    force_sync: bool = False,
) -> tuple[Path, float | None, bool]:
    """Run ffsubsync automatically if external subtitle drift exceeds threshold_ms."""
    cues = load_clean_subtitles(srt_path)
    drift_ms, anchors = measure_srt_drift_ms(segments, cues)
    need_sync = force_sync or (drift_ms is not None and drift_ms > threshold_ms)
    if not need_sync:
        return srt_path, drift_ms, False

    ffsubsync_bin = shutil.which("ffsubsync")
    if not ffsubsync_bin:
        console.print(
            f"[yellow]Measured subtitle drift {drift_ms} ms (> {threshold_ms} ms, {anchors} anchors), "
            f"but `ffsubsync` is not on PATH; proceeding with original SRT.[/yellow]"
        )
        return srt_path, drift_ms, False

    sync_input = srt_path
    if srt_path.suffix.lower() == ".vtt":
        conv_srt = work_dir / "source_sub_converted.srt"
        raw_vtt = srt_path.read_text(encoding="utf-8-sig")
        cleaned_lines = [
            ln for ln in raw_vtt.splitlines() if not ln.strip().startswith("X-TIMESTAMP-MAP=")
        ]
        pysubs2.SSAFile.from_string("\n".join(cleaned_lines), format_="vtt").save(
            str(conv_srt), format_="srt"
        )
        sync_input = conv_srt

    synced_srt = work_dir / "synced.srt"
    console.print(
        f"[cyan]Subtitle drift {drift_ms} ms (> {threshold_ms} ms) — running ffsubsync -> {synced_srt.name}...[/cyan]"
    )
    proc = subprocess.run(
        [ffsubsync_bin, str(audio_flac), "-i", str(sync_input), "-o", str(synced_srt)],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0 or not synced_srt.exists():
        console.print(f"[yellow]ffsubsync failed ({proc.stderr.strip()}); keeping original SRT.[/yellow]")
        return srt_path, drift_ms, False
    return synced_srt, drift_ms, True


def _cue_candidate_units(cue: CleanCue) -> list[str]:
    """Return atomic sublines/sentences for a cue (falling back to splitting cue.text)."""
    if cue.sublines:
        return cue.sublines
    parts: list[str] = []
    for chunk in re.split(r"\s+[-–—]\s*(?=[A-ZÀ-ÖØ-Þ])|\s+[-–—]\s+", cue.text):
        chunk = LEADING_DASH_RE.sub("", chunk).strip()
        if not chunk:
            continue
        for sent in SENTENCE_SPLIT_RE.split(chunk):
            sent = sent.strip()
            if sent:
                parts.append(sent)
    return parts or [cue.text]


def _filter_reason(seg: TranscriptSegment, in_repeat_loop: bool) -> str | None:
    if in_repeat_loop:
        return "repetition_loop"
    if WHISPER_HALLUCINATION_RE.match(seg.text or ""):
        return "hallucination"
    if seg.avg_logprob is not None and seg.avg_logprob < -1.0:
        return "low_confidence"
    return None


def pair_segments_with_cues(
    episode_id: str,
    segments: list[TranscriptSegment],
    cues: list[CleanCue],
    *,
    clean_match_threshold: float = 0.92,
    min_overlap_ratio: float = 0.30,
    merge_gap_sec: float = 0.40,
    nearby_window_sec: float = 0.60,
    filtered_out: list[FilteredSegment] | None = None,
    keep_segments: set[tuple[str, str]] | None = None,
) -> tuple[list[AlignedLine], list[DiffTaskItem]]:
    """
    Pair WhisperX segments with overlapping SRT cues.
    - Discards punctuation-only segments, Whisper broadcast hallucinations, low-logprob
      no-SRT segments, and consecutive empty-SRT repetition loops.
    - Splits multi-turn/multi-sentence SRT cues cleanly when multiple ASR segments
      share one cue so single speaker turns aren't polluted by adjacent turns.
    - Marks normalized similarity >= clean_match_threshold as clean_match (skipping LLM),
      unless a French spoken-reduction diff ('ne'-drop / contraction) is detected.
    - Emits mismatched lines with +-1 line context for adjudication.
    """
    # Filter punctuation-only segments up front
    valid_segments = [seg for seg in segments if any(ch.isalnum() for ch in (seg.text or ""))]

    # Pass 1: find overlapping (or closely adjacent high-similarity) cue indices per segment
    seg_cue_indices: list[list[int]] = []
    cue_hit_counts: dict[int, int] = {}

    for seg in valid_segments:
        norm_asr = normalize_for_match(seg.text)
        ov_indices: list[int] = []
        for c_idx, cue in enumerate(cues):
            if cue.end <= seg.start:
                continue
            if cue.start >= seg.end:
                break
            ov = min(seg.end, cue.end) - max(seg.start, cue.start)
            cue_dur = max(0.05, cue.end - cue.start)
            seg_dur = max(0.05, seg.end - seg.start)
            if (ov / cue_dur) >= min_overlap_ratio or (ov / seg_dur) >= min_overlap_ratio:
                ov_indices.append(c_idx)

        # Recover short utterances shifted slightly across the boundary (e.g. "C'est bon.")
        if cues and not ov_indices and norm_asr:
            best_near_idx: int | None = None
            best_near_sim = 0.0
            for c_idx, cue in enumerate(cues):
                if cue.end < seg.start - nearby_window_sec:
                    continue
                if cue.start > seg.end + nearby_window_sec:
                    break
                candidates = [cue.text, *_cue_candidate_units(cue)]
                sim = max(
                    (fuzz.ratio(norm_asr, normalize_for_match(cand)) / 100.0 for cand in candidates),
                    default=0.0,
                )
                if sim > best_near_sim:
                    best_near_sim = sim
                    best_near_idx = c_idx
            if best_near_idx is not None and best_near_sim >= 0.80:
                ov_indices = [best_near_idx]

        seg_cue_indices.append(ov_indices)
        for c_idx in ov_indices:
            cue_hit_counts[c_idx] = cue_hit_counts.get(c_idx, 0) + 1

    # Pass 2: flag consecutive empty-SRT Whisper repetition loops (>= 3 identical runs)
    repeat_loop_flags = [False] * len(valid_segments)
    if valid_segments:
        run_start = 0
        while run_start < len(valid_segments):
            if seg_cue_indices[run_start]:
                run_start += 1
                continue
            norm_key = normalize_for_match(valid_segments[run_start].text)
            run_end = run_start + 1
            while (
                run_end < len(valid_segments)
                and not seg_cue_indices[run_end]
                and normalize_for_match(valid_segments[run_end].text) == norm_key
            ):
                run_end += 1
            if norm_key and (run_end - run_start) >= 3:
                for k in range(run_start, run_end):
                    repeat_loop_flags[k] = True
            run_start = run_end

    # Pass 3: resolve final SRT text per segment and classify clean_match vs diff task
    paired_lines: list[AlignedLine] = []
    mismatch_indices: list[int] = []
    line_counter = 0

    for idx, seg in enumerate(valid_segments):
        ov_indices = seg_cue_indices[idx]
        norm_asr = normalize_for_match(seg.text)

        if not ov_indices:
            reason = _filter_reason(seg, repeat_loop_flags[idx])
            if reason and not cues and keep_segments and (seg.seg_id, seg.text) in keep_segments:
                reason = None
            if reason:
                if not cues:
                    # Keep numbering stable so earlier audio-only line_ids (and their clips) still match.
                    line_counter += 1
                if filtered_out is not None:
                    filtered_out.append(
                        FilteredSegment(
                            line_id="" if cues else f"{episode_id}_{line_counter:04d}",
                            seg_id=seg.seg_id, start=seg.start, end=seg.end, text=seg.text, reason=reason)
                    )
                continue

        if not ov_indices:
            srt_text = ""
        elif len(ov_indices) == 1:
            c_idx = ov_indices[0]
            cue = cues[c_idx]
            units = _cue_candidate_units(cue)
            if len(units) >= 2 and (cue_hit_counts.get(c_idx, 0) >= 2 or cue.raw_multiline_dialogue):
                full_sim = fuzz.ratio(norm_asr, normalize_for_match(cue.text)) / 100.0
                # Test single units and adjacent pairs (in case ASR spans 2 of 3 sentences)
                candidate_spans = list(units)
                for u_i in range(len(units) - 1):
                    candidate_spans.append(f"{units[u_i]} {units[u_i + 1]}")
                best_unit = max(
                    candidate_spans,
                    key=lambda u: fuzz.ratio(norm_asr, normalize_for_match(u)),
                )
                best_sim = fuzz.ratio(norm_asr, normalize_for_match(best_unit)) / 100.0
                srt_text = best_unit if best_sim > full_sim + 0.03 else cue.text
            else:
                srt_text = cue.text
        else:
            # Multiple overlapping cues: collect all atomic units and pick full merge or best subset
            merged_full = re.sub(
                r"\s+", " ", " ".join(cues[c_idx].text for c_idx in ov_indices)
            ).strip()
            all_units = [u for c_idx in ov_indices for u in _cue_candidate_units(cues[c_idx])]
            shared_any = any(cue_hit_counts.get(c_idx, 0) >= 2 for c_idx in ov_indices)
            if shared_any and len(all_units) >= 2:
                full_sim = fuzz.ratio(norm_asr, normalize_for_match(merged_full)) / 100.0
                spans = list(all_units)
                for u_i in range(len(all_units) - 1):
                    spans.append(f"{all_units[u_i]} {all_units[u_i + 1]}")
                best_span = max(
                    spans,
                    key=lambda u: fuzz.ratio(norm_asr, normalize_for_match(u)),
                )
                best_sim = fuzz.ratio(norm_asr, normalize_for_match(best_span)) / 100.0
                srt_text = best_span if best_sim > full_sim + 0.05 else merged_full
            else:
                srt_text = merged_full

        line_counter += 1
        line_id = f"{episode_id}_{line_counter:04d}"
        norm_srt = normalize_for_match(srt_text)
        sim = (fuzz.ratio(norm_asr, norm_srt) / 100.0) if (norm_asr and norm_srt) else (1.0 if not cues else 0.0)

        needs_spoken_norm = has_french_spoken_reduction_diff(norm_asr, norm_srt)
        is_clean_standard = (
            (not cues and not needs_spoken_norm)
            or (bool(cues) and sim >= clean_match_threshold and not needs_spoken_norm)
        )

        if is_clean_standard:
            chosen = srt_text or seg.text
            paired_lines.append(
                AlignedLine(
                    line_id=line_id,
                    seg_id=seg.seg_id,
                    chunk_idx=seg.chunk_idx,
                    start=seg.start,
                    end=seg.end,
                    speaker=seg.speaker,
                    asr_text=seg.text,
                    srt_text=srt_text,
                    similarity=round(sim, 4),
                    diff_type="clean_match",
                    adjudicated_verbatim=chosen,
                    standard_written=chosen,
                    reduction_notes=[],
                )
            )
        else:
            paired_lines.append(
                AlignedLine(
                    line_id=line_id,
                    seg_id=seg.seg_id,
                    chunk_idx=seg.chunk_idx,
                    start=seg.start,
                    end=seg.end,
                    speaker=seg.speaker,
                    asr_text=seg.text,
                    srt_text=srt_text,
                    similarity=round(sim, 4),
                    diff_type="spoken_reduction",
                    adjudicated_verbatim=seg.text,
                    standard_written=srt_text or seg.text,
                    reduction_notes=[],
                )
            )
            mismatch_indices.append(len(paired_lines) - 1)

    task_items: list[DiffTaskItem] = []
    for idx in mismatch_indices:
        ln = paired_lines[idx]
        prev_ctx = paired_lines[idx - 1].srt_text or paired_lines[idx - 1].asr_text if idx > 0 else ""
        next_ctx = (
            paired_lines[idx + 1].srt_text or paired_lines[idx + 1].asr_text
            if idx + 1 < len(paired_lines)
            else ""
        )
        task_items.append(
            DiffTaskItem(
                line_id=ln.line_id,
                chunk_idx=ln.chunk_idx,
                start=ln.start,
                end=ln.end,
                speaker=ln.speaker,
                prev_context=prev_ctx,
                next_context=next_ctx,
                asr_text=ln.asr_text,
                srt_text=ln.srt_text,
                similarity=ln.similarity,
            )
        )
    return paired_lines, task_items


PROOFREAD_REQUEST = "stage2_proofread_request.json"
PROOFREAD_RESPONSE = "stage2_proofread_response.json"
PROOFREAD_PROMPT = "transcript_proofreader.md"
_DIFF_TASK_PATTERNS = ["stage2_diff_manifest.json", "stage2_diff_request.json", "stage2_diff_shard*_request.json"]


def _task_file(tasks_dir: Path, recorded: str) -> Path:
    """Resolve a manifest path, falling back to the local tasks dir for moved or copied episodes."""
    local = tasks_dir / Path(recorded).name
    return local if local.exists() else Path(recorded)


def _load_adjudications(work_dir: Path, episode_id: str, *, write_merged: bool = True) -> dict[str, DiffAdjudicationItem]:
    tasks_dir = work_dir / "tasks"
    manifest_path = tasks_dir / "stage2_diff_manifest.json"
    request_path = tasks_dir / "stage2_diff_request.json"
    response_path = tasks_dir / "stage2_diff_response.json"

    by_id: dict[str, DiffAdjudicationItem] = {}
    if manifest_path.exists():
        manifest = ShardedTaskManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
        merged_items: list[DiffAdjudicationItem] = []
        for shard in manifest.shards:
            s_req = DiffTaskBatch.model_validate_json(
                _task_file(tasks_dir, shard.request_path).read_text(encoding="utf-8")
            )
            s_resp = load_validated_response(_task_file(tasks_dir, shard.response_path), DiffTaskResponse)
            shard_by_id = {item.line_id: item for item in s_resp.items}
            expected_ids = {item.line_id for item in s_req.items}
            missing = sorted(expected_ids - set(shard_by_id.keys()))
            if missing:
                raise ValueError(
                    f"{Path(shard.response_path).name} is missing {len(missing)} line_id(s): {missing[:5]}"
                )
            for req_item in s_req.items:
                adj = shard_by_id[req_item.line_id]
                by_id[adj.line_id] = adj
                merged_items.append(adj)
        if write_merged:
            response_path.write_text(
                DiffTaskResponse(episode_id=episode_id, items=merged_items).model_dump_json(indent=2),
                encoding="utf-8",
            )
    elif request_path.exists():
        req = DiffTaskBatch.model_validate_json(request_path.read_text(encoding="utf-8"))
        resp = load_validated_response(response_path, DiffTaskResponse)
        by_id = {item.line_id: item for item in resp.items}
        expected_ids = {item.line_id for item in req.items}
        missing = sorted(expected_ids - set(by_id.keys()))
        if missing:
            raise ValueError(f"stage2_diff_response.json is missing {len(missing)} line_id(s): {missing[:5]}")
    return by_id


def _merge_adjudications(doc: AlignedEpisodeDocument, by_id: dict[str, DiffAdjudicationItem]) -> None:
    for line in doc.lines:
        adj = by_id.get(line.line_id)
        if adj is not None:
            line.diff_type = adj.diff_type
            line.adjudicated_verbatim = adj.adjudicated_verbatim.strip()
            line.standard_written = adj.standard_written.strip()
            line.reduction_notes = adj.reduction_notes


def capture_corrections(episode_id: str, cfg: PipelineConfig, *, dry_run: bool = False) -> corr_store.CaptureResult:
    """Save hand edits found in an audio-only aligned_lines.json as durable corrections."""
    ep_dir = cfg.episode_dir(episode_id)
    work_dir = ep_dir / "work"
    aligned_path = work_dir / "aligned_lines.json"
    if not aligned_path.exists():
        raise FileNotFoundError(f"Stage 2 output missing: {aligned_path}")
    if not corr_store.is_audio_only(corr_store.read_doc(aligned_path)):
        raise DataSafetyError(f"{episode_id} has subtitles; corrections are only captured for subtitle-free episodes.")

    draft = legacy = None
    draft_path = work_dir / "aligned_lines_draft.json"
    if draft_path.exists() and not corr_store.base_path(ep_dir).exists():
        draft = corr_store.read_doc(draft_path)
        legacy = draft.model_copy(deep=True)
        try:
            _merge_adjudications(legacy, _load_adjudications(work_dir, episode_id, write_merged=False))
        except (FileNotFoundError, ValueError):
            pass  # An unfinished re-adjudication: every difference is captured as a hand edit.
    return corr_store.capture_hand_edits(
        ep_dir, episode_id, legacy_base=legacy, legacy_draft=draft, dry_run=dry_run
    )


def _protect_hand_edits(episode_id: str, cfg: PipelineConfig, *, force: bool) -> None:
    ep_dir = cfg.episode_dir(episode_id)
    aligned_path = ep_dir / "work" / "aligned_lines.json"
    if not aligned_path.exists():
        return
    try:
        if not corr_store.is_audio_only(corr_store.read_doc(aligned_path)):
            return
        res = capture_corrections(episode_id, cfg)
    except (DataSafetyError, ValueError) as exc:
        if not force:
            raise DataSafetyError(f"{exc} Pass --force to overwrite anyway (a backup copy is kept).") from exc
        console.print(f"[yellow]Overwriting aligned_lines.json without capturing edits: {exc}[/yellow]")
        return
    if res.hand_edits or res.dropped or res.adjudications:
        console.print(
            f"[cyan]Saved {res.hand_edits} hand edit(s), {res.dropped} removal(s) and "
            f"{res.adjudications} adjudication(s) to {corr_store.corrections_path(ep_dir)}[/cyan]"
        )


def reapply_corrections(episode_id: str, cfg: PipelineConfig) -> AlignedEpisodeDocument:
    """Rebuild aligned_lines.json from the uncorrected transcript plus the corrections file."""
    ep_dir = cfg.episode_dir(episode_id)
    capture_corrections(episode_id, cfg)
    return corr_store.write_aligned(ep_dir, corr_store.read_doc(corr_store.base_path(ep_dir)))


def _kept_segments(store: TranscriptCorrections | None) -> set[tuple[str, str]]:
    # Any stored correction vouches for its segment, so filters never drop corrected lines.
    return {(c.seg_id, c.asr_text) for c in store.corrections if not c.drop} if store else set()


def _stage_proofread(
    episode_id: str,
    cfg: PipelineConfig,
    wx_doc: WhisperXDocument,
    draft: AlignedEpisodeDocument,
    task_items: list[DiffTaskItem],
    filtered: list[FilteredSegment],
    llm_backend_override: str | None,
    force: bool,
) -> tuple[AlignedEpisodeDocument, Path | None]:
    ep_dir = cfg.episode_dir(episode_id)
    tasks_dir = ep_dir / "work" / "tasks"
    cleanup_stale_task_files(tasks_dir, _DIFF_TASK_PATTERNS)
    request_path = tasks_dir / PROOFREAD_REQUEST
    response_path = tasks_dir / PROOFREAD_RESPONSE
    prompt_path = cfg.prompts_dir / PROOFREAD_PROMPT
    suspects = {t.line_id for t in task_items}
    logprob = {s.seg_id: s.avg_logprob for s in wx_doc.segments}
    raw_dir = ep_dir / "raw"
    media = sorted(p for p in raw_dir.iterdir() if not p.name.startswith(".")) if raw_dir.is_dir() else []
    current = corr_store.apply_corrections(
        draft, corr_store.load_corrections(ep_dir, episode_id), force=True
    )
    task = ProofreadTask(
        episode_id=episode_id,
        prompt_file=str(prompt_path),
        expected_response_path=str(response_path),
        source_media=str(media[0]) if media else "",
        lines=[
            ProofreadLine(
                line_id=ln.line_id,
                chunk_idx=ln.chunk_idx,
                start=ln.start,
                end=ln.end,
                speaker=ln.speaker,
                text=ln.adjudicated_verbatim,
                suspected_spoken_reduction=ln.line_id in suspects,
                avg_logprob=logprob.get(ln.seg_id),
            )
            for ln in current.lines
        ],
        filtered_segments=filtered,
    )
    auto = dispatch_or_prepare_task(
        request_payload=task,
        request_path=request_path,
        response_path=response_path,
        prompt_path=prompt_path,
        response_model=ProofreadResponse,
        cfg=cfg,
        backend_override=llm_backend_override,
    )
    if auto is not None:
        return apply_diff(episode_id, cfg, force=force), None
    return draft, request_path


def _apply_proofread(episode_id: str, cfg: PipelineConfig, draft: AlignedEpisodeDocument) -> AlignedEpisodeDocument:
    ep_dir = cfg.episode_dir(episode_id)
    work_dir = ep_dir / "work"
    tasks_dir = work_dir / "tasks"
    task = ProofreadTask.model_validate_json((tasks_dir / PROOFREAD_REQUEST).read_text(encoding="utf-8"))
    resp = load_validated_response(tasks_dir / PROOFREAD_RESPONSE, ProofreadResponse)
    if resp.episode_id != episode_id:
        raise ValueError(f"{PROOFREAD_RESPONSE} is for '{resp.episode_id}', expected '{episode_id}'.")
    if not resp.reviewed:
        raise ValueError(f"{PROOFREAD_RESPONSE}: set \"reviewed\": true once the transcript has been proofread.")

    store = corr_store.load_corrections(ep_dir, episode_id) or TranscriptCorrections(episode_id=episode_id)
    filtered = {f.line_id: f for f in task.filtered_segments}
    known = {ln.line_id for ln in draft.lines} | set(filtered)
    seen: set[str] = set()
    for item in resp.items:
        if item.line_id not in known:
            raise ValueError(f"{PROOFREAD_RESPONSE} contains unknown line_id: {item.line_id}")
        if item.line_id in seen:
            raise ValueError(f"{PROOFREAD_RESPONSE} lists {item.line_id} more than once.")
        seen.add(item.line_id)
        if not item.drop and item.line_id not in filtered and not (
            item.adjudicated_verbatim.strip() or item.standard_written.strip() or item.reduction_notes
        ):
            raise ValueError(f"{PROOFREAD_RESPONSE}: {item.line_id} has no corrected text.")

    restored = {(filtered[i.line_id].seg_id, filtered[i.line_id].text) for i in resp.items if i.line_id in filtered and not i.drop}
    base = draft.model_copy(deep=True)
    if restored:
        wx_doc = WhisperXDocument.model_validate_json((work_dir / "whisperx.json").read_text(encoding="utf-8"))
        base.lines, _ = pair_segments_with_cues(
            episode_id, wx_doc.segments, [],
            clean_match_threshold=cfg.nlp.srt_clean_match_threshold,
            keep_segments=_kept_segments(store) | restored,
        )

    by_id = {ln.line_id: ln for ln in base.lines}
    for item in resp.items:
        line = by_id.get(item.line_id)
        if line is None:
            continue  # dropping an already filtered segment
        prior = next(
            (c for c in store.corrections if c.seg_id == line.seg_id and c.asr_text == line.asr_text), None
        )
        corr = corr_store.correction_from_line(line, "proofread", drop=item.drop)
        if not item.drop:
            fallback = prior.adjudicated_verbatim if prior and not prior.drop else ""
            verbatim = item.adjudicated_verbatim.strip() or fallback or line.adjudicated_verbatim
            corr.diff_type = item.diff_type
            corr.adjudicated_verbatim = verbatim
            corr.standard_written = item.standard_written.strip() or verbatim
            corr.reduction_notes = list(item.reduction_notes)
            corr.keep = item.line_id in filtered or bool(prior and prior.keep)
        corr_store.upsert_correction(store, corr)
    store.reviewed = True
    corr_store.save_corrections(ep_dir, store)
    return base


def prepare_diff(
    episode_id: str,
    cfg: PipelineConfig,
    *,
    srt_path: Path | None = None,
    force_sync: bool = False,
    llm_backend_override: str | None = None,
    force: bool = False,
    reproofread: bool = False,
) -> tuple[AlignedEpisodeDocument, Path | None]:
    """Run Stage 2a sync + pairing and stage (or auto-run) the Stage 2b diff adjudication task."""
    ep_dir = cfg.episode_dir(episode_id)
    work_dir = ep_dir / "work"
    whisperx_path = work_dir / "whisperx.json"
    if not whisperx_path.exists():
        raise FileNotFoundError(f"Stage 1 output missing: {whisperx_path}. Run `fr-pipe ingest` first.")

    wx_doc = WhisperXDocument.model_validate_json(whisperx_path.read_text(encoding="utf-8"))
    audio_flac = work_dir / "audio_16k.flac"
    _protect_hand_edits(episode_id, cfg, force=force)
    store = corr_store.load_corrections(ep_dir, episode_id)

    # Resolve subtitle priority: explicit --srt > raw/*.{srt,vtt} > embedded.fr.srt
    resolved_srt = srt_path
    if resolved_srt is None:
        raw_dir = ep_dir / "raw"
        raw_subs = (
            [p for pat in ("*.srt", "*.vtt") for p in sorted(raw_dir.glob(pat))]
            if raw_dir.exists()
            else []
        )
        for cand in (*raw_subs[:1], work_dir / "embedded.fr.srt"):
            if cand.exists():
                resolved_srt = cand
                break

    drift_ms: float | None = None
    synced = False
    cues: list[CleanCue] = []
    if resolved_srt and resolved_srt.exists():
        is_external = resolved_srt.name != "embedded.fr.srt"
        if audio_flac.exists() and (is_external or force_sync):
            resolved_srt, drift_ms, synced = maybe_sync_srt(
                audio_flac,
                resolved_srt,
                work_dir,
                wx_doc.segments,
                threshold_ms=cfg.nlp.srt_drift_sync_threshold_ms,
                force_sync=force_sync,
            )
        else:
            cues_probe = load_clean_subtitles(resolved_srt)
            drift_ms, _ = measure_srt_drift_ms(wx_doc.segments, cues_probe)
            if (
                drift_ms is not None
                and drift_ms > cfg.nlp.srt_drift_sync_threshold_ms
                and audio_flac.exists()
            ):
                resolved_srt, drift_ms, synced = maybe_sync_srt(
                    audio_flac,
                    resolved_srt,
                    work_dir,
                    wx_doc.segments,
                    threshold_ms=cfg.nlp.srt_drift_sync_threshold_ms,
                    force_sync=False,
                )
        cues = load_clean_subtitles(resolved_srt)

    filtered: list[FilteredSegment] = []
    lines, task_items = pair_segments_with_cues(
        episode_id,
        wx_doc.segments,
        cues,
        clean_match_threshold=cfg.nlp.srt_clean_match_threshold,
        filtered_out=filtered,
        keep_segments=_kept_segments(store),
    )
    audio_only = not cues and not resolved_srt
    if audio_only:
        corr_store.apply_corrections(  # fail before touching any Stage 2 file
            AlignedEpisodeDocument(episode_id=episode_id, lines=lines), store, force=force
        )
    elif store and store.corrections and not force:
        raise DataSafetyError(
            f"{episode_id} has stored transcript corrections but subtitles were found ({resolved_srt}). "
            "Pass --force to switch to the subtitles."
        )

    draft_doc = AlignedEpisodeDocument(
        episode_id=episode_id,
        srt_source=str(resolved_srt) if resolved_srt else None,
        srt_drift_ms=drift_ms,
        ffsubsync_applied=synced,
        lines=lines,
    )
    (work_dir / "aligned_lines_draft.json").write_text(
        draft_doc.model_dump_json(indent=2), encoding="utf-8"
    )

    tasks_dir = work_dir / "tasks"
    if audio_only:
        reviewed = store is not None and store.reviewed
        if reproofread or (cfg.nlp.proofread_audio_only and not reviewed and draft_doc.lines):
            return _stage_proofread(
                episode_id, cfg, wx_doc, draft_doc, task_items, filtered, llm_backend_override, force
            )
        if reviewed:
            task_items = []
    cleanup_stale_task_files(tasks_dir, [PROOFREAD_REQUEST])

    if not task_items:
        # 100% clean matches or already-proofread ASR-only: finalize directly without an LLM pass
        cleanup_stale_task_files(tasks_dir, _DIFF_TASK_PATTERNS)
        final_doc = _finalize(episode_id, cfg, draft_doc, force=force)
        return final_doc, None

    request_path = tasks_dir / "stage2_diff_request.json"
    response_path = tasks_dir / "stage2_diff_response.json"
    manifest_path = tasks_dir / "stage2_diff_manifest.json"
    prompt_path = cfg.prompts_dir / "diff_adjudicator.md"

    threshold = cfg.llm.diff_shard_threshold
    if threshold is not None and threshold > 0 and len(task_items) > threshold:
        shards_data = split_balanced(task_items, threshold)
        shard_refs: list[TaskShardRef] = []
        keep_files: set[Path] = {manifest_path}
        all_auto = True
        for s_idx, shard_items in enumerate(shards_data, start=1):
            s_req = tasks_dir / f"stage2_diff_shard{s_idx:02d}_request.json"
            s_resp = tasks_dir / f"stage2_diff_shard{s_idx:02d}_response.json"
            keep_files.add(s_req)
            batch = DiffTaskBatch(
                episode_id=episode_id,
                shard_idx=s_idx,
                total_shards=len(shards_data),
                prompt_file=str(prompt_path),
                expected_response_path=str(s_resp),
                items=shard_items,
            )
            auto_resp = dispatch_or_prepare_task(
                request_payload=batch,
                request_path=s_req,
                response_path=s_resp,
                prompt_path=prompt_path,
                response_model=DiffTaskResponse,
                cfg=cfg,
                backend_override=llm_backend_override,
            )
            if auto_resp is None:
                all_auto = False
            shard_refs.append(
                TaskShardRef(
                    shard_idx=s_idx,
                    label=f"shard{s_idx:02d}",
                    item_count=len(shard_items),
                    prompt_file=str(prompt_path),
                    request_path=str(s_req),
                    response_path=str(s_resp),
                )
            )
        manifest = ShardedTaskManifest(
            stage="stage2_diff",
            episode_id=episode_id,
            total_items=len(task_items),
            shard_threshold=threshold,
            expected_merged_response_path=str(response_path),
            shards=shard_refs,
        )
        manifest_path.write_text(manifest.model_dump_json(indent=2), encoding="utf-8")
        cleanup_stale_task_files(
            tasks_dir,
            ["stage2_diff_request.json", "stage2_diff_shard*_request.json"],
            keep=keep_files,
        )
        if all_auto:
            final_doc = apply_diff(episode_id, cfg, force=force)
            return final_doc, None
        return draft_doc, manifest_path

    cleanup_stale_task_files(
        tasks_dir,
        ["stage2_diff_manifest.json", "stage2_diff_shard*_request.json"],
    )
    batch = DiffTaskBatch(
        episode_id=episode_id,
        prompt_file=str(prompt_path),
        expected_response_path=str(response_path),
        items=task_items,
    )
    auto_resp = dispatch_or_prepare_task(
        request_payload=batch,
        request_path=request_path,
        response_path=response_path,
        prompt_path=prompt_path,
        response_model=DiffTaskResponse,
        cfg=cfg,
        backend_override=llm_backend_override,
    )
    if auto_resp is not None:
        final_doc = apply_diff(episode_id, cfg, force=force)
        return final_doc, None
    return draft_doc, request_path


def _finalize(
    episode_id: str, cfg: PipelineConfig, base: AlignedEpisodeDocument, *, force: bool
) -> AlignedEpisodeDocument:
    ep_dir = cfg.episode_dir(episode_id)
    if corr_store.is_audio_only(base):
        doc = corr_store.write_aligned(ep_dir, base, force=force)
    else:
        doc = base
        safe_write_text(ep_dir / "work" / "aligned_lines.json", doc.model_dump_json(indent=2))
        corr_store.base_path(ep_dir).unlink(missing_ok=True)
        corr_store.written_path(ep_dir).unlink(missing_ok=True)
    LedgerDB(cfg.db_path).update_episode_status(episode_id, "diffed")
    return doc


def apply_diff(episode_id: str, cfg: PipelineConfig, *, force: bool = False) -> AlignedEpisodeDocument:
    """Validate stage2_diff (monolithic or sharded) or proofreading response and write work/aligned_lines.json."""
    work_dir = cfg.episode_dir(episode_id) / "work"
    draft_path = work_dir / "aligned_lines_draft.json"
    if not draft_path.exists():
        raise FileNotFoundError(f"Run `fr-pipe prepare-diff --episode {episode_id}` first.")

    draft = AlignedEpisodeDocument.model_validate_json(draft_path.read_text(encoding="utf-8"))
    _protect_hand_edits(episode_id, cfg, force=force)
    request = work_dir / "tasks" / PROOFREAD_REQUEST
    if request.exists():
        doc = _finalize(episode_id, cfg, _apply_proofread(episode_id, cfg, draft), force=force)
        # Corrections now live in the store; close the gate so a later apply-diff cannot replay them.
        request.replace(request.with_name("stage2_proofread_applied.json"))
        (work_dir / "tasks" / PROOFREAD_RESPONSE).replace(
            work_dir / "tasks" / "stage2_proofread_applied_response.json"
        )
        return doc
    ep_dir = cfg.episode_dir(episode_id)
    has_task = any((work_dir / "tasks" / n).exists() for n in _DIFF_TASK_PATTERNS[:2])
    if not has_task and corr_store.is_audio_only(draft) and corr_store.base_path(ep_dir).exists():
        draft = corr_store.read_doc(corr_store.base_path(ep_dir))
    else:
        _merge_adjudications(draft, _load_adjudications(work_dir, episode_id))
    return _finalize(episode_id, cfg, draft, force=force)
