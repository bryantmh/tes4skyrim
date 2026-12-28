"""Redguard's greetings: Hello lines in the order their conditions need, and never said by a script."""

import struct
from types import SimpleNamespace

from tes4_export import redguard_greetings as greetings
from tes4_export.redguard_greetings import RANDOM, RANDOM_END, add_greetings, is_greeting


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


def test_a_script_leaves_a_persons_own_greeting_out():
    """Only the person's own greetings are left to the talk."""
    tag = struct.unpack('<i', b'kzz1')[0]
    assert is_greeting('krisand', tag) and not is_greeting('GERRICK', tag) and not is_greeting('NOBODY', tag)


def test_every_group_but_the_last_asks_for_something():
    """A group that asks nothing hides those after it."""
    for groups in greetings.GREETINGS.values():
        assert all(group.get('when') for group in groups[:-1])
