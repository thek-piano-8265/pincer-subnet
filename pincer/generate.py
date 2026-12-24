"""Synthetic instances, derived from a seed nobody can know in advance.

The seed is a block hash (see ``rounds.py``). Generation uses SHA-256 in counter
mode rather than a library RNG, so it cannot drift between Python or NumPy versions.
"""
from __future__ import annotations

import hashlib

from .model import Instance


class Stream:
    def __init__(self, seed: str):
        self.seed, self.i = seed.encode(), 0

    def randint(self, a: int, b: int) -> int:
        """Uniform integer in [a, b] (64-bit draw; bias below 2**-40 at our ranges)."""
        h = hashlib.sha256(self.seed + self.i.to_bytes(8, "big")).digest()
        self.i += 1
        return a + int.from_bytes(h[:8], "big") % (b - a + 1)


def visits(seed: str, carers: int = 8, jobs: int = 40) -> Instance:
    """Home-care day plan: every visit gets one carer, no carer runs over hours.

    x[w, j] = 1 if carer w takes visit j. Costs fall as time on the job rises
    (a slower, closer carer is cheaper to send), which is what makes it hard.
    """
    r = Stream(f"visits:{seed}")
    t = [[r.randint(10, 60) for _ in range(jobs)] for _ in range(carers)]
    cost = [[70 - t[w][j] + r.randint(-6, 6) for j in range(jobs)] for w in range(carers)]
    v = lambda w, j: w * jobs + j  # noqa: E731
    rows, rhs = [], []
    for j in range(jobs):
        rows.append(tuple((v(w, j), 1) for w in range(carers)))
        rhs.append(1)
    for w in range(carers):
        rows.append(tuple((v(w, j), -t[w][j]) for j in range(jobs)))
        rhs.append(-(sum(t[w]) * 8 // (10 * carers)))
    n = carers * jobs
    return Instance(f"visits-{carers}x{jobs}", "visits",
                    tuple(cost[w][j] for w in range(carers) for j in range(jobs)),
                    (0,) * n, (1,) * n, tuple(rows), tuple(rhs))


def budget(seed: str, projects: int = 60, limits: int = 8) -> Instance:
    """Capital budgeting: pick projects under several budgets at once.

    x[j] = 1 means project j is dropped; we minimise the value dropped.
    """
    r = Stream(f"budget:{seed}")
    use = [[r.randint(5, 100) for _ in range(projects)] for _ in range(limits)]
    value = [sum(use[i][j] for i in range(limits)) // limits + r.randint(1, 30) for j in range(projects)]
    rows = tuple(tuple((j, use[i][j]) for j in range(projects)) for i in range(limits))
    rhs = tuple(sum(use[i]) - sum(use[i]) // 2 for i in range(limits))
    return Instance(f"budget-{limits}x{projects}", "budget", tuple(value),
                    (0,) * projects, (1,) * projects, rows, rhs)


def depots(seed: str, sites: int = 14, towns: int = 24) -> Instance:
    """Open depots and give each town exactly one, within depot capacity."""
    r = Stream(f"depots:{seed}")
    sp = [(r.randint(0, 100), r.randint(0, 100)) for _ in range(sites)]
    tp = [(r.randint(0, 100), r.randint(0, 100)) for _ in range(towns)]
    need = [r.randint(5, 30) for _ in range(towns)]
    cap = [r.randint(60, 130) for _ in range(sites)]
    open_cost = [r.randint(150, 350) for _ in range(sites)]
    x = lambda s, k: sites + s * towns + k  # noqa: E731
    c = list(open_cost)
    for s in range(sites):
        for k in range(towns):
            c.append(abs(sp[s][0] - tp[k][0]) + abs(sp[s][1] - tp[k][1]))
    rows, rhs = [], []
    for k in range(towns):
        rows.append(tuple((x(s, k), 1) for s in range(sites)))
        rhs.append(1)
    for s in range(sites):
        rows.append(((s, cap[s]),) + tuple((x(s, k), -need[k]) for k in range(towns)))
        rhs.append(0)
        for k in range(towns):
            rows.append(((s, 1), (x(s, k), -1)))
            rhs.append(0)
    n = len(c)
    return Instance(f"depots-{sites}x{towns}", "depots", tuple(c),
                    (0,) * n, (1,) * n, tuple(rows), tuple(rhs))


FAMILIES = {"visits": visits, "budget": budget, "depots": depots}


SMALL = {"visits": (6, 30), "budget": (45, 6), "depots": (10, 16)}


def draw(seed: str, index: int, small: bool = False) -> Instance:
    """The ``index``-th synthetic instance for a seed; families take turns."""
    names = sorted(FAMILIES)
    family = names[index % len(names)]
    inst = FAMILIES[family](f"{seed}:{index}", *(SMALL[family] if small else ()))
    inst.validate()
    return inst
