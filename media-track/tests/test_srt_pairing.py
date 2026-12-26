"""Unit tests for Stage 2 subtitle SDH stripping, VTT loading, spoken-French routing, drift, and pairing."""

from pathlib import Path

import pytest

from fr_media.config import PipelineConfig
from fr_media.models import TranscriptSegment, WhisperXDocument
from fr_media.stage2_diff import (
    CleanCue,
    has_french_spoken_features,
    load_clean_subtitles,
    measure_srt_drift_ms,
    normalize_for_match,
    pair_segments_with_cues,
    prepare_diff,
    strip_sdh,
)


def test_strip_sdh_and_normalize() -> None:
    text, multi = strip_sdh("<i>[musique]</i> LUCAS : Je n'sais pas ! (rires)")
    assert text == "Je n'sais pas !"
    assert multi is False

    text2, multi2 = strip_sdh("- Tu viens ?\n- J'arrive !")
    assert multi2 is True
    assert "Tu viens ?" in text2

    assert normalize_for_match("Où est-ce qu’il est ?") == "ou est ce qu'il est"


def test_drift_measurement() -> None:
    segs = [
        TranscriptSegment(seg_id="s1", start=10.0, end=12.5, text="Bonjour comment allez vous aujourd'hui"),
        TranscriptSegment(seg_id="s2", start=20.0, end=23.0, text="Je ne sais pas ou sont les cles"),
        TranscriptSegment(seg_id="s3", start=30.0, end=33.0, text="On se retrouve devant la gare"),
    ]
    # Shift cues by +420 ms (> 250 ms threshold)
    cues = [
        CleanCue(start=10.42, end=12.92, text="Bonjour, comment allez-vous aujourd'hui ?"),
        CleanCue(start=20.42, end=23.42, text="Je ne sais pas où sont les clés."),
        CleanCue(start=30.42, end=33.42, text="On se retrouve devant la gare."),
    ]
    drift_ms, anchors = measure_srt_drift_ms(segs, cues)
    assert anchors == 3
    assert drift_ms is not None
    assert 400.0 <= drift_ms <= 440.0


def test_pairing_clean_match_bypass_and_hallucination_discard() -> None:
    segs = [
        # Hallucination during intro music (low logprob, high no_speech_prob, no overlapping SRT)
        TranscriptSegment(
            seg_id="s0",
            start=0.5,
            end=2.5,
            text="Merci d'avoir regardé cette vidéo",
            avg_logprob=-1.5,
            no_speech_prob=0.8,
        ),
        # Clean match (>= 0.92 similarity -> skips LLM)
        TranscriptSegment(
            seg_id="s1",
            start=5.0,
            end=7.5,
            text="On se retrouve devant la gare.",
            avg_logprob=-0.2,
            no_speech_prob=0.05,
        ),
        # Spoken reduction (< 0.92 -> goes to diff adjudication task with +-1 context)
        TranscriptSegment(
            seg_id="s2",
            start=8.0,
            end=10.5,
            text="Chais pas où t'as mis les clés.",
            avg_logprob=-0.25,
            no_speech_prob=0.05,
        ),
        TranscriptSegment(
            seg_id="s3",
            start=11.0,
            end=13.0,
            text="Elles sont sur la table.",
            avg_logprob=-0.18,
            no_speech_prob=0.04,
        ),
    ]
    cues = [
        CleanCue(start=5.0, end=7.5, text="On se retrouve devant la gare."),
        CleanCue(start=8.0, end=10.5, text="Je ne sais pas où tu as mis les clés."),
        CleanCue(start=11.0, end=13.0, text="Elles sont sur la table."),
    ]

    lines, tasks = pair_segments_with_cues("ep01", segs, cues, clean_match_threshold=0.92)
    # Hallucination s0 discarded -> 3 lines left
    assert len(lines) == 3
    assert lines[0].diff_type == "clean_match"
    assert lines[2].diff_type == "clean_match"

    # Only s2 enters LLM task with +-1 context
    assert len(tasks) == 1
    assert tasks[0].line_id == lines[1].line_id
    assert "gare" in tasks[0].prev_context
    assert "table" in tasks[0].next_context


def test_long_sentence_ne_drop_is_not_swallowed_as_clean_match() -> None:
    # Even though character similarity is ~0.95 (> 0.92), dropping 'ne' must NOT bypass adjudication!
    segs = [
        TranscriptSegment(
            seg_id="s1",
            start=1.0,
            end=4.5,
            text="Je comprends vraiment pas pourquoi tu dis ça devant tout le monde.",
        )
    ]
    cues = [
        CleanCue(
            start=1.0,
            end=4.5,
            text="Je ne comprends vraiment pas pourquoi tu dis ça devant tout le monde.",
        )
    ]
    lines, tasks = pair_segments_with_cues("ep01", segs, cues, clean_match_threshold=0.92)
    assert len(lines) == 1
    assert len(tasks) == 1
    assert lines[0].similarity >= 0.92


def test_real_video_hallucinations_and_multiline_cue_splitting() -> None:
    segs = [
        # Punctuation-only glitch
        TranscriptSegment(seg_id="p1", start=1.0, end=1.02, text="...", avg_logprob=-0.6, no_speech_prob=0.0),
        # Broadcast French Whisper hallucination with high confidence and no_speech_prob=0.0
        TranscriptSegment(seg_id="h1", start=2.0, end=4.0, text="Sous-titrage ST' 501", avg_logprob=-0.15, no_speech_prob=0.0),
        # Consecutive empty-SRT repetition loop (3+ identical)
        TranscriptSegment(seg_id="r1", start=5.0, end=5.4, text="Fous-le.", avg_logprob=-0.8, no_speech_prob=0.0),
        TranscriptSegment(seg_id="r2", start=5.5, end=5.9, text="Fous-le.", avg_logprob=-0.8, no_speech_prob=0.0),
        TranscriptSegment(seg_id="r3", start=6.0, end=6.4, text="Fous-le.", avg_logprob=-0.8, no_speech_prob=0.0),
        # Slightly shifted short utterance ("C'est bon.")
        TranscriptSegment(seg_id="ok1", start=37.60, end=38.62, text="C'est bon.", avg_logprob=-0.5, no_speech_prob=0.0),
        # Multi-speaker SRT cue split across 2 Whisper segments
        TranscriptSegment(seg_id="m1", start=184.74, end=185.76, text="Figure-toi que j'ai un job.", avg_logprob=-0.2, no_speech_prob=0.0),
        TranscriptSegment(seg_id="m2", start=186.48, end=187.80, text="Un job ?", avg_logprob=-0.2, no_speech_prob=0.0),
    ]
    cues = [
        CleanCue(start=38.48, end=39.36, text="C'est bon.", sublines=["C'est bon."]),
        CleanCue(
            start=184.70,
            end=187.80,
            text="- Figure-toi que j'ai un job. - Un job ?",
            raw_multiline_dialogue=True,
            sublines=["Figure-toi que j'ai un job.", "Un job ?"],
        ),
    ]
    lines, tasks = pair_segments_with_cues("ep01", segs, cues, clean_match_threshold=0.92)
    assert [ln.adjudicated_verbatim for ln in lines] == [
        "C'est bon.",
        "Figure-toi que j'ai un job.",
        "Un job ?",
    ]
    assert tasks == []


def test_strip_sdh_continuation_dash_inline_speakers_and_wrapped_single_speaker() -> None:
    text, multi = strip_sdh("Je voulais dire, -")
    assert text == "Je voulais dire,"
    assert not multi

    text2, multi2 = strip_sdh("Tu viens ? -Non, je reste.")
    assert multi2
    assert "Tu viens ?" in text2
    assert "Non, je reste." in text2

    # Wrapped single-speaker line with leading dash only on line 1 must stay single-speaker
    text3, multi3 = strip_sdh("- Je crois que\nc'est vrai.")
    assert not multi3
    assert text3 == "Je crois que c'est vrai."


def test_vtt_loading_and_verbatim_spoken_french_routing(tmp_path: Path) -> None:
    assert has_french_spoken_features("T'as l'argent ?")
    assert has_french_spoken_features("J'ai pas la thune.")
    assert has_french_spoken_features("Bah, t'es en avance ?")
    assert has_french_spoken_features("T'inquiète, on va le doubler.")
    assert has_french_spoken_features("Je te demande pas ce que t'as fait.")
    # Standard reflexive 'tu t'es', standard negation, and comparative 'plus' must NOT trigger false alerts
    assert not has_french_spoken_features("Tu t'es surpassé, Benjamin.")
    assert not has_french_spoken_features("Je n'ai pas la clé.")
    assert not has_french_spoken_features("Ne t'inquiète pas, ça va aller.")
    assert not has_french_spoken_features("C'est plus grand que prévu.")

    vtt = tmp_path / "lupin.fr.vtt"
    vtt.write_text(
        "WEBVTT\n"
        "X-TIMESTAMP-MAP=LOCAL:00:00:00.000,MPEGTS:180000\n\n"
        "1\n"
        "00:00:01.000 --> 00:00:03.500\n"
        "T'as l'argent ?\n\n"
        "2\n"
        "00:00:04.000 --> 00:00:06.500\n"
        "Tu t'es surpassé, Benjamin.\n",
        encoding="utf-8",
    )
    cues = load_clean_subtitles(vtt)
    assert len(cues) == 2

    segs = [
        TranscriptSegment(seg_id="s1", chunk_idx=1, start=1.0, end=3.5, text="T'as l'argent ?"),
        TranscriptSegment(seg_id="s2", chunk_idx=1, start=4.0, end=6.5, text="Tu t'es surpassé, Benjamin."),
    ]
    lines, tasks = pair_segments_with_cues("ep01", segs, cues)
    assert len(lines) == 2
    # Line 1 is exact ASR==SRT match, yet has verbatim 'T'as' -> MUST enter Stage 2 task!
    assert lines[0].diff_type == "spoken_reduction"
    assert [t.line_id for t in tasks] == [lines[0].line_id]
    # Line 2 is standard reflexive 'tu t'es' -> clean_match bypasses Stage 2
    assert lines[1].diff_type == "clean_match"


def test_prepare_diff_prefers_raw_subs_over_embedded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg = PipelineConfig()
    monkeypatch.setattr(PipelineConfig, "data_dir", property(lambda self: tmp_path / "data"))
    monkeypatch.setattr(PipelineConfig, "episodes_dir", property(lambda self: tmp_path / "episodes"))

    ep_id = "ep_sub_prio"
    ep_dir = cfg.episode_dir(ep_id)
    raw_dir = ep_dir / "raw"
    work_dir = ep_dir / "work"
    raw_dir.mkdir(parents=True)
    work_dir.mkdir(parents=True)

    wx = WhisperXDocument(
        episode_id=ep_id,
        backend="mlx_local",
        model="test",
        duration_sec=10.0,
        segments=[TranscriptSegment(seg_id="s1", chunk_idx=1, start=1.0, end=3.5, text="On se retrouve demain.")],
    )
    (work_dir / "whisperx.json").write_text(wx.model_dump_json(), encoding="utf-8")
    (work_dir / "embedded.fr.srt").write_text(
        "1\n00:00:01,000 --> 00:00:03,500\nEmbedded subtitle text.\n", encoding="utf-8"
    )
    raw_srt = raw_dir / "custom.fr.srt"
    raw_srt.write_text(
        "1\n00:00:01,000 --> 00:00:03,500\nOn se retrouve demain.\n", encoding="utf-8"
    )

    doc, req_path = prepare_diff(ep_id, cfg)
    assert doc.srt_source == str(raw_srt)
    assert req_path is None


