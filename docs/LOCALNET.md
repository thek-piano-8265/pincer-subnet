# A run on a local chain

`scripts/localnet.py` started a real Subtensor node, created subnet 2, registered ten hotkeys and ran 2 batches.
Generated from the logs by `scripts/make_run_table.py`.

## Batch 1, opened at block 280

Both honest validators computed the same payments and the same weights: **yes**.

| problem | round | side | miner | from | to | paid |
|---|---|---|---|---|---|---|
| budget-6x45 | 1 | solution | sol-2 | 1324 | 1318 | 0.231 |
| budget-6x45 | 1 | proof | proof-1 | 1298 | 1309 | 0.423 |
| depots-10x16 | 1 | proof | proof-1 | 997 | 1093 | 1.000 |
| visits-6x30 | 1 | solution | sol-1 | 1161 | 1157 | 0.174 |
| visits-6x30 | 1 | proof | proof-1 | 1138 | 1144 | 0.261 |
| budget-6x45 | 2 | proof | proof-1 | 1309 | 1318 | 0.277 |
| visits-6x30 | 2 | proof | proof-1 | 1144 | 1145 | 0.035 |

Refused 11 times: liar, claim does not match what was sent.

Weights: sol-2 0.077, proof-1 0.665, sol-1 0.058, owner 0.200. The owner's share is ground nobody covered; the chain burns it.

Slowest round to check: 0.84 s.

## Batch 2, opened at block 560

Both honest validators computed the same payments and the same weights: **yes**.

| problem | round | side | miner | from | to | paid |
|---|---|---|---|---|---|---|
| budget-6x45 | 1 | proof | proof-2 | 1459 | 1481 | 0.815 |
| depots-10x16 | 1 | proof | proof-1 | 1178 | 1216 | 1.000 |
| visits-6x30 | 1 | proof | proof-1 | 1121 | 1127 | 0.261 |
| budget-6x45 | 2 | proof | proof-2 | 1481 | 1486 | 0.148 |
| visits-6x30 | 2 | proof | proof-2 | 1127 | 1128 | 0.035 |
| visits-6x30 | 3 | solution | sol-2 | 1144 | 1135 | 0.250 |
| visits-6x30 | 3 | proof | proof-1 | 1128 | 1129 | 0.028 |

Refused 12 times: liar, claim does not match what was sent.

Weights: proof-2 0.333, proof-1 0.430, sol-2 0.083, owner 0.154. The owner's share is ground nobody covered; the chain burns it.

Slowest round to check: 0.65 s.

## What the chain paid

| uid | role | incentive | dividends |
|---|---|---|---|
| 0 | owner | 0.154 | 0.000 |
| 1 | val-1 | 0.000 | 0.123 |
| 2 | val-2 | 0.000 | 0.648 |
| 3 | val-copy | 0.000 | 0.229 |
| 4 | sol-1 | 0.000 | 0.000 |
| 5 | sol-2 | 0.083 | 0.000 |
| 6 | proof-1 | 0.430 | 0.000 |
| 7 | proof-2 | 0.333 | 0.000 |
| 8 | copycat | 0.000 | 0.000 |
| 9 | liar | 0.000 | 0.000 |

Errors or missing envelopes in the validators' logs: 0.

Two settings differ from a real network. Blocks are fast, so a round lasts seconds. Commit-reveal for weights is switched off, because a local chain does not keep up with the drand beacon and sealed weights expire unopened. Answers are still sealed with drand.
