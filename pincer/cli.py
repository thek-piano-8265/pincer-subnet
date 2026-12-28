"""Command line.

    pincer solve model.mps --seconds 30     solve on this machine and write an answer with its proof
    pincer verify answer.json               check an answer
    pincer validator|miner ...              run a node
    pincer audit                            redo the batches published from testnet
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from .check import Rejected, check_certificate, check_solution
from .generate import draw
from .model import Instance
from .wire import flatten, unflatten


# Where the testnet validator's current address is published.
PUBLISHED = "https://raw.githubusercontent.com/thek-piano-8265/pincer-subnet/live"


def answer(inst: Instance, x: list[int], cert: dict) -> dict:
    return {"problem": inst.to_dict(), "solution": x, "proof": flatten(cert)}


def solve(a) -> int:
    from .mps import Unsupported, read_mps, value
    from .solvers import free_answer, press_down, press_up

    meta = None
    try:
        if a.model.startswith("demo:"):
            _, seed, i = a.model.split(":")
            inst = draw(seed, int(i))
        else:
            inst, meta = read_mps(Path(a.model).read_text())
    except (Unsupported, ValueError) as e:
        print(f"cannot take this model: {e}", file=sys.stderr)
        return 2
    show = (lambda v: f"{value(meta, v):g}") if meta else str
    x, cert = free_answer(inst)
    u0, l0 = check_solution(inst, x), check_certificate(inst, cert)
    print(f"{inst.name}: {inst.n} variables, {inst.m} constraints")
    print(f"free answer   cost {show(u0)}, proven bound {show(l0)}")
    x = press_down(inst, x, a.seconds * 0.4)
    cert = press_up(inst, cert, check_solution(inst, x), a.seconds * 0.6)
    u, low = check_solution(inst, x), check_certificate(inst, cert)
    print(f"now           cost {show(u)}, proven bound {show(low)}" + ("   optimal" if u == low else ""))
    if u0 > l0:
        print(f"gap closed    {100 * (1 - (u - low) / (u0 - l0)):.0f}%")
    doc = answer(inst, x, cert)
    if meta:
        doc["units"] = {"scale": meta["scale"], "offset": str(meta["offset"]), "maximise": meta["maximise"]}
    Path(a.out).write_text(json.dumps(doc, separators=(",", ":")))
    print(f"wrote {a.out}. Check it with: python verify.py {a.out}")
    return 0


def verify(a) -> int:
    doc = json.loads(Path(a.answer).read_text())
    try:
        inst = Instance.from_dict(doc["problem"])
        u, low = check_solution(inst, doc["solution"]), check_certificate(inst, unflatten(doc["proof"]))
    except (Rejected, KeyError, ValueError, TypeError) as e:
        print(f"REJECTED: {e}")
        return 1
    print(f"cost {u}, proven bound {low}" + (": optimal" if u == low else f": at most {u - low} from the best possible"))
    return 0


def node(a) -> int:
    import bittensor as bt

    from .batch import Config
    from .chain import Chain
    from .net import Shelf
    from .validator import Validator, json_log

    w = bt.Wallet(a.wallet, a.hotkey)
    chain, shelf = Chain(a.network, a.netuid, w), Shelf(a.port)
    if a.ip:
        chain.serve(a.ip, a.port)
    cfg, peers = Config(), list(a.validators or ())
    if a.cmd == "miner" and not peers:
        peers += published()
        print("validators:", *(peers or ["none found; give one with --validators"]), flush=True)
    if a.cmd == "validator":
        run = Validator(chain, shelf, cfg, owner_uid=a.owner_uid, log=json_log(a.log), peers=tuple(peers), archive=a.archive).run_batch
    else:
        from .miner import Miner
        run = Miner(chain, shelf, w.hotkey.ss58_address, cfg, peers, a.role, effort=a.effort, find=None if a.validators else published).run_batch
    while True:
        if a.cmd == "miner" and not a.validators:
            peers[:] = published() or peers  # a testnet validator may have moved
        try:
            run()
        except Exception as e:  # a node outlives one bad batch
            print(f"batch failed: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
            time.sleep(15)
            try:
                chain.connect()
            except Exception as e:  # still down; the next batch will tell
                print(f"no chain: {type(e).__name__}: {e}", file=sys.stderr, flush=True)


def published() -> list[str]:
    from .net import get

    raw = get(PUBLISHED, "validators", 15)
    return [str(v) for v in json.loads(raw)] if raw else []


def audit(a) -> int:
    from .audit import Mismatch, audit as redo, same_weights
    from .chain import Chain
    from .net import get

    at, listed = next(((v, raw) for v in ([a.validator] if a.validator else published()) if (raw := get(v, "batches", 15))), (None, None))
    if listed is None:
        print("no validator answers", file=sys.stderr)
        return 2
    chain, bad, live = Chain(a.network, a.netuid), 0, None
    if a.uid is not None:
        live = chain.weights_of(a.uid)
    for start in json.loads(listed)[-a.last:]:
        raw = get(at, f"batch/{start}", 90)
        try:
            if raw is None:
                raise Mismatch("the record is gone")
            d = redo(raw, chain.hash)
        except (Mismatch, Rejected, KeyError, TypeError, ValueError) as e:
            bad += 1
            print(f"batch {start}: DOES NOT MATCH: {e}")
            continue
        pay = ", ".join(f"uid {u} {w / 65535:.3f}" for u, w in sorted(d["weights"].items()))
        print(f"batch {start}: {len(d['paid'])} paid steps check out; {pay}" + ("  <- in force on chain now" if live and same_weights(d["weights"], live) else ""))
    return 1 if bad else 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="pincer", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    q = sub.add_parser("solve")
    q.add_argument("model", help="an .mps file, or demo:SEED:INDEX")
    q.add_argument("--seconds", type=float, default=30)
    q.add_argument("--out", default="answer.json")
    q.set_defaults(fn=solve)
    q = sub.add_parser("verify")
    q.add_argument("answer")
    q.set_defaults(fn=verify)
    for name in ("validator", "miner"):
        q = sub.add_parser(name)
        q.add_argument("--network", default="test")
        q.add_argument("--netuid", type=int, required=True)
        q.add_argument("--wallet", default="default")
        q.add_argument("--hotkey", default="default")
        q.add_argument("--port", type=int, default=8091)
        q.add_argument("--ip", help="public address to announce on chain")
        q.add_argument("--validators", nargs="*", metavar="ADDRESS", help="validators to work with, as HOST:PORT or a URL; miners use the published list if left out")
        if name == "miner":
            q.add_argument("--role", choices=("solution", "proof", "both"), default="both")
            q.add_argument("--effort", type=float, default=0.6, help="share of each round spent computing")
        else:
            q.add_argument("--owner-uid", type=int, default=0)
            q.add_argument("--log", default="validator.jsonl")
            q.add_argument("--archive", metavar="DIR", help="keep a record of every batch here")
        q.set_defaults(fn=node)
    q = sub.add_parser("audit")
    q.add_argument("validator", nargs="?", help="HOST:PORT or a URL; the published testnet validator if left out")
    q.add_argument("--network", default="test")
    q.add_argument("--netuid", type=int, default=811)
    q.add_argument("--last", type=int, default=5)
    q.add_argument("--uid", type=int, default=0, help="compare with the weights this validator has on chain")
    q.set_defaults(fn=audit)
    a = p.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
