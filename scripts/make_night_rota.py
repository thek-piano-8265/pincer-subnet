"""Write examples/night_rota.mps: six nights, 24 nurses, a skill mix, and who may work when.

Invented data, fixed seed. x[n,d] = 1 if nurse n works night d.
"""
import hashlib
import sys
from pathlib import Path

NURSES, NIGHTS = 24, 6
NEED_HEADS, NEED_POINTS, MAX_EACH = 5, 31, 3


def rand(*key, a, b):
    h = hashlib.sha256(repr(key).encode()).digest()
    return a + int.from_bytes(h[:8], "big") % (b - a + 1)


def build(seed="ward 12"):
    skill = [rand(seed, "s", n, a=2, b=7) for n in range(NURSES)]
    pay = [[118 + 17 * skill[n] + rand(seed, "p", n, d, a=-14, b=14) + (26 if d >= 4 else 0) for d in range(NIGHTS)] for n in range(NURSES)]
    off = {(n, d) for n in range(NURSES) for d in range(NIGHTS) if rand(seed, "o", n, d, a=0, b=99) < 22}
    return skill, pay, off


def mps(seed="ward 12"):
    skill, pay, off = build(seed)
    rows, cols = [" N cost"], {}
    rhs = {}

    def row(kind, name, value):
        rows.append(f" {kind} {name}")
        rhs[name] = value

    for d in range(NIGHTS):
        row("G", f"heads{d}", NEED_HEADS)
        row("G", f"skill{d}", NEED_POINTS)
    for n in range(NURSES):
        row("L", f"max{n}", MAX_EACH)
        for d in range(NIGHTS - 2):
            row("L", f"run{n}_{d}", 2)
    for n in range(NURSES):
        for d in range(NIGHTS):
            e = [("cost", pay[n][d]), (f"heads{d}", 1), (f"skill{d}", skill[n]), (f"max{n}", 1)]
            e += [(f"run{n}_{k}", 1) for k in range(NIGHTS - 2) if k <= d <= k + 2]
            cols[f"n{n}d{d}"] = e
    out = ["* Six nights, 24 nurses. Invented data; see scripts/make_night_rota.py", "NAME night_rota", "ROWS", *rows, "COLUMNS", " m 'MARKER' 'INTORG'"]
    out += [f" {c} {r} {v}" for c, es in cols.items() for r, v in es]
    out += [" m 'MARKER' 'INTEND'", "RHS", *(f" r {n} {v}" for n, v in rhs.items()), "BOUNDS"]
    out += [f" UP b n{n}d{d} {0 if (n, d) in off else 1}" for n in range(NURSES) for d in range(NIGHTS)]
    return "\n".join([*out, "ENDATA", ""])


if __name__ == "__main__":
    Path(sys.argv[1] if len(sys.argv) > 1 else "examples/night_rota.mps").write_text(mps())
