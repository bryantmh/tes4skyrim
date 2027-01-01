"""Start-game quests whose alias is the player: what a script on the player becomes.

See: docs/commentary/tes5_import_dialogue.md#script-driven-type-1-topics
"""

import re
import struct

from script_convert.game_loads_falloutnv import LOADS_GLOBAL
from script_convert.pipeline import build_vmad_quest_fragments

from ..base.object_scripts import get_player_alias_scripts
from ..base.owned_records import REALM_PROPERTY, WELL_KNOWN_PROPERTIES, adopt_or_write, global_record
from ..base.region_watch_falloutnv import WATCH, create_region_watch
from ..record_types.survival_mode import SURVIVAL_QUEST, SURVIVAL_SCRIPT, survival_setup
from ..base.writer import (pack_formid_subrecord, pack_record, pack_string_subrecord, pack_subrecord,
                           pack_uint32_subrecord)

#: A script asking whether a game was loaded.
_LOAD_TEST = re.compile(r'\bGetGame(?:Loaded|Restarted)\b', re.I)


def _player_quest(writer, edid: str, title: str, scripts: list, spells=()) -> int:
    """Write the start-game quest `edid` whose alias 0, the player, carries `scripts` [(name, properties)] and `spells`;
    its FormID.

    Subrecords stand in vanilla's order, EDID VMAD FULL DNAM. The alias is Optional (0x0002), so a fill that failed
    would not stop the quest.
    """
    fid = writer.derive_formid('SYNTH_QUST', edid)
    out = pack_string_subrecord('EDID', edid)
    out += pack_subrecord('VMAD', build_vmad_quest_fragments(edid, [], None, None, alias_scripts=[(0, scripts)],
                                                             quest_fid=fid))
    out += pack_string_subrecord('FULL', title)
    out += pack_subrecord('DNAM', struct.pack('<HBBII', 0x0011, 0, 0, 0, 0)) + pack_subrecord('NEXT', b'')
    out += pack_uint32_subrecord('ANAM', 1) + pack_uint32_subrecord('ALST', 0)
    out += pack_string_subrecord('ALID', 'Player') + pack_uint32_subrecord('FNAM', 0x00000292)
    out += pack_formid_subrecord('ALFR', 0x00000014) + b''.join(pack_formid_subrecord('ALSP', s) for s in spells)
    out += pack_formid_subrecord('VTCK', 0) + pack_subrecord('ALED', b'')
    writer.add_record('QUST', pack_record('QUST', fid, 0, out))
    return fid


def make_player_script_quest(writer, master_index=None) -> int:
    """Mint the quest whose player alias hosts the player-base scripts, or name the master's; 0 with none."""
    scripts, edid = get_player_alias_scripts(), 'TES4PlayerScripts'
    if not scripts:
        return 0
    existing = master_index.find_by_edid(b'QUST', edid) if master_index is not None else 0
    if existing:
        print(f"    reusing master's {edid} ({existing:08X})")
        return existing
    print(f"    player-base scripts hosted on {edid} alias 'Player': {', '.join(name for name, _props in scripts)}")
    return _player_quest(writer, edid, 'TES4 Player Scripts', scripts)


def carry_realm_flag(writer, border_realm: int) -> None:
    """DEPRECATED: the quest that rewrites an older save's border mark, for the plugin that owns the border.

    See: docs/commentary/tes5_import_conditions.md#player-in-se-world
    """
    if border_realm:
        realms = {REALM_PROPERTY: WELL_KNOWN_PROPERTIES[REALM_PROPERTY]}
        _player_quest(writer, 'TES4RealmFlag', 'TES4 Realm Flag', [('TES4_RealmFlag', realms)])


def watch_regions(writer, master_index, by_type: dict, masters) -> dict:
    """The globals that say whether the player is in a region, by name, with the quest that has them kept.

    See: docs/commentary/tes5_import_conditions.md#fallout-region-scripts
    """
    props, spell = create_region_watch(writer, master_index, by_type, masters)
    if spell:
        _player_quest(writer, WATCH, 'TES4 Region Watch', [], [spell])
    print(f'  Regions scripts ask about: {len(props)}')
    return props


def carry_survival(writer, master_index, by_type: dict, masters) -> None:
    """The quest that tells Skyrim's Survival Mode of this plugin's worlds, snow and fires.

    See: docs/commentary/tes5_import_weather.md#survival-mode
    """
    props, spells = survival_setup(writer, master_index, by_type, masters)
    if props:
        _player_quest(writer, SURVIVAL_QUEST, 'TES4 Survival Mode', [(SURVIVAL_SCRIPT, props)], spells)


def create_load_counter(writer, master_index, by_type: dict) -> dict:
    """The global that counts loaded games, by name, with the quest that counts; {} when no script asks.

    See: docs/commentary/script_convert.md#a-loaded-game
    """
    if not any(_LOAD_TEST.search(rec.get('SCTX', '')) for rec in by_type.get('SCPT', ())):
        return {}
    fid, own = adopt_or_write(writer, master_index, 'GLOB', LOADS_GLOBAL,
                              lambda fid: global_record(fid, LOADS_GLOBAL, 's', 1.0))
    if own:
        _player_quest(writer, 'TES4GameLoads', 'TES4 Game Loads', [('TES4_GameLoads', {'Loads': fid})])
    return {LOADS_GLOBAL: fid}
