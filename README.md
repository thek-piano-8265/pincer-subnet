# Pincer

A ward manager has six nights to cover and 24 nurses. The planning software offers a rota for $6,909. Is there a cheaper one? The software does not say. She signs it and hopes.

That rota was in fact the cheapest possible. Nobody could tell her so, because the missing piece was never a better plan. It was a proof.

**Pincer is a Bittensor subnet that sells both.** Miners squeeze a planning problem from two sides. Some look for cheaper plans. Others prove that nothing below a certain cost can exist. When the two meet, the plan is the best there is, and anyone can check that on a laptop in a few seconds.

[Try the demo](https://thek-piano-8265.github.io/pincer-subnet/): beat the rota by hand, check its proof in the browser, then tamper with the proof and watch it fail. [Watch the demo](https://thek-piano-8265.github.io/pincer-subnet/demo.mp4) (2 minutes). Who pays for this, and why, is in [docs/PITCH.md](docs/PITCH.md).

Testnet NetUID: **811**, live since 28 December 2026. One validator and three reference miners run there, all four ours. Outside miners are very welcome: [how to join](docs/MINING.md).

## Why a proof makes a good subnet

A subnet has to score work it cannot redo. For most tasks that means a hidden answer key, a judge model or a vote, and miners learn to please the judge. Here validators need none of these.

- **Checking is exact.** Costs and proofs are whole-number arithmetic. Two validators cannot disagree, and neither can be charmed.
- **Checking is cheap.** Finding the ward's proof took about ten seconds of search. Checking its 2,850 cases takes 50 ms in a browser.
- **Pay is ground covered.** Each problem opens with a free plan and a free bound. The distance between them is all there is to win. Your pay is the part of it you close, so copying pays nothing and splitting over many hotkeys changes nothing.

We ran the same five attacks against four ways of paying miners. The first two columns should be 0. The other three compare the attacker with an honest miner and should not go above 1.

| rule | copy last round | send the free answer | five hotkeys | drip it out | hold back |
|---|---|---|---|---|---|
| **Pincer** | 0.00 | 0.00 | 1.00 | 0.85 | 0.51 |
| share by quality | **0.38** | 0.00 | **1.42** | 0.92 | 0.22 |
| leader takes the round | 0.00 | **0.50** | 1.00 | 1.00 | 0.25 |
| log of the gap | 0.00 | 0.00 | 1.00 | **1.14** | **1.18** |

`python -m pincer.attacks` prints this table. The rules are in [docs/MECHANISM.md](docs/MECHANISM.md).

## Run it

Python 3.11 or newer.

```bash
git clone https://github.com/thek-piano-8265/pincer-subnet && cd pincer-subnet
pip install -e ".[dev]"

pincer solve examples/night_rota.mps --seconds 30   # solve on this machine, write answer.json
python verify.py answer.json                        # check it; one file, standard library only
pytest -n 4                                         # tests
node docs/verify.test.js                            # the browser checker, honest and tampered input
```

`pincer solve` reads MPS, the format that CPLEX, Gurobi, HiGHS, PuLP and Pyomo all write. It takes pure integer models with bounded variables, up to 4,000 variables and 2,000 constraints, and says so when a model does not fit.

### A full subnet on your own machine

```bash
pip install -e ".[chain]"
docker run -d --name pincer_chain -p 127.0.0.1:9944:9944 ghcr.io/raofoundation/subtensor-localnet:devnet
python scripts/localnet.py --network ws://127.0.0.1:9944
```

This creates a subnet and registers two honest validators, one validator that copies weights, four miners, a copycat and a liar. The last run is written up in [docs/LOCALNET.md](docs/LOCALNET.md).

### On testnet

The subnet is live on testnet as NetUID 811. To mine there you need a registered hotkey, nothing else: no GPU, no open port. [docs/MINING.md](docs/MINING.md) has the five commands.

```bash
pip install -e ".[chain]"
pincer miner --network test --netuid 811 --wallet W --hotkey H --role proof
pincer audit --last 3        # redo the latest batches from block hashes and exact arithmetic
```

Choose a side with `--role solution`, `proof` or `both`. The reference miner uses the open-source HiGHS solver. It is meant to be beaten.

To run a subnet of your own:

```bash
btcli wallet create --wallet pincer --wallet-hotkey owner
python scripts/deploy.py --network test --wallet pincer --hotkey owner --yes   # registers the subnet, prints its NetUID
pincer validator --network test --netuid N --wallet pincer --hotkey owner --port 8091 --archive batches
```

The `Dockerfile` builds an image whose entry point is `pincer`. A node needs its hotkey file only; the coldkey stays off the machine.

## What the reference miner manages

One thread, 40 seconds per problem, on the synthetic problems the subnet draws:

| problem | variables | free plan / bound | after 40 s | gap closed |
|---|---|---|---|---|
| depots 14x24 | 350 | 1524 / 1485 | 1524 / 1524, optimal | 100% |
| budget 8x60 | 60 | 1862 / 1825 | 1856 / 1852 | 89% |
| visits 8x40 | 320 | 1509 / 1468 | 1500 / 1475 | 39% |

## Where things are

| file | what |
|---|---|
| `pincer/check.py` | the exact checker used by validators |
| `verify.py`, `docs/verify.js` | the same check written twice more, sharing no code |
| `pincer/rounds.py` | who gets paid and how much |
| `pincer/attacks.py` | the attack table |
| `pincer/generate.py` | problems drawn from a block hash |
| `pincer/beacon.py`, `batch.py`, `wire.py` | sealed envelopes, formats, size limits |
| `pincer/validator.py`, `miner.py`, `chain.py` | the nodes |
| `pincer/solvers.py` | the reference miner, on HiGHS |
| `pincer/audit.py` | redo a finished batch without trusting the validator |
| `scripts/publish.py` | writes the public testnet record, after auditing it |

## What is not there yet

- Outside miners. Every key on testnet is still ours, so the attack table and the local chain run are the only evidence against strangers.
- Paid orders. `order_split` divides a customer's fee and is tested, but there is no payment screen or escrow.
- Continuous variables. Proofs cover pure integer models only.
- Cutting planes. Proofs are made of splits and prices, so some problems need very large trees.
- Privacy. A model sent to the subnet is public. The first customers have to be people for whom that is fine.
- An outside audit.

Built for the Bittensor Global Hackathon, December 2026 to January 2027. MIT license.
