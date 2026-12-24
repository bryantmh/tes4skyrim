"""The sidecar LegacyRuntime's Detect Enchantment reads: the enchanted items Skyrim keeps no enchantment on.

See: docs/commentary/morrowind_runtime.md#detect-key-and-enchantment
"""

import os

from ..base.master_export import records_of
from ..base.text_reader import get_formid, get_int
from .bodypart_falloutnv import form_ref
from .equipment_falloutnv import write_runtime_sidecar

#: TES4 ENIT.Type of an enchantment that is cast by using the item, which Skyrim allows on a staff only.
_USED = 1

#: TES4 WEAP DATA.Type of a staff.
_STAFF = 4


def _is_staff(rec: dict) -> bool:
    """Whether `rec` is a staff, whose used enchantment Skyrim keeps."""
    return rec.get('Signature') == 'WEAP' and get_int(rec, 'DATA.Type') == _STAFF


def write_enchanted_sidecar(by_type: dict, writer, output_path: str, master_export=None) -> int:
    """Write `<plugin>.enchanted.json` when a weapon, armor or clothing record has such an enchantment. Files written."""
    used = {get_formid(rec, 'FormID') for rec in by_type.get('ENCH', []) if get_int(rec, 'ENIT.Type') == _USED}
    used |= {int(key, 16) for key, rec in records_of(master_export, 'ENCH') if get_int(rec, 'ENIT.Type') == _USED}
    plugin = os.path.basename(output_path)
    items = [form_ref(get_formid(rec, 'FormID'), plugin, writer.masters) for sig in ('WEAP', 'ARMO', 'CLOT')
             for rec in by_type.get(sig, []) if get_formid(rec, 'ENAM') in used and not _is_staff(rec)]
    if not items:
        return 0
    write_runtime_sidecar(os.path.dirname(output_path), plugin, 'enchanted', {'items': items})
    return 1
