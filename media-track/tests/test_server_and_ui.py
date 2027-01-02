"""Tests for the preview server, reader fixes, typing fairness and documentation."""

from __future__ import annotations

import http.client
import json
import re
import shutil
import socket
import subprocess
import threading
from pathlib import Path

import pytest

from fr_media.config import PipelineConfig
from fr_media.server import PreviewServer, host_allowed
from fr_media.stage6_anki import ANKI_3MODE_TEMPLATES, NOTE_FIELDS_3MODE

HARNESS = Path(__file__).with_name("js_harness.js")
needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")


@pytest.fixture
def server(tmp_path: Path):
    root = tmp_path / "repo"
    files = {
        "index.html": "hub", "README.md": "r", ".git/config": "g", "scripts/x.py": "s",
        "sessions/a/index.html": "class", "sessions/.env": "secret", "media-notes/c.js": "c",
        "assets/app.css": "css", "glossary/g.html": "g", "extra/e.html": "e",
        ".github/workflows/deploy.yml": "  run: |\n    cp -r glossary _site/\n    cp -r scripts _site/\n",
        "media-track/.env": "secret", "media-track/data/k.sqlite": "db",
        "media-track/episodes/ep/work/w.json": "{}", "media-track/episodes/ep/output/index.html": "wb",
        "media-track/episodes/ep/output/a.mp3": "0123456789", "media-track/episodes/ep/output/reader.js": "old",
    }
    for name, body in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(body)
    (root / "sessions" / "leak").symlink_to(root / "media-track" / "data" / "k.sqlite")
    assets = tmp_path / "tpl"
    assets.mkdir()
    (assets / "reader.js").write_text("new")
    srv = PreviewServer(root, 0, extra_dirs=["extra"], reader_assets=assets)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


def _get(srv, path, method="GET", **headers):
    conn = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=5)
    conn.request(method, path, headers=headers)
    r = conn.getresponse()
    out = (r.status, dict(r.getheaders()), r.read().decode())
    conn.close()
    return out


def test_server_allowlist(server):
    for ok in ("/", "/index.html", "/sessions/a/", "/media-notes/c.js?v=1", "/assets/app.css",
               "/glossary/g.html", "/extra/e.html", "/media-track/episodes/ep/output/index.html"):
        assert _get(server, ok)[0] == 200, ok
    for bad in ("/README.md", "/.git/config", "/scripts/x.py", "/sessions/.env", "/sessions/leak",
                "/sessions/../README.md", "/sessions/%2e%2e/README.md", "/media-track/.env",
                "/media-track/data/k.sqlite", "/media-track/episodes/ep/work/w.json", "/sessions/"):
        assert _get(server, bad)[0] == 404, bad
    assert _get(server, "/sessions/a")[1]["Location"] == "/sessions/a/"
    assert _get(server, "/media-track/episodes/ep/output/reader.js")[2] == "new"


def test_server_generates_search_index(server):
    url = "/sessions/assets/search-index.js"
    assert _get(server, url)[0] == 404
    shutil.copy(Path(__file__).resolve().parents[2] / "scripts" / "build_search_index.py", server.root / "scripts")
    wb = server.root / "sessions" / "class-01" / "workbook"
    wb.mkdir(parents=True)
    (wb / "data.js").write_text('window.D = {"cards": [{"french": "Salut", "english": "Hi"}]};')
    status, headers, body = _get(server, url)
    assert status == 200 and "Salut" in body and headers["Content-Type"].startswith("text/javascript")
    assert _get(server, url, method="HEAD")[2] == ""
    assert _get(server, url, Host="evil.example:1")[0] == 403


def test_server_ranges(server):
    url = "/media-track/episodes/ep/output/a.mp3"
    status, headers, body = _get(server, url)
    assert (status, body, headers["Accept-Ranges"], headers["Content-Type"]) == (200, "0123456789", "bytes", "audio/mpeg")
    status, headers, body = _get(server, url, Range="bytes=2-4")
    assert (status, body, headers["Content-Range"]) == (206, "234", "bytes 2-4/10")
    assert _get(server, url, Range="bytes=7-")[2] == "789"
    assert _get(server, url, Range="bytes=-3")[2] == "789"
    assert _get(server, url, Range="bytes=20-")[0] == 416
    status, headers, body = _get(server, url, method="HEAD")
    assert (status, headers["Content-Length"], body) == (200, "10", "")


def test_server_host_check_and_concurrency(server):
    port = server.server_address[1]
    assert _get(server, "/", Host=f"localhost:{port}")[0] == 200
    assert _get(server, "/", Host=f"evil.example:{port}")[0] == 403
    assert _get(server, "/", Host="127.0.0.1:1")[0] == 403
    assert not host_allowed(None, port)
    with socket.create_connection(("127.0.0.1", port)):  # an idle client must not block others
        assert _get(server, "/")[0] == 200


@needs_node
def test_reader_behaviour():
    js = PipelineConfig().templates_dir / "reader" / "reader.js"
    subprocess.run(["node", str(HARNESS), "reader", str(js)], check=True, capture_output=True, text=True)


@needs_node
def test_typing_ignores_punctuation(tmp_path):
    assert len(NOTE_FIELDS_3MODE) == 14
    script = re.findall(r"<script>(.*?)</script>", ANKI_3MODE_TEMPLATES[1]["Back"], re.S)[-1]
    f = tmp_path / "t.js"
    f.write_text(script, "utf-8")
    # Real Anki output for "Au revoir, monsieur, bonne journée!"
    real = ("<code id=typeans><span class=typeGood>Au revoir, monsieur</span><span class=typeBad>,</span>"
            "<span class=typeGood> </span><span class=typeBad>b</span><span class=typeGood>onne journée</span>"
            "<span class=typeMissed>-</span><span class=typeGood>!</span><br><span id=typearrow>&darr;</span><br>"
            "<span class=typeGood>Au revoir, monsieur</span><span class=typeGood> </span>"
            "<span class=typeMissed>! B</span><span class=typeGood>onne journée</span>"
            "<span class=typeMissed> </span><span class=typeGood>!</span></code>")
    good = [
        ["Au revoir, monsieur, bonne journée!", "Au revoir, monsieur ! Bonne journée !"],
        ["Tu viens? Oui!", "Tu viens ? Oui !"],
        ["c’est ça voilà", "c'est ça : « voilà »."],
        ["C'EST ÇA", "c’est ça"],
        ["a -> b", "a → b"],
        ["à bientôt, élève", "À bientôt, Élève"],
        ["peut être", "Peut-être"],
        ["ma soeur", "Ma sœur"],
    ]
    bad = [
        ["Au revoir, monsieur, bonne journee!", "Au revoir, monsieur ! Bonne journée !"],
        ["Au revoir, madame, bonne journée!", "Au revoir, monsieur ! Bonne journée !"],
        ["Au revoir, monsieur, bonne journé!", "Au revoir, monsieur ! Bonne journée !"],
        ["Au revoir, monsieur!", "Au revoir, monsieur ! Bonne journée !"],
        ["ecole", "École"],
        ["cest ça", "c'est ça."],
        ["peutêtre", "peut-être"],
    ]
    out = subprocess.run(["node", str(HARNESS), "typing", str(f), json.dumps([[real]] + good + bad)],
                         check=True, capture_output=True, text=True).stdout
    assert json.loads(out) == [good[0][1]] + [c[1] for c in good] + [None] * len(bad)


@pytest.mark.parametrize("name", ["README.md", "AGENT_WORKFLOW.md"])
def test_docs_cover_new_features(name):
    text = (PipelineConfig().root_dir / name).read_text("utf-8")
    for term in ("podcast", "episode_settings.json", "transcript_proofreader.md", "fr-pipe backup",
                 'META["own_authored"]', "--allow-mode-change"):
        assert term in text
    assert "Class 1–3" not in text
