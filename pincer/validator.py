"""Validator: open the seals, check the claims, settle, set weights."""
from __future__ import annotations

import json
import time
from pathlib import Path

from . import beacon
from .batch import Config, book_page, open_books, open_seal
from .chain import Chain
from .check import Rejected
from .net import Shelf, find_blob
from .rounds import weights
from .wire import flatten, pack


class Validator:
    def __init__(self, chain: Chain, shelf: Shelf, cfg: Config, owner_uid: int = 0, log=print, peers: tuple[str, ...] = (), archive: str | None = None):
        self.chain, self.shelf, self.cfg, self.owner_uid, self.log, self.peers = chain, shelf, cfg, owner_uid, log, peers
        self.archive = Path(archive) if archive else None
        if self.archive:
            self.archive.mkdir(parents=True, exist_ok=True)
            for n in self.archived()[-1:]:
                self.keep(n, (self.archive / f"{n}.json.gz").read_bytes())

    def collect(self, start: int, r: int, close: int) -> list[tuple[str, int, bytes]]:
        """Every envelope anchored inside round r, as the chain stood when the round closed."""
        sched = self.cfg.schedule(start)
        addr = {hk: a for _, hk, a in self.chain.neurons()}
        self.shelf.admit(set(addr))
        got = []
        for hotkey, anchor in sorted(self.chain.anchors(close).items()):
            if sched.round_of(anchor.block) != r or hotkey not in addr:
                continue
            raw = self.shelf.blob(anchor.digest) or find_blob(anchor.digest, [a for a in (addr[hotkey], *self.peers) if a])
            if raw is None:
                self.log({"event": "missing", "round": r, "hotkey": hotkey})
                continue
            self.shelf.put(raw)  # pass it on to the other validators
            got.append((hotkey, anchor.block, raw))
        return got

    def keep(self, start: int, record: bytes) -> None:
        """Publish the finished batch so that anybody can redo it with ``pincer audit``."""
        if self.archive:
            (self.archive / f"{start}.json.gz").write_bytes(record)
            self.shelf.files = {f"batch/{n}": self.archive / f"{n}.json.gz" for n in self.archived()}
            kept = list(self.shelf.files)
        else:
            self.shelf.pages[f"batch/{start}"] = record
            kept = [p for p in self.shelf.pages if p.startswith("batch/")][-4:]
            self.shelf.pages = {k: v for k, v in self.shelf.pages.items() if k in kept or not k.startswith("batch/")}
        self.shelf.pages["batches"] = json.dumps([int(p[6:]) for p in kept]).encode()

    def archived(self, last: int = 40) -> list[int]:
        return sorted(int(p.name.split(".")[0]) for p in self.archive.glob("*.json.gz"))[-last:]

    def show(self, start: int, r: int, books: list) -> None:
        """The full state, and next to it a tiny page that says which round it is from."""
        self.shelf.pages["book"] = book_page(start, r, books)
        self.shelf.pages["round"] = json.dumps({"start": start, "round": r}).encode()

    def run_batch(self, start: int | None = None) -> list:
        cfg = self.cfg
        start = start or cfg.next_start(self.chain.block())
        sched = cfg.schedule(start)
        self.shelf.signed = self.chain.signed
        self.shelf.admit({hk for _, hk, _ in self.chain.neurons()})
        self.chain.wait(start + 1)
        books = open_books(self.chain.hash(start), cfg)
        steps: list[list] = [[] for _ in books]
        self.show(start, -1, books)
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
                    steps[i].append([r, p.side, p.hotkey, p.before, p.after, str(p.amount)])
                    self.log({"event": "paid", "round": r, "problem": i, "side": p.side, "hotkey": p.hotkey,
                              "before": p.before, "after": p.after, "amount": str(p.amount)})
                for _, hotkey, why in b.rejected[seen:]:
                    self.log({"event": "rejected", "round": r, "problem": i, "hotkey": hotkey, "why": why})
            self.log({"event": "settled", "round": r, "envelopes": len(envelopes), "check_seconds": round(time.perf_counter() - t, 3)})
            self.show(start, r, books)
        uids = {hk: uid for uid, hk, _ in self.chain.neurons()}
        w = weights(books, uids, self.owner_uid)
        self.log({"event": "weights", "start": start, "weights": w, "gaps": [[b.gap0, b.upper - b.lower] for b in books]})
        extrinsic = self.chain.set_weights(w)
        self.log({"event": "weights set", "start": start, "block": self.chain.block(), "extrinsic": extrinsic})
        self.keep(start, pack({"start": start, "netuid": self.chain.netuid, "steps": steps, "uids": uids,
                               "answers": [{"x": b.x if b.upper < b.upper0 else None, "proof": flatten(b.cert) if b.lower > b.lower0 else None} for b in books],
                               "owner_uid": self.owner_uid, "weights": {str(k): v for k, v in w.items()}, "extrinsic": extrinsic}))
        return books


def json_log(path: str):
    def log(row: dict) -> None:
        with open(path, "a", encoding="utf8") as f:
            f.write(json.dumps({"t": round(time.time(), 1), **row}) + "\n")
    return log
