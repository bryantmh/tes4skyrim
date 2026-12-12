"""SSE Engine Fixes for the headless test instances.

    python -m tools.live.engine_fixes fetch <folder>

`fetch` downloads the release from the author's GitHub and builds his open-source
preloader into `<folder>`; `install` links both into an instance at `build`.
See: docs/commentary/headless_testing.md#engine-fixes
"""
from __future__ import annotations

import glob
import os
import shutil
import subprocess
import sys
import tempfile

#: The Engine Fixes release the instances run (AE build, for the instances' 1.6.1170).
RELEASE = '7.0.20'
RELEASE_REPO = 'aers/EngineFixesSkyrim64'
PRELOADER_REPO = 'https://github.com/aers/skse64_plugin_preloader'
#: The preloader, a d3dx9_42.dll proxy in the game root; it loads each `<name>_preload.txt`'s DLL before main.
PRELOADER = 'd3dx9_42.dll'
#: Files linked into Data/SKSE/Plugins; the empty marker is what the preloader looks for.
PLUGIN_FILES = ('EngineFixes.dll', 'EngineFixes.toml', 'EngineFixes_SNCT.ini', 'EngineFixes_preload.txt')
SEVEN_ZIP = r'C:\Program Files\7-Zip\7z.exe'
VSWHERE = r'C:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe'


def missing(folder: str) -> list:
    """The Engine Fixes files `folder` lacks."""
    return [n for n in PLUGIN_FILES + (PRELOADER,) if not os.path.exists(os.path.join(folder, n))]


def install(folder: str, instance: str, data: str, link) -> None:
    """Link Engine Fixes and its preloader from `folder` into an instance; exits with the fetch command when absent."""
    if missing(folder):
        raise SystemExit('Engine Fixes is not fetched (%s missing). Run once:\n  python -m tools.live.engine_fixes '
                         'fetch "%s"' % (', '.join(missing(folder)), folder))
    link(os.path.join(folder, PRELOADER), os.path.join(instance, PRELOADER))
    for name in PLUGIN_FILES:
        link(os.path.join(folder, name), os.path.join(data, 'SKSE', 'Plugins', name))


def remove(instance: str, data: str) -> None:
    """Unlink Engine Fixes and its preloader from an instance whose build does not run them."""
    for path in [os.path.join(instance, PRELOADER)] + [os.path.join(data, 'SKSE', 'Plugins', n) for n in PLUGIN_FILES]:
        if os.path.exists(path):
            os.remove(path)


def _run(*cmd, cwd=None) -> None:
    """Run one fetch step, failing loudly."""
    subprocess.run(cmd, cwd=cwd, check=True)


def _msbuild() -> str:
    """The newest installed MSBuild."""
    out = subprocess.run([VSWHERE, '-latest', '-products', '*', '-requires', 'Microsoft.Component.MSBuild',
                          '-find', r'MSBuild\**\Bin\MSBuild.exe'], capture_output=True, text=True, check=True)
    return out.stdout.split('\n')[0].strip()


def fetch(folder: str) -> None:
    """Download the release and build the preloader into `folder` (needs gh, git, 7-Zip and MSBuild)."""
    os.makedirs(folder, exist_ok=True)
    with tempfile.TemporaryDirectory() as work:
        _run('gh', 'release', 'download', RELEASE, '-R', RELEASE_REPO, '-p', '*.7z', '-D', work)
        _run(SEVEN_ZIP, 'x', '-y', glob.glob(os.path.join(work, '*.7z'))[0], '-o' + os.path.join(work, 'ex'))
        for part, name in (('AE', 'EngineFixes.dll'), ('Required', 'EngineFixes.toml'),
                           ('Required', 'EngineFixes_SNCT.ini')):
            found = glob.glob(os.path.join(work, 'ex', '*', part, 'SKSE', 'Plugins', name))
            shutil.copy2(found[0], os.path.join(folder, name))
        src = os.path.join(work, 'preloader')
        _run('git', 'clone', '--depth', '1', PRELOADER_REPO, src)
        _run(_msbuild(), 'skse64_plugin_preloader.sln', '-p:Configuration=Release', '-p:Platform=x64',
             '-p:PlatformToolset=v143', '-p:WindowsTargetPlatformVersion=10.0', '-nologo', '-v:m', cwd=src)
        shutil.copy2(os.path.join(src, 'x64', 'Release', PRELOADER), os.path.join(folder, PRELOADER))
    open(os.path.join(folder, 'EngineFixes_preload.txt'), 'w').close()
    print('Engine Fixes %s fetched into %s' % (RELEASE, folder))


if __name__ == '__main__':
    if len(sys.argv) != 3 or sys.argv[1] != 'fetch':
        raise SystemExit(__doc__)
    fetch(sys.argv[2])
