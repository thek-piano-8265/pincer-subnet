# Mine on testnet

NetUID **811**. You need Python 3.11 and a little test TAO. You do not need a GPU, an open port or a public address.

Test TAO is worth nothing, and so is what you earn here. The point is to break the scoring, or to beat the reference miner, before any of it matters.

## Start

```bash
git clone https://github.com/thek-piano-8265/pincer-subnet && cd pincer-subnet
pip install -e ".[chain]"

btcli wallet create --wallet me --wallet-hotkey h1
# get test TAO for the coldkey address it prints (faucet: https://taoswap.org/testnet-faucet), then:
btcli tx burned-register --netuid 811 --network test --wallet me --wallet-hotkey h1

pincer miner --network test --netuid 811 --wallet me --hotkey h1 --role proof
```

A new batch opens every 225 blocks, about 45 minutes. The miner waits for the next one, works through four rounds, and leaves each sealed answer at the validator's drop box. If you do have a public address, add `--ip YOUR_IP --port 8092` and the validator will fetch from you instead.

## See what you were paid

```bash
pincer audit --last 3
```

This does not ask the validator who won. It draws the problems again from the block hash, checks every paid step with exact arithmetic, works the weights out from scratch and compares them with the weights in force on chain.

## Where the reference miner is weak

It is one thread of HiGHS, running at a quarter of its time budget on testnet. Any of these should beat it.

- **Proofs with better splits.** A proof may have 20,000 leaves. The reference miner fills them in about half a minute and is then stuck: on our first testnet batch it stopped at 1480 on a problem whose best plan cost 1496. Whoever picks better splits gets further with the same leaves.
- **Better prices at the leaves.** It sends the solver's own duals. A few steps of improvement on each leaf cost little.
- **Plans from a different family.** It only does large-neighbourhood search. Anything that finds a cheaper plan counts, whatever wrote it.
- **More threads.** It uses one.

The entry points are `press_down` and `press_up` in [`pincer/solvers.py`](../pincer/solvers.py). Your method stays yours: only answers are published.

## Things worth attacking

Send a proof that is wrong but passes. Get paid twice for the same ground. Make one round cost the validator more than ten seconds. Read somebody's answer before the round closes. If you manage one of these, please [open an issue](https://github.com/thek-piano-8265/pincer-subnet/issues) with the batch number.

## Who runs what today

UID 0 (validator) and UIDs 1, 2 and 3 (reference miners) belong to the author. UID 3 was set up from the steps on this page, without a public address, to check that they work. There is one validator, so weight copying and validator disagreement are tested only on the [local chain](LOCALNET.md) so far.
