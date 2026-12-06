"""FO3 MQ05's interrogation: the package's GetIsReference names its runner; a Goodbye line does not end a counted talk.

See: docs/commentary/tes5_import_dialogue.md#conversation-runner
"""

import struct
from types import SimpleNamespace

from script_convert import package_tests
from tes5_import.base.text_reader import remap_formid
from tes5_import.dialogue import conversation_scenes_falloutnv as cs

_TOPIC, _QUEST, _AUTUMN, _DAD = 0x0001B415, 0x00014E8B, 0x00019A1F, 0x00019CEF


def _ctda(func: int, param: int, value: float = 1.0, var: int = 0, run_on: int = 0) -> str:
    """A 28-byte Fallout `func(param[, var]) == value` condition, run on the subject or (1) the target."""
    return struct.pack('<B3xfHHIIII', 0, value, func, 0, param, var, run_on, 0).hex()


def _line(fid: int, speaker: int, count: int, choice: bool) -> dict:
    """An exported INFO of the topic said by `speaker` at ConvVar == `count`, linking back to it unless a Goodbye."""
    rec = {'FormID': f'{fid:08X}', 'ParentDIAL': f'{_TOPIC:08X}', 'DATA.NextSpeaker': '0',
           'Condition[0].Raw': _ctda(72, speaker), 'Condition[1].Raw': _ctda(79, _QUEST, count, 3)}
    if choice:
        rec['Choice[0]'] = f'{_TOPIC:08X}'
    return rec


def test_a_goodbye_line_restarts_the_counted_topic():
    """Autumn 0, Dad 1 (a Goodbye, no Choice), Autumn 2, Dad 3: four steps; the restart is the package speaker's."""
    lines = [_line(0x100, _AUTUMN, 0, True), _line(0x101, _DAD, 1, False),
             _line(0x102, _AUTUMN, 2, True), _line(0x103, _DAD, 3, True)]
    index = {'dials': {remap_formid(_TOPIC): {'FormID': f'{_TOPIC:08X}'}},
             'lines': {remap_formid(_TOPIC): lines}}
    roles = ({remap_formid(_AUTUMN)}, {remap_formid(_DAD)})
    steps = cs._walk(index, remap_formid(_TOPIC), roles, counted=True)
    assert [s[4] for s in steps] == ['|0', '|1', '|2', '|3']
    assert [s[1] for s in steps] == [cs.SPEAKER, cs.TARGET, cs.SPEAKER, cs.TARGET]


def test_the_packages_get_is_reference_picks_the_runner():
    """ColonelAutumn placed twice: the package's `GetIsReference MQ05ColonelAutumnRef == 1` names the one that runs it."""
    pack, quest = 0x0101B56B, 0x01014E8B
    mq05_ref, other_ref, dad = (remap_formid(f) for f in (0x000A24F9, 0x0001B52C, 0x00019D09))
    plan = SimpleNamespace(owner_quest={pack: quest},
                           quest_packages={quest: {other_ref: [pack], mq05_ref: [pack]}},
                           needed_aliases={quest: {other_ref, mq05_ref, dad}})
    rec = {'PTDT.Target': '00019D09', 'Condition[0].Raw': _ctda(136, 0x000A24F9)}
    assert cs._cast(rec, pack, plan) == (quest, mq05_ref)
    assert cs._cast({'PTDT.Target': '00019D09'}, pack, plan) is None


def test_an_actor_in_a_scene_runs_no_travel_package():
    """`MQDadRef.GetCurrentAIPackage != 6`: also true while Dad is in a scene (the source's Dialogue package).

    See: docs/commentary/script_convert.md#package-type-tests
    """
    sc = SimpleNamespace(edid='T', property_refs={})
    xref = SimpleNamespace(get_actor_packages_of_type=lambda name, code: ['DadHold'])
    out = package_tests.package_type_test(sc, xref, 'MQDadRef', 'Dad', '!=', 6)
    assert out == '(Dad.GetCurrentScene() || (Dad.GetCurrentPackage() != DadHold))'
    assert package_tests.package_type_test(sc, xref, 'MQDadRef', 'Dad', '==', 6).startswith('(!Dad.GetCurrentScene() &&')
    assert package_tests.package_type_test(sc, xref, 'MQDadRef', 'Dad', '==', 15).startswith('(Dad.GetCurrentScene() ||')
