"""Split the change between two epochs into causes that add up exactly.

Each cause is one part of the input that differs between the epochs: one validator's
scores, stake moving, validators falling silent, registrations. Swapping parts one at
a time gives answers that depend on the order. The Shapley value averages over every
order, so the parts sum to the whole change and nothing is left "unexplained".
"""
from __future__ import annotations

from dataclasses import dataclass
from math import factorial

import numpy as np

from .snapshot import Snapshot
from .yuma import audit, inputs, recompute

MAX_CAUSES = 10  # 2**10 epochs recomputed: about a second


class Replaced(LookupError):
    """The uid changed hands between the two epochs."""


@dataclass(frozen=True)
class Cause:
    kind: str  # scores | other scores | stake | voice | registrations | rules
    validator: int | None
    text: str
    share: float  # contribution to the change, in incentive share
    undone: float  # incentive now, had this one thing not changed


@dataclass(frozen=True)
class Report:
    netuid: int
    uid: int
    hotkey: str
    verdict: str
    epoch_a: int
    epoch_b: int
    before: float
    after: float
    consensus_a: float
    consensus_b: float
    causes: list[Cause]
    votes: list[dict]
    audit: tuple[int, int]  # largest u16 error against the chain, for the two epochs
    table: list[float]  # incentive for every mix of causes; bit i set means causes[i] happened

    @property
    def main(self) -> list[Cause]:
        """Causes that show at three decimals. The rest is summed up in one line."""
        return [c for c in self.causes if abs(c.share) >= 5e-6] or self.causes[:1]

    @property
    def change(self) -> float:
        return self.after - self.before


def explain(a: Snapshot, b: Snapshot, who: str | int) -> Report:
    uid = b.uid(who)
    if uid >= a.n or a.hotkeys[uid] != b.hotkeys[uid]:
        raise Replaced(f"uid {uid} was taken over at block {b.registered[uid]}: another hotkey holds it now")
    ia, ib = inputs(a), inputs(b)
    n = max(a.n, b.n)
    ia, ib = _grow(ia, n), _grow(ib, n)
    ra, rb = recompute(ia), recompute(ib)

    voters = np.nonzero((ra.power > 0) | (rb.power > 0))[0]
    moved = [int(v) for v in voters if (ia.raw[v] != ib.raw[v]).any()]
    rest = []
    if (ia.kappa, ia.owner, ia.null) != (ib.kappa, ib.owner, ib.null):
        rest.append(("rules", None))
    if (ia.valid[voters] != ib.valid[voters]).any():
        rest.append(("registrations", None))
    if (ia.voice[voters] != ib.voice[voters]).any():
        rest.append(("voice", None))
    if (ia.stake[voters] != ib.stake[voters]).any():
        rest.append(("stake", None))

    # Name the validators that matter most; pool the others.
    alone = {v: abs(_value(ia, ib, {("scores", v)}, uid, ()) - ra.incentive[uid]) for v in moved}
    undo = {v: abs(rb.incentive[uid] - _value(ia, ib, {("scores", u) for u in moved if u != v} | set(rest), uid, ())) for v in moved}
    moved.sort(key=lambda v: -(alone[v] + undo[v]))
    room = MAX_CAUSES - len(rest)
    named, pooled = (moved, []) if len(moved) <= room else (moved[:room - 1], moved[room - 1:])
    factors = [("scores", v) for v in named] + ([("other scores", None)] if pooled else []) + rest

    k = len(factors)
    value = np.array([_value(ia, ib, {f for i, f in enumerate(factors) if s >> i & 1}, uid, pooled) for s in range(1 << k)])
    size = np.array([bin(s).count("1") for s in range(1 << k)])
    causes = []
    for i, (kind, v) in enumerate(factors):
        without = np.array([s for s in range(1 << k) if not s >> i & 1])
        coef = np.array([factorial(c) * factorial(k - c - 1) / factorial(k) for c in size[without]])
        share = float((coef * (value[without | 1 << i] - value[without])).sum())
        undone = float(value[(1 << k) - 1 ^ 1 << i])
        causes.append(Cause(kind, v, _text(kind, v, uid, a, b, ra, rb, ia, ib, pooled), share, undone))
    order = sorted(range(k), key=lambda i: -abs(causes[i].share))
    causes = [causes[i] for i in order]
    table = [float(value[sum(1 << order[i] for i in range(k) if s >> i & 1)]) for s in range(1 << k)]

    votes = [{
        "validator": int(v), "hotkey": b.hotkeys[v] if v < b.n else a.hotkeys[v],
        "power_before": float(ra.power[v]), "power_after": float(rb.power[v]),
        "score_before": float(ra.weights[v, uid]), "score_after": float(rb.weights[v, uid]),
        "raw_before": int(ia.raw[v, uid]), "raw_after": int(ib.raw[v, uid]),
        "clipped": bool(not b.null and rb.weights[v, uid] > rb.consensus[uid] + 1e-12),
    } for v in sorted(voters, key=lambda v: -rb.power[v])]
    before, after = float(ra.incentive[uid]), float(rb.incentive[uid])
    return Report(b.netuid, uid, b.hotkeys[uid], _verdict(after - before, causes, votes, b.null), a.epoch, b.epoch, before, after,
                  float(ra.consensus[uid]), float(rb.consensus[uid]), causes, votes, (audit(a)[0], audit(b)[0]), table)


def _verdict(change: float, causes: list[Cause], votes: list[dict], null: bool) -> str:
    """One line a miner can act on. Plain rules over the numbers below it, nothing learned."""
    if abs(change) < 0.5 / 65535 or not causes:
        return "Nothing to explain: the incentive did not move."
    down = change < 0
    if null:
        v = max(votes, key=lambda v: v["power_after"])["validator"]
        return f"This subnet runs Null consensus: validator {v} decides alone, and its scores are the whole story."
    top = causes[0]
    rel = lambda v: v["score_after"] / v["score_before"] - 1 if v["score_before"] else float(v["score_after"] > 0)  # noqa: E731
    voting = [v for v in votes if v["power_after"] > 0]
    # Same direction, and by at least a quarter of the move of the validator that mattered most.
    lead = next((v for v in voting if v["validator"] == top.validator), None)
    bar = abs(rel(lead)) / 4 if lead else 1.0
    same = [v for v in voting if (rel(v) < 0) == down and abs(rel(v)) >= bar and rel(v)]
    vote = sum(v["power_after"] for v in same)
    if lead and vote > 0.5 and top.share / change > 0.25:
        x = sum(v["power_after"] * v["raw_before"] for v in same) / vote / 65535
        y = sum(v["power_after"] * v["raw_after"] for v in same) / vote / 65535
        verb = "cut" if down else "raised"
        n = f"{len(same)} validators" if len(same) > 1 else f"Validator {top.validator}"
        if abs(y - x) <= 0.02 * max(x, y):
            out = (f"The field moved, not you. {n} with {vote:.0%} of the vote {verb} your share, but against each one's top miner "
                   f"you held at {_short(y)}. " + ("More miners share the pot, or others caught up." if down else "Others fell away."))
        else:
            out = f"{n} with {vote:.0%} of the vote {verb} your score: from {_short(x)} of what each gives its top miner to {_short(y)}."
        if lead["power_after"] > 0.5 and len(same) > 1:
            out += f" Validator {top.validator} alone holds {lead['power_after']:.0%}, so its score is the consensus."
        against = [v for v in voting if v not in same and v["clipped"]] if down else []
        if against:
            k = sum(v["power_after"] for v in against)
            out += (f" {len(against)} others ({k:.0%} of the vote) still rate you higher and are cut down to consensus." if len(against) > 1
                    else f" Validator {against[0]['validator']} ({k:.0%} of the vote) still rates you higher and is cut down to consensus.")
        return out
    if top.share / change >= 0.6:
        return {
            "scores": f"Mostly validator {top.validator}. Had it kept its scores, you would be at {pct(top.undone)}.",
            "other scores": "Many small score changes, none of them decisive.",
            "stake": "Mostly stake: the same scores, weighed by different voters.",
            "voice": "Mostly who may vote: validators dropped out or came in.",
            "registrations": "Mostly registrations: new uids were not scored yet, or now are.",
            "rules": "Mostly a rule change on this subnet.",
        }[top.kind]
    return "No single cause: see the split below."


def _grow(p, n):
    """Pad to n uids, for subnets that gained members between the epochs."""
    k = n - len(p.stake)
    if not k:
        return p
    sq = ((0, k), (0, k))
    return p.swap(stake=np.pad(p.stake, (0, k)), voice=np.pad(p.voice, (0, k)), raw=np.pad(p.raw, sq), valid=np.pad(p.valid, sq))


def _value(ia, ib, on: set, uid: int, pooled) -> float:
    """Incentive of ``uid`` with the parts in ``on`` taken from epoch b and the rest from a."""
    parts = {}
    rows = [v for kind, v in on if kind == "scores"] + (list(pooled) if ("other scores", None) in on else [])
    if rows:
        parts["raw"] = ia.raw.copy()
        parts["raw"][rows] = ib.raw[rows]
    if ("stake", None) in on:
        parts["stake"] = ib.stake
    if ("voice", None) in on:
        parts["voice"] = ib.voice
    if ("registrations", None) in on:
        parts["valid"] = ib.valid
    if ("rules", None) in on:
        parts |= {"kappa": ib.kappa, "owner": ib.owner, "null": ib.null}
    return float(recompute(ia.swap(**parts)).incentive[uid])


def _short(x: float) -> str:
    return f"{x:.0%}" if x >= 0.1 or x == 0 else f"{x:.1%}"


def pct(x: float) -> str:
    return f"{100 * x:.3f}%"


def _text(kind, v, uid, a, b, ra, rb, ia, ib, pooled) -> str:
    if kind == "scores":
        x, y = ra.weights[v, uid], rb.weights[v, uid]
        if abs(x - y) < 1e-9:
            return f"validator {v} kept your score at {pct(y)} but changed its scores for others"
        word = "cut" if y < x else "raised"
        return f"validator {v} {word} your score from {pct(x)} to {pct(y)}"
    if kind == "other scores":
        return f"{len(pooled)} more validators changed their scores"
    if kind == "stake":
        d = rb.power - ra.power
        top = int(np.abs(d).argmax())
        return f"stake moved; the largest shift was validator {top}, from {pct(ra.power[top])} to {pct(rb.power[top])} of the vote"
    if kind == "voice":
        lost = np.nonzero(ia.voice & ~ib.voice & (ia.stake > 0))[0].tolist()
        got = np.nonzero(~ia.voice & ib.voice & (ib.stake > 0))[0].tolist()
        bits = ([f"validators {_ids(lost)} lost their vote"] if lost else []) + ([f"validators {_ids(got)} gained one"] if got else [])
        return " and ".join(bits) or "the set of voting validators changed"
    if kind == "registrations":
        new = sum(1 for j in range(b.n) if j >= a.n or a.registered[j] != b.registered[j])
        return f"{new} uids were registered again, or validators refreshed scores for uids that were new"
    return "a subnet rule changed (kappa, owner or consensus mode)"


def _ids(v: list[int]) -> str:
    return ", ".join(map(str, v[:5])) + (f" and {len(v) - 5} more" if len(v) > 5 else "")
