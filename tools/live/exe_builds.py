"""The builds a test instance can run: AE 1.6.1170 (the default), SE 1.5.97, VR 1.4.15, and Enderal on AE's exe.

Each build names its unpacked exe, the SKSE that loads it, its profile folders and INI names, the window class
captures use, and the extra root files it needs. An instance remembers its build in `_profile/exe_build.txt`, all
but Enderal, which each `build` must ask for (`PER_BUILD`).

See: docs/commentary/headless_testing.md#pre-ae-exes
"""
import dataclasses
import glob
import json
import os
import subprocess

from core.subprocess_flags import POPEN_FLAGS
from output_layout import GAME_SELECT

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEPOT = r'C:\Program Files (x86)\Steam\steamapps\content\app_489830\depot_489833'
STEAMVR = r'C:\Program Files (x86)\Steam\steamapps\common\SteamVR'
SEVEN_ZIP = r'C:\Program Files\7-Zip\7z.exe'
#: The test-only binkw64.dll and steam_api64.dll the pre-AE exes import (game_bridge/old_exe_stubs).
OLD_EXE_STUBS = tuple((name, os.path.join(REPO, 'game_bridge', 'old_exe_stubs', name))
                      for name in ('binkw64.dll', 'steam_api64.dll'))
CHOICE_FILE = os.path.join('_profile', 'exe_build.txt')
#: The vanilla masters and archives besides `Skyrim - *.bsa`; Creation Club content is left out on purpose.
SE_DATA_FILES = ('Skyrim.esm', 'Update.esm', 'Dawnguard.esm', 'HearthFires.esm', 'Dragonborn.esm',
                 '_ResourcePack.esl', '_ResourcePack.bsa', 'MarketplaceTextures.bsa')
#: VR's own masters and the archive with its VR-only meshes (the target-lock questMarker.nif its player loads).
VR_DATA_FILES = SE_DATA_FILES[:5] + ('SkyrimVR.esm', 'Skyrim_VR - Main.bsa')

#: Enderal's masters, its interface mod, and the archives past `Skyrim - *.bsa` that hold its own content.
ENDERAL_MASTER = 'Enderal - Forgotten Stories.esm'
ENDERAL_DATA_FILES = SE_DATA_FILES[:5] + (ENDERAL_MASTER, 'SkyUI_SE.esp', 'SkyUI_SE.bsa')


@dataclasses.dataclass(frozen=True)
class ExeBuild:
    """One runnable build: `exe` is the depot's unpacked exe, linked into the instance as `exe_name`; `skse_dir`
    is the extracted SKSE release inside instance 1's folder; `my_games` the Documents\\My Games folder and
    `skyrim_ini` what the game calls Skyrim.ini; `address_library` the install's Address Library file to link (our
    runtime reads only AE's; on SE, BEES needs its own); `root_extras` (name, source) files linked into the game root;
    `esl_dir` the extracted ESL-support mod (BEES on SE; SkyrimVRESL and the VR Address Library it needs on VR)
    beside instance 1, which loads AE's 1.71-header plugins; `skse_entry` the SKSE export ordinal to call after
    loading it (SKSEVR exports none: its DllMain starts it); `game` the source_paths key of the install whose
    vanilla `data_files` and `archives` the instance links; `plugins` those of `data_files` Plugins.txt must name;
    `default_ini` that install's own Skyrim.ini, else Skyrim SE's; `start_mod` the game selector linked with any mod."""
    key: str
    version: str
    exe: str
    exe_name: str
    skse_dll: str
    skse_dir: str
    my_games: str
    skyrim_ini: str
    window_class: str
    address_library: str = ''
    engine_fixes: bool = False
    root_extras: tuple = ()
    esl_dir: str = ''
    skse_entry: int = 1
    game: str = 'skyrimse'
    data_files: tuple = SE_DATA_FILES
    archives: tuple = ('Skyrim - *.bsa',)
    plugins: tuple = ()
    default_ini: str = ''
    start_mod: str = GAME_SELECT
    #: The folder in `my_games` its INI saves to.
    saves: str = 'Saves'


BUILDS = {
    'ae': ExeBuild('ae', '1.6.1170', os.path.join(DEPOT, 'SkyrimSE.1.6.1170.unpacked.exe'), 'SkyrimSE.exe',
                   'skse64_1_6_1170.dll', '_skse', 'Skyrim Special Edition', 'Skyrim.ini', 'Skyrim Special Edition',
                   os.path.join('SKSE', 'Plugins', 'versionlib-1-6-1170-0.bin'), True),
    'se': ExeBuild('se', '1.5.97', os.path.join(DEPOT, 'SkyrimSE.1.5.97.unpacked.exe'), 'SkyrimSE.exe',
                   'skse64_1_5_97.dll', '_skse_se', 'Skyrim Special Edition', 'Skyrim.ini', 'Skyrim Special Edition',
                   os.path.join('SKSE', 'Plugins', 'version-1-5-97-0.bin'), root_extras=OLD_EXE_STUBS, esl_dir='_bees'),
    'vr': ExeBuild('vr', '1.4.15', os.path.join(DEPOT, 'SkyrimVR.exe.unpacked.exe'), 'SkyrimVR.exe',
                   'sksevr_1_4_15.dll', '_skse_vr', 'Skyrim VR', 'SkyrimVR.ini', 'Skyrim VR',
                   root_extras=OLD_EXE_STUBS + (
                       ('openvr_api.dll', os.path.join(STEAMVR, 'bin', 'win64', 'openvr_api.dll')),),
                   esl_dir='_vresl', skse_entry=None, game='skyrimvr', data_files=VR_DATA_FILES),
}
BUILDS['enderal'] = dataclasses.replace(
    BUILDS['ae'], key='enderal', game='enderal', data_files=ENDERAL_DATA_FILES,
    archives=('Skyrim - *.bsa', 'E - *.bsa', 'L - *.bsa'), plugins=(ENDERAL_MASTER, 'SkyUI_SE.esp'),
    default_ini='Enderal_default.ini', start_mod='EnderalGameSelect', saves='EnderalSaves')
#: Builds a `build` without `--exe` turns back into AE, so the next session on that slot never gets them unasked.
PER_BUILD = frozenset({'enderal'})


def chosen(instance: str) -> ExeBuild:
    """The build `instance` was built for; AE when none was chosen."""
    try:
        with open(os.path.join(instance, CHOICE_FILE), encoding='utf-8') as f:
            return BUILDS[f.read().strip()]
    except (OSError, KeyError):
        return BUILDS['ae']


def choose(instance: str, key: str) -> ExeBuild:
    """Records `key` as `instance`'s build and returns it."""
    path = os.path.join(instance, CHOICE_FILE)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(key)
    return BUILDS[key]


def archives(build: ExeBuild, data: str, plugins) -> list:
    """The archive names to link from the install `data`: the game's own, then each of `plugins`'."""
    stems = [glob.escape(os.path.splitext(plugin)[0]) for plugin in plugins]
    patterns = list(build.archives) + [stem + end for stem in stems for end in ('.bsa', ' - *.bsa')]
    return [os.path.basename(p) for pattern in patterns for p in glob.glob(os.path.join(data, pattern))]


def settle(instance: str, key: str, building: bool) -> None:
    """Records the build a command asks for: `key`, or AE when `building` a PER_BUILD instance without one."""
    if key or (building and chosen(instance).key in PER_BUILD):
        choose(instance, key or 'ae')


def extract_once(archive: str, dest: str, option: str) -> None:
    """Extracts `archive` (.7z or .zip) into `dest` once; without one, exits naming the CLI `option`."""
    if os.path.isdir(dest) and os.listdir(dest):
        return
    if not archive:
        raise SystemExit('nothing extracted at %s yet: pass %s <archive>' % (dest, option))
    os.makedirs(dest, exist_ok=True)
    subprocess.run([SEVEN_ZIP, 'x', '-y', '-o' + dest, archive], check=True, capture_output=True, **POPEN_FLAGS)


def esl_support(first_instance: str, build: ExeBuild, archives=()) -> tuple:
    """(SKSE plugin files, Papyrus scripts) of `build`'s ESL-support mod and the Address Library it needs; empty
    for AE. Each of `archives` is extracted once into its own folder; with none, the earlier ones are used."""
    if not build.esl_dir:
        return [], []
    release = os.path.join(first_instance, build.esl_dir)
    for archive in archives:
        extract_once(archive, os.path.join(release, os.path.splitext(os.path.basename(archive))[0]), '--esl-archive')
    if not glob.glob(os.path.join(release, '*')):
        raise SystemExit('nothing extracted at %s yet: pass --esl-archive <archive> for each file' % release)
    found = glob.glob(os.path.join(release, '**', 'SKSE', 'Plugins', '*'), recursive=True)
    return ([path for path in found if path.lower().endswith(('.dll', '.csv'))],
            glob.glob(os.path.join(release, '**', 'Scripts', '*.pex'), recursive=True))


def vr_env(profile: str) -> dict:
    """OpenVR's runtime and an instance-local config forcing SteamVR's null headset, so VR starts with none.

    `VR_CONFIG_PATH` keeps the player's own SteamVR settings untouched.
    """
    config = os.path.join(profile, 'openvr_config')
    os.makedirs(config, exist_ok=True)
    settings = {'steamvr': {'requireHmd': False, 'forcedDriver': 'null', 'activateMultipleDrivers': True,
                            'enableHomeApp': False, 'showMirrorView': False},
                'driver_null': {'enable': True, 'windowWidth': 640, 'windowHeight': 360,
                                'renderWidth': 640, 'renderHeight': 360, 'displayFrequency': 90.0}}
    with open(os.path.join(config, 'steamvr.vrsettings'), 'w', encoding='utf-8') as f:
        json.dump(settings, f, indent=2)
    logs = os.path.join(profile, 'openvr_logs')
    os.makedirs(logs, exist_ok=True)
    return {'VR_OVERRIDE': STEAMVR, 'VR_CONFIG_PATH': config, 'VR_LOG_PATH': logs}
