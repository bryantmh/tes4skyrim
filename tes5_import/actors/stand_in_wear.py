"""The outfit of an actor standing on another (`Template`) that wears something of its own.

`SkyrimOutfit` names one of Skyrim.esm's; `Wear.Model` a mesh of ours for the race `Wear.Race` on the biped slots
`Wear.Slots`, worn with Skyrim's items `Wear.With`: an ARMA, an ARMO nobody can loot and an OTFT, all three the actor's.
See: docs/commentary/tes4_export_redguard.md#dead-creatures
"""
import struct

from ..base.text_reader import get_formid, get_int, get_str
from ..base.writer import pack_formid_subrecord, pack_obnd, pack_record, pack_string_subrecord, pack_subrecord

#: ARMO record flag: not playable, so it is never looted (Skyrim's own creature skins carry it).
NON_PLAYABLE = 0x4
#: BOD2 armor type: clothing.
CLOTHING = 2
#: ARMA DNAM: drawn over the skin, at the priority of Skyrim's robes (MythicDawnRobesAA 000B1453), with no weight slider.
ARMA_DNAM = bytes.fromhex('0c0c00000000001100000000')


def outfit_of(rec: dict, writer) -> int:
    """The FormID of the actor's own outfit, its records written; 0 when it wears its template's."""
    if get_str(rec, 'SkyrimOutfit'):
        return int(get_str(rec, 'SkyrimOutfit'), 16)
    model = get_str(rec, 'Wear.Model')
    return _outfit_with(rec, model, writer) if model else 0


def _outfit_with(rec: dict, model: str, writer) -> int:
    """Write the armature, the item and the outfit that dress the actor in `model`; the outfit's FormID."""
    owner, edid = get_formid(rec, 'FormID'), get_str(rec, 'EditorID')
    race = pack_formid_subrecord('RNAM', get_formid(rec, 'Wear.Race'))
    body = pack_subrecord('BOD2', struct.pack('<II', get_int(rec, 'Wear.Slots'), CLOTHING))
    arma, armo, outfit = (writer.derive_formid(f'{sig}_WEAR', owner) for sig in ('ARMA', 'ARMO', 'OTFT'))
    writer.add_record('ARMA', pack_record('ARMA', arma, 0, b''.join((
        pack_string_subrecord('EDID', f'{edid}WearAA'), body, race, pack_subrecord('DNAM', ARMA_DNAM),
        pack_string_subrecord('MOD2', model), pack_string_subrecord('MOD3', model)))))
    writer.add_record('ARMO', pack_record('ARMO', armo, NON_PLAYABLE, b''.join((
        pack_string_subrecord('EDID', f'{edid}Wear'), pack_obnd(), body, race, pack_subrecord('DESC', b'\x00'),
        pack_formid_subrecord('MODL', arma), pack_subrecord('DATA', struct.pack('<If', 0, 0.0)),
        pack_subrecord('DNAM', struct.pack('<f', 0.0))))))
    worn = [armo] + [int(fid, 16) for fid in get_str(rec, 'Wear.With').split(',') if fid]
    writer.add_record('OTFT', pack_record('OTFT', outfit, 0, pack_string_subrecord('EDID', f'{edid}WearOutfit')
                                          + pack_subrecord('INAM', struct.pack(f'<{len(worn)}I', *worn))))
    return outfit
