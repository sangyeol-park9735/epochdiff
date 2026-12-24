"""Everything Yuma Consensus reads for one subnet at one epoch, as plain data."""
from __future__ import annotations

import gzip
import json
from dataclasses import asdict, dataclass

ARCHIVE = "wss://archive.chain.opentensor.ai:443"


@dataclass(frozen=True)
class Snapshot:
    netuid: int
    epoch: int  # the block in which the chain ran the epoch
    kappa: int  # u16
    threshold: int  # minimum stake weight, in rao
    cutoff: int  # blocks without an update before a validator stops counting
    owner: int | None  # uid of the subnet owner, if registered
    hotkeys: list[str]
    stake: list[int]  # rao, alpha + weighted TAO
    permit: list[bool]
    updated: list[int]
    registered: list[int]
    weights: dict[int, dict[int, int]]  # validator uid -> {uid: raw u16}
    incentive: list[int]  # u16, as the chain stored it
    null: bool = False  # the subnet runs Null consensus: one validator decides

    @property
    def n(self) -> int:
        return len(self.hotkeys)

    def uid(self, who: str | int) -> int:
        """Accept a uid or a hotkey."""
        if isinstance(who, int) or str(who).isdigit():
            if not 0 <= int(who) < self.n:
                raise LookupError(f"subnet {self.netuid} has no uid {who}")
            return int(who)
        try:
            return self.hotkeys.index(who)
        except ValueError:
            raise LookupError(f"{who} is not registered on subnet {self.netuid} at block {self.epoch}") from None

    def dump(self, path: str) -> None:
        with gzip.open(path, "wt", encoding="utf8") as f:
            json.dump(asdict(self), f, separators=(",", ":"))

    @staticmethod
    def load(path: str) -> "Snapshot":
        with gzip.open(path, "rt", encoding="utf8") as f:
            d = json.load(f)
        d["weights"] = {int(v): {int(j): w for j, w in row.items()} for v, row in d["weights"].items()}
        return Snapshot(**d)


class Source:
    """Reads snapshots from a node. Past epochs need an archive node; the public one is the default."""

    def __init__(self, network: str = ARCHIVE):
        import bittensor as bt

        self.s = bt.Subtensor(network)

    def last_epoch(self, netuid: int, before: int | None = None) -> int:
        """Block of the most recent epoch, or of the most recent one before block ``before``."""
        item = ("SubtensorModule", "LastMechansimStepBlock")  # spelled like this on chain
        block = None if before is None else before - 1
        return int(self.s.query(item, [netuid], block=block))

    def epochs(self, netuid: int, count: int, before: int | None = None) -> list[int]:
        """The last ``count`` epoch blocks, oldest first."""
        out = [self.last_epoch(netuid, before)]
        while len(out) < count:
            prev = self.last_epoch(netuid, out[-1])
            if not 0 < prev < out[-1]:
                break
            out.append(prev)
        return out[::-1]

    def incentive(self, netuid: int, block: int) -> list[int]:
        return [int(v) for v in self.s.query(("SubtensorModule", "Incentive"), [netuid], block=block)]

    @staticmethod
    def _null(view, netuid: int) -> bool:
        try:
            return str(view.query(("SubtensorModule", "SubnetEpochConsensus"), [netuid])) == "Null"
        except Exception as e:
            if "not found" in str(e):  # blocks from before the chain had this switch
                return False
            raise

    def snapshot(self, netuid: int, epoch: int) -> Snapshot:
        # Stake is read one block earlier: the epoch itself pays out and so changes stake.
        # Weights are read at the epoch block, because sealed weights open inside it.
        now, before = self.s.at(epoch), self.s.at(epoch - 1)
        m, m0 = now.read("metagraph", netuid=netuid), before.read("metagraph", netuid=netuid)
        rows = now.query_map(("SubtensorModule", "Weights"), [netuid])
        thr = before.query(("SubtensorModule", "StakeThreshold"))
        keys = [str(k) for k in m["hotkeys"]]
        owner = str(m["owner_hotkey"])
        return Snapshot(
            netuid=netuid, epoch=epoch, kappa=int(m0["kappa"]), threshold=int(thr), cutoff=int(m0["activity_cutoff"]),
            owner=keys.index(owner) if owner in keys else None, hotkeys=keys,
            stake=[int(v) for v in m0["total_stake"]], permit=[bool(v) for v in m0["validator_permit"]],
            updated=[int(v) for v in m["last_update"]], registered=[int(v) for v in m["block_at_registration"]],
            weights={int(v): {int(j): int(w) for j, w in row} for v, row in rows},
            incentive=[int(v) for v in m["incentives"]], null=self._null(now, netuid),
        )
