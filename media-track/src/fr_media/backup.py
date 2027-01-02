"""File-level safety copies and zip archives of the ledger and per-episode curation data."""

from __future__ import annotations

import hashlib
import os
import shutil
import sqlite3
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

from dotenv import dotenv_values
from rich.console import Console

from fr_media.config import PipelineConfig

console = Console()

BACKUP_DIR_ENV = "FR_PIPE_BACKUP_DIR"
_WORK_SUFFIXES = {".json", ".srt", ".vtt"}


class DataSafetyError(RuntimeError):
    """Raised when an operation would discard or contradict existing curated data."""


def _stamp() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S-%f")


def atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def backup_file(path: Path, new_text: str | None = None) -> Path | None:
    """Copy `path` into a sibling `backups/` folder unless it is absent or would not change."""
    if not path.is_file():
        return None
    if new_text is not None and path.read_bytes() == new_text.encode("utf-8"):
        return None
    dest_dir = path.parent / "backups"
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"{path.stem}.{_stamp()}{path.suffix}"
    shutil.copy2(path, dest)
    return dest


def safe_write_text(path: Path, text: str) -> None:
    """Back up the previous version of `path`, then replace it atomically."""
    backup_file(path, text)
    atomic_write_text(path, text)


def configured_backup_dir(cfg: PipelineConfig) -> Path | None:
    """Return the owner-chosen destination (env, then .env, then config), or None."""
    raw = os.environ.get(BACKUP_DIR_ENV, "").strip()
    if not raw:
        env_file = cfg.root_dir / ".env"
        if env_file.is_file():
            raw = (dotenv_values(env_file).get(BACKUP_DIR_ENV) or "").strip()
    raw = raw or (cfg.backup.dir or "").strip()
    if not raw:
        return None
    dest = Path(os.path.expandvars(raw)).expanduser()
    return dest if dest.is_absolute() else cfg.root_dir / dest


def local_backup_dir(cfg: PipelineConfig) -> Path:
    return cfg.data_dir / "backups"


def _episode_files(ep_dir: Path) -> list[tuple[Path, str]]:
    out: list[tuple[Path, str]] = []
    for sub in ("curation", "work"):
        base = ep_dir / sub
        if not base.is_dir():
            continue
        for p in sorted(base.rglob("*")):
            if not p.is_file() or p.is_symlink() or p.name.startswith("."):
                continue
            if sub == "work" and p.suffix.lower() not in _WORK_SUFFIXES:
                continue
            out.append((p, f"episodes/{ep_dir.name}/{p.relative_to(ep_dir).as_posix()}"))
    return out


def _copy_ledger(src: Path, dest: Path) -> None:
    source = sqlite3.connect(src, timeout=30.0)
    target = sqlite3.connect(dest)
    try:
        source.backup(target)
        target.execute("PRAGMA journal_mode = DELETE;")
    finally:
        target.close()
        source.close()


def _write_archive(
    cfg: PipelineConfig,
    ep_dirs: list[Path],
    dest_dir: Path,
    prefix: str,
    keep: int,
    *,
    skip_unchanged: bool = False,
) -> Path | None:
    files = [item for ep in ep_dirs for item in _episode_files(ep)]
    with tempfile.TemporaryDirectory(prefix="fr_backup_") as tmp:
        if cfg.db_path.is_file():
            ledger = Path(tmp) / cfg.db_path.name
            _copy_ledger(cfg.db_path, ledger)
            files.insert(0, (ledger, f"data/{cfg.db_path.name}"))
        if not files:
            raise FileNotFoundError("Nothing to back up: no ledger or episode data found.")

        digest = hashlib.sha256()
        for path, arc in files:
            digest.update(arc.encode("utf-8") + b"\0" + path.read_bytes() + b"\0")
        fingerprint = digest.hexdigest().encode("ascii")

        dest_dir.mkdir(parents=True, exist_ok=True)
        existing = sorted(dest_dir.glob(f"{prefix}*.zip"))
        if skip_unchanged and existing:
            try:
                with zipfile.ZipFile(existing[-1]) as zf:
                    if zf.comment == fingerprint:
                        return None
            except zipfile.BadZipFile:
                pass

        final = dest_dir / f"{prefix}{_stamp()}.zip"
        partial = dest_dir / f".{final.name}.partial"
        try:
            with zipfile.ZipFile(partial, "w", zipfile.ZIP_DEFLATED) as zf:
                zf.comment = fingerprint
                for path, arc in files:
                    zf.write(path, arc)
            with zipfile.ZipFile(partial) as zf:
                bad = zf.testzip()
                if bad:
                    raise OSError(f"Backup verification failed on {bad}")
            os.replace(partial, final)
        except BaseException:
            partial.unlink(missing_ok=True)
            raise

    archives = sorted(dest_dir.glob(f"{prefix}*.zip"))
    for old in archives[: max(0, len(archives) - keep)]:
        old.unlink()
    return final


def create_backup(cfg: PipelineConfig, dest: Path | None = None, keep: int | None = None) -> Path:
    """Archive the ledger plus every episode's curation/ and work/ text data."""
    dest_dir = dest.expanduser() if dest else (configured_backup_dir(cfg) or local_backup_dir(cfg))
    ep_dirs = sorted(p for p in cfg.episodes_dir.iterdir() if p.is_dir()) if cfg.episodes_dir.is_dir() else []
    archive = _write_archive(cfg, ep_dirs, dest_dir, "fr-media-backup-", keep or cfg.backup.keep)
    assert archive is not None
    return archive


def auto_snapshot(cfg: PipelineConfig, episode_id: str) -> Path | None:
    """Take a local snapshot of the ledger and one episode. Never fails the calling stage."""
    if not cfg.backup.auto_snapshot:
        return None
    try:
        return _write_archive(
            cfg,
            [cfg.episode_dir(episode_id)],
            local_backup_dir(cfg) / "auto" / episode_id,
            "snapshot-",
            cfg.backup.auto_keep,
            skip_unchanged=True,
        )
    except Exception as exc:  # noqa: BLE001
        console.print(f"[yellow]Automatic snapshot for {episode_id} failed: {exc}[/yellow]")
        return None
