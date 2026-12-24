"""Reference miner. Pick a side with ``role``: "solution", "proof" or "both"."""
from __future__ import annotations

import time

from .batch import Config, open_books, part, seal
from .chain import Chain
from .check import Rejected, check_certificate, check_solution
from .net import Shelf, get
from .solvers import press_down, press_up
from .wire import unflatten, unpack


def catch_up(books: list, page: bytes | None, start: int) -> None:
    """Take the public state from a validator, after checking it. Nobody is trusted here."""
    if page is None:
        return
    try:
        d = unpack(page)
        if d["start"] != start:
            return
        for b, q in zip(books, d["books"]):
            u = check_solution(b.inst, q["x"])
            if u < b.upper:
                b.x, b.upper = q["x"], u
            cert = unflatten(q["proof"])
            low = check_certificate(b.inst, cert)
            if low > b.lower:
                b.cert, b.lower = cert, low
    except (Rejected, KeyError, TypeError):
        return


class Miner:
    def __init__(self, chain: Chain, shelf: Shelf, hotkey: str, cfg: Config, validators: list[str], role: str = "both", seed: int = 0):
        self.chain, self.shelf, self.hotkey, self.cfg = chain, shelf, hotkey, cfg
        self.validators, self.role, self.seed = validators, role, seed

    def work(self, books: list, seconds: float) -> dict[int, dict]:
        """Spend the round on the problems that are still open, widest gap first."""
        todo = sorted((i for i, b in enumerate(books) if not b.closed), key=lambda i: books[i].lower - books[i].upper)
        parts, each = {}, seconds / max(1, len(todo)) / (2 if self.role == "both" else 1)
        for i in todo:
            b = books[i]
            p = {}
            if self.role != "proof":
                x = press_down(b.inst, b.x, each, seed=self.seed)
                if (u := check_solution(b.inst, x)) < b.upper:
                    p |= part(x=x, upper=u)
            if self.role != "solution":
                cert = press_up(b.inst, b.cert, b.upper, each)
                if (low := check_certificate(b.inst, cert)) > b.lower:
                    p |= part(cert=cert, lower=low)
            if p:
                parts[i] = p
        return parts

    def run_batch(self, start: int | None = None) -> None:
        cfg = self.cfg
        start = start or cfg.next_start(self.chain.block())
        sched = cfg.schedule(start)
        self.chain.wait(start + 1)
        books = open_books(self.chain.hash(start), cfg)
        for r in range(cfg.rounds):
            left = (sched.close(r) - self.chain.block()) * cfg.block_time
            parts = self.work(books, max(1.0, left * 0.6))
            left = (sched.close(r) - self.chain.block()) * cfg.block_time
            if parts and left > 0:
                raw = seal(self.hotkey, start, r, parts, left + cfg.seal_margin)
                self.chain.anchor(self.shelf.put(raw))
            self.chain.wait(sched.close(r) + 1)
            deadline = time.time() + 0.5 * cfg.length * cfg.block_time
            while time.time() < deadline:
                page = next((p for v in self.validators if (p := get(v, "book"))), None)
                if page and _round_of(page) >= r:
                    break
                time.sleep(0.5)
            catch_up(books, page, start)


def _round_of(page: bytes) -> int:
    try:
        return int(unpack(page)["round"])
    except (Rejected, KeyError, TypeError, ValueError):
        return -1
