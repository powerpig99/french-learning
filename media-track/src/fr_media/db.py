"""SQLite ledger for known lemmas, episode run state, and synced Anki cards."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS known_lemmas (
    lemma TEXT NOT NULL,
    pos TEXT NOT NULL,
    status TEXT NOT NULL,
    source TEXT NOT NULL,
    anki_interval_days INTEGER DEFAULT 0,
    first_seen_ep TEXT,
    encounters INTEGER DEFAULT 1,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (lemma, pos)
);

CREATE TABLE IF NOT EXISTS episodes (
    episode_id TEXT PRIMARY KEY,
    title TEXT,
    source_video TEXT NOT NULL,
    source_srt TEXT,
    asr_backend TEXT,
    diarized INTEGER DEFAULT 0,
    chunk_count INTEGER DEFAULT 0,
    status TEXT NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS cards_log (
    card_id TEXT PRIMARY KEY,
    episode_id TEXT NOT NULL,
    chunk_idx INTEGER NOT NULL,
    target_lemma TEXT NOT NULL,
    target_pos TEXT NOT NULL,
    anki_note_id INTEGER,
    status TEXT NOT NULL,
    FOREIGN KEY (episode_id) REFERENCES episodes(episode_id)
);

CREATE TABLE IF NOT EXISTS sync_state (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_known_lemmas_status ON known_lemmas(status);
CREATE INDEX IF NOT EXISTS idx_cards_log_ep ON cards_log(episode_id, chunk_idx);
"""


# A card that ever reached Anki stays protected, even if an older version
# overwrote its status with 'approved' or 'rejected'.
PROTECTED_CARD_SQL = "(status = 'synced' OR anki_note_id IS NOT NULL)"


class LedgerDB:
    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_schema()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA busy_timeout = 30000;")
        conn.execute("PRAGMA foreign_keys = ON;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(SCHEMA_SQL)

    def upsert_lemma(
        self,
        lemma: str,
        pos: str,
        status: str,
        source: str,
        anki_interval_days: int = 0,
        first_seen_ep: str | None = None,
        increment_encounters: bool = False,
    ) -> None:
        clean_lemma = lemma.strip().lower()
        clean_pos = pos.strip().upper()
        if not clean_lemma or not clean_pos:
            return
        with self.connect() as conn:
            existing = conn.execute(
                "SELECT status, anki_interval_days, encounters, first_seen_ep FROM known_lemmas "
                "WHERE lemma = ? AND pos = ?",
                (clean_lemma, clean_pos),
            ).fetchone()
            if existing is None:
                conn.execute(
                    """
                    INSERT INTO known_lemmas
                        (lemma, pos, status, source, anki_interval_days, first_seen_ep, encounters)
                    VALUES (?, ?, ?, ?, ?, ?, 1)
                    """,
                    (clean_lemma, clean_pos, status, source, anki_interval_days, first_seen_ep),
                )
            else:
                # Never downgrade 'known' or 'ignored' back to 'learning'
                new_status = existing["status"]
                if existing["status"] == "learning" and status in ("known", "ignored"):
                    new_status = status
                elif status in ("known", "ignored"):
                    new_status = status
                new_interval = max(int(existing["anki_interval_days"] or 0), int(anki_interval_days))
                new_enc = int(existing["encounters"] or 1) + (1 if increment_encounters else 0)
                conn.execute(
                    """
                    UPDATE known_lemmas
                    SET status = ?,
                        source = CASE WHEN ? != status THEN ? ELSE source END,
                        anki_interval_days = ?,
                        first_seen_ep = COALESCE(first_seen_ep, ?),
                        encounters = ?,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE lemma = ? AND pos = ?
                    """,
                    (
                        new_status,
                        new_status,
                        source,
                        new_interval,
                        first_seen_ep,
                        new_enc,
                        clean_lemma,
                        clean_pos,
                    ),
                )

    def bulk_upsert_lemmas(
        self,
        entries: list[tuple[str, str]],
        status: str,
        source: str,
        anki_interval_days: int = 0,
    ) -> int:
        count = 0
        with self.connect() as conn:
            for lemma, pos in entries:
                clean_lemma = lemma.strip().lower()
                clean_pos = pos.strip().upper()
                if not clean_lemma or not clean_pos:
                    continue
                existing = conn.execute(
                    "SELECT status, anki_interval_days FROM known_lemmas WHERE lemma = ? AND pos = ?",
                    (clean_lemma, clean_pos),
                ).fetchone()
                if existing is None:
                    conn.execute(
                        """
                        INSERT INTO known_lemmas (lemma, pos, status, source, anki_interval_days)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (clean_lemma, clean_pos, status, source, anki_interval_days),
                    )
                    count += 1
                else:
                    new_status = existing["status"]
                    if existing["status"] == "learning" and status in ("known", "ignored"):
                        new_status = status
                    elif status in ("known", "ignored"):
                        new_status = status
                    new_interval = max(int(existing["anki_interval_days"] or 0), int(anki_interval_days))
                    if new_status != existing["status"] or new_interval != existing["anki_interval_days"]:
                        conn.execute(
                            """
                            UPDATE known_lemmas
                            SET status = ?, source = ?, anki_interval_days = ?, updated_at = CURRENT_TIMESTAMP
                            WHERE lemma = ? AND pos = ?
                            """,
                            (new_status, source, new_interval, clean_lemma, clean_pos),
                        )
                        if new_status == "known" and existing["status"] != "known":
                            count += 1
        return count

    def get_known_set(self, include_learning: bool = False) -> set[tuple[str, str]]:
        statuses = ("known", "ignored", "learning") if include_learning else ("known", "ignored")
        placeholders = ",".join("?" for _ in statuses)
        with self.connect() as conn:
            rows = conn.execute(
                f"SELECT lemma, pos FROM known_lemmas WHERE status IN ({placeholders})",
                statuses,
            ).fetchall()
        return {(row["lemma"], row["pos"]) for row in rows}

    def get_known_lemma_strings(self, include_learning: bool = False) -> set[str]:
        statuses = ("known", "ignored", "learning") if include_learning else ("known", "ignored")
        placeholders = ",".join("?" for _ in statuses)
        with self.connect() as conn:
            rows = conn.execute(
                f"SELECT DISTINCT lemma FROM known_lemmas WHERE status IN ({placeholders})",
                statuses,
            ).fetchall()
        return {row["lemma"] for row in rows}

    def lemma_stats(self) -> dict[str, int]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT status, COUNT(*) AS cnt FROM known_lemmas GROUP BY status"
            ).fetchall()
        out = {"known": 0, "learning": 0, "ignored": 0}
        for r in rows:
            out[r["status"]] = int(r["cnt"])
        out["total"] = sum(out.values())
        return out

    def upsert_episode(
        self,
        episode_id: str,
        source_video: str,
        source_srt: str | None = None,
        asr_backend: str | None = None,
        diarized: bool = False,
        chunk_count: int = 0,
        status: str = "ingested",
        title: str | None = None,
    ) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO episodes
                    (episode_id, title, source_video, source_srt, asr_backend, diarized, chunk_count, status)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(episode_id) DO UPDATE SET
                    title = COALESCE(excluded.title, episodes.title),
                    source_video = excluded.source_video,
                    source_srt = COALESCE(excluded.source_srt, episodes.source_srt),
                    asr_backend = COALESCE(excluded.asr_backend, episodes.asr_backend),
                    diarized = excluded.diarized,
                    chunk_count = CASE WHEN excluded.chunk_count > 0 THEN excluded.chunk_count ELSE episodes.chunk_count END,
                    status = excluded.status
                """,
                (
                    episode_id,
                    title or episode_id,
                    source_video,
                    source_srt,
                    asr_backend,
                    1 if diarized else 0,
                    chunk_count,
                    status,
                ),
            )

    def update_episode_status(self, episode_id: str, status: str) -> None:
        with self.connect() as conn:
            conn.execute(
                "UPDATE episodes SET status = ? WHERE episode_id = ?",
                (status, episode_id),
            )

    def log_card(
        self,
        card_id: str,
        episode_id: str,
        chunk_idx: int,
        target_lemma: str,
        target_pos: str,
        status: str,
        anki_note_id: int | None = None,
    ) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO episodes (episode_id, title, source_video, status)
                VALUES (?, ?, '', 'active')
                """,
                (episode_id, episode_id),
            )
            conn.execute(
                """
                INSERT INTO cards_log
                    (card_id, episode_id, chunk_idx, target_lemma, target_pos, anki_note_id, status)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(card_id) DO UPDATE SET
                    status = CASE
                        WHEN cards_log.status = 'synced'
                          OR cards_log.anki_note_id IS NOT NULL
                          OR excluded.anki_note_id IS NOT NULL
                        THEN 'synced'
                        ELSE excluded.status
                    END,
                    anki_note_id = COALESCE(excluded.anki_note_id, cards_log.anki_note_id)
                """,
                (
                    card_id,
                    episode_id,
                    chunk_idx,
                    target_lemma.strip().lower(),
                    target_pos.strip().upper(),
                    anki_note_id,
                    status,
                ),
            )

    def cleanup_rejected_curated_lemmas(
        self,
        episode_id: str,
        approved_keys: set[tuple[str, str]],
        chunk_idx: int | None = None,
    ) -> int:
        """
        Remove un-synced 'curated_approved' learning lemmas for `episode_id` dropped on re-curation.
        With `chunk_idx`, only lemmas logged for that chunk are eligible, and lemmas still
        approved in another chunk or episode are kept.
        """
        clean_approved = {(lem.strip().lower(), pos.strip().upper()) for lem, pos in approved_keys}
        removed = 0
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT k.lemma, k.pos
                FROM known_lemmas k
                WHERE k.status = 'learning'
                  AND k.source = 'curated_approved'
                  AND k.first_seen_ep = ?
                  AND NOT EXISTS (
                      SELECT 1 FROM cards_log c
                      WHERE c.target_lemma = k.lemma
                        AND c.target_pos = k.pos
                        AND (c.status = 'synced' OR c.anki_note_id IS NOT NULL)
                  )
                """,
                (episode_id,),
            ).fetchall()
            in_scope: set[tuple[str, str]] | None = None
            if chunk_idx:
                in_scope = {
                    (r["target_lemma"], r["target_pos"])
                    for r in conn.execute(
                        "SELECT target_lemma, target_pos FROM cards_log WHERE episode_id = ? AND chunk_idx = ?",
                        (episode_id, chunk_idx),
                    )
                }
                clean_approved |= {
                    (r["target_lemma"], r["target_pos"])
                    for r in conn.execute(
                        "SELECT target_lemma, target_pos FROM cards_log "
                        "WHERE status = 'approved' AND NOT (episode_id = ? AND chunk_idx = ?)",
                        (episode_id, chunk_idx),
                    )
                }
            for r in rows:
                key = (r["lemma"], r["pos"])
                if in_scope is not None and key not in in_scope:
                    continue
                if key not in clean_approved:
                    conn.execute(
                        "DELETE FROM known_lemmas WHERE lemma = ? AND pos = ?",
                        key,
                    )
                    removed += 1
        return removed

    def get_synced_card_ids(self, episode_id: str | None = None) -> set[str]:
        with self.connect() as conn:
            if episode_id:
                rows = conn.execute(
                    f"SELECT card_id FROM cards_log WHERE {PROTECTED_CARD_SQL} AND episode_id = ?",
                    (episode_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    f"SELECT card_id FROM cards_log WHERE {PROTECTED_CARD_SQL}"
                ).fetchall()
        return {r["card_id"] for r in rows}

    def is_ankiweb_sync_pending(self) -> bool:
        with self.connect() as conn:
            row = conn.execute("SELECT value FROM sync_state WHERE key = 'ankiweb_pending'").fetchone()
        return row is not None

    def set_ankiweb_sync_pending(self, pending: bool) -> None:
        with self.connect() as conn:
            if pending:
                conn.execute(
                    "INSERT OR REPLACE INTO sync_state (key, value) VALUES ('ankiweb_pending', '1')"
                )
            else:
                conn.execute("DELETE FROM sync_state WHERE key = 'ankiweb_pending'")

    def get_synced_note_ids(self, episode_id: str) -> dict[str, int]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT card_id, anki_note_id FROM cards_log WHERE episode_id = ? AND anki_note_id IS NOT NULL",
                (episode_id,),
            ).fetchall()
        return {r["card_id"]: int(r["anki_note_id"]) for r in rows}
