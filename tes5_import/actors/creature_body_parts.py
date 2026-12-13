"""Generated creature body part data (BPTD): one per (model folder, authored body part data).

Each record has the vanilla DogBodyPartData layout (Head part, then Torso part) with this
skeleton's own ragdoll bones as node names, so hits and havok grabs bind. A folder whose
creatures name one authored BPTD (CREA PNAM; none for TES4) keeps its folder-keyed FormID;
a folder with several gets one record per authored BPTD, so each FO3/FNV creature reaches its
own limbs. Allocated at the END of the import so no other generated FormID moves.
See: docs/commentary/asset_convert_falloutnv.md#dismemberment
"""

import struct

from ..base.writer import pack_record, pack_string_subrecord, pack_subrecord
from ..overrides.adoption import generated_formid
from .creature_races import creature_project, race_body_parts

#: Vanilla DogBodyPartData (0x0004FBF5) Torso BPND payload, verbatim (part type 0).
_BPND_TORSO = bytes.fromhex(
    '0000803F000005FF640000000000000000000000000000000000803F00000000000000'
    '00000000000000803F00000000000000000000000000000000000000000000000000000'
    '00000000000000000000000803F')
#: Vanilla DogBodyPartData Head BPND payload, verbatim (part type 1).
_BPND_HEAD = bytes.fromhex(
    '0000803F000105FF640000000000000000000000000000000000803F00000000000000'
    '00000000000000803F00000000000000000000000000000000000000000000000000000'
    '00000000000000000000000803F')
_BPTD_MODT = bytes.fromhex('020000000000000000000000')

#: (folder, authored BPTD FormID or 0) -> generated BPTD FormID, filled by build_creature_body_parts.
_GENERATED = {}
#: Generated BPTD FormID -> the authored BPTD FormID it stands in for (FO3/FNV only).
_SOURCES = {}


def _part(name: str, node: str, target: str, base_path: str, bpnd: bytes) -> bytes:
    """One BPTN..NAM5 part block; NAM1 is empty and NAM5 zero-length, as in all 76 vanilla parts.

    See: docs/commentary/asset_convert_falloutnv.md#dismemberment
    """
    s = pack_string_subrecord('BPTN', name)
    s += pack_string_subrecord('BPNN', node)
    s += pack_string_subrecord('BPNT', target)
    s += pack_string_subrecord('BPNI', base_path)
    s += pack_subrecord('BPND', bpnd)
    s += pack_string_subrecord('NAM1', '')
    s += pack_string_subrecord('NAM4', base_path)
    s += pack_subrecord('NAM5', b'')
    return s


def _record(proj: dict, edid: str, fid: int) -> bytes:
    """The BPTD for one creature skeleton: Head part (if a head bone exists), then Torso."""
    part_bones = proj['ragdoll_bones']
    skel = proj['skeleton_nif']
    base_path = f'BASE Meshes\\{skel}'
    torso_node = part_bones[0]
    spine = next((b for b in part_bones if 'spine' in b.lower() or 'chest' in b.lower()), torso_node)
    head = next((b for b in part_bones
                 if any(w in b.lower() for w in ('head', 'skull', 'scull'))), None)
    subs = pack_string_subrecord('EDID', edid)
    subs += pack_string_subrecord('MODL', skel)
    subs += pack_subrecord('MODT', _BPTD_MODT)
    if head:
        subs += _part('Head', head, head, base_path, _BPND_HEAD)
    subs += _part('Torso', torso_node, spine, base_path, _BPND_TORSO)
    return pack_record('BPTD', fid, 0, subs)


def build_creature_body_parts(writer) -> int:
    """Phase LAST: one BPTD per (folder, authored BPTD) among the generated races; the count."""
    _GENERATED.clear()
    _SOURCES.clear()
    shapes = sorted(set(race_body_parts().values()))
    per_folder = {}
    for folder, authored in shapes:
        per_folder.setdefault(folder, []).append(authored)
    for folder, authored in shapes:
        proj = creature_project(folder) or {}
        if not proj.get('ragdoll_bones'):
            continue
        edid = f'TES4{folder.capitalize()}BodyPartData'
        key = folder
        if len(per_folder[folder]) > 1:
            edid, key = f'{edid}{authored:08X}', (folder, authored)
        fid = generated_formid(writer, 'BPTD', edid, 'CREA_BPTD', key)
        writer.add_record('BPTD', _record(proj, edid, fid))
        _GENERATED[(folder, authored)] = fid
        if authored:
            _SOURCES[fid] = authored
    return len(_GENERATED)


def patch_creature_bptd(writer) -> int:
    """Point every generated creature RACE's GNAM at its generated BPTD; the count patched."""
    race_bptd = {race: _GENERATED[shape] for race, shape in race_body_parts().items()
                 if shape in _GENERATED}
    patched = 0
    records = writer._top_groups.get('RACE') or []
    for i, blob in enumerate(records):
        bptd = race_bptd.get(struct.unpack_from('<I', blob, 12)[0]) if len(blob) >= 24 else None
        at = blob.find(b'GNAM', 24) if bptd else -1
        if at < 0 or struct.unpack_from('<H', blob, at + 4)[0] != 4:
            continue
        records[i] = blob[:at + 6] + struct.pack('<I', bptd) + blob[at + 10:]
        patched += 1
    return patched


def creature_body_part_sources() -> dict:
    """{generated BPTD FormID: authored BPTD FormID} for the dismemberment sidecar."""
    return dict(_SOURCES)
