"""Tests for curation preservation, per-episode settings, corrections, ledger safety, backups and export."""

from __future__ import annotations

import json
import os
import sqlite3
import zipfile
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from fr_media import cli, corrections
from fr_media.backup import DataSafetyError, auto_snapshot, configured_backup_dir, create_backup
from fr_media.config import PipelineConfig, load_config
from fr_media.db import LedgerDB
from fr_media.episode_settings import infer_settings, inspect_apkg, load_settings, resolve_settings
from fr_media.models import (
    AlignedEpisodeDocument,
    AlignedLine,
    ApprovedCard,
    ApprovedCardsDocument,
    CandidatesDocument,
    CardCandidate,
    CardEnrichment,
    GuideTaskPayload,
    GuideTaskResponse,
    ProofreadTask,
    TranscriptSegment,
    WhisperXDocument,
)
from fr_media.stage2_diff import (
    PROOFREAD_PROMPT,
    PROOFREAD_REQUEST,
    PROOFREAD_RESPONSE,
    apply_diff,
    capture_corrections,
    pair_segments_with_cues,
    prepare_diff,
    reapply_corrections,
)
from fr_media.stage3_filter import _load_existing_approved_refs
from fr_media.stage4_guide import apply_guide, prepare_guide, run_curation, scope_suffix
from fr_media.stage6_anki import (
    AnkiConnectClient,
    AnkiConnectError,
    AnkiTransportError,
    export_chunk_ankiconnect,
    export_chunk_apkg,
)

EP = "ep_safe"
TOE_DECK = "French::MediaImmersion::Not a ToE"


@pytest.fixture
def cfg(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> PipelineConfig:
    monkeypatch.setattr(PipelineConfig, "data_dir", property(lambda self: tmp_path / "data"))
    monkeypatch.setattr(PipelineConfig, "episodes_dir", property(lambda self: tmp_path / "episodes"))
    c = PipelineConfig()
    c.anki.auto_launch_anki = False
    c.anki.ankiconnect_url = "http://127.0.0.1:9"
    monkeypatch.setattr(cli, "load_config", lambda: c)
    return c


def _ep(cfg: PipelineConfig, ep: str = EP) -> Path:
    d = cfg.episode_dir(ep)
    for sub in ("work/tasks", "curation", "output/media"):
        (d / sub).mkdir(parents=True, exist_ok=True)
    LedgerDB(cfg.db_path).upsert_episode(ep, "/tmp/v.mp4", None, "mlx_local", False, 2, "curated")
    return d


def _cand(i: int, ep: str = EP, chunk: int = 1) -> CardCandidate:
    text = f"Voici la phrase numéro {i}."
    return CardCandidate(
        card_id=f"{ep}_c{i:02d}", line_id=f"{ep}_{i:04d}", chunk_idx=chunk, start=i * 5.0, end=i * 5.0 + 3,
        sentence_verbatim=text, sentence_standard=text, target_lemma=f"mot{i}", target_pos="NOUN",
    )


def _card(i: int, ep: str = EP, chunk: int = 1, **kw) -> ApprovedCard:
    c = _cand(i, ep, chunk)
    data = dict(
        c.model_dump(), sentence_verbatim_html=c.sentence_verbatim, sentence_translation=f"Sentence {i}.",
        target_display=f"mot{i}", gloss=f"word {i}", source_meta=ep, approved=True,
    )
    data.update(kw)
    return ApprovedCard(**data)


def _approve(cfg, cards, ep=EP, chunk=0) -> Path:
    p = cfg.episode_dir(ep) / "curation" / f"approved_cards_{scope_suffix(chunk)}.json"
    p.write_text(ApprovedCardsDocument(episode_id=ep, chunk_idx=chunk, cards=cards).model_dump_json(), "utf-8")
    return p


def _approved_ids(path: Path) -> list[str]:
    return [c.card_id for c in ApprovedCardsDocument.model_validate_json(path.read_text("utf-8")).cards]


def _aligned(cfg, n=4, ep=EP) -> None:
    lines = []
    for i in range(1, n + 1):
        c = _cand(i, ep)
        lines.append(AlignedLine(
            line_id=c.line_id, seg_id=f"s{i}", chunk_idx=1, start=c.start, end=c.end, asr_text=c.sentence_verbatim,
            adjudicated_verbatim=c.sentence_verbatim, standard_written=c.sentence_verbatim,
        ))
    (cfg.episode_dir(ep) / "work" / "aligned_lines.json").write_text(
        AlignedEpisodeDocument(episode_id=ep, lines=lines).model_dump_json(), "utf-8"
    )


def _guide(cfg, cands, chunk=0, gloss="new gloss") -> tuple[list[str], Path]:
    work = cfg.episode_dir(EP) / "work"
    (work / "candidates.json").write_text(
        CandidatesDocument(episode_id=EP, mode="bridge_a1_a2", candidates=cands).model_dump_json(), "utf-8"
    )
    req = GuideTaskPayload.model_validate_json(prepare_guide(EP, chunk, cfg).read_text("utf-8"))
    resp = GuideTaskResponse(
        episode_id=EP, chunk_idx=chunk, scene_title="T", scene_summary="S",
        card_enrichments=[
            CardEnrichment(card_id=c.card_id, sentence_verbatim_html=c.sentence_verbatim,
                           sentence_translation="New.", target_display=c.target_lemma, gloss=gloss)
            for c in req.candidates
        ],
    )
    Path(req.expected_response_path).write_text(resp.model_dump_json(), "utf-8")
    return [c.card_id for c in req.candidates], apply_guide(EP, chunk, cfg)[1]


def _decide(queue: Path, **decisions) -> None:
    q = yaml.safe_load(queue.read_text("utf-8"))
    for row in q["cards"]:
        row["decision"] = decisions.get(row["card_id"], row["decision"])
    queue.write_text(yaml.safe_dump(q, allow_unicode=True), "utf-8")


# 1. Preservation -----------------------------------------------------------

@pytest.mark.parametrize("chunk", [0, 1])
def test_refilter_keeps_approved_cards_and_backs_up(cfg, chunk):
    d = _ep(cfg)
    _aligned(cfg)
    _guide(cfg, [_cand(1), _cand(2)], chunk, gloss="original")
    first = run_curation(EP, chunk, cfg, approve_all=True)

    # Stage 3 omits approved lines on a re-run.
    asked, _ = _guide(cfg, [_cand(3)], chunk)
    assert asked == [f"{EP}_c03"]
    second = run_curation(EP, chunk, cfg, from_yaml=True)
    assert [c.card_id for c in second.cards] == [f"{EP}_c0{i}" for i in (1, 2, 3)]
    assert second.cards[:2] == first.cards
    suf = scope_suffix(chunk)
    assert list((d / "curation" / "backups").glob(f"approved_cards_{suf}.*.json"))
    assert list((d / "curation" / "backups").glob(f"review_queue_{suf}.*.yaml"))


def test_refilter_remembers_skips_and_allows_explicit_removal(cfg):
    _ep(cfg)
    _aligned(cfg)
    _, q = _guide(cfg, [_cand(1), _cand(2)])
    _decide(q, **{f"{EP}_c02": "skip"})
    run_curation(EP, 0, cfg, from_yaml=True)
    _, q = _guide(cfg, [_cand(2), _cand(3)])
    doc = run_curation(EP, 0, cfg, approve_all=True)
    assert [c.card_id for c in doc.cards] == [f"{EP}_c01", f"{EP}_c03"]
    _decide(q, **{f"{EP}_c01": "skip"})
    assert [c.card_id for c in run_curation(EP, 0, cfg, from_yaml=True).cards] == [f"{EP}_c03"]


def test_curation_keeps_cards_missing_from_stale_enrichment(cfg):
    d = _ep(cfg)
    _approve(cfg, [_card(1)])
    (d / "work" / "enriched_episode.json").write_text(
        ApprovedCardsDocument(episode_id=EP, cards=[_card(2)]).model_dump_json(), "utf-8"
    )
    assert len(run_curation(EP, 0, cfg, approve_all=True).cards) == 2


def test_corrupt_approved_file_stops_refilter(cfg):
    d = _ep(cfg)
    _aligned(cfg)
    _guide(cfg, [_cand(1)])
    (d / "curation" / "approved_cards_episode.json").write_text("{broken", "utf-8")
    with pytest.raises(DataSafetyError):
        _load_existing_approved_refs(d)
    with pytest.raises(DataSafetyError):
        run_curation(EP, 0, cfg, approve_all=True)


# 2. Per-episode settings ---------------------------------------------------

def test_not_a_toe_settings_are_inferred(cfg):
    ep = "not_a_toe_528_deep_dive"
    _ep(cfg, ep)
    LedgerDB(cfg.db_path).log_card("x", ep, 1, "mot", "NOUN", "synced", 5)
    for c in (cfg, load_config()):
        s = resolve_settings(ep, c)
        assert (s.deck, s.card_mode, s.slow_tts_mode) == (TOE_DECK, "3mode", "all")
    assert infer_settings(ep, cfg).exported_card_mode == "3mode"
    assert not (cfg.episode_dir(ep) / "curation" / "episode_settings.json").exists()


def test_settings_survive_resume(cfg, monkeypatch):
    d = _ep(cfg)
    _whisper(cfg, ["Bonjour tout le monde."])
    r = cli.run_episode_pipeline(EP, cfg, deck="My::Deck", card_mode="3mode", slow_tts_mode="all")
    assert r["gate"] == "stage2_proofread"
    _respond(cfg, [])
    apply_diff(EP, cfg)
    (d / "work" / "candidates.json").write_text("{}", "utf-8")
    (d / "curation" / "review_queue_episode.yaml").write_text("cards: []", "utf-8")
    _approve(cfg, [_card(1)])
    seen = {}

    def fake_media(ep, chunk, c, **kw):
        seen["slow"] = kw["slow_tts_mode"]
        return ApprovedCardsDocument(episode_id=ep), {}, None

    monkeypatch.setattr(cli, "build_chunk_media", fake_media)
    monkeypatch.setattr(cli, "build_scene_reader", lambda *a, **k: (d / "i.html", d / "i.html"))
    assert cli.run_episode_pipeline(EP, cfg)["status"] == "complete"
    assert seen["slow"] == "all"
    assert inspect_apkg(d / "output" / f"{EP}_episode.apkg", cfg) == ("3mode", "My::Deck")


def test_mode_change_after_export_is_guarded(cfg):
    d = _ep(cfg)
    _approve(cfg, [_card(1)])
    apkg = export_chunk_apkg(EP, 0, cfg, deck_name="D", card_mode="3mode")
    # Inference from the .apkg alone, as for episodes exported before settings existed.
    (d / "curation" / "episode_settings.json").unlink()
    export_chunk_apkg(EP, 0, cfg)
    assert inspect_apkg(apkg, cfg) == ("3mode", "D")
    with pytest.raises(DataSafetyError, match="--allow-mode-change"):
        export_chunk_apkg(EP, 0, cfg, card_mode="1mode")
    res = CliRunner().invoke(cli.app, ["export", "-e", EP, "--card-mode", "1mode"])
    assert res.exit_code == 2
    assert inspect_apkg(apkg, cfg)[0] == "3mode"
    export_chunk_apkg(EP, 0, cfg, card_mode="1mode", allow_mode_change=True)
    assert inspect_apkg(apkg, cfg)[0] == "1mode"
    assert list((d / "work" / "apkg_backups").glob("*.apkg"))
    assert load_settings(d).exported_card_mode == "1mode"


def test_live_notes_of_other_mode_are_never_touched(cfg, anki):
    _ep(cfg)
    _approve(cfg, [_card(1)])
    export_chunk_ankiconnect(EP, 0, cfg, card_mode="3mode")
    anki.calls.clear()
    with pytest.raises(DataSafetyError):
        export_chunk_ankiconnect(EP, 0, cfg, card_mode="1mode", allow_mode_change=True)
    assert not {"createModel", "createDeck", "updateNoteFields"} & set(anki.calls)


# 3. Subtitle-free audio ----------------------------------------------------

def _segs(texts, low=()):
    return [
        TranscriptSegment(seg_id=f"s{i}", start=i * 5.0, end=i * 5.0 + 3, text=t,
                          avg_logprob=-1.5 if i in low else -0.2)
        for i, t in enumerate(texts)
    ]


def _whisper(cfg, texts, low=()):
    doc = WhisperXDocument(episode_id=EP, backend="mlx_local", model="m", duration_sec=100, segments=_segs(texts, low))
    (cfg.episode_dir(EP) / "work" / "whisperx.json").write_text(doc.model_dump_json(), "utf-8")


def _respond(cfg, items, reviewed=True):
    (cfg.episode_dir(EP) / "work" / "tasks" / PROOFREAD_RESPONSE).write_text(
        json.dumps({"episode_id": EP, "reviewed": reviewed, "items": items}), "utf-8"
    )


def _texts(doc):
    return [ln.adjudicated_verbatim for ln in doc.lines]


def test_audio_only_filters(cfg):
    out = []
    texts = ["Un vrai début.", "Sous-titrage ST' 501", "boucle", "boucle", "boucle", "bruit", "La fin arrive."]
    lines, _ = pair_segments_with_cues(EP, _segs(texts, low={5}), [], filtered_out=out)
    assert [ln.line_id for ln in lines] == [f"{EP}_0001", f"{EP}_0007"]
    assert [f.reason for f in out] == ["hallucination"] + ["repetition_loop"] * 3 + ["low_confidence"]


def test_proofread_gate_and_durable_corrections(cfg):
    d = _ep(cfg)
    assert (cfg.prompts_dir / PROOFREAD_PROMPT).exists()
    _whisper(cfg, ["Le poste est long.", "Une phrase en double.", "Un murmure utile."], low={2})
    assert cli.run_episode_pipeline(EP, cfg)["gate"] == "stage2_proofread"
    assert cli.run_episode_pipeline(EP, cfg)["gate"] == "stage2_proofread"
    task = ProofreadTask.model_validate_json((d / "work" / "tasks" / PROOFREAD_REQUEST).read_text("utf-8"))
    assert len(task.lines) == 2 and len(task.filtered_segments) == 1

    _respond(cfg, [], reviewed=False)
    with pytest.raises(ValueError):
        apply_diff(EP, cfg)
    _respond(cfg, [{"line_id": "nope", "drop": True}])
    with pytest.raises(ValueError):
        apply_diff(EP, cfg)

    _respond(cfg, [
        {"line_id": f"{EP}_0001", "adjudicated_verbatim": "Le post est long."},
        {"line_id": f"{EP}_0002", "drop": True},
        {"line_id": f"{EP}_0003", "diff_type": "clean_match"},
    ])
    expected = ["Le post est long.", "Un murmure utile."]
    assert _texts(apply_diff(EP, cfg)) == expected
    assert _texts(apply_diff(EP, cfg)) == expected
    doc, req = prepare_diff(EP, cfg)
    assert req is None and _texts(doc) == expected

    _, req = prepare_diff(EP, cfg, reproofread=True)
    assert ProofreadTask.model_validate_json(req.read_text("utf-8")).lines[0].text == expected[0]
    assert cli.run_episode_pipeline(EP, cfg)["gate"] == "stage2_proofread"
    _respond(cfg, [])
    assert _texts(apply_diff(EP, cfg)) == expected


def _legacy(cfg):
    d = _ep(cfg)
    texts = ["Le poste est long.", "Une autre phrase ici.", "Phrase fantôme."]
    _whisper(cfg, texts)
    lines, _ = pair_segments_with_cues(EP, _segs(texts), [])
    doc = AlignedEpisodeDocument(episode_id=EP, lines=lines)
    (d / "work" / "aligned_lines_draft.json").write_text(doc.model_dump_json(), "utf-8")
    doc.lines[0].diff_type = "asr_error"
    doc.lines[0].adjudicated_verbatim = doc.lines[0].standard_written = "Le post est long."
    doc.lines.pop()
    path = d / "work" / "aligned_lines.json"
    path.write_text(doc.model_dump_json(), "utf-8")
    os.utime(path, (path.stat().st_atime, path.stat().st_mtime + 5))
    return d, path


def test_capture_legacy_hand_edits(cfg):
    d, path = _legacy(cfg)
    before = (path.read_bytes(), path.stat().st_mtime)
    assert capture_corrections(EP, cfg, dry_run=True).hand_edits == 1
    assert not corrections.corrections_path(d).exists()
    res = CliRunner().invoke(cli.app, ["capture-corrections", "--all"])
    assert res.exit_code == 0, res.output
    assert len(corrections.load_corrections(d, EP).corrections) == 2
    assert capture_corrections(EP, cfg).hand_edits == 0
    reapply_corrections(EP, cfg)
    assert (path.read_bytes(), path.stat().st_mtime) == before


def test_rerun_protects_uncaptured_hand_edits(cfg):
    d, path = _legacy(cfg)
    doc, req = prepare_diff(EP, cfg)
    assert req is None and _texts(doc) == ["Le post est long.", "Une autre phrase ici."]

    # A later hand edit is captured too.
    doc.lines[1].adjudicated_verbatim = "Une autre phrase, ici."
    path.write_text(doc.model_dump_json(), "utf-8")
    assert _texts(apply_diff(EP, cfg))[1] == "Une autre phrase, ici."

    # Uncapturable edits and unmatched corrections stop instead of losing work.
    doc.lines[1].start += 1
    path.write_text(doc.model_dump_json(), "utf-8")
    with pytest.raises(DataSafetyError):
        prepare_diff(EP, cfg)
    doc.lines[1].start -= 1
    path.write_text(doc.model_dump_json(), "utf-8")
    _whisper(cfg, ["Texte totalement différent."])
    with pytest.raises(DataSafetyError, match="no longer match"):
        prepare_diff(EP, cfg)
    assert _texts(corrections.read_doc(path))[0] == "Le post est long."


# 4. Ledger -----------------------------------------------------------------

def test_note_id_keeps_card_protected(cfg):
    db = LedgerDB(cfg.db_path)
    db.log_card("a", EP, 1, "alpha", "NOUN", "synced", 11)
    db.log_card("a", EP, 1, "alpha", "NOUN", "approved")
    db.log_card("b", EP, 1, "beta", "NOUN", "synced", 12)
    db.upsert_lemma("beta", "NOUN", status="learning", source="curated_approved", first_seen_ep=EP)
    with db.connect() as conn:
        assert conn.execute("SELECT status FROM cards_log WHERE card_id='a'").fetchone()[0] == "synced"
        conn.execute("UPDATE cards_log SET status='approved' WHERE card_id='b'")  # legacy damage
    assert db.get_synced_card_ids(EP) == {"a", "b"} == db.get_synced_card_ids()
    assert db.cleanup_rejected_curated_lemmas(EP, set()) == 0


def test_cleanup_is_scoped_to_chunk(cfg):
    d = _ep(cfg)
    for chunk in (1, 2):
        (d / "work" / f"enriched_chunk0{chunk}.json").write_text(
            ApprovedCardsDocument(episode_id=EP, chunk_idx=chunk, cards=[_card(chunk, chunk=chunk)]).model_dump_json(),
            "utf-8",
        )
        run_curation(EP, chunk, cfg, approve_all=True)
    db = LedgerDB(cfg.db_path)
    assert {"mot1", "mot2"} <= db.get_known_lemma_strings(include_learning=True)
    (d / "curation" / "review_queue_chunk02.yaml").write_text(
        yaml.safe_dump({"cards": [{"card_id": f"{EP}_c02", "decision": "skip"}]}), "utf-8"
    )
    run_curation(EP, 2, cfg, from_yaml=True)
    known = db.get_known_lemma_strings(include_learning=True)
    assert "mot1" in known and "mot2" not in known


# 5. Backups ----------------------------------------------------------------

def test_backup_contents_rotation_and_destination(cfg, tmp_path, monkeypatch):
    d = _ep(cfg)
    _approve(cfg, [_card(1)])
    (d / "work" / "candidates.json").write_text("{}", "utf-8")
    (d / "work" / "audio_16k.flac").write_bytes(b"x")
    cfg.backup.dir = str(tmp_path / "from_cfg")
    assert configured_backup_dir(cfg) == tmp_path / "from_cfg"
    dest = tmp_path / "from_env"
    monkeypatch.setenv("FR_PIPE_BACKUP_DIR", str(dest))
    archives = [create_backup(cfg, keep=2) for _ in range(3)]
    assert sorted(dest.glob("*.zip")) == archives[1:]
    with zipfile.ZipFile(archives[-1]) as zf:
        names = set(zf.namelist())
        assert {f"episodes/{EP}/curation/approved_cards_episode.json", f"episodes/{EP}/work/candidates.json"} <= names
        assert not any(n.endswith(".flac") for n in names)
        zf.extract("data/known_lemmas.sqlite", tmp_path / "x")
    conn = sqlite3.connect(tmp_path / "x" / "data" / "known_lemmas.sqlite")
    assert conn.execute("SELECT episode_id FROM episodes").fetchone()[0] == EP
    conn.close()
    res = CliRunner().invoke(cli.app, ["backup", "--dest", str(tmp_path / "cli")])
    assert res.exit_code == 0 and list((tmp_path / "cli").glob("fr-media-backup-*.zip"))


def test_auto_snapshot_after_curation_and_export(cfg):
    d = _ep(cfg)
    (d / "work" / "enriched_episode.json").write_text(
        ApprovedCardsDocument(episode_id=EP, cards=[_card(1)]).model_dump_json(), "utf-8"
    )
    snaps = cfg.data_dir / "backups" / "auto" / EP
    run_curation(EP, 0, cfg, approve_all=True)
    assert len(list(snaps.glob("*.zip"))) == 1
    assert auto_snapshot(cfg, EP) is None  # unchanged
    export_chunk_apkg(EP, 0, cfg)
    assert len(list(snaps.glob("*.zip"))) == 2


# 6. Export robustness ------------------------------------------------------

class FakeAnki:
    def __init__(self):
        self.notes: dict[int, dict] = {}
        self.models: dict[str, dict] = {}
        self.calls: list[str] = []
        self.batches: list[tuple[int, float | None]] = []
        self.reject: set[str] = set()
        self.batch_error = False
        self.timeout_on_batch: int | None = None
        self.sync_fails = False

    def _add(self, n):
        nid = len(self.notes) + 1
        self.notes[nid] = n
        return nid

    def invoke(self, action, _timeout=None, **p):
        self.calls.append(action)
        if action == "version":
            return 6
        if action == "sync":
            if self.sync_fails:
                raise AnkiConnectError("offline")
            return None
        if action == "modelNames":
            return list(self.models)
        if action == "createModel":
            self.models[p["modelName"]] = p
            return True
        if action == "modelFieldNames":
            return self.models[p["modelName"]]["inOrderFields"]
        if action == "modelTemplates":
            return {t["Name"]: t for t in self.models[p["modelName"]]["cardTemplates"]}
        if action == "modelStyling":
            return {"css": self.models[p["modelName"]]["css"]}
        if action == "findNotes":
            return list(self.notes)
        if action == "findCards":
            return [0] * (3 * len(self.notes))
        if action == "notesInfo":
            return [
                {"noteId": i, "modelName": self.notes[i]["modelName"],
                 "fields": {k: {"value": v} for k, v in self.notes[i]["fields"].items()}}
                for i in p["notes"]
            ]
        if action == "addNotes":
            self.batches.append((len(p["notes"]), _timeout))
            if self.timeout_on_batch == len(self.batches):
                self._add(p["notes"][0])
                raise AnkiTransportError("timed out")
            out = []
            for n in p["notes"]:
                if n["fields"]["CardID"] in self.reject:
                    if self.batch_error:
                        raise AnkiConnectError("duplicate")
                    out.append(None)
                else:
                    out.append(self._add(n))
            return out
        if action == "addNote":
            if p["note"]["fields"]["CardID"] in self.reject:
                raise AnkiConnectError("duplicate")
            return self._add(p["note"])
        if action in ("createDeck", "updateModelTemplates", "updateModelStyling", "storeMediaFile"):
            return None
        raise AssertionError(action)


@pytest.fixture
def anki(monkeypatch):
    fake = FakeAnki()
    monkeypatch.setattr(AnkiConnectClient, "invoke", lambda self, action, **p: fake.invoke(action, **p))
    return fake


def test_export_batches_and_reports_rejections(cfg, anki):
    _ep(cfg)
    _approve(cfg, [_card(i) for i in range(1, 6)])
    cfg.anki.add_notes_batch_size = 2
    anki.reject = {f"{EP}_c03"}
    res = export_chunk_ankiconnect(EP, 0, cfg)
    assert anki.batches == [(2, 120.0), (2, 120.0), (1, 120.0)]
    assert res["added"] == 4 and res["rejected"] == 1


def test_export_recovers_partial_batch_error(cfg, anki):
    _ep(cfg)
    _approve(cfg, [_card(i) for i in range(1, 4)])
    anki.reject, anki.batch_error = {f"{EP}_c02"}, True
    res = export_chunk_ankiconnect(EP, 0, cfg)
    assert res["added"] == 2 and res["rejected"] == 1 and len(anki.notes) == 2


def test_export_holds_back_missing_media(cfg, anki):
    d = _ep(cfg)
    _approve(cfg, [_card(1, audio_file="a.mp3"), _card(2)])
    res = export_chunk_ankiconnect(EP, 0, cfg)
    assert res["added"] == 1 and res["missing_media"] == 1
    (d / "output" / "media" / "a.mp3").write_bytes(b"ID3")
    assert export_chunk_ankiconnect(EP, 0, cfg)["added"] == 1


def test_failed_ankiweb_sync_is_retried(cfg, anki):
    _ep(cfg)
    _approve(cfg, [_card(1)])
    anki.sync_fails = True
    assert export_chunk_ankiconnect(EP, 0, cfg)["ankiweb_synced"] == 0
    anki.sync_fails = False
    assert export_chunk_ankiconnect(EP, 0, cfg)["ankiweb_synced"] == 1
    assert export_chunk_ankiconnect(EP, 0, cfg)["ankiweb_synced"] == 0


def test_apkg_fallback_only_when_unreachable(cfg, monkeypatch):
    d = _ep(cfg)
    _approve(cfg, [_card(1), _card(2)])
    apkg = d / "output" / f"{EP}_episode.apkg"
    fake = FakeAnki()
    fake.timeout_on_batch = 1
    with monkeypatch.context() as m:
        m.setattr(AnkiConnectClient, "invoke", lambda self, action, **p: fake.invoke(action, **p))
        res = CliRunner().invoke(cli.app, ["export", "-e", EP, "--no-sync-known"])
        assert res.exit_code == 1 and not apkg.exists()
        # The note that landed despite the timeout is adopted on retry.
        res = export_chunk_ankiconnect(EP, 0, cfg)
        assert res["added"] == 1 and res["skipped"] == 1 and res["ankiweb_synced"] == 1
        assert len(LedgerDB(cfg.db_path).get_synced_card_ids(EP)) == 2
    res = CliRunner().invoke(cli.app, ["export", "-e", EP])
    assert res.exit_code == 0, res.output
    assert apkg.exists()
