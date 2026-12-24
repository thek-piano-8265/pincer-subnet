# Mechanism

## The commodity

A problem is a bounded integer program: minimise `c·x` subject to `Ax >= b` and `lo <= x <= hi`, with whole numbers throughout. Rotas, delivery plans and project budgets all fit.

Two things are for sale.

- **A solution** `x`. Checking it means adding up. Its cost `U` says the best plan costs at most `U`.
- **A proof** of a bound `L`. It is a tree. Every branch splits one variable into "at most k" and "at least k+1", so the leaves together cover every plan. Each leaf carries a non-negative price `y` for each constraint. For any plan in that leaf, `c·x >= y·b + min over the box of (c - yA)·x`, and the right side is a sum anyone can do. Costs are whole numbers, so it is rounded up. The bound is the smallest value over all leaves.

If `L = U`, the plan is optimal. No plan can cost less than a proven bound, so `L <= U` always holds. If it ever failed, the checker would have a bug, and the validator stops.

Prices are sent as integers over 2^20. A miner finds them with floating point; the validator never uses a float. A badly rounded price gives a weaker bound, not a wrong one.

## One batch

1. **Draw.** The hash of block `start` is the seed for three problems. Nobody knows them earlier. Each opens with a free plan (HiGHS, stopped at a fixed node count) and a free proof (the root relaxation). Their distance `G = U0 - L0` is what the problem can pay.
2. **Work.** There are four rounds of 50 blocks. A miner seals its answers with drand timelock encryption so that they open just after the round closes. It anchors the SHA-256 of the envelope on chain through the Commitments pallet and serves the envelope over HTTP. The envelope names its hotkey and round, so replaying somebody else's envelope fails.
3. **Collect.** After the close, a validator reads the anchors as the chain stood at the closing block. It asks the miner for the bytes with that hash, then asks the other validators. Showing an answer to one validator and hiding it from the next does not work.
4. **Check.** Miners state the value they reached. Claims are checked best first, and checking stops at the first that holds. A round costs one check plus one per liar, however many miners there are.
5. **Pay.** In round `r` (from 0), the best new plan earns `(U - U')/G · 0.8^r` and the best new proof earns `(L' - L)/G · 0.8^r`. Then both are published and the next round starts from there. Ties go to the earlier anchor, then to a lot drawn from the closing block's hash.
6. **Weights.** Payments are averaged over the problems. Ground nobody covered goes to the owner's UID, whose miner emission the chain burns. An easy or idle batch does not pay the owner.

## Why it holds

| attack | what stops it |
|---|---|
| Copy an answer inside a round | It is sealed until the round closes. |
| Copy last round's answer | It covers no new ground, so it earns 0. |
| Send the free answer | It is the starting line, so it earns 0. |
| Split over many hotkeys | Steps add up. Ten small steps pay what one large step pays. |
| Hold a result back | The next round pays 20% less, and somebody else may take the ground first. |
| Claim more than you proved | The claim is checked exactly. The liar costs one check and earns 0. |
| Send a monster to stall validators | Envelopes, unpacked size, leaves and total work all have hard limits. |
| Seal an answer until next year | An envelope must open within 30 s of the closing block's own timestamp. |
| Validator invents a score | Every payment can be recomputed from the public book page, to the last digit. |
| Order from yourself to farm emission | A paid order is funded by its own fee only. Emission pays only for problems drawn from block hashes. |

The simulation in `pincer/attacks.py` plays the first five against this rule and three common ones.

## Known limits

- **Publishing helps rivals.** Once a plan is public, the next miner starts from it. That speeds up the search, and it means part of a finder's work benefits others.
- **Ties can be bought.** If two miners reach the same value in the same block, a lot decides, and more hotkeys mean more tickets. The step is still paid once. Anchoring earlier beats any number of tickets.
- **The free answer depends on one HiGHS version.** Validators must run the pinned release (1.16.1). A changed baseline would change `G`.
- **Synthetic problems can be overfitted.** Miners will tune for the three families, so families have to rotate. Paid models are the lasting cure.
- **Copying weights.** Exact scoring does not stop a validator from copying another's weights. Commit-reveal on the subnet should stay on.

## Numbers

- Default timing: 4 rounds of 50 blocks and 25 blocks to settle. That is 225 blocks, about 45 minutes.
- Limits: 4,000 variables, 2,000 constraints, 16 MB per envelope.
- Checking a round of three small problems on the local chain took under a second. See [LOCALNET.md](LOCALNET.md).
