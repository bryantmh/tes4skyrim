"""A greeting its actor's own script starts waits for the variable that script sets."""
import struct

from tes5_import.packages.greet_after_check import goodbye_greetings, greetings_after_a_check

STAGE_10 = struct.pack('<IfIII4x', 0, 10.0, 58, 0x011D3BC9, 0).hex()
SCRIPT = ('begin GameMode\r\nif ( Player.GetDistance MelvinRef < 250 ) && ( state == 1 ) && ( GetStage MQ09 == 10 )'
          '\r\n\tevp\r\n\tset waiting to 2\r\nendif\r\nend')


def _records(script: str) -> dict:
    """One actor, placed once, with a Find at the player gated on MQ09 stage 10."""
    return {'QUST': [{'FormID': '011D3BC9', 'EditorID': 'MQ09'}], 'SCPT': [{'FormID': '01000001', 'SCTX': script}],
            'PACK': [{'FormID': '01000002', 'PKDT.Type': '0', 'PTDT.Target': '00000014', 'ConditionCount': '1',
                      'Condition[0].Raw': STAGE_10}],
            'NPC_': [{'FormID': '01000003', 'SCRI': '01000001', 'AIPackageCount': '1', 'AIPackage[0]': '01000002'}],
            'ACHR': [{'FormID': '01000004', 'NAME': '01000003'}]}


def test_the_greeting_tests_what_the_script_sets():
    """Melvin's MQ09 shape: the package reads the variable his distance check leaves behind."""
    (ref, variable, value), = greetings_after_a_check(_records(SCRIPT)).values()
    assert ref & 0xFFFFFF == 4 and variable == '::waiting_var' and value == 2


def test_other_scripts_leave_the_greeting_alone():
    """No distance check, another stage, or no `evp`: no gate."""
    for old, new in (('Player.GetDistance MelvinRef < 250', 'state == 0'), ('== 10', '== 20'), ('evp', 'look player')):
        assert greetings_after_a_check(_records(SCRIPT.replace(old, new))) == {}


def test_only_a_stage_whose_every_greeting_ends_the_talk():
    """Melvin's one stage-10 line is a Goodbye; a second line that stays open keeps vanilla's template.

    An Ambush (type 9) greets too, an Accompany (7) does not.
    """
    line = {'ParentDIAL': '000000C8', 'DATA.Flags': '5', 'ConditionCount': '1', 'Condition[0].Raw': STAGE_10}
    records = {**_records(SCRIPT), 'INFO': [line]}
    assert {fid & 0xFFFFFF for fid in goodbye_greetings(records)} == {2}
    for kind, greets in (('9', {2}), ('7', set())):
        records['PACK'][0]['PKDT.Type'] = kind
        assert {fid & 0xFFFFFF for fid in goodbye_greetings(records)} == greets
    records['PACK'][0]['PKDT.Type'] = '0'
    records['INFO'].append({**line, 'DATA.Flags': '0'})
    assert goodbye_greetings(records) == set()
