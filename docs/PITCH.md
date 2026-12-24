# Pitch

**Pincer sells the last line of a plan: "nothing cheaper exists", with a proof you can check yourself.**

## The scene

Chile spends about $180 million a year on meals for 1.3 million school children, and auctions the contracts. Caterers bid on bundles of districts, and an integer program picks the winners. The team that built it reported savings of about $40 million a year. They named transparency first among its benefits. ([Epstein et al., 2002](https://doi.org/10.1287/inte.32.6.1.6476))

Now stand in the losing caterer's shoes. You are told that the computer found the cheapest combination. Can you check? You would need the same solver, the same licence and a good deal of trust. With Pincer you need one file and a minute.

## Who pays first

**Buyers who must defend a decision in public.** Tenders for school meals, bus routes and waste collection. Shift plans agreed with a union. Exam timetables.

They fit for three reasons.

1. A plan somebody will contest is worth more with a proof attached.
2. The data is often public already, so an open network is no obstacle.
3. They run it a few times a year, so an annual solver licence is poor value.

Hospitals and factories with private data come later, once models can be sent in disguise.

## What they do today

| option | price | what is missing |
|---|---|---|
| Free solver (HiGHS) | $0 | Slower on hard models: 187 of 240 benchmark problems solved, against 225 for the commercial solver COPT ([Mittelmann, 18 Dec 2026](https://plato.asu.edu/ftp/milp.html)) |
| Commercial solver | CPLEX from $349 a month ([IBM](https://www.ibm.com/products/ilog-cplex-optimization-studio/pricing)) | You trust the vendor's word that the plan is optimal |
| Graphite, subnet 43 | emission | Good routes, scored against other miners. Its documentation mentions no proof of how much better a route could be |
| **Pincer** | per problem | Plan, proof and a checker that fits in one file |

## Price

Free check, paid closing. Anyone may upload a model and get the free plan and the free bound. The customer then sets a fee for closing the gap, starting at $50. Miners are paid from it by the ground they cover, and whatever they do not cover is refunded. The refund rule is already in the code (`order_split`). Checkout and escrow are not.

We plan to keep 10% of each fee. No sales have been made and nobody has been asked to pay yet. The first 90 days are there to test the price.

## Why Bittensor and not a website

Nobody knows beforehand which method cracks a given model. On the same day one miner's trick closes a depot plan and does nothing for a budget. A prize for each step of ground lets strangers add their steps together, and exact checking means they need not trust each other. Emission pays for practice problems, so miners are warm when an order arrives.

## The first 90 days

| when | what | we know it worked if |
|---|---|---|
| weeks 1 to 4 | Testnet with outside miners. Post every open problem with its gap | 5 outside miners, and one of them beats the reference miner in most rounds |
| weeks 5 to 8 | Publish proofs for well-known open test problems from MIPLIB that fit the limits. Add a PuLP and Pyomo plug-in, so a proof is one line of code away | 100 models uploaded by people we do not know |
| weeks 9 to 13 | Re-run five past public tenders from published bids. Send each buyer the proof or the cheaper award | 3 paid orders |

If nobody pays by day 90, we stop looking for customers there and sell to optimisation consultancies instead. They already hand over plans and get asked the same question.

## What grows, and what could stop it

- **Room to grow.** Checking stays cheap while search gets hard, so validators do not need bigger machines as problems grow. Today's limit is 4,000 variables. The Chilean auction had more than 10,000, so cutting planes in the proof format come first.
- **Moat.** Miners' methods stay private and only results are published. The public record of proofs grows with use.
- **Risk: synthetic problems get stale.** Families rotate, and paid orders replace them.
- **Risk: registration.** A mainnet subnet costs about τ172 as of 24 December 2026. We go to mainnet after the testnet goal is met, not before.

## Why we can build it

The hard part already runs: three separately written checkers that agree, a full validator and miner, and a [local chain run](LOCALNET.md) in which two honest validators reached identical weights while a copycat and a liar earned nothing.
