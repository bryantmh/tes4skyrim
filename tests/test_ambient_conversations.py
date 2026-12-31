"""Ambient NPC-to-NPC conversations: who may speak a line, and its shared voice copy.

See: docs/commentary/tes5_import_ambient_conversations.md
"""

import random
import struct
from pathlib import Path
from types import SimpleNamespace

import pytest

from asset_convert.audio.audio_converter import find_voice_copies, organize_voice_files
from asset_convert.sources import output_files
from output_layout import VOICECOPIES_SUFFIX, plugin_ledger_file
from tes5_import.dialogue import voice_gate
from tes5_import.dialogue.ambient import write_voice_copies
from tes5_import.dialogue.ambient.lines import ctda_fields, running_condition, stopped_quests
from tes5_import.dialogue.ambient.logic import any_of, build_atom
from tes5_import.dialogue.ambient.records import Packer, story_manager
from tes5_import.dialogue.ambient.scene import EVENT_ATOMS, Compiler, Gate, sequential
from tes5_import.dialogue.ambient.voices import recorded_voices

#: Voice type FormIDs by EditorID.
_VOICES = {'TES4MaleNord': 1, 'TES4MaleImperial': 2, 'TES4FemaleNord': 3}


@pytest.mark.parametrize('targets, speaks', [
    ('', {1, 2}), ('\tTES4MaleNord,TES4MaleImperial', {1, 2}), ('\tTES4FemaleNord', {3}),
    ('\tTES4MaleNord', {1})])
def test_a_line_is_spoken_by_the_voices_its_files_are_filed_under(monkeypatch, targets, speaks):
    """Its recordings' own voices, unless the voicemap routes one of them elsewhere."""
    monkeypatch.setattr(voice_gate, '_RECORDED_FIDS', {0x10: {1, 2}})
    assert recorded_voices({0x10: 'quest_topic' + targets}, _VOICES) == {0x10: frozenset(speaks)}


def test_a_shared_line_gets_a_copy_of_its_recording(tmp_path):
    """The importer's list reaches the sound stage, which files each recording under both names and prunes neither."""
    out = tmp_path / 'output' / 'Test.esm'
    ledger = plugin_ledger_file(out / 'Test.esm', VOICECOPIES_SUFFIX)
    ledger.parent.mkdir(parents=True, exist_ok=True)
    write_voice_copies(ledger, {0xA1B2: ('tes4acshar_tes4achhello', 0xC3D4)})
    copies = find_voice_copies(tmp_path / 'output', 'Test.esm')
    assert copies == {0xA1B2: ('tes4acshar_tes4achhello', 0xC3D4)}
    folder = tmp_path / 'in' / 'sound' / 'voice' / 'Test.esm' / 'Nord' / 'M'
    folder.mkdir(parents=True)
    (folder / 'greet_hello_0000a1b2_1.mp3').write_bytes(b'line')
    for shared in (1, 0):
        output_files.forget()
        stats = organize_voice_files(str(tmp_path / 'in'), str(out), 'Test.esm', convert_audio=False, voice_copies=copies)
        assert stats['shared'] == shared and not stats['pruned']
    names = sorted(p.name for p in Path(out).rglob('*.mp3'))
    assert names == ['greet_hello_0000a1b2_1.mp3', 'tes4acshar_tes4achhello_0000c3d4_1.mp3']
    write_voice_copies(ledger, {})
    assert not ledger.exists()


def _pool(sizes) -> list:
    """Lines whose conditions are that many two-atom groups, no atom shared."""
    return [SimpleNamespace(fid=i, groups=tuple(frozenset({build_atom(59, i, n), build_atom(59, i, n + 500)})
                                                for n in range(size))) for i, size in enumerate(sizes)]


def _gates(sizes) -> list:
    """The opening checks of a pool."""
    people = SimpleNamespace(all=1, falsifiers=lambda clause, mask, exact: 1)
    walker = SimpleNamespace(translator=SimpleNamespace(groups=lambda ln, state: ln.groups,
                                                        state_read=lambda ln, state: ln.fid), voices={})
    lines = _pool(sizes)
    node = SimpleNamespace(speaker=1, spine=True, state={},
                           options=[SimpleNamespace(parts=[SimpleNamespace(lines=lines)])])
    opening = Compiler(walker, people, frozenset()).event(SimpleNamespace(nodes=[node]))
    return opening.clauses, opening.splits


def test_an_opening_too_big_for_one_check_is_split_never_dropped():
    """Each part keeps an exact check within the budget, and every line is in one part."""
    clauses, splits = _gates([3, 3])
    assert len(clauses) == 9 and not splits
    clauses, (gates,) = _gates([6] * 8)
    assert not clauses and len(gates) > 1
    assert all(gate.clauses and sum(len(c) for _s, c in gate.clauses) <= EVENT_ATOMS for gate in gates)
    assert sorted(','.join(g.key.split('|')[2] for g in gates).split(',')) == [f'{i:08X}' for i in range(8)]


def test_a_split_quest_is_listed_under_a_node_per_gate():
    """A quest that checks itself has one node; one with two splits has a node per pair of gates, under one branch."""
    written, ids = [], {}
    writer = SimpleNamespace(derive_formid=lambda site, key: ids.setdefault(key, 0x800 + len(ids)),
                             add_record=lambda sig, body: written.append((sig, body)))
    gates = [tuple(Gate(f'{s}|{i}', ((s, frozenset({build_atom(59, s, i)})),)) for i in range(2)) for s in range(2)]
    story_manager(writer, 'Amb', 0x1, [('AmbRumors', [(0xA1, ()), (0xA2, (gates[0],)), (0xA3, tuple(gates))], [])],
                  frozenset({5}))
    listed = [sum(quest.to_bytes(4, 'little') in body for sig, body in written if sig == 'SMQN')
              for quest in (0xA1, 0xA2, 0xA3)]
    assert listed == [1, 2, 4]
    assert [sig for sig, _b in written].count('SMBN') == 5
    assert len(ids) == len(written)


@pytest.mark.parametrize('sure, shares', [(0, [(0, 1.0), (1, 1.0)]), (1, [(0, 1.0)])])
def test_a_line_that_may_not_hold_leaves_the_next_one_its_chance(sure, shares):
    """A first line, not Random, takes every pick only when its condition holds in every world."""
    topic = SimpleNamespace(fallback=False)
    first, second = (SimpleNamespace(fid=fid, flags=0) for fid in (1, 2))
    options = [(topic, [(first, 1, sure), (second, 1, 1)])]
    assert sequential(options, [(topic, {1: 1.0}), (topic, {2: 1.0})], 1) == shares


@pytest.mark.parametrize('flags, script, gated', [('1', '', False), ('0', '', True), ('1', 'StopQuest MS45', True)])
def test_a_line_waits_for_its_quest_unless_it_always_runs(flags, script, gated):
    """A quest not start-enabled, or one a script stops, puts GetQuestRunning in front of its lines."""
    quest = {'FormID': '00027815', 'EditorID': 'MS45', 'DATA.Flags': flags}
    condition = running_condition(quest, stopped_quests({'SCPT': [{'SCTX': script}]}))
    assert bool(condition) == gated
    assert not gated or ctda_fields(condition[0]) == (0, 1.0, 56, 0x27815, 0)


@pytest.mark.parametrize('seed', range(20))
def test_any_of_holds_exactly_when_an_alternative_does(seed):
    """Over every truth assignment, and with no clause that another one implies."""
    rng = random.Random(seed)
    atoms = [build_atom(59, i) for i in range(6)]
    alternatives = [tuple(frozenset(rng.sample(atoms, rng.randint(1, 3))) for _ in range(rng.randint(1, 3)))
                    for _ in range(rng.randint(1, 4))]
    clauses = any_of(alternatives, lambda clause: 1)
    for bits in range(1 << len(atoms)):
        true = {atom for i, atom in enumerate(atoms) if bits >> i & 1}
        assert all(c & true for c in clauses) == any(all(g & true for g in alt) for alt in alternatives)
    assert not any(a < b for a in clauses for b in clauses)


def test_topics_are_shared_exactly_when_their_conditions_are_equal(monkeypatch):
    """Two states a line does not test share one topic; two it does test get a topic, and conditions, each."""
    written, asked = [], []
    ids = {}
    translator = SimpleNamespace(state_read=lambda ln, state: (ln.fid, state.get('tested', 0)))
    compiler = SimpleNamespace(w=SimpleNamespace(translator=translator, voices={}))
    writer = SimpleNamespace(derive_formid=lambda site, key: ids.setdefault((site, key), 0x800 + len(ids)))
    packer = Packer(writer, compiler, SimpleNamespace(topic_edid={}))
    monkeypatch.setattr(packer, '_write_topic', lambda fid, *rest: written.append(fid))
    monkeypatch.setattr(packer, '_reference', lambda ident, ln, state, speaker: asked.append(state.get('tested', 0)))
    keys = [(0, (('other', n), ('tested', t)), (0xA1,)) for n, t in ((1, 0), (2, 0), (1, 5))]
    topics = packer._scene_topics(SimpleNamespace(key='k', edid='TES4AC'), 1,
                                  [SimpleNamespace(topic=k) for k in keys], {0xA1: SimpleNamespace(fid=0xA1, topic=7)})
    assert topics[keys[0]] == topics[keys[1]] != topics[keys[2]]
    assert len(written) == len(set(written)) == 2
    assert asked == [0, 5]


def test_only_a_partner_within_reach_starts_the_conversation():
    """The Partner alias asks for GetDistance(Starter) < 200, the engine's own test for letting the scene begin."""
    subs = Packer._quest(SimpleNamespace(edid='TES4AC', name='Talk'), 0x01000800, [])
    starter, partner = subs.split(b'ALST')[1:]
    assert b'CTDA' not in starter
    ctda = partner[partner.index(b'CTDA') + 6:][:32]
    assert struct.unpack('<B3xfH2xI4xI', ctda[:24]) == (0x82, 200.0, 1, 0, 0)
    assert partner.index(b'ALFD') < partner.index(b'CTDA') < partner.index(b'VTCK')
