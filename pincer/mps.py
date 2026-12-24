"""Read an MPS file, the format every solver can write.

Covers integer models with finite bounds, which is what the checker accepts. Decimal
coefficients are scaled to whole numbers row by row. Anything else is refused with a reason.
"""
from __future__ import annotations

from fractions import Fraction
from math import lcm

from .model import Instance


class Unsupported(ValueError):
    pass


def read_mps(text: str) -> tuple[Instance, dict]:
    """Return the instance and what is needed to translate back: names, objective scale and offset."""
    section, sense, integer = "", {}, False
    name, objective, maximise = "model", None, False
    cols: dict[str, dict[str, Fraction]] = {}
    is_int, rhs, ranges, lo, hi = {}, {}, {}, {}, {}
    for raw in text.splitlines():
        if not raw.strip() or raw.startswith("*"):
            continue
        f = raw.split()
        if not raw[0].isspace():
            section = f[0].upper()
            if section == "NAME":
                name = f[1] if len(f) > 1 else name
            elif section == "OBJSENSE" and len(f) > 1:
                maximise = f[1].upper().startswith("MAX")
            elif section not in ("ROWS", "COLUMNS", "RHS", "RANGES", "BOUNDS", "OBJSENSE", "ENDATA"):
                raise Unsupported(f"section {section} is not supported")
            continue
        if section == "OBJSENSE":
            maximise = f[0].upper().startswith("MAX")
        elif section == "ROWS":
            kind, row = f[0].upper(), f[1]
            if kind == "N":
                objective = objective or row
            sense[row] = kind
        elif section == "COLUMNS":
            if "'MARKER'" in f:
                integer = "'INTORG'" in f
                continue
            cols.setdefault(f[0], {})
            is_int[f[0]] = integer
            for r, v in zip(f[1::2], f[2::2]):
                cols[f[0]][r] = Fraction(v)
        elif section in ("RHS", "RANGES"):
            pairs = f[1:] if len(f) % 2 else f
            (rhs if section == "RHS" else ranges).update({r: Fraction(v) for r, v in zip(pairs[::2], pairs[1::2])})
        elif section == "BOUNDS":
            kind, col = f[0].upper(), f[2] if len(f) > 3 or f[0].upper() in ("BV", "FR", "MI", "PL") and len(f) > 2 else f[1]
            v = Fraction(f[-1]) if kind in ("UP", "LO", "FX", "UI", "LI") else None
            if kind in ("UI", "LI", "BV"):
                is_int[col] = True
            if kind == "BV":
                lo[col], hi[col] = Fraction(0), Fraction(1)
            elif kind in ("UP", "UI"):
                hi[col] = v
            elif kind in ("LO", "LI"):
                lo[col] = v
            elif kind == "FX":
                lo[col] = hi[col] = v
            elif kind in ("FR", "MI"):
                lo[col] = None

    names = list(cols)
    loose = [n for n in names if not is_int[n]]
    if loose:
        raise Unsupported(f"{len(loose)} variables are continuous, for example {loose[0]}; the checker needs whole-number variables")
    lows, highs = [], []
    for n in names:
        a, b = lo.get(n, Fraction(0)), hi.get(n)
        if b is None and n not in lo:
            b = Fraction(1)  # MPS default for integer columns without bounds
        if a is None or b is None:
            raise Unsupported(f"variable {n} has no finite range")
        lows.append(-(-a.numerator // a.denominator))
        highs.append(b.numerator // b.denominator)

    def whole(values: list[Fraction]) -> tuple[list[int], int]:
        k = lcm(*(v.denominator for v in values)) if values else 1
        return [int(v * k) for v in values], k

    at = {n: j for j, n in enumerate(names)}
    by_row: dict[str, list[tuple[int, Fraction]]] = {r: [] for r in sense}
    for n, col in cols.items():
        for r, v in col.items():
            if v:
                by_row[r].append((at[n], v))
    cost = [cols[n].get(objective, Fraction(0)) for n in names]
    c, scale = whole([-v for v in cost] if maximise else cost)
    rows, b = [], []

    def ge(row, bound):
        ints, _ = whole([v for _, v in row] + [bound])
        rows.append(tuple((j, a) for (j, _), a in zip(row, ints)))
        b.append(ints[-1])

    for r, kind in sense.items():
        if kind == "N":
            continue
        row, v = by_row[r], rhs.get(r, Fraction(0))
        low = high = None
        if kind in "GE":
            low = v
        if kind in "LE":
            high = v
        if r in ranges:
            w = ranges[r]
            if kind == "G":
                high = v + abs(w)
            elif kind == "L":
                low = v - abs(w)
            else:
                low, high = (v, v + w) if w >= 0 else (v + w, v)
        if low is not None:
            ge(row, low)
        if high is not None:
            ge([(j, -a) for j, a in row], -high)
    inst = Instance(name, "customer", tuple(c), tuple(lows), tuple(highs), tuple(rows), tuple(b))
    inst.validate()
    return inst, {"names": names, "scale": scale, "maximise": maximise, "offset": -rhs.get(objective, Fraction(0))}


def value(meta: dict, v: int) -> float:
    """Turn a scaled cost back into the customer's own units."""
    x = Fraction(v, meta["scale"])
    return float((-x if meta["maximise"] else x) + meta["offset"])
