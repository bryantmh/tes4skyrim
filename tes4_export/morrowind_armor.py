"""
Morrowind wearables: the body parts each record wears and the worn model it names.

A Morrowind ARMO/CLOT is dressed from BODY meshes, one per `INDX` slot; the
worn model Skyrim needs does not exist yet. Each record names a synthetic one
and lists its parts, and the mesh stage assembles it.

See: docs/commentary/tes4_export_morrowind.md#worn-models
"""

import os
import struct

from source_paths import resolve_plugin_path

from .morrowind_ids import encode_editor_id
from .record_types.common import escape_value
from .tes3_reader import get_string, get_subrecord, read_file, read_masters

#: Folder the assembled worn models live in, under meshes\.
WORN_DIR = 'armor' + chr(92) + 'morrowind'

#: Folders of the worn rings and pendants, one mesh per ground model, inside a gender's folder.
RING_DIR, PENDANT_DIR = 'rings', 'pendants'

#: CTDT type of a ring and an amulet -> its worn folder.
JEWELRY_DIRS = {8: RING_DIR, 9: PENDANT_DIR}

#: INDX body-part slot of the head; only a piece filling it hides the actor's head.
_HEAD_PART = 0

#: TES4 BMDT Head biped bit.
_HEAD_BIT = 0x1


def master_records(source_path: str, export_dir: str):
    """Yield each declared master's records, read from its own install, in master order.

    See: docs/commentary/tes4_export_morrowind.md#vanilla-assets
    """
    for master in read_masters(source_path):
        path = resolve_plugin_path(master, os.path.dirname(source_path), export_dir)
        if os.path.isfile(path):
            yield read_file(path)[1]


def body_models_from(paths) -> dict:
    """BODY id -> mesh path over the plugin files at `paths`, later files overriding."""
    models = {}
    for path in paths:
        if os.path.isfile(path):
            add_body_models(models, read_file(path)[1])
    return models


def add_body_models(models: dict, records) -> None:
    """Add every BODY's mesh path to `models`, later plugins overriding."""
    for rec in records:
        if rec.type != 'BODY' or rec.deleted:
            continue
        modl = get_subrecord(rec, 'MODL')
        if modl is not None:
            models[rec.record_id.lower()] = get_string(modl).replace('/', chr(92))


def wearable_parts(rec, body_models: dict) -> list:
    """(slot, male mesh, female mesh) per INDX; a part with no known mesh is dropped."""
    parts = []
    for sub in rec.subrecords:
        if sub.type == 'INDX' and sub.data:
            parts.append([sub.data[0], '', ''])
        elif sub.type in ('BNAM', 'CNAM') and parts:
            parts[-1][1 if sub.type == 'BNAM' else 2] = body_models.get(
                get_string(sub).lower(), '')
    return [tuple(p) for p in parts if p[1] or p[2]]


def _covered_biped(biped: int, parts: list) -> int:
    """`biped` without the Head bit when a part list exists and fills no Head part.

    See: docs/commentary/tes4_export_morrowind.md#equipment-slots
    """
    if parts and not any(slot == _HEAD_PART for slot, _m, _f in parts):
        return biped & ~_HEAD_BIT
    return biped


def worn_model_path(record_id: str, female: bool = False) -> str:
    """The synthetic worn mesh a record names, under WORN_DIR by gender."""
    return '%s%s%s%s%s.nif' % (WORN_DIR, chr(92), 'f' if female else 'm',
                               chr(92), encode_editor_id(record_id).lower())


def jewelry_model_path(rec, female: bool) -> str:
    """The worn mesh of a ring or amulet with no body parts, one per ground model; '' for anything else.

    See: docs/commentary/asset_convert_armor.md#worn-jewelry
    """
    kind, model = get_subrecord(rec, 'CTDT'), get_subrecord(rec, 'MODL')
    folder = JEWELRY_DIRS.get(struct.unpack_from('<i', kind.data)[0]) if kind and rec.type == 'CLOT' else None
    path = get_string(model).replace('/', chr(92)) if model else ''
    if not folder or not path:
        return ''
    name = '_'.join(p for p in path.lower().split(chr(92)) if p)
    return chr(92).join((WORN_DIR, 'f' if female else 'm', folder, name))


def _emit_jewelry(lines: list, rec) -> None:
    """Name a ring's worn mesh, or an amulet's two: only the neck chain differs by gender."""
    male = jewelry_model_path(rec, False)
    if not male:
        return
    lines.append('Male.BipedModel.MODL=' + escape_value(male))
    if PENDANT_DIR in male.split(chr(92)):
        lines.append('Female.BipedModel.MODL=' + escape_value(jewelry_model_path(rec, True)))


def emit_worn_models(lines: list, rec, biped: int, ctx) -> None:
    """The biped flags, the worn models, and the body parts they are assembled from.

    Every piece with body parts names a worn model, a pauldron included
    although no Oblivion slot holds one; so does a ring or amulet without.
    See: docs/commentary/asset_convert_armor.md#body-slot-layout
    """
    parts = wearable_parts(rec, ctx.body_models)
    lines.append(f'BMDT.BipedFlags={_covered_biped(biped, parts)}')
    if not parts:
        _emit_jewelry(lines, rec)
        return
    lines.append('Male.BipedModel.MODL='
                 + escape_value(worn_model_path(rec.record_id)))
    if any(female for _, _, female in parts):
        lines.append('Female.BipedModel.MODL='
                     + escape_value(worn_model_path(rec.record_id, True)))
    lines.append(f'MorrowindPartCount={len(parts)}')
    for index, (slot, male, female) in enumerate(parts):
        lines.append(f'MorrowindPart[{index}].Slot={slot}')
        if male:
            lines.append(f'MorrowindPart[{index}].Male={escape_value(male)}')
        if female:
            lines.append(f'MorrowindPart[{index}].Female={escape_value(female)}')
