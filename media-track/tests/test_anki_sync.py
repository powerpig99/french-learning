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

