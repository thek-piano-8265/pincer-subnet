"""Command line.

    pincer solve model.mps --seconds 30     solve on this machine and write an answer with its proof
    pincer verify answer.json               check an answer
    pincer validator|miner ...              run a node
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .check import Rejected, check_certificate, check_solution
from .generate import draw
from .model import Instance
from .wire import flatten, unflatten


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
    cfg, peers = Config(), tuple(a.validators or ())
    if a.cmd == "validator":
        run = Validator(chain, shelf, cfg, owner_uid=a.owner_uid, log=json_log(a.log), peers=peers).run_batch
    else:
        from .miner import Miner
        run = Miner(chain, shelf, w.hotkey.ss58_address, cfg, list(peers), a.role).run_batch
    while True:
        try:
            run()
        except Exception as e:  # a node outlives one bad batch
            print(f"batch failed: {type(e).__name__}: {e}", file=sys.stderr, flush=True)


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
        q.add_argument("--validators", nargs="*", metavar="HOST:PORT", help="validators to read books and blobs from")
        if name == "miner":
            q.add_argument("--role", choices=("solution", "proof", "both"), default="both")
        else:
            q.add_argument("--owner-uid", type=int, default=0)
            q.add_argument("--log", default="validator.jsonl")
        q.set_defaults(fn=node)
    a = p.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
