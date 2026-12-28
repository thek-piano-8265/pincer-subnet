"""Redo a finished batch from its public record.

Nothing in the record is believed. The problems and their free answers come from the chain's
block hash, the last plan and the last proof of each problem are checked with exact arithmetic,
every payment is worked out again and so are the weights. A step in the middle needs no proof
of its own: whatever proves the last bound also proves every lower one.
"""
from __future__ import annotations

from fractions import Fraction

from .batch import Config, open_books
from .check import check_certificate, check_solution
from .rounds import DECAY, Payment, weights
from .wire import unflatten, unpack


class Mismatch(Exception):
    pass


def audit(raw: bytes, block_hash, cfg: Config = Config()) -> dict:
    """``block_hash(n)`` asks the chain. Returns a summary, or raises Mismatch."""
    d = unpack(raw)
    books = open_books(block_hash(d["start"]), cfg)
    if not len(d["steps"]) == len(d["answers"]) == len(books):
        raise Mismatch("wrong number of problems")
    for b, steps, last in zip(books, d["steps"], d["answers"]):
        done = set()
        for r, side, hotkey, before, after, amount in steps:
            now, sign = (b.upper, 1) if side == "solution" else (b.lower, -1)
            fair = Fraction(abs(before - after), b.gap0) * DECAY**r
            if b.closed or before != now or sign * after >= sign * before or r not in range(cfg.rounds) or (r, side) in done or r < max(done, default=(0,))[0] or Fraction(amount) != fair:
                raise Mismatch(f"{b.inst.name}, round {r}, {side}: {before} to {after} for {amount} does not follow")
            done.add((r, side))
            b.payments.append(Payment(r, side, hotkey, before, after, fair))
            if side == "solution":
                b.upper = after
            else:
                b.lower = after
        if b.upper != b.upper0 and check_solution(b.inst, last["x"]) != b.upper:
            raise Mismatch(f"{b.inst.name}: the plan does not cost {b.upper}")
        if b.lower != b.lower0 and check_certificate(b.inst, unflatten(last["proof"])) != b.lower:
            raise Mismatch(f"{b.inst.name}: the proof does not reach {b.lower}")
    w = weights(books, d["uids"], d["owner_uid"])
    if {str(k): v for k, v in w.items()} != d["weights"]:
        raise Mismatch(f"weights: the record says {d['weights']}, the steps give {w}")
    uid = d["uids"]
    return {"start": d["start"], "netuid": d["netuid"], "weights": w, "extrinsic": d.get("extrinsic"),
            "paid": [[b.inst.name, p.round, p.side, uid.get(p.hotkey), p.before, p.after, round(float(p.amount), 3)] for b in books for p in b.payments],
            "problems": [{"name": b.inst.name, "opened": [b.lower0, b.upper0], "closed": [b.lower, b.upper]} for b in books]}


def same_weights(ours: dict[int, int], on_chain: dict[int, int]) -> bool:
    """The chain rescales weights so that the largest is 65535; allow for its rounding."""
    top = max(ours.values(), default=0) or 1
    return all(abs(ours.get(u, 0) * 65535 / top - on_chain.get(u, 0)) <= 2 for u in ours.keys() | on_chain.keys())
