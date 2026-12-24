"""The problem format: bounded integer programs with integer data.

    minimise    c . x
    subject to  A x >= b
                lo <= x <= hi,  x integer

Every number is a Python int, so every validator computes the same thing down
to the last digit. Nothing in this file or in ``check.py`` uses a float.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from functools import cached_property

import numpy as np

MAX_ABS = 10**6  # data limit: keeps the fast int64 path in check.py provably safe
MAX_VARS = 4000
MAX_ROWS = 2000


@dataclass(frozen=True)
class Instance:
    name: str
    family: str
    c: tuple[int, ...]
    lo: tuple[int, ...]
    hi: tuple[int, ...]
    rows: tuple[tuple[tuple[int, int], ...], ...]  # each row: ((column, coefficient), ...)
    rhs: tuple[int, ...]

    @property
    def n(self) -> int:
        return len(self.c)

    @property
    def m(self) -> int:
        return len(self.rhs)

    def validate(self) -> None:
        if not (0 < self.n <= MAX_VARS and 0 < self.m <= MAX_ROWS):
            raise ValueError("instance size out of range")
        if not (len(self.lo) == len(self.hi) == self.n and len(self.rows) == self.m):
            raise ValueError("instance vectors disagree on length")
        for v in (*self.c, *self.lo, *self.hi, *self.rhs):
            if type(v) is not int or abs(v) > MAX_ABS:
                raise ValueError("instance data must be integers within +-1e6")
        if any(a > b for a, b in zip(self.lo, self.hi)):
            raise ValueError("empty variable range")
        for row in self.rows:
            if len({j for j, _ in row}) != len(row):
                raise ValueError("repeated column in a row")
            for j, a in row:
                if type(j) is not int or type(a) is not int or not 0 <= j < self.n or abs(a) > MAX_ABS:
                    raise ValueError("bad coefficient")

    def to_dict(self) -> dict:
        return {
            "name": self.name, "family": self.family, "c": list(self.c),
            "lo": list(self.lo), "hi": list(self.hi),
            "rows": [[[j, a] for j, a in r] for r in self.rows], "rhs": list(self.rhs),
        }

    @staticmethod
    def from_dict(d: dict) -> "Instance":
        inst = Instance(
            str(d["name"]), str(d["family"]), tuple(d["c"]), tuple(d["lo"]), tuple(d["hi"]),
            tuple(tuple((j, a) for j, a in r) for r in d["rows"]), tuple(d["rhs"]),
        )
        inst.validate()
        return inst

    @cached_property
    def id(self) -> str:
        body = json.dumps(self.to_dict(), separators=(",", ":"), sort_keys=True)
        return hashlib.sha256(body.encode()).hexdigest()[:24]

    @cached_property
    def dense(self) -> np.ndarray:
        """A as an exact int64 matrix (m x n)."""
        a = np.zeros((self.m, self.n), dtype=np.int64)
        for i, row in enumerate(self.rows):
            for j, v in row:
                a[i, j] = v
        return a
