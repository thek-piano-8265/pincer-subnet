"""The referee must never accept a false bound, whatever it is fed."""
import itertools
import random

import pytest

from pincer.check import MAX_Y, Rejected, S, check_certificate, check_solution
from pincer.model import Instance
from pincer.solvers import free_answer, press_up


def tiny(seed):
    r = random.Random(seed)
    n, m = r.randint(2, 5), r.randint(1, 4)
    lo = tuple(r.randint(-3, 0) for _ in range(n))
    hi = tuple(l + r.randint(0, 4) for l in lo)
    inside = [r.randint(a, b) for a, b in zip(lo, hi)]
    rows = tuple(tuple((j, r.randint(-9, 9)) for j in range(n)) for _ in range(m))
    rhs = tuple(sum(a * inside[j] for j, a in row) - r.randint(0, 5) for row in rows)
    return Instance("tiny", "tiny", tuple(r.randint(-9, 9) for _ in range(n)), lo, hi, rows, rhs)


def optimum(inst):
    best = None
    for x in itertools.product(*(range(a, b + 1) for a, b in zip(inst.lo, inst.hi))):
        if all(sum(a * x[j] for j, a in row) >= b for row, b in zip(inst.rows, inst.rhs)):
            v = sum(c * k for c, k in zip(inst.c, x))
            best = v if best is None else min(best, v)
    return best


def random_tree(inst, r, lo, hi, depth):
    wide = [j for j in range(inst.n) if lo[j] < hi[j]]
    if depth and wide and r.random() < 0.7:
        j = r.choice(wide)
        k = r.randint(lo[j], hi[j] - 1)
        return {"j": j, "k": k,
                "l": random_tree(inst, r, lo, hi[:j] + (k,) + hi[j + 1:], depth - 1),
                "r": random_tree(inst, r, lo[:j] + (k + 1,) + lo[j + 1:], hi, depth - 1)}
    y = [[i, r.choice([0, r.randint(0, S), r.randint(0, 9 * S), MAX_Y])] for i in range(inst.m)]
    return {r.choice(["y", "y", "y", "ray"]): y}


def test_random_certificates_never_prove_too_much():
    """2,000 random proofs, checked against brute force. Nonsense may be weak; it may not be wrong."""
    accepted = 0
    for seed in range(400):
        inst, r = tiny(seed), random.Random(seed)
        best = optimum(inst)
        for _ in range(5):
            try:
                bound = check_certificate(inst, {"tree": random_tree(inst, r, inst.lo, inst.hi, 4)})
            except Rejected:
                continue
            accepted += 1
            assert bound <= best
    assert accepted > 500


def test_honest_certificates_reach_the_optimum():
    hit = 0
    for seed in range(40):
        inst = tiny(seed)
        best = optimum(inst)
        _, cert = free_answer(inst)
        proof = press_up(inst, cert, best, 1.0)
        assert check_certificate(inst, proof) <= best
        hit += check_certificate(inst, proof) == best
    assert hit >= 38


INST = tiny(3)
Y = {"y": [[0, 1]]}


@pytest.mark.parametrize("tree", [
    None, [], {}, {"y": 3}, {"y": [[0]]}, {"y": [[0, -1]]}, {"y": [[99, 1]]}, {"y": [[0, 1.5]]},
    {"y": [[0, True]]}, {"y": [[0, MAX_Y + 1]]}, {"ray": []}, {"ray": [[0, 0]]},
    {"j": 0, "k": 10**9, "l": Y, "r": Y}, {"j": 0, "k": INST.lo[0], "l": Y}, {"j": "0", "k": 0, "l": Y, "r": Y},
    {"j": True, "k": 0, "l": Y, "r": Y}, {"j": -1, "k": 0, "l": Y, "r": Y},
])
def test_malformed_certificates_are_rejected_not_crashed(tree):
    if tree == {}:
        # An empty leaf means "no multipliers": a legal, weak bound.
        assert check_certificate(INST, {"tree": tree}) <= optimum(INST)
        return
    with pytest.raises(Rejected):
        check_certificate(INST, {"tree": tree})


@pytest.mark.parametrize("x", [None, [], [0.0] * INST.n, [True] * INST.n, [10**9] * INST.n, "0" * INST.n])
def test_malformed_solutions_are_rejected(x):
    with pytest.raises(Rejected):
        check_solution(INST, x)


def test_overflow_path_agrees_with_plain_integers():
    big = Instance("big", "big", (10**6, -10**6), (0, 0), (10**6, 10**6), (((0, 10**6), (1, -10**6)),), (1,))
    a = check_certificate(big, {"tree": {"y": [[0, MAX_Y]]}})
    d = [S * c - MAX_Y * v for c, v in zip((10**6, -10**6), (10**6, -10**6))]
    exact = MAX_Y + sum(min(0, v * 10**6) for v in d)
    assert a == -((-exact) // S)
