"""Reference miners. Floats are welcome here: check.py catches whatever they get wrong.

``free_answer``   what an open-source solver gives you for nothing (the baseline)
``press_down``    primal side: look for a cheaper solution
``press_up``      dual side: extend a certificate by splitting its weakest leaves
"""
from __future__ import annotations

import heapq
import itertools
import time

import highspy
import numpy as np

from .check import S, check_certificate, check_solution, leaf_bounds, INFEASIBLE, MAX_LEAVES, Rejected
from .model import Instance

INF = highspy.kHighsInf


def _highs(inst: Instance, integer: bool) -> highspy.Highs:
    h = highspy.Highs()
    h.setOptionValue("output_flag", False)
    h.setOptionValue("threads", 1)
    h.setOptionValue("random_seed", 1)
    lp = highspy.HighsLp()
    lp.num_col_, lp.num_row_ = inst.n, inst.m
    lp.col_cost_ = np.array(inst.c, dtype=float)
    lp.col_lower_, lp.col_upper_ = np.array(inst.lo, dtype=float), np.array(inst.hi, dtype=float)
    lp.row_lower_, lp.row_upper_ = np.array(inst.rhs, dtype=float), np.full(inst.m, INF)
    lp.a_matrix_.format_ = highspy.MatrixFormat.kRowwise
    lp.a_matrix_.start_ = np.cumsum([0] + [len(r) for r in inst.rows])
    lp.a_matrix_.index_ = np.array([j for r in inst.rows for j, _ in r])
    lp.a_matrix_.value_ = np.array([a for r in inst.rows for _, a in r], dtype=float)
    if integer:
        lp.integrality_ = [highspy.HighsVarType.kInteger] * inst.n
    h.passModel(lp)
    return h


def _mip(inst: Instance, start: list[int] | None = None, **options) -> list[int] | None:
    h = _highs(inst, integer=True)
    for k, v in options.items():
        h.setOptionValue(k, v)
    if start is not None:
        sol = highspy.HighsSolution()
        sol.col_value = [float(v) for v in start]
        h.setSolution(sol)
    h.run()
    if h.getInfo().primal_solution_status != 2:
        return start
    x = [int(round(v)) for v in h.getSolution().col_value]
    try:
        check_solution(inst, x)
    except Rejected:
        return start
    return x


def _quantise(y: np.ndarray, scale: int) -> list[list[int]]:
    q = np.floor(np.maximum(y, 0) * scale + 0.5).astype(np.int64)
    return [[int(i), int(q[i])] for i in np.nonzero(q)[0]]


def free_answer(inst: Instance, nodes: int = 200) -> tuple[list[int], dict]:
    """Baseline: HiGHS stopped after a fixed node count, plus the root LP proof.

    Node limits, one thread and a fixed seed make this repeatable; a time limit would not be.
    """
    x = _mip(inst, mip_max_nodes=nodes)
    if x is None:
        x = _mip(inst, mip_max_improving_sols=1)
    if x is None:
        raise ValueError("no feasible solution found for the baseline")
    h = _highs(inst, integer=False)
    h.run()
    return x, {"tree": {"y": _quantise(np.array(h.getSolution().row_dual), S)}}


def press_down(inst: Instance, x: list[int], seconds: float, seed: int = 0) -> list[int]:
    """Large-neighbourhood search: free part of the plan, re-solve, keep what is cheaper."""
    rng = np.random.default_rng(seed)
    best, val = x, check_solution(inst, x)
    end, share = time.time() + seconds, 0.35
    while time.time() < end:
        free = rng.random(inst.n) < share
        # Free whole neighbourhoods: columns that share rows with a random seed set.
        rows = rng.choice(inst.m, size=max(2, inst.m // 6), replace=False)
        free |= (inst.dense[rows] != 0).any(axis=0) & (rng.random(inst.n) < 0.5)
        lo = tuple(int(l) if f else v for f, l, v in zip(free, inst.lo, best))
        hi = tuple(int(u) if f else v for f, u, v in zip(free, inst.hi, best))
        sub = Instance(inst.name, inst.family, inst.c, lo, hi, inst.rows, inst.rhs)
        cand = _mip(sub, start=best, time_limit=min(3.0, max(0.2, end - time.time())))
        if cand is not None:
            v = check_solution(inst, cand)
            if v < val:
                best, val, share = cand, v, 0.35
            else:
                share = min(0.7, share * 1.03)
    return best


def press_up(inst: Instance, cert: dict, cutoff: int, seconds: float, max_leaves: int = MAX_LEAVES, probe: int = 0, trust: int = 4) -> dict:
    """Branch and bound that starts from somebody else's proof and pushes it further.

    A proof may only have so many leaves, so a good split matters more than a fast one.
    ``probe`` tries that many candidate splits before choosing, until a variable has been
    split ``trust`` times and its running estimate can be believed.
    """
    import copy

    tree = copy.deepcopy(cert["tree"])
    leaves = []  # (node, {j: (lo, hi)})
    stack = [(tree, {})]
    while stack:
        node, box = stack.pop()
        if "j" in node:
            j, k = node["j"], node["k"]
            lo, hi = box.get(j, (inst.lo[j], inst.hi[j]))
            stack.append((node["r"], {**box, j: (k + 1, hi)}))
            stack.append((node["l"], {**box, j: (lo, k)}))
        else:
            leaves.append((node, box))
    bounds = leaf_bounds(inst, tree)
    tick = itertools.count()
    heap = [(b, next(tick), node, box) for b, (node, box) in zip(bounds, leaves) if b is not INFEASIBLE and b < cutoff]
    heapq.heapify(heap)

    h = _highs(inst, integer=False)
    h.setOptionValue("presolve", "off")
    base_lo, base_hi = np.array(inst.lo, float), np.array(inst.hi, float)
    cols = np.arange(inst.n, dtype=np.int32)
    b_vec, c_vec, a_mat = np.array(inst.rhs, float), np.array(inst.c, float), inst.dense.astype(float)
    gain = np.ones((2, inst.n))  # running estimate of bound gain per unit, down / up
    seen = np.ones((2, inst.n))

    def solve(box):
        lo, hi = base_lo.copy(), base_hi.copy()
        for j, (l, u) in box.items():
            lo[j], hi[j] = l, u
        h.changeColsBounds(inst.n, cols, lo, hi)
        h.run()
        if h.getModelStatus() == highspy.HighsModelStatus.kInfeasible:
            got = h.getDualRay()
            ray = np.array(got[2]) if got[1] else None
            if ray is not None:
                for sgn in (1, -1):
                    r = np.maximum(sgn * ray, 0)
                    if r.max(initial=0) > 0:
                        r = r / r.max()
                        d = -(r @ a_mat)
                        if r @ b_vec + np.minimum(d * lo, d * hi).sum() > 1e-6:
                            return None, None, {"ray": _quantise(r, S)}
        sol = h.getSolution()
        y = np.maximum(np.array(sol.row_dual), 0)
        d = c_vec - y @ a_mat
        val = y @ b_vec + np.minimum(d * lo, d * hi).sum()
        return val, np.array(sol.col_value), {"y": _quantise(y, S)}

    n_leaves, end = len(leaves), time.time() + seconds
    while heap and time.time() < end and n_leaves < max_leaves:
        _, _, node, box = heapq.heappop(heap)
        val, x, _ = solve(box)
        if val is None:
            continue
        frac = np.abs(x - np.round(x))
        if frac.max() < 1e-6:
            free = [j for j in range(inst.n) if box.get(j, (inst.lo[j], inst.hi[j]))[0] < box.get(j, (inst.lo[j], inst.hi[j]))[1]]
            if not free:
                continue
            j = free[0]
            k = min(int(round(x[j])), box.get(j, (inst.lo[j], inst.hi[j]))[1] - 1)
        else:
            f = x - np.floor(x)
            score = np.where(frac > 1e-6, np.maximum(gain[0] / seen[0] * f, 1e-6) * np.maximum(gain[1] / seen[1] * (1 - f), 1e-6), -1)
            j = int(score.argmax())
            best = -1.0
            for i in np.argsort(-score)[:probe] if probe else ():
                if score[i] < 0 or time.time() > end:
                    break
                if min(seen[0, i], seen[1, i]) <= trust:
                    lo, hi = box.get(i, (inst.lo[i], inst.hi[i]))
                    for side, rng in ((0, (lo, int(np.floor(x[i])))), (1, (int(np.floor(x[i])) + 1, hi))):
                        v = solve({**box, int(i): rng})[0]
                        gain[side, i] += (max(v - val, 0) if v is not None else cutoff - val) / max(f[i] if side == 0 else 1 - f[i], 1e-3)
                        seen[side, i] += 1
                s = max(gain[0, i] / seen[0, i] * f[i], 1e-6) * max(gain[1, i] / seen[1, i] * (1 - f[i]), 1e-6)
                if s > best:
                    best, j = s, int(i)
            k = int(np.floor(x[j]))
        lo, hi = box.get(j, (inst.lo[j], inst.hi[j]))
        kids = []
        for side, rng in ((0, (lo, k)), (1, (k + 1, hi))):
            kid_box = {**box, j: rng}
            v, _, leaf = solve(kid_box)
            if v is not None:
                dist = (x[j] - k) if side == 0 else (k + 1 - x[j])
                gain[side, j] += max(v - val, 0) / max(dist, 1e-3)
                seen[side, j] += 1
                if v < cutoff - 1 + 1e-6:
                    heapq.heappush(heap, (v, next(tick), leaf, kid_box))
            kids.append(leaf)
        node.clear()
        node.update({"j": j, "k": k, "l": kids[0], "r": kids[1]})
        n_leaves += 1
    out = {"tree": tree}
    return out if check_certificate(inst, out) >= check_certificate(inst, cert) else cert
