"""A weak liking between factions that holds aggressive actors back becomes Friend."""

from tes5_import.record_types import actor_common


def _guard(personality: int) -> dict:
    """An arcane guard of Nehrim's first group."""
    return {'Signature': 'CREA', 'FormID': '001D93D0', 'FactionCount': '1', 'Faction[0].FormID': '001D93B5',
            'AIDT.Aggression': '40', 'DATA.Personality': str(personality)}


def _reaction(*members: dict) -> int:
    """The reaction of the first group's faction to the second's, with `members`."""
    faction = {'Signature': 'FACT', 'FormID': '001D93B5', 'RelationCount': '1', 'Relation[0].Faction': '001D93B6',
               'Relation[0].Disposition': '30'}
    actor_common.load_faction_player_reactions({'FACT': [faction], 'CREA': list(members)})
    return actor_common._relation_reaction(faction, 0, False)


def test_a_liking_that_stops_the_attack_is_friend():
    """10 + 30 is not below 40 - 5."""
    assert _reaction(_guard(10)) == actor_common._XNAM_FRIEND


def test_a_liking_too_weak_for_one_member_stays_neutral():
    """At Personality 4 the second guard still attacks."""
    assert _reaction(_guard(10), _guard(4)) == actor_common._XNAM_NEUTRAL
    assert _reaction() == actor_common._XNAM_NEUTRAL
