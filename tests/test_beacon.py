"""The seal, with a beacon that never leaves this machine."""
import pytest

pytest.importorskip("bittensor")
from pincer import beacon  # noqa: E402
from pincer.batch import open_seal, part, seal  # noqa: E402
from pincer.check import Rejected  # noqa: E402


def test_far_future_seal_is_refused_without_waiting(monkeypatch):
    monkeypatch.setattr(beacon, "signature", lambda r: pytest.fail("asked the beacon for a refused envelope"))
    raw = seal("me", 100, 0, {0: part(x=[1], upper=1)}, seconds=3600)
    with pytest.raises(Rejected, match="settling window"):
        open_seal(raw, "me", 100, 0, 120, 1, latest=beacon.opens_at(raw) - 1)


def test_wrong_signature_opens_nothing(monkeypatch):
    monkeypatch.setattr(beacon, "signature", lambda r: "ab" * 48)
    raw = seal("me", 100, 0, {0: part(x=[1], upper=1)}, seconds=30)
    with pytest.raises(Rejected, match="does not open"):
        open_seal(raw, "me", 100, 0, 120, 1, latest=beacon.opens_at(raw))


@pytest.mark.parametrize("raw", [b"", b"x" * 10, b"\x00" * 500])
def test_garbage_is_not_an_envelope(raw):
    with pytest.raises(Rejected):
        beacon.opens_at(raw)


def test_one_dead_relay_costs_nothing(monkeypatch):
    monkeypatch.setattr(beacon, "_ask", lambda relay, r: "sig" if relay == beacon.RELAYS[-1] else None)
    monkeypatch.setattr(beacon, "_cache", {})
    assert beacon.signature(1000) == "sig"


def test_no_relay_is_our_fault_not_the_miners(monkeypatch):
    monkeypatch.setattr(beacon, "_ask", lambda relay, r: None)
    monkeypatch.setattr(beacon, "_cache", {})
    with pytest.raises(beacon.BeaconDown):
        beacon.signature(1000, patience=0.6)
