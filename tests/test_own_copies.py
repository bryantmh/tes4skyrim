"""Own-list copies: an actor's PKID keeps its authored order, a quest package as its unowned copy.

See: docs/commentary/tes5_import_package.md#own-list-copies
"""
import struct
from types import SimpleNamespace

from tes5_import import pipeline_records
from tes5_import.packages.actor_wiring import npc_packages, own_list, set_own_copies, set_quest_packages
from tes5_import.packages.converter import T5_ONCE_PER_DAY
from tes5_import.packages.own_copies import load_time_form, own_copy_records, rewrite_copy

_JAIL_HOLD, _HOME_MEAL, _COPY = 0x0102ABA3, 0x0102FBC5, 0x01FF0001


def setup_function():
    """Red's case: the jail Travel is quest-owned and has a copy; the meal is her own package."""
    set_quest_packages({_JAIL_HOLD})
    set_own_copies({_JAIL_HOLD: _COPY})


def teardown_function():
    """Leave no run state behind."""
    set_quest_packages(())
    set_own_copies({})


def test_quest_package_becomes_its_copy_in_place():
    """The copy takes the original's slot, ahead of the schedule it outranks in the source."""
    assert npc_packages([_JAIL_HOLD, _HOME_MEAL]) == [_COPY, _HOME_MEAL]
    assert own_list([_JAIL_HOLD, _HOME_MEAL]) == [_COPY, _HOME_MEAL]


def test_quest_package_without_copy_stays_off_the_list():
    """A quest package with no copy (a force greet) never reaches an NPC's PKID."""
    set_own_copies({})
    assert npc_packages([_JAIL_HOLD, _HOME_MEAL]) == [_HOME_MEAL]


def test_placed_types_copy_as_is_others_hold_at_editor_location():
    """Travel keeps its location; a Sandbox becomes a Travel to the editor location, same conditions."""
    travel = {'PKDT.Type': '6', 'PLDT.Type': '0', 'PLDT.Location': '0002AB9B', 'ConditionCount': '1'}
    assert load_time_form(travel) is travel
    sandbox = {'PKDT.Type': '12', 'PLDT.Type': '1', 'PLDT.Location': '00036F5F', 'PTDT.Type': '0',
               'ConditionCount': '3'}
    held = load_time_form(sandbox)
    assert (held['PKDT.Type'], held['PLDT.Type'], held['PLDT.Location']) == ('6', '3', '00000000')
    assert held['ConditionCount'] == '3' and 'PTDT.Type' not in held


def test_copy_record_is_renamed_and_loses_once_per_day():
    """The rewrite suffixes the EditorID and clears Once Per Day, leaving the rest as converted."""
    pkdt = struct.pack('<I', T5_ONCE_PER_DAY | 0x4) + b'\0' * 8
    data = struct.pack('<4sH', b'EDID', 4) + b'Red\0' + struct.pack('<4sH', b'PKDT', 12) + pkdt
    out = rewrite_copy(data)
    assert out[:6] == struct.pack('<4sH', b'EDID', 11) and out[6:17] == b'RedOwnList\0'
    assert struct.unpack_from('<I', out, 23)[0] == 0x4


def test_no_copy_no_record():
    """A package without a planned copy emits nothing extra."""
    assert own_copy_records({'FormID': '0002FBC5'}, None) == []


def test_overridden_master_package_still_writes_its_copy(monkeypatch):
    """A master's package this plugin overrides keeps the copy its actors' PKID lists name.

    Without it the PKID names a missing form and the engine's load loops forever (Better Cities Full.esp).
    """
    monkeypatch.setattr(pipeline_records, 'own_copy_records', lambda rec, ctx: [b'COPY'])
    monkeypatch.setattr(pipeline_records, 'combat_copy_records', lambda records: [])
    for override, expected in ((b'OVERRIDE', [b'OVERRIDE', b'COPY']), (b'', [b'COPY'])):
        ctx = SimpleNamespace(build=lambda rec, sig, out=override: SimpleNamespace(record_bytes=out))
        assert pipeline_records.pack_records(SimpleNamespace(ctx=ctx, pack_ctx=None), {}) == expected
