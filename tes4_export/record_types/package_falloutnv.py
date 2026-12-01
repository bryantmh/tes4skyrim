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

#: A section's FormID subrecords -> field name; SCRO is numbered in order instead.
_FORMID_FIELDS = {'INAM': 'Idle', 'TNAM': 'Topic', 'SCRO': ''}


def emit_package_deltas(lines: list, rec: Record) -> None:
    """PKDT's Fallout Behavior Flags, a Dialogue package's PKDD topic / type and PLD2 trigger location, the sections."""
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
    _emit_sections(lines, rec)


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
