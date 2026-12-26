"""Stage 6: AnkiConnect two-way sync (MediaImmersion + French Tutoring) and genanki .apkg export."""

from __future__ import annotations

import base64
import html
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import genanki
import httpx
from rich.console import Console

from fr_media.config import PipelineConfig
from fr_media.db import LedgerDB
from fr_media.models import ApprovedCard, ApprovedCardsDocument
from fr_media.pos_map import FrenchLemmatizer, LexiqueIndex
from fr_media.stage4_guide import scope_suffix

console = Console()

CARD_TEMPLATE_NAME = "Listening-First Recognition"

NOTE_FIELDS = [
    "CardID",
    "TargetLemma",
    "TargetPOS",
    "Audio",
    "Screenshot",
    "SourceMeta",
    "SentenceVerbatim",
    "SentenceStandard",
    "SentenceTranslation",
    "TargetWord",
    "Gloss",
    "PhoneticNote",
    "SlowAudio",
]

HTML_STRIP_RE = re.compile(r"<[^>]+>")


class AnkiConnectError(RuntimeError):
    pass


class AnkiConnectClient:
    def __init__(self, url: str = "http://127.0.0.1:8765", timeout: float = 15.0):
        self.url = url
        self.timeout = timeout

    def invoke(self, action: str, *, _timeout: float | None = None, **params: Any) -> Any:
        payload = {"action": action, "version": 6, "params": params}
        try:
            resp = httpx.post(self.url, json=payload, timeout=_timeout or self.timeout)
            resp.raise_for_status()
            body = resp.json()
        except Exception as exc:
            raise AnkiConnectError(
                f"Cannot reach AnkiConnect at {self.url} (is Anki Desktop open?): {exc}"
            ) from exc
        if body.get("error"):
            raise AnkiConnectError(f"AnkiConnect '{action}' error: {body['error']}")
        return body.get("result")

    def is_reachable(self) -> bool:
        try:
            ver = self.invoke("version")
            return bool(ver)
        except AnkiConnectError:
            return False


def ensure_anki_reachable(client: AnkiConnectClient, cfg: PipelineConfig) -> bool:
    """Return True if AnkiConnect responds, auto-launching Anki Desktop quietly on macOS if configured."""
    if client.is_reachable():
        return True
    if not cfg.anki.auto_launch_anki:
        return False
    if sys.platform != "darwin" or not Path("/Applications/Anki.app").exists():
        return False

    console.print("[cyan]Anki Desktop is closed — launching Anki in the background...[/cyan]")
    subprocess.run(["open", "-g", "-a", "Anki"], check=False, capture_output=True)
    deadline = time.monotonic() + max(1, cfg.anki.auto_launch_wait_sec)
    while time.monotonic() < deadline:
        time.sleep(0.5)
        if client.is_reachable():
            return True
    return False


def _load_anki_templates(cfg: PipelineConfig) -> tuple[str, str, str]:
    tpl_dir = cfg.templates_dir / "anki"
    front = (tpl_dir / "front.html").read_text(encoding="utf-8")
    back = (tpl_dir / "back.html").read_text(encoding="utf-8")
    css = (tpl_dir / "style.css").read_text(encoding="utf-8")
    return front, back, css


def _build_note_fields(card: ApprovedCard) -> dict[str, str]:
    show_std = (
        card.sentence_standard.strip()
        if (
            card.sentence_standard
            and card.sentence_standard.strip() != card.sentence_verbatim.strip()
        )
        else ""
    )
    audio_tag = f"[sound:{card.audio_file}]" if card.audio_file else ""
    slow_tag = f"[sound:{card.slow_audio_file}]" if card.slow_audio_file else ""
    shot_tag = f'<img src="{card.screenshot_file}" />' if card.screenshot_file else ""
    verbatim_html = card.sentence_verbatim_html or html.escape(card.sentence_verbatim)
    return {
        "CardID": card.card_id,
        "TargetLemma": card.target_lemma,
        "TargetPOS": card.target_pos,
        "Audio": audio_tag,
        "Screenshot": shot_tag,
        "SourceMeta": html.escape(card.source_meta),
        "SentenceVerbatim": verbatim_html,
        "SentenceStandard": html.escape(show_std) if show_std else "",
        "SentenceTranslation": html.escape(card.sentence_translation.strip()) if card.sentence_translation else "",
        "TargetWord": html.escape(card.target_display or f"{card.target_lemma} ({card.target_pos})"),
        "Gloss": html.escape(card.gloss),
        "PhoneticNote": html.escape(card.phonetic_note),
        "SlowAudio": slow_tag,
    }


def ensure_anki_model_and_deck(client: AnkiConnectClient, cfg: PipelineConfig) -> None:
    """Create deck/model if missing, or non-destructively upgrade existing model with new fields & templates."""
    client.invoke("createDeck", deck=cfg.anki.deck_name)
    models = set(client.invoke("modelNames") or [])
    front, back, css = _load_anki_templates(cfg)
    if cfg.anki.note_type not in models:
        client.invoke(
            "createModel",
            modelName=cfg.anki.note_type,
            inOrderFields=NOTE_FIELDS,
            css=css,
            cardTemplates=[
                {
                    "Name": CARD_TEMPLATE_NAME,
                    "Front": front,
                    "Back": back,
                }
            ],
        )
        return

    # Existing note type: add any missing fields (e.g., SentenceTranslation) and refresh template/CSS
    existing_fields = list(client.invoke("modelFieldNames", modelName=cfg.anki.note_type) or [])
    for idx, fname in enumerate(NOTE_FIELDS):
        if fname not in existing_fields:
            client.invoke(
                "modelFieldAdd",
                modelName=cfg.anki.note_type,
                fieldName=fname,
                index=min(idx, len(existing_fields)),
            )
            existing_fields.append(fname)

    client.invoke(
        "updateModelTemplates",
        model={
            "name": cfg.anki.note_type,
            "templates": {
                CARD_TEMPLATE_NAME: {
                    "Front": front,
                    "Back": back,
                }
            },
        },
    )
    client.invoke(
        "updateModelStyling",
        model={"name": cfg.anki.note_type, "css": css},
    )


def _batched_anki_info(
    client: AnkiConnectClient, action: str, key: str, ids: list[int], batch_size: int = 500
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for i in range(0, len(ids), batch_size):
        chunk = ids[i : i + batch_size]
        res = client.invoke(action, _timeout=60.0, **{key: chunk}) or []
        out.extend(res)
    return out


def sync_known_from_anki(cfg: PipelineConfig) -> dict[str, int]:
    """
    Two-way closed loop: harvest mature cards (interval >= mature_interval_days) from
    BOTH French::MediaImmersion AND French Tutoring::* decks into known_lemmas.sqlite.
    """
    client = AnkiConnectClient(cfg.anki.ankiconnect_url)
    if not ensure_anki_reachable(client, cfg):
        raise AnkiConnectError(
            f"AnkiConnect is not reachable at {cfg.anki.ankiconnect_url}. Open Anki Desktop first."
        )

    db = LedgerDB(cfg.db_path)
    ivl_min = cfg.anki.mature_interval_days
    media_promoted = 0
    tutoring_promoted = 0

    # 1. Harvest from French::MediaImmersion (direct TargetLemma + TargetPOS fields)
    media_query = f'deck:"{cfg.anki.deck_name}" prop:ivl>={ivl_min}'
    media_card_ids = client.invoke("findCards", query=media_query) or []
    if media_card_ids:
        cards_info = _batched_anki_info(client, "cardsInfo", "cards", media_card_ids)
        note_ivl: dict[int, int] = {}
        for ci in cards_info:
            nid = int(ci["note"])
            note_ivl[nid] = max(note_ivl.get(nid, 0), int(ci.get("interval", 0)))
        notes_info = _batched_anki_info(client, "notesInfo", "notes", list(note_ivl.keys()))
        for ni in notes_info:
            fields = ni.get("fields") or {}
            lem = (fields.get("TargetLemma", {}).get("value") or "").strip().lower()
            pos = (fields.get("TargetPOS", {}).get("value") or "NOUN").strip().upper()
            if lem:
                db.upsert_lemma(
                    lem,
                    pos,
                    status="known",
                    source="media_anki",
                    anki_interval_days=note_ivl.get(int(ni["noteId"]), ivl_min),
                )
                media_promoted += 1

    # 2. Harvest from French Tutoring::* (lemmatize mature French sentences via fr_dep_news_trf)
    tut_query = f"{cfg.anki.tutoring_deck_query} prop:ivl>={ivl_min}"
    tut_card_ids = client.invoke("findCards", query=tut_query) or []
    if tut_card_ids:
        cards_info = _batched_anki_info(client, "cardsInfo", "cards", tut_card_ids)
        note_ivl = {}
        for ci in cards_info:
            nid = int(ci["note"])
            note_ivl[nid] = max(note_ivl.get(nid, 0), int(ci.get("interval", 0)))
        notes_info = _batched_anki_info(client, "notesInfo", "notes", list(note_ivl.keys()))
        sentences: list[tuple[str, int]] = []
        for ni in notes_info:
            fields = ni.get("fields") or {}
            raw_fr = (fields.get("French", {}).get("value") or "").strip()
            clean_fr = html.unescape(HTML_STRIP_RE.sub(" ", raw_fr)).strip()
            clean_fr = re.sub(r"\[sound:[^\]]+\]", "", clean_fr).strip()
            if clean_fr:
                sentences.append((clean_fr, note_ivl.get(int(ni["noteId"]), ivl_min)))
        if sentences:
            lexique = LexiqueIndex(cfg.data_dir / "lexique383.tsv")
            lemmatizer = FrenchLemmatizer(cfg.nlp.spacy_model, lexique=lexique)
            tok_lists = lemmatizer.lemmatize_batch([s for s, _ in sentences])
            entries: list[tuple[str, str]] = []
            max_ivl = max(ivl for _, ivl in sentences)
            for toks in tok_lists:
                for t in toks:
                    entries.append((t.lemma, t.pos))
            tutoring_promoted = db.bulk_upsert_lemmas(
                entries, status="known", source="tutoring_class", anki_interval_days=max_ivl
            )

    stats = db.lemma_stats()
    return {
        "media_promoted": media_promoted,
        "tutoring_promoted": tutoring_promoted,
        "total_known": stats["known"],
        "total_learning": stats["learning"],
    }


def export_chunk_ankiconnect(episode_id: str, chunk_idx: int, cfg: PipelineConfig) -> dict[str, int]:
    """
    Idempotently upload media, push approved cards (chunk_idx=0 for whole episode) to AnkiConnect,
    backfill missing SentenceTranslation on already-synced notes, and trigger AnkiWeb sync.
    """
    ep_dir = cfg.episode_dir(episode_id)
    media_dir = ep_dir / "output" / "media"
    suf = scope_suffix(chunk_idx)
    approved_path = ep_dir / "curation" / f"approved_cards_{suf}.json"
    approved_doc = ApprovedCardsDocument.model_validate_json(approved_path.read_text(encoding="utf-8"))

    client = AnkiConnectClient(cfg.anki.ankiconnect_url)
    if not ensure_anki_reachable(client, cfg):
        raise AnkiConnectError(
            f"AnkiConnect is not reachable at {cfg.anki.ankiconnect_url} (is Anki Desktop open?)."
        )
    ensure_anki_model_and_deck(client, cfg)
    db = LedgerDB(cfg.db_path)

    # Check both local SQLite and live Anki deck for already-present CardIDs
    existing_ids = db.get_synced_card_ids(episode_id)
    live_notes_by_cid: dict[str, tuple[int, str]] = {}
    live_note_ids = client.invoke("findNotes", query=f'deck:"{cfg.anki.deck_name}"') or []
    if live_note_ids:
        for ni in _batched_anki_info(client, "notesInfo", "notes", live_note_ids):
            fields = ni.get("fields") or {}
            cid = (fields.get("CardID", {}).get("value") or "").strip()
            if cid:
                existing_ids.add(cid)
                existing_tr = (fields.get("SentenceTranslation", {}).get("value") or "").strip()
                live_notes_by_cid[cid] = (int(ni["noteId"]), existing_tr)

    # Backfill full English SentenceTranslation on already-existing notes without touching scheduling
    updated = 0
    for card in approved_doc.cards:
        if card.card_id in live_notes_by_cid and card.sentence_translation.strip():
            nid, live_tr = live_notes_by_cid[card.card_id]
            desired_tr = html.escape(card.sentence_translation.strip())
            if not live_tr or live_tr != desired_tr:
                client.invoke(
                    "updateNoteFields",
                    note={"id": nid, "fields": {"SentenceTranslation": desired_tr}},
                )
                updated += 1

    to_add: list[ApprovedCard] = [c for c in approved_doc.cards if c.card_id not in existing_ids]
    skipped = len(approved_doc.cards) - len(to_add)

    added = 0
    if to_add:
        uploaded_media: set[str] = set()
        for card in to_add:
            for fname in (card.audio_file, card.slow_audio_file, card.screenshot_file):
                if not fname or fname in uploaded_media:
                    continue
                fpath = media_dir / fname
                if fpath.exists():
                    b64 = base64.b64encode(fpath.read_bytes()).decode("ascii")
                    client.invoke("storeMediaFile", filename=fname, data=b64)
                    uploaded_media.add(fname)

        notes_payload = []
        for card in to_add:
            tags = [
                "FrenchMedia",
                f"Episode::{episode_id}",
                f"Chunk::{card.chunk_idx:02d}",
            ]
            if card.has_spoken_reduction:
                tags.append("SpokenReduction")
            if card.is_mwe:
                tags.append("MWE")
            notes_payload.append(
                {
                    "deckName": cfg.anki.deck_name,
                    "modelName": cfg.anki.note_type,
                    "fields": _build_note_fields(card),
                    "options": {"allowDuplicate": False},
                    "tags": tags,
                }
            )

        note_ids = client.invoke("addNotes", notes=notes_payload) or []
        for card, nid in zip(to_add, note_ids):
            if nid is not None:
                added += 1
                db.log_card(
                    card.card_id, episode_id, card.chunk_idx, card.target_lemma, card.target_pos, "synced", int(nid)
                )
                db.upsert_lemma(
                    card.target_lemma,
                    card.target_pos,
                    status="learning",
                    source="media_anki",
                    first_seen_ep=episode_id,
                )

    if added > 0 or updated > 0:
        db.update_episode_status(episode_id, "exported")

    synced_ankiweb = False
    if (added > 0 or updated > 0) and cfg.anki.auto_sync_ankiweb:
        try:
            client.invoke("sync", _timeout=180.0)
            synced_ankiweb = True
        except AnkiConnectError as exc:
            console.print(f"[yellow]Cards synced locally, but AnkiWeb sync skipped ({exc}).[/yellow]")
    return {
        "added": added,
        "updated": updated,
        "skipped": skipped,
        "ankiweb_synced": int(synced_ankiweb),
    }


def export_chunk_apkg(episode_id: str, chunk_idx: int, cfg: PipelineConfig) -> Path:
    """Export approved cards + embedded audio/WebP media to a portable .apkg via genanki."""
    ep_dir = cfg.episode_dir(episode_id)
    output_dir = ep_dir / "output"
    media_dir = output_dir / "media"
    suf = scope_suffix(chunk_idx)
    approved_path = ep_dir / "curation" / f"approved_cards_{suf}.json"
    approved_doc = ApprovedCardsDocument.model_validate_json(approved_path.read_text(encoding="utf-8"))

    front, back, css = _load_anki_templates(cfg)
    model = genanki.Model(
        cfg.anki.genanki_model_id,
        cfg.anki.note_type,
        fields=[{"name": name} for name in NOTE_FIELDS],
        templates=[
            {
                "name": CARD_TEMPLATE_NAME,
                "qfmt": front,
                "afmt": back,
            }
        ],
        css=css,
    )
    deck = genanki.Deck(cfg.anki.genanki_deck_id, cfg.anki.deck_name)

    media_files: list[str] = []
    seen_media: set[str] = set()
    for card in approved_doc.cards:
        fields_dict = _build_note_fields(card)
        tags = ["FrenchMedia", f"Episode::{episode_id}", f"Chunk::{card.chunk_idx:02d}"]
        if card.has_spoken_reduction:
            tags.append("SpokenReduction")
        if card.is_mwe:
            tags.append("MWE")

        note = genanki.Note(
            model=model,
            fields=[fields_dict[name] for name in NOTE_FIELDS],
            tags=tags,
            guid=genanki.guid_for(card.card_id),
        )
        deck.add_note(note)

        for fname in (card.audio_file, card.slow_audio_file, card.screenshot_file):
            if not fname or fname in seen_media:
                continue
            fpath = media_dir / fname
            if fpath.exists():
                media_files.append(str(fpath))
                seen_media.add(fname)

    apkg_path = output_dir / f"{episode_id}_{suf}.apkg"
    pkg = genanki.Package(deck)
    pkg.media_files = media_files
    pkg.write_to_file(str(apkg_path))
    return apkg_path
