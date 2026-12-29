"""Redguard's greetings: Hello lines in the order their conditions need, and never said by a script."""

import struct
from types import SimpleNamespace
from unittest.mock import patch

from tes4_export import redguard_greetings as greetings
from tes4_export.redguard_greetings import RANDOM, RANDOM_END, SMALL_TALK, add_greetings, is_greeting, only_greeters, openers
from tes4_export.redguard_soup import CallStmt, IfStmt, Num


def _conversation(actor: str, topics: list) -> SimpleNamespace:
    """A conversation of `actor` whose dialogue already has `topics`."""
    def topic(edid, name, kind):
        """A new topic at the end."""
        topics.append({'edid': edid, 'name': name, 'kind': kind, 'infos': []})
        return topics[-1]
    return SimpleNamespace(actor=actor, speaker='who', d=SimpleNamespace(topics=topics, topic=topic),
                           condition=lambda atom, flags: (f'{atom.key}={atom.value}', ''))


def _said(edid: str, *conditions) -> dict:
    """A greeting the talk already has."""
    return {'edid': edid, 'kind': 'greeting', 'infos': [{'conditions': [('who', ''), *conditions]}]}


def test_kotaro_shuns_only_the_gremlin():
    """What asks for something stays first, his own greetings follow in order, and the one that asks nothing is last."""
    topics = [_said('always'), _said('asks', ('x', ''))]
    add_greetings(_conversation('KOTARO', topics))
    assert [t['edid'] for t in topics] == ['asks', 'RGKOTAROGreet0', 'RGKOTAROGreet1', 'RGKOTAROGreet2', 'always']
    assert [t['infos'][0]['conditions'][1:] for t in topics[1:4]] == [[('F3=1', '')], [('L:KOTARO:7=0', '')], []]


def test_a_group_of_lines_is_random_to_its_end():
    """One of Krisandra's three lines is picked: all random, the last closing the group; a lone line is not random."""
    topics = []
    add_greetings(_conversation('KRISAND', topics))
    assert [info['random'] for info in topics[0]['infos']] == [RANDOM, RANDOM, RANDOM | RANDOM_END]
    topics = []
    add_greetings(_conversation('YAELI', topics))
    assert topics[0]['infos'][0]['random'] == 0


def test_who_only_greets_may_say_a_line_again():
    """Their lines are marked, a talker's are not."""
    for again in (True, False):
        topics = []
        add_greetings(_conversation('THUGTN4', topics), again)
        assert {info['again'] for topic in topics for info in topic['infos']} == {again}


def test_a_script_leaves_a_persons_own_greeting_out():
    """Only the person's own greetings are left to the talk."""
    tag = struct.unpack('<i', b'kzz1')[0]
    assert is_greeting('krisand', tag) and not is_greeting('GERRICK', tag) and not is_greeting('NOBODY', tag)


def test_every_group_but_the_last_asks_for_something():
    """A group that asks nothing hides those after it."""
    for groups in greetings.GREETINGS.values():
        assert all(group.get('when') for group in groups[:-1])


def test_only_a_script_of_small_talk_is_left_out():
    """A person who also fights keeps the script, as does one with no greeting of theirs."""
    names = [*sorted(SMALL_TALK), 'beginCombat']
    calls = [SimpleNamespace(actor=actor, function=i) for actor in ('THUGTN4', 'Thugtn5', 'NOBODY') for i in range(len(SMALL_TALK))]
    calls.append(SimpleNamespace(actor='THUGTN5', function=names.index('beginCombat')))
    library = SimpleNamespace(soup_def=str, calls=lambda scene: calls)
    with patch.object(greetings, 'function_names', return_value=names):
        assert only_greeters(library, 'ISLAND') == {'THUGTN4'}


def test_openers_are_cyrus_lines_in_the_scripts_order():
    """His lines alone, those inside an if too."""
    said = [CallStmt(0, 1, (Num(7),)), IfStmt(1, [], [CallStmt(2, 2, (Num(8),))]), CallStmt(3, 0, (Num(9),))]
    with patch.object(greetings, 'function_names', return_value=['rtxAnim', 'RTXp', 'RTXpAnim']):
        assert openers(SimpleNamespace(soup_def=str), SimpleNamespace(body=said)) == [7, 8]
