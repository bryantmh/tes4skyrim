"""Conjured weapons carry vanilla's bound weapon flags, and effect clones are named or hidden.

See: docs/commentary/tes5_import_magic.md#bound-items
"""

import struct

import pytest

from tes5_import.record_types import equipment, magic, magic_variants

#: Output FormIDs of the sword a spell conjures and of the one only an ability holds out.
_CONJURED, _HELD_OUT = 0x0002627C, 0x00026270


class _Writer:
    """Just enough of PluginWriter: derived ids and the records added."""

    def __init__(self):
        """No records yet."""
        self.records = []

    def derive_formid(self, site: str, key) -> int:
        """A new fake id."""
        return 0x01000800 + len(self.records)

    def add_record(self, sig: str, data: bytes) -> None:
        """Keep one record."""
        self.records.append((sig, data))


def _effect(fid: str, code: str, item: int) -> dict:
    """A bound weapon MGEF."""
    return {'FormID': fid, 'EditorID': code, 'FULL': f'Bound {code}', 'DATA.Flags': '139538', 'DATA.BaseCost': '1.0',
            'DATA.AssocItem': f'{item:08X}', 'DATA.School': '1', 'DATA.ResistValue': '4294967295'}


def _spell(code: str, kind: int) -> dict:
    """A one-effect spell of SPIT.Type `kind`."""
    return {'Signature': 'SPEL', 'FormID': '000A97B9', 'EditorID': 'BoundSpell', 'SPIT.Type': str(kind),
            'EffectCount': '1', 'Effect[0].EFID': code, 'Effect[0].Type': 'Self', 'Effect[0].Duration': '45'}


@pytest.fixture
def effects():
    """Two registered bound weapon effects: BWSW is cast, BW01 only an ability's."""
    magic.set_assoc_item_index({}, {_CONJURED: 'WEAP', _HELD_OUT: 'WEAP'})
    records = [_effect('00001857', 'BWSW', _CONJURED), _effect('00001858', 'BW01', _HELD_OUT)]
    magic_variants.reset()
    magic.register_mgef_formids(records)
    yield records
    magic_variants.index_conjured_weapons([], [], {})


def test_only_a_weapon_a_cast_conjures_is_a_bound_weapon(effects):
    """A sword an ability holds out may also be loot, so it stays an ordinary one."""
    assert magic_variants.index_conjured_weapons(effects, [_spell('BWSW', 0), _spell('BW01', 4)], {}) == 1
    flags = {fid: equipment._weapon_dnam({'FormID': f'{fid:08X}'}, 1, 1.0, 1.0) for fid in (_CONJURED, _HELD_OUT)}
    conjured, held_out = (flags[fid] for fid in (_CONJURED, _HELD_OUT))
    assert struct.unpack_from('<I', conjured, 12)[0] & 0x88 == 0x88
    assert struct.unpack_from('<I', conjured, 40)[0] == 0x2000
    assert not struct.unpack_from('<I', held_out, 12)[0] & 0x88 and not struct.unpack_from('<I', held_out, 40)[0]


def test_an_ability_holds_out_a_copy_of_a_conjured_weapon(effects):
    """The engine deletes a flagged weapon no cast holds, so an ability's script hands out an unflagged copy, made once."""
    sword = {'FormID': f'{_CONJURED:08X}', 'EditorID': 'BoundSword', 'DATA.Type': '0'}
    magic_variants.index_conjured_weapons(effects, [_spell('BWSW', 0), _spell('BWSW', 4)], {_CONJURED: sword})
    writer = _Writer()
    copy = equipment._held_weapon(_CONJURED, writer)
    weapons = [data for sig, data in writer.records if sig == 'WEAP']
    assert copy != _CONJURED and equipment._held_weapon(_CONJURED, writer) == copy and len(weapons) == 1
    assert struct.unpack_from('<I', weapons[0], 12)[0] == copy
    dnam = weapons[0].index(b'DNAM') + 6
    assert not struct.unpack_from('<I', weapons[0], dnam + 40)[0] and b'BoundSwordHeld' in weapons[0]
    assert equipment._held_weapon(_HELD_OUT, writer) == _HELD_OUT


def test_a_scripted_bound_item_keeps_its_effects_name(effects):
    """The script clone shows the source effect's name in the magic menu."""
    writer = _Writer()
    assert magic_variants.bound_script_variant(0x1858, _HELD_OUT, writer)
    assert b'Bound BW01\0' in writer.records[0][1] and b'MDOB' in writer.records[0][1]


def test_a_stand_in_effect_is_hidden():
    """A clone of a vanilla stand-in does nothing and has no name, so the magic menu leaves it out."""
    writer = _Writer()
    magic_variants.reset()
    fid = magic_variants.delivery_variant(0x0003EB15, 0, 0, writer)
    flags = struct.unpack_from('<I', magic_variants._parts_of(fid)[2], magic.O_FLAGS)[0]
    assert fid != 0x0003EB15 and flags & magic.F_HIDE_IN_UI
