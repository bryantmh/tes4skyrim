"""The two Enderal mods: the start mod's takeover and default objects, and Nehrim's progression records.

See: docs/commentary/enderal.md
"""
import struct
from types import SimpleNamespace

import pytest

from tes5_import.base.writer import count_records_and_groups
from tools.release import make_enderal_nehrim_esp as progression
from tools.release import make_enderal_select_esp as start
from tools.release.make_game_select_esp import pack_script_entry, pack_wstring, prologue_for, travel_label


def _record(sig, fid, **subs):
    """A parsed record: subrecord name (its first four letters) to data, or a list of data."""
    pairs = [(k, d) for k, v in subs.items() for d in (v if isinstance(v, list) else [v])]
    return SimpleNamespace(type=sig, form_id=fid, flags=0,
                           subrecords=[SimpleNamespace(type=k, data=d) for k, d in pairs])


def _name(text):
    """A zero-terminated EditorID."""
    return text.encode() + b'\0'


def _mq101(function='Fragment_332'):
    """Enderal's MQ101 VMAD: one script, two fragments, no aliases."""
    fragments = b''.join(struct.pack('<IIB', stage, 0, 1) + pack_wstring('QF_MQ101') + pack_wstring(name)
                         for stage, name in ((0, 'Fragment_2'), (10, function)))
    return (struct.pack('<HHH', 5, 2, 1) + pack_script_entry('QF_MQ101', {'MQP01': 0x46F1A})
            + struct.pack('<BH', 2, 2) + pack_wstring('QF_MQ101') + fragments + struct.pack('<H', 0))


def test_the_takeover_replaces_only_the_new_game_fragment():
    """Stage 10 runs ours, stage 0 stays, and both scripts are attached."""
    vmad = start.takeover_vmad(_mq101())
    assert struct.unpack_from('<H', vmad, 4)[0] == 2
    assert pack_wstring('RunTakeover') in vmad and pack_wstring('Fragment_332') not in vmad
    assert pack_wstring('Fragment_2') in vmad and vmad.count(pack_wstring('EnderalGameSelectMQ101')) == 2


def test_a_changed_enderal_is_refused():
    """An update that renames the fragment stops the build."""
    with pytest.raises(SystemExit, match='refusing'):
        start.takeover_vmad(_mq101('Fragment_9'))


def test_default_objects_are_enderals_but_the_battle_music():
    """Update.esm wins over Skyrim.esm; a form of Update's own and the battle music are left out."""
    base = _record('DOBJ', 0x31, DNAM=b'AAAA' + struct.pack('<I', 1) + b'BTMS' + struct.pack('<I', 2)
                   + b'BBBB' + struct.pack('<I', 3))
    update = _record('DOBJ', 0x31, DNAM=b'BBBB' + struct.pack('<I', 4) + b'CCCC' + struct.pack('<I', 0x01000005))
    packed = start.default_objects([base, update])
    assert packed.endswith(b'AAAA' + struct.pack('<I', 1) + b'BBBB' + struct.pack('<I', 4))
    assert b'BTMS' not in packed and b'CCCC' not in packed


def test_the_menus_offer_enderal_first():
    """Enderal takes Skyrim's place, and every other world keeps its id."""
    assert travel_label(0, 1, start.GAMES) == 'Return to Enderal'
    assert travel_label(3, 0, start.GAMES) == 'Begin Nehrim'
    assert 'cart of prisoners' not in prologue_for(0, start.GAMES)


def test_the_holding_cell_is_one_group_with_its_two_references():
    """CELL group, block, sub-block, cell, children, persistent children, marker and floor."""
    assert count_records_and_groups(start.build_holding_cell()) == 8


def test_only_merchants_who_deal_in_books_are_stocked():
    """A vendor faction counts when its list holds VendorItemBook; a shared chest or list counts once."""
    def dealer(fid, chest, sells):
        """A vendor faction."""
        return _record('FACT', fid, VENC=struct.pack('<I', chest), VEND=struct.pack('<I', sells))
    book, food = struct.pack('<I', progression.VENDOR_ITEM_BOOK), struct.pack('<I', 0x8CDEA)
    records = [_record('FLST', 10, LNAM=[food, book]), _record('FLST', 11, LNAM=[food]),
               dealer(1, 100, 10), dealer(2, 101, 11), dealer(3, 100, 10), _record('FACT', 4)]
    assert progression.book_merchants(records) == ([100], [10])


def test_training_books_are_offered_by_tier():
    """The skill level in the EditorID sets the tier; other potions are not books."""
    records = [_record('ALCH', 3, EDID=_name('_00E_HandwerksbuchSmithingTo99')),
               _record('ALCH', 2, EDID=_name('_00E_LehrbuchBlockTo50')),
               _record('ALCH', 1, EDID=_name('_00E_Lehrbuch_Plus2Skillpoints'))]
    assert progression.training_books(records) == [[], [2], [], [3]]


def test_a_nehrim_without_a_needed_record_is_refused():
    """The missing EditorIDs are named."""
    with pytest.raises(SystemExit, match='Lernpunkte'):
        progression.nehrim_forms([_record('GLOB', 5, EDID=_name('EP'))])
