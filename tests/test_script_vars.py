"""The names of the script variables conditions read, in a load order whose plugins share low ids.

See: docs/commentary/tes5_import_conditions.md#script-variable-names
"""

from types import SimpleNamespace

from tes5_import.base.master_export import MasterExport
from tes5_import.base.script_vars import build_script_var_map
from tes5_import.overrides.nested import _nested_info


def _script(fid: str, name: str) -> dict:
    """A script with one variable, `name`, at index 1."""
    return {'Signature': 'SCPT', 'FormID': fid, 'VariableCount': '1', 'Variable[0].Index': '1', 'Variable[0].Name': name}


def _masters(*records, remaps=()) -> MasterExport:
    """The masters' (key, record) `records`."""
    export = MasterExport(records)
    export.remaps = list(remaps)
    return export


def test_a_masters_reference_leaves_the_plugins_quest_of_the_same_low_id_alone():
    """Tale of Two Wastelands: a New Vegas reference numbered as a quest of Fallout 3 took the quest's variables."""
    masters = _masters(('00000A01', _script('00000A01', 'Other')),
                       ('00000A02', {'Signature': 'ACTI', 'FormID': '00000A02', 'SCRI': '00000A01'}),
                       ('00000A03', {'Signature': 'REFR', 'FormID': '00000A03', 'NAME': '00000A02'}),
                       remaps=[{0: 0}])
    own = {'SCPT': [_script('01000A01', 'Demerit')], 'QUST': [{'FormID': '01000A03', 'SCRI': '01000A01'}]}
    found = build_script_var_map(own, masters)
    assert found[0x01000A03] == {1: 'Demerit'}
    assert found[0x00000A03] == found[0x00000A02] == {1: 'Other'}


def test_a_masters_links_are_read_in_its_own_numbering():
    """A master that is the third file here and the second in its own export names its script by its own index."""
    masters = _masters(('02000A01', _script('01000A01', 'Here')), ('01000A01', _script('01000A01', 'NotHere')),
                       ('02000A02', {'Signature': 'QUST', 'FormID': '01000A02', 'SCRI': '01000A01'}),
                       remaps=[{0: 0}, {0: 0, 1: 1}, {0: 0, 1: 2}])
    assert build_script_var_map({}, masters) == {0x02000A02: {1: 'Here'}}


def test_a_new_line_under_a_masters_topic_names_its_variables():
    """Dead Money's followers: 77 conditions of its lines under New Vegas topics read a variable nobody has."""
    ctx = SimpleNamespace(master_export={}, xref=None, well_known={}, replies=[], script_vars={0x01000A03: {2: 'bDeanHired'}})
    line = {'FormID': '01000A05', 'ParentDIAL': '00000A06', 'DATA.Flags': '0', 'ResponseCount': '0', 'ConditionCount': '1',
            'Condition[0].Raw': '000000000000803f4f000000030a0001020000000000000000000000'}
    assert b'::bDeanHired_var' in _nested_info(line, ctx, 0x01000A06)
