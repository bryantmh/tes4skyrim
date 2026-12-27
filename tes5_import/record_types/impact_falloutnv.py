"""FO3/FNV impacts and effects: IPCT, IPDS, EXPL and ADDN records, so a gun's
`INAM` names its own ballistic impact set, a projectile its explosion and a
mesh's addon node its own particle effect.

FNV's IPCT `DATA` (24 bytes) and `DODT` (36) are byte-compatible with
TES5's; the IPDS is twelve IPCT slots in a fixed material order that map to
Skyrim MATTs; EXPL keeps every DATA field but reorders them; ADDN moves to
its converted index.
See: docs/commentary/tes4_export_falloutnv.md#impacts
"""

import struct

from asset_convert.nif.addon_nodes_falloutnv import addon_index

from ..actors.radiation_burst_falloutnv import burst_object
from ..base.text_reader import get_hex_bytes
from ..base.writer import (pack_formid_subrecord, pack_obnd, pack_record,
                           pack_string_subrecord, pack_subrecord)
from .common import get_float, get_formid, get_int, get_str, prefix_path
from .projectile_falloutnv import sndr_of
from .reference_falloutnv import convertible

#: IPCT DATA flag bit 0: the impact places no decal.
_NO_DECAL_DATA = 0x01

#: IPCT DATA's effect orientation (its second field) for an effect laid along the surface's normal.
_SURFACE_NORMAL = '00000000'
#: DODT decal data size, identical in both games.
_DODT_SIZE = 36
#: Skyrim MATT FormIDs per FNV IPDS slot name, the vanilla material each names first.
IMPACT_SLOT_MATERIALS = (
    ('Stone', (0x12F34, 0x12F36, 0x12F35)),
    ('Dirt', (0x12F38, 0x1C151)),
    ('Grass', (0x12F46,)),
    ('Glass', (0x12F39,)),
    ('Metal', (0x12F3C, 0x624B4, 0x12F3A)),
    ('Wood', (0x12F42, 0x12F41)),
    ('Organic', (0x12F3F,)),
    ('Cloth', (0x12F37, 0x388FC)),
    ('Water', (0x12F40,)),
    ('HollowMetal', (0x12F3B,)),
    ('OrganicBug', (0x10D5CC,)),
    ('OrganicGlow', (0xD309F,)),
)

#: The materials Skyrim's own blood lands on: BloodSprayImpactSetRed (0001F82A).
SPLATTER_MATERIALS = (
    0x12F34, 0x12F35, 0x12F36, 0x12F37, 0x12F38, 0x12F39, 0x12F3A, 0x12F3B, 0x12F3C, 0x12F3D, 0x12F3E,
    0x12F3F, 0x12F40, 0x12F41, 0x12F42, 0x12F43, 0x12F44, 0x12F45, 0x12F46, 0x12F47, 0x12F48, 0x1686A,
    0x1686B, 0x16978, 0x16979, 0x18401, 0x1A353, 0x1C151, 0x1EFF7, 0x21340, 0x28E99, 0x2EE2C, 0x2EE2D,
    0x2FD39, 0x363B0, 0x388FB, 0x388FC, 0x43DCC, 0x4D2B3, 0x50AFA, 0x50DBE, 0x5178C, 0x52798, 0x52ED0,
    0x5A28F, 0x5ADD4, 0x5CF14, 0x624AE, 0x624B4, 0x70343, 0x77251, 0x774B6, 0x774C0, 0x774C1, 0x774C2,
    0x84782, 0x876B5, 0x876B8, 0x9150B, 0x9644C, 0x97786, 0xAF63D, 0xC1AD7, 0xC6FB1, 0xC8244, 0xD309F,
    0xD6C11, 0xD9B1E, 0xE64A6, 0xE64A9, 0xE7527, 0xE7530, 0xE7714,
)


def flatten_blast_areas(by_type: dict) -> int:
    """Clear the Area of every enchantment only explosions carry, so a burn lands once per actor; how many were.

    See: docs/commentary/tes4_export_falloutnv.md#blast-enchantment-area
    """
    held = {get_formid(rec, 'EITM') for rec in by_type.get('WEAP', [])}
    blasts = {get_formid(rec, 'EITM') for rec in by_type.get('EXPL', [])} - held - {0}
    flat = 0
    for rec in by_type.get('ENCH', []):
        keys = [key for key in rec if key.endswith('].Area') and get_int(rec, key)]
        if keys and get_formid(rec, 'FormID') in blasts:
            rec.update(dict.fromkeys(keys, '0'))
            flat += 1
    return flat


def convert_IPCT(rec: dict, writer=None, own_id: int = 0) -> bytes:
    """A FNV IPCT as a TES5 IPCT (`own_id` instead of its id if given): model, DATA with result
    Default, the decal (DODT + TXST) when both are authored, else No Decal Data, and both sounds as SNDRs."""
    subs = pack_string_subrecord('EDID', get_str(rec, 'EditorID'))
    model = get_str(rec, 'Model.MODL')
    if model:
        subs += pack_string_subrecord('MODL', prefix_path(model))
    data = bytearray(bytes.fromhex(get_str(rec, 'DATA') or '').ljust(24, b'\0')[:24])
    dodt = get_hex_bytes(rec, 'DODT')
    decal = (len(dodt) == _DODT_SIZE and get_formid(rec, 'DNAM')
             and convertible(rec.get('DNAM')))
    if not decal:
        data[20] |= _NO_DECAL_DATA
    data[21:24] = b'\0\0\0'
    subs += pack_subrecord('DATA', bytes(data))
    if decal:
        subs += pack_subrecord('DODT', dodt)
        subs += pack_formid_subrecord('DNAM', get_formid(rec, 'DNAM'))
    for sig in ('SNAM', 'NAM1'):
        fid = sndr_of(writer, get_formid(rec, sig))
        if fid:
            subs += pack_formid_subrecord(sig, fid)
    return pack_record('IPCT', own_id or get_formid(rec, 'FormID'),
                       get_int(rec, 'RecordFlags'), subs)


def _link(rec: dict, key: str) -> int:
    """A FormID field, 0 when it names a record this run does not write."""
    return get_formid(rec, key) if convertible(rec.get(key)) else 0


def convert_EXPL(rec: dict, writer=None) -> bytes:
    """A FNV EXPL as a TES5 EXPL.

    TES5 DATA (52 bytes, the size 136 of Skyrim.esm's 143 use): light,
    sound 1, sound 2 (SNDRs), impact set, placed object, spawn projectile
    (none), force, damage, radius, IS radius, vertical offset (0, as in
    116), flags, sound level. FNV's radiation block becomes the placed
    object when the blast places none (`burst_object`); a link to a record
    type this run does not write is nulled.
    See: docs/commentary/tes4_export_falloutnv.md#explosions
    """
    subs = pack_string_subrecord('EDID', get_str(rec, 'EditorID'))
    subs += pack_obnd(*(get_int(rec, f'OBND.{k}') for k in
                        ('X1', 'Y1', 'Z1', 'X2', 'Y2', 'Z2')))
    if get_str(rec, 'FULL'):
        subs += pack_string_subrecord('FULL', get_str(rec, 'FULL'))
    model = get_str(rec, 'Model.MODL')
    if model:
        subs += pack_string_subrecord('MODL', prefix_path(model))
    for sig in ('EITM', 'MNAM'):
        if _link(rec, sig):
            subs += pack_formid_subrecord(sig, _link(rec, sig))
    subs += pack_subrecord('DATA', struct.pack(
        '<6I5f2I', _link(rec, 'DATA.Light'),
        sndr_of(writer, get_formid(rec, 'DATA.Sound1')),
        sndr_of(writer, get_formid(rec, 'DATA.Sound2')),
        _link(rec, 'DATA.ImpactDataSet'), _link(rec, 'INAM') or burst_object(writer, rec), 0,
        get_float(rec, 'DATA.Force'), get_float(rec, 'DATA.Damage'),
        get_float(rec, 'DATA.Radius'), get_float(rec, 'DATA.ISRadius'), 0.0,
        get_int(rec, 'DATA.Flags'), get_int(rec, 'DATA.SoundLevel', 1)))
    return pack_record('EXPL', get_formid(rec, 'FormID'),
                       get_int(rec, 'RecordFlags'), subs)


def convert_ADDN(rec: dict, writer=None) -> bytes:
    """A FNV ADDN as a TES5 ADDN at its moved index (`addon_index`), the
    sound as an SNDR; DNAM keeps the particle cap, flags 0 become 1 (every
    vanilla ADDN has 1 or 3).
    See: docs/commentary/tes4_export_falloutnv.md#addon-nodes
    """
    subs = pack_string_subrecord('EDID', get_str(rec, 'EditorID'))
    subs += pack_obnd(*(get_int(rec, f'OBND.{k}') for k in
                        ('X1', 'Y1', 'Z1', 'X2', 'Y2', 'Z2')))
    model = get_str(rec, 'Model.MODL')
    if model:
        subs += pack_string_subrecord('MODL', prefix_path(model))
    subs += pack_subrecord('DATA', struct.pack(
        '<I', addon_index(get_int(rec, 'DATA.Index'))))
    sound = sndr_of(writer, get_formid(rec, 'SNAM'))
    if sound:
        subs += pack_formid_subrecord('SNAM', sound)
    cap, flags = struct.unpack('<HH', get_hex_bytes(rec, 'DNAM').ljust(4, b'\0')[:4])
    subs += pack_subrecord('DNAM', struct.pack('<HH', cap, flags or 1))
    return pack_record('ADDN', get_formid(rec, 'FormID'),
                       get_int(rec, 'RecordFlags'), subs)


def convert_IPDS(rec: dict, writer=None) -> bytes:
    """A FNV IPDS as a TES5 IPDS: one PNAM (MATT, IPCT) pair per material
    each filled slot names."""
    subs = pack_string_subrecord('EDID', get_str(rec, 'EditorID'))
    for slot, materials in IMPACT_SLOT_MATERIALS:
        ipct = get_formid(rec, f'DATA.{slot}')
        if ipct:
            for matt in materials:
                subs += pack_subrecord('PNAM', struct.pack('<II', matt, ipct))
    return pack_record('IPDS', get_formid(rec, 'FormID'),
                       get_int(rec, 'RecordFlags'), subs)


def gore_sprays(by_type: dict, sets: set, writer, form_ref) -> dict:
    """{IPDS ref: {model, splatter}} of the impact sets FO3/FNV body parts bleed by, for LegacyRuntime.

    FO3 spawns the impact's model at the wound and throws its decal at whatever the spray reaches; Skyrim plays a
    set only on the materials it lists, so each decal gets an IPCT and an IPDS of its own for every surface.
    See: docs/commentary/asset_convert_falloutnv.md#what-a-cut-leaves-behind
    """
    impacts = {get_formid(rec, 'FormID'): rec for rec in by_type.get('IPCT', [])}
    out = {}
    for rec in by_type.get('IPDS', []):
        fid = get_formid(rec, 'FormID')
        slots = (get_formid(rec, f'DATA.{slot}') for slot, _ in IMPACT_SLOT_MATERIALS)
        impact = next((impacts[slot] for slot in slots if slot in impacts), None)
        if fid not in sets or impact is None:
            continue
        model = get_str(impact, 'Model.MODL')
        out[form_ref(fid)] = {'model': prefix_path(model) if model else '',
                              'splatter': form_ref(_splatter_set(impact, fid, writer))}
    return out


def _splatter_set(impact: dict, fid: int, writer) -> int:
    """Mint the decal of `impact` alone, flat on every surface, for the set `fid`; the new IPDS, 0 without a decal.

    BGSDecalEmitter::Update lays each decal along the surface's normal, whatever orientation the impact has.
    See: docs/commentary/asset_convert_falloutnv.md#what-a-cut-leaves-behind
    """
    if not (get_formid(impact, 'DNAM') and convertible(impact.get('DNAM')) and get_hex_bytes(impact, 'DODT')):
        return 0
    name = get_str(impact, 'EditorID')
    decal, decals = (writer.derive_formid(kind, f'{fid & 0xFFFFFF:06X}') for kind in ('GORE_SPLAT', 'GORE_SPLATS'))
    alone = {key: value for key, value in impact.items() if key not in ('Model.MODL', 'SNAM', 'NAM1')}
    alone['EditorID'] = f'TES4Splat{name}'
    data = get_str(impact, 'DATA').ljust(16, '0')
    alone['DATA'] = data[:8] + _SURFACE_NORMAL + data[16:]
    writer.add_record('IPCT', convert_IPCT(alone, writer, decal))
    subs = pack_string_subrecord('EDID', f'TES4Splats{name}')
    for material in SPLATTER_MATERIALS:
        subs += pack_subrecord('PNAM', struct.pack('<II', material, decal))
    writer.add_record('IPDS', pack_record('IPDS', decals, 0, subs))
    return decals
