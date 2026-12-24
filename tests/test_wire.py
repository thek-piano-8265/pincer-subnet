import gzip

import pytest

from pincer.check import Rejected, check_certificate
from pincer.generate import depots
from pincer.solvers import free_answer, press_up
from pincer.wire import flatten, pack, unflatten, unpack


def test_round_trip_keeps_the_bound():
    inst = depots("w", 5, 8)
    x, cert = free_answer(inst)
    cert = press_up(inst, cert, 10**6, 1.0)
    back = unflatten(unpack(pack(flatten(cert))))
    assert back == cert and check_certificate(inst, back) == check_certificate(inst, cert)
    assert pack({"b": 1, "a": 2}) == pack({"a": 2, "b": 1})


@pytest.mark.parametrize("raw", [b"", b"junk", gzip.compress(b"{"), gzip.compress(b"[" * 10**6),
                                 gzip.compress(b"0" * (65 << 20)), pack([1])[:-9], gzip.compress(b"\xff\xfe")],
                         ids=["empty", "junk", "bad json", "deep nesting", "gzip bomb", "cut short", "not utf8"])
def test_hostile_bytes_are_rejected(raw):
    with pytest.raises(Rejected):
        unpack(raw)


@pytest.mark.parametrize("flat", [None, [], [[0, 1]], [{}, {}], [[0, 1], {}], [[0]], ["x"], [{}] * 50_000])
def test_hostile_trees_are_rejected(flat):
    with pytest.raises(Rejected):
        unflatten(flat)
