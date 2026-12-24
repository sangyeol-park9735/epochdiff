import itertools
import random
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from epochdiff.explain import Replaced, explain
from epochdiff.snapshot import Snapshot
from epochdiff.yuma import audit, inputs, recompute

DATA = sorted((Path(__file__).parent / "data").glob("*.json.gz"))


def make(weights, stake=(600, 400, 0, 0), epoch=1000, **kw):
    n = len(stake)
    base = dict(netuid=1, epoch=epoch, kappa=32767, threshold=1, cutoff=500, owner=None, hotkeys=[f"hk{i}" for i in range(n)],
                stake=list(stake), permit=[s > 0 for s in stake], updated=[epoch - 10] * n, registered=[0] * n,
                weights=weights, incentive=[0] * n)
    return Snapshot(**{**base, **kw})


A = {0: {2: 65535, 3: 65535}, 1: {2: 65535, 3: 65535}}


@pytest.mark.parametrize("path", DATA, ids=lambda p: p.name.split(".")[0])
def test_recorded_mainnet_epochs_match_digit_for_digit(path):
    assert audit(Snapshot.load(path)) == (0, 0)


def test_there_are_recorded_epochs():
    assert len(DATA) >= 4


def test_majority_sets_consensus_and_clips_the_rest():
    r = recompute(inputs(make({0: {2: 1, 3: 3}, 1: {2: 1}})))
    assert r.consensus == pytest.approx([0, 0, 0.25, 0.75])
    assert r.incentive[2] == pytest.approx(0.25 / 0.70, abs=1e-8) and r.incentive[3] == pytest.approx(0.45 / 0.70, abs=1e-8)


def test_silent_validator_unpermitted_validator_and_self_weight_do_not_count():
    lone = recompute(inputs(make({0: {2: 1}}))).incentive
    silent = make({0: {2: 1}, 1: {3: 1}}, updated=[990, 400, 990, 990])
    denied = make({0: {2: 1}, 1: {3: 1}}, permit=[True, False, False, False])
    selfish = make({0: {0: 9, 2: 1}})
    for s in (silent, denied, selfish):
        assert np.allclose(recompute(inputs(s)).incentive, lone)


def test_null_consensus_follows_the_largest_stake_alone():
    s = make({0: {2: 3, 3: 1}, 1: {3: 1}}, null=True, permit=[False] * 4)
    assert recompute(inputs(s)).incentive == pytest.approx([0, 0, 0.75, 0.25])
    assert recompute(inputs(replace(s, weights={}))).incentive == pytest.approx([0.25] * 4)


def test_owner_may_score_itself():
    assert recompute(inputs(make({0: {0: 1, 2: 1}}, owner=0))).incentive[0] == 0.5


def test_scores_older_than_a_registration_are_ignored():
    s = make(A, registered=[0, 0, 995, 0])
    assert recompute(inputs(s)).incentive.tolist() == [0, 0, 0, 1]


def random_pair(seed):
    r = random.Random(seed)
    n, v = 14, 5
    stake = [r.randint(100, 1000) for _ in range(v)] + [0] * (n - v)
    rows = lambda: {i: {j: r.randint(0, 65535) for j in range(v, n)} for i in range(v)}  # noqa: E731
    wa, wb = rows(), rows()
    for i in range(v):
        if r.random() < 0.3:
            wb[i] = wa[i]
    a = make(wa, stake)
    b = make(wb, [int(s * r.uniform(0.5, 1.5)) for s in stake], epoch=1360,
             updated=[1350 if r.random() < 0.8 else 700 for _ in range(n)], registered=[0] * (n - 1) + [r.choice([0, 1355])])
    return a, b


@pytest.mark.parametrize("seed", range(25))
def test_causes_add_up_to_the_whole_change(seed):
    a, b = random_pair(seed)
    r = explain(a, b, 6)
    assert sum(c.share for c in r.causes) == pytest.approx(r.change, abs=1e-12)


def test_shapley_agrees_with_trying_every_order():
    from epochdiff.explain import _value
    a, b = random_pair(3)
    r = explain(a, b, 6)
    keys = [(c.kind, c.validator) for c in r.causes]
    assert ("other scores", None) not in keys
    ia, ib = inputs(a), inputs(b)
    total = dict.fromkeys(keys, 0.0)
    orders = list(itertools.permutations(keys))
    memo = {}
    val = lambda on: memo.setdefault(frozenset(on), None) or memo.__setitem__(frozenset(on), _value(ia, ib, on, 6, ())) or memo[frozenset(on)]  # noqa: E731
    for order in orders:
        on = set()
        for k in order:
            before = val(set(on))
            on.add(k)
            total[k] += val(set(on)) - before
    for c in r.causes:
        assert c.share == pytest.approx(total[(c.kind, c.validator)] / len(orders), abs=1e-12)


def test_a_change_that_cannot_matter_gets_exactly_zero():
    a = make(A)
    b = make(A, epoch=1360, stake=(600, 400, 0, 5), updated=[1350] * 4)  # uid 3 has stake but no permit
    b = replace(b, permit=[True, True, False, False])
    assert explain(a, b, 2).change == 0 and all(c.share == 0 for c in explain(a, b, 2).causes)


def test_single_cut_is_blamed_on_the_validator_who_made_it():
    b = make({0: {2: 65535, 3: 65535}, 1: {2: 1, 3: 65535}}, stake=(400, 600, 0, 0), epoch=1360, updated=[1350] * 4)
    a = replace(make(A, stake=(400, 600, 0, 0)), stake=b.stake)
    r = explain(a, b, 2)
    assert [(c.kind, c.validator) for c in r.causes] == [("scores", 1)] and r.causes[0].undone == pytest.approx(r.before)


def test_replaced_uid_is_reported_as_such():
    a, b = make(A), make(A, epoch=1360, hotkeys=["hk0", "hk1", "new", "hk3"])
    with pytest.raises(Replaced):
        explain(a, b, 2)


def test_subnet_that_grew_and_unknown_uid():
    a = make({0: {2: 1}, 1: {2: 1}}, stake=(600, 400, 0))
    b = make(A, epoch=1360, updated=[1350] * 4)
    assert sum(c.share for c in explain(a, b, "hk2").causes) == pytest.approx(-0.5)
    with pytest.raises(LookupError):
        explain(a, b, 77)


def test_snapshot_file_round_trip(tmp_path):
    s = make(A)
    s.dump(tmp_path / "s.json.gz")
    assert Snapshot.load(tmp_path / "s.json.gz") == s


def test_verdicts_name_the_right_culprit():
    stake, late = (400, 600, 0, 0), dict(epoch=1360, updated=[1350] * 4)
    a = make(A, stake)
    one = make({0: A[0], 1: {2: 20000, 3: 65535}}, stake, **late)
    assert explain(a, one, 2).verdict.startswith("Validator 1 with 60% of the vote cut your score")
    both = make({0: {2: 20000, 3: 65535}, 1: {2: 20000, 3: 65535}}, stake, **late)
    assert explain(a, both, 2).verdict.startswith("2 validators with 100% of the vote cut your score")
    crowd = make({0: {**A[0], 1: 65535}, 1: {**A[1], 0: 65535}}, stake, **late)
    assert "The field moved, not you" in explain(a, crowd, 2).verdict
    split = make({0: {2: 1}, 1: {3: 1}}, stake)
    silent = make({0: {2: 1}, 1: {3: 1}}, stake, epoch=1360, updated=[700, 1350, 1350, 1350])
    r = explain(split, silent, 2)
    assert r.change == 0 or "who may vote" in r.verdict


def test_a_real_fall_on_subnet_1_is_traced_to_the_validator_that_decides():
    """UID 182 lost everything between two epochs while five validators still rated it."""
    a, b = (Snapshot.load(Path(__file__).parent / f"data/sn1_{e}.json.gz") for e in (9786275, 9786374))
    r = explain(a, b, 182)
    assert r.before == pytest.approx(0.18012, abs=1e-5) and r.after == 0 and r.audit == (0, 0)
    assert r.causes[0].validator == 252 and r.causes[0].share < 0.9 * r.change
    assert "3 validators with 89% of the vote" in r.verdict and "still rate you higher" in r.verdict


@pytest.mark.parametrize("seed", range(5))
def test_the_undo_table_agrees_with_the_report(seed):
    a, b = random_pair(seed)
    r = explain(a, b, 6)
    full = len(r.table) - 1
    assert r.table[0] == pytest.approx(r.before, abs=1e-12) and r.table[full] == pytest.approx(r.after, abs=1e-12)
    for i, c in enumerate(r.causes):
        assert r.table[full ^ 1 << i] == pytest.approx(c.undone, abs=1e-12)
