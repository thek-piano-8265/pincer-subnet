"""Who gets paid, and how much.

Each problem opens with a free answer: a solution worth U0 and a proof of L0.
The gap U0 - L0 is the only thing on sale. In every round the best new solution
and the best new proof win, and each is paid for the ground it actually covered:

    solution side   (U - U') / (U0 - L0) * decay**round
    proof side      (L' - L) / (U0 - L0) * decay**round

No solution can cost less than a proven bound (weak duality), so L <= U at all
times. The steps of both sides are disjoint pieces of [L0, U0] and one problem
can never pay out more than 1. Splitting a step over many hotkeys pays the same
as taking it with one; repeating somebody's step covers no ground and pays zero.

All amounts are exact fractions. Validators agree to the last digit.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from fractions import Fraction

from .check import Rejected, check_certificate, check_solution
from .model import Instance

DECAY = Fraction(4, 5)
U16 = 65535


@dataclass(frozen=True)
class Schedule:
    """Everything about timing follows from one block number."""

    start: int
    rounds: int = 4
    length: int = 50  # blocks per round; 50 blocks is ten minutes on mainnet

    def round_of(self, block: int) -> int | None:
        r = (block - self.start - 1) // self.length
        return r if 0 <= r < self.rounds else None

    def close(self, r: int) -> int:
        return self.start + (r + 1) * self.length

    @property
    def end(self) -> int:
        return self.close(self.rounds - 1)


@dataclass(frozen=True)
class Entry:
    """One opened submission. ``anchor`` is the block that fixed its hash on chain."""

    hotkey: str
    digest: str
    anchor: int
    x: list[int] | None = None
    upper: int | None = None  # what the sender says x costs
    cert: dict | None = None
    lower: int | None = None  # what the sender says cert proves


@dataclass(frozen=True)
class Payment:
    round: int
    side: str  # "solution" or "proof"
    hotkey: str
    before: int
    after: int
    amount: Fraction


@dataclass
class Book:
    """The public state of one problem: best solution, best proof, payments so far."""

    inst: Instance
    x: list[int]
    cert: dict
    payments: list[Payment] = field(default_factory=list)
    rejected: list[tuple[int, str, str]] = field(default_factory=list)

    def __post_init__(self):
        self.upper = self.upper0 = check_solution(self.inst, self.x)
        self.lower = self.lower0 = check_certificate(self.inst, self.cert)

    @property
    def gap0(self) -> int:
        return self.upper0 - self.lower0

    @property
    def closed(self) -> bool:
        return self.upper == self.lower

    def settle(self, r: int, entries: list[Entry], beacon: str) -> list[Payment]:
        """Pay the best verified solution and the best verified proof of the round.

        Senders state the value they reached. Claims are checked best first and checking
        stops at the first one that holds, so a round costs one check plus one per liar,
        however many miners there are.
        """
        if self.closed:
            return []
        paid = []
        for side, sign, check in (("solution", 1, check_solution), ("proof", -1, check_certificate)):
            before = self.upper if side == "solution" else self.lower
            bids = []
            for e in entries:
                part, claim = (e.x, e.upper) if side == "solution" else (e.cert, e.lower)
                if part is not None and type(claim) is int and sign * claim < sign * before:
                    bids.append((sign * claim, e.anchor, _lot(beacon, e), e, part))
            for key, _, _, e, part in sorted(bids, key=lambda b: b[:3]):
                after = sign * key
                try:
                    if check(self.inst, part) == after:
                        break
                    why = "claim does not match what was sent"
                except Rejected as err:
                    why = str(err)
                self.rejected.append((r, e.hotkey, why))
            else:
                continue
            step = abs(before - after)
            paid.append(Payment(r, side, e.hotkey, before, after, Fraction(step, self.gap0) * DECAY**r))
            if side == "solution":
                self.x, self.upper = part, after
            else:
                self.cert, self.lower = part, after
        assert self.lower <= self.upper, "weak duality broken: the checker has a bug"
        self.payments += paid
        return paid


def _lot(beacon: str, e: Entry) -> str:
    return hashlib.sha256(f"{beacon}:{e.hotkey}:{e.digest}".encode()).hexdigest()


def weights(books: list[Book], uids: dict[str, int], owner_uid: int) -> dict[int, int]:
    """u16 weights. Ground nobody covered goes to the owner UID, where the chain burns it."""
    live = [b for b in books if b.gap0 > 0]
    share: dict[int, Fraction] = {}
    for b in live:
        for p in b.payments:
            if p.hotkey in uids:
                uid = uids[p.hotkey]
                share[uid] = share.get(uid, Fraction(0)) + p.amount / len(live)
    out = {uid: int(s * U16) for uid, s in share.items() if int(s * U16) > 0}
    out[owner_uid] = out.get(owner_uid, 0) + U16 - sum(out.values())
    return out


def order_split(book: Book, fee: int) -> tuple[dict[str, int], int]:
    """A paid order: the customer's own fee, split by ground covered. Returns (payouts, refund).

    Emission never funds an order, so ordering from yourself only moves your own money.
    """
    pay: dict[str, int] = {}
    for p in book.payments:
        pay[p.hotkey] = pay.get(p.hotkey, 0) + int(p.amount * fee)
    return pay, fee - sum(pay.values())
