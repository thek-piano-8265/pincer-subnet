"""Try to cheat, under this rule and under three common alternatives.

``python -m pincer.attacks`` prints the table in docs/MECHANISM.md.

The market is reduced to numbers so that only the payment rule is on trial: a
problem opens at U=1000, L=840 with the optimum at 905, and there are four rounds.
An honest searcher S and an honest prover P find the values below as the rounds go by.
"""
from __future__ import annotations

import math

U0, L0, ROUNDS, DECAY = 1000, 840, 4, 0.8
S_FINDS = [960, 930, 915, 910]
P_FINDS = [860, 880, 895, 900]

# A timeline is a list of rounds; a round is a list of (who, side, value).
# Values are already verified: a false claim never gets this far (see tests/test_check.py).


def linear(timeline):
    """Pincer: pay for ground covered, decaying by round."""
    u, l, pay = U0, L0, {}
    for r, bids in enumerate(timeline):
        for side in "SP":
            mine = [b for b in bids if b[1] == side]
            if not mine:
                continue
            who, _, v = min(mine, key=lambda b: b[2] if side == "S" else -b[2])
            step = u - v if side == "S" else v - l
            if step > 0:
                pay[who] = pay.get(who, 0) + step / (U0 - L0) * DECAY**r
                u, l = (v, l) if side == "S" else (u, v)
    return pay


def quality(timeline):
    """Common: every round, split the pool in proportion to how good each answer is."""
    pay = {}
    for bids in timeline:
        score = [(who, (U0 - v if side == "S" else v - L0) / (U0 - L0)) for who, side, v in bids]
        total = sum(s for _, s in score) or 1
        for who, s in score:
            pay[who] = pay.get(who, 0) + s / total / len(timeline)
    return pay


def leader(timeline):
    """Common: whoever holds the best answer takes the round, improved or not."""
    pay = {}
    for bids in timeline:
        for side in "SP":
            mine = [b for b in bids if b[1] == side]
            if mine:
                who = min(mine, key=lambda b: b[2] if side == "S" else -b[2])[0]
                pay[who] = pay.get(who, 0) + 0.5 / len(timeline)
    return pay


def log_gap(timeline):
    """Tempting: pay log(old gap / new gap). Looks fairer near the optimum, but is not."""
    u, l, pay = U0, L0, {}
    for r, bids in enumerate(timeline):
        for side in "SP":
            mine = [b for b in bids if b[1] == side]
            if not mine:
                continue
            who, _, v = min(mine, key=lambda b: b[2] if side == "S" else -b[2])
            nu, nl = (min(u, v), l) if side == "S" else (u, max(l, v))
            if (nu, nl) != (u, l):
                pay[who] = pay.get(who, 0) + math.log((u - l + 1) / (nu - nl + 1)) * DECAY**r
                u, l = nu, nl
    return pay


RULES = {"pincer": linear, "quality share": quality, "leader takes round": leader, "log of gap": log_gap}


def honest():
    return [[("S", "S", s), ("P", "P", p)] for s, p in zip(S_FINDS, P_FINDS)]


def copy_attack():
    """C does no work. It hands in the best answer that was public after the previous round."""
    t = honest()
    for r in range(1, ROUNDS):
        t[r].append(("C", "S", S_FINDS[r - 1]))
    return t


def free_attack():
    """F alone on a problem, handing in the answer everybody already has."""
    return [[("F", "S", U0)] for _ in range(ROUNDS)]


def sybil_attack(k=5):
    """S hands in the same answers from five hotkeys."""
    return [bids + [(f"S{i}", "S", bids[0][2]) for i in range(1, k)] for bids in honest()]


def drip_attack(hold):
    """S already has 910 in round 0. It either says so at once or lets it out in steps."""
    values = S_FINDS if hold else [910] * ROUNDS
    return [[("S", "S", s), ("P", "P", p)] for s, p in zip(values, P_FINDS)]


def wait_attack(wait):
    """S has 910 in round 0 and either plays it at once or waits for P to finish first."""
    t = [[("P", "P", p)] for p in P_FINDS]
    if wait:
        t[-1].append(("S", "S", 910))
    else:
        for bids in t:
            bids.append(("S", "S", 910))
    return t


def total(pay, prefix):
    return sum(v for who, v in pay.items() if who.startswith(prefix))


def table():
    """rule -> attack -> result. The first two columns are income for no work, so anything above 0
    is a leak: copying as a share of the honest searcher's income, the free answer as a share of
    the pool. The other three divide attack income by what the same work earns when played
    straight, so anything above 1 is a leak."""
    out = {}
    for name, rule in RULES.items():
        base = total(rule(honest()), "S")
        out[name] = {
            "copy": total(rule(copy_attack()), "C") / base,
            "free answer": total(rule(free_attack()), "F"),
            "five hotkeys": total(rule(sybil_attack()), "S") / base,
            "drip": total(rule(drip_attack(True)), "S") / total(rule(drip_attack(False)), "S"),
            "wait": total(rule(wait_attack(True)), "S") / total(rule(wait_attack(False)), "S"),
        }
    return out


if __name__ == "__main__":
    rows = table()
    cols = list(next(iter(rows.values())))
    print("| rule | " + " | ".join(cols) + " |\n|---|" + "---|" * len(cols))
    for name, row in rows.items():
        print(f"| {name} | " + " | ".join(f"{row[c]:.2f}" for c in cols) + " |")
