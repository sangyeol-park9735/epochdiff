"""Recompute the latest epoch of every mainnet subnet and compare with the chain, digit for digit.

    python scripts/audit_mainnet.py --out docs/audit_mainnet.csv
"""
import argparse
import csv
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Lock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from epochdiff.snapshot import ARCHIVE, Source  # noqa: E402
from epochdiff.yuma import audit  # noqa: E402

p = argparse.ArgumentParser()
p.add_argument("--network", default=ARCHIVE)
p.add_argument("--out", default="audit.csv")
p.add_argument("--workers", type=int, default=4)
p.add_argument("--at", type=int, help="use the last epoch before this block instead of the latest")
p.add_argument("--netuids", type=int, nargs="*")
p.add_argument("--resume", action="store_true", help="keep the rows already in --out and read only what is missing")
a = p.parse_args()
kept = []
if a.resume and Path(a.out).exists():
    with open(a.out, newline="") as f:
        kept = [[int(v) for v in r[:6]] + [""] for r in list(csv.reader(f))[1:] if r[6] == ""]
nets = a.netuids or sorted(int(n) for n, ok in Source(a.network).s.query_map(("SubtensorModule", "NetworksAdded")) if ok and int(n))
nets = [n for n in nets if n not in {r[0] for r in kept}]
sources = {}


def one(job):
    slot, netuid = job
    for attempt in range(3):
        try:
            src = sources.get(slot) or sources.setdefault(slot, Source(a.network))
            e = src.last_epoch(netuid, a.at)
            s = src.snapshot(netuid, e)
            err, wrong = audit(s)
            return [netuid, e, s.n, sum(v > 0 for v in s.incentive), err, wrong, ""]
        except Exception as x:
            sources.pop(slot, None)
            last = f"{type(x).__name__}: {x}"[:150]
            time.sleep(65 if "429" in last else 3)  # the public archive counts connections per minute
    return [netuid, "", "", "", "", "", last]


HEAD = ["netuid", "epoch_block", "uids", "earning_uids", "max_error_u16", "uids_that_differ", "note"]
rows, lock = list(kept), Lock()


def lane(slot):
    for n in nets[slot::a.workers]:
        row = one((slot, n))
        with lock:  # save as we go: a long run over a busy archive can be resumed
            rows.append(row)
            rows.sort(key=lambda r: r[0])
            with open(a.out, "w", newline="") as f:
                csv.writer(f, lineterminator="\n").writerows([HEAD, *rows])


with ThreadPoolExecutor(a.workers) as ex:
    list(ex.map(lane, range(a.workers)))
ok = [r for r in rows if r[6] == ""]
print(f"{len(ok)} of {len(rows)} subnets read; {sum(r[4] == 0 for r in ok)} exact; "
      f"{sum(r[2] for r in ok)} uids checked, {sum(r[5] for r in ok)} differ")
for r in rows:
    if r[6] or r[4]:
        print(r)
