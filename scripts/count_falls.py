"""How many miners lost at least a tenth of their incentive between two epochs? Reads all subnets at two blocks.

    python scripts/count_falls.py [--blocks 360]
"""
import argparse

import bittensor as bt

ap = argparse.ArgumentParser()
ap.add_argument("--network", default="wss://archive.chain.opentensor.ai:443")
ap.add_argument("--blocks", type=int, default=360, help="how far apart; 360 is one epoch on almost every subnet")
a = ap.parse_args()

sub = bt.Subtensor(a.network)
end = int(sub.block) - 5


def shares(block):
    out = {}
    for key, values in sub.query_map(("SubtensorModule", "Incentive"), block=block):
        netuid = int(key[0] if isinstance(key, (tuple, list)) else key)
        if 0 < netuid < 4096:  # higher numbers are the extra mechanisms of a subnet
            total = sum(int(v) for v in values) or 1
            out[netuid] = [int(v) / total for v in values]
    return out


old, new = shares(end - a.blocks), shares(end)
paid = fell = lost_all = hit = 0
for netuid in old.keys() & new.keys():
    before = 0
    for x, y in zip(old[netuid], new[netuid]):
        if x < 1e-4:
            continue
        paid += 1
        if y <= 0.9 * x:
            fell += 1
            before += 1
        lost_all += y == 0
    hit += before > 0
print(f"blocks {end - a.blocks} and {end}, {len(old.keys() & new.keys())} subnets")
print(f"{paid} miners had at least 0.01% of their subnet's incentive")
print(f"{fell} of them ({100 * fell / paid:.0f}%) lost a tenth or more, {lost_all} lost everything, on {hit} subnets")
