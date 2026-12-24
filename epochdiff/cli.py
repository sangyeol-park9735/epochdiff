"""Command line. Every command takes ``--json`` for scripts and prints plain text for people."""
from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import asdict

from .explain import Replaced, Report, explain, pct
from .snapshot import ARCHIVE, Snapshot, Source
from .yuma import audit

U16 = 65535


def render(r: Report) -> str:
    if abs(r.change) < 0.5 / U16:
        head = f"UID {r.uid} on subnet {r.netuid} did not move: incentive {pct(r.after)}."
    else:
        rel = f", {r.change / r.before:+.0%}" if r.before else ""
        head = (f"UID {r.uid} on subnet {r.netuid} {'fell' if r.change < 0 else 'rose'} from {pct(r.before)} to "
                f"{pct(r.after)} of miner incentive ({100 * r.change:+.3f} points{rel}).")
    out = [head, f"Epochs {r.epoch_a} -> {r.epoch_b}. Recomputed against the chain: "
           + ("exact in both." if max(r.audit) == 0 else f"off by up to {max(r.audit)}/65535, treat small causes with care."), "", r.verdict, ""]
    if r.causes:
        out.append(f"{'points':>9}  {'if undone':>9}  cause")
        out += [f"{100 * c.share:+9.3f}  {pct(c.undone):>9}  {c.text}" for c in r.main]
        if rest := r.causes[len(r.main):]:
            out.append(f"{100 * sum(c.share for c in rest):+9.3f}  {'':>9}  {len(rest)} smaller cause{'s' if len(rest) > 1 else ''}, under 0.001 points each")
        out += [f"{100 * sum(c.share for c in r.causes):+9.3f}  {'':>9}  total", ""]
    out.append(f"Agreed score (consensus): {pct(r.consensus_a)} -> {pct(r.consensus_b)}. A validator scoring you higher is cut down to it.")
    out.append(f"{'validator':>9}  {'vote':>7}  {'score then':>10}  {'score now':>10}")
    for v in [v for v in r.votes if v["power_after"] > 0 or v["power_before"] > 0][:8]:
        out.append(f"{v['validator']:>9}  {100 * v['power_after']:6.2f}%  {pct(v['score_before']):>10}  {pct(v['score_after']):>10}"
                   + ("  above consensus" if v["clipped"] else ""))
    return "\n".join(out)


def as_json(r: Report) -> str:
    d = asdict(r)
    d.pop("table")  # every mix of causes: large, and only the page needs it
    return json.dumps({**d, "change": r.change}, separators=(",", ":"))


def worst_step(src: Source, netuid: int, who: str, count: int) -> tuple[int, int, list[tuple[int, int]]]:
    """Walk back ``count`` epochs and return the pair with the largest fall, plus the history."""
    epochs = src.epochs(netuid, count + 1)
    uid = int(who) if str(who).isdigit() else src.snapshot(netuid, epochs[-1]).uid(who)
    history = []
    for e in epochs:
        inc = src.incentive(netuid, e)
        history.append((e, inc[uid] if uid < len(inc) else 0))
    steps = [(history[i + 1][1] - history[i][1], i) for i in range(len(history) - 1)]
    _, i = min(steps)
    return history[i][0], history[i + 1][0], history


def cmd_explain(a) -> int:
    history = None
    if a.files:
        s0, s1 = (Snapshot.load(p) for p in a.files)
    else:
        src = Source(a.network)
        if a.back:
            e0, e1, history = worst_step(src, a.netuid, a.uid, a.back)
        else:
            e1 = src.last_epoch(a.netuid, a.at + 1 if a.at else None)
            e0 = src.last_epoch(a.netuid, e1)
        s0, s1 = src.snapshot(a.netuid, e0), src.snapshot(a.netuid, e1)
    if a.save:
        s0.dump(f"{a.save}_{s0.epoch}.json.gz")
        s1.dump(f"{a.save}_{s1.epoch}.json.gz")
    try:
        r = explain(s0, s1, a.uid)
    except Replaced as e:
        print(json.dumps({"replaced": str(e)}) if a.json else f"Deregistered. {e}")
        return 3
    if a.html:
        from .page import page
        with open(a.html, "w", encoding="utf8") as f:
            f.write(page(r, history))
    print(as_json(r) if a.json else render(r))
    return 0


def cmd_check(a) -> int:
    src = Source(a.network)
    s = src.snapshot(a.netuid, a.at or src.last_epoch(a.netuid))
    err, wrong = audit(s)
    row = {"netuid": s.netuid, "epoch": s.epoch, "uids": s.n, "max_error_u16": err, "uids_that_differ": wrong}
    print(json.dumps(row) if a.json else f"Subnet {s.netuid}, epoch {s.epoch}: {s.n - wrong} of {s.n} incentives match the chain digit for digit"
          + ("." if not wrong else f"; largest error {err}/65535."))
    return 0 if not wrong else 1


def cmd_watch(a) -> int:
    """Stay on a uid. Print one report per epoch in which it moved by at least ``--drop``."""
    src = Source(a.network)
    last = src.last_epoch(a.netuid)
    prev = src.snapshot(a.netuid, last)
    hotkey = prev.hotkeys[prev.uid(a.uid)]
    print(f"watching {hotkey} on subnet {a.netuid} from epoch {last}", file=sys.stderr, flush=True)
    while True:
        time.sleep(a.every)
        e = src.last_epoch(a.netuid)
        if e == last:
            continue
        now = src.snapshot(a.netuid, e)
        try:
            r = explain(prev, now, hotkey)
        except LookupError as gone:
            print(json.dumps({"deregistered": hotkey, "epoch": e, "why": str(gone)}) if a.json else f"Deregistered at epoch {e}. {gone}", flush=True)
            return 3
        if r.before and -r.change / r.before >= a.drop / 100:
            print(as_json(r) if a.json else render(r) + "\n", flush=True)
        prev, last = now, e
        if a.once:
            return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="epochdiff", description="Why did my incentive drop?")
    sub = p.add_subparsers(dest="cmd", required=True)

    def add(name, fn, help):
        q = sub.add_parser(name, help=help)
        q.set_defaults(fn=fn)
        q.add_argument("--network", default=ARCHIVE, help="archive node, or finney/test for recent blocks")
        q.add_argument("--json", action="store_true")
        return q

    q = add("explain", cmd_explain, "split the change between two epochs into causes")
    q.add_argument("netuid", type=int, nargs="?")
    q.add_argument("uid", help="uid or hotkey")
    q.add_argument("--at", type=int, help="explain the epoch at or before this block (default: the latest)")
    q.add_argument("--back", type=int, metavar="N", help="look through the last N epochs and explain the worst fall")
    q.add_argument("--files", nargs=2, metavar=("BEFORE", "AFTER"), help="use saved snapshots; no network needed")
    q.add_argument("--save", metavar="PREFIX", help="keep both snapshots")
    q.add_argument("--html", metavar="FILE", help="also write a self-contained page")
    q = add("check", cmd_check, "recompute an epoch and compare it with the chain")
    q.add_argument("netuid", type=int)
    q.add_argument("--at", type=int, help="epoch block")
    q = add("watch", cmd_watch, "report every fall as it happens")
    q.add_argument("netuid", type=int)
    q.add_argument("uid")
    q.add_argument("--drop", type=float, default=10, help="only falls of at least this many percent")
    q.add_argument("--every", type=float, default=60, help="seconds between looks")
    q.add_argument("--once", action="store_true", help="stop after the next epoch")

    a = p.parse_args(argv)
    if a.cmd == "explain" and not a.files and a.netuid is None:
        p.error("explain needs NETUID and UID, or --files")
    try:
        return a.fn(a)
    except LookupError as e:
        print(e, file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
