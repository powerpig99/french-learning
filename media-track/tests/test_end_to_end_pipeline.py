"""End-to-end integration tests for Stages 1-6, Colab cleanup safety, HTML Scene Reader, and Anki export."""

from __future__ import annotations

import json
import subprocess
import zipfile
from pathlib import Path
from unittest.mock import patch

import pytest

from fr_media.cli import run_episode_pipeline
from fr_media.config import PipelineConfig
from fr_media.db import LedgerDB
from fr_media.models import (
    DiffAdjudicationItem,
    DiffTaskResponse,
    ExtractedMwe,
    GuideFootnote,
    GuideTaskResponse,
    CardEnrichment,
    GrammarNote,
    MweTaskResponse,
    TranscriptSegment,
    WhisperXDocument,
)
from fr_media.stage1_asr import assign_chunks, extract_audio_and_embedded_srt, run_colab_batch
from fr_media.stage2_diff import apply_diff, prepare_diff
from fr_media.stage3_filter import apply_filter, prepare_filter
from fr_media.stage4_guide import apply_guide, prepare_guide, run_curation
from fr_media.stage5_media import build_chunk_media
from fr_media.stage5_reader import build_scene_reader
from fr_media.stage6_anki import export_chunk_apkg


def test_assign_chunks_splits_on_silence_gap() -> None:
    # Two clusters around a 10-minute mark with a 6-second silence gap at 592..598s
    segs = [
        TranscriptSegment(seg_id="s1", start=10.0, end=14.0, text="Un"),
        TranscriptSegment(seg_id="s2", start=588.0, end=592.0, text="Deux"),
        TranscriptSegment(seg_id="s3", start=598.0, end=602.0, text="Trois"),
        TranscriptSegment(seg_id="s4", start=700.0, end=705.0, text="Quatre"),
    ]
    ordered, chunks = assign_chunks(segs, duration_sec=710.0, chunk_minutes=10)
    assert len(chunks) == 2
    assert ordered[0].chunk_idx == 1
    assert ordered[1].chunk_idx == 1
    assert ordered[2].chunk_idx == 2
    assert ordered[3].chunk_idx == 2
    # Cut point should be midpoint of 592..598 = 595.0
    assert chunks[0].end == 595.0


def test_colab_batch_stops_session_on_mid_run_failure(tmp_path: Path) -> None:
    cfg = PipelineConfig()
    calls: list[list[str]] = []

    def fake_run(cmd: list[str], capture_output: bool = True, text: bool = True):
        calls.append(cmd)
        # Fail during `colab upload` to simulate a mid-batch crash
        if len(cmd) >= 2 and cmd[0] == "colab" and cmd[1] == "upload":
            return subprocess.CompletedProcess(cmd, returncode=1, stdout="", stderr="simulated network drop")
        return subprocess.CompletedProcess(cmd, returncode=0, stdout="", stderr="")

    audio = tmp_path / "audio_16k.flac"
    audio.write_bytes(b"fake")
    with patch("fr_media.stage1_asr.subprocess.run", side_effect=fake_run):
        with pytest.raises(RuntimeError, match="simulated network drop"):
            run_colab_batch([("ep_test", audio, tmp_path, 0.0)], cfg)

    # Verify `colab stop -s fr-asr-batch` was ALWAYS invoked in finally
    assert any(c[:3] == ["colab", "stop", "-s"] and c[3] == cfg.asr.colab_cli.session_name for c in calls)


def test_full_pipeline_synthetic_video_to_reader_and_apkg(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Exercise real ffmpeg extraction, Stage 2/3/4 agent_handoff JSON contracts,
    real spaCy fr_dep_news_trf lemmatization, real Lexique 3.83 lookup,
    real ffmpeg audio/WebP/condensed slicing, HTML Scene Reader rendering,
    and portable genanki .apkg packaging on a synthetic 12-second video.
    """
    cfg = PipelineConfig()
    cfg.media.slow_tts.enabled = False  # Keep unit test offline & deterministic (edge-tts tested separately)

    # Redirect data_dir and episodes_dir into tmp_path via monkeypatch on MEDIA_TRACK_ROOT properties
    monkeypatch.setattr(PipelineConfig, "data_dir", property(lambda self: tmp_path / "data"))
    monkeypatch.setattr(PipelineConfig, "episodes_dir", property(lambda self: tmp_path / "episodes"))

    ep_id = "pilot_synth_e01"
    ep_dir = cfg.episode_dir(ep_id)
    raw_dir = ep_dir / "raw"
    work_dir = ep_dir / "work"
    raw_dir.mkdir(parents=True)

    # Generate a 12-second synthetic MP4 with color bars + 440Hz tone via ffmpeg
    video_path = raw_dir / "pilot.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-f", "lavfi", "-i", "testsrc=duration=12:size=640x360:rate=24",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=12",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
            str(video_path),
        ],
        check=True,
    )

    srt_path = raw_dir / "pilot.fr.srt"
    srt_path.write_text(
        "1\n00:00:01,000 --> 00:00:03,800\nBonjour, je cherche la clé du bureau.\n\n"
        "2\n00:00:04,200 --> 00:00:07,000\nJe ne sais pas où tu as mis la clé.\n\n"
        "3\n00:00:07,500 --> 00:00:10,200\nCe n'est pas grave, on y va quand même.\n",
        encoding="utf-8",
    )

    # Stage 1a: Real ffmpeg audio extraction
    audio_flac, resolved_srt, dur = extract_audio_and_embedded_srt(video_path, work_dir, external_srt=srt_path)
    assert audio_flac.exists()
    assert resolved_srt == srt_path
    assert dur >= 11.5

    # Seed minimal known lemmas (simulating early A1 learner)
    db = LedgerDB(cfg.db_path)
    db.bulk_upsert_lemmas(
        [
            ("bonjour", "INTJ"), ("je", "PRON"), ("tu", "PRON"), ("on", "PRON"), ("ce", "PRON"),
            ("être", "VERB"), ("être", "AUX"), ("avoir", "VERB"), ("avoir", "AUX"),
            ("aller", "VERB"), ("savoir", "VERB"), ("mettre", "VERB"),
            ("le", "DET"), ("de", "ADP"), ("ne", "ADV"), ("pas", "ADV"), ("où", "ADV"), ("y", "PRON"),
        ],
        status="known",
        source="tutoring_class",
    )
    db.upsert_episode(ep_id, str(video_path), str(srt_path), "mlx_local", False, 1, "ingested")

    # Write Stage 1 normalized whisperx.json (simulating spoken contractions in line 2 & 3)
    wx = WhisperXDocument(
        episode_id=ep_id,
        backend="mlx_local",
        model="mlx-community/whisper-large-v3-mlx",
        duration_sec=dur,
        segments=[
            TranscriptSegment(seg_id="s1", chunk_idx=1, start=1.0, end=3.8, text="Bonjour, je cherche la clé du bureau."),
            TranscriptSegment(seg_id="s2", chunk_idx=1, start=4.2, end=7.0, text="Chais pas où t'as mis la clé."),
            TranscriptSegment(seg_id="s3", chunk_idx=1, start=7.5, end=10.2, text="C'est pas grave, on y va quand même."),
        ],
    )
    wx.segments, wx.chunks = assign_chunks(wx.segments, dur)
    (work_dir / "whisperx.json").write_text(wx.model_dump_json(indent=2), encoding="utf-8")

    # Stage 2: prepare-diff -> agent_handoff response -> apply-diff
    _draft, diff_req = prepare_diff(ep_id, cfg, srt_path=srt_path)
    assert diff_req is not None and diff_req.exists()
    req_data = json.loads(diff_req.read_text(encoding="utf-8"))
    # Line 1 is a clean match (>= 0.92) and bypassed LLM! Lines 2 & 3 need adjudication.
    assert len(req_data["items"]) == 2
    diff_resp = DiffTaskResponse(
        episode_id=ep_id,
        items=[
            DiffAdjudicationItem(
                line_id=req_data["items"][0]["line_id"],
                diff_type="spoken_reduction",
                adjudicated_verbatim="Chais pas où t'as mis la clé.",
                standard_written="Je ne sais pas où tu as mis la clé.",
                reduction_notes=["je ne sais pas → chais pas", "tu as → t'as"],
            ),
            DiffAdjudicationItem(
                line_id=req_data["items"][1]["line_id"],
                diff_type="spoken_reduction",
                adjudicated_verbatim="C'est pas grave, on y va quand même.",
                standard_written="Ce n'est pas grave, on y va quand même.",
                reduction_notes=["ce n'est pas → c'est pas"],
            ),
        ],
    )
    (work_dir / "tasks" / "stage2_diff_response.json").write_text(diff_resp.model_dump_json(indent=2), encoding="utf-8")
    aligned = apply_diff(ep_id, cfg)
    assert len(aligned.lines) == 3

    # Stage 3: real fr_dep_news_trf + Lexique 3.83 + MWE handoff + dual-mode filter
    _analysis, mwe_req = prepare_filter(ep_id, cfg, mode_override="bridge_a1_a2")
    if mwe_req is not None:
        mwe_resp = MweTaskResponse(
            episode_id=ep_id,
            items=[
                ExtractedMwe(
                    line_id=aligned.lines[2].line_id,
                    expression="quand même",
                    canonical_mwe="quand même",
                    is_spoken_chunk=True,
                )
            ],
        )
        (work_dir / "tasks" / "stage3_mwe_response.json").write_text(mwe_resp.model_dump_json(indent=2), encoding="utf-8")
    cands = apply_filter(ep_id, cfg, chunk_idx=1, mode_override="bridge_a1_a2")
    assert len(cands.candidates) >= 2
    assert any(c.target_lemma == "clé" for c in cands.candidates)

    # Stage 4: guide handoff + Markdown + non-interactive curation
    guide_req = prepare_guide(ep_id, 1, cfg)
    assert guide_req is not None
    guide_resp = GuideTaskResponse(
        episode_id=ep_id,
        chunk_idx=1,
        scene_title="Looking for the Office Key",
        scene_summary="Two colleagues look for a misplaced office key before heading out.",
        card_enrichments=[
            CardEnrichment(
                card_id=c.card_id,
                sentence_verbatim_html=c.sentence_verbatim.replace("clé", "<b>clé</b>"),
                sentence_translation=f"Full English translation of: {c.sentence_verbatim}",
                target_display=f"{c.target_lemma} ({c.target_pos})",
                gloss=f"contextual meaning of {c.target_lemma}",
                phonetic_note="; ".join(c.reduction_notes),
                voice_gender="F",
            )
            for c in cands.candidates
        ],
        grammar_notes=[
            GrammarNote(
                title="Spoken 'ne'-drop",
                explanation="Casual spoken French drops 'ne' while keeping 'pas'.",
                example_verbatim="C'est pas grave.",
                example_standard="Ce n'est pas grave.",
            )
        ],
        footnotes=[GuideFootnote(expression="bureau (n.m.)", meaning="office / desk")],
    )
    (work_dir / "tasks" / "stage4_guide_chunk01_response.json").write_text(
        guide_resp.model_dump_json(indent=2), encoding="utf-8"
    )
    md_path, queue_path = apply_guide(ep_id, 1, cfg)
    assert md_path.exists() and "Looking for the Office Key" in md_path.read_text(encoding="utf-8")
    assert queue_path.exists()

    approved = run_curation(ep_id, 1, cfg, approve_all=True)
    assert len(approved.cards) == len(cands.candidates)

    # Stage 5: real ffmpeg clips, WebP screenshots, condensed.mp3, and local HTML Scene Reader
    approved_media, line_map, condensed = build_chunk_media(ep_id, 1, cfg, source_video=video_path, build_condensed=True)
    assert condensed is not None and condensed.exists() and condensed.stat().st_size > 1000
    assert len(line_map) == 3
    for card in approved_media.cards:
        assert (ep_dir / "output" / "media" / card.audio_file).exists()
        assert (ep_dir / "output" / "media" / card.screenshot_file).exists()

    scene_html, index_html = build_scene_reader(ep_id, 1, cfg, line_audio_map=line_map)
    assert scene_html.exists() and "Looking for the Office Key" in scene_html.read_text(encoding="utf-8")
    assert index_html.exists() and "scene_reader_chunk01.html" in index_html.read_text(encoding="utf-8")

    # Stage 6: portable genanki .apkg export with embedded media
    apkg_path = export_chunk_apkg(ep_id, 1, cfg)
    assert apkg_path.exists() and apkg_path.stat().st_size > 2000
    with zipfile.ZipFile(apkg_path) as zf:
        names = set(zf.namelist())
        assert "media" in names
        assert "collection.anki2" in names or "collection.anki21" in names


def test_resumable_run_episode_pipeline_pauses_only_at_gates(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify `run_episode_pipeline` advances deterministically across whole-episode gates and completes."""
    cfg = PipelineConfig()
    cfg.media.slow_tts.enabled = False
    monkeypatch.setattr(PipelineConfig, "data_dir", property(lambda self: tmp_path / "data"))
    monkeypatch.setattr(PipelineConfig, "episodes_dir", property(lambda self: tmp_path / "episodes"))

    ep_id = "pilot_run_e01"
    ep_dir = cfg.episode_dir(ep_id)
    raw_dir = ep_dir / "raw"
    work_dir = ep_dir / "work"
    raw_dir.mkdir(parents=True)
    work_dir.mkdir(parents=True)

    video_path = raw_dir / "pilot.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-f", "lavfi", "-i", "testsrc=duration=8:size=320x240:rate=12",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=8",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
            str(video_path),
        ],
        check=True,
    )
    srt_path = raw_dir / "pilot.fr.srt"
    srt_path.write_text("1\n00:00:01,000 --> 00:00:04,000\nJe n'ai pas la clé du bureau.\n", encoding="utf-8")

    db = LedgerDB(cfg.db_path)
    db.bulk_upsert_lemmas(
        [("je", "PRON"), ("avoir", "VERB"), ("avoir", "AUX"), ("ne", "ADV"), ("pas", "ADV"), ("le", "DET"), ("de", "ADP")],
        status="known",
        source="tutoring_class",
    )
    db.upsert_episode(ep_id, str(video_path), str(srt_path), "mlx_local", False, 1, "ingested")

    wx = WhisperXDocument(
        episode_id=ep_id,
        backend="mlx_local",
        model="mlx-community/whisper-large-v3-turbo",
        duration_sec=8.0,
        segments=[TranscriptSegment(seg_id="s1", chunk_idx=1, start=1.0, end=4.0, text="J'ai pas la clé du bureau.")],
    )
    wx.segments, wx.chunks = assign_chunks(wx.segments, 8.0)
    (work_dir / "whisperx.json").write_text(wx.model_dump_json(indent=2), encoding="utf-8")

    # Pass 1: pauses at Stage 2 diff gate
    r1 = run_episode_pipeline(ep_id, cfg, srt=srt_path, do_export=False)
    assert r1["status"] == "paused" and r1["gate"] == "stage2_diff"
    diff_req = json.loads((work_dir / "tasks" / "stage2_diff_request.json").read_text(encoding="utf-8"))
    (work_dir / "tasks" / "stage2_diff_response.json").write_text(
        DiffTaskResponse(
            episode_id=ep_id,
            items=[
                DiffAdjudicationItem(
                    line_id=diff_req["items"][0]["line_id"],
                    diff_type="spoken_reduction",
                    adjudicated_verbatim="J'ai pas la clé du bureau.",
                    standard_written="Je n'ai pas la clé du bureau.",
                    reduction_notes=["ne-drop"],
                )
            ],
        ).model_dump_json(indent=2),
        encoding="utf-8",
    )

    # Pass 2: applies diff, skips Anki if offline, stages Stage 3 MWE gate
    r2 = run_episode_pipeline(ep_id, cfg, srt=srt_path, do_export=False)
    assert r2["status"] == "paused" and r2["gate"] == "stage3_mwe"
    (work_dir / "tasks" / "stage3_mwe_response.json").write_text(
        MweTaskResponse(episode_id=ep_id, items=[]).model_dump_json(indent=2), encoding="utf-8"
    )

    # Pass 3: applies filter, stages Stage 4 whole-episode guide gate
    r3 = run_episode_pipeline(ep_id, cfg, do_export=False)
    assert r3["status"] == "paused" and r3["gate"] == "stage4_guide"
    g_req = json.loads((work_dir / "tasks" / "stage4_guide_episode_request.json").read_text(encoding="utf-8"))
    (work_dir / "tasks" / "stage4_guide_episode_response.json").write_text(
        GuideTaskResponse(
            episode_id=ep_id,
            chunk_idx=0,
            scene_title="Office Key",
            scene_summary="Looking for a key.",
            card_enrichments=[
                CardEnrichment(
                    card_id=c["card_id"],
                    sentence_verbatim_html=c["sentence_verbatim"].replace("clé", "<b>clé</b>"),
                    sentence_translation="I don't have the office key.",
                    target_display=f"{c['target_lemma']} ({c['target_pos']})",
                    gloss="key",
                )
                for c in g_req["candidates"]
            ],
        ).model_dump_json(indent=2),
        encoding="utf-8",
    )

    # Pass 4: applies guide, pauses at Stage 4c curation gate
    r4 = run_episode_pipeline(ep_id, cfg, do_export=False)
    assert r4["status"] == "paused" and r4["gate"] == "stage4_curate"

    # Pass 5: completes curation + Stage 5 whole-episode workbook + media
    r5 = run_episode_pipeline(ep_id, cfg, approve_all=True, do_export=False)
    assert r5["status"] == "complete"
    assert (ep_dir / "output" / "episode_workbook.html").exists()
    assert (ep_dir / "output" / "index.html").exists()


def test_validate_verbatim_html_enforces_exact_parity():
    from fr_media.stage4_guide import validate_verbatim_html

    # Valid markup preserving verbatim text (including HTML entities & nested spans)
    html_ok = "J&apos;ai pas la <span class='hl'><b>clé</b></span>."
    assert validate_verbatim_html("J'ai pas la clé.", html_ok, "card_001") == html_ok

    # Dropped leading clause must raise ValueError
    with pytest.raises(ValueError, match="altered verbatim text on card_002"):
        validate_verbatim_html(
            "En France, on déjeune à midi.",
            "On déjeune <span class='hl'>à midi</span>.",
            "card_002",
        )

    # Mutated word must raise ValueError
    with pytest.raises(ValueError, match="altered verbatim text on card_003"):
        validate_verbatim_html(
            "Mais tu rigoles, ou quoi ?",
            "Mais <span class='hl'>tu blagues</span>, ou quoi ?",
            "card_003",
        )

