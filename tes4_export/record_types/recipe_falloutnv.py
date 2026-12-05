"""FNV RCPE and RCCT: crafting recipes and the categories that group them.

RCPE holds FULL, CTDA, DATA (skill actor value, level, category, sub-category),
then RCIL + RCQY per ingredient and RCOD + RCQY per output.  RCCT's DATA is its
sub-category flag (xEdit wbDefinitionsFNV).

See: docs/commentary/tes5_import_recipes_falloutnv.md#records
"""

import struct

from ..tes4_reader import Record, get_formid_str, get_subrecord
from .common import emit_conditions, emit_string

#: The subrecord opening an ingredient or output -> its export list name.
_ITEM_LISTS = {'RCIL': 'Ingredient', 'RCOD': 'Output'}


def export_RCCT(rec: Record) -> list:
    """A recipe category: its names and whether it is only a sub-category."""
    lines = []
    emit_string(lines, 'EditorID', get_subrecord(rec, 'EDID'))
    emit_string(lines, 'FULL', get_subrecord(rec, 'FULL'))
    data = get_subrecord(rec, 'DATA')
    if data and data.data:
        lines.append(f'DATA.Subcategory={data.data[0]}')
    return lines


def _data_lines(data: bytes) -> list:
    """RCPE DATA: the skill, its level and the two category FormIDs."""
    skill, level, category, sub = struct.unpack_from('<iIII', data, 0)
    return [f'DATA.Skill={skill}', f'DATA.Level={level}',
            f'DATA.Category={get_formid_str(category)}', f'DATA.SubCategory={get_formid_str(sub)}']


def _item_lines(rec: Record) -> list:
    """`Ingredient[i].Item/.Count` and `Output[i].Item/.Count`, in record order."""
    lines, counts, entry = [], dict.fromkeys(_ITEM_LISTS.values(), 0), ''
    for sub in rec.subrecords:
        if sub.type in _ITEM_LISTS and len(sub.data) >= 4:
            name = _ITEM_LISTS[sub.type]
            entry = f'{name}[{counts[name]}]'
            counts[name] += 1
            lines.append(f"{entry}.Item={get_formid_str(struct.unpack_from('<I', sub.data, 0)[0])}")
        elif sub.type == 'RCQY' and entry and len(sub.data) >= 4:
            lines.append(f"{entry}.Count={struct.unpack_from('<I', sub.data, 0)[0]}")
    return lines + [f'{name}Count={count}' for name, count in counts.items()]


def export_RCPE(rec: Record) -> list:
    """A recipe: names, conditions, skill and category, ingredients and outputs."""
    lines = []
    emit_string(lines, 'EditorID', get_subrecord(rec, 'EDID'))
    emit_string(lines, 'FULL', get_subrecord(rec, 'FULL'))
    emit_conditions(lines, rec)
    data = get_subrecord(rec, 'DATA')
    if data and len(data.data) >= 16:
        lines += _data_lines(data.data)
    return lines + _item_lines(rec)
