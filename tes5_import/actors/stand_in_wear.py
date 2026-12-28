"""The outfit of an actor standing on another (`Template`) that wears something of its own.

`SkyrimOutfit` names one of Skyrim.esm's; `Wear[i].Model` are meshes of ours for the race `Wear.Race` on the biped slots
`Wear[i].Slots`, worn with Skyrim's items `Wear.With`: an ARMA and an ARMO nobody can loot for each, and an OTFT. One that
only lists items (`Item[i]`) wears those.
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
    worn = [_item_of(rec, i, writer) for i in range(get_int(rec, 'WearCount'))]
    worn += [int(fid, 16) for fid in get_str(rec, 'Wear.With').split(',') if fid]
    if not worn:
        return 0
    outfit = writer.derive_formid('OTFT_WEAR', get_formid(rec, 'FormID'))
    writer.add_record('OTFT', pack_record('OTFT', outfit, 0, pack_string_subrecord('EDID', f'{get_str(rec, "EditorID")}WearOutfit')
                                          + pack_subrecord('INAM', struct.pack(f'<{len(worn)}I', *worn))))
    return outfit


def _item_of(rec: dict, index: int, writer) -> int:
    """Write the armature and the item of the mesh `index` the actor wears; the item's FormID."""
    owner, edid, more = get_formid(rec, 'FormID'), get_str(rec, 'EditorID'), str(index or '')
    model = get_str(rec, f'Wear[{index}].Model')
    race = pack_formid_subrecord('RNAM', get_formid(rec, 'Wear.Race'))
    body = pack_subrecord('BOD2', struct.pack('<II', get_int(rec, f'Wear[{index}].Slots'), CLOTHING))
    arma, armo = (writer.derive_formid(f'{sig}_WEAR{more}', owner) for sig in ('ARMA', 'ARMO'))
    writer.add_record('ARMA', pack_record('ARMA', arma, 0, b''.join((
        pack_string_subrecord('EDID', f'{edid}Wear{more}AA'), body, race, pack_subrecord('DNAM', ARMA_DNAM),
        pack_string_subrecord('MOD2', model), pack_string_subrecord('MOD3', model)))))
    writer.add_record('ARMO', pack_record('ARMO', armo, NON_PLAYABLE, b''.join((
        pack_string_subrecord('EDID', f'{edid}Wear{more}'), pack_obnd(), body, race, pack_subrecord('DESC', b'\x00'),
        pack_formid_subrecord('MODL', arma), pack_subrecord('DATA', struct.pack('<If', 0, 0.0)),
        pack_subrecord('DNAM', struct.pack('<f', 0.0))))))
    return armo
