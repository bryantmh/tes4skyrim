"""An isolated Skyrim for headless, automated in-game tests.

    python -m tools.live.test_instance checkout --who "<task>"   # then --instance N --token T on every command
    python -m tools.live.test_instance build [--steam-exe] [--plugin X.esm ...]
    python -m tools.live.test_instance launch
    python -m tools.live.test_instance status
    python -m tools.live.test_instance smoke [--cell QASmoke]
    python -m tools.live.test_instance shot [--out x.png]
    python -m tools.live.test_instance menus
    python -m tools.live.test_instance stop
    python -m tools.live.test_instance mwtest [--cases X.mwtest|folder] [--cell QASmoke]
    python -m tools.live.test_instance questtest --cases X.tes4test|folder [--new-game N]

`build` makes the instance folder from HARD LINKS to only the vanilla files of
the Steam install, plus SKSE, the game bridge and the named plugins, and
writes its INIs and Plugins.txt into a sandbox profile inside it. `launch`
starts it muted on a hidden desktop with the profile redirected
(TESSandbox.dll), so it never touches the player's screen, speakers, input,
INIs, saves or logs.

See: docs/commentary/headless_testing.md
"""
import argparse
import contextlib
import dataclasses
import glob
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from asset_convert.lod.esm_scan import masters, plugin_masters
from asset_convert.sources import output_files
from asset_convert.sources.hybrid_assets import MOD_NAME as HYBRID_MOD, is_hybrid
from output_layout import BODY_SLOTS_PATCH, ledger_file, record_dir
from core.chargen_source import SETS
from core.gui.destinations import by_key
from core.gui.install_mods import NEHRIM_IN_ENDERAL
from core.runtime_paths import OLD_RUNTIMES, RUNTIME_NAME
from core.subprocess_flags import POPEN_FLAGS
from core.worker_budget import free_commit_mb, wait_for_commit
from source_paths import find_game_path
from tools.creature.patch_body_slots import patch_plugins
from tools.disasm import address_lib
from tools.live import (case_ledger, crash_capture, prior_work, proof_capture, proof_cases, enderal_loose, engine_fixes, exe_builds, fail_snapshot, hidden_launch, instance_lock, movie_skip, obs_record, runtime_input, startup_race,
                        runtime_settings, silences, tes4_cases)
from tools.live.game_bridge import Bridge, BridgeError
from tools.live.result_lines import ResultReader
from PIL import Image
from tools.navmesh import navmesh_rescue
from asset_convert.ui.menu_art import ICON_SETS, STYLES
from tools.release.package_runtime_dll import (EXPORT_ROOT, chargen_files, configured_choice,
                                               fallout_menus, more_perks_files,
                                               redguard_menus, shared_menus)
from tools.release.runtime_files import MOD_NAME, MODS

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
#: Commit a game must find free to start: the most one was measured to hold (7.4 GB), and room beside it.
GAME_COMMIT_MB = int(os.environ.get('TES_TEST_COMMIT_MB') or 8 * 1024)
#: Address Library ids (tes_runtime/tes/ids.h): TESForm lookup, ObjectReference.GetParentCell, Cell.IsInterior.
LOOKUP_FORM, REF_PARENT_CELL, CELL_IS_INTERIOR = 14617, 56632, 56056
#: The player's reference, and where a form keeps its FormID.
PLAYER_REF, FORM_ID_OFFSET = 0x14, 0x14
#: Instance 1's folder; instance N > 1 lives in "<this> N" with its own pipe and desktop.
FIRST_INSTANCE = r'C:\Other Games\Skyrim Test'
INSTANCE = FIRST_INSTANCE
PROFILE = os.path.join(INSTANCE, '_profile')
DOCUMENTS = os.path.join(PROFILE, 'Documents')
LOCAL_APPDATA = os.path.join(PROFILE, 'LocalAppData')
#: The build this instance runs (tools/live/exe_builds.py).
BUILD = exe_builds.chosen(INSTANCE)
MY_GAMES = os.path.join(DOCUMENTS, 'My Games', BUILD.my_games)
PID_FILE = os.path.join(PROFILE, 'pid.txt')
#: The test instance's own bridge pipe, never the player's tes_game_bridge.
PIPE = r'\\.\pipe\tes_test_bridge'
DESKTOP = 'TESConversionTest'
MENU_MANAGER_ID = 400327
#: MainMenu's `StartNewGame` callback (1.6.1170 0x9426a0), what clicking New runs.
NEW_GAME_ID = 52118
#: MessageBoxMenu's `buttonPress` callback (1.6.1170 0x94bbe0): runs the box's own callback.
BUTTON_PRESS_ID = 52279
#: BGSSaveLoadManager singleton (1.6.1170 0x317abf0) and its QueueSaveLoadTask (0x612d70), Game.RequestSave's pair.
SAVE_MANAGER_ID, QUEUE_SAVE_TASK_ID = 403340, 35769
#: The task Game.RequestSave queues (its native, 1.6.1170 0xa0d2b0): a normal save at the engine's save point.
REQUEST_SAVE = 0xF0000080
#: The message-box queue (tes_runtime/tes/ids.h kMessageBoxQueue): array, count at +0x10; buttons at box +0x30.
MESSAGE_BOX_QUEUE_ID = 406362
#: Startup popups that pause the game, RTTI class -> registered menu name.
STARTUP_POPUPS = (('MessageBoxMenu', 'MessageBoxMenu'), ('loginMenu@LoginMenu', 'Login Menu'))
LOADING_MENU = 'LoadingMenu'
#: SSE Engine Fixes and its preloader, fetched once for every instance (`tools.live.engine_fixes fetch`).
ENGINE_FIXES = os.path.join(FIRST_INSTANCE, '_enginefixes')
#: Face Discoloration Fix in the user's mod staging, linked into every build: without it NPC faces render dark.
FACE_FIX = r'C:\Other Games\Mod Staging\skyrimse\Face Discoloration Fix SE-42441-1-0-3-1664040600\SKSE\Plugins\FaceGenFixes.dll'

#: The log LegacyRuntime writes under the profile's SKSE folder; both case tools read it.
RUNTIME_LOG = RUNTIME_NAME + '.log'
SANDBOX_DLL = os.path.join(REPO, 'game_bridge', 'sandbox', 'TESSandbox.dll')
BRIDGE_DLL = os.path.join(REPO, 'game_bridge', 'TESGameBridge.dll')
#: Game-root files the vanilla game and SKSE need; the CK, mod loaders and ENB stay out.
ROOT_FILES = ('steam_api64.dll', 'bink2w64.dll', 'd3dcompiler_46.dll', 'tbb.dll',
              'tbbmalloc.dll', 'Skyrim_Default.ini', 'Low.ini', 'Medium.ini', 'High.ini',
              'Ultra.ini')
#: Tick unfocused; no intro, Bethesda.net box, idle camera orbit or game-pausing tutorials; Papyrus log on.
SKYRIM_INI = (('General', 'bAlwaysActive', '1'), ('General', 'sIntroSequence', ''), ('Interface', 'bShowTutorials', '0'),
              ('Bethesda.net', 'bEnablePlatform', '0'), ('Bethesda.net', 'bAutoSkipMainMenuLogin', '1'),
              ('Camera', 'fAutoVanityModeDelay', '1000000'), ('Papyrus', 'bEnableLogging', '1'))
#: Low preset + a small hidden window; FULL volume (sandbox mutes): docs/commentary/headless_testing.md#sandbox-mute
PREFS_INI = (('Display', 'bFull Screen', '0'), ('Display', 'bBorderless', '1'),
             ('Display', 'iSize W', '640'), ('Display', 'iSize H', '360'),
             ('AudioMenu', 'fAudioMasterVolume', '1.0000'), ('General', 'bUpsellOwned', '1'), ('General', 'bFreebiesSeen', '1'))
#: The sandbox's audio switch: '1' muted, '0' unmuted, SANDBOX_QUIET the level of `--record --sound` (game_bridge/sandbox).
SANDBOX_MUTE = 'TES_SANDBOX_MUTE'
#: The audio of a run recorded with `--sound`: unmuted at about -40 dB, for OBS's capture of the game to measure.
SANDBOX_QUIET = '2'
#: The running block's `--ini` settings as (file, (section, key, value)), which `launch` applies last.
_RUN_INI = []
#: The window size of a recorded run (`--record`), width then height.
RECORD_SIZE = (('Display', 'iSize W', '2560'), ('Display', 'iSize H', '1440'))
#: Skyrim.ini lines of a recorded run: field of view 90 (the user's choice; the game's own is ~65).
RECORD_SKYRIM_INI = (('Display', 'fDefaultWorldFOV', '90'), ('Display', 'fDefault1stPersonFOV', '90'))


def instance_folder(slot: int) -> str:
    """Test instance `slot`'s game folder (1 = the first)."""
    return FIRST_INSTANCE + ('' if slot == 1 else ' %d' % slot)


def my_games(slot: int) -> str:
    """Test instance `slot`'s My Games folder (SKSE logs, Saves)."""
    folder = instance_folder(slot)
    return os.path.join(folder, '_profile', 'Documents', 'My Games', exe_builds.chosen(folder).my_games)


def use_instance(slot: int) -> None:
    """Points the folder, profile, bridge pipe and hidden desktop at test instance `slot` (1 = the first).

    See: docs/commentary/headless_testing.md#parallel-instances
    """
    global INSTANCE, PROFILE, DOCUMENTS, LOCAL_APPDATA, MY_GAMES, PID_FILE, PIPE, DESKTOP, BUILD
    suffix = '' if slot == 1 else ' %d' % slot
    INSTANCE = instance_folder(slot)
    BUILD = exe_builds.chosen(INSTANCE)
    PROFILE = os.path.join(INSTANCE, '_profile')
    DOCUMENTS = os.path.join(PROFILE, 'Documents')
    LOCAL_APPDATA = os.path.join(PROFILE, 'LocalAppData')
    MY_GAMES = my_games(slot)
    PID_FILE = os.path.join(PROFILE, 'pid.txt')
    PIPE = r'\\.\pipe\tes_test_bridge' + suffix.strip()
    DESKTOP = 'TESConversionTest' + suffix.strip()


def share_saves() -> None:
    """Makes this instance's Saves a junction to instance 1's, so checkpoints load in either.

    Never `rmtree` a profile holding it: rmtree follows the junction into instance 1's saves.
    """
    saves = os.path.join(MY_GAMES, 'Saves')
    first = os.path.join(FIRST_INSTANCE, '_profile', 'Documents', 'My Games', BUILD.my_games, 'Saves')
    if INSTANCE == FIRST_INSTANCE or os.path.exists(saves):
        return
    os.makedirs(MY_GAMES, exist_ok=True)
    os.makedirs(first, exist_ok=True)
    subprocess.run(['cmd', '/c', 'mklink', '/J', saves, first], check=True, capture_output=True, **POPEN_FLAGS)


def steam_dir(game: str = 'skyrimse') -> str:
    """The `game` install's root (Skyrim SE by default), from the registry."""
    data = find_game_path(game)
    if not data:
        sys.exit('%s install not found in the registry' % game)
    return os.path.dirname(data)


def same_drive(src: str) -> str:
    """`src`, or for one on another drive than the instances its copy beside instance 1, made or refreshed once."""
    if os.path.splitdrive(src)[0].lower() == os.path.splitdrive(INSTANCE)[0].lower():
        return src
    drive, rest = os.path.splitdrive(os.path.abspath(src))
    copy = os.path.join(FIRST_INSTANCE, '_other_drive', drive.rstrip(':'), rest.lstrip(r'\/'))
    if not os.path.isfile(copy) or os.path.getsize(copy) != os.path.getsize(src):
        os.makedirs(os.path.dirname(copy), exist_ok=True)
        shutil.copyfile(src, copy + '.part')
        os.replace(copy + '.part', copy)
    return copy


def link(src: str, dst: str) -> None:
    """Hard-links `src` to `dst` inside the instance, replacing a stale `dst`."""
    if not os.path.isfile(src):
        sys.exit('missing source file: %s' % src)
    src = same_drive(src)
    if os.path.exists(dst):
        if os.path.samefile(src, dst):
            return
        os.remove(dst)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    os.link(src, dst)


def _section_bounds(lines: list, section: str):
    """(start, end) line indexes of `[section]` in `lines`, or None when absent."""
    header = '[%s]' % section.lower()
    start = next((i for i, l in enumerate(lines) if l.strip().lower() == header), None)
    if start is None:
        return None
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith('[')), len(lines))
    return start, end


def set_ini(text: str, settings) -> str:
    """`text` with each (section, key, value) in `settings` set, adding what is missing."""
    lines = text.splitlines()
    for section, key, value in settings:
        entry = '%s=%s' % (key, value)
        bounds = _section_bounds(lines, section)
        if bounds is None:
            lines += ['', '[%s]' % section, entry]
            continue
        start, end = bounds
        hit = next((i for i in range(start + 1, end)
                    if lines[i].split('=', 1)[0].strip().lower() == key.lower()), None)
        if hit is None:
            lines.insert(start + 1, entry)
        else:
            lines[hit] = entry
    return '\n'.join(lines) + '\n'


def ini_path(name: str) -> str:
    """The profile's INI `name`; Skyrim.ini is the build's own name for it (VR's SkyrimVR.ini)."""
    return os.path.join(MY_GAMES, BUILD.skyrim_ini if name == 'Skyrim.ini' else name)


def plugins_txt() -> str:
    """The profile's Plugins.txt."""
    return os.path.join(LOCAL_APPDATA, BUILD.my_games, 'Plugins.txt')


def apply_ini(name: str, settings, base: str = None) -> None:
    """Sets `settings` in the profile's INI `name`, on top of `base` or the file as it is."""
    path = ini_path(name)
    if base is None:
        try:
            with open(path, encoding='utf-8', errors='replace') as f:
                base = f.read()
        except OSError:
            base = ''
    with open(path, 'w', encoding='utf-8') as f:
        f.write(set_ini(base, settings))


def write_prefs(root: str, preset: str, extra=()) -> None:
    """SkyrimPrefs.ini from graphics preset file `preset`, PREFS_INI and `extra`."""
    with open(os.path.join(root, preset), encoding='utf-8', errors='replace') as f:
        apply_ini('SkyrimPrefs.ini', PREFS_INI + tuple(extra), f.read())


def write_skyrim_ini(root: str) -> None:
    """Skyrim.ini from the game's Skyrim_Default.ini (or the build's own default) and SKYRIM_INI."""
    default = os.path.join(steam_dir(BUILD.game), BUILD.default_ini) if BUILD.default_ini else ''
    with open(default or os.path.join(root, 'Skyrim_Default.ini'), encoding='utf-8', errors='replace') as f:
        apply_ini('Skyrim.ini', SKYRIM_INI, f.read())


def write_profile(root: str, plugins) -> None:
    """Writes the sandbox profile: Skyrim.ini, SkyrimPrefs.ini and Plugins.txt."""
    os.makedirs(MY_GAMES, exist_ok=True)
    write_skyrim_ini(root)
    write_prefs(root, 'Low.ini')
    os.makedirs(os.path.dirname(plugins_txt()), exist_ok=True)
    with open(plugins_txt(), 'w', encoding='utf-8') as f:
        f.write(''.join('*%s\n' % name for name in plugins))


def link_mod(name: str, data: str, linked: set = None) -> list:
    """Links the converted `output/<name>` tree (or the absolute folder `name`) into `data`, COPYING root plugins/archives.

    The game holds a plugin or archive open, so a linked one made the next
    import or pack fail at its final rename. The root's other files are build
    records, not game data. Loose files an earlier link left at paths the
    archives now hold are removed, or they would override the archives;
    `linked` collects every file a build links, across its mods.
    See: docs/commentary/headless_testing.md#parallel-instances
    """
    root = name if os.path.isabs(name) else os.path.join(REPO, 'output', name)
    if not os.path.isdir(root):
        sys.exit('no converted output at %s' % root)
    plugins = []
    linked = set() if linked is None else linked
    for folder, _, files in os.walk(root):
        rel = os.path.relpath(folder, root)
        for file in files:
            is_plugin = file.lower().endswith(('.esm', '.esp', '.esl'))
            if rel == '.' and not (is_plugin or file.lower().endswith('.bsa')):
                continue
            dst = os.path.normpath(os.path.join(data, rel, file))
            linked.add(os.path.normcase(dst))
            if rel != '.':
                link(os.path.join(folder, file), dst)
            elif is_plugin:
                plugins.append(file)
                copy_runtime_file(os.path.join(folder, file), dst)
            else:
                copy_if_changed(os.path.join(folder, file), dst)
    drop_shadowing_links(root, data, linked)
    return plugins


def copy_if_changed(src: str, dst: str) -> None:
    """Copies `src` to `dst` unless a copy of the same size and time is there already."""
    if os.path.isfile(dst):
        a, b = os.stat(src), os.stat(dst)
        if (a.st_size, a.st_mtime_ns) == (b.st_size, b.st_mtime_ns):
            return
    copy_runtime_file(src, dst)


def drop_shadowing_links(root: str, data: str, linked: set) -> int:
    """Removes files in `data` at paths the archives of output folder `root` hold but this link did not place.

    They are links an earlier build made to loose copies since deleted; left
    in place they would override the archives.

    See: docs/commentary/asset_convert_bsa.md#archive-only-output
    """
    try:
        with open(ledger_file(root, output_files.MANIFEST_NAME), encoding='utf-8') as f:
            archived = json.load(f).get('files', {})
    except (OSError, ValueError):
        return 0
    dropped = 0
    for rel in archived:
        dst = os.path.normpath(os.path.join(data, *rel.split('\\')))
        if os.path.normcase(dst) not in linked and os.path.isfile(dst):
            os.remove(dst)
            dropped += 1
    if dropped:
        print('removed %d stale loose link(s) the archives of %s replace' % (dropped, os.path.basename(root)))
    return dropped


def copy_runtime_file(src: str, dst: str) -> None:
    """Copies `src` to `dst`, so a runtime rebuild or another instance never shares this instance's file.

    See: docs/commentary/headless_testing.md#parallel-instances
    """
    if os.path.exists(dst):
        os.remove(dst)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copy2(src, dst)


def link_runtime(data: str, plugins: list, choice: tuple = (None, None)) -> list:
    """Copies the runtime DLLs and their INIs, and writes the menus, tables and MCM page the package composes,
    with the classes and signs of Oblivion or Morrowind when loaded (else the config's). An earlier build's copy of a DLL
    LegacyRuntime replaced is deleted: while one is there LegacyRuntime stays off. Returns every path written."""
    for name in OLD_RUNTIMES:
        old = os.path.join(data, 'SKSE', 'Plugins', name + '.dll')
        if os.path.exists(old):
            os.remove(old)
    required, optional = MODS[MOD_NAME]
    missing = [str(source) for source, _target in required if not os.path.isfile(source)]
    if missing:
        raise SystemExit(f'runtime file(s) missing, perhaps being built right now: {", ".join(missing)}')
    for source, target in required + optional:
        if os.path.isfile(source):
            copy_runtime_file(str(source), os.path.join(data, str(target)))
    loaded = {name.lower() for name in plugins}
    chosen = next((name for name, plugin in SETS.items() if plugin.lower() in loaded), None)
    choice = tuple(mine or configured for mine, configured in zip(choice, configured_choice()))
    composed = (shared_menus(EXPORT_ROOT, choice, chosen)
                + chargen_files(EXPORT_ROOT, chosen) + fallout_menus(EXPORT_ROOT) + redguard_menus()
                + more_perks_files(EXPORT_ROOT))
    written = []
    for target, payload in composed:
        path = os.path.join(data, str(target))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if os.path.exists(path):
            os.remove(path)
        with open(path, 'wb') as f:
            f.write(payload if isinstance(payload, bytes) else Path(payload).read_bytes())
        written.append(path)
    print('wrote %d composed menu, table and MCM file(s)' % len(composed))
    return written


def link_skse_scripts(data: str, overrides=()) -> int:
    """Links the SKSE release's Papyrus scripts into `data`, then `overrides` over them; how many SKSE's had."""
    release = os.path.join(FIRST_INSTANCE, BUILD.skse_dir)
    scripts = glob.glob(os.path.join(release, '*', 'Data', 'Scripts', '*.pex'))
    for path in scripts + list(overrides):
        link(path, os.path.join(data, 'Scripts', os.path.basename(path)))
    if not scripts:
        print('no SKSE scripts under %s: extract the SKSE release archive there' % release)
    return len(scripts)


def loadable(data: str, plugins: list) -> list:
    """The `plugins` whose every master is in `data`, so a linked folder's dev patch
    for a game not in the instance stays off."""
    keep = []
    for name in plugins:
        missing = [m for m in plugin_masters(os.path.join(data, name)) if not os.path.exists(os.path.join(data, m))]
        if missing:
            print('not enabling %s: missing master(s) %s' % (name, ', '.join(missing)))
        else:
            keep.append(name)
    return keep


def drop_unbuilt_root_files(data: str, placed: set) -> None:
    """Removes every plugin or archive in the root of `data` that this build did not place (normcased paths).

    See: docs/commentary/headless_testing.md#parallel-instances
    """
    for path in glob.glob(os.path.join(data, '*')):
        if path.lower().endswith(('.esm', '.esp', '.esl', '.bsa')) and os.path.normcase(path) not in placed:
            os.remove(path)


#: The one folder under Data the game writes itself; every other is the build's.
GAME_DATA_DIRS = frozenset({'shadercache'})


def mod_folders(data: str) -> list:
    """Every folder in the root of `data` the build owns (all but GAME_DATA_DIRS); a folder whose real
    path leaves the instance (a junction or link) is never one, so the sweep cannot reach outside it."""
    inside = os.path.normcase(os.path.realpath(data)) + os.sep
    return [p for p in glob.glob(os.path.join(data, '*'))
            if os.path.isdir(p) and os.path.basename(p).lower() not in GAME_DATA_DIRS
            and os.path.normcase(os.path.realpath(p)).startswith(inside)]


def drop_unlinked_mod_files(data: str, linked: set) -> int:
    """Removes every file in a mod folder of `data` (meshes, textures, SKSE, ...) this build did not link.

    Runs before the runtime, bridge, scripts and address library are placed
    again. A mod left out of this build, by this build or any earlier one, must
    not keep its loose assets, sidecars or graph fragments in the instance.
    See: docs/commentary/headless_testing.md#stale-mod-files
    """
    found = (os.path.join(folder, f) for top in mod_folders(data) for folder, _, files in os.walk(top) for f in files)
    stale = [path for path in found if os.path.normcase(path) not in linked]
    for path in stale:
        os.remove(path)
    for top in mod_folders(data):
        for folder, _, _ in os.walk(top, topdown=False):
            if not os.listdir(folder):
                os.rmdir(folder)
    if stale:
        print('removed %d file(s) in Data this build did not link (its runtime and scripts are placed again)'
              % len(stale))
    return len(stale)


def link_extra_skse(data: str, dlls) -> None:
    """Links third-party SKSE plugin files `dlls` (and their csv data) into `data`, first removing those an earlier
    build linked."""
    listed = os.path.join(PROFILE, 'extra_skse_plugins.txt')
    folder = os.path.join(data, 'SKSE', 'Plugins')
    old = open(listed, encoding='utf-8').read().split() if os.path.exists(listed) else []
    for name in old:
        if os.path.exists(os.path.join(folder, name)):
            os.remove(os.path.join(folder, name))
    for dll in dlls:
        link(dll, os.path.join(folder, os.path.basename(dll)))
    os.makedirs(PROFILE, exist_ok=True)
    with open(listed, 'w', encoding='utf-8') as f:
        f.write('\n'.join(os.path.basename(dll) for dll in dlls))


def face_fix() -> list:
    """[FACE_FIX] when staged; a loud warning when not, since every NPC face then renders dark.

    See: docs/commentary/headless_testing.md#face-fix
    """
    if os.path.exists(FACE_FIX):
        return [FACE_FIX]
    print('WARNING: Face Discoloration Fix not found at %s: NPC faces will render dark' % FACE_FIX)
    return []


def plugins_of(mods) -> list:
    """The plugin files at the root of each converted output folder in `mods`."""
    roots = [m if os.path.isabs(m) else os.path.join(REPO, 'output', m) for m in mods]
    return [f for root in roots if os.path.isdir(root) for f in os.listdir(root)
            if f.lower().endswith(('.esm', '.esp', '.esl'))]


def hybrid_mods(plugins, mods) -> list:
    """[the shared hybrid assets mod] when a hybrid-mode plugin needs it.

    See: docs/commentary/headless_testing.md#hybrid-shared-assets
    """
    if HYBRID_MOD in mods or not os.path.isdir(os.path.join(REPO, 'output', HYBRID_MOD)):
        return []
    return [HYBRID_MOD] if any(is_hybrid(record_dir(EXPORT_ROOT, p)) for p in plugins) else []


def game_select_mods(mods) -> list:
    """[the game selector] whenever converted mods are linked without it, as every player has it.

    See: docs/commentary/headless_testing.md#game-selector-always
    """
    name = BUILD.start_mod
    if not mods or name in mods or not os.path.isdir(os.path.join(REPO, 'output', name)):
        return []
    return [name]


def body_patch_mods(mods) -> list:
    """[the body-slot patch] whenever converted mods are linked without one and it is built; it loads last.

    See: docs/commentary/headless_testing.md#body-slots-patch
    """
    patch = by_key(BUILD.key).body_patch
    if not mods or patch in map(os.path.basename, mods) or not os.path.isdir(os.path.join(REPO, 'output', patch)):
        return []
    return [patch]


def enderal_nehrim_mods(mods) -> list:
    """[Nehrim's leveling files] when an Enderal build links Nehrim.esm and they are built, as an install does.

    See: docs/commentary/headless_testing.md#enderal-instance
    """
    if BUILD.key != 'enderal' or 'Nehrim.esm' not in mods or NEHRIM_IN_ENDERAL in mods:
        return []
    return [NEHRIM_IN_ENDERAL] if os.path.isdir(os.path.join(REPO, 'output', NEHRIM_IN_ENDERAL)) else []


def body_patch_for(data: str) -> str:
    """`data`, its body-slot patch rebuilt over the game's masters alone (its models stay linked) if it lacks a master.

    See: docs/commentary/asset_convert_armor.md#added-presets
    """
    patch = os.path.join(data, BODY_SLOTS_PATCH + '.esp')
    named = masters(Path(patch).read_bytes()) if os.path.exists(patch) else []
    if not all(os.path.exists(os.path.join(data, name)) for name in named):
        os.remove(patch)
        with tempfile.TemporaryDirectory() as meshes:
            patch_plugins([os.path.join(data, name) for name in by_key(BUILD.key).masters], patch, meshes_root=meshes)
    return data


def skse_dll(root: str, archive: str) -> str:
    """The build's SKSE DLL: AE's beside the Steam exe, a pre-AE build's from its release, extracted once."""
    if BUILD.skse_dll == exe_builds.BUILDS['ae'].skse_dll:
        return os.path.join(root, BUILD.skse_dll)
    release = os.path.join(FIRST_INSTANCE, BUILD.skse_dir)
    exe_builds.extract_once(archive, release, '--skse-archive')
    found = glob.glob(os.path.join(release, '*', BUILD.skse_dll))
    if not found:
        sys.exit('no %s under %s' % (BUILD.skse_dll, release))
    return found[0]


def build(steam_exe: bool, plugins, mods=(), skse_plugins=(), choice: tuple = (None, None),
          skse_archive: str = None, esl_archives=()) -> None:
    """Links the vanilla game, SKSE, the bridge and each converted mod, and writes the profile; `choice` is the
    `(menuStyle, menuIcons)` the menus are composed in, the config's for either left None; `skse_archive` the
    SKSE release and `esl_archives` the ESL-support files a pre-AE build extracts on its first build."""
    root = steam_dir()
    data = os.path.join(INSTANCE, 'Data')
    vanilla = os.path.join(steam_dir(BUILD.game), 'Data')
    enabled = list(BUILD.plugins) + list(plugins)
    linked = enderal_loose.link_into(vanilla, data, link) if BUILD.key == 'enderal' else set()
    for mod in (list(mods) + hybrid_mods(plugins_of(mods), mods) + enderal_nehrim_mods(mods) + game_select_mods(mods)
                + body_patch_mods(mods)):
        enabled += link_mod(mod, data, linked)
    drop_unlinked_mod_files(data, linked)
    if mods:
        for path in link_runtime(data, enabled, choice):
            linked.add(os.path.normcase(path))
            enabled += [os.path.basename(path)] if path.lower().endswith('.esp') else []
    for name, source in [(BUILD.exe_name, os.path.join(root, 'SkyrimSE.exe') if steam_exe else BUILD.exe),
                         (BUILD.skse_dll, skse_dll(root, skse_archive))] + \
            [(n, os.path.join(root, n)) for n in ROOT_FILES] + list(BUILD.root_extras):
        link(source, os.path.join(INSTANCE, name))
    archives = exe_builds.archives(BUILD, vanilla, plugins)
    for name in list(BUILD.data_files) + archives + list(plugins):
        link(os.path.join(vanilla, name), os.path.join(data, name))
        linked.add(os.path.normcase(os.path.join(data, name)))
    drop_unbuilt_root_files(data, linked)
    runtime_settings.silence_player(data)
    if BUILD.address_library:
        link(os.path.join(root, 'Data', BUILD.address_library), os.path.join(data, BUILD.address_library))
    copy_runtime_file(BRIDGE_DLL, os.path.join(data, 'SKSE', 'Plugins', 'TESGameBridge.dll'))
    esl_dlls, esl_scripts = exe_builds.esl_support(FIRST_INSTANCE, BUILD, esl_archives)
    link_extra_skse(data, list(skse_plugins) + esl_dlls + face_fix())
    (engine_fixes.install(ENGINE_FIXES, INSTANCE, data, link) if BUILD.engine_fixes
     else engine_fixes.remove(INSTANCE, data))
    if BUILD.key != 'enderal':
        link_skse_scripts(data, esl_scripts)
    if os.path.exists(os.path.join(INSTANCE, 'steam_appid.txt')):
        os.remove(os.path.join(INSTANCE, 'steam_appid.txt'))
    enabled = loadable(body_patch_for(data), enabled)
    write_profile(root, enabled)
    share_saves()
    print('built %s (%s exe, %d archives, plugins: %s)' % (
        INSTANCE, 'Steam' if steam_exe else 'unpacked', len(archives), ', '.join(enabled) or 'none'))


def running_pid() -> int:
    """The pid of the running test instance, or 0: the launched one, else any game running from this instance's exe.

    See: docs/commentary/headless_testing.md#an-orphaned-game
    """
    try:
        with open(PID_FILE) as f:
            pid = int(f.read().strip())
    except (OSError, ValueError):
        pid = 0
    if pid and hidden_launch.process_image(pid):
        return pid
    return hidden_launch.pid_running(os.path.join(INSTANCE, BUILD.exe_name))


def exit_note() -> str:
    """The launched game's exit code for a "GAME EXITED" line, '' when another process launched it."""
    with open(PID_FILE) as f:
        code = hidden_launch.exit_code(int(f.read().strip() or 0))
    return ' (exit code %s)' % code if code else ''


def slot_running(slot: int) -> bool:
    """Whether instance `slot`'s game runs; points the module at that instance."""
    use_instance(slot)
    return bool(running_pid())


def launch(extra_env=None, prefs=(), skyrim=()) -> None:
    """Starts the instance hidden, muted, sandboxed and under SKSE; refuses a second copy.

    The INI settings are re-applied first, because the game rewrites
    SkyrimPrefs.ini on every run. `extra_env` adds variables for the game; `prefs` overrides PREFS_INI and
    `skyrim` SKYRIM_INI.
    """
    wait_for_commit(GAME_COMMIT_MB)
    if running_pid():
        sys.exit('test instance already running (pid %d)' % running_pid())
    apply_ini('Skyrim.ini', SKYRIM_INI + tuple(skyrim))
    apply_ini('SkyrimPrefs.ini', PREFS_INI + tuple(prefs))
    for name, setting in _RUN_INI:
        apply_ini(name, [setting])
    env = {'TES_BRIDGE_PIPE': PIPE,
           SANDBOX_MUTE: '1',
           'TES_SANDBOX_DOCUMENTS': DOCUMENTS, 'TES_SANDBOX_LOCALAPPDATA': LOCAL_APPDATA,
           **(extra_env or {})}
    if BUILD.key == 'vr':
        env.update(exe_builds.vr_env(PROFILE))
    pid = hidden_launch.launch(os.path.join(INSTANCE, BUILD.exe_name), INSTANCE, DESKTOP,
                               [SANDBOX_DLL, (os.path.join(INSTANCE, BUILD.skse_dll), BUILD.skse_entry)], env)
    with open(PID_FILE, 'w') as f:
        f.write(str(pid))
    print('launched pid %d on hidden desktop %s' % (pid, DESKTOP))


def tail(path: str, lines: int, encoding: str = 'utf-8') -> list:
    """The last `lines` lines of `path`, or [] when it does not exist."""
    try:
        with open(path, encoding=encoding, errors='replace') as f:
            return f.read().splitlines()[-lines:]
    except OSError:
        return []


def status() -> int:
    """Prints whether the instance runs, its log tails and a bridge ping; 0 when it answers."""
    pid = running_pid()
    print('process: %s' % ('pid %d' % pid if pid else 'not running'))
    for log in (os.path.join(DOCUMENTS, 'TESSandbox.log'),
                os.path.join(MY_GAMES, 'SKSE', BUILD.skse_dll.split('_')[0] + '.log'),
                os.path.join(MY_GAMES, 'SKSE', 'TESGameBridge.log')):
        print('--- %s' % log)
        for line in tail(log, 8):
            print('    ' + line)
    try:
        with Bridge(pipe=PIPE, timeout=5) as bridge:
            print('bridge: %s' % bridge.status())
            return 0
    except BridgeError as err:
        print('bridge: %s' % err)
        return 1


def shot(path: str) -> None:
    """Saves the game's own frame (its back buffer, through the bridge) to `path`; with no bridge, a capture
    of the hidden window, which Windows' Auto HDR brightens.

    See: docs/commentary/headless_testing.md#screenshots-and-auto-hdr
    """
    frame = os.path.abspath(path) + '.bmp'
    try:
        Bridge(pipe=PIPE).frame(frame)
        Image.open(frame).save(path)
        os.remove(frame)
        print('saved %s' % path)
        return
    except BridgeError as err:
        print('bridge frame unavailable (%s); capturing the window, which Auto HDR brightens' % err)
    image = hidden_launch.capture(DESKTOP, BUILD.window_class)
    if image is None:
        sys.exit('no game window on desktop %s' % DESKTOP)
    image.save(path)
    print('saved %s' % path)


def _read_u(bridge: Bridge, address: int, size: int) -> int:
    """The little-endian unsigned `size`-byte value at `address` in the game."""
    return int.from_bytes(bytes.fromhex(bridge.readmem(address=address, length=size)['hex']), 'little')


def open_menus(bridge: Bridge, with_address: bool = False) -> list:
    """(RTTI class, flags) of every open menu, bottom of the stack first; with
    `with_address`, (class, flags, IMenu address).

    Layout: MenuManager singleton id 400327, IMenu* array at +0x110 and count
    at +0x120 (tes_runtime/tes/ids.h); IMenu flags at +0x1C, bit 0 pauses the game.
    """
    manager = _read_u(bridge, int(bridge.readmem(id=MENU_MANAGER_ID, length=8)['address']), 8)
    stack = _read_u(bridge, manager + 0x110, 8)
    menus = []
    for i in range(_read_u(bridge, manager + 0x120, 4)):
        menu = _read_u(bridge, stack + 8 * i, 8)
        entry = (_menu_class(bridge, menu), _read_u(bridge, menu + 0x1C, 4))
        menus.append(entry + (menu,) if with_address else entry)
    return menus


#: The class `open_menus` reports for a menu whose vtable carries no RTTI.
NO_RTTI_MENU = '(no RTTI)'


def _menu_class(bridge: Bridge, menu: int) -> str:
    """The RTTI class of the IMenu at `menu`; NO_RTTI_MENU for LegacyRuntime's own menus, whose
    hand-built vtable (common/custom_menu.cpp) has none. RTTI offsets are relative to the defining
    module, whose base the locator's own offset at +0x14 gives.
    """
    try:
        locator = _read_u(bridge, _read_u(bridge, menu, 8) - 8, 8)
        base = locator - _read_u(bridge, locator + 0x14, 4)
        type_name = base + _read_u(bridge, locator + 12, 4) + 16
        return bridge.readmem(address=type_name, length=96, as_string=True)['string'][4:-2]
    except BridgeError:
        return NO_RTTI_MENU


def box_buttons(bridge: Bridge) -> int:
    """How many buttons the newest queued message box has; 0 with none queued."""
    queue = int(bridge.readmem(id=MESSAGE_BOX_QUEUE_ID, length=8)['address'])
    count = _read_u(bridge, queue + 0x10, 4)
    if not count:
        return 0
    box = _read_u(bridge, _read_u(bridge, queue, 8) + 8 * (count - 1), 8)
    return _read_u(bridge, box + 0x30, 4) if box else 0


def press_message_button(bridge: Bridge, button: int) -> bool:
    """Clicks `button` of the open MessageBoxMenu through its own `buttonPress`
    callback, so a Papyrus `Message.Show` gets its answer; False with no box open.

    FxDelegateArgs: the handler (the menu) at +0x18, the GFxValue array at
    +0x28 and its count at +0x30; the first value is a number (type 3 at +0x8)
    whose double (+0x10) is the button index.
    """
    boxes = [menu for name, _flags, menu in open_menus(bridge, True) if name == 'MessageBoxMenu']
    if not boxes:
        return False
    args = bridge.alloc(0x60)
    value = args + 0x40
    bridge.writemem(args, bytes(0x60))
    bridge.writemem(args + 0x18, struct.pack('<Q', boxes[-1]))
    bridge.writemem(args + 0x28, struct.pack('<QI', value, 1))
    bridge.writemem(value + 0x8, struct.pack('<Iid', 3, 0, float(button)))
    bridge.call(id=BUTTON_PRESS_ID, args_=[args])
    return True


def close_menu(bridge: Bridge, name: str) -> None:
    """Posts the engine's force-hide message to menu `name`, as PostMenuMessage does."""
    runtime_input.post_menu_message(bridge, name, runtime_input.MESSAGE_FORCE_HIDE)


def menu_input(action: str, target: str) -> None:
    """One `runtime_input.ACTIONS` action on `target`; prints the menus open after."""
    with Bridge(pipe=PIPE, timeout=10) as bridge:
        ours = [menu for name, flags, menu in open_menus(bridge, with_address=True) if name == NO_RTTI_MENU and flags & 1]
        runtime_input.act(bridge, action, target, BUILD.window_class, ours)
        time.sleep(1)
        print_menus(bridge)


def dismiss_popups(bridge: Bridge) -> list:
    """Answers each open message box with its first button, force-hides the rest; the registered names closed.

    See: docs/commentary/headless_testing.md#startup-popups
    """
    open_now = {name for name, flags in open_menus(bridge) if flags & 1}
    closed = [menu for rtti, menu in STARTUP_POPUPS if rtti in open_now]
    for menu in closed:
        if menu != 'MessageBoxMenu' or not press_message_button(bridge, 0):
            close_menu(bridge, menu)
    return closed


def close_named(name: str) -> None:
    """Closes menu `name` in the running instance (a message box by its first button); prints the menus left open."""
    with Bridge(pipe=PIPE, timeout=10) as bridge:
        if name != 'MessageBoxMenu' or not press_message_button(bridge, 0):
            close_menu(bridge, name)
        print_menus(bridge)


def print_menus(bridge: Bridge) -> None:
    """Prints the open menus, marking each one that pauses the game."""
    for name, flags in open_menus(bridge):
        print('%-24s flags=%#07x%s' % (name, flags, '  PAUSES GAME' if flags & 1 else ''))


def menus() -> None:
    """Connects and prints the open menus."""
    with Bridge(pipe=PIPE, timeout=10) as bridge:
        print_menus(bridge)


def connect(seconds: float) -> Bridge:
    """A bridge connection once the game answers `ping`, polling up to `seconds`; fails at once if the game exits."""
    deadline = time.time() + seconds
    low = free_commit_mb()
    while True:
        low = min(low, free_commit_mb())
        try:
            bridge = Bridge(pipe=PIPE, timeout=30).connect()
            bridge.ping()
            return bridge
        except BridgeError:
            if not running_pid():
                raise BridgeError('GAME EXITED before the bridge came up%s; lowest free commit %d MB'
                                  % (exit_note(), low), 'E_EXITED')
            if time.time() > deadline:
                raise
            time.sleep(1)


def game_hour(bridge: Bridge) -> float:
    """The GameHour global, read through the console."""
    return float(bridge.console('show GameHour').split('=')[1])


#: VR's start menus (RTTI, registered name); see docs/commentary/headless_testing.md#pre-ae-exes.
VR_START_MENUS = (('CalibrationOptionMenu', 'CalibrationOptionMenu'), ('MainMenu', 'Main Menu'))


def vr_coc(bridge: Bridge, cell: str, seconds: float = 90) -> None:
    """coc into `cell` on VR, whose start menus swallow it: hides any open one and retries until the player is in
    `cell`; exits after `seconds`."""
    deadline = time.time() + seconds
    while True:
        open_now = {name for name, _flags in open_menus(bridge)}
        for rtti, name in VR_START_MENUS:
            if rtti in open_now:
                runtime_input.post_menu_message(bridge, name, runtime_input.MESSAGE_HIDE)
        bridge.console('coc %s' % cell)
        bridge.wait_ready(60000)
        if '>> 1.00' in bridge.console('player.GetInCell %s' % cell):
            return
        if time.time() > deadline:
            sys.exit('VR never entered %s; menus open: %s' % (cell, sorted(open_now)))
        time.sleep(2)


def enter_cell(bridge: Bridge, cell: str, settle: float) -> None:
    """Waits `settle` s at the main menu, then coc into `cell`, dismissing startup popups (and VR's start menus,
    which ignore coc)."""
    time.sleep(settle)
    closed = dismiss_popups(bridge)
    if BUILD.key == 'vr':
        vr_coc(bridge, cell)
    else:
        bridge.console('coc %s' % cell)
        bridge.wait_ready(60000)
    closed += dismiss_popups(bridge)
    if closed:
        print('dismissed startup popup(s): %s' % ', '.join(closed))


def smoke(cell: str, settle: float) -> int:
    """Checks the launched instance end to end; 0 when every check passes.

    Waits `settle` s at the main menu (startup popups arrive late), then coc
    into `cell` with no input, no menu pausing the game, game time advancing
    (timescale 1000 for 2 s), and a screenshot.
    """
    started = time.time()
    with connect(120) as bridge:
        print('bridge up after %.1fs' % (time.time() - started))
        enter_cell(bridge, cell, settle)
        pausing = [name for name, flags in open_menus(bridge) if flags & 1]
        bridge.console('set timescale to 1000')
        before = game_hour(bridge)
        time.sleep(2)
        advanced = game_hour(bridge) - before
    shot(os.path.join(PROFILE, 'smoke.png'))
    checks = {'no menu pauses the game %s' % pausing: not pausing,
              'game time advanced %.3f h in 2 s' % advanced: advanced > 0.1}
    for name, ok in checks.items():
        print('%s  %s' % ('ok  ' if ok else 'FAIL', name))
    return 0 if all(checks.values()) else 1


#: Address Library ids of the two per-frame deltas: game time (scaled) and real time.
FRAME_DELTA_IDS = (('game delta', 410199), ('real delta', 410200))


def frame_deltas(bridge: Bridge) -> dict:
    """The engine's last frame deltas, in seconds, by name."""
    out = {}
    for name, stable_id in FRAME_DELTA_IDS:
        raw = bytes.fromhex(bridge.readmem(id=stable_id, length=4)['hex'])
        out[name] = struct.unpack('<f', raw)[0]
    return out


@contextlib.contextmanager
def ini_overrides(settings: list):
    """Sets each `File.ini:Section:key=value` in the profile's INI of that name for
    the block, then restores each file, so one run's settings never outlive it;
    `launch` re-applies them over its own, so one can set the window size."""
    saved = {}
    for setting in settings:
        name, section, entry = setting.split(':', 2)
        key, value = entry.split('=', 1)
        path = ini_path(name)
        if name not in saved:
            with open(path, encoding='utf-8', errors='replace') as f:
                saved[name] = f.read()
        apply_ini(name, [(section, key, value)])
        _RUN_INI.append((name, (section, key, value)))
    try:
        yield
    finally:
        _RUN_INI.clear()
        for name, text in saved.items():
            with open(ini_path(name), 'w', encoding='utf-8') as f:
                f.write(text)


def speed(cell: str, settle: float, commands: list, seconds: float) -> None:
    """Launches, coc, runs console `commands`, and prints game seconds per real
    second over `seconds`, with sampled frame deltas.
    See: docs/commentary/headless_testing.md#speed
    """
    launch()
    try:
        with connect(120) as bridge:
            enter_cell(bridge, cell, settle)
            for command in commands:
                print('%s -> %s' % (command, bridge.console(command).strip()))
            scale = float(bridge.console('show TimeScale').split('=')[1])
            started, before = time.time(), game_hour(bridge)
            samples = []
            while time.time() - started < seconds:
                samples.append(frame_deltas(bridge))
                time.sleep(0.5)
            elapsed, advanced = time.time() - started, game_hour(bridge) - before
    finally:
        stop()
    print('game seconds per real second: %.2f (timescale %g)' % (advanced * 3600 / scale / elapsed, scale))
    for name, _id in FRAME_DELTA_IDS:
        values = sorted(s[name] for s in samples)
        print('%s: median %.4f s (%.1f per second), min %.4f, max %.4f' % (
            name, values[len(values) // 2], 1 / max(values[len(values) // 2], 1e-6), values[0], values[-1]))


#: Settings `--fast` adds: frames of a fixed game step steered to ~25x real time; the path queue cap; its physics steps.
FAST_INI = ['Skyrim.ini:General:iFPSClamp=60', 'Skyrim.ini:Display:iVSyncPresentInterval=0',
            'Skyrim.ini:Display:bLockFramerate=0', 'Skyrim.ini:Pathfinding:iMaxQueuedPathingRequests=1250',
            'Skyrim.ini:HAVOK:uMaxNumPhysicsStepsPerUpdate=6', 'Skyrim.ini:HAVOK:uMaxNumPhysicsStepsPerUpdateComplex=3']
#: Settings `questtest` adds: subtitles, without which no spoken line is recorded.
PAPYRUS_INI = ['SkyrimPrefs.ini:Interface:bGeneralSubtitles=1', 'SkyrimPrefs.ini:Interface:bDialogueSubtitles=1']

def checkpoint_name(case: str) -> str:
    """The sandbox save made after `case` passed."""
    return 'mwtest_' + re.sub(r'\W', '_', case)


def file_state(path: str) -> tuple:
    """`path`'s (mtime, size), or (0, 0) when it does not exist."""
    return (os.path.getmtime(path), os.path.getsize(path)) if os.path.exists(path) else (0, 0)


def save_path(name: str) -> str:
    """Save `name`, no extension, in the folder this build saves to."""
    return os.path.join(MY_GAMES, BUILD.saves, name)


def saves_written() -> list:
    """Paths (no extension) of the saves this game's own SKSE log names; every instance shares the Saves folder."""
    logs = glob.glob(os.path.join(MY_GAMES, 'SKSE', 'skse*.log'))
    with open(max(logs, key=os.path.getmtime), encoding='utf-8', errors='replace') as f:
        return [save_path(n) for n in re.findall(r'^\s*save name is (.+?)\s*$', f.read(), re.M)]


def saved(bridge: Bridge, name: str, seconds: float = 15) -> bool:
    """Saves the game as `name` in the sandbox the way Game.RequestSave does; whether it was written within `seconds`.

    An older save of that name goes first: a refused save must not leave another playthrough to resume from.
    See: docs/commentary/headless_testing.md#checkpoint-saves-are-engine-queued
    """
    before, last = len(saves_written()), None
    target = save_path(name)
    for ext in ('.ess', '.skse'):
        Path(target + ext).unlink(missing_ok=True)
    manager = struct.unpack('<Q', bytes.fromhex(bridge.readmem(id=SAVE_MANAGER_ID, length=8)['hex']))[0]
    bridge.call(id=QUEUE_SAVE_TASK_ID, args_=[manager, REQUEST_SAVE])
    deadline = time.time() + seconds
    while time.time() < deadline:
        time.sleep(0.5)
        written = (saves_written()[before:] or [''])[-1]
        state = (written, file_state(written + '.ess'))
        if state == last and os.path.isfile(written + '.ess'):
            for ext in ('.ess', '.skse'):
                if os.path.isfile(written + ext):
                    os.replace(written + ext, target + ext)
            return True
        last = state
    return False


def run_console(bridge: Bridge, text: str) -> str:
    """Runs a console line, `<FormID>.<command>` on that reference; its output, or the error."""
    on_ref = re.match(r'([0-9A-Fa-f]{8})\.(.+)$', text)
    try:
        if on_ref:
            return bridge.console(on_ref.group(2), ref=int(on_ref.group(1), 16)).strip()
        return bridge.console(text).strip()
    except BridgeError as error:
        return 'ERROR %s' % error


def handle_lines(bridge: Bridge, results: str, lines: list, handled: int, checkpoints: bool,
                 respond=None) -> int:
    """Runs each new console request and, with `checkpoints`, saves after each newly
    passed case (retrying once), then acknowledges them to the runner; the lines handled.

    `respond(line)` sees every line first; text it returns is the line's answer,
    written to `<results>.answer` before the ack.
    """
    for line in lines[handled:]:
        reply = respond(line) if respond else None
        if reply is not None:
            with open(results + '.answer', 'w', encoding='utf-8') as f:
                f.write(reply)
        elif 'console' in line:
            print('console %s -> %s' % (line['console'], run_console(bridge, line['console'])))
        elif checkpoints and line.get('ok'):
            name = checkpoint_name(line['case'])
            ok = saved(bridge, name) or saved(bridge, name)
            print('checkpoint %s%s' % (name, '' if ok else ' -- NOT SAVED'))
    if len(lines) > handled:
        with open(results + '.ack', 'w', encoding='utf-8') as f:
            f.write(str(len(lines)))
    return len(lines)


#: Seconds the runtime log may stay unchanged before the game counts as hung (passing lanes' longest gap: 74 s).
HUNG_SECONDS = 60

#: Seconds the runner may write nothing before a stall is reported (report only; the run goes on).
STALLED_SECONDS = 180


class Quiet:
    """How long a file has gone unchanged."""

    def __init__(self, path: str):
        """Starts the clock at the file's current state."""
        self.path, self.state, self.since = path, file_state(path), time.time()

    def seconds(self) -> float:
        """Seconds since the file last changed."""
        now = file_state(self.path)
        if now != self.state:
            self.state, self.since = now, time.time()
        return time.time() - self.since


def game_answers(bridge: Bridge) -> bool:
    """True when the game's main thread still runs a console line (a long quiet `until` is not a hang)."""
    try:
        return bool(bridge.console('GetCurrentTime'))
    except BridgeError:
        return False


#: Game.PlayBink's Address Library id: Skyrim freezes the main thread, Papyrus and the bridge until the movie ends.
PLAYBINK_ID = 55488


def playing_movie(pid) -> bool:
    """True when a thread of `pid` is inside Game.PlayBink (a movie is a wait, not a hang): a script's own
    thread may play it while the main thread waits.
    See: docs/commentary/headless_testing.md#a-movie-is-not-a-hang
    """
    if not pid or BUILD.key != 'ae':
        return False
    db = address_lib.load(address_lib.find_versionlib(BUILD.version))
    owners = (address_lib.owning_id(db, rva) for rva in crash_capture.stack_rvas(pid))
    if any(owner and owner[0] == PLAYBINK_ID for owner in owners):
        print('a movie is playing (Game.PlayBink): waiting for its end', flush=True)
        return True
    return False


def wait_results(path: str, seconds: float, bridge: Bridge, checkpoints: bool, game) -> list:
    """The result lines in `path` once its `done` line lands, the game exits or hangs (its runtime log
    unchanged for HUNG_SECONDS and no answer to a console line), or `seconds` pass, answering the runner's requests (`game.respond`)."""
    deadline = time.time() + seconds
    lines, handled, reader = [], 0, ResultReader(path, game.encoding)
    respond = game.respond(bridge) if game.respond else None
    log_path = os.path.join(MY_GAMES, 'SKSE', game.log)
    log_state, log_moved = file_state(log_path), time.time()
    runner, seen, low = Quiet(path), None, free_commit_mb()
    while time.time() < deadline:
        low = min(low, free_commit_mb())
        if file_state(path) != seen:
            seen = file_state(path)
            lines += reader.new_lines()
            handled = handle_lines(bridge, path, lines, handled, checkpoints, respond)
        if bridge.unanswered:
            print('GAME HUNG after %d result line(s): no reply to %s' % (len(lines), bridge.unanswered))
            crash_capture.snapshot(running_pid(), tag='hang_%s' % time.strftime('%m%d_%H%M%S'))
            break
        if lines and lines[-1].get('done'):
            break
        if runner.seconds() > STALLED_SECONDS:
            print('RUN STALLED after %d result line(s): nothing from the runner for %d s -- still waiting'
                  % (len(lines), STALLED_SECONDS), flush=True)
            runner = Quiet(path)
        if not running_pid():
            print('GAME EXITED after %d result line(s)%s; lowest free commit in the run %d MB'
                  % (len(lines), exit_note(), low))
            break
        if file_state(log_path) != log_state:
            log_state, log_moved = file_state(log_path), time.time()
        elif time.time() - log_moved > HUNG_SECONDS and (game_answers(bridge) or playing_movie(running_pid())):
            log_moved = time.time()
        elif time.time() - log_moved > HUNG_SECONDS:
            print('GAME HUNG after %d result line(s): %s unchanged for %d s' % (len(lines), game.log, HUNG_SECONDS))
            crash_capture.snapshot(running_pid(), tag='hang_%s' % time.strftime('%m%d_%H%M%S'))
            break
        time.sleep(game.poll)
    return lines


def case_names(path: str) -> list:
    """The case names in case file `path`, in order."""
    with open(path, encoding='utf-8') as f:
        return case_ledger.CASE_LINE.findall(f.read())


def _case_start(text: str, name: str, path: str) -> int:
    """Where case `name` begins in case-file `text`."""
    found = re.search(r'(?im)^\s*case\s+%s\s*$' % re.escape(name), text)
    if not found:
        raise SystemExit('no case %r in %s' % (name, path))
    return found.start()


def cases_from(path: str, first: str, last: str = None) -> str:
    """A copy of case file `path` in the profile from case `first` (else the start) through `last` (else the end)."""
    with open(path, encoding='utf-8') as f:
        text = f.read()
    start = _case_start(text, first, path) if first else 0
    end = len(text)
    if last:
        names = case_names(path)
        after = names.index(last) + 1 if last in names else None
        if after is None:
            raise SystemExit('no case %r in %s' % (last, path))
        end = _case_start(text, names[after], path) if after < len(names) else len(text)
    out = os.path.join(PROFILE, 'cases_from.mwtest')
    with open(out, 'w', encoding='utf-8') as f:
        f.write(text[start:end])
    return out


#: How long a `load` may take to raise "Creations are currently loaded ... continue loading this save?" (Yes = 0).
LOAD_PROMPT_SECONDS = 5
#: Times a `load` the main menu ignores is sent before the run gives up.
LOAD_TRIES = 5
#: Seconds a load may take to close the main menu.
LOAD_START_SECONDS = 30


def wait_message_box(bridge: Bridge, seconds: float) -> bool:
    """Whether a MessageBoxMenu opens within `seconds`."""
    return wait_menu(bridge, 'MessageBoxMenu', seconds)


def wait_menu_closed(bridge: Bridge, menu: str, seconds: float) -> bool:
    """Whether menu `menu` is gone within `seconds`; a menu stack read that fails mid-load counts as still open."""
    deadline = time.time() + seconds
    while time.time() < deadline:
        try:
            if all(name != menu for name, _flags in open_menus(bridge)):
                return True
        except BridgeError as error:
            print('menu stack not readable yet (%s); retrying' % error)
        time.sleep(0.5)
    return False


def wait_menu(bridge: Bridge, menu: str, seconds: float) -> bool:
    """Whether menu `menu` opens within `seconds`; a menu stack read that fails mid-load is retried,
    and a game that ended stops the run."""
    deadline = time.time() + seconds
    while time.time() < deadline:
        try:
            if any(name == menu for name, _flags in open_menus(bridge)):
                return True
        except BridgeError as error:
            if not running_pid():
                raise SystemExit('the game ended while waiting for %s%s' % (menu, exit_note())) from error
            print('menu stack not readable yet (%s); retrying' % error)
        time.sleep(0.5)
    return False


def ready_after_load(bridge: Bridge, seconds: float) -> None:
    """Waits until the game answers again, through the bridge errors a long load leaves behind.

    See: docs/commentary/headless_testing.md#new-game-click
    """
    deadline = time.time() + seconds
    while True:
        try:
            bridge.wait_ready(120000)
            return
        except BridgeError as error:
            if time.time() > deadline:
                raise
            print('new game: bridge not ready yet (%s); waiting' % error)
            time.sleep(2)


def start_new_game(bridge: Bridge, settle: float, game: int, fast: bool = False) -> None:
    """Clicks New at the main menu and answers TESGameSelect's prompt with button `game`, in god mode when `fast`.

    The click is sent ONCE: the load it starts can hold the main thread longer
    than the bridge waits (E_LOADING), and a resent click is a second New Game.
    See: docs/commentary/headless_testing.md#new-game-click
    """
    bridge.wait_ready(300000)
    time.sleep(settle)
    dismiss_popups(bridge)
    retries, bridge.loading_retries = bridge.loading_retries, 1
    try:
        bridge.call(id=NEW_GAME_ID, args_=[0])
    except BridgeError as error:
        if error.code not in ('E_LOADING', 'E_TRANSPORT'):
            raise
        print('new game: still loading after the click (%s); waiting' % error.code)
    finally:
        bridge.loading_retries = retries
    ready_after_load(bridge, 300)
    if not wait_message_box(bridge, 120):
        raise SystemExit('no game selector prompt after New Game; is TESGameSelect.esp linked?')
    if fast:
        god_mode_on(bridge)
    answer_selector(bridge, game)


#: The selector quest's chosen-game variable, as `sqv TESGSGameSelect` prints it.
_CHOSEN_GAME_RE = re.compile(r'ChosenGame_var\s*=\s*(-?\d+)')

#: Seconds with no box open, once the game is chosen, before the start-up boxes count as answered.
_BOXES_QUIET_SECONDS = 5


def selector_choice(bridge: Bridge) -> int:
    """The game TESGameSelect has recorded (0 = Skyrim, also before the choice, or while no console runs)."""
    try:
        match = _CHOSEN_GAME_RE.search(bridge.console('sqv TESGSGameSelect'))
    except BridgeError:
        return 0
    return int(match.group(1)) if match else 0


def answer_selector(bridge: Bridge, game: int) -> None:
    """Clicks `game` on each New Game box until the selector holds it, then OK on the one-button notices, as a player does.

    A converted game's Start Game Enabled quests can open boxes beside the
    prompt (FalloutNV's four pre-order packs), and either may be on top. Once
    the game is chosen, a box offering a choice is the game's own (Fallout 3's
    "Boy / Girl") and is left for the cases.
    See: docs/commentary/headless_testing.md#new-game-click
    """
    deadline, quiet_since, chosen = time.time() + 120, time.time(), False
    while time.time() < deadline:
        try:
            boxed = wait_message_box(bridge, 1)
            if boxed and chosen and box_buttons(bridge) > 1:
                return
            if boxed:
                time.sleep(1)
                press_message_button(bridge, 0 if chosen else game)
                time.sleep(1)
                quiet_since = time.time()
        except BridgeError as error:
            if playing_movie(running_pid()):
                deadline = time.time() + 120
            print('new game: box not answered yet (%s); retrying' % error, flush=True)
            continue
        chosen = chosen or selector_choice(bridge) == game
        if chosen and not boxed and time.time() - quiet_since > _BOXES_QUIET_SECONDS:
            return
    raise SystemExit('the game selector never recorded game %d' % game)


def save_to_load(args, cases: str) -> str:
    """The sandbox save a run starts from: `--load`, else the checkpoint before `--from`, else '' (a new game)."""
    names = case_names(cases)
    first = not args.from_case or names.index(args.from_case) == 0
    return (args.load or '') if first else checkpoint_name(names[names.index(args.from_case) - 1])


def start_load(bridge: Bridge, save: str) -> None:
    """Loads `save` from the main menu: a `load` that leaves the main menu open is sent again.

    See: docs/commentary/headless_testing.md#ignored-load
    """
    for _ in range(LOAD_TRIES):
        bridge.console('load %s' % save, timeout_ms=300000)
        if wait_message_box(bridge, LOAD_PROMPT_SECONDS):
            press_message_button(bridge, 0)
        if wait_menu_closed(bridge, 'Main Menu', LOAD_START_SECONDS):
            return
        print('load %s: still at the main menu; sending it again' % save, flush=True)
    raise SystemExit('the game never began loading %s' % save)


def enter_game(bridge: Bridge, args, cases: str) -> None:
    """Into the world for a run: a sandbox save (`--load`, `--from`), a New Game
    with `--new-game`, else coc `--cell`."""
    save = save_to_load(args, cases)
    if save:
        if not os.path.isfile(save_path(save) + '.ess'):
            raise SystemExit('no save %s in the sandbox; make it with --checkpoints' % save)
        time.sleep(args.settle)
        dismiss_popups(bridge)
        if args.fast:
            god_mode_on(bridge)
        start_load(bridge, save)
        ready_after_load(bridge, 300)
        wait_menu_closed(bridge, LOADING_MENU, 300)
        bridge.wait_ready(120000)
    elif args.new_game is not None:
        start_new_game(bridge, args.settle, args.new_game, args.fast)
    else:
        enter_cell(bridge, args.cell, args.settle)
    if args.fast:
        god_mode_on(bridge)


def god_mode_on(bridge: Bridge) -> None:
    """God mode on: `tgm` toggles, so one answering "disabled" is sent again.

    See: docs/commentary/headless_testing.md#god-mode-after-a-load
    """
    answer = tes4_cases.past_loading(lambda: bridge.console('tgm')).strip()
    if 'disabled' in answer.lower():
        answer = bridge.console('tgm').strip()
    print('god mode: %s' % answer, flush=True)


def join_cases(path: str, ext: str) -> str:
    """`path` itself, or for a folder every `*<ext>` in it, by name, joined into the profile."""
    if os.path.isfile(path):
        return os.path.abspath(path)
    joined = os.path.join(PROFILE, 'cases' + ext)
    with open(joined, 'w', encoding='utf-8') as out:
        for name in sorted(glob.glob(os.path.join(path, '*' + ext))):
            with open(name, encoding='utf-8') as f:
                out.write(f.read() + '\n')
    return joined


#: Seconds between the TES4 harness's reads of the runner's requests (25x as much game time at test speed).
TES4_POLL_SECONDS = 0.02


@dataclasses.dataclass
class CaseGame:
    """Which runtime runs a case run, and what the harness does for it."""

    prefix: str
    ext: str
    log: str
    poll: float
    #: (bridge) -> respond(line), the answers to the runner's requests (handle_lines).
    respond: object = None
    #: (case file) -> the case file the runner reads.
    prepare: object = None
    #: How the runner's results file is encoded.
    encoding: str = 'utf-8'


def player_interior(bridge: Bridge) -> int:
    """Runtime FormID of the interior the player is in, 0 outdoors: only MorrowindRuntime's runner names the cell.
    See: docs/commentary/headless_testing.md#a-leader-off-the-navmesh"""
    player = int(bridge.call(id=LOOKUP_FORM, args_=[PLAYER_REF])['result'])
    cell = int(bridge.call(id=REF_PARENT_CELL, args_=[0, 0, player])['result'])
    if not cell or not int(bridge.call(id=CELL_IS_INTERIOR, args_=[0, 0, cell])['result']) & 0xFF:
        return 0
    data = bridge.readmem(address=cell + FORM_ID_OFFSET, length=4)['hex'].replace(' ', '')
    return int.from_bytes(bytes.fromhex(data), 'little')


def mw_respond(_bridge: Bridge):
    """The line handler for one MorrowindRuntime run: answers a stalled walk's `onmesh` request.
    See: docs/commentary/headless_testing.md#quest-runs"""
    plugins = tes4_cases.load_order(plugins_txt())
    worlds = {}

    def reply(line: dict):
        """The rescue point for an `onmesh` line, None for every other line."""
        if 'onmesh' not in line:
            return None
        answer = navmesh_rescue.harness_reply(plugins, line, worlds)
        print('onmesh %s -> %s' % (line['onmesh'], answer))
        return answer
    return reply


#: MorrowindRuntime runs MWScript itself; the harness runs console lines and answers stalled walks.
MW_GAME = CaseGame('TES_MW_TEST_', '.mwtest', RUNTIME_LOG, 0.5, mw_respond)


def print_failure(bridge: Bridge, line: dict, names) -> None:
    """Prints and files the game's state for the failed case `line`, with a screenshot.

    See: docs/commentary/headless_testing.md#failure-snapshot
    """
    try:
        for text in fail_snapshot.snapshot(bridge, line, names, open_menus, PROFILE):
            print('  state: %s' % text)
        print('saved %s' % proof_capture.frame(bridge, os.path.join(PROFILE, 'fail_%s.png' % line['case'])))
        print('\n'.join(prior_work.report(' '.join(str(v) for v in line.values() if isinstance(v, str)))))
    except (OSError, ValueError, BridgeError) as error:
        print('  state: snapshot failed: %s' % error)


def tes4_game() -> CaseGame:
    """TESRuntime's runner for converted TES4 plugins: the harness resolves names,
    runs console lines and judges conditions, and reports each case's Papyrus errors.
    See: docs/commentary/headless_testing.md#tes4-quest-cases
    """
    load_order = plugins_txt()
    names = tes4_cases.build_names(load_order)
    lengths = silences.Lengths(silences.export_dirs(load_order))

    def respond(bridge: Bridge):
        """The line handler for one run; reads the Papyrus log from its start."""
        papyrus = tes4_cases.PapyrusLog(os.path.join(MY_GAMES, 'Logs', 'Script', 'Papyrus.0.log'))
        quiet = silences.Silences(lengths)
        on_mesh = mw_respond(bridge)

        def reply(line: dict):
            """A request's answer; None for every other line, printing spoken lines, naming a `console` line's
            records by runtime FormID, and noting a case's Papyrus errors and its silences."""
            if 'onmesh' in line:
                return on_mesh({**line, 'cell': player_interior(bridge)})
            quiet.note(line)
            if 'judge' in line and silences.QUIET.match(line['judge']):
                return quiet.judge(line['judge'])
            if 'judge' in line and tes4_cases.GAME_OVER.match(line['judge']):
                kills = papyrus.game_overs()
                return '%d %d' % (not kills, kills)
            if 'speaker' in line:
                tes4_cases.print_spoken(line, names)
            if 'console' in line:
                line['console'] = tes4_cases.resolved_line(line['console'], names)
            if 'case' in line:
                line['papyrus'] = papyrus.new_errors()
                for error in line['papyrus']:
                    print('  papyrus: %s' % error)
                if not line['ok']:
                    print_failure(bridge, line, names)
            return tes4_cases.answer(bridge, line, names) if 'run' in line or 'judge' in line else None
        return reply

    prepared = os.path.join(PROFILE, 'cases_prepared.tes4test')
    return CaseGame('TES_TEST_', '.tes4test', RUNTIME_LOG, TES4_POLL_SECONDS, respond,
                    lambda cases: tes4_cases.prepare(cases, names, prepared), tes4_cases.GAME_ENCODING)


def mwtest(args) -> int:
    """Runs MWScript cases under MorrowindRuntime (test_runner.cpp)."""
    return run_cases(args, MW_GAME)


#: Why a run of several cases without `--sweep` is refused.
SWEEP_REFUSED = ('refused: this run covers %d cases. Run each case your change reaches on its own (`python -m '
                 'tools.live.case_reach map -f <plugin>` lists them as `--from X --to X`). Pass --sweep only to '
                 'progress a questline or for a regression run the user asked for.')


def run_cases(args, game: CaseGame) -> int:
    """Launches with `game`'s case file, enters the game, reports, stops unless `--keep`; 0 when all pass.

    The runtime runs the cases from its tick once the player is in a cell and
    writes one JSON line per case. With `--checkpoints` the harness saves after
    each passing case.
    See: docs/commentary/headless_testing.md#quest-runs
    """
    results = os.path.join(PROFILE, 'mwtest.jsonl')
    for stale in (results, results + '.ack', results + '.answer'):
        if os.path.exists(stale):
            os.remove(stale)
    cases = join_cases(args.cases, game.ext)
    chosen = cases_from(cases, args.from_case, args.to_case) if args.from_case or args.to_case else cases
    if len(case_names(chosen)) > 1 and not args.sweep:
        sys.exit(SWEEP_REFUSED % len(case_names(chosen)))
    env = {game.prefix + 'CASES': game.prepare(chosen) if game.prepare else chosen,
           game.prefix + 'RESULTS': results}
    flags = {game.prefix + 'STOP_ON_FAIL': args.stop_on_fail, game.prefix + 'CHECKPOINTS': args.checkpoints,
             game.prefix + 'CAPTURES': args.proof or args.shots}
    env.update({name: '1' for name, on in flags.items() if on})
    fingerprint = case_ledger.build_fingerprint(os.path.join(INSTANCE, 'Data'))
    if args.proof:
        env.update(proof_cases.shot_at(args.proof, game.prefix) if args.phase == 'after' else {})
        game = dataclasses.replace(game, respond=proof_cases.capturing(game.respond, args.proof, args.phase,
                                                                       fingerprint))
    elif args.shots:
        os.makedirs(args.shots, exist_ok=True)
        game = dataclasses.replace(game, respond=proof_cases.saving_shots(game.respond, args.shots))
    if args.record and args.sound:
        env[SANDBOX_MUTE] = SANDBOX_QUIET
    shown = (RECORD_SIZE, RECORD_SKYRIM_INI) if args.record else ()
    with recording(args.record):
        try:
            with startup_race.entered(lambda: (launch(env, *shown), debugger_attach(args)), lambda: connect(300)) as bridge, movie_skip.skipping(bridge, running_pid(), not args.movies):
                enter_game(bridge, args, cases)
                lines = wait_results(results, args.timeout, bridge, args.checkpoints, game)
        except BridgeError:
            if running_pid():
                crash_capture.snapshot(running_pid(), tag='nostart_%s' % time.strftime('%m%d_%H%M%S'))
            raise
        finally:
            if not args.keep:
                stop()
    case_ledger.record(args.cases, lines, args.from_case, args.to_case, fingerprint)
    return report(lines, results, game) | debugger_report(args)


def debugger_attach(args) -> None:
    """With `--crash-capture`, cdb on the game, logging faults and `--break` hits.

    See: docs/reference/python_tools.md#crash-capture
    """
    if args.crash_capture:
        crash_capture.attach(str(running_pid()), args.crash_capture, 'run',
                             crash_capture.break_commands(args.break_at))


def debugger_report(args) -> int:
    """Prints the `--break` hit count and any fault's stack; 1 when the game faulted."""
    if not args.crash_capture:
        return 0
    log = os.path.join(args.crash_capture, 'run.txt')
    hits, faulted = crash_capture.run_summary(log)
    faulted = faulted and not startup_race.captured(log)
    print('breakpoint hits: %d; game %s (%s)' % (hits, 'FAULTED' if faulted else 'did not fault', log))
    if faulted:
        crash_capture.report(log, 'MARKER_STACK', 40)
    return int(faulted)


@contextlib.contextmanager
def recording(out_dir: str):
    """With `out_dir`: the game at RECORD_SIZE on the High preset, recorded by OBS on its hidden desktop; Low
    preset again afterwards. Without it: nothing."""
    if not out_dir:
        yield
        return
    write_prefs(INSTANCE, 'High.ini', RECORD_SIZE)
    rec = obs_record.start(DESKTOP, out_dir, *(int(v) for _s, _k, v in RECORD_SIZE))
    try:
        yield
    finally:
        obs_record.stop(rec)
        write_prefs(INSTANCE, 'Low.ini')
        write_skyrim_ini(INSTANCE)


def report(lines: list, results: str, game: CaseGame) -> int:
    """Prints each case and the summary; 0 when the run finished with no failure."""
    for line in lines:
        if 'case' in line:
            print('%s  %s%s' % ('ok  ' if line['ok'] else 'FAIL', line['case'],
                                '' if line['ok'] else '  ' + json.dumps(line)))
    done = lines[-1] if lines and lines[-1].get('done') else None
    if done:
        print('%s passed, %s failed, %s skipped; %d real command(s) no case names'
              % (done['passed'], done['failed'], done['skipped'], len(done.get('uncovered', []))))
    else:
        print('runner did not finish; see %s and the %s log' % (results, game.log))
    passed = bool(done) and not done['failed']
    if not passed:
        keep_failed_log(game.log)
    return 0 if passed else 1


def keep_failed_log(name: str) -> None:
    """Copies the runtime log `name`, and every other runtime's log as failed_<log>, into the profile."""
    kept = os.path.join(PROFILE, 'mwtest_failed.log')
    shutil.copyfile(os.path.join(MY_GAMES, 'SKSE', name), kept)
    print('runtime log kept at %s' % kept)
    for other in glob.glob(os.path.join(MY_GAMES, 'SKSE', '*Runtime.log')):
        if os.path.basename(other) != name:
            shutil.copyfile(other, os.path.join(PROFILE, 'failed_' + os.path.basename(other)))


def launch_hd() -> None:
    """Launches at RECORD_SIZE on the High preset; `stop` puts the Low preset back."""
    write_prefs(INSTANCE, 'High.ini', RECORD_SIZE)
    launch(prefs=RECORD_SIZE, skyrim=RECORD_SKYRIM_INI)


def stop() -> None:
    """Terminates the test instance, never a process outside its folder, and restores the Low preset."""
    write_prefs(INSTANCE, 'Low.ini')
    write_skyrim_ini(INSTANCE)
    pid = running_pid()
    if not pid:
        print('not running')
        return
    print('stopped pid %d' % pid if hidden_launch.terminate(pid, INSTANCE)
          else 'pid %d is not the test instance; left alone' % pid)


def _launched_parsers(sub) -> None:
    """The subcommands that launch the game: smoke, mwtest, questtest and speed."""
    m = sub.add_parser('smoke', help='coc into a cell and check the instance runs unattended')
    w = sub.add_parser('mwtest', help='launch, run MWScript opcode cases in game, stop')
    q = sub.add_parser('questtest', help='launch, run converted TES4 (.tes4test) cases in game, stop')
    p = sub.add_parser('speed', help='measure game seconds per real second under INI and console settings')
    for each in (m, w, q, p):
        each.add_argument('--ini', action='append', default=[],
                          help='File.ini:Section:key=value set in the profile for this run only')
        each.add_argument('--cell', default='QASmoke')
        each.add_argument('--settle', type=float, default=10, help='seconds at the main menu before coc')
    w.add_argument('--cases', default=os.path.join(REPO, 'tes_runtime', 'morrowind', 'testdata', 'ingame'),
                   help='a case file, or a folder whose *.mwtest files run in name order')
    q.add_argument('--cases', required=True,
                   help='a case file, or a folder whose *.tes4test files run in name order')
    for each in (w, q):
        _case_options(each)
    p.add_argument('--console', action='append', default=[], help='console command run after coc')
    p.add_argument('--seconds', type=float, default=10)


def _case_options(parser) -> None:
    """The options every case run takes."""
    parser.add_argument('--timeout', type=float, default=float('inf'),
                        help='seconds after which the run is ended; none by default')
    parser.add_argument('--keep', action='store_true', help='leave the instance running afterwards')
    parser.add_argument('--stop-on-fail', action='store_true', help='end the run at the first failing case')
    parser.add_argument('--new-game', type=int, metavar='BUTTON',
                        help="click New Game and answer TESGameSelect's prompt with this button")
    parser.add_argument('--fast', action='store_true', help='uncapped frames of a fixed 1/60 s (about 27x in QASmoke) and god mode')
    parser.add_argument('--checkpoints', action='store_true', help='save in the sandbox after each passing case')
    parser.add_argument('--from', dest='from_case', help='load the save of the case before this one and resume')
    parser.add_argument('--to', dest='to_case', help='stop after this case (`--from X --to X` runs just X)')
    parser.add_argument('--load', help='start from this sandbox save (e.g. mwtest_chargen_class)')
    parser.add_argument('--sweep', action='store_true',
                        help='allow a run of more than one case: questline progress, or a regression the user asked for')
    parser.add_argument('--proof', metavar='TASK', help='capture `shot`/`clip` steps (and the failure) into TASK')
    parser.add_argument('--phase', choices=('before', 'after'), default='before', help='which half of --proof')
    parser.add_argument('--shots', metavar='DIR', help='without --proof: save each `shot` step as DIR/<name>.png')
    parser.add_argument('--movies', action='store_true', help='play movies whole; by default each is skipped as it starts')
    parser.add_argument('--record', metavar='DIR', help='record the run with OBS at 1440p60, High preset, into DIR')
    parser.add_argument('--sound', action='store_true',
                        help='with --record: the game plays at -40 dB, faintly audible, so the clip has its sound; else muted')
    parser.add_argument('--crash-capture', metavar='DIR',
                        help="attach cdb: a fault's stack and full dump, and --break hits, land in DIR/run.*")
    parser.add_argument('--break', dest='break_at', action='append', default=[], metavar='RVA[|COND[|CMDS]]',
                        help='with --crash-capture: log registers and stack at SkyrimSE+RVA when the cdb '
                             'condition holds, e.g. "0xd976b0|@dl==0xff"')


def parse_args():
    """The command line."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--instance', type=int, default=1,
                        help='which test instance: 1 is the first; N > 1 is "Skyrim Test N", run in parallel')
    parser.add_argument('--token', help="the lease token `checkout` printed; every subcommand but "
                                        "checkout, checkouts and status needs it")
    sub = parser.add_subparsers(dest='cmd', required=True)
    sub.add_parser('checkout', help='lease a free instance; prints its --instance and --token').add_argument(
        '--who', required=True, help='what the lease is for, shown to other sessions')
    sub.add_parser('checkouts', help='list who holds each instance')
    sub.add_parser('checkin', help='stop the instance and release its lease')
    b = sub.add_parser('build', help='link the instance and write its profile')
    b.add_argument('--steam-exe', action='store_true', help="use Steam's exe, not the unpacked one (AE only)")
    b.add_argument('--exe', choices=sorted(exe_builds.BUILDS), help='the build to run from now on: ae (1.6.1170, '
                   'the default), se (1.5.97), vr (1.4.15), or enderal, for this build only; the instance keeps the others')
    b.add_argument('--skse-archive', help="a pre-AE build's SKSE release .7z, extracted on its first build")
    b.add_argument('--esl-archive', action='append', default=[],
                   help="each archive of a pre-AE build's ESL support (se: BEES; vr: SkyrimVRESL and the VR Address "
                   'Library), which loads 1.71-header plugins; extracted on its first build')
    b.add_argument('--plugin', action='append', default=[], help='plugin to link and enable')
    b.add_argument('--mod', action='append', default=[],
                   help='converted output/ folder (or an absolute output folder) to link, plugins enabled, with the runtime DLLs')
    b.add_argument('--skse-plugin', action='append', default=[], metavar='DLL',
                   help='third-party SKSE plugin DLL to link for this build only (the Face Discoloration Fix is always linked)')
    b.add_argument('--menu-style', choices=STYLES, default=None, help="menu look for this build; the config's by default")
    b.add_argument('--menu-icons', choices=ICON_SETS, default=None, help="icon set for this build; the config's by default")
    s = sub.add_parser('shot', help='screenshot the hidden game window')
    s.add_argument('--out', help="PNG path; the instance profile's shot.png by default")
    _launched_parsers(sub)
    c = sub.add_parser('close', help="post the engine's close message to a menu")
    c.add_argument('menu', help='registered menu name, e.g. MessageBoxMenu')
    for name, (told, _act) in runtime_input.ACTIONS.items():
        sub.add_parser(name, help=told).add_argument('target')
    launch_parser = sub.add_parser('launch')
    launch_parser.add_argument('--fast', action='store_true', help='the frame settings of a --fast case run')
    launch_parser.add_argument('--hd', action='store_true',
                               help='High preset at the 1440p recording size, for proof screenshots')
    for name in ('status', 'menus', 'stop'):
        sub.add_parser(name)
    return parser.parse_args()


def main() -> int:
    """Command-line entry point."""
    args = parse_args()
    if args.cmd in ('checkout', 'checkouts'):
        return (instance_lock.checkout(FIRST_INSTANCE, args.who, slot_running) if args.cmd == 'checkout'
                else instance_lock.print_leases(FIRST_INSTANCE) or 0)
    if args.cmd not in instance_lock.OPEN_COMMANDS:
        instance_lock.require(FIRST_INSTANCE, args.instance, args.token)
    exe_builds.settle(instance_folder(args.instance), getattr(args, 'exe', None), args.cmd == 'build')
    use_instance(args.instance)
    if args.cmd == 'checkin':
        stop()
        instance_lock.checkin(FIRST_INSTANCE, args.instance)
        return 0
    extra =(FAST_INI if getattr(args, 'fast', False) else []) + (PAPYRUS_INI if args.cmd == 'questtest' else [])
    with ini_overrides(extra + getattr(args, 'ini', [])):
        return run(args)


def run(args) -> int:
    """Runs the parsed subcommand; its exit code."""
    actions = {'build': lambda: build(args.steam_exe, args.plugin, args.mod, args.skse_plugin,
                                      (args.menu_style, args.menu_icons), args.skse_archive,
                                      args.esl_archive),
               'launch': lambda: launch_hd() if args.hd else launch(),
               'shot': lambda: shot(args.out or os.path.join(PROFILE, 'shot.png')), 'menus': menus, 'stop': stop,
               'close': lambda: close_named(args.menu),
               **{name: lambda: menu_input(args.cmd, args.target) for name in runtime_input.ACTIONS},
               'speed': lambda: speed(args.cell, args.settle, args.console, args.seconds)}
    if args.cmd == 'mwtest':
        return mwtest(args)
    if args.cmd == 'questtest':
        return run_cases(args, tes4_game())
    if args.cmd in ('status', 'smoke'):
        return status() if args.cmd == 'status' else smoke(args.cell, args.settle)
    actions[args.cmd]()
    return 0


if __name__ == '__main__':
    sys.exit(main())
