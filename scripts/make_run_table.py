"""Turn the logs of a local-chain run into docs/run.js and docs/LOCALNET.md. Both are generated, never edited."""
import json
from fractions import Fraction
from pathlib import Path

out = Path("runs/localnet")
summary = json.loads((out / "summary.json").read_text())
name = {u["hotkey"]: u["name"] for u in summary["uids"]}
uid = {str(u["uid"]): u["name"] for u in summary["uids"]}
logs = {v: [json.loads(line) for line in (out / f"{v}.jsonl").read_text().splitlines()] for v in ("val-1", "val-2")}


def batches(rows):
    got = []
    for r in rows:
        if r["event"] == "open":
            got.append({"start": r["start"], "problems": r["problems"], "rows": []})
        elif got:
            got[-1]["rows"].append(r)
    return got


a, b = batches(logs["val-1"]), batches(logs["val-2"])
strip = lambda q: [{k: v for k, v in r.items() if k not in ("t", "check_seconds", "block")} for r in q["rows"] if r["event"] in ("paid", "weights")]  # noqa: E731
agree = [strip(x) == strip(y) for x, y in zip(a, b)]
errors = [r for rows in logs.values() for r in rows if r["event"] in ("error", "missing")]
md = ["# A run on a local chain", "",
      f"`scripts/localnet.py` started a real Subtensor node, created subnet {summary['netuid']}, registered ten hotkeys and ran {len(a)} batches.",
      "Generated from the logs by `scripts/make_run_table.py`.", ""]
for k, q in enumerate(a):
    md += [f"## Batch {k + 1}, opened at block {q['start']}", "",
           f"Both honest validators computed the same payments and the same weights: **{'yes' if agree[k] else 'NO'}**.", "",
           "| problem | round | side | miner | from | to | paid |", "|---|---|---|---|---|---|---|"]
    md += [f"| {q['problems'][r['problem']][0]} | {r['round'] + 1} | {r['side']} | {name.get(r['hotkey'], '?')} | {r['before']} | {r['after']} | {float(Fraction(r['amount'])):.3f} |"
           for r in q["rows"] if r["event"] == "paid"]
    rej = {}
    for r in q["rows"]:
        if r["event"] == "rejected":
            key = (name.get(r["hotkey"], "?"), r["why"])
            rej[key] = rej.get(key, 0) + 1
    md += ["", *(f"Refused {n} times: {who}, {why}." for (who, why), n in rej.items())]
    for r in q["rows"]:
        if r["event"] == "weights":
            md += ["", "Weights: " + ", ".join(f"{uid[u]} {v / 65535:.3f}" for u, v in r["weights"].items()) + ". The owner's share is ground nobody covered; the chain burns it."]
    t = [r["check_seconds"] for r in q["rows"] if r["event"] == "settled"]
    md += ["", f"Slowest round to check: {max(t):.2f} s." if t else "", ""]
md += ["## What the chain paid", "", "| uid | role | incentive | dividends |", "|---|---|---|---|"]
md += [f"| {u['uid']} | {u['name']} | {u['incentive'] / 65535:.3f} | {u['dividends'] / 65535:.3f} |" for u in summary["uids"]]
md += ["", f"Errors or missing envelopes in the validators' logs: {len(errors)}.", "",
       "Two settings differ from a real network. Blocks are fast, so a round lasts seconds. Commit-reveal for weights is switched off, "
       "because a local chain does not keep up with the drand beacon and sealed weights expire unopened. Answers are still sealed with drand.", ""]
Path("docs/LOCALNET.md").write_text("\n".join(md), encoding="utf8")
q = a[-1]
paid = [{"problem": q["problems"][r["problem"]][0], "round": r["round"], "side": r["side"], "who": name.get(r["hotkey"], "?"),
         "before": r["before"], "after": r["after"], "amount": f"{float(Fraction(r['amount'])):.3f}"} for r in q["rows"] if r["event"] == "paid"]
paid.sort(key=lambda r: (r["problem"], r["round"], r["side"]))
note = (f"One batch on a local Subtensor node with two honest validators, a validator that copies, four honest miners, a copycat and a liar. "
        f"Payments are shares of the problem's gap; later rounds pay 20% less each. The copycat and the liar earned nothing.")
bad = {r["who"] for r in paid} & {"copycat", "liar"}
assert not bad, bad
Path("docs/run.js").write_text("window.RUN=" + json.dumps({"paid": paid, "note": note}) + ";\n", encoding="utf8")
print("\n".join(md))
