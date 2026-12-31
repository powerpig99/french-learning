"""Unit tests for Stage 6 AnkiConnect two-way sync, tutoring maturity harvest, and idempotency."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from fr_media.config import PipelineConfig
from fr_media.db import LedgerDB
from fr_media.models import ApprovedCard, ApprovedCardsDocument
from fr_media.stage6_anki import (
    AnkiConnectClient,
    ensure_anki_reachable,
    export_chunk_ankiconnect,
    sync_known_from_anki,
)


def test_sync_known_harvests_both_media_and_tutoring(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = PipelineConfig()
    monkeypatch.setattr(PipelineConfig, "data_dir", property(lambda self: tmp_path / "data"))

    def fake_invoke(self, action: str, **params):
        if action == "version":
            return 6
        if action == "findCards":
            q = params["query"]
            if "MediaImmersion" in q:
                return [101]
            if "French Tutoring" in q:
                return [201]
            return []
        if action == "cardsInfo":
            cards = params["cards"]
            if cards == [101]:
                return [{"cardId": 101, "note": 1001, "interval": 35}]
            if cards == [201]:
                return [{"cardId": 201, "note": 2001, "interval": 28}]
            return []
        if action == "notesInfo":
            notes = params["notes"]
            if notes == [1001]:
                return [
                    {
                        "noteId": 1001,
                        "fields": {
                            "TargetLemma": {"value": "lâcher"},
                            "TargetPOS": {"value": "VERB"},
                        },
                    }
                ]
            if notes == [2001]:
                return [
                    {
                        "noteId": 2001,
                        "fields": {
                            "French": {"value": "Je comprends la leçon de français."},
                        },
                    }
                ]
            return []
        raise AssertionError(f"Unexpected AnkiConnect action: {action}")

    with patch("fr_media.stage6_anki.AnkiConnectClient.invoke", new=fake_invoke):
        res = sync_known_from_anki(cfg)

    assert res["media_promoted"] == 1
    assert res["tutoring_promoted"] >= 2
    db = LedgerDB(cfg.db_path)
    known = db.get_known_lemma_strings(include_learning=False)
    assert "lâcher" in known
    assert "comprendre" in known
    assert "leçon" in known


def test_export_ankiconnect_is_idempotent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = PipelineConfig()
    monkeypatch.setattr(PipelineConfig, "data_dir", property(lambda self: tmp_path / "data"))
    monkeypatch.setattr(PipelineConfig, "episodes_dir", property(lambda self: tmp_path / "episodes"))

    ep_id = "ep_anki_test"
    ep_dir = cfg.episode_dir(ep_id)
    (ep_dir / "curation").mkdir(parents=True)
    (ep_dir / "output" / "media").mkdir(parents=True)
    (ep_dir / "output" / "media" / "c1.mp3").write_bytes(b"ID3fake")

    db = LedgerDB(cfg.db_path)
    db.upsert_episode(ep_id, "/tmp/v.mp4", None, "mlx_local", False, 1, "curated")

    doc = ApprovedCardsDocument(
        episode_id=ep_id,
        chunk_idx=1,
        cards=[
            ApprovedCard(
                card_id="ep_anki_test_c01_0001",
                line_id="l1",
                chunk_idx=1,
                start=1.0,
                end=3.0,
                sentence_verbatim="J'ai pas la clé.",
                sentence_standard="Je n'ai pas la clé.",
                sentence_verbatim_html="J'ai pas la <b>clé</b>.",
                sentence_translation="I don't have the key.",
                target_lemma="clé",
                target_pos="NOUN",
                target_display="clé (n.f.)",
                gloss="key",
                source_meta="ep_anki_test · 00:01",
                audio_file="c1.mp3",
                approved=True,
            )
        ],
    )
    (ep_dir / "curation" / "approved_cards_chunk01.json").write_text(doc.model_dump_json(indent=2), encoding="utf-8")

    stored_notes: list[dict] = []
    stored_media: list[str] = []
    sync_calls = 0
    model_created = False
    model_fields: list[str] = []
    updated_notes: list[dict] = []

    def fake_invoke(self, action: str, **params):
        nonlocal sync_calls, model_created
        if action == "version":
            return 6
        if action == "sync":
            sync_calls += 1
            return None
        if action == "createDeck":
            return True
        if action == "createModel":
            model_created = True
            model_fields.extend(params["inOrderFields"])
            return True
        if action == "modelNames":
            return [cfg.anki.note_type] if model_created else []
        if action == "modelFieldNames":
            return list(model_fields)
        if action == "modelFieldAdd":
            model_fields.append(params["fieldName"])
            return None
        if action in ("updateModelTemplates", "updateModelStyling"):
            return None
        if action == "findNotes":
            return list(range(1, len(stored_notes) + 1))
        if action == "notesInfo":
            return [
                {
                    "noteId": i + 1,
                    "fields": {
                        "CardID": {"value": n["fields"]["CardID"]},
                        "SentenceTranslation": {"value": n["fields"].get("SentenceTranslation", "")},
                    },
                }
                for i, n in enumerate(stored_notes)
            ]
        if action == "updateNoteFields":
            updated_notes.append(params["note"])
            nid = params["note"]["id"]
            stored_notes[nid - 1]["fields"].update(params["note"]["fields"])
            return None
        if action == "storeMediaFile":
            stored_media.append(params["filename"])
            return params["filename"]
        if action == "addNotes":
            ids = []
            for n in params["notes"]:
                stored_notes.append(n)
                ids.append(len(stored_notes))
            return ids
        raise AssertionError(f"Unexpected AnkiConnect action: {action}")

    with patch("fr_media.stage6_anki.AnkiConnectClient.invoke", new=fake_invoke):
        first = export_chunk_ankiconnect(ep_id, 1, cfg)
        second = export_chunk_ankiconnect(ep_id, 1, cfg)

    assert first == {"added": 1, "updated": 0, "skipped": 0, "ankiweb_synced": 1}
    assert second == {"added": 0, "updated": 0, "skipped": 1, "ankiweb_synced": 0}
    assert sync_calls == 1
    assert stored_media == ["c1.mp3"]
    assert len(stored_notes) == 1
    assert stored_notes[0]["fields"]["SentenceTranslation"] == "I don&#x27;t have the key."

    # Simulate legacy note missing SentenceTranslation & missing field on existing model -> automatic upgrade + backfill
    stored_notes[0]["fields"]["SentenceTranslation"] = ""
    model_fields.remove("SentenceTranslation")
    with patch("fr_media.stage6_anki.AnkiConnectClient.invoke", new=fake_invoke):
        third = export_chunk_ankiconnect(ep_id, 1, cfg)
    assert third == {"added": 0, "updated": 1, "skipped": 1, "ankiweb_synced": 1}
    assert "SentenceTranslation" in model_fields
    assert len(updated_notes) == 1


def test_ensure_anki_reachable_auto_launches_macos(monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = PipelineConfig()
    cfg.anki.auto_launch_anki = True
    cfg.anki.auto_launch_wait_sec = 2
    client = AnkiConnectClient(cfg.anki.ankiconnect_url)

    calls = {"reachable": 0, "opened": []}

    def fake_reachable(_self) -> bool:
        calls["reachable"] += 1
        return calls["reachable"] >= 2

    def fake_run(cmd, **_kwargs):
        calls["opened"].append(cmd)

    monkeypatch.setattr("fr_media.stage6_anki.sys.platform", "darwin")
    monkeypatch.setattr("fr_media.stage6_anki.Path.exists", lambda _self: True)
    monkeypatch.setattr("fr_media.stage6_anki.time.sleep", lambda _s: None)
    monkeypatch.setattr(AnkiConnectClient, "is_reachable", fake_reachable)
    monkeypatch.setattr("fr_media.stage6_anki.subprocess.run", fake_run)

    assert ensure_anki_reachable(client, cfg) is True
    assert calls["opened"] == [["open", "-g", "-a", "Anki"]]


def test_cleanup_rejected_curated_lemmas_removes_unsynced_orphans(tmp_path: Path) -> None:
    db = LedgerDB(tmp_path / "ledger.sqlite")
    db.upsert_episode("ep_cleanup", "/tmp/v.mp4", None, "mlx_local", False, 1, "curated")
    db.upsert_lemma("kept", "NOUN", status="learning", source="curated_approved", first_seen_ep="ep_cleanup")
    db.upsert_lemma("dropped", "NOUN", status="learning", source="curated_approved", first_seen_ep="ep_cleanup")
    db.upsert_lemma("already_synced", "VERB", status="learning", source="curated_approved", first_seen_ep="ep_cleanup")
    db.log_card("c_sync", "ep_cleanup", 0, "already_synced", "VERB", "synced", anki_note_id=99)

    removed = db.cleanup_rejected_curated_lemmas("ep_cleanup", {("kept", "NOUN")})
    assert removed == 1
    lemmas = db.get_known_lemma_strings(include_learning=True)
    assert "kept" in lemmas
    assert "already_synced" in lemmas
    assert "dropped" not in lemmas


def test_log_card_auto_registers_missing_episode_row(tmp_path: Path) -> None:
    db = LedgerDB(tmp_path / "ledger.sqlite")
    db.log_card("lupin_s01e02_c01_0001", "lupin_s01e02", 1, "lâcher", "VERB", "approved")
    with db.connect() as conn:
        row = conn.execute(
            "SELECT episode_id, status FROM episodes WHERE episode_id = ?",
            ("lupin_s01e02",),
        ).fetchone()
    assert row is not None
    assert row["episode_id"] == "lupin_s01e02"


def test_ensure_raw_video_link_creates_symlink_for_resumed_runs(tmp_path: Path) -> None:
    import unicodedata

    from fr_media.cli import _ensure_raw_video_link

    ep_dir = tmp_path / "episodes" / "lupin_s01e02"
    nfd_name = unicodedata.normalize("NFD", "Lupin Épisode 02 [1080p].mkv")
    src_mkv = tmp_path / nfd_name
    src_mkv.write_bytes(b"fake-mkv")

    # Pre-create a broken symlink to ensure it gets cleaned up cleanly
    raw_dir = ep_dir / "raw"
    raw_dir.mkdir(parents=True)
    broken = raw_dir / src_mkv.resolve().name
    broken.symlink_to(tmp_path / "missing_target.mkv")

    resolved = _ensure_raw_video_link(ep_dir, src_mkv)
    assert resolved == src_mkv.resolve()
    linked = raw_dir / resolved.name
    assert linked.is_symlink()
    assert linked.exists()
    assert linked.resolve() == resolved


def test_ledger_wal_and_curation_records_and_cleans_learning_lemmas(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import yaml

    from fr_media.stage4_guide import run_curation

    cfg = PipelineConfig()
    monkeypatch.setattr(PipelineConfig, "episodes_dir", property(lambda self: tmp_path / "episodes"))
    monkeypatch.setattr(PipelineConfig, "data_dir", property(lambda self: tmp_path / "data"))

    ep_dir = tmp_path / "episodes" / "lupin_wal_test"
    (ep_dir / "work").mkdir(parents=True)
    (ep_dir / "curation").mkdir(parents=True)

    card = ApprovedCard(
        card_id="lupin_wal_test_c01_0001",
        line_id="lupin_wal_test_0001",
        chunk_idx=1,
        start=1.0,
        end=3.5,
        sentence_verbatim="Lâche pas l'affaire maintenant.",
        sentence_standard="Ne lâche pas l'affaire maintenant.",
        target_lemma="lâcher",
        target_pos="VERB",
        sentence_verbatim_html="<b>Lâche</b> pas l'affaire maintenant.",
        sentence_translation="Don't let go of the case now.",
        target_display="lâcher (v.)",
        gloss="to let go / give up on",
        phonetic_note="ne-drop",
        source_meta="lupin_wal_test · 00:01",
        approved=False,
    )
    (ep_dir / "work" / "enriched_episode.json").write_text(
        ApprovedCardsDocument(episode_id="lupin_wal_test", chunk_idx=0, cards=[card]).model_dump_json(),
        encoding="utf-8",
    )
    (ep_dir / "curation" / "review_queue_episode.yaml").write_text(
        yaml.safe_dump(
            {
                "episode_id": "lupin_wal_test",
                "chunk_idx": 0,
                "cards": [{"card_id": card.card_id, "decision": "approve"}],
            }
        ),
        encoding="utf-8",
    )

    run_curation("lupin_wal_test", 0, cfg, from_yaml=True)
    db = LedgerDB(cfg.db_path)
    with db.connect() as conn:
        mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
    assert str(mode).lower() == "wal"
    assert ("lâcher", "VERB") in db.get_known_set(include_learning=True)
    assert ("lâcher", "VERB") not in db.get_known_set(include_learning=False)

    # Re-curating with decision: skip must clean up the un-synced curated_approved lemma
    (ep_dir / "curation" / "review_queue_episode.yaml").write_text(
        yaml.safe_dump(
            {
                "episode_id": "lupin_wal_test",
                "chunk_idx": 0,
                "cards": [{"card_id": card.card_id, "decision": "skip"}],
            }
        ),
        encoding="utf-8",
    )
    run_curation("lupin_wal_test", 0, cfg, from_yaml=True)
    assert ("lâcher", "VERB") not in db.get_known_set(include_learning=True)


def test_has_video_stream_distinguishes_audio_only_and_album_art() -> None:
    from fr_media.stage1_asr import has_video_stream

    assert has_video_stream({"streams": [{"codec_type": "audio"}]}) is False
    assert (
        has_video_stream({"streams": [{"codec_type": "video", "disposition": {"attached_pic": 1}}]})
        is False
    )
    assert (
        has_video_stream({"streams": [{"codec_type": "video", "disposition": {"attached_pic": 0}}]})
        is True
    )


def test_audio_only_m4a_stage5_skips_screenshots(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import subprocess

    from fr_media.models import (
        AlignedEpisodeDocument,
        AlignedLine,
        TranscriptSegment,
        WhisperXDocument,
    )
    from fr_media.stage5_media import _find_source_video, build_chunk_media
    from fr_media.stage5_reader import build_scene_reader

    cfg = PipelineConfig()
    cfg.media.slow_tts.enabled = False
    monkeypatch.setattr(PipelineConfig, "data_dir", property(lambda self: tmp_path / "data"))
    monkeypatch.setattr(PipelineConfig, "episodes_dir", property(lambda self: tmp_path / "episodes"))

    ep_id = "podcast_audio_only_test"
    ep_dir = cfg.episode_dir(ep_id)
    (ep_dir / "raw").mkdir(parents=True)
    (ep_dir / "work").mkdir(parents=True)
    (ep_dir / "curation").mkdir(parents=True)

    m4a_path = ep_dir / "raw" / "sample.m4a"
    subprocess.run(
        [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=6",
            "-c:a", "aac", str(m4a_path),
        ],
        check=True,
    )
    assert _find_source_video(ep_dir) == m4a_path

    wx = WhisperXDocument(
        episode_id=ep_id,
        backend="mlx_local",
        model="mlx-community/whisper-large-v3-turbo",
        duration_sec=6.0,
        segments=[TranscriptSegment(seg_id="s1", chunk_idx=1, start=0.5, end=3.5, text="La matière nous résiste.")],
    )
    (ep_dir / "work" / "whisperx.json").write_text(wx.model_dump_json(), encoding="utf-8")
    aligned = AlignedEpisodeDocument(
        episode_id=ep_id,
        lines=[
            AlignedLine(
                line_id="l1",
                seg_id="s1",
                chunk_idx=1,
                start=0.5,
                end=3.5,
                asr_text="La matière nous résiste.",
                adjudicated_verbatim="La matière nous résiste.",
                standard_written="La matière nous résiste.",
            )
        ],
    )
    (ep_dir / "work" / "aligned_lines.json").write_text(aligned.model_dump_json(), encoding="utf-8")
    approved = ApprovedCardsDocument(
        episode_id=ep_id,
        chunk_idx=0,
        cards=[
            ApprovedCard(
                card_id="pod_001",
                line_id="l1",
                chunk_idx=1,
                start=0.5,
                end=3.5,
                sentence_verbatim="La matière nous résiste.",
                sentence_standard="La matière nous résiste.",
                sentence_verbatim_html="La matière nous <b>résiste</b>.",
                sentence_translation="Matter resists us.",
                target_lemma="résister",
                target_pos="VERB",
                target_display="résister (v.)",
                gloss="to resist",
                source_meta="podcast · 00:00",
                approved=True,
            )
        ],
    )
    (ep_dir / "curation" / "approved_cards_episode.json").write_text(
        approved.model_dump_json(), encoding="utf-8"
    )

    out_doc, line_map, condensed = build_chunk_media(ep_id, 0, cfg, build_condensed=True)
    assert out_doc.cards[0].screenshot_file == ""
    assert (ep_dir / "output" / "media" / out_doc.cards[0].audio_file).exists()
    assert condensed is not None and condensed.exists()
    scene_html, _idx = build_scene_reader(ep_id, 0, cfg, line_audio_map=line_map)
    html_body = scene_html.read_text(encoding="utf-8")
    assert "Listen to the full podcast" in html_body
    assert 'class="card-thumb"' not in html_body


def test_3mode_anki_templates_validation_and_export(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import re
    import zipfile

    from fr_media.stage6_anki import (
        ANKI_3MODE_TEMPLATES,
        NOTE_FIELDS_3MODE,
        export_chunk_apkg,
        normalize_typing_text,
        validate_3mode_cards,
    )

    # Check template invariants: exact 1/1 {{type:SentencePlain}} on typing Fronts only, no top-level let/const
    assert len(ANKI_3MODE_TEMPLATES) == 3
    assert "{{type:" not in ANKI_3MODE_TEMPLATES[0]["Front"]
    assert "{{type:" not in ANKI_3MODE_TEMPLATES[0]["Back"]
    for tpl in ANKI_3MODE_TEMPLATES[1:]:
        assert tpl["Front"].count("{{type:SentencePlain}}") == 1
        assert "{{type:" not in tpl["Back"]
        assert "{{FrontSide}}" in tpl["Back"]
        for side in (tpl["Front"], tpl["Back"]):
            for script_body in re.findall(r"<script[^>]*>(.*?)</script>", side, flags=re.DOTALL):
                assert "(function()" in script_body
                assert not re.search(r"\b(?:let|const)\b", script_body)

    assert normalize_typing_text("L’esprit\u202f: c’est «\u00a0un\u00a0» pas…") == "L'esprit : c'est « un » pas..."

    cfg = PipelineConfig()
    monkeypatch.setattr(PipelineConfig, "data_dir", property(lambda self: tmp_path / "data"))
    monkeypatch.setattr(PipelineConfig, "episodes_dir", property(lambda self: tmp_path / "episodes"))

    ep_id = "ep_3mode_test"
    ep_dir = cfg.episode_dir(ep_id)
    (ep_dir / "curation").mkdir(parents=True)
    (ep_dir / "output" / "media").mkdir(parents=True)
    (ep_dir / "output" / "media" / "c1.mp3").write_bytes(b"ID3fake")
    (ep_dir / "output" / "media" / "c1_slow.mp3").write_bytes(b"ID3slow")

    card = ApprovedCard(
        card_id="ep_3mode_0001",
        line_id="l1",
        chunk_idx=1,
        start=1.0,
        end=3.0,
        sentence_verbatim="L’esprit précède l’expérience — c’est un fait.",
        sentence_standard="L'esprit précède l'expérience — c'est un fait.",
        sentence_verbatim_html="L’esprit <b>précède</b> l’expérience — c’est un fait.",
        sentence_translation="The mind precedes experience — that is a fact.",
        target_lemma="précéder",
        target_pos="VERB",
        target_display="précéder (v.)",
        gloss="to precede",
        source_meta="not_a_toe · 00:01",
        audio_file="c1.mp3",
        slow_audio_file="c1_slow.mp3",
        approved=True,
    )
    validate_3mode_cards([card])

    doc = ApprovedCardsDocument(episode_id=ep_id, chunk_idx=0, cards=[card])
    (ep_dir / "curation" / "approved_cards_episode.json").write_text(
        doc.model_dump_json(indent=2), encoding="utf-8"
    )

    stored_notes: list[dict] = []
    created_models: dict[str, dict] = {}
    sync_calls = 0

    def fake_invoke(self, action: str, **params):
        nonlocal sync_calls
        if action == "version":
            return 6
        if action == "sync":
            sync_calls += 1
            return None
        if action == "createDeck":
            return True
        if action == "modelNames":
            return list(created_models.keys())
        if action == "createModel":
            created_models[params["modelName"]] = params
            return True
        if action == "modelFieldNames":
            return list(created_models[params["modelName"]]["inOrderFields"])
        if action == "modelTemplates":
            return {
                t["Name"]: {"Front": t["Front"], "Back": t["Back"]}
                for t in created_models[params["modelName"]]["cardTemplates"]
            }
        if action == "modelStyling":
            return {"css": created_models[params["modelName"]]["css"]}
        if action == "findNotes":
            return list(range(1, len(stored_notes) + 1))
        if action == "findCards":
            # 3 cards per note for FrenchMedia_iPlus1_3Mode
            return list(range(1, len(stored_notes) * 3 + 1))
        if action == "notesInfo":
            return [
                {
                    "noteId": i + 1,
                    "fields": {k: {"value": v} for k, v in n["fields"].items()},
                }
                for i, n in enumerate(stored_notes)
            ]
        if action == "storeMediaFile":
            return params["filename"]
        if action == "addNotes":
            ids = []
            for n in params["notes"]:
                stored_notes.append(n)
                ids.append(len(stored_notes))
            return ids
        raise AssertionError(f"Unexpected AnkiConnect action: {action}")

    deck_target = "French::MediaImmersion::Not a ToE"
    with patch("fr_media.stage6_anki.AnkiConnectClient.invoke", new=fake_invoke):
        res1 = export_chunk_ankiconnect(ep_id, 0, cfg, deck_name=deck_target, card_mode="3mode")
        res2 = export_chunk_ankiconnect(ep_id, 0, cfg, deck_name=deck_target, card_mode="3mode")

    assert res1 == {"added": 1, "updated": 0, "skipped": 0, "ankiweb_synced": 1}
    assert res2 == {"added": 0, "updated": 0, "skipped": 1, "ankiweb_synced": 0}
    assert sync_calls == 1
    assert cfg.anki.note_type_3mode in created_models
    assert created_models[cfg.anki.note_type_3mode]["inOrderFields"] == NOTE_FIELDS_3MODE
    assert stored_notes[0]["deckName"] == deck_target
    assert stored_notes[0]["fields"]["SentencePlain"] == "L'esprit précède l'expérience — c'est un fait."

    apkg = export_chunk_apkg(ep_id, 0, cfg, deck_name=deck_target, card_mode="3mode")
    assert apkg.exists() and apkg.stat().st_size > 1000
    with zipfile.ZipFile(apkg) as zf:
        assert "media" in set(zf.namelist())

