import importlib.util
import json
import random
from pathlib import Path

import pytest

from pincer.check import Rejected, check_certificate, check_solution
from pincer.cli import answer, main
from pincer.generate import budget, depots
from pincer.mps import Unsupported, read_mps, value
from pincer.solvers import free_answer, press_down, press_up
from pincer.wire import unflatten

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("standalone", ROOT / "verify.py")
standalone = importlib.util.module_from_spec(spec)
spec.loader.exec_module(standalone)


@pytest.mark.parametrize("inst", [budget("v", 25, 4), depots("v", 5, 8)], ids=["budget", "depots"])
def test_two_independent_checkers_agree_even_on_damaged_proofs(inst):
    x, cert = free_answer(inst)
    cert = press_up(inst, cert, check_solution(inst, x), 1.0)
    good = json.loads(json.dumps(answer(inst, x, cert)))
    assert standalone.verify(good)[:2] == (check_solution(inst, x), check_certificate(inst, cert))
    r, seen = random.Random(1), set()
    for _ in range(40):
        bad = json.loads(json.dumps(good))
        node = r.choice(bad["proof"])
        if isinstance(node, list):
            node[1] += r.choice([-1, 1])
        else:
            for pair in node.get("y", node.get("ray", [])):
                pair[1] = max(0, pair[1] + r.randint(-(2**19), 2**19))
        try:
            mine = check_certificate(inst, unflatten(bad["proof"]))
        except Rejected:
            mine = "rejected"
        try:
            theirs = standalone.verify(bad)[1]
        except AssertionError:
            theirs = "rejected"
        assert mine == theirs
        seen.add(mine)
    assert len(seen) > 1


def test_mps_in_proof_out(tmp_path, capsys):
    out = tmp_path / "a.json"
    assert main(["solve", str(ROOT / "examples/ward.mps"), "--seconds", "4", "--out", str(out)]) == 0
    assert "optimal" in capsys.readouterr().out
    assert main(["verify", str(out)]) == 0
    cost, bound, _ = standalone.verify(json.loads(out.read_text()))
    assert cost == bound


def test_mps_decimals_senses_and_ranges():
    text = """NAME t
OBJSENSE
    MAX
ROWS
 N z
 L cap
 E tie
COLUMNS
 m 'MARKER' 'INTORG'
 a z 1.5 cap 0.5
 a tie 1
 b z 2.25 cap 1
 b tie -1
 m 'MARKER' 'INTEND'
RHS
 r cap 4.5 tie 0
RANGES
 g tie 1
BOUNDS
 UP b a 9
 UP b b 9
ENDATA
"""
    inst, meta = read_mps(text)
    x, cert = free_answer(inst)
    x = press_down(inst, x, 0.5)
    # a in [b, b+1], a/2 + b <= 4.5: the best is a=3, b=3 or a=4, b=2 rounding down, by brute force:
    best = max(1.5 * a + 2.25 * b for a in range(10) for b in range(10) if 0.5 * a + b <= 4.5 and 0 <= a - b <= 1)
    assert value(meta, check_solution(inst, x)) == best


@pytest.mark.parametrize("line,why", [(" s0 cost 1 b0 1", "continuous"), (None, "finite range")])
def test_mps_refuses_what_the_checker_cannot_hold(line, why):
    text = (ROOT / "examples/ward.mps").read_text()
    if line:
        text = text.replace(" m 'MARKER' 'INTORG'\n", "")
    else:
        text = text.replace(" UP b s0 12", " MI b s0")
    with pytest.raises(Unsupported, match=why):
        read_mps(text)
