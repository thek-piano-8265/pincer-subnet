"""How submissions travel: canonical bytes, flat proof trees, hard size limits.

A proof tree is sent as a flat preorder list, so a hostile sender cannot blow the
parser's stack with a million nested brackets.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import zlib

from .check import MAX_LEAVES, Rejected

MAX_WIRE = 16 << 20
MAX_PLAIN = 64 << 20


def flatten(cert: dict) -> list:
    out, stack = [], [cert["tree"]]
    while stack:
        node = stack.pop()
        if "j" in node:
            out.append([node["j"], node["k"]])
            stack += [node["r"], node["l"]]
        else:
            out.append(node)
    return out


def unflatten(flat: list) -> dict:
    if not isinstance(flat, list) or not 0 < len(flat) <= 2 * MAX_LEAVES:
        raise Rejected("proof tree is empty or too large")
    root: dict = {}
    slots = [(root, "tree")]
    for item in flat:
        if not slots:
            raise Rejected("proof tree has trailing nodes")
        parent, side = slots.pop()
        if isinstance(item, list):
            if len(item) != 2:
                raise Rejected("bad split")
            node = {"j": item[0], "k": item[1]}
            slots += [(node, "r"), (node, "l")]
        elif isinstance(item, dict):
            node = item
        else:
            raise Rejected("bad node")
        parent[side] = node
    if slots:
        raise Rejected("proof tree is cut short")
    return root


def pack(obj) -> bytes:
    return gzip.compress(json.dumps(obj, separators=(",", ":"), sort_keys=True).encode(), 6, mtime=0)


def unpack(raw: bytes):
    """Inverse of ``pack`` for untrusted bytes: bounded output, never raises anything but Rejected."""
    try:
        d = zlib.decompressobj(31)
        plain = d.decompress(raw, MAX_PLAIN)
        if d.unconsumed_tail or not d.eof:
            raise Rejected("payload too large or cut short")
        return json.loads(plain)
    except Rejected:
        raise
    except (zlib.error, ValueError, RecursionError, MemoryError) as e:
        raise Rejected(f"unreadable payload: {type(e).__name__}") from None


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()
