"""The incentive half of the epoch, recomputed in the chain's own arithmetic.

Follows ``epoch_mechanism_with_budgets`` in subtensor's run_epoch.rs step by step:
stake threshold, permits, activity, self-weight and re-registration masks, row
normalisation, stake-weighted median, clipping, rank. The chain works in fixed point
with 32 fractional bits and truncates after every step, and so does this file: numbers
here are integers that stand for value * 2**32. That is what makes the last digit match.
"""
from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np

from .snapshot import Snapshot

ONE = 1 << 32


@dataclass(frozen=True)
class Inputs:
    """A snapshot reduced to arrays, split along the lines Epochdiff assigns blame."""

    stake: np.ndarray  # n, rao
    voice: np.ndarray  # n bool: has a permit and is active
    raw: np.ndarray  # n x n, weights as stored
    valid: np.ndarray  # n x n bool: weight is newer than the target's registration
    owner: int | None
    kappa: int  # u16
    null: bool  # Null consensus: the validator with the most stake decides alone

    def swap(self, **parts) -> "Inputs":
        return replace(self, **parts)


@dataclass(frozen=True)
class Result:
    fixed: list[int]  # incentive * 2**32
    consensus: np.ndarray  # shares, as floats, for display
    weights: np.ndarray  # n x n normalised rows, for display
    power: np.ndarray  # n, share of the vote

    @property
    def incentive(self) -> np.ndarray:
        return np.array(self.fixed, dtype=float) / ONE

    @property
    def u16(self) -> np.ndarray:
        return np.array([v * 65535 >> 32 for v in self.fixed])


def inputs(s: Snapshot) -> Inputs:
    n = s.n
    stake = np.array(s.stake, dtype=np.int64)
    permit = np.array(s.permit, dtype=bool)
    if not s.null:
        keep = stake >= s.threshold
        if s.owner is not None:
            keep[s.owner] = permit[s.owner] = True
        stake = np.where(keep, stake, 0)
    updated, registered = np.array(s.updated), np.array(s.registered)
    raw = np.zeros((n, n), dtype=np.uint64)
    for v, row in s.weights.items():
        if v < n:
            for j, w in row.items():
                if j < n:
                    raw[v, j] = w
    return Inputs(stake, permit & (updated + s.cutoff >= s.epoch), raw,
                  updated[:, None] > registered[None, :], s.owner, s.kappa, s.null)


def _normalise(v: list[int]) -> list[int]:
    total = sum(v)
    return [(x << 32) // total for x in v] if total else v


def recompute(p: Inputs) -> Result:
    n = len(p.stake)
    if p.null:
        who = np.array([int(p.stake.argmax())])  # ties go to the lower uid, as on chain
        power = [0] * n
        power[who[0]] = ONE
    else:
        total = sum(p.stake.tolist())
        share = [((x << 64) // total) >> 32 if total else 0 for x in p.stake.tolist()]
        power = _normalise([x if ok else 0 for x, ok in zip(share, p.voice.tolist())])
        who = np.nonzero(power)[0]
    if not len(who):
        return Result([0] * n, np.zeros(n), np.zeros((n, n)), np.zeros(n))

    w = np.where(p.valid[who], p.raw[who], np.uint64(0))
    for row, v in enumerate(who):
        if v != p.owner:
            w[row, v] = 0  # nobody but the owner may score itself
    sums = w.sum(axis=1, keepdims=True)

    if p.null:
        fixed = _normalise(w[0].tolist()) if sums[0, 0] else _normalise([1] * n)
        consensus = np.zeros(n)
        w = np.array([fixed], dtype=np.uint64)
    else:
        w = (w << np.uint64(32)) // np.maximum(sums, np.uint64(1))
        # Stake-weighted median: the highest score that a kappa share of the vote stands behind.
        votes = np.array(_normalise([power[v] for v in who]), dtype=np.uint64)
        minority = max(0, int(votes.sum()) - (p.kappa << 32) // 65535)
        order = np.argsort(w, axis=0, kind="stable")
        below = np.cumsum(votes[order], axis=0)
        pick = np.minimum((below <= np.uint64(minority)).sum(axis=0), len(who) - 1)
        median = np.take_along_axis(w, np.take_along_axis(order, pick[None], axis=0), axis=0)[0]
        clipped = np.minimum(w, median)
        rank = np.zeros(n, dtype=np.uint64)
        for row, v in enumerate(who):  # power == ONE would overflow, and multiplies by exactly 1
            rank += clipped[row] if power[v] == ONE else (clipped[row] * np.uint64(power[v])) >> np.uint64(32)
        fixed = _normalise(rank.tolist())
        consensus = median / ONE
    full = np.zeros((n, n))
    full[who] = w / ONE
    return Result(fixed, consensus, full, np.array(power, dtype=float) / ONE)


def audit(s: Snapshot) -> tuple[int, int]:
    """(largest error in u16 steps, uids that differ) against what the chain stored."""
    diff = np.abs(recompute(inputs(s)).u16 - np.array(s.incentive))
    return int(diff.max(initial=0)), int((diff > 0).sum())
