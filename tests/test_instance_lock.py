"""One cap of five over every test game pool: Skyrim, Enderal and Fallout.

See: docs/commentary/headless_testing.md#five-in-total
"""
import time

import pytest

from tools.live import hidden_launch, instance_lock


@pytest.fixture
def pools(tmp_path, monkeypatch):
    """Two capped pools in a temporary folder, with no game running."""
    made = (str(tmp_path / 'Skyrim Test'), str(tmp_path / 'Fallout Test'))
    monkeypatch.setattr(instance_lock, 'CAPPED_POOLS', made)
    monkeypatch.setattr(hidden_launch, 'running_under', lambda prefix: 0)
    return made


def _take(pool, count, slots=instance_lock.SLOTS):
    """`count` checkouts in `pool`, as the slot or None of each."""
    taken = [instance_lock.take(pool, 'test', lambda slot: False, slots) for _ in range(count)]
    return [t and t[0] for t in taken]


def test_the_two_pools_share_five(pools):
    """Four Skyrim leases leave room for one Fallout lease, not two; the refused one leaves no file."""
    skyrim, fallout = pools
    assert _take(skyrim, 4) == [1, 2, 3, 4]
    assert _take(fallout, 2, (1, 2)) == [1, None]
    assert _take(skyrim, 1) == [None]
    assert not instance_lock.read(fallout, 2) and not instance_lock.read(skyrim, 5)


def test_a_checkin_in_one_pool_frees_the_other(pools):
    """The cap counts leases held now."""
    skyrim, fallout = pools
    _take(skyrim, 5)
    assert _take(fallout, 1, (1, 2)) == [None]
    instance_lock.checkin(skyrim, 3)
    assert _take(fallout, 1, (1, 2)) == [1]


def test_an_abandoned_lease_counts_only_while_its_pool_runs(pools, monkeypatch):
    """A lease past STALE_SECONDS is ignored, unless a game of that pool is up."""
    skyrim, fallout = pools
    later = time.time() + instance_lock.STALE_SECONDS + 60
    _take(fallout, 1, (1, 2))
    monkeypatch.setattr(instance_lock.time, 'time', lambda: later)
    assert _take(skyrim, 4) == [1, 2, 3, 4]
    monkeypatch.setattr(hidden_launch, 'running_under', lambda prefix: prefix == fallout)
    assert _take(skyrim, 1) == [None]
    monkeypatch.setattr(hidden_launch, 'running_under', lambda prefix: 0)
    assert _take(skyrim, 1) == [5]


def test_a_pool_outside_the_cap_is_its_own(pools, tmp_path):
    """OBRConversion's instances lease through the module without counting."""
    _take(pools[0], 5)
    assert _take(str(tmp_path / 'OBR Test'), 2, (1, 2)) == [1, 2]
