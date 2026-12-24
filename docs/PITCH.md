# Pitch

**Every 72 minutes, Bittensor miners get a new income and no explanation. Epochdiff is the explanation.**

Three facts carry the case.

1. **It happens all the time.** We compared blocks 9,786,491 and 9,786,851, one epoch apart. Of 5,140 miners with a real share of their subnet, 482 lost a tenth or more. 42 of those lost everything. (`python scripts/count_falls.py`)
2. **The answer is on the chain, but nobody can read it by eye.** Dozens of scores, stakes and permits change at once, then pass through a stake-weighted median.
3. **Guessing costs days.** A miner who blames the model rewrites the model. Often one validator with most of the vote simply stopped scoring.

## Who uses it

| who | question | what they get |
|---|---|---|
| Miner | Is it me or them? | Causes with sizes, and the validator to write to |
| Validator | A miner says I zeroed them. Did I? | The same page, from the same chain data |
| Subnet owner | Did my rule change hit the right people? | A split between rules, stake and scores |

## What exists already

We read the public descriptions of YumaGuard, subnetscope, YumaLab, subnet-lens, weightwatch and SubnetLab. They show weights, watch validators or simulate consensus. We found none that splits one miner's change into causes that add up. That gap is the whole product.

## How it spreads

The unit of growth is one HTML file. A miner sends it to a validator as evidence, and the validator opens it without installing anything. Each dispute brings in a second user.

- **Weeks 1 and 2.** Offer a free report to miners who ask "why did my incentive drop" in public subnet channels. Goal: 20 reports, and 5 people who come back.
- **Weeks 3 to 6.** Ask three subnet owners to link it from their miner guide. Goal: one says yes.
- **Weeks 7 to 12.** Publish a weekly list of the largest falls across all subnets, with causes. Goal: 100 weekly users of the command line.

These are goals, not results. Nobody outside has used it yet.

## Money

The tool stays free under MIT. Most costs are reads from an archive node. If the weekly list finds readers, the paid part is a hosted watch with alerts for teams that run many miners. If it does not, the tool still works on anyone's own machine.

## Why trust it

A blame tool that is slightly wrong starts fights. So the first thing built was the audit: 142 subnets, 35,345 UIDs, no difference from the chain. Every report repeats that check on its own two epochs and prints the result.
