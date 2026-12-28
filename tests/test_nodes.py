"""The drop box and the audit, with a pretend chain: no network needed."""
import hashlib
import json
import socket

import pytest

from pincer.audit import Mismatch, audit, same_weights
from pincer.batch import Config, open_books
from pincer.check import Rejected
from pincer.net import Shelf, drop, get
from pincer.rounds import Entry, weights
from pincer.solvers import press_down, press_up
from pincer.wire import MAX_WIRE, digest, flatten, pack, unpack

CFG = Config(problems=2, small=True)
HASH = "0x" + "ab" * 32


def port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def box():
    p = port()
    s = Shelf(p, "127.0.0.1")
    s.signed = lambda hotkey, want, sig: sig == hashlib.sha256((hotkey + want).encode()).hexdigest()
    s.admit({"alice", "bob"})
    yield s, f"127.0.0.1:{p}"
    s.http.shutdown()


def sig(hotkey, raw):
    return hashlib.sha256((hotkey + digest(raw)).encode()).hexdigest()


def test_drop_box(box):
    s, a = box
    raw = b"sealed" * 100
    assert drop(a, raw, "alice", sig("alice", raw))
    assert get("http://" + a + "/", f"blob/{digest(raw)}") == raw  # a full URL works too
    assert not drop(a, raw, "mallory", sig("mallory", raw))  # not registered
    assert not drop(a, raw, "bob", sig("alice", raw))  # somebody else's signature
    assert not drop(a, b"", "alice", sig("alice", b""))


def test_one_slot_per_hotkey(box):
    s, a = box
    for k in range(5):
        raw = bytes([k]) * 1000
        assert drop(a, raw, "alice", sig("alice", raw))
    assert len(s.drops) == 1 and s.blob(digest(raw)) == raw and s.blob(digest(bytes(1000))) is None
    s.admit({"bob"})
    assert not s.drops


def test_large_drop_is_refused_unread(box):
    _, a = box
    raw = bytes(MAX_WIRE + 1)
    assert not drop(a, raw, "alice", sig("alice", raw))


def test_a_real_proof_fits(box):
    """The first testnet round sent a proof of 5 MB, and the box took 4."""
    s, a = box
    raw = bytes(12 << 20)
    assert drop(a, raw, "alice", sig("alice", raw))
    import pincer.net as net
    old, net.MAX_DROPS = net.MAX_DROPS, 20 << 20
    try:
        assert not drop(a, raw, "bob", sig("bob", raw))  # the box as a whole is bounded
        assert drop(a, raw, "alice", sig("alice", raw))  # replacing your own is fine
    finally:
        net.MAX_DROPS = old


def test_files_are_served(box, tmp_path):
    s, a = box
    (tmp_path / "f").write_bytes(b"record")
    s.files["batch/7"] = tmp_path / "f"
    assert get(a, "batch/7") == b"record" and get(a, "batch/8") is None


def record():
    from pincer.check import check_certificate, check_solution
    books, steps = open_books(HASH, CFG), []
    for b in books:
        x = press_down(b.inst, b.x, 0.5)
        half = press_up(b.inst, b.cert, b.upper, 0.05)
        full = press_up(b.inst, half, b.upper, 1.0)
        got = []
        for r, cert in enumerate((half, full)):
            e = Entry("hk1", "d", 1, x, check_solution(b.inst, x), cert, check_certificate(b.inst, cert))
            got += [[r, p.side, p.hotkey, p.before, p.after, str(p.amount)] for p in b.settle(r, [e], "lot")]
        steps.append(got)
    uids = {"hk0": 0, "hk1": 1}
    return {"start": 5, "netuid": 811, "steps": steps, "uids": uids, "owner_uid": 0,
            "answers": [{"x": b.x if b.upper < b.upper0 else None, "proof": flatten(b.cert) if b.lower > b.lower0 else None} for b in books],
            "weights": {str(k): v for k, v in weights(books, uids, 0).items()}, "extrinsic": "5-2"}


def test_audit():
    d = record()
    assert sum(map(len, d["steps"])) > 0
    out = audit(pack(d), lambda n: HASH, CFG)
    assert out["weights"][1] > 0 and len(out["paid"]) == sum(map(len, d["steps"]))

    def broken(change, why=(Mismatch, Rejected, TypeError)):
        q = json.loads(json.dumps(d))
        change(q)
        with pytest.raises(why):
            audit(pack(q), lambda n: HASH, CFG)

    i = next(i for i, s in enumerate(d["steps"]) if s and s[-1][1] == "proof")
    broken(lambda q: q["steps"][i][-1].__setitem__(4, q["steps"][i][-1][4] + 1))  # a better bound than was proved
    broken(lambda q: q["steps"][i][-1].__setitem__(5, "1/1000"))  # another payment
    broken(lambda q: q["steps"][i].append(q["steps"][i][-1]))  # paid twice
    broken(lambda q: q["answers"][i].__setitem__("proof", None))  # nothing to show for it
    broken(lambda q: q["weights"].__setitem__("1", 65535))
    broken(lambda q: q["steps"].pop())
    with pytest.raises((Mismatch, Rejected)):  # problems that did not come from this block
        audit(pack(d), lambda n: "0x" + "cd" * 32, CFG)
    assert unpack(pack(d))["extrinsic"] == "5-2"


def test_same_weights():
    assert same_weights({0: 40000, 1: 20000}, {0: 65535, 1: 32768})
    assert not same_weights({0: 40000, 1: 20000}, {0: 65535})
    assert not same_weights({0: 65535}, {0: 65535, 3: 900})
