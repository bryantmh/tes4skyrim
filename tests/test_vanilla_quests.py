"""A converted quest or sound whose EditorID vanilla Skyrim owns is renamed; others keep theirs."""

import pytest

from tes5_import.base import vanilla_quests
from tes5_import.base.tes5_reader import first_sub, zstr
from tes5_import.dialogue.quest import convert_QUST
from tes5_import.record_types.sound import convert_SOUN


@pytest.fixture(autouse=True)
def _vanilla(monkeypatch):
    """Pin the vanilla names so the test never depends on the local install."""
    names = {b'QUST': {'ms11'}, b'SOUN': {'uimenuok'}, b'SNDR': {'uimenufocus'}}
    monkeypatch.setattr(vanilla_quests, 'vanilla_edids',
                        lambda *signatures: frozenset().union(*(names[s] for s in signatures)))


def _edid(edid: str) -> str:
    """The EDID convert_QUST writes for a one-stage quest named `edid`."""
    rec = {'Signature': 'QUST', 'FormID': '00017839', 'EditorID': edid,
           'DATA.Flags': '0', 'DATA.Priority': '10', 'StageCount': '1',
           'Stage[0].Index': '10'}
    return zstr(first_sub(convert_QUST(rec)[24:], b'EDID'))


def test_clashing_quest_editorid_is_prefixed():
    """Oblivion MS11 must not share Blood on the Ice's name."""
    assert _edid('MS11') == 'TES4MS11'


def test_unclashing_quest_editorid_is_kept():
    """Every other quest keeps its authored name, so nothing else moves."""
    assert _edid('MS48') == 'MS48'


def test_voice_prefix_follows_the_rename():
    """The engine builds the voice path from the written EditorID."""
    assert vanilla_quests.engine_quest_edid('ms11') == 'TES4ms11'
    assert vanilla_quests.engine_quest_edid('') == ''


@pytest.mark.parametrize('authored, written', [
    ('UIMenuOK', 'TES4UIMenuOK'), ('UIMenuFocus', 'TES4UIMenuFocus'), ('MS11', 'MS11'), ('AMBBirds', 'AMBBirds')])
def test_sound_leaves_skyrims_names_alone(authored, written):
    """Skyrim plays its sounds by name, so a converted one never takes a name Skyrim's SOUN or SNDR has."""
    soun = convert_SOUN({'Signature': 'SOUN', 'FormID': '00012345', 'EditorID': authored})[0]
    assert zstr(first_sub(soun[24:], b'EDID')) == written
