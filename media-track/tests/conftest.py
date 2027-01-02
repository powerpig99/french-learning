"""Keep the test suite away from a live Anki Desktop and from user backup settings."""

from __future__ import annotations

import subprocess

import httpx
import pytest


@pytest.fixture(autouse=True)
def _isolate_from_live_anki(monkeypatch: pytest.MonkeyPatch):
    def _refuse(url, *args, **kwargs):
        raise httpx.ConnectError(f"live AnkiConnect is disabled in tests ({url})")

    real_run = subprocess.run

    def _guarded_run(cmd, *args, **kwargs):
        if isinstance(cmd, (list, tuple)) and cmd and cmd[0] == "open" and "Anki" in cmd:
            raise AssertionError("tests must not launch Anki; set cfg.anki.auto_launch_anki = False")
        return real_run(cmd, *args, **kwargs)

    monkeypatch.setattr(httpx, "post", _refuse)
    monkeypatch.setattr(subprocess, "run", _guarded_run)
    monkeypatch.delenv("FR_PIPE_BACKUP_DIR", raising=False)
