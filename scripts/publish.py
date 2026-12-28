"""Audit a validator's finished batches and write a summary for the demo page, plus the address miners should use.

    python scripts/publish.py --archive DIR --out DIR --validator https://... --ours 0 1 2
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pincer.audit import audit, same_weights  # noqa: E402
from pincer.chain import Chain  # noqa: E402

KEEP = 40


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--archive", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--validator", nargs="*", default=[])
    p.add_argument("--ours", nargs="*", type=int, default=[0])
    p.add_argument("--network", default="test")
    p.add_argument("--netuid", type=int, default=811)
    a = p.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    chain = Chain(a.network, a.netuid)
    files = sorted(Path(a.archive).glob("*.json.gz"), key=lambda f: int(f.name.split(".")[0]))
    old = json.loads((out / "summary.json").read_text()) if (out / "summary.json").exists() else {"batches": [], "first": None}
    known, live, rows = {b["start"]: b for b in old["batches"]}, chain.weights_of(0), []
    for f in files[-KEEP:]:
        start = int(f.name.split(".")[0])
        if start not in known:
            d = audit(f.read_bytes(), chain.hash)  # nothing is published that does not check out
            known[start] = {**d, "weights": {str(k): v for k, v in d["weights"].items()},
                            "opened": dt.datetime.fromtimestamp(chain.time(start), dt.timezone.utc).isoformat(timespec="minutes")}
        w = {int(k): v for k, v in known[start]["weights"].items()}
        rows.append({**known[start], "in_force": same_weights(w, live)})
    (out / "validators").write_text(json.dumps(a.validator))
    (out / "summary.json").write_text(json.dumps({
        "netuid": a.netuid, "ours": a.ours, "uids": len(chain.neurons()), "count": len(files),
        "first": old["first"] or (rows[0]["opened"] if rows else None), "batches": rows}))
    (out / "README.md").write_text("Written by `scripts/publish.py` from the testnet validator. Check it with `pincer audit`.\n")
    print(json.dumps({"batches": len(files), "newest": rows[-1]["start"] if rows else None, "in_force": [r["start"] for r in rows if r["in_force"]]}))


if __name__ == "__main__":
    main()
