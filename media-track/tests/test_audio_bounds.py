"""Unit tests for Stage 5 boundary-clamped audio padding and condensed interval merging."""

from fr_media.models import AlignedLine
from fr_media.stage5_media import compute_clamped_clip_bounds, merge_speech_intervals, prepare_tts_text


def _al(lid: str, start: float, end: float) -> AlignedLine:
    return AlignedLine(
        line_id=lid,
        seg_id=lid,
        chunk_idx=1,
        start=start,
        end=end,
        asr_text="test",
        adjudicated_verbatim="test",
        standard_written="test",
    )


def test_clamped_bounds_prevent_neighbor_bleed() -> None:
    lines = [
        _al("l1", 1.00, 3.00),
        # Tight 0.10s gap after l1, tight 0.04s gap before l3
        _al("l2", 3.10, 5.00),
        _al("l3", 5.04, 7.00),
        # Overlapping next line (gap <= 0)
        _al("l4", 6.90, 8.50),
    ]
    # Isolated left side on l1 gets full 0.15s lead-in; right side clamped to gap(0.10) - guard(0.03) = 0.07s
    s1, e1 = compute_clamped_clip_bounds(0, lines, 10.0, pad_before=0.15, pad_after=0.20, min_neighbor_guard=0.03)
    assert s1 == 0.85
    assert e1 == 3.07
    assert e1 < lines[1].start

    # l2 left clamped to 0.07s, right clamped to 0.01s (0.04 - 0.03)
    s2, e2 = compute_clamped_clip_bounds(1, lines, 10.0, pad_before=0.15, pad_after=0.20, min_neighbor_guard=0.03)
    assert s2 == 3.03
    assert e2 == 5.01
    assert s2 > lines[0].end
    assert e2 < lines[2].start

    # l3 right overlaps l4 -> zero right padding
    s3, e3 = compute_clamped_clip_bounds(2, lines, 10.0, pad_before=0.15, pad_after=0.20, min_neighbor_guard=0.03)
    assert e3 == 7.0


def test_merge_speech_intervals() -> None:
    merged = merge_speech_intervals(
        [(1.0, 2.5), (2.7, 4.0), (10.0, 12.0)],
        duration_sec=15.0,
        merge_gap_ms=400,
        pad_ms=150,
    )
    # First two overlap/merge after padding; third stays separate
    assert len(merged) == 2
    assert merged[0] == (0.85, 4.15)
    assert merged[1] == (9.85, 12.15)


def test_prepare_tts_text_contractions_and_reflexive_guard() -> None:
    assert prepare_tts_text("T'as pas de quoi t'payer un café ?") == "Ta pas de quoi t'payer un café ?"
    assert prepare_tts_text("Bah, t'es en avance ?") == "Bah, té en avance ?"
    assert prepare_tts_text("Bon, t’auras compris le principe.") == "Bon, toras compris le principe."
    # Negative lookbehind MUST preserve standard reflexive 'tu t'es'
    assert prepare_tts_text("Tu t'es surpassé, Benjamin.") == "Tu t'es surpassé, Benjamin."
    assert prepare_tts_text("Comment allez-vous ?") == "Comment tallez-vous ?"
