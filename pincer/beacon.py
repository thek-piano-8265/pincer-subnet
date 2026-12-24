"""Opening sealed envelopes with the drand beacon.

The SDK can open a seal by itself, but it asks one relay at a time and a slow relay
costs twenty seconds per envelope. Here the signature of a beacon round is fetched
once, from several relays at the same time, and reused for every envelope. A relay is
not trusted: a wrong signature opens nothing.
"""
from __future__ import annotations

import json
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

import bittensor as bt
import bittensor_core as core

from .check import Rejected

CHAIN = "52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971"  # drand quicknet
RELAYS = ("https://drand.cloudflare.com", "https://api3.drand.sh", "https://api2.drand.sh", "https://api.drand.sh")
_cache: dict[int, str] = {}


class BeaconDown(RuntimeError):
    """No relay answered. That is our problem, never the miner's."""


def seal(body: bytes, seconds: float) -> bytes:
    return bytes(bt.timelock.encrypt(body, reveal_in=max(1.0, seconds)))


def opens_at(raw: bytes) -> int:
    """The beacon round that opens this envelope."""
    try:
        return bt.timelock.Timelocked.parse(raw).reveal_round
    except bt.timelock.TimelockError:
        raise Rejected("not a sealed envelope") from None


def last_round(closed: float, window: float) -> int:
    """Envelopes must open within ``window`` seconds of the closing block's own timestamp.

    The timestamp is on chain, so every validator draws the same line, and a sender
    cannot hold up a round by sealing its answer until next year.
    """
    return bt.timelock.round_at(closed + window)


def _ask(relay: str, r: int) -> str | None:
    try:
        with urllib.request.urlopen(f"{relay}/{CHAIN}/public/{r}", timeout=5) as f:
            d = json.loads(f.read(10_000))
        return d["signature"] if d["round"] == r else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def signature(r: int, patience: float = 60.0) -> str:
    if r in _cache:
        return _cache[r]
    time.sleep(max(0.0, bt.timelock.reveal_time(r).timestamp() - time.time()))
    end = time.monotonic() + patience
    while time.monotonic() < end:
        ex = ThreadPoolExecutor(len(RELAYS))
        try:
            for f in as_completed([ex.submit(_ask, relay, r) for relay in RELAYS]):
                if f.result():
                    if len(_cache) > 1000:
                        _cache.clear()
                    _cache[r] = f.result()
                    return _cache[r]
        finally:
            ex.shutdown(wait=False, cancel_futures=True)
        time.sleep(0.5)
    raise BeaconDown(f"no relay has beacon round {r}")


def open_envelope(raw: bytes, latest: int) -> bytes:
    r = opens_at(raw)
    if r > latest:
        raise Rejected("sealed past the end of the settling window")
    sig = signature(r)
    try:
        return bytes(core.decrypt_with_signature(raw, sig))
    except Exception as e:  # the binding raises bare ValueError and friends on corrupt data
        raise Rejected(f"seal does not open: {type(e).__name__}") from None
