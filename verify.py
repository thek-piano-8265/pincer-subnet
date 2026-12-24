#!/usr/bin/env python3
"""Check a Pincer answer without trusting Pincer. Standard library only.

    python verify.py answer.json

answer.json holds the problem, a solution and a proof. This file shares no code with
the package: it was written separately so that a mistake would have to be made twice.
"""
import json
import sys
from fractions import Fraction


def verify(doc):
    p = doc["problem"]
    c, lo, hi, rows, rhs = p["c"], p["lo"], p["hi"], p["rows"], p["rhs"]
    x = doc["solution"]
    assert len(x) == len(c) and all(type(v) is int for v in x), "solution is not a list of whole numbers"
    assert all(a <= v <= b for a, v, b in zip(lo, x, hi)), "a variable is out of range"
    assert all(sum(a * x[j] for j, a in row) >= b for row, b in zip(rows, rhs)), "a constraint is broken"
    cost = sum(a * v for a, v in zip(c, x))

    # Walk the proof tree. Each split covers both sides, so the leaves cover every candidate plan.
    todo, bound, leaves = [(list(lo), list(hi))], None, 0
    for node in doc["proof"]:
        l, h = todo.pop()
        if isinstance(node, list):
            j, k = node
            assert l[j] <= k < h[j], "a split does not split"
            right, left = (l[:j] + [k + 1] + l[j + 1:], h), (l, h[:j] + [k] + h[j + 1:])
            todo += [right, left]
            continue
        leaves += 1
        empty = "ray" in node
        mult = {i: Fraction(v, 2**20) for i, v in node.get("ray" if empty else "y", [])}
        assert all(v >= 0 for v in mult.values()), "a multiplier is negative"
        d = [Fraction(0) if empty else Fraction(v) for v in c]
        for i, y in mult.items():
            for j, a in rows[i]:
                d[j] -= y * a
        value = sum(y * rhs[i] for i, y in mult.items()) + sum(min(v * a, v * b) for v, a, b in zip(d, l, h))
        if empty:
            assert value > 0, "a branch is called empty without proof"
        else:
            whole = -(-value.numerator // value.denominator)  # costs are whole numbers: round up
            bound = whole if bound is None else min(bound, whole)
    assert not todo and bound is not None, "the proof does not cover every case"
    return cost, bound, leaves


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf8") as f:
        doc = json.load(f)
    try:
        cost, bound, leaves = verify(doc)
    except AssertionError as why:
        sys.exit(f"REJECTED: {why}")
    u = doc.get("units", {"scale": 1, "offset": "0", "maximise": False})

    def own(v):  # costs are checked as whole numbers; show them in the units of the customer's model
        v = Fraction(v, u["scale"]) * (-1 if u["maximise"] else 1) + Fraction(u["offset"])
        return f"{float(v):.10g}"

    print(f"solution holds, {'value' if u['maximise'] else 'cost'} {own(cost)}")
    print(f"proof holds, {leaves} leaves: no solution can {'be worth more' if u['maximise'] else 'cost less'} than {own(bound)}")
    print("optimal" if cost == bound else f"at most {(cost - bound) / u['scale']:g} away from the best possible ({100 * (cost - bound) / max(1, abs(cost)):.2f}%)")
