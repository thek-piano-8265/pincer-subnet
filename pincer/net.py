"""Plain HTTP between nodes. Blobs are addressed by hash, so it does not matter who serves them."""
from __future__ import annotations

import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable

from .wire import MAX_WIRE, digest

MAX_DROPS = 1 << 30  # bytes the whole drop box may hold


class Shelf:
    """A tiny file shelf: /blob/<sha256> and a few named pages.

    A validator can also open a drop box: a registered miner without a public address
    posts its envelope there, signed with its hotkey. There is one slot per hotkey.
    """

    def __init__(self, port: int, host: str = "0.0.0.0"):
        self.blobs: dict[str, bytes] = {}
        self.pages: dict[str, bytes] = {}
        self.files: dict[str, Path] = {}  # pages too large to keep in memory
        self.drops: dict[str, tuple[str, bytes]] = {}
        self.members: set[str] = set()  # hotkeys that may use the drop box; empty means closed
        self.signed: Callable[[str, str, str], bool] = lambda hotkey, want, sig: False
        shelf = self

        class Handler(BaseHTTPRequestHandler):
            timeout = 20

            def reply(self, code: int, body: bytes = b""):
                self.send_response(code)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                path = self.path.partition("?")[0].strip("/")
                kind, _, name = path.partition("/")
                if kind == "blob":
                    body = shelf.blob(name)
                elif path in shelf.files:
                    body = shelf.files[path].read_bytes()
                else:
                    body = shelf.pages.get(path)
                self.reply(404 if body is None else 200, body or b"")

            def do_POST(self):
                self.close_connection = True
                hotkey, sig = self.headers.get("X-Hotkey", ""), self.headers.get("X-Signature", "")
                try:
                    size = int(self.headers.get("Content-Length", ""))
                except ValueError:
                    size = 0
                if self.path.strip("/") != "drop" or hotkey not in shelf.members or not 0 < size <= MAX_WIRE or not shelf.room(hotkey, size):
                    return self.reply(403)
                raw = self.rfile.read(size)
                want = digest(raw)
                if len(raw) != size or not shelf.signed(hotkey, want, sig):
                    return self.reply(403)
                shelf.drops[hotkey] = (want, raw)
                self.reply(200, want.encode())

            def log_message(self, *a):
                pass

        self.http = ThreadingHTTPServer((host, port), Handler)
        self.http.daemon_threads = True
        threading.Thread(target=self.http.serve_forever, daemon=True).start()

    def put(self, raw: bytes) -> str:
        d = digest(raw)
        self.blobs[d] = raw
        if len(self.blobs) > 200:
            self.blobs.pop(next(iter(self.blobs)))
        return d

    def blob(self, want: str) -> bytes | None:
        if want in self.blobs:
            return self.blobs[want]
        return next((raw for d, raw in list(self.drops.values()) if d == want), None)

    def room(self, hotkey: str, size: int) -> bool:
        return size + sum(len(raw) for hk, (_, raw) in list(self.drops.items()) if hk != hotkey) <= MAX_DROPS

    def admit(self, hotkeys: set[str]) -> None:
        """Let these hotkeys use the drop box and forget everybody else."""
        self.members = set(hotkeys)
        for hk in [h for h in self.drops if h not in self.members]:
            self.drops.pop(hk, None)


def _url(addr: str, path: str) -> str:
    """Addresses are "ip:port" from the chain, or a full URL somebody typed in."""
    return f"{addr if '://' in addr else 'http://' + addr}".rstrip("/") + f"/{path}"


def get(addr: str, path: str, timeout: float | None = None) -> bytes | None:
    timeout = timeout or (12.0 if "://" in addr else 4.0)  # a relay is slower than an open port
    try:
        with urllib.request.urlopen(urllib.request.Request(_url(addr, path), headers={"User-Agent": "pincer"}), timeout=timeout) as r:
            raw = r.read(MAX_WIRE + 1)
            return raw if len(raw) <= MAX_WIRE else None
    except (OSError, ValueError):
        return None


def drop(addr: str, raw: bytes, hotkey: str, sig: str, timeout: float = 20.0) -> bool:
    """Leave an envelope at a validator. False means it was not taken."""
    head = {"User-Agent": "pincer", "X-Hotkey": hotkey, "X-Signature": sig, "Content-Type": "application/octet-stream"}
    try:
        with urllib.request.urlopen(urllib.request.Request(_url(addr, "drop"), data=raw, headers=head), timeout=timeout) as r:
            return r.status == 200
    except (OSError, ValueError):
        return False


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
