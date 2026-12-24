# Epochdiff

**Your incentive dropped. Epochdiff tells you who moved it, and by how much.**

- **Named causes.** This validator cut your score, that one lost its vote, stake moved, the field got stronger.
- **They add up.** The causes sum to the whole change. There is no "other" that hides the answer.
- **The base is exact.** The incentive is recomputed in the chain's own arithmetic. On the latest epoch of all 142 mainnet subnets it matched all 35,345 UIDs to the last digit.

```
$ epochdiff explain 1 182 --at 9786374
UID 182 on subnet 1 fell from 18.012% to 0.000% of miner incentive (-18.012 points, -100%).
Epochs 9786275 -> 9786374. Recomputed against the chain: exact in both.

3 validators with 89% of the vote cut your score: from 32% of what each gives its top miner to 0%.
Validator 252 alone holds 77%, so its score is the consensus. 5 others (11% of the vote) still rate
you higher and are cut down to consensus.

   points  if undone  cause
  -17.152    16.289%  validator 252 cut your score from 18.030% to 0.000%
   -0.721     0.000%  validator 253 cut your score from 18.030% to 0.000%
   -0.137     0.000%  validator 226 cut your score from 18.030% to 0.000%
   -0.001     0.000%  validator 26 cut your score from 17.679% to 17.652%
   -0.000             4 smaller causes, under 0.001 points each
  -18.012             total
```

That is a real epoch. The miner now knows two things. It should ask validator 252, and five other validators still think its work is good.

[See four real falls](https://sangyeol-park9735.github.io/epochdiff/), with a button that undoes each cause. [Watch the demo](https://sangyeol-park9735.github.io/epochdiff/demo.mp4) (100 seconds). The plan for users is in [docs/PITCH.md](docs/PITCH.md).

## Install

Python 3.11 or newer.

```bash
pip install git+https://github.com/sangyeol-park9735/epochdiff
```

No wallet, key or account is needed. Epochdiff only reads.

## Use

| you want | command |
|---|---|
| the last epoch explained | `epochdiff explain 51 7` (subnet, then UID or hotkey) |
| the worst fall in the last 20 epochs | `epochdiff explain 51 7 --back 20` |
| a page to send to a validator | `epochdiff explain 51 7 --html why.html` |
| a report whenever it falls by 10% or more | `epochdiff watch 51 7 --drop 10` |
| proof that the recomputation is right | `epochdiff check 51` |
| JSON for your own tools | add `--json` to any command |
| to work offline | `--save PREFIX`, later `--files BEFORE AFTER` |

`watch --json` prints one JSON object per fall, so it pipes into anything. Exit code 3 means the UID was deregistered. Fields are listed in [docs/JSON.md](docs/JSON.md).

From Python:

```python
from epochdiff.snapshot import Source
from epochdiff.explain import explain

src = Source()                       # the public archive node
now = src.last_epoch(51)
r = explain(src.snapshot(51, src.last_epoch(51, now)), src.snapshot(51, now), 7)
print(r.verdict, [(c.text, c.share) for c in r.causes])
```

Try it without a network, on recorded epochs:

```bash
git clone https://github.com/sangyeol-park9735/epochdiff && cd epochdiff && pip install -e ".[dev]"
epochdiff explain 7 --files tests/data/sn51_9784856.json.gz tests/data/sn51_9785216.json.gz
pytest
```

## How sure is it?

`scripts/audit_mainnet.py` recomputes an epoch of every subnet and compares each UID with what the chain stored.

| epochs in blocks | subnets exact | UIDs checked | UIDs that differ |
|---|---|---|---|
| 9,780,929 to 9,786,668 | 142 of 142 | 35,345 | 0 |
| 9,730,529 to 9,735,999 | 121 of 122 | 29,280 | 4, each by 1/65535 |

The second run covers 122 subnets because the public archive node limits how much history one user may read. The raw results are in [docs/](docs). Every report also checks its own two epochs and says so if they do not match.

The method is in [docs/METHOD.md](docs/METHOD.md): how the blame is split, and what the numbers cannot tell you.

## Limits

- It explains what validators did, not why. A score of zero may mean bad work, a timeout or a bug.
- It covers miner incentive. Dividends, and what the emission is worth in TAO, are outside it.
- Older epochs need an archive node. The default public one has limits, so heavy use needs your own `--network`.
- Subnets that split emission over several mechanisms are read on the first one only.

Built for the Bittensor Global Hackathon, December 2026 to January 2027. MIT license.
