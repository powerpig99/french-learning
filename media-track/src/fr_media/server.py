"""Threaded localhost static server with Range support, Host checking and a path allowlist."""

from __future__ import annotations

import http.server
import importlib.util
import mimetypes
import os
import re
import shutil
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

PUBLIC_DIRS = ("sessions", "media-notes", "assets", "static", "shared", "public")
SEARCH_INDEX_URL = "/sessions/assets/search-index.js"
PRIVATE_DIRS = {"media-track", "scripts", "memory", "work", "_site", "node_modules"}
ALLOWED_HOSTS = {"127.0.0.1", "localhost", "[::1]"}
_RANGE_RE = re.compile(r"^bytes=(\d*)-(\d*)$")
_PAGES_DIR_RE = re.compile(r"^\s*cp\s+-r\s+([A-Za-z0-9_-]+)/?\s+_site/?\s*$", re.MULTILINE)
_TYPES = {
    ".js": "text/javascript",
    ".mjs": "text/javascript",
    ".css": "text/css",
    ".mp3": "audio/mpeg",
    ".m4a": "audio/mp4",
    ".webp": "image/webp",
    ".json": "application/json",
    ".md": "text/plain",
    ".svg": "image/svg+xml",
}


def allowed_top_dirs(root: Path, extra: list[str] | tuple[str, ...] = ()) -> set[str]:
    """Known public folders, folders staged by the Pages workflow, and configured extras."""
    dirs = set(PUBLIC_DIRS)
    for wf in (root / ".github" / "workflows").glob("*.y*ml"):
        try:
            dirs.update(_PAGES_DIR_RE.findall(wf.read_text(encoding="utf-8")))
        except OSError:
            pass
    dirs -= PRIVATE_DIRS
    for name in extra:
        name = name.strip("/")
        if name and "/" not in name and not name.startswith(".") and name != "media-track":
            dirs.add(name)
    return dirs


def host_allowed(host: str | None, port: int) -> bool:
    if not host:
        return False
    host = host.strip().lower()
    name, sep, given = host.rpartition(":")
    if not sep or host.endswith("]"):
        return host in ALLOWED_HOSTS and port == 80
    return name in ALLOWED_HOSTS and given == str(port)


def parse_range(header: str, size: int) -> tuple[int, int] | None | bool:
    """Return (start, end), None to ignore the header, or False when unsatisfiable."""
    m = _RANGE_RE.match(header.strip())
    if not m or not (m.group(1) or m.group(2)):
        return None
    first, last = m.groups()
    if not first:
        length = int(last)
        if length == 0 or size == 0:
            return False
        return max(0, size - length), size - 1
    start = int(first)
    if last and int(last) < start:
        return None
    if start >= size:
        return False
    return start, min(int(last), size - 1) if last else size - 1


class PreviewHandler(http.server.BaseHTTPRequestHandler):
    server: "PreviewServer"
    server_version = "fr-pipe"
    protocol_version = "HTTP/1.1"
    timeout = 30

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        pass

    def _error(self, code: int, headers: dict[str, str] | None = None) -> None:
        self.send_response(code)
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_HEAD(self) -> None:
        self._serve(head=True)

    def do_GET(self) -> None:
        self._serve(head=False)

    def _serve(self, *, head: bool) -> None:
        if not host_allowed(self.headers.get("Host"), self.server.server_address[1]):
            self.close_connection = True
            self._error(403)
            return
        raw = unquote(urlsplit(self.path).path)
        if raw == SEARCH_INDEX_URL:
            body = self.server.search_index()
            if body is not None:
                self.send_response(200)
                self.send_header("Content-Type", "text/javascript; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-cache")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                if not head:
                    try:
                        self.wfile.write(body)
                    except (BrokenPipeError, ConnectionResetError):
                        self.close_connection = True
                return
        target = self.server.resolve(raw)
        if target is None:
            self._error(404)
            return
        if target.is_dir():
            if not raw.endswith("/"):
                self._error(301, {"Location": quote(raw) + "/"})
                return
            target = self.server.resolve(raw + "index.html")
            if target is None or not target.is_file():
                self._error(404)
                return
        try:
            fh = target.open("rb")
        except OSError:
            self._error(404)
            return
        with fh:
            size = os.fstat(fh.fileno()).st_size
            rng = parse_range(self.headers.get("Range", ""), size)
            if rng is False:
                self._error(416, {"Content-Range": f"bytes */{size}"})
                return
            start, end = rng if isinstance(rng, tuple) else (0, size - 1)
            length = end - start + 1
            suffix = target.suffix.lower()
            ctype = _TYPES.get(suffix) or mimetypes.guess_type(target.name)[0] or "application/octet-stream"
            if ctype.startswith("text/") or ctype == "application/json":
                ctype += "; charset=utf-8"
            self.send_response(206 if rng else 200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(length))
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("X-Content-Type-Options", "nosniff")
            if rng:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.end_headers()
            if head:
                return
            try:
                fh.seek(start)
                if not rng:
                    shutil.copyfileobj(fh, self.wfile)
                    return
                remaining = length
                while remaining > 0:
                    chunk = fh.read(min(65536, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
            except (BrokenPipeError, ConnectionResetError):
                self.close_connection = True


class PreviewServer(http.server.ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self,
        root: Path,
        port: int = 8766,
        *,
        extra_dirs: list[str] | tuple[str, ...] = (),
        reader_assets: Path | None = None,
    ):
        self.root = root.resolve()
        self.top_dirs = allowed_top_dirs(self.root, extra_dirs)
        self.reader_assets = reader_assets
        super().__init__(("127.0.0.1", port), PreviewHandler)

    def handle_error(self, request, client_address) -> None:
        pass  # browsers routinely drop media connections

    def search_index(self) -> bytes | None:
        """Build the hub search index in memory; it is generated at deploy time, not committed."""
        script = self.root / "scripts" / "build_search_index.py"
        if not script.is_file():
            return None
        try:
            spec = importlib.util.spec_from_file_location("_fr_search_index", script)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod.render(self.root).encode("utf-8")
        except Exception:  # noqa: BLE001 - the hub falls back to indexing in the browser
            return None

    def resolve(self, url_path: str) -> Path | None:
        if "\x00" in url_path or "\\" in url_path:
            return None
        parts = [p for p in url_path.split("/") if p]
        if any(p.startswith(".") for p in parts):
            return None
        if not parts:
            return self.root
        if parts == ["index.html"]:
            base = self.root / "index.html"
        elif parts[0] in self.top_dirs:
            base = self.root / parts[0]
        elif len(parts) >= 4 and parts[:2] == ["media-track", "episodes"] and parts[3] == "output":
            base = self.root.joinpath(*parts[:4])
        else:
            return None
        target = self.root.joinpath(*parts).resolve()
        if not target.exists() or not target.is_relative_to(base.resolve()):
            return None
        if (
            self.reader_assets is not None
            and parts[0] == "media-track"
            and len(parts) == 5
            and parts[4] in ("reader.js", "reader.css")
            and (self.reader_assets / parts[4]).is_file()
        ):
            return self.reader_assets / parts[4]  # older workbooks get current fixes
        return target
