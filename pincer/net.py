"""Plain HTTP between nodes. Blobs are addressed by hash, so it does not matter who serves them."""
from __future__ import annotations

import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .wire import MAX_WIRE, digest


class Shelf:
    """A tiny read-only file shelf: /blob/<sha256> and a few named pages."""

    def __init__(self, port: int, host: str = "0.0.0.0"):
        self.blobs: dict[str, bytes] = {}
        self.pages: dict[str, bytes] = {}
        shelf = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                kind, _, name = self.path.strip("/").partition("/")
                body = shelf.blobs.get(name) if kind == "blob" else shelf.pages.get(kind)
                self.send_response(200 if body is not None else 404)
                self.send_header("Content-Length", str(len(body or b"")))
                self.end_headers()
                self.wfile.write(body or b"")

            def log_message(self, *a):
                pass

        self.http = ThreadingHTTPServer((host, port), Handler)
        self.http.daemon_threads = True
        threading.Thread(target=self.http.serve_forever, daemon=True).start()

    def put(self, raw: bytes) -> str:
        d = digest(raw)
        self.blobs[d] = raw
        if len(self.blobs) > 2000:
            self.blobs.pop(next(iter(self.blobs)))
        return d


def get(addr: str, path: str, timeout: float = 4.0) -> bytes | None:
    try:
        with urllib.request.urlopen(f"http://{addr}/{path}", timeout=timeout) as r:
            raw = r.read(MAX_WIRE + 1)
            return raw if len(raw) <= MAX_WIRE else None
    except (OSError, ValueError):
        return None


def find_blob(want: str, addrs: list[str]) -> bytes | None:
    """Ask each address in turn; only bytes with the anchored hash count.

    Validators list the miner first and then each other, so a miner cannot show
    its answer to one validator and hide it from the next.
    """
    for a in addrs:
        raw = get(a, f"blob/{want}")
        if raw is not None and digest(raw) == want:
            return raw
    return None
