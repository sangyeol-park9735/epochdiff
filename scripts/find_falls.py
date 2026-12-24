"""List the sharpest recent falls on a few subnets: a quick way to find an epoch worth explaining."""
import argparse
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from epochdiff.snapshot import Source  # noqa: E402

p = argparse.ArgumentParser()
p.add_argument("netuids", type=int, nargs="+")
p.add_argument("--epochs", type=int, default=8)
a = p.parse_args()


def one(netuid):
    src = Source()
    es = src.epochs(netuid, a.epochs)
    inc = [src.incentive(netuid, e) for e in es]
    out = []
    for i in range(len(es) - 1):
        for u, (x, y) in enumerate(zip(inc[i], inc[i + 1])):
            if x > 200 and y < 0.8 * x:
                out.append((x - y, netuid, u, es[i], es[i + 1], x, y))
    return sorted(out, reverse=True)[:4]


with ThreadPoolExecutor(6) as ex:
    for d, n, u, e0, e1, x, y in sorted((r for part in ex.map(one, a.netuids) for r in part), reverse=True):
        print(f"subnet {n:3d} uid {u:4d}  epochs {e0} -> {e1}  {x / 655.35:6.2f}% -> {y / 655.35:6.2f}%")
