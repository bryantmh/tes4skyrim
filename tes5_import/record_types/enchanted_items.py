"""Items cast when used: the enchanted items Skyrim keeps no enchantment on, and the spell each one casts.

`<plugin>.enchanted.json` lists them for LegacyRuntime, with their spell, its cost and the item's charge.

See: docs/commentary/morrowind_runtime.md#items-cast-when-used
"""

import os

from ..base.master_export import records_of
from ..base.text_reader import get_formid, get_int, get_str
from .bodypart_falloutnv import form_ref
from .equipment import convert_SPEL
from .equipment_falloutnv import write_runtime_sidecar
from .magic_variants import written_once

#: TES4 ENIT.Type of an enchantment that is cast by using the item, which Skyrim allows on a staff only.
_USED = 1

#: TES4 WEAP DATA.Type of a staff.
_STAFF = 4

#: TES4 SPIT.Flags bit 0: the spell's cost is the written one, not worked out from its effects.
_MANUAL_COST = 1


def _is_staff(rec: dict) -> bool:
    """Whether `rec` is a staff, whose used enchantment Skyrim keeps."""
    return rec.get('Signature') == 'WEAP' and get_int(rec, 'DATA.Type') == _STAFF


def used_spell(item: dict, enchantment: dict, writer) -> int:
    """The free hand spell, named for `item`, that casts its `enchantment`: its FormID."""
    edid = f"{get_str(item, 'EditorID')}Used"
    spell = {**enchantment, 'EditorID': edid, 'FULL': get_str(item, 'FULL'), 'RecordFlags': '0', 'SPIT.Type': '0',
             'SPIT.Cost': '0', 'SPIT.Flags': str(_MANUAL_COST)}
    return written_once('SPEL_USED', edid, writer, lambda fid: writer.add_record(
        'SPEL', convert_SPEL({**spell, 'FormID': f'{fid:08X}'}, writer)))


def write_enchanted_sidecar(by_type: dict, writer, output_path: str, master_export=None) -> int:
    """Write `<plugin>.enchanted.json` and the spells it names when weapons, armor or clothing are cast when used.
    Files written."""
    used = {int(key, 16): rec for key, rec in records_of(master_export, 'ENCH')}
    used.update({get_formid(rec, 'FormID'): rec for rec in by_type.get('ENCH', [])})
    used = {fid: rec for fid, rec in used.items() if get_int(rec, 'ENIT.Type') == _USED}
    plugin = os.path.basename(output_path)

    def ref(fid: int) -> str:
        """The sidecar's name for a form."""
        return form_ref(fid, plugin, writer.masters)

    items = {}
    for rec in (rec for sig in ('WEAP', 'ARMO', 'CLOT') for rec in by_type.get(sig, [])):
        enchantment = used.get(get_formid(rec, 'ENAM'))
        if enchantment and not _is_staff(rec):
            items[ref(get_formid(rec, 'FormID'))] = {
                'spell': ref(used_spell(rec, enchantment, writer)), 'cost': get_int(enchantment, 'ENIT.Cost'),
                'charge': get_int(enchantment, 'ENIT.Charge')}
    if not items:
        return 0
    write_runtime_sidecar(os.path.dirname(output_path), plugin, 'enchanted', {'items': items})
    print(f'  Items cast when used: {len(items)}')
    return 1
