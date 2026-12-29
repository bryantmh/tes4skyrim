"""How strong Redguard's fighters are: the level from health and blows, the stats from Skyrim's bandits."""

from types import SimpleNamespace

from tes4_export.redguard_fighters import blows, combat_sections, fighter_level, stat_lines
from tes5_import.actors.combat_style import actor_combat_style

INI = ('[attack04]\ndamage = 10 ; usual\n[attack57]\ndamage = 2\n[attack58]\ndamage = 3\n[attack61]\ndamage = 0\n'
       '[attack63]\ntype = 2\nnum_attacks = 3\nattack00 = 57\nattack01 = 58\nattack02 = 61\n[taunt01]\ntype = 1\n')


def people_of(scenes: dict, doubles=()) -> SimpleNamespace:
    """A People of actors written as attribute dicts."""
    return SimpleNamespace(scenes=scenes, table={'doubles': dict(doubles)}, attacks=combat_sections(INI, 'attack'),
                           value=lambda actor, name: actor.get(name, 0))


def test_a_combination_counts_each_blow_that_hurts():
    """A combination is its parts' damage, a harmless part left out."""
    attacks = combat_sections(INI, 'attack')
    assert blows(attacks, 63) == [2, 3] and blows(attacks, 4) == [10] and blows(attacks, 61) == []


def test_level_is_health_times_blow():
    """50 health is level 5 at the usual blow and 1 at a pirate's; harmless attacks are 1, no attack the usual blow."""
    def level(attack):
        """The level of 50 health with this one attack."""
        return fighter_level(people_of({'A': {'X': {'attr_health': 50, 'attr_attack_single': attack}}}), 'X')
    assert (level(4), level(63), level(61), level(0)) == (5, 1, 1, 5)


def test_the_strongest_version_counts():
    """A person's double in a later scene sets the level; somebody with no health anywhere has none."""
    people = people_of({'A': {'RICHTON': {}, 'COYLE': {}}, 'B': {'RICHTONP': {'attr_health': 250, 'attr_attack_single': 4}}},
                       {'RICHTONP': 'RICHTON'})
    assert (fighter_level(people, 'RICHTON'), fighter_level(people, 'COYLE')) == (25, 0)


def test_stats_are_skyrims_bandits():
    """Level 1 and 28 are Skyrim's records, 7 is halfway between its 5 and 9."""
    assert stat_lines(1)[:3] == ['ACBS.Level=1', 'DATA.Health=35', 'ACBS.Fatigue=70']
    assert 'DATA.Health=174' in stat_lines(7) and 'DATA.Health=497' in stat_lines(28)


def test_the_named_skyrim_style_is_used():
    """SkyrimCombatStyle is the actor's CSTY."""
    assert actor_combat_style({'SkyrimCombatStyle': '0003BE1B'}) == 0x3BE1B
