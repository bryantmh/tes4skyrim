"""An actor whose game never lets its Aggression start a fight converts to Skyrim's Aggression 0."""

import pytest

from tes5_import.actors import disposition
from tes5_import.record_types.actor_common import build_aidt, load_faction_player_reactions

_OBLIVION = {'Signature': 'GMST', 'EditorID': 'fFightAggrBase', 'DATA.Value': '-55.0'}


@pytest.fixture(autouse=True)
def _usual_line():
    """Leave the usual line behind for other tests."""
    yield
    disposition.load_calm_aggression(None)


def _tier(aggression: int, *settings: dict, masters: dict = None) -> int:
    """The converted Aggression of an actor in a plugin with `settings`."""
    load_faction_player_reactions({'GMST': list(settings)}, masters)
    return build_aidt({'AIDT.Aggression': str(aggression)})[0]


def test_nehrim_authors_no_fight_setting():
    """The engine's -80: 30 never fights, 31 does."""
    assert (_tier(7), _tier(30), _tier(31)) == (0, 0, 1)


def test_oblivion_and_its_dependents_keep_five():
    """Its own setting and a master's give the same line."""
    assert (_tier(5, _OBLIVION), _tier(6, _OBLIVION)) == (0, 1)
    assert _tier(6, masters={'00000001': _OBLIVION}) == 1
