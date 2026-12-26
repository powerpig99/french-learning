"""Unit tests for Stage 5 boundary-clamped audio padding, condensed merging, and TTS retry hygiene."""

import asyncio
from pathlib import Path
import sys
import types

import pytest

from fr_media.config import load_config
from fr_media.models import AlignedLine
from fr_media.stage5_media import (
    _synthesize_edge_tts_jobs,
    compute_clamped_clip_bounds,
    merge_speech_intervals,
    prepare_tts_text,
)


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
    assert prepare_tts_text("tu as -> t'as") == "tu as ... ta"


def test_tts_config_defaults_no_nested_retries_and_tail_retry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg = load_config()
    # French dual voices MUST be preserved
    assert cfg.media.slow_tts.voice_f == "fr-FR-DeniseNeural"
    assert cfg.media.slow_tts.voice_m == "fr-FR-HenriNeural"
    assert (cfg.nlp.min_words, cfg.nlp.max_words) == (3, 18)
    assert (cfg.nlp.min_duration_sec, cfg.nlp.max_duration_sec) == (1.2, 7.5)

    seen_calls: list[dict] = []

    class FakeCommunicate:
        def __init__(self, **kwargs):
            seen_calls.append(kwargs)
            self.kwargs = kwargs

        async def save(self, path: str) -> None:
            # Fail the entire first pass (3 attempts) for clip 2 so sequential tail-retry exercises pass 2
            if "fail_first" in path and len([c for c in seen_calls if c["text"] == self.kwargs["text"]]) <= 3:
                raise RuntimeError("transient WS 1006 throttle")
            Path(path).write_bytes(b"\x00" * 600)

    async def _instant_sleep(_delay: float) -> None:
        return None

    fake_mod = types.ModuleType("edge_tts")
    fake_mod.Communicate = FakeCommunicate
    monkeypatch.setitem(sys.modules, "edge_tts", fake_mod)
    monkeypatch.setattr(asyncio, "sleep", _instant_sleep)

    out_ok = tmp_path / "c1_slow.mp3"
    out_retry = tmp_path / "c2_fail_first_slow.mp3"
    done, fallbacks = asyncio.run(
        _synthesize_edge_tts_jobs(
            [
                ("T'as compris ?", "fr-FR-DeniseNeural", "-25%", out_ok),
                ("C'est pas grave.", "fr-FR-HenriNeural", "-25%", out_retry),
            ],
            fallback_voice="fr-FR-DeniseNeural",
        )
    )
    assert done == 2
    assert fallbacks == 0
    assert out_ok.exists() and out_ok.stat().st_size == 600
    assert out_retry.exists() and out_retry.stat().st_size == 600
    assert seen_calls and all(c["max_retries"] == 0 for c in seen_calls)
    # First clip should have French contraction patched before hitting edge_tts
    assert any(c["text"] == "Ta compris ?" for c in seen_calls)
    # Third attempt of pass 1 on male voice should have attempted fallback voice Denise
    henri_attempts = [c for c in seen_calls if c["text"] == "C'est pas grave."]
    assert len(henri_attempts) == 4
    assert henri_attempts[2]["voice"] == "fr-FR-DeniseNeural"
    assert henri_attempts[3]["voice"] == "fr-FR-HenriNeural"


def test_find_french_audio_stream_multi_audio_and_demotions() -> None:
    from fr_media.stage1_asr import find_french_audio_stream

    # Lupin S02 layout: Italian default track #1, French original track #2
    s02_meta = {
        "streams": [
            {"index": 0, "codec_type": "video"},
            {"index": 1, "codec_type": "audio", "disposition": {"default": 1}, "tags": {"language": "ita", "title": "By Pir8"}},
            {"index": 2, "codec_type": "audio", "disposition": {"default": 0}, "tags": {"language": "fre", "title": "Original Audio"}},
        ]
    }
    assert find_french_audio_stream(s02_meta) == 2

    # Lupin S04 layout: ITA #1, ENG #2, FRE #3
    s04_meta = {
        "streams": [
            {"index": 0, "codec_type": "video"},
            {"index": 1, "codec_type": "audio", "tags": {"language": "ita"}},
            {"index": 2, "codec_type": "audio", "tags": {"language": "eng"}},
            {"index": 3, "codec_type": "audio", "tags": {"language": "fre"}},
        ]
    }
    assert find_french_audio_stream(s04_meta) == 3

    # Demote French audio-description / commentary tracks below normal French dialogue
    ad_meta = {
        "streams": [
            {"index": 1, "codec_type": "audio", "disposition": {"default": 1, "visual_impaired": 1}, "tags": {"language": "fra", "title": "French AD"}},
            {"index": 2, "codec_type": "audio", "disposition": {"comment": 1}, "tags": {"language": "fra", "title": "Commentary"}},
            {"index": 3, "codec_type": "audio", "disposition": {"default": 0}, "tags": {"language": "fra", "title": "French"}},
        ]
    }
    assert find_french_audio_stream(ad_meta) == 3

    # Single unlabeled audio stream -> None (falls back to ffmpeg default)
    unlabeled = {"streams": [{"index": 1, "codec_type": "audio", "tags": {}}]}
    assert find_french_audio_stream(unlabeled) is None


def test_stage5_slice_and_condensed_pass_audio_stream_map(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import fr_media.stage5_media as s5

    calls: list[list[str]] = []

    def _fake_ffmpeg(args: list[str]) -> None:
        calls.append(args)
        Path(args[-1]).write_bytes(b"fake")

    monkeypatch.setattr(s5, "_run_ffmpeg", _fake_ffmpeg)
    cfg = load_config()
    src = tmp_path / "Lupin.2x01.ITA.FRA.mkv"
    src.write_bytes(b"")

    s5.slice_audio_clip(src, tmp_path / "clip.mp3", 1.0, 3.0, audio_stream_idx=2)
    assert "-map" in calls[0]
    assert calls[0][calls[0].index("-map") + 1] == "0:2"

    s5.build_condensed_audio(src, [(1.0, 2.0)], 10.0, tmp_path / "cond.mp3", cfg, audio_stream_idx=2)
    assert "-map" in calls[1]
    assert calls[1][calls[1].index("-map") + 1] == "0:2"


def test_verify_media_notes_flags_unpatched_ne_dropped_negative_plus_advisory() -> None:
    import importlib
    import sys
    from types import SimpleNamespace

    scripts_dir = str(Path(__file__).resolve().parents[2] / "scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    bmn = importlib.import_module("build_media_notes")

    def _make_mod(ear_items: list[dict]) -> SimpleNamespace:
        return SimpleNamespace(
            META={
                "slug": "test-ep",
                "order": 99,
                "storage_key": "test_ep_v1",
                "short_title": "Test",
                "card_title": "Test",
                "card_summary": "Summary",
                "title": "Test",
                "lead": "Lead",
                "context_summary": "Context",
                "total_chapters": 4,
                "excluded_names": [],
            },
            ACTS=[{"act": 1, "title": "Act 1"}],
            VOCAB_ITEMS=[
                {
                    "id": "v01",
                    "voice": "F",
                    "term": "essayer",
                    "pos": "v.",
                    "register": "Standard",
                    "meaning": "to try",
                    "usage": "common",
                    "spoken": "C'est pas forcément plus rapide.",
                    "standard": "Cela n'est pas forcément plus rapide.",
                    "english": "It's not necessarily faster.",
                    "ipa_cue": "/ply ʁa.pid/",
                    "has_reduction": True,
                }
            ],
            GRAMMAR_PATTERNS=[
                {
                    "title": "Negation",
                    "examples": [
                        {
                            "id": "g01",
                            "voice": "M",
                            "spoken": "Tu viens pas ? — Moi non plus.",
                            "standard": "Tu ne viens pas ? — Moi non plus.",
                            "english": "Not coming? — Me neither.",
                        },
                        {
                            "id": "g02",
                            "voice": "M",
                            "spoken": "J'ai plus aucun réseau ici.",
                            "standard": "Je n'ai plus aucun réseau ici.",
                            "english": "I have no signal at all here.",
                        },
                    ],
                }
            ],
            CULTURAL_NOTES=[
                {
                    "id": "c01",
                    "voice": "F",
                    "term": "note",
                    "register": "Standard",
                    "explanation": "info",
                    "french": "Bonjour tout le monde.",
                    "english": "Hello everyone.",
                    "ipa_cue": "/bɔ̃.ʒuʁ/",
                }
            ],
            EAR_DRILLS=ear_items,
            SITUATIONAL_DRILLS=[
                {
                    "id": "sit01",
                    "voice": "F",
                    "prompt": "Prompt",
                    "hint": "Hint",
                    "model_spoken": "Ça marche très bien.",
                    "model_standard": "Cela marche très bien.",
                    "english": "That works very well.",
                }
            ],
        )

    # Unpatched ne-dropped negative 'plus' before consonant triggers 1 advisory (non-blocking)
    mod_unpatched = _make_mod(
        [
            {
                "id": "ear07",
                "voice": "M",
                "spoken": "Cette vieille serrure marche plus du tout !",
                "standard": "Cette vieille serrure ne fonctionne plus du tout !",
                "question": "Q",
                "options": ["A", "B"],
                "correct": 0,
                "english": "This old lock doesn't work at all anymore!",
                "explain": "Silent -s in negative plus.",
            }
        ]
    )
    stats_unpatched = bmn.verify_media_notes_module(mod_unpatched, "test-ep", check_copyright=False)
    assert stats_unpatched["tts_advisories"] == 1

    # Patched with tts_spoken drops advisories to 0 (comparative 'pas plus rapide', 'non plus', and vowel liaison 'plus aucun' stay 0)
    mod_patched = _make_mod(
        [
            {
                "id": "ear07",
                "voice": "M",
                "spoken": "Cette vieille serrure marche plus du tout !",
                "tts_spoken": "Cette vieille serrure marche plu du tout !",
                "standard": "Cette vieille serrure ne fonctionne plus du tout !",
                "question": "Q",
                "options": ["A", "B"],
                "correct": 0,
                "english": "This old lock doesn't work at all anymore!",
                "explain": "Silent -s in negative plus.",
            }
        ]
    )
    stats_patched = bmn.verify_media_notes_module(mod_patched, "test-ep", check_copyright=False)
    assert stats_patched["tts_advisories"] == 0

    # Unpatched imperative '-es-en' (e.g. goûtes-en / parles-en) triggers 1 advisory; patched tts_spoken clears it
    mod_es_en = _make_mod(
        [
            {
                "id": "ear03",
                "voice": "F",
                "spoken": "Ces abricots sont parfaits : goûtes-en un !",
                "standard": "Ces abricots sont parfaits : goûtes-en un !",
                "question": "Q",
                "options": ["A", "B"],
                "correct": 0,
                "english": "These apricots are perfect: taste one!",
                "explain": "Euphonic -s liaison.",
            }
        ]
    )
    stats_es_en = bmn.verify_media_notes_module(mod_es_en, "test-ep", check_copyright=False)
    assert stats_es_en["tts_advisories"] == 1

    mod_es_en_patched = _make_mod(
        [
            {
                "id": "ear03",
                "voice": "F",
                "spoken": "Ces abricots sont parfaits : goûtes-en un !",
                "tts_spoken": "Ces abricots sont parfaits : goûte zan un !",
                "standard": "Ces abricots sont parfaits : goûtes-en un !",
                "question": "Q",
                "options": ["A", "B"],
                "correct": 0,
                "english": "These apricots are perfect: taste one!",
                "explain": "Euphonic -s liaison.",
            }
        ]
    )
    assert bmn.verify_media_notes_module(mod_es_en_patched, "test-ep", check_copyright=False)["tts_advisories"] == 0

    # META['total_chapters'] != 4 must fail hard (render_shell_html hardcodes 4 guided chapters)
    mod_bad_chapters = _make_mod(mod_patched.EAR_DRILLS)
    mod_bad_chapters.META = dict(mod_bad_chapters.META, total_chapters=5)
    try:
        bmn.verify_media_notes_module(mod_bad_chapters, "test-ep", check_copyright=False)
        raise AssertionError("Expected SystemExit for total_chapters=5")
    except SystemExit as exc:
        assert "total_chapters" in str(exc)
