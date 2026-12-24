"""The referee. Exact integer arithmetic only.

Two things can be handed in for an instance:

* a **solution**    -> proves  optimum <= c.x
* a **certificate** -> proves  optimum >= L

A certificate is a branching tree. Inner nodes split one variable
(``x_j <= k`` / ``x_j >= k+1``), so the leaves cover every integer point in the
box. Each leaf carries non-negative multipliers ``y`` (scaled by ``S = 2**20``).
For *any* ``y >= 0`` and any x in the leaf box with ``Ax >= b``:

    S c.x  >=  S c.x - y.(Ax - b)  =  y.b + sum_j (S c_j - y.A_j) x_j
           >=  y.b + sum_j min over the box of (S c_j - y.A_j) x_j

The right-hand side is a number we can compute. So the bound holds whether y came
from a good solver, a buggy one, or a liar: bad multipliers give a weak bound,
never a wrong one. Leaves with no feasible point use the same sum with c = 0; a
positive value there is a contradiction, so the leaf is empty.
"""
from __future__ import annotations

import numpy as np

from .model import Instance

S = 1 << 20
MAX_Y = 1 << 40
MAX_LEAVES = 20_000
MAX_CELLS = 8_000_000  # leaves x variables: bounds memory at a few hundred MB
INFEASIBLE = None  # bound of a leaf that contains no feasible point


class Rejected(ValueError):
    """The submission proves nothing. It earns nothing."""


def check_solution(inst: Instance, x: list[int]) -> int:
    """Return the objective value of ``x`` or raise ``Rejected``."""
    if not isinstance(x, list) or len(x) != inst.n or any(type(v) is not int for v in x):
        raise Rejected("solution must be a list of n integers")
    for v, lo, hi in zip(x, inst.lo, inst.hi):
        if not lo <= v <= hi:
            raise Rejected("variable outside its range")
    for row, b in zip(inst.rows, inst.rhs):
        if sum(a * x[j] for j, a in row) < b:
            raise Rejected("constraint violated")
    return sum(c * v for c, v in zip(inst.c, x))


def _leaf_boxes(inst: Instance, tree) -> tuple[list, list, list]:
    """Walk the tree; return the leaves with the box each one is responsible for."""
    leaves, los, his = [], [], []
    stack = [(tree, inst.lo, inst.hi)]
    while stack:
        node, lo, hi = stack.pop()
        if not isinstance(node, dict):
            raise Rejected("malformed node")
        if "j" in node:
            j, k = node["j"], node["k"]
            if type(j) is not int or type(k) is not int or not 0 <= j < inst.n:
                raise Rejected("bad branching variable")
            if not lo[j] <= k < hi[j]:
                raise Rejected("split does not cut the box")
            left_hi = hi[:j] + (k,) + hi[j + 1:]
            right_lo = lo[:j] + (k + 1,) + lo[j + 1:]
            stack.append((node["r"], right_lo, hi))
            stack.append((node["l"], lo, left_hi))
        else:
            leaves.append(node)
            los.append(lo)
            his.append(hi)
            if len(leaves) > MAX_LEAVES or len(leaves) * inst.n > MAX_CELLS:
                raise Rejected("too many leaves")
    return leaves, los, his


def leaf_bounds(inst: Instance, tree) -> list[int | None]:
    """Exact lower bound of every leaf, in left-to-right order."""
    leaves, los, his = _leaf_boxes(inst, tree)
    y = np.zeros((len(leaves), inst.m), dtype=np.int64)
    ray = np.zeros(len(leaves), dtype=bool)
    for r, leaf in enumerate(leaves):
        kind = "ray" if "ray" in leaf else "y"
        ray[r] = kind == "ray"
        for pair in leaf.get(kind, ()):
            i, v = pair
            if type(i) is not int or type(v) is not int or not 0 <= i < inst.m or not 0 <= v <= MAX_Y:
                raise Rejected("multipliers must be non-negative integers")
            y[r, i] = v
    lo, hi = np.array(los, dtype=np.int64), np.array(his, dtype=np.int64)
    c, b, a = np.array(inst.c, dtype=np.int64), np.array(inst.rhs, dtype=np.int64), inst.dense

    # Worst case size of every intermediate sum. If int64 could overflow, use
    # Python's unbounded integers instead: slower, same answer.
    ymax = int(y.max(initial=0))
    d_cap = S * int(np.abs(c).max()) + ymax * int(np.abs(a).sum(axis=0).max())
    box = int(max(np.abs(lo).max(), np.abs(hi).max()))
    if ymax * int(np.abs(b).sum()) + inst.n * d_cap * box >= 2**62:
        y, lo, hi, c, b, a = (v.astype(object) for v in (y, lo, hi, c, b, a))
    d = np.where(ray[:, None], 0, S * c[None, :]) - y.dot(a)
    total = y.dot(b) + np.minimum(d * lo, d * hi).sum(axis=1)

    out: list[int | None] = []
    for is_ray, t in zip(ray, total):
        t = int(t)
        if is_ray:
            if t <= 0:
                raise Rejected("ray does not prove the leaf empty")
            out.append(INFEASIBLE)
        else:
            out.append(-((-t) // S))  # objective is an integer, so round up
    return out


def check_certificate(inst: Instance, cert: dict) -> int:
    """Return the largest L the certificate proves, or raise ``Rejected``."""
    try:
        bounds = leaf_bounds(inst, cert["tree"])
    except Rejected:
        raise
    except (KeyError, TypeError, IndexError, AttributeError, ValueError) as e:
        raise Rejected(f"malformed certificate: {type(e).__name__}") from None
    finite = [b for b in bounds if b is not INFEASIBLE]
    if not finite:
        raise Rejected("certificate claims the instance has no solution")
    return min(finite)
