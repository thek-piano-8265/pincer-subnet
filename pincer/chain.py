"""The six things Pincer needs from the chain, and nothing else.

block height, block hashes, block times, hash anchors (Commitments pallet), miner addresses
(ServeAxon) and SetWeights. The rest of the package never imports bittensor.
"""
from __future__ import annotations

import time
from dataclasses import dataclass

import bittensor as bt


@dataclass(frozen=True)
class Anchor:
    digest: str
    block: int


class Chain:
    def __init__(self, network: str, netuid: int, wallet=None):
        self.s, self.netuid, self.wallet = bt.Subtensor(network), netuid, wallet

    def block(self) -> int:
        return self.s.block

    def hash(self, block: int) -> str:
        return self.s.block_info(block).hash

    def time(self, block: int) -> float:
        return self.s.block_info(block).timestamp.timestamp()

    def wait(self, block: int) -> None:
        while self.s.block < block:
            time.sleep(0.4)

    def anchor(self, digest: str) -> None:
        call = bt.calls.Commitments.set_commitment(netuid=self.netuid, info={"fields": [[{"Sha256": "0x" + digest}]]})
        res = self.s.submit_call(call, self.wallet, signer="hotkey")
        if not res.success:
            raise RuntimeError(f"anchor failed: {res}")

    def anchors(self, at: int) -> dict[str, Anchor]:
        """hotkey -> what it had anchored when block ``at`` was final."""
        out = {}
        rows = self.s.query_map(("Commitments", "CommitmentOf"), [self.netuid], block=at)
        for hotkey, reg in rows:
            for f in reg["info"]["fields"]:
                if isinstance(f, dict) and "Sha256" in f:
                    out[str(hotkey)] = Anchor(str(f["Sha256"]).removeprefix("0x"), int(reg["block"]))
        return out

    def neurons(self) -> list[tuple[int, str, str | None]]:
        """(uid, hotkey, "ip:port" or None) for the whole subnet."""
        keys = self.s.query_map(("SubtensorModule", "Keys"), [self.netuid])
        axons = {str(k): v for k, v in self.s.query_map(("SubtensorModule", "Axons"), [self.netuid])}
        out = []
        for uid, hotkey in keys:
            a = axons.get(str(hotkey))
            addr = None
            if a and int(a["port"]):
                n = int(a["ip"])
                addr = ".".join(str(n >> s & 255) for s in (24, 16, 8, 0)) + f":{int(a['port'])}"
            out.append((int(uid), str(hotkey), addr))
        return sorted(out)

    def serve(self, ip: str, port: int) -> None:
        res = self.s.execute(bt.ServeAxon(netuid=self.netuid, ip=ip, port=port), self.wallet)
        if not res.success:
            raise RuntimeError(f"address refused: {res}")

    def set_weights(self, w: dict[int, int]) -> str:
        res = self.s.execute(bt.SetWeights(netuid=self.netuid, uids=list(w), weights=[float(v) for v in w.values()]), self.wallet)
        if not res.success:
            raise RuntimeError(f"weights refused: {res}")
        return str(res.extrinsic_id or "")
