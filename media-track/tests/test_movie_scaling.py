"""Unit and integration tests for D1 Movie Scaling Topology (adaptive acts + conditional mitosis)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from fr_media.cli import run_episode_pipeline
from fr_media.config import PipelineConfig, load_config
from fr_media.db import LedgerDB
from fr_media.llm import split_balanced
from fr_media.models import (
    ActSummary,
    AlignedEpisodeDocument,
    AlignedLine,
    CardEnrichment,
    DiffAdjudicationItem,
    DiffTaskResponse,
    ExtractedMwe,
    GrammarNote,
    GuideCardShardPayload,
    GuideCardShardResponse,
    GuideFootnote,
    GuideOverviewPayload,
    GuideOverviewResponse,
    MweTaskResponse,
    ShardedTaskManifest,
    Stage4GuideManifest,
    TranscriptSegment,
    WhisperXDocument,
)
from fr_media.pos_map import TokenLemma
from fr_media.stage1_asr import assign_chunks
from fr_media.stage2_diff import apply_diff, prepare_diff
from fr_media.stage3_filter import apply_filter, prepare_filter


def _make_dense_dialogue(duration_sec: float, step_sec: float = 15.0, gap_at: list[float] | None = None) -> list[TranscriptSegment]:
    """Generate synthetic dialogue across a full TV episode or feature film."""
    segs: list[TranscriptSegment] = []
    t = 5.0
    idx = 0
    extra_gaps = gap_at or []
    while t < duration_sec - 10.0:
        idx += 1
        end = t + 3.0
        segs.append(TranscriptSegment(seg_id=f"s{idx:04d}", start=t, end=end, text=f"Réplique numéro {idx}."))
        advance = step_sec
        for g in extra_gaps:
            if abs((t + advance / 2.0) - g) < step_sec:
                advance = step_sec + 12.0
                break
        t += advance
    return segs


def test_default_config_movie_scaling_policy() -> None:
    cfg = load_config()
    assert cfg.asr.chunk_minutes == 10
    assert cfg.asr.max_acts == 6
    assert cfg.llm.diff_shard_threshold == 150
    assert cfg.llm.mwe_shard_threshold == 250
    assert cfg.llm.guide_card_shard_threshold == 80
    assert cfg.nlp.bridge_a1_a2.cards_per_chunk_cap is None
    assert cfg.nlp.strict_i_plus_1.cards_per_chunk_cap is None


def test_assign_chunks_adaptive_acts_for_tv_and_feature_films() -> None:
    # 45-minute TV episode -> stays at ~10m acts (5 acts)
    tv_segs = _make_dense_dialogue(2700.0)
    _, tv_chunks = assign_chunks(tv_segs, duration_sec=2700.0, chunk_minutes=10, max_acts=6)
    assert len(tv_chunks) == 5

    # 59-minute episode -> never exceeds max_acts even with silence boundaries earlier than targets
    ep59_segs = _make_dense_dialogue(3540.0, gap_at=[575.0, 1150.0, 1725.0, 2300.0, 2875.0])
    _, ep59_chunks = assign_chunks(ep59_segs, duration_sec=3540.0, chunk_minutes=10, max_acts=6)
    assert len(ep59_chunks) <= 6

    # 90-minute feature film -> 6 balanced ~15m acts
    film90_segs = _make_dense_dialogue(5400.0)
    _, film90_chunks = assign_chunks(film90_segs, duration_sec=5400.0, chunk_minutes=10, max_acts=6)
    assert len(film90_chunks) == 6
    for ch in film90_chunks:
        assert 780.0 <= (ch.end - ch.start) <= 1020.0

    # 120-minute feature film -> 6 balanced ~20m acts (instead of 12 tiny acts)
    film120_segs = _make_dense_dialogue(7200.0)
    _, film120_chunks = assign_chunks(film120_segs, duration_sec=7200.0, chunk_minutes=10, max_acts=6)
    assert len(film120_chunks) == 6
    for ch in film120_chunks:
        assert 1080.0 <= (ch.end - ch.start) <= 1320.0

    # 150-minute feature film -> 6 balanced ~25m acts (instead of 15 tiny acts)
    film150_segs = _make_dense_dialogue(9000.0)
    _, film150_chunks = assign_chunks(film150_segs, duration_sec=9000.0, chunk_minutes=10, max_acts=6)
    assert len(film150_chunks) == 6
    for ch in film150_chunks:
        assert 1380.0 <= (ch.end - ch.start) <= 1620.0

    # 120-minute film with 22 minutes of silent credits -> drops empty Act 6 cleanly -> 5 contiguous acts
    credits_segs = _make_dense_dialogue(5800.0)
    ordered_c, credits_chunks = assign_chunks(credits_segs, duration_sec=7200.0, chunk_minutes=10, max_acts=6)
    assert [c.chunk_idx for c in credits_chunks] == [1, 2, 3, 4, 5]
    assert max(s.chunk_idx for s in ordered_c) == 5

    # max_acts=1 collapses to 1 act; max_acts=None preserves uncapped 10m chunks
    _, one_chunk = assign_chunks(film120_segs, duration_sec=7200.0, chunk_minutes=10, max_acts=1)
    assert len(one_chunk) == 1
    _, uncapped_chunks = assign_chunks(film120_segs, duration_sec=7200.0, chunk_minutes=10, max_acts=None)
    assert len(uncapped_chunks) == 12


def test_split_balanced_partitioning() -> None:
    assert split_balanced([], 80) == []
    assert [len(s) for s in split_balanced(list(range(150)), 150)] == [150]
    assert [len(s) for s in split_balanced(list(range(151)), 150)] == [76, 75]
    assert [len(s) for s in split_balanced(list(range(313)), 150)] == [105, 104, 104]
    assert [len(s) for s in split_balanced(list(range(345)), 250)] == [173, 172]
    assert [len(s) for s in split_balanced(list(range(133)), 80)] == [67, 66]
    assert [len(s) for s in split_balanced(list(range(280)), 80)] == [70, 70, 70, 70]
    assert [len(s) for s in split_balanced(list(range(320)), 80)] == [80, 80, 80, 80]


def test_stage2_conditional_mitosis_and_validation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = PipelineConfig()
    monkeypatch.setattr(PipelineConfig, "data_dir", property(lambda self: tmp_path / "data"))
    monkeypatch.setattr(PipelineConfig, "episodes_dir", property(lambda self: tmp_path / "episodes"))

    ep_id = "film_s2_test"
    ep_dir = cfg.episode_dir(ep_id)
    work_dir = ep_dir / "work"
    raw_dir = ep_dir / "raw"
    work_dir.mkdir(parents=True)
    raw_dir.mkdir(parents=True)

    LedgerDB(cfg.db_path).upsert_episode(ep_id, "/tmp/v.mp4", None, "mlx_local", False, 1, "ingested")

    segs = [
        TranscriptSegment(seg_id=f"s{i}", chunk_idx=1, start=i * 4.0, end=i * 4.0 + 3.0, text=f"Chais pas le mot {i}.")
        for i in range(1, 6)
    ]
    srt_lines = []
    for i in range(1, 6):
        s_sec = i * 4
        e_sec = s_sec + 3
        srt_lines.append(f"{i}\n00:00:{s_sec:02d},000 --> 00:00:{e_sec:02d},000\nJe ne sais pas le mot {i}.\n")
    srt_path = raw_dir / "film.fr.srt"
    srt_path.write_text("\n".join(srt_lines), encoding="utf-8")

    wx = WhisperXDocument(episode_id=ep_id, backend="mlx_local", model="test", duration_sec=30.0, segments=segs)
    (work_dir / "whisperx.json").write_text(wx.model_dump_json(indent=2), encoding="utf-8")

    # Below or equal to threshold -> monolithic (no manifest)
    cfg.llm.diff_shard_threshold = 5
    _, req_mono = prepare_diff(ep_id, cfg, srt_path=srt_path)
    assert req_mono is not None and req_mono.name == "stage2_diff_request.json"
    assert not (work_dir / "tasks" / "stage2_diff_manifest.json").exists()

    # Above threshold -> conditional mitosis into balanced shards [2, 2, 1], monolithic request removed
    cfg.llm.diff_shard_threshold = 2
    _, manifest_path = prepare_diff(ep_id, cfg, srt_path=srt_path)
    assert manifest_path is not None and manifest_path.name == "stage2_diff_manifest.json"
    assert not (work_dir / "tasks" / "stage2_diff_request.json").exists()

    manifest = ShardedTaskManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
    assert [s.item_count for s in manifest.shards] == [2, 2, 1]

    # Write responses with one missing line_id in shard 2 -> clear validation error
    for idx, shard in enumerate(manifest.shards, start=1):
        req_obj = json.loads(Path(shard.request_path).read_text(encoding="utf-8"))
        items = req_obj["items"]
        if idx == 2:
            items = items[:1]  # Drop second item intentionally
        resp = DiffTaskResponse(
            episode_id=ep_id,
            items=[
                DiffAdjudicationItem(
                    line_id=it["line_id"],
                    diff_type="spoken_reduction",
                    adjudicated_verbatim=it["asr_text"],
                    standard_written=it["srt_text"],
                    reduction_notes=["je ne sais pas → chais pas"],
                )
                for it in items
            ],
        )
        Path(shard.response_path).write_text(resp.model_dump_json(indent=2), encoding="utf-8")

    with pytest.raises(ValueError, match="stage2_diff_shard02_response.json is missing 1 line_id"):
        apply_diff(ep_id, cfg)

    # Fix shard 2 and merge cleanly into canonical stage2_diff_response.json + aligned_lines.json
    shard2 = manifest.shards[1]
    req2 = json.loads(Path(shard2.request_path).read_text(encoding="utf-8"))
    Path(shard2.response_path).write_text(
        DiffTaskResponse(
            episode_id=ep_id,
            items=[
                DiffAdjudicationItem(
                    line_id=it["line_id"],
                    diff_type="spoken_reduction",
                    adjudicated_verbatim=it["asr_text"],
                    standard_written=it["srt_text"],
                    reduction_notes=["je ne sais pas → chais pas"],
                )
                for it in req2["items"]
            ],
        ).model_dump_json(indent=2),
        encoding="utf-8",
    )
    aligned = apply_diff(ep_id, cfg)
    assert len(aligned.lines) == 5
    assert all(ln.diff_type == "spoken_reduction" for ln in aligned.lines)
    merged_resp = DiffTaskResponse.model_validate_json(
        (work_dir / "tasks" / "stage2_diff_response.json").read_text(encoding="utf-8")
    )
    assert len(merged_resp.items) == 5

    # Switching back to monolithic removes stale manifest and shard requests
    cfg.llm.diff_shard_threshold = 10
    _, req_back = prepare_diff(ep_id, cfg, srt_path=srt_path)
    assert req_back is not None and req_back.name == "stage2_diff_request.json"
    assert not (work_dir / "tasks" / "stage2_diff_manifest.json").exists()
    assert list((work_dir / "tasks").glob("stage2_diff_shard*_request.json")) == []


def test_stage3_conditional_mitosis_global_merge_and_validation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = PipelineConfig()
    cfg.llm.mwe_shard_threshold = 2
    monkeypatch.setattr(PipelineConfig, "data_dir", property(lambda self: tmp_path / "data"))
    monkeypatch.setattr(PipelineConfig, "episodes_dir", property(lambda self: tmp_path / "episodes"))

    ep_id = "film_s3_test"
    ep_dir = cfg.episode_dir(ep_id)
    work_dir = ep_dir / "work"
    work_dir.mkdir(parents=True)

    db = LedgerDB(cfg.db_path)
    db.upsert_episode(ep_id, "/tmp/v.mp4", None, "mlx_local", False, 2, "diffed")
    db.bulk_upsert_lemmas(
        [("je", "PRON"), ("avoir", "VERB"), ("être", "VERB"), ("le", "DET"), ("pas", "ADV"), ("ce", "PRON")],
        status="known",
        source="tutoring_class",
    )

    lines = [
        AlignedLine(
            line_id=f"{ep_id}_000{i}",
            seg_id=f"s{i}",
            chunk_idx=1 if i <= 3 else 2,
            start=i * 5.0,
            end=i * 5.0 + 3.0,
            asr_text=txt,
            srt_text=txt,
            adjudicated_verbatim=txt,
            standard_written=txt,
        )
        for i, txt in enumerate(
            [
                "C'est pas grave, on y va.",
                "Je cherche la clé ici.",
                "C'est pas grave du tout.",
                "Je vois la grande maison.",
                "Je garde le vieux livre.",
            ],
            start=1,
        )
    ]
    (work_dir / "aligned_lines.json").write_text(
        AlignedEpisodeDocument(episode_id=ep_id, lines=lines).model_dump_json(indent=2), encoding="utf-8"
    )

    fake_tokens = [
        [TokenLemma("Ce", "ce", "PRON"), TokenLemma("est", "être", "VERB"), TokenLemma("pas", "pas", "ADV")],
        [TokenLemma("Je", "je", "PRON"), TokenLemma("clé", "clé", "NOUN")],
        [TokenLemma("Ce", "ce", "PRON"), TokenLemma("est", "être", "VERB"), TokenLemma("pas", "pas", "ADV")],
        [TokenLemma("Je", "je", "PRON"), TokenLemma("maison", "maison", "NOUN")],
        [TokenLemma("Je", "je", "PRON"), TokenLemma("livre", "livre", "NOUN")],
    ]
    monkeypatch.setattr("fr_media.stage3_filter.FrenchLemmatizer.lemmatize_batch", lambda self, texts: fake_tokens)

    _, manifest_path = prepare_filter(ep_id, cfg, mode_override="bridge_a1_a2")
    assert manifest_path is not None and manifest_path.name == "stage3_mwe_manifest.json"
    manifest = ShardedTaskManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
    assert [s.item_count for s in manifest.shards] == [2, 2, 1]

    # Fabricated line_id in shard 1 must be rejected
    Path(manifest.shards[0].response_path).write_text(
        MweTaskResponse(
            episode_id=ep_id,
            items=[ExtractedMwe(line_id="fabricated_9999", expression="test", canonical_mwe="test")],
        ).model_dump_json(indent=2),
        encoding="utf-8",
    )
    Path(manifest.shards[1].response_path).write_text(MweTaskResponse(episode_id=ep_id, items=[]).model_dump_json(), encoding="utf-8")
    Path(manifest.shards[2].response_path).write_text(MweTaskResponse(episode_id=ep_id, items=[]).model_dump_json(), encoding="utf-8")
    with pytest.raises(ValueError, match="contains unknown line_id"):
        apply_filter(ep_id, cfg)

    # Same MWE extracted across two different shards -> ep_count=2 globally, deduped to 1 card
    Path(manifest.shards[0].response_path).write_text(
        MweTaskResponse(
            episode_id=ep_id,
            items=[
                ExtractedMwe(
                    line_id=f"{ep_id}_0001",
                    expression="c'est pas grave",
                    canonical_mwe="c'est pas grave",
                    is_spoken_chunk=True,
                )
            ],
        ).model_dump_json(indent=2),
        encoding="utf-8",
    )
    Path(manifest.shards[1].response_path).write_text(
        MweTaskResponse(
            episode_id=ep_id,
            items=[
                ExtractedMwe(
                    line_id=f"{ep_id}_0003",
                    expression="c'est pas grave",
                    canonical_mwe="c'est pas grave",
                    is_spoken_chunk=True,
                )
            ],
        ).model_dump_json(indent=2),
        encoding="utf-8",
    )
    cands = apply_filter(ep_id, cfg)
    mwe_cards = [c for c in cands.candidates if c.target_lemma == "c'est pas grave"]
    assert len(mwe_cards) == 1
    assert mwe_cards[0].ep_count == 2


def test_resumable_pipeline_sharded_mitosis_end_to_end(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Exercise conditional mitosis across Stage 2, Stage 3, and Stage 4 (axis-split overview + card shards),
    verifying partial-shard resume without clobbering finished shards and full workbook generation.
    """
    cfg = PipelineConfig()
    cfg.media.slow_tts.enabled = False
    cfg.llm.diff_shard_threshold = 2
    cfg.llm.mwe_shard_threshold = 2
    cfg.llm.guide_card_shard_threshold = 2
    monkeypatch.setattr(PipelineConfig, "data_dir", property(lambda self: tmp_path / "data"))
    monkeypatch.setattr(PipelineConfig, "episodes_dir", property(lambda self: tmp_path / "episodes"))

    ep_id = "film_mitosis_e01"
    ep_dir = cfg.episode_dir(ep_id)
    raw_dir = ep_dir / "raw"
    work_dir = ep_dir / "work"
    raw_dir.mkdir(parents=True)
    work_dir.mkdir(parents=True)

    video_path = raw_dir / "film.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-f", "lavfi", "-i", "testsrc=duration=20:size=320x240:rate=12",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=20",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
            str(video_path),
        ],
        check=True,
    )

    srt_path = raw_dir / "film.fr.srt"
    srt_path.write_text(
        "1\n00:00:01,000 --> 00:00:03,800\nJe n'ai pas la clé du bureau.\n\n"
        "2\n00:00:04,500 --> 00:00:07,300\nJe ne vois pas la grande maison.\n\n"
        "3\n00:00:08,500 --> 00:00:11,300\nJe n'ouvre pas la porte.\n\n"
        "4\n00:00:12,000 --> 00:00:14,800\nJe ne garde pas le livre.\n",
        encoding="utf-8",
    )

    db = LedgerDB(cfg.db_path)
    db.bulk_upsert_lemmas(
        [
            ("je", "PRON"), ("avoir", "VERB"), ("avoir", "AUX"), ("ne", "ADV"), ("pas", "ADV"),
            ("le", "DET"), ("de", "ADP"), ("bureau", "NOUN"), ("grand", "ADJ"),
            ("voir", "VERB"), ("ouvrir", "VERB"), ("garder", "VERB"),
        ],
        status="known",
        source="tutoring_class",
    )
    db.upsert_episode(ep_id, str(video_path), str(srt_path), "mlx_local", False, 2, "ingested")

    wx = WhisperXDocument(
        episode_id=ep_id,
        backend="mlx_local",
        model="mlx-community/whisper-large-v3-turbo",
        duration_sec=20.0,
        segments=[
            TranscriptSegment(seg_id="s1", chunk_idx=1, start=1.0, end=3.8, text="J'ai pas la clé du bureau."),
            TranscriptSegment(seg_id="s2", chunk_idx=1, start=4.5, end=7.3, text="Je vois pas la grande maison."),
            TranscriptSegment(seg_id="s3", chunk_idx=2, start=8.5, end=11.3, text="J'ouvre pas la porte."),
            TranscriptSegment(seg_id="s4", chunk_idx=2, start=12.0, end=14.8, text="Je garde pas le livre."),
        ],
    )
    (work_dir / "whisperx.json").write_text(wx.model_dump_json(indent=2), encoding="utf-8")

    # Stage 2 Pass 1: pauses at sharded diff gate (2 shards of 2 items)
    r1 = run_episode_pipeline(ep_id, cfg, srt=srt_path, do_export=False)
    assert r1["status"] == "paused" and r1["gate"] == "stage2_diff"
    assert len(r1["pending"]) == 2
    s2_manifest = ShardedTaskManifest.model_validate_json(Path(r1["request"]).read_text(encoding="utf-8"))
    shard1_req_mtime = Path(s2_manifest.shards[0].request_path).stat().st_mtime

    # Complete ONLY shard 1 -> re-run must pause with only shard 2 pending & NOT touch shard 1 request
    s2_req1 = json.loads(Path(s2_manifest.shards[0].request_path).read_text(encoding="utf-8"))
    Path(s2_manifest.shards[0].response_path).write_text(
        DiffTaskResponse(
            episode_id=ep_id,
            items=[
                DiffAdjudicationItem(
                    line_id=it["line_id"],
                    diff_type="spoken_reduction",
                    adjudicated_verbatim=it["asr_text"],
                    standard_written=it["srt_text"],
                    reduction_notes=["ne-drop"],
                )
                for it in s2_req1["items"]
            ],
        ).model_dump_json(indent=2),
        encoding="utf-8",
    )
    r1b = run_episode_pipeline(ep_id, cfg, srt=srt_path, do_export=False)
    assert r1b["status"] == "paused" and r1b["gate"] == "stage2_diff"
    assert r1b["pending"] == [s2_manifest.shards[1].response_path]
    assert Path(s2_manifest.shards[0].request_path).stat().st_mtime == shard1_req_mtime

    # Complete shard 2 -> merges Stage 2 and advances to sharded Stage 3 MWE gate
    s2_req2 = json.loads(Path(s2_manifest.shards[1].request_path).read_text(encoding="utf-8"))
    Path(s2_manifest.shards[1].response_path).write_text(
        DiffTaskResponse(
            episode_id=ep_id,
            items=[
                DiffAdjudicationItem(
                    line_id=it["line_id"],
                    diff_type="spoken_reduction",
                    adjudicated_verbatim=it["asr_text"],
                    standard_written=it["srt_text"],
                    reduction_notes=["ne-drop"],
                )
                for it in s2_req2["items"]
            ],
        ).model_dump_json(indent=2),
        encoding="utf-8",
    )
    r2 = run_episode_pipeline(ep_id, cfg, srt=srt_path, do_export=False)
    assert r2["status"] == "paused" and r2["gate"] == "stage3_mwe"
    s3_manifest = ShardedTaskManifest.model_validate_json(Path(r2["request"]).read_text(encoding="utf-8"))
    assert len(s3_manifest.shards) == 2

    for shard in s3_manifest.shards:
        Path(shard.response_path).write_text(
            MweTaskResponse(episode_id=ep_id, items=[]).model_dump_json(indent=2), encoding="utf-8"
        )

    # Stage 4 Pass: pauses at axis-split Stage 4 manifest (1 overview + 2 card shards)
    r3 = run_episode_pipeline(ep_id, cfg, do_export=False)
    assert r3["status"] == "paused" and r3["gate"] == "stage4_guide"
    s4_manifest = Stage4GuideManifest.model_validate_json(Path(r3["request"]).read_text(encoding="utf-8"))
    assert s4_manifest.total_cards == 4
    assert len(s4_manifest.card_shards) == 2
    assert len(r3["pending"]) == 3  # overview + 2 card shards

    # Verify macro overview payload carries both act spans and full lines
    ov_payload = GuideOverviewPayload.model_validate_json(
        Path(s4_manifest.overview.request_path).read_text(encoding="utf-8")
    )
    assert [a.chunk_idx for a in ov_payload.act_spans] == [1, 2]
    assert len(ov_payload.lines) == 4

    # Verify card shards carry surrounding dialogue context (prev_context / next_context)
    shard1_payload = GuideCardShardPayload.model_validate_json(
        Path(s4_manifest.card_shards[0].request_path).read_text(encoding="utf-8")
    )
    shard2_payload = GuideCardShardPayload.model_validate_json(
        Path(s4_manifest.card_shards[1].request_path).read_text(encoding="utf-8")
    )
    assert shard1_payload.candidates[0].next_context != ""
    assert shard2_payload.candidates[0].prev_context != ""

    # Complete overview + card shard 1 only -> pauses reporting ONLY card shard 2 pending
    Path(s4_manifest.overview.response_path).write_text(
        GuideOverviewResponse(
            episode_id=ep_id,
            chunk_idx=0,
            scene_title="Two-Act Mitosis Film",
            scene_summary="A two-act film exercising axis-split Stage 4.",
            act_summaries=[
                ActSummary(chunk_idx=1, title="Act One", summary="Searching for the key and house."),
                ActSummary(chunk_idx=2, title="Act Two", summary="Checking the door and book."),
            ],
            grammar_notes=[
                GrammarNote(
                    title="Casual ne-drop",
                    explanation="Spoken French routinely drops 'ne'.",
                    example_verbatim="J'ai pas la clé.",
                    example_standard="Je n'ai pas la clé.",
                )
            ],
            footnotes=[GuideFootnote(expression="bureau (n.m.)", meaning="office")],
        ).model_dump_json(indent=2),
        encoding="utf-8",
    )
    Path(s4_manifest.card_shards[0].response_path).write_text(
        GuideCardShardResponse(
            episode_id=ep_id,
            chunk_idx=0,
            shard_idx=1,
            card_enrichments=[
                CardEnrichment(
                    card_id=c.card_id,
                    sentence_verbatim_html=c.sentence_verbatim.replace(c.target_lemma, f"<b>{c.target_lemma}</b>"),
                    sentence_translation=f"Full English translation for {c.target_lemma}.",
                    target_display=f"{c.target_lemma} ({c.target_pos})",
                    gloss=f"meaning of {c.target_lemma}",
                )
                for c in shard1_payload.candidates
            ],
        ).model_dump_json(indent=2),
        encoding="utf-8",
    )
    r3b = run_episode_pipeline(ep_id, cfg, do_export=False)
    assert r3b["status"] == "paused" and r3b["gate"] == "stage4_guide"
    assert r3b["pending"] == [s4_manifest.card_shards[1].response_path]

    # Complete card shard 2 -> merges into canonical stage4_guide_episode_response.json & pauses at curation
    Path(s4_manifest.card_shards[1].response_path).write_text(
        GuideCardShardResponse(
            episode_id=ep_id,
            chunk_idx=0,
            shard_idx=2,
            card_enrichments=[
                CardEnrichment(
                    card_id=c.card_id,
                    sentence_verbatim_html=c.sentence_verbatim.replace(c.target_lemma, f"<b>{c.target_lemma}</b>"),
                    sentence_translation=f"Full English translation for {c.target_lemma}.",
                    target_display=f"{c.target_lemma} ({c.target_pos})",
                    gloss=f"meaning of {c.target_lemma}",
                )
                for c in shard2_payload.candidates
            ],
        ).model_dump_json(indent=2),
        encoding="utf-8",
    )
    r4 = run_episode_pipeline(ep_id, cfg, do_export=False)
    assert r4["status"] == "paused" and r4["gate"] == "stage4_curate"
    assert (work_dir / "tasks" / "stage4_guide_episode_response.json").exists()

    # Complete curation + Stage 5 workbook build
    r5 = run_episode_pipeline(ep_id, cfg, approve_all=True, do_export=False)
    assert r5["status"] == "complete"
    wb_html = (ep_dir / "output" / "episode_workbook.html").read_text(encoding="utf-8")
    assert "Two-Act Mitosis Film" in wb_html
    assert "Act One" in wb_html and "Act Two" in wb_html
    assert "Full English translation for livre." in wb_html
