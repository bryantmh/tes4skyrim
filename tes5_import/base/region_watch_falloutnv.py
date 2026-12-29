"""Whether the player is in a region, for the scripts of Fallout that ask: a global each, kept by an ability of the player's.

See: docs/commentary/tes5_import_conditions.md#fallout-region-scripts
"""

import re
import struct

from script_convert.pipeline import build_vmad_object_script, script_texts

from .conditions import FUNC_IS_PLAYER_IN_REGION, build_ctda
from .master_export import with_masters
from .owned_records import IN_REGION, adopt_or_write, global_record, script_effect
from .text_reader import get_formid, get_int, get_str
from .writer import pack_formid_subrecord, pack_obnd, pack_record, pack_string_subrecord, pack_subrecord

WATCH = 'TES4RegionWatch'

#: A script asking about a region.
_ASKS = re.compile(r'\bIsPlayerInRegion[\s,(]+"?(\w+)', re.I)

#: SPIT type Ability, casting Constant Effect, delivery Self; and the Either Hand equip slot.
_ABILITY, _CONSTANT, _SELF, _EITHER_HAND = 4, 0, 0, 0x00013F44


def _asked_regions(by_type: dict, masters) -> dict:
    """{EditorID: FormID} of the regions with an outline the plugin's scripts ask about."""
    names = {name.lower() for text in script_texts(by_type) if 'isplayerinregion' in text.lower()
             for line in text.splitlines() for name in _ASKS.findall(line.split(';', 1)[0])}
    regions = with_masters(by_type, masters, 'REGN') if names else {}
    return {get_str(rec, 'EditorID'): get_formid(rec, 'FormID') for rec in regions.values()
            if get_str(rec, 'EditorID').lower() in names and get_int(rec, 'AreaCount')}


def _ability(fid: int, effects: list) -> bytes:
    """The constant ability whose `effects`, (MGEF, region) each, are on in their region."""
    subs = pack_string_subrecord('EDID', WATCH) + pack_obnd()
    subs += pack_subrecord('ETYP', struct.pack('<I', _EITHER_HAND))
    subs += pack_subrecord('SPIT', struct.pack('<IIIfII12x', 0, 0, _ABILITY, 0.0, _CONSTANT, _SELF))
    for effect, region in effects:
        subs += pack_formid_subrecord('EFID', effect) + pack_subrecord('EFIT', struct.pack('<fII', 0.0, 0, 0))
        subs += pack_subrecord('CTDA', build_ctda(FUNC_IS_PLAYER_IN_REGION, param1=region))
    return pack_record('SPEL', fid, 0, subs)


def create_region_watch(writer, master_index, by_type: dict, masters) -> tuple:
    """({property: the global a script reads for a region}, the ability that keeps this plugin's own, 0 for none)."""
    props, effects = {}, []
    for edid, region in sorted(_asked_regions(by_type, masters).items()):
        name = IN_REGION + edid
        props[name], own = adopt_or_write(writer, master_index, 'GLOB', name, lambda f, n=name: global_record(f, n, 's', 0.0))
        if own:
            effect = writer.derive_formid('MGEF', f'{WATCH}{edid}')
            vmad = build_vmad_object_script('TES4_RegionWatch', {'Inside': props[name]})
            writer.add_record('MGEF', script_effect(effect, f'{WATCH}{edid}', vmad))
            effects.append((effect, region))
    if not effects:
        return props, 0
    spell = writer.derive_formid('SPEL', WATCH)
    writer.add_record('SPEL', _ability(spell, effects))
    return props, spell
