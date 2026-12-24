"""A converted creature has the source game's health, magicka and damage at every player level."""

import struct

import pytest

from tes5_import.actors import creature_levels as cl
from tes5_import.base.tes5_reader import subrecords
from tes5_import.base.writer import RECORD_HEADER_SIZE

_STATS = {0x000A1A3F: 'health', 0x000CDA4B: 'magicka', 0x00091F77: 'stamina', 0x000424E2: 'damage'}


class _Writer:
    """Collects the SPEL records a level ability adds."""

    def __init__(self):
        """Nothing written yet."""
        self.records = []
        self.master_index = None

    def derive_formid(self, _site, key):
        """Any id that differs per key."""
        return hash(key) & 0xFFFFFF

    def add_record(self, _sig, record):
        """Keep one record."""
        self.records.append(record)


def _crea(level, low, high, health=26, points=8, flags=0x80):
    """A CREA record as the export writes it."""
    return {'ACBS.Flags': str(flags), 'ACBS.Level': str(level), 'ACBS.CalcMin': str(low), 'ACBS.CalcMax': str(high),
            'DATA.Health': str(health), 'ACBS.SpellPoints': str(points), 'ACBS.Fatigue': '20'}


@pytest.fixture(autouse=True)
def _fresh(monkeypatch):
    """No ability carried over, and generated ids straight from the writer."""
    monkeypatch.setattr(cl, 'generated_formid', lambda writer, _sig, _edid, site, key: writer.derive_formid(site, key))
    cl.reset()


def _passes(gates, player):
    """Whether a run of CTDAs passes at a player level, ORs binding as the engine binds them."""
    held, group = True, False
    for gate in gates:
        kind, value = gate[0], struct.unpack_from('<f', gate, 4)[0]
        assert struct.unpack_from('<H', gate, 8)[0] == 80 and struct.unpack_from('<II', gate, 20) == (2, 0x14)
        group |= player < value if kind & 0xE0 == 0x80 else player >= value
        if not kind & 1:
            held, group = held and group, False
    return held


def _granted(record, player):
    """What an ability adds to each stat beside a player of level `player`."""
    effects = []
    for sig, data in subrecords(record[RECORD_HEADER_SIZE:]):
        if sig == b'EFID':
            effects.append([_STATS[struct.unpack('<I', data)[0]], 0.0, []])
        elif sig == b'EFIT':
            effects[-1][1] = struct.unpack_from('<f', data)[0]
        elif sig == b'CTDA':
            effects[-1][2].append(data)
    total = dict.fromkeys(_STATS.values(), 0.0)
    for stat, magnitude, gates in effects:
        total[stat] += magnitude if _passes(gates, player) else 0
    return total


@pytest.mark.parametrize('level, low, high', [(0, 0, 0), (-2, 1, 3), (-3, 16, 0), (5, 16, 30), (0, 35, 35), (13, 0, 0), (-1, 0, 3)])
@pytest.mark.parametrize('health', [15, 26])
def test_every_stat_is_the_source_games_at_every_player_level(level, low, high, health):
    """Base plus ability is the per-level stat times the source's level, for levels 1 to 100."""
    rec, writer = _crea(level, low, high, health=health), _Writer()
    assert cl.level_ability(rec, writer)
    offset, _level = cl.health_and_level(rec, 50.0, False)
    assert 50 + offset >= 1
    for player in range(1, 101):
        source = max(1, low, min(player + level, high or 999))
        got = _granted(writer.records[0], player)
        assert 50 + offset + cl.engine_health(rec, player) + got['health'] == health * source
        assert cl.base_magicka(rec) + got['magicka'] == 8 * source
        assert got['damage'] == source


def _health_gates(rec):
    """[CTDA run] of each health effect a CREA's ability holds."""
    writer = _Writer()
    cl.level_ability(rec, writer)
    runs, current = [], None
    for sig, data in subrecords(writer.records[0][RECORD_HEADER_SIZE:]):
        if sig == b'EFID':
            current = [] if struct.unpack('<I', data)[0] == cl._FORTIFY[0] else None
            runs += [current] if current is not None else []
        elif sig == b'CTDA' and current is not None:
            current.append(data)
    return runs


@pytest.mark.parametrize('level, low, high', [(0, 0, 0), (-2, 1, 3), (-3, 16, 0), (5, 16, 30)])
def test_a_health_step_switches_once(level, low, high):
    """A step that drops as another takes over kills a wounded creature on a level-up (measured in game)."""
    for gates in _health_gates(_crea(level, low, high)):
        held = [_passes(gates, player) for player in range(1, 101)]
        assert sum(a != b for a, b in zip(held, held[1:])) == 1


def test_a_frail_creature_is_at_most_the_engines_own_share_too_healthy():
    """At 5 health a level and 3 levels under the player, Skyrim's own 5 a level is a floor nothing can lower."""
    rec, writer = _crea(-3, 1, 0, health=5), _Writer()
    cl.level_ability(rec, writer)
    offset, _level = cl.health_and_level(rec, 50.0, False)
    excess = [50 + offset + cl.engine_health(rec, player) + _granted(writer.records[0], player)['health']
              - 5 * cl.source_level(rec, player) for player in range(1, 101)]
    assert 0 <= min(excess) and max(excess) <= 15


def test_steps_are_binary_multiples_of_the_common_amount():
    """99 gains of 10 take 7 steps."""
    assert [step for step, _gates in cl._steps(list(range(0, 1000, 10)))] == [640, 320, 160, 80, 40, 20, 10]


def test_a_step_no_level_needs_is_left_out():
    """Amounts of 1 and 5 use the steps 4 and 1; an effect without conditions would always apply."""
    assert [step for step, _gates in cl._steps([0, 1, 5] + [5] * 97)] == [4, 1]


def test_a_creature_that_levels_wears_a_class_without_shares():
    """Its class keeps the vanilla skill weights and drops health, magicka and stamina; the two kinds get one each."""
    writer = _Writer()
    assert cl.level_class(True, writer) == cl.level_class(True, writer) != cl.level_class(False, writer)
    data = [dict(subrecords(record[RECORD_HEADER_SIZE:]))[b'DATA'] for record in writer.records]
    assert [len(d) for d in data] == [36, 36] and all(d[32:] == bytes(4) and any(d[6:24]) for d in data)


def test_creatures_with_the_same_stats_share_one_ability():
    """One record per distinct set of authored stats."""
    writer = _Writer()
    assert cl.level_ability(_crea(0, 0, 0), writer) == cl.level_ability(_crea(0, 0, 0), writer)
    cl.level_ability(_crea(1, 0, 0), writer)
    assert len(writer.records) == 2


@pytest.mark.parametrize('caster, per_level', [(False, 10), (True, 9)])
def test_a_fixed_level_creature_lands_on_its_authored_health(caster, per_level):
    """The engine's level bonus and the class's share are both solved out; no ability is made."""
    rec = _crea(10, 0, 0, health=160, flags=0)
    offset, level = cl.health_and_level(rec, 50.0, caster)
    assert 50 + offset + (level - 1) * per_level == 160 and level == 10
    assert cl.level_ability(rec, _Writer()) == 0


@pytest.mark.parametrize('health, level', [(300, 900), (1, 7), (20, 32767)])
def test_an_extreme_creature_still_fits_its_offset(health, level):
    """The level moves only as far as the int16 offset needs, and the pool stays exact."""
    offset, level = cl.health_and_level(_crea(level, 0, 0, health=health, flags=0), 50.0, False)
    assert -32768 <= offset <= 32767 and 1 <= level <= 65535
    assert abs(50 + offset + (level - 1) * 10 - health) < 10


@pytest.mark.parametrize('flags', [0, 0x80])
def test_a_corpse_prop_stays_dead(flags):
    """An authored pool of 0 is dead at every level."""
    rec = _crea(3, 0, 0, health=0, flags=flags)
    assert cl.health_and_level(rec, 50.0, False)[0] == -32768 and cl.level_ability(rec, _Writer()) == 0


def test_fallout_levels_are_a_multiple_of_the_players(monkeypatch):
    """FO3/FNV write thousandths of the player's level."""
    monkeypatch.setattr(cl, 'is_fallout_source', lambda: True)
    assert [cl.source_level(_crea(1500, 2, 20), player) for player in (1, 10, 50)] == [2, 15, 20]
    assert cl.health_and_level(_crea(1500, 2, 20), 50.0, False)[1] == 1500


def test_health_no_auto_calc_actor_can_have_comes_from_the_race():
    """An outsize pool leaves the level alone and is the race's start; one that fits is not outsize."""
    golem = _crea(17, 1, 0, health=51000, flags=0x340)
    assert cl.outsize_pool(golem) == 51000
    assert cl.health_and_level(golem, 51000.0, False) == (0, 17)
    assert cl.outsize_pool(_crea(17, 1, 0, health=32767, flags=0x340)) == 0
    assert cl.outsize_pool(_crea(17, 1, 0, health=51000)) == 0
