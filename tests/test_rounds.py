import random
from fractions import Fraction

import pytest

from pincer.attacks import table
from pincer.check import check_certificate, check_solution
from pincer.generate import draw, visits
from pincer.rounds import Book, Entry, Schedule, order_split, weights
from pincer.solvers import _mip, free_answer, press_down, press_up


@pytest.fixture(scope="module")
def solved():
    inst = visits("t", 5, 20)
    _, c0 = free_answer(inst, nodes=1)
    x0 = _mip(inst, mip_max_improving_sols=1)  # a poor start, so there is ground to cover
    x1 = press_down(inst, x0, 2.0)
    c1 = press_up(inst, c0, check_solution(inst, x1), 2.0)
    return inst, x0, c0, x1, c1


def e(who, anchor=1, x=None, cert=None):
    inst = visits("t", 5, 20)
    return Entry(who, f"d-{who}", anchor, x, x and check_solution(inst, x), cert, cert and check_certificate(inst, cert))


def test_pays_for_ground_covered_and_never_more_than_one(solved):
    inst, x0, c0, x1, c1 = solved
    b = Book(inst, x0, c0)
    b.settle(0, [e("s", x=x1), e("p", cert=c1)], "beacon")
    gain = (check_solution(inst, x0) - b.upper) + (b.lower - check_certificate(inst, c0))
    assert gain > 0 and sum(p.amount for p in b.payments) == Fraction(gain, b.gap0) <= 1


def test_copy_earns_nothing(solved):
    inst, x0, c0, x1, c1 = solved
    b = Book(inst, x0, c0)
    b.settle(0, [e("s", x=x1), e("p", cert=c1)], "beacon")
    assert b.settle(1, [e("copycat", x=x1, cert=c1)], "beacon") == []


def test_same_answer_from_five_hotkeys_is_paid_once(solved):
    inst, x0, c0, x1, _ = solved
    one, five = Book(inst, x0, c0), Book(inst, x0, c0)
    one.settle(0, [e("s", x=x1)], "b")
    five.settle(0, [e(f"s{i}", x=x1) for i in range(5)], "b")
    assert sum(p.amount for p in one.payments) == sum(p.amount for p in five.payments)


def test_earlier_anchor_wins_a_tie_and_entry_order_does_not_matter(solved):
    inst, x0, c0, x1, _ = solved
    entries = [e("late", 9, x=x1), e("early", 3, x=x1), e("mid", 5, x=x1)]
    for _ in range(4):
        random.shuffle(entries)
        b = Book(inst, x0, c0)
        assert b.settle(0, entries, "b")[0].hotkey == "early"


def test_bad_entry_is_logged_and_does_not_block_the_others(solved):
    inst, x0, c0, x1, c1 = solved
    b = Book(inst, x0, c0)
    lies = [Entry("liar", "d", 0, [0] * inst.n, 0, {"tree": {"ray": []}}, 10**6), Entry("boaster", "d", 0, x1, 1, c0, 10**6)]
    paid = b.settle(0, [*lies, e("s", x=x1)], "b")
    assert [p.hotkey for p in paid] == ["s"]
    assert sorted(w for _, w, _ in b.rejected) == ["boaster", "boaster", "liar", "liar"]


def test_checking_stops_at_the_first_claim_that_holds(solved, monkeypatch):
    inst, x0, c0, x1, _ = solved
    from pincer import rounds
    calls = []
    b = Book(inst, x0, c0)
    monkeypatch.setattr(rounds, "check_solution", lambda i, x: calls.append(1) or check_solution(i, x))
    b.settle(0, [e(f"m{i}", x=x1) for i in range(200)], "b")
    assert len(calls) == 1


def test_weights_fill_u16_and_the_rest_goes_to_the_owner(solved):
    inst, x0, c0, x1, _ = solved
    b = Book(inst, x0, c0)
    b.settle(1, [e("s", x=x1)], "b")
    w = weights([b], {"s": 7}, owner_uid=0)
    assert sum(w.values()) == 65535 and w[7] == int(b.payments[0].amount * 65535) and w[0] > 0
    assert weights([b], {}, 0) == {0: 65535}


def test_ordering_from_yourself_cannot_make_money(solved):
    inst, x0, c0, x1, c1 = solved
    b = Book(inst, x0, c0)
    b.settle(0, [e("me", x=x1, cert=c1)], "b")
    pay, refund = order_split(b, 10**9)
    assert sum(pay.values()) + refund == 10**9 and refund >= 0


def test_schedule_edges():
    s = Schedule(100, rounds=2, length=10)
    assert [s.round_of(b) for b in (100, 101, 110, 111, 120, 121)] == [None, 0, 0, 1, 1, None]
    assert s.end == 120


def test_generation_is_pinned():
    assert [draw("genesis", i).id for i in range(3)] == [draw("genesis", i).id for i in range(3)]


def test_only_pincer_survives_every_attack():
    t = table()
    assert all(v <= 1 + 1e-9 for v in t["pincer"].values()) and t["pincer"]["copy"] == 0
    assert t["pincer"]["free answer"] == 0
    assert t["quality share"]["copy"] > 0.3 and t["quality share"]["five hotkeys"] > 1.3
    assert t["leader takes round"]["free answer"] > 0.4
    assert t["log of gap"]["drip"] > 1.1 and t["log of gap"]["wait"] > 1.1
