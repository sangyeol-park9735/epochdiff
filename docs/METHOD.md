# Method

## 1. Recompute the epoch

`epochdiff/yuma.py` repeats the incentive half of `run_epoch.rs` in subtensor: stake threshold, validator permits, activity cutoff, self-weights, scores older than a registration, the stake-weighted median, clipping and rank. The chain uses fixed point with 32 fractional bits and cuts off after each step. This code uses the same integers and cuts at the same places. Our first version used floating point and was one step off on three subnets.

Two details matter.

- Stake is read one block before the epoch, because the epoch pays out and so changes stake.
- Weights are read at the epoch block, because sealed weights open inside it.

Subnets that run Null consensus are handled too. There one validator decides alone.

## 2. Name what changed

Everything that differs between the two epochs goes into one of these parts:

- one validator's scores, for each validator that changed them
- stake
- which validators have a voice (permits and activity)
- registrations, which cancel older scores
- subnet rules

At most ten parts are used. If more validators changed their scores, the least important ones are pooled into one line.

## 3. Split the change

If you swap parts one at a time, the blame depends on the order. Take a validator with 40% of the vote. It looks harmless if it moves first and decisive if it moves last.

So Epochdiff takes the average over every order. This is the Shapley value. It is computed exactly from all 2^k mixes of old and new parts, up to 1,024 full recomputations of the epoch. Two properties follow. The parts sum to the change, and a part that never matters gets exactly zero. Tests check both, and compare the result with trying every order by hand.

**If undone** answers a different question: what would you earn now if only this one thing had not happened? It can be zero even for a real cause, when the other causes were enough by themselves. That is why both numbers are shown.

## 4. Say it in one sentence

The verdict is a set of plain rules over those numbers. It separates two cases that look alike on a dashboard. Either validators scored you lower against their top miner, or your score held and the field moved.

## What it cannot tell you

- **Intent.** The chain stores scores, not reasons.
- **The last block.** Stake can move in the epoch block itself. In the older audit, four UIDs on subnet 13 were off by 1/65535. We suspect this and have not confirmed it.
- **Reveal timing.** On subnets with commit-reveal, the scores in an epoch were decided earlier. The report shows when they counted, not when they were made.
