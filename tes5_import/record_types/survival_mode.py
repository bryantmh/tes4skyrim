"""What Skyrim's Survival Mode needs to know of a converted game: its worlds, where it snows, its fires.

Survival Mode rates a place by Skyrim's weather regions and calls every other place cool, so each converted world was cold
by day and night, with no fire to warm up at. This plugin's lists, kept by `TES4_Survival` on the player, make its
worlds warm except where it snows.

See: docs/commentary/tes5_import_weather.md#survival-mode
"""

import re
import struct

from ..base.conditions import FUNC_IS_PLAYER_IN_REGION, build_ctda
from ..base.master_export import with_masters
from ..base.owned_records import adopt_or_write, global_record, script_effect
from ..base.text_reader import get_formid, get_int, get_str
from ..base.writer import pack_formid_subrecord, pack_obnd, pack_record, pack_string_subrecord, pack_subrecord
from .weather_morrowind import VANILLA_WEATHERS
from script_convert.pipeline import build_vmad_object_script

#: The player script, its quest, and the global that is 1 while the player is in a region where it can snow.
SURVIVAL_SCRIPT, SURVIVAL_QUEST, SNOW_GLOBAL = 'TES4_Survival', 'TES4Survival', 'TES4InSnowRegion'

#: WTHR DATA.Classification bit Snow, and WRLD DATA.Flags bit Oblivion Worldspace.
_SNOW, _OBLIVION_WORLD = 0x08, 0x04

#: TES3 weather types Snow and Blizzard, which a region may name by type alone.
_SNOW_TYPES = {i for i, (_plugin, _fid, edid) in enumerate(VANILLA_WEATHERS) if 'Snow' in edid}

#: Source models of an open fire or a lit forge, the kinds on Survival Mode's own list (no torch, candle or brazier).
_FIRE = re.compile(
    r'(?:^|/)(?:fire/fireopen|fxfire(?:med|small|mesh)|barrel02fire|warmupnearfire|fortfirefx|nvgomorrahfirepit\.'
    r'|light_fire|light_pitfire|pitfire01|furn_de_firepit_f|firepit_f|fire_small|logpile_10a|island/campfire'
    r'|forgeopen|outdoorforge|forgefireplace|dwarvenforge|ar_forge|pifrgrt)', re.I)

#: SPIT type Ability, casting Constant Effect, delivery Self; and the Either Hand equip slot.
_ABILITY, _CONSTANT, _SELF, _EITHER_HAND = 4, 0, 0, 0x00013F44

#: CTDA type bit OR.
_OR = 0x01


def _snow_class(rec: dict) -> bool:
    """Whether a weather is classed as snow, which ash and battle weathers may be too."""
    return bool(get_int(rec, 'DATA.Classification') & _SNOW)


def fake_snow(by_type: dict) -> list:
    """FormIDs of the plugin's weathers classed as snow that drop nothing: no precipitation model."""
    return [get_formid(rec, 'FormID') for rec in by_type.get('WTHR', ())
            if _snow_class(rec) and not get_str(rec, 'Model.MODL')]


def snow_regions(by_type: dict, masters) -> list:
    """FormIDs of the plugin's own regions with an outline whose weather can be snow."""
    weathers = with_masters(by_type, masters, 'WTHR') if by_type.get('REGN') else {}
    snowy = {fid for fid, rec in weathers.items() if _snow_class(rec) and get_str(rec, 'Model.MODL')}
    found = []
    for rec in by_type.get('REGN', ()):
        named = [(key, value) for key, value in rec.items() if '.Weather[' in key]
        snows = any(value in snowy if key.endswith('.FormID') else
                    key.endswith('.MorrowindType') and int(value) in _SNOW_TYPES for key, value in named)
        if snows and get_int(rec, 'AreaCount'):
            found.append(get_formid(rec, 'FormID'))
    return found


def _own_worlds(by_type: dict, masters) -> tuple:
    """(the plugin's own worlds of its land, its worlds in Oblivion) as FormIDs."""
    land, oblivion = [], []
    for rec in by_type.get('WRLD', ()):
        if rec['FormID'] not in masters:
            (oblivion if get_int(rec, 'DATA.Flags') & _OBLIVION_WORLD else land).append(get_formid(rec, 'FormID'))
    return land, oblivion


def fires(by_type: dict, masters) -> list:
    """FormIDs of the plugin's own base objects that are an open fire or a lit forge."""
    return [get_formid(rec, 'FormID') for sig in ('STAT', 'ACTI', 'MSTT', 'LIGH', 'FURN') for rec in by_type.get(sig, ())
            if rec['FormID'] not in masters
            and _FIRE.search(get_str(rec, 'Model.MODL').replace(chr(92), '/').replace('//', '/'))]


def _snow_ability(writer, regions: list, snow: int) -> int:
    """The player's constant ability that holds the `snow` global at 1 in any of `regions`."""
    effect = writer.derive_formid('MGEF', SNOW_GLOBAL)
    writer.add_record('MGEF', script_effect(effect, SNOW_GLOBAL, build_vmad_object_script('TES4_RegionWatch', {'Inside': snow})))
    subs = pack_string_subrecord('EDID', SNOW_GLOBAL) + pack_obnd()
    subs += pack_subrecord('ETYP', struct.pack('<I', _EITHER_HAND))
    subs += pack_subrecord('SPIT', struct.pack('<IIIfII12x', 0, 0, _ABILITY, 0.0, _CONSTANT, _SELF))
    subs += pack_formid_subrecord('EFID', effect) + pack_subrecord('EFIT', struct.pack('<fII', 0.0, 0, 0))
    for region in regions:
        ctda = build_ctda(FUNC_IS_PLAYER_IN_REGION, param1=region)
        subs += pack_subrecord('CTDA', bytes([ctda[0] | (_OR if region != regions[-1] else 0)]) + ctda[1:])
    spell = writer.derive_formid('SPEL', SNOW_GLOBAL)
    writer.add_record('SPEL', pack_record('SPEL', spell, 0, subs))
    return spell


def survival_setup(writer, master_index, by_type: dict, masters) -> tuple:
    """(TES4_Survival's properties, the player's abilities) for this plugin; ({}, []) with nothing to tell."""
    masters = masters or {}
    land, oblivion = _own_worlds(by_type, masters)
    lists = {'Worlds': land, 'OblivionWorlds': oblivion, 'Fires': fires(by_type, masters),
             'FakeSnow': fake_snow(by_type)}
    regions = snow_regions(by_type, masters)
    props = {}
    for name, members in lists.items():
        if members:
            props[name] = writer.derive_formid('SYNTH_FLST', f'{SURVIVAL_QUEST}{name}')
            writer.add_record('FLST', pack_record('FLST', props[name], 0, pack_string_subrecord(
                'EDID', f'{SURVIVAL_QUEST}{name}') + b''.join(pack_formid_subrecord('LNAM', fid) for fid in members)))
    if not props and not regions:
        return {}, []
    props['Snow'], _own = adopt_or_write(writer, master_index, 'GLOB', SNOW_GLOBAL,
                                         lambda fid: global_record(fid, SNOW_GLOBAL, 's', 0.0))
    print(f"  Survival Mode: {len(land)} worlds warm but in {len(regions)} regions where it can snow, "
          f"{len(oblivion)} in Oblivion, {len(lists['Fires'])} kinds of fire, {len(lists['FakeSnow'])} weathers only classed as snow")
    return props, [_snow_ability(writer, regions, props['Snow'])] if regions else []
