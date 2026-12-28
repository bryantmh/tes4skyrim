"""FO3/FNV PACK: the OnBegin / OnEnd / OnChange sections and the Dialogue data TES4 lacks.

Each section is a marker (POBA, POEA, POCA), then an idle (INAM), an embedded
script (SCHR SCDA SCTX, locals, SCRO/SCRV) and a topic (TNAM), in that order
(xEdit wbDefinitionsFNV PACK). They are written as `<Section>.Idle`,
`<Section>.Script`, `<Section>.SCRO[i]` and `<Section>.Topic`.

See: docs/commentary/tes4_export_falloutnv.md#package-scripts
"""

import struct

from ..tes4_reader import Record, get_formid_str, get_string, get_subrecord
from .common import escape_value

#: Section marker subrecord -> the key prefix its fields are written under.
PACKAGE_SECTIONS = {'POBA': 'OnBegin', 'POEA': 'OnEnd', 'POCA': 'OnChange'}

#: PKDD Dialogue Type values (xEdit wbDefinitionsFNV): Conversation 0, Say To 1.
_DIALOGUE_TYPES = {0: 'Conversation', 1: 'SayTo'}

#: PLDT types whose value is a FormID: near reference, in cell, object ID.
_REFERENCE_LOCATIONS = (0, 1, 4)

#: PTDT / PTD2 type whose value is an enum, not a FormID: Object Type.
_OBJECT_TYPE_TARGET = 2

#: A section's FormID subrecords -> field name; SCRO is numbered in order instead.
_FORMID_FIELDS = {'INAM': 'Idle', 'TNAM': 'Topic', 'SCRO': ''}


def emit_package_deltas(lines: list, rec: Record) -> None:
    """PKDT's Fallout Behavior Flags, a Dialogue's PKDD and PLD2, a Patrol's PKPT, the sections."""
    pkdt = get_subrecord(rec, 'PKDT')
    if pkdt and len(pkdt.data) >= 8:
        lines.append(f'PKDT.Behavior={struct.unpack_from("<H", pkdt.data, 6)[0]}')
    pkdd = get_subrecord(rec, 'PKDD')
    if pkdd and len(pkdd.data) >= 20:
        kind = struct.unpack_from('<I', pkdd.data, 16)[0]
        lines += [f'PKDD.Topic={get_formid_str(struct.unpack_from("<I", pkdd.data, 4)[0])}',
                  f'PKDD.Type={_DIALOGUE_TYPES.get(kind, kind)}']
    pld2 = get_subrecord(rec, 'PLD2')
    if pld2 and len(pld2.data) >= 12:
        ltype, value, radius = struct.unpack_from('<iIi', pld2.data, 0)
        shown = get_formid_str(value) if ltype in _REFERENCE_LOCATIONS else str(value)
        lines += [f'PLD2.Type={ltype}', f'PLD2.Location={shown}', f'PLD2.Radius={radius}']
    pkpt = get_subrecord(rec, 'PKPT')
    if pkpt and pkpt.data:
        lines.append(f'PKPT.Repeatable={pkpt.data[0]}')
    _emit_use_weapon(lines, rec)
    _emit_sections(lines, rec)


def _emit_use_weapon(lines: list, rec: Record) -> None:
    """A Use Weapon package's PKW3 fire settings and PTD2 target (xEdit wbDefinitionsFO3 PACK).

    See: docs/commentary/tes5_import_package.md#fallout-use-weapon
    """
    pkw3 = get_subrecord(rec, 'PKW3')
    if pkw3 and len(pkw3.data) >= 20:
        flags, rate, count, bursts, shots_min, shots_max, pause_min, pause_max = struct.unpack_from(
            '<IBBHHHff', pkw3.data, 0)
        lines += [f'PKW3.Flags={flags}', f'PKW3.FireRate={rate}', f'PKW3.FireCount={count}',
                  f'PKW3.Bursts={bursts}', f'PKW3.ShotsMin={shots_min}', f'PKW3.ShotsMax={shots_max}',
                  f'PKW3.PauseMin={pause_min}', f'PKW3.PauseMax={pause_max}']
    ptd2 = get_subrecord(rec, 'PTD2')
    if ptd2 and len(ptd2.data) >= 12:
        ttype, target, count = struct.unpack_from('<iIi', ptd2.data, 0)
        shown = str(target) if ttype == _OBJECT_TYPE_TARGET else get_formid_str(target)
        lines += [f'PTD2.Type={ttype}', f'PTD2.Target={shown}', f'PTD2.Count={count}']


def _emit_sections(lines: list, rec: Record) -> None:
    """Each marked section's Idle / Script / SCRO / Topic lines, walked in stream order."""
    prefix, scro = None, 0
    for sub in rec.subrecords:
        if sub.type in PACKAGE_SECTIONS:
            prefix, scro = PACKAGE_SECTIONS[sub.type], 0
        elif prefix and sub.type == 'SCTX':
            lines.append(f'{prefix}.Script={escape_value(get_string(sub))}')
        elif prefix and sub.type in _FORMID_FIELDS and sub.data[:4].strip(b'\0'):
            name = _FORMID_FIELDS[sub.type] or f'SCRO[{scro}]'
            scro += sub.type == 'SCRO'
            lines.append(f'{prefix}.{name}={get_formid_str(struct.unpack_from("<I", sub.data, 0)[0])}')
