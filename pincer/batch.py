"""One batch: the problems drawn from a block hash, and the sealed envelopes for them."""
from __future__ import annotations

from dataclasses import dataclass

from . import beacon
from .check import Rejected
from .generate import draw
from .rounds import Book, Entry, Schedule
from .solvers import free_answer
from .wire import digest, flatten, pack, unflatten, unpack


@dataclass(frozen=True)
class Config:
    problems: int = 3
    rounds: int = 4
    length: int = 50
    gap: int = 25  # blocks between the last round and the next batch: settle, set weights
    block_time: float = 12.0
    seal_margin: float = 6.0  # seconds after the round closes before drand opens the seals
    seal_window: float = 30.0  # an envelope that opens later than this after the close is refused
    small: bool = False  # smaller instances for a laptop localnet

    @property
    def period(self) -> int:
        return self.rounds * self.length + self.gap

    def next_start(self, block: int) -> int:
        return (block // self.period + 1) * self.period

    def schedule(self, start: int) -> Schedule:
        return Schedule(start, self.rounds, self.length)


def open_books(seed: str, cfg: Config) -> list[Book]:
    books = []
    for i in range(cfg.problems):
        inst = draw(seed, i, small=cfg.small)
        books.append(Book(inst, *free_answer(inst)))
    return books


def seal(hotkey: str, start: int, r: int, parts: dict[int, dict], seconds: float) -> bytes:
    """Lock a round's answers until the round is over. The envelope names its sender."""
    body = pack({"hotkey": hotkey, "start": start, "round": r, "parts": {str(k): v for k, v in parts.items()}})
    return beacon.seal(body, seconds)


def part(x=None, upper=None, cert=None, lower=None) -> dict:
    p = {}
    if x is not None:
        p |= {"x": x, "upper": upper}
    if cert is not None:
        p |= {"proof": flatten(cert), "lower": lower}
    return p


def open_seal(raw: bytes, hotkey: str, start: int, r: int, anchor: int, problems: int, latest: int) -> dict[int, Entry]:
    """Open an envelope and turn it into one Entry per problem. Untrusted input."""
    d = unpack(beacon.open_envelope(raw, latest))
    if not isinstance(d, dict) or (d.get("hotkey"), d.get("start"), d.get("round")) != (hotkey, start, r):
        raise Rejected("envelope belongs to somebody else or to another round")
    out, parts = {}, d.get("parts")
    if not isinstance(parts, dict):
        raise Rejected("envelope has no parts")
    for i in range(problems):
        p = parts.get(str(i))
        if isinstance(p, dict):
            cert = None
            if "proof" in p:
                try:
                    cert = unflatten(p["proof"])
                except Rejected:
                    pass  # a broken proof does not spoil the solution next to it
            out[i] = Entry(hotkey, digest(raw), anchor, p.get("x"), p.get("upper"), cert, p.get("lower"))
    return out


def book_page(start: int, r: int, books: list[Book]) -> bytes:
    """What a validator publishes after each round: every number needed to redo its work."""
    return pack({
        "start": start, "round": r,
        "books": [{
            "id": b.inst.id, "family": b.inst.family, "name": b.inst.name, "x": b.x, "proof": flatten(b.cert),
            "upper0": b.upper0, "lower0": b.lower0, "upper": b.upper, "lower": b.lower,
            "payments": [[p.round, p.side, p.hotkey, p.before, p.after, str(p.amount)] for p in b.payments],
            "rejected": b.rejected,
        } for b in books],
    })
