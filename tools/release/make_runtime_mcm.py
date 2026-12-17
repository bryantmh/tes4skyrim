"""Build the Legacy Runtime's MCM page: LegacyRuntime.esp, its .seq and the compiled LegacyRuntimeMCM script.

Records (Skyrim.esm the only master): one GLOB per LegacyRuntime.ini setting, the form the script
sends that setting's mod events from, and a Start Game Enabled QUST running LegacyRuntimeMCM
(SkyUI's SKI_ConfigBase) with a Player alias running SkyUI's SKI_PlayerLoadGameAlias. Without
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
from tools.release.make_game_select_esp import SGE_FLAGS, build_glob, player_alias, quest_dnam
from tools.release.runtime_files import MCM_SCRIPT, MCM_SOURCE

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
)

#: The archive paths of the plugin, its .seq and the compiled script.
PLUGIN_ARC = Path(PLUGIN_NAME)
SEQ_ARC = Path("Seq") / f"{Path(PLUGIN_NAME).stem}.seq"
PEX_ARC = Path("Scripts") / f"{MCM_SCRIPT}.pex"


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


def build_plugin() -> bytes:
    """LegacyRuntime.esp; its HEDR counts records and GRUPs, as vanilla does."""
    groups = [pack_top_group('GLOB', b''.join(build_glob(fid, edid) for _p, edid, fid in GLOBALS)),
              pack_top_group('QUST', build_quest())]
    header = pack_tes4_header(['Skyrim.esm'], num_records=sum(count_records_and_groups(g) for g in groups),
                              next_object_id=(max(fid for _p, _e, fid in GLOBALS) + 1) & 0xFFFFFF,
                              author='TESConversion', description='Legacy Runtime settings (SkyUI MCM)',
                              is_esm=False)
    return header + b''.join(groups)


def mcm_files() -> "list | None":
    """The page as `[(archive path, bytes or file)]`; None, with the reason printed, when the script does not compile."""
    if not compile_standalone(load_config(), MCM_SCRIPT, MCM_SOURCE.parent, WORK_DIR, (HEADERS,)):
        return None
    return [(PLUGIN_ARC, build_plugin()), (SEQ_ARC, struct.pack('<I', FID_QUST)),
            (PEX_ARC, WORK_DIR / f"{MCM_SCRIPT}.pex")]


def main() -> int:
    """CLI entry point; 0 when the page was built."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--outdir', required=True, help='Data-folder-style output root')
    out = Path(ap.parse_args().outdir)
    files = mcm_files()
    if files is None:
        return 1
    for arc, data in files:
        (out / arc).parent.mkdir(parents=True, exist_ok=True)
        (out / arc).write_bytes(data if isinstance(data, bytes) else Path(data).read_bytes())
        print(f"  + {arc}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
