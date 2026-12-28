"""Reference miner. Pick a side with ``role``: "solution", "proof" or "both"."""
from __future__ import annotations

import json
import time

from .batch import Config, open_books, part, seal
from .chain import Chain
from .check import MAX_LEAVES, Rejected, check_certificate, check_solution
from .net import Shelf, drop, get
from .solvers import press_down, press_up
from .wire import flatten, unflatten, unpack

PROBES = (8, 20, 60, 0)  # how many splits to try out before choosing one, round by round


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
    def __init__(self, chain: Chain, shelf: Shelf, hotkey: str, cfg: Config, validators: list[str], role: str = "both", seed: int = 0, effort: float = 0.6, find=None):
        self.chain, self.shelf, self.hotkey, self.cfg = chain, shelf, hotkey, cfg
        self.validators, self.role, self.seed, self.effort = validators, role, seed, effort
        self.find = find  # asks for the current validator addresses, when nobody typed them in

    def work(self, books: list, seconds: float, r: int = 0, free: list | None = None) -> dict[int, dict]:
        """Spend the round on the problems that are still open, widest gap first.

        ``free`` holds the opening proofs. A proof that has grown to its size limit cannot be
        extended, so it is grown again from the root, splitting differently in every round.
        """
        todo = sorted((i for i, b in enumerate(books) if not b.closed), key=lambda i: books[i].lower - books[i].upper)
        parts, end = {}, time.time() + seconds
        for n, i in enumerate(todo):
            b = books[i]
            each = max(0.5, (end - time.time()) / (len(todo) - n) / (2 if self.role == "both" else 1))
            p = {}
            if self.role != "proof":
                x = press_down(b.inst, b.x, each, seed=self.seed * 1000 + r)
                if (u := check_solution(b.inst, x)) < b.upper:
                    p |= part(x=x, upper=u)
            if self.role != "solution":
                full = len(flatten(b.cert)) > 1.5 * MAX_LEAVES
                cert = press_up(b.inst, free[i] if full and free else b.cert, b.upper, each, probe=PROBES[r % len(PROBES)])
                if (low := check_certificate(b.inst, cert)) > b.lower:
                    p |= part(cert=cert, lower=low)
            if p:
                parts[i] = p
        return parts

    def deliver(self, r: int, raw: bytes, d: str) -> None:
        """Hand the envelope to the validators, for miners without a public address."""
        sig = self.chain.sign(d)
        took = [drop(v, raw, self.hotkey, sig) for v in self.validators]
        if not any(took) and self.find and (now := self.find()):  # they may have moved
            self.validators[:] = now
            took = [drop(v, raw, self.hotkey, sig) for v in now]
        if self.validators and not any(took):
            print(f"round {r}: no validator took the envelope; it still counts if one can fetch it from you", flush=True)

    def run_batch(self, start: int | None = None) -> None:
        cfg = self.cfg
        start = start or cfg.next_start(self.chain.block())
        sched = cfg.schedule(start)
        self.chain.wait(start + 1)
        books = open_books(self.chain.hash(start), cfg)
        free = [b.cert for b in books]
        for r in range(cfg.rounds):
            left = (sched.close(r) - self.chain.block()) * cfg.block_time
            parts = self.work(books, max(1.0, left * self.effort), r, free)
            left = (sched.close(r) - self.chain.block()) * cfg.block_time
            if parts and left > 0:
                raw = seal(self.hotkey, start, r, parts, left + cfg.seal_margin)
                d = self.shelf.put(raw)
                self.chain.anchor(d)
                self.deliver(r, raw, d)
                print(f"batch {start}, round {r}: sent " + ", ".join(f"{books[i].inst.name} {'plan ' + str(p['upper']) if 'upper' in p else ''} {'proof ' + str(p['lower']) if 'lower' in p else ''}".strip() for i, p in parts.items()), flush=True)
            self.chain.wait(sched.close(r) + 1)
            deadline = time.time() + 0.5 * cfg.length * cfg.block_time
            while time.time() < deadline:
                ready = next((v for v in self.validators if _round_of(get(v, "round")) == (start, r)), None)
                if ready:
                    catch_up(books, get(ready, "book", 60), start)
                    break
                time.sleep(max(0.2, min(3.0, cfg.block_time / 4)))


def _round_of(page: bytes | None) -> tuple | None:
    try:
        d = json.loads(page or b"null")
        return d["start"], d["round"]
    except (KeyError, TypeError, ValueError):
        return None
