"""Validator: open the seals, check the claims, settle, set weights."""
from __future__ import annotations

import json
import time

from . import beacon
from .batch import Config, book_page, open_books, open_seal
from .chain import Chain
from .check import Rejected
from .net import Shelf, find_blob
from .rounds import weights


class Validator:
    def __init__(self, chain: Chain, shelf: Shelf, cfg: Config, owner_uid: int = 0, log=print, peers: tuple[str, ...] = ()):
        self.chain, self.shelf, self.cfg, self.owner_uid, self.log, self.peers = chain, shelf, cfg, owner_uid, log, peers

    def collect(self, start: int, r: int, close: int) -> list[tuple[str, int, bytes]]:
        """Every envelope anchored inside round r, as the chain stood when the round closed."""
        sched = self.cfg.schedule(start)
        addr = {hk: a for _, hk, a in self.chain.neurons()}
        got = []
        for hotkey, anchor in sorted(self.chain.anchors(close).items()):
            if sched.round_of(anchor.block) != r or hotkey not in addr:
                continue
            raw = find_blob(anchor.digest, [a for a in (addr[hotkey], *self.peers) if a])
            if raw is None:
                self.log({"event": "missing", "round": r, "hotkey": hotkey})
                continue
            self.shelf.put(raw)  # pass it on to the other validators
            got.append((hotkey, anchor.block, raw))
        return got

    def run_batch(self, start: int | None = None) -> list:
        cfg = self.cfg
        start = start or cfg.next_start(self.chain.block())
        sched = cfg.schedule(start)
        self.chain.wait(start + 1)
        books = open_books(self.chain.hash(start), cfg)
        self.shelf.pages["book"] = book_page(start, -1, books)
        self.log({"event": "open", "start": start, "problems": [[b.inst.name, b.upper0, b.lower0] for b in books]})
        for r in range(cfg.rounds):
            close = sched.close(r)
            self.chain.wait(close + 1)
            lots = self.chain.hash(close)
            per_book: list[list] = [[] for _ in books]
            envelopes = self.collect(start, r, close)
            latest = beacon.last_round(self.chain.time(close), cfg.seal_window)
            for hotkey, block, raw in envelopes:
                try:
                    for i, e in open_seal(raw, hotkey, start, r, block, cfg.problems, latest).items():
                        per_book[i].append(e)
                except Rejected as why:
                    self.log({"event": "rejected", "round": r, "hotkey": hotkey, "why": str(why)})
            t = time.perf_counter()
            for i, (b, entries) in enumerate(zip(books, per_book)):
                seen = len(b.rejected)
                for p in b.settle(r, entries, lots):
                    self.log({"event": "paid", "round": r, "problem": i, "side": p.side, "hotkey": p.hotkey,
                              "before": p.before, "after": p.after, "amount": str(p.amount)})
                for _, hotkey, why in b.rejected[seen:]:
                    self.log({"event": "rejected", "round": r, "problem": i, "hotkey": hotkey, "why": why})
            self.log({"event": "settled", "round": r, "envelopes": len(envelopes), "check_seconds": round(time.perf_counter() - t, 3)})
            self.shelf.pages["book"] = book_page(start, r, books)
        w = weights(books, {hk: uid for uid, hk, _ in self.chain.neurons()}, self.owner_uid)
        self.log({"event": "weights", "start": start, "weights": w, "gaps": [[b.gap0, b.upper - b.lower] for b in books]})
        self.chain.set_weights(w)
        self.log({"event": "weights set", "start": start, "block": self.chain.block()})
        return books


def json_log(path: str):
    def log(row: dict) -> None:
        with open(path, "a", encoding="utf8") as f:
            f.write(json.dumps({"t": round(time.time(), 1), **row}) + "\n")
    return log
