"""Run the whole subnet on a local chain: create it, register everybody, run batches, print emissions.

    docker run -d --name pincer_chain -p 127.0.0.1:9944:9944 ghcr.io/raofoundation/subtensor-localnet:devnet
    python scripts/localnet.py --network ws://127.0.0.1:9944 --batches 3

Cast: two honest validators and one that only copies the public weights of the others; two solution
miners, two proof miners, one that resubmits what was public last round, one that lies.
Keys are derived from public development seeds. Never use them on a real network.
"""
from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import os
import socket
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import bittensor as bt  # noqa: E402
from bittensor.keyfiles import Keypair  # noqa: E402

from pincer.batch import Config, open_books, part, seal  # noqa: E402
from pincer.chain import Chain  # noqa: E402
from pincer.miner import Miner, catch_up  # noqa: E402
from pincer.net import Shelf, get  # noqa: E402
from pincer.validator import Validator, json_log  # noqa: E402

CAST = ["val-1", "val-2", "val-copy", "sol-1", "sol-2", "proof-1", "proof-2", "copycat", "liar"]
PORT = 18100


def own_ip() -> str:
    """The chain refuses loopback addresses, so serve on this machine's LAN address."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect(("10.255.255.255", 1))  # sends nothing; only picks an interface
        return s.getsockname()[0]


def wallet(name: str, tag: str):
    cold, hot = Keypair.create_from_uri(f"//Pincer{tag}//{name}"), Keypair.create_from_uri(f"//Pincer{tag}//{name}//hot")
    return SimpleNamespace(coldkey=cold, coldkeypub=cold, hotkey=hot, name=name)


def run_dishonest(name, chain, shelf, hk, cfg, validators, start):
    """copycat: hands in last round's public answers. liar: claims bounds it cannot prove."""
    sched = cfg.schedule(start)
    chain.wait(start + 1)
    books = open_books(chain.hash(start), cfg)
    for r in range(cfg.rounds):
        time.sleep(cfg.length * cfg.block_time * 0.3)
        if name == "copycat":
            catch_up(books, get(validators[0], "book"), start)
            parts = {i: part(b.x, b.upper, b.cert, b.lower) for i, b in enumerate(books)}
        else:
            parts = {i: part(b.x, b.lower, b.cert, b.upper) for i, b in enumerate(books)}
        left = (sched.close(r) - chain.block()) * cfg.block_time
        chain.anchor(shelf.put(seal(hk, start, r, parts, left + cfg.seal_margin)))
        chain.wait(sched.close(r) + 1)


def actor(name, tag, network, netuid, cfg, first, batches, out):
    os.nice(5)
    w = wallet(name, tag)
    chain, shelf = Chain(network, netuid, w, cfg.block_time), Shelf(PORT + CAST.index(name))
    addr = lambda n: f"127.0.0.1:{PORT + CAST.index(n)}"  # noqa: E731  (same machine)
    log, hk = json_log(f"{out}/{name}.jsonl"), w.hotkey.ss58_address
    for k in range(batches):
        start = first + k * cfg.period
        try:
            if name in ("val-1", "val-2"):
                peer = addr("val-2" if name == "val-1" else "val-1")
                Validator(chain, shelf, cfg, log=log, peers=(peer,)).run_batch(start)
            elif name == "val-copy":
                chain.wait(start + cfg.period - 2)
                rows = dict(chain.s.query_map(("SubtensorModule", "Weights"), [netuid]))
                stale = next((dict(v) for u, v in rows.items() if int(u) == 1 and v), {0: 65535})
                chain.set_weights({int(u): int(x) for u, x in stale.items()})
                log({"event": "copied", "weights": stale})
            elif name in ("copycat", "liar"):
                run_dishonest(name, chain, shelf, hk, cfg, [addr("val-1")], start)
            else:
                role = "solution" if name.startswith("sol") else "proof"
                Miner(chain, shelf, hk, cfg, [addr("val-1"), addr("val-2")], role, seed=int(name[-1])).run_batch(start)
        except Exception as e:  # keep the other batches alive, but say so
            log({"event": "error", "error": f"{type(e).__name__}: {e}"[:400]})
    chain.wait(first + batches * cfg.period + 80)  # keep serving envelopes until the last round is settled


def send(s, intent, w, done=lambda: False):
    """Submit until it lands. The pool of a young local chain drops the odd shielded transaction."""
    for _ in range(5):
        res = s.execute(intent, w)
        if res.success or done():
            return
        time.sleep(2)
        if done():
            return
    raise SystemExit(f"setup failed: {res}")


def setup(network: str, tag: str) -> int:
    s = bt.Subtensor(network)
    alice, owner = Keypair.create_from_uri("//Alice"), wallet("owner", tag)
    for n in ["owner", *CAST]:
        to = wallet(n, tag).coldkey.ss58_address
        send(s, bt.Transfer(dest_ss58=to, amount_tao=20_000 if n == "owner" else 3_000), alice, lambda: s.read("balance", coldkey_ss58=to).tao > 0)

    def mine():
        return [int(k) for k, v in s.query_map(("SubtensorModule", "SubnetOwner")) if str(v) == owner.coldkey.ss58_address]

    send(s, bt.RegisterSubnet(hotkey_ss58=owner.hotkey.ss58_address), owner, mine)
    netuid = mine()[0]
    send(s, bt.StartCall(netuid=netuid), owner)
    # Only here: a local chain does not keep up with the drand beacon, so sealed weights expire unopened.
    send(s, bt.SetHyperparameter(netuid=netuid, name="commit_reveal_weights_enabled", value=0), owner)
    for n in CAST:  # one at a time, in a fixed order, so uids are predictable
        w = wallet(n, tag)
        hk = w.hotkey.ss58_address
        send(s, bt.BurnedRegister(netuid=netuid, hotkey_ss58=hk), w, lambda: hk in [k for _, k, _ in Chain(network, netuid, pace=0.25).neurons()])

    def finish(i: int) -> None:
        w = wallet(CAST[i], tag)
        c = Chain(network, netuid, w, 0.25)
        if w.name.startswith("val"):
            send(c.s, bt.AddStake(hotkey_ss58=w.hotkey.ss58_address, netuid=netuid, amount_tao=1000, slippage_protection=False), w)
        c.serve(own_ip(), PORT + i)

    with ThreadPoolExecutor(len(CAST)) as ex:
        list(ex.map(finish, range(len(CAST))))
    return netuid


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--network", default="ws://127.0.0.1:9944")
    a.add_argument("--batches", type=int, default=2)
    a.add_argument("--length", type=int, default=80)
    a.add_argument("--rounds", type=int, default=3)
    a.add_argument("--out", default="runs/localnet")
    a = a.parse_args()
    os.makedirs(a.out, exist_ok=True)
    tag = str(int(time.time()))
    netuid = setup(a.network, tag)
    s = bt.Subtensor(a.network)
    b0, t0 = s.block, time.time()
    time.sleep(8)
    pace = (time.time() - t0) / max(1, s.block - b0)
    cfg = Config(problems=3, rounds=a.rounds, length=a.length, gap=40, block_time=pace, seal_margin=3.0, seal_window=20.0, small=True)
    first = cfg.next_start(s.block + 40)
    print(json.dumps({"netuid": netuid, "block_time": round(pace, 3), "first": first, "period": cfg.period}), flush=True)
    procs = [mp.Process(target=actor, args=(n, tag, a.network, netuid, cfg, first, a.batches, a.out)) for n in CAST]
    [p.start() for p in procs]
    [p.join() for p in procs]
    chain = Chain(a.network, netuid, pace=pace)
    chain.wait(chain.block() + 30)  # let the last sealed weights open and an epoch run
    names = {wallet(n, tag).hotkey.ss58_address: n for n in ["owner", *CAST]}
    vec = lambda item: [int(v) for v in s.query(("SubtensorModule", item), [netuid])]  # noqa: E731
    inc, div = vec("Incentive"), vec("Dividends")
    summary = {"netuid": netuid, "block": s.block, "uids": [
        {"uid": u, "name": names.get(hk, "?"), "hotkey": hk, "incentive": inc[u] if u < len(inc) else 0, "dividends": div[u] if u < len(div) else 0}
        for u, hk, _ in chain.neurons()]}
    Path(a.out, "summary.json").write_text(json.dumps(summary, indent=1))
    for row in summary["uids"]:
        print(f"uid {row['uid']}  {row['name']:9s} incentive {row['incentive'] / 65535:.3f}  dividends {row['dividends'] / 65535:.3f}")


if __name__ == "__main__":
    mp.set_start_method("spawn")
    main()
