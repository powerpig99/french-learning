"""Per-episode export and media settings, stored in curation/episode_settings.json."""

from __future__ import annotations

import json
import sqlite3
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel

from fr_media.backup import DataSafetyError, atomic_write_text
from fr_media.config import CardMode, PipelineConfig, SlowTtsMode
from fr_media.db import LedgerDB

SETTINGS_FILENAME = "episode_settings.json"


class EpisodeSettings(BaseModel):
    schema_version: str = "1.0"
    deck: str | None = None
    card_mode: CardMode | None = None
    slow_tts_mode: SlowTtsMode | None = None
    exported_card_mode: CardMode | None = None


@dataclass
class ResolvedSettings:
    deck: str
    card_mode: CardMode
    slow_tts_mode: str | None


def settings_path(ep_dir: Path) -> Path:
    return ep_dir / "curation" / SETTINGS_FILENAME


def load_settings(ep_dir: Path) -> EpisodeSettings:
    path = settings_path(ep_dir)
    if not path.exists():
        return EpisodeSettings()
    return EpisodeSettings.model_validate_json(path.read_text(encoding="utf-8"))


def save_settings(ep_dir: Path, settings: EpisodeSettings) -> None:
    text = settings.model_dump_json(indent=2)
    path = settings_path(ep_dir)
    if path.exists() and path.read_text(encoding="utf-8") == text:
        return
    atomic_write_text(path, text)


def inspect_apkg(path: Path, cfg: PipelineConfig) -> tuple[CardMode, str | None] | None:
    """Return (card_mode, deck) recorded inside a genanki .apkg, or None if unreadable."""
    if not path.is_file():
        return None
    try:
        with zipfile.ZipFile(path) as zf, tempfile.TemporaryDirectory(prefix="fr_apkg_") as tmp:
            db_file = zf.extract("collection.anki2", tmp)
            conn = sqlite3.connect(db_file)
            try:
                models_raw, decks_raw = conn.execute("SELECT models, decks FROM col").fetchone()
            finally:
                conn.close()
        models = json.loads(models_raw)
        decks = json.loads(decks_raw)
    except (OSError, KeyError, TypeError, ValueError, zipfile.BadZipFile, sqlite3.Error):
        return None

    mode: CardMode | None = None
    for mid, model in models.items():
        fields = {f.get("name") for f in model.get("flds", [])}
        if str(mid) == str(cfg.anki.genanki_model_id_3mode) or model.get("name") == cfg.anki.note_type_3mode:
            mode = "3mode"
        elif str(mid) == str(cfg.anki.genanki_model_id) or model.get("name") == cfg.anki.note_type:
            mode = "1mode"
        elif "CardID" in fields:
            mode = "3mode" if "SentencePlain" in fields else "1mode"
    if mode is None:
        return None
    deck = next((d.get("name") for did, d in decks.items() if str(did) != "1"), None)
    return mode, deck


def _latest_apkg_info(ep_dir: Path, cfg: PipelineConfig) -> tuple[CardMode, str | None] | None:
    out_dir = ep_dir / "output"
    if not out_dir.is_dir():
        return None
    for apkg in sorted(out_dir.glob("*.apkg"), key=lambda p: p.stat().st_mtime, reverse=True):
        info = inspect_apkg(apkg, cfg)
        if info:
            return info
    return None


def _infer_slow_mode(ep_dir: Path) -> SlowTtsMode | None:
    for path in sorted((ep_dir / "curation").glob("approved_cards_*.json")):
        try:
            cards = json.loads(path.read_text(encoding="utf-8")).get("cards", [])
        except (OSError, ValueError):
            continue
        if any(c.get("slow_audio_file") and not c.get("has_spoken_reduction") for c in cards):
            return "all"
    return None


def infer_settings(episode_id: str, cfg: PipelineConfig) -> EpisodeSettings:
    """Merge stored settings with values inferred from presets and earlier exports."""
    ep_dir = cfg.episode_dir(episode_id)
    s = load_settings(ep_dir)
    if s.deck and s.card_mode and s.slow_tts_mode and s.exported_card_mode:
        return s

    preset = next((p for p in cfg.episode_presets if episode_id.startswith(p.prefix)), None)
    apkg = _latest_apkg_info(ep_dir, cfg) if not (s.exported_card_mode and s.deck and s.card_mode) else None

    exported = s.exported_card_mode or (apkg[0] if apkg else None)
    if exported is None and cfg.db_path.exists() and LedgerDB(cfg.db_path).get_synced_card_ids(episode_id):
        exported = (preset.card_mode if preset and preset.card_mode else None) or s.card_mode or "1mode"

    return EpisodeSettings(
        deck=s.deck or (apkg[1] if apkg else None) or (preset.deck if preset else None),
        card_mode=s.card_mode or exported or (preset.card_mode if preset else None),
        slow_tts_mode=s.slow_tts_mode
        or (preset.slow_tts_mode if preset and preset.slow_tts_mode else None)
        or _infer_slow_mode(ep_dir),
        exported_card_mode=exported,
    )


def mode_change_error(episode_id: str, previous: str, requested: str, where: str) -> DataSafetyError:
    return DataSafetyError(
        f"{episode_id} was already exported in '{previous}' mode ({where}); refusing to switch to "
        f"'{requested}'. Omit --card-mode to keep '{previous}', or pass --allow-mode-change to override."
    )


def resolve_settings(
    episode_id: str,
    cfg: PipelineConfig,
    *,
    deck: str | None = None,
    card_mode: CardMode | None = None,
    slow_tts_mode: str | None = None,
    allow_mode_change: bool = False,
    persist: bool = True,
) -> ResolvedSettings:
    """Resolve explicit > stored > inferred > default, and remember explicit choices."""
    ep_dir = cfg.episode_dir(episode_id)
    known = infer_settings(episode_id, cfg)
    chosen: CardMode = card_mode or known.card_mode or "1mode"
    if known.exported_card_mode and chosen != known.exported_card_mode and not allow_mode_change:
        raise mode_change_error(episode_id, known.exported_card_mode, chosen, "episode history")

    if persist and (deck or card_mode or slow_tts_mode):
        updated = known.model_copy()
        if deck:
            updated.deck = deck
        if card_mode and known.exported_card_mode in (None, card_mode):
            updated.card_mode = card_mode  # a forced switch is recorded only once exported
        if slow_tts_mode:
            updated.slow_tts_mode = slow_tts_mode  # type: ignore[assignment]
        save_settings(ep_dir, updated)

    return ResolvedSettings(
        deck=deck or known.deck or cfg.anki.deck_name,
        card_mode=chosen,
        slow_tts_mode=slow_tts_mode or known.slow_tts_mode,
    )


def record_export(episode_id: str, cfg: PipelineConfig, deck: str, card_mode: CardMode) -> None:
    known = infer_settings(episode_id, cfg)
    known.deck = deck
    known.card_mode = card_mode
    known.exported_card_mode = card_mode
    save_settings(cfg.episode_dir(episode_id), known)
