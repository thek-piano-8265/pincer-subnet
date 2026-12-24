"""Register Pincer on a public network with your own wallet and print its NetUID.

    btcli wallet create --wallet pincer --wallet-hotkey owner           # once; keep the words offline
    python scripts/deploy.py --network test --wallet pincer --hotkey owner          # shows the cost, sends nothing
    python scripts/deploy.py --network test --wallet pincer --hotkey owner --yes    # registers the subnet

Test TAO is handed out by people in the Bittensor Discord, on request. This script refuses the main network.
"""
import argparse
import sys

import bittensor as bt

ap = argparse.ArgumentParser()
ap.add_argument("--network", default="test")
ap.add_argument("--wallet", default="pincer")
ap.add_argument("--hotkey", default="owner")
ap.add_argument("--wallet-path", default="~/.bittensor/wallets")
ap.add_argument("--yes", action="store_true", help="really send the registration")
a = ap.parse_args()
if a.network in ("finney", "main", "mainnet") or "finney" in a.network or "archive" in a.network:
    sys.exit("Refusing: this would spend real TAO.")

w = bt.Wallet(name=a.wallet, hotkey=a.hotkey, path=a.wallet_path)
s = bt.Subtensor(a.network)
me = w.coldkeypub.ss58_address


def mine():
    return sorted(int(k) for k, v in s.query_map(("SubtensorModule", "SubnetOwner")) if str(v) == me)


def send(intent, what):
    r = s.execute(intent, w)
    print(f"{what}: {'done' if r.success else 'not done, ' + str(getattr(r, 'error', None) or r)[:200]}")
    return r.success


have = mine()
if have:
    print(f"NetUID {have[-1]} already belongs to this wallet; nothing registered.")
    sys.exit(0)
balance = s.read("balance", coldkey_ss58=me)
print(f"coldkey {me}\nbalance {balance}\ncost    {s.read('subnet_registration_cost')}")
if not a.yes:
    sys.exit("Nothing sent. Add --yes to register.")
if not send(bt.RegisterSubnet(hotkey_ss58=w.hotkey.ss58_address), "register subnet"):
    sys.exit(1)
netuid = mine()[-1]
send(bt.StartCall(netuid=netuid), "start emission")  # some networks ask you to wait before this; run it again later
print(f"NetUID {netuid}")
