"""Build the Legacy Runtime's MCM page: LegacyRuntime.esp, its .seq and the compiled LegacyRuntimeMCM script.

Records (Skyrim.esm the only master): one GLOB per LegacyRuntime.ini setting, the form the script
sends that setting's mod events from, a Start Game Enabled QUST running LegacyRuntimeMCM
(SkyUI's SKI_ConfigBase) with a Player alias running SkyUI's SKI_PlayerLoadGameAlias, and the
smiths' repair topic (smith_repairs.py), the blank spells of spell_slots.py and the More Perks
trees (more_perks.py). Without
SkyUI the scripts do not bind and the runtime runs on the ini alone. The packager ships these
in the TESRuntime mod; the script's source ships from `runtime_files.MODS`.

Usage:
  python tools/release/make_runtime_mcm.py --outdir PATH   # the plugin, seq and script into PATH

See: docs/commentary/tes_runtime_settings.md#mcm-page
"""

import argparse
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from output_layout import DATA_ROOT
from papyrus_compile import compile_standalone
from script_convert.pipeline import build_vmad_quest_fragments
from source_paths import load_config
from tes5_import.base.writer import (count_records_and_groups, pack_record, pack_string_subrecord,
                                     pack_subrecord, pack_tes4_header, pack_top_group, pack_uint32_subrecord)
from tools.release.detect_glows import glow_files, glow_records, last_glow
from tools.release.limb_records import last_limb_form, limb_records
from tools.release.make_game_select_esp import SGE_FLAGS, build_glob, player_alias, quest_dnam
from tools.release.more_perks import last_perk, perk_records
from tools.release.runtime_files import MCM_SCRIPT, MCM_SOURCE
from tools.release.spell_slots import last_slot, slot_records
from tools.release.smith_repairs import FID_QUEST, SMITH_SCRIPT, last_formid, smith_records

PLUGIN_NAME = "LegacyRuntime.esp"

#: SkyUI's compile-only API stub; never shipped.
HEADERS = MCM_SOURCE.parent / "headers"

#: Where the script compiles before packaging copies it.
WORK_DIR = DATA_ROOT / "temp" / "runtime_mcm"

#: SkyUI's script that re-registers an MCM page on every game load.
LOAD_GAME_ALIAS_SCRIPT = "SKI_PlayerLoadGameAlias"

FID_QUST = 0x01000800

#: (script property, EditorID, FormID): one global per setting, in settings.h's order.
GLOBALS = (
    ("SheetEnabled", "LegacyRuntime_SheetEnabled", 0x01000801),
    ("SheetSkillCap", "LegacyRuntime_SheetSkillCap", 0x01000802),
    ("SheetHotkey", "LegacyRuntime_SheetHotkey", 0x01000803),
    ("GunsReloadKey", "LegacyRuntime_GunsReloadKey", 0x01000804),
    ("GunsZoomKey", "LegacyRuntime_GunsZoomKey", 0x01000805),
    ("DismembermentEnabled", "LegacyRuntime_DismembermentEnabled", 0x01000806),
    ("DeferredMovement", "LegacyRuntime_DeferredMovement", 0x01000807),
    ("ConditionEnabled", "LegacyRuntime_ConditionEnabled", 0x01000808),
    ("ConditionSkyrim", "LegacyRuntime_ConditionSkyrim", 0x01000809),
    ("ConditionRepairKey", "LegacyRuntime_ConditionRepairKey", 0x0100080A),
    ("GunsBashKey", "LegacyRuntime_GunsBashKey", 0x01000813),
    ("QuestMarkers", "LegacyRuntime_QuestMarkers", 0x01000814),
    ("PlayerVoice", "LegacyRuntime_PlayerVoice", 0x01000815),
    ("RopeHints", "LegacyRuntime_RopeHints", 0x01000816),
    ("LimbsEnabled", "LegacyRuntime_LimbsEnabled", 0x01000817),
    ("MenuStyle", "LegacyRuntime_MenuStyle", 0x01000818),
    ("MenuIcons", "LegacyRuntime_MenuIcons", 0x01000819),
    ("BattleMusicByLand", "LegacyRuntime_BattleMusicByLand", 0x0100081A),
    ("ClassAndBirthsign", "LegacyRuntime_ClassAndBirthsign", 0x0100081B),
    ("JournalStageText", "LegacyRuntime_JournalStageText", 0x0100081C),
    ("LimbsNotices", "LegacyRuntime_LimbsNotices", 0x0100081D),
)

#: The fragment of Robotics Expert's choice, which a Fallout plugin's perk names (perks_falloutnv.py).
ROBOT_SCRIPT = 'LegacyRobotShutdown'

#: The archive paths of the plugin, its .seq and the compiled script.
PLUGIN_ARC = Path(PLUGIN_NAME)
SEQ_ARC = Path("Seq") / f"{Path(PLUGIN_NAME).stem}.seq"
SCRIPTS_ARC = Path("Scripts")


def build_quest() -> bytes:
    """The MCM quest: Start Game Enabled, the page script, and SkyUI's load-game script on a Player alias."""
    vmad = build_vmad_quest_fragments(
        MCM_SCRIPT, [], attached_script=(MCM_SCRIPT, {prop: fid for prop, _e, fid in GLOBALS}),
        alias_scripts=[(0, [(LOAD_GAME_ALIAS_SCRIPT, {})])], quest_fid=FID_QUST)
    subs = pack_string_subrecord('EDID', MCM_SCRIPT)
    subs += pack_subrecord('VMAD', vmad)
    subs += pack_string_subrecord('FULL', 'Legacy Runtime')
    subs += quest_dnam(SGE_FLAGS)
    subs += pack_subrecord('NEXT', b'')
    subs += pack_uint32_subrecord('ANAM', 1)
    return pack_record('QUST', FID_QUST, 0, subs + player_alias(0))


def build_plugin(signs: dict) -> bytes:
    """LegacyRuntime.esp with the birthsigns' spell records `signs` (sign_spells.py); its HEDR counts records and
    GRUPs, as vanilla does."""
    records = smith_records()
    records['QUST'] = build_quest() + records['QUST']
    perks = perk_records()
    records['GLOB'] = (b''.join(build_glob(fid, edid) for _p, edid, fid in GLOBALS) + records['GLOB']
                       + perks['GLOB'])
    limbs = limb_records()
    records.update(MGEF=limbs['MGEF'], IMAD=limbs['IMAD'])
    records['SPEL'] = slot_records() + perks['SPEL'] + limbs['SPEL']
    records['PERK'] = perks['PERK']
    records['EFSH'] = glow_records()
    for sig, body in signs.items():
        records[sig] = records.get(sig, b'') + body
    groups = [pack_top_group(sig, body) for sig, body in records.items()]
    header = pack_tes4_header(['Skyrim.esm'], num_records=sum(count_records_and_groups(g) for g in groups),
                              next_object_id=(max(last_formid(), last_slot(), last_glow(), last_perk(), last_limb_form(),
                                               *(f for _p, _e, f in GLOBALS)) + 1) & 0xFFFFFF,
                              author='TESConversion', description='Legacy Runtime settings (SkyUI MCM)',
                              is_esm=False)
    return header + b''.join(groups)


def mcm_files(signs: dict) -> "list | None":
    """The page as `[(archive path, bytes or file)]`, its plugin with the records `signs`; None, with the reason
    printed, when the script does not compile."""
    scripts = (MCM_SCRIPT, SMITH_SCRIPT, ROBOT_SCRIPT)
    if not all(compile_standalone(load_config(), name, MCM_SOURCE.parent, WORK_DIR, (HEADERS,)) for name in scripts):
        return None
    return [(PLUGIN_ARC, build_plugin(signs)), (SEQ_ARC, struct.pack('<II', FID_QUST, FID_QUEST)),
            *glow_files(),
            *((SCRIPTS_ARC / f"{name}.pex", WORK_DIR / f"{name}.pex") for name in scripts)]


def main() -> int:
    """CLI entry point; 0 when the page was built."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--outdir', required=True, help='Data-folder-style output root')
    out = Path(ap.parse_args().outdir)
    files = mcm_files({})
    if files is None:
        return 1
    for arc, data in files:
        (out / arc).parent.mkdir(parents=True, exist_ok=True)
        (out / arc).write_bytes(data if isinstance(data, bytes) else Path(data).read_bytes())
        print(f"  + {arc}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
