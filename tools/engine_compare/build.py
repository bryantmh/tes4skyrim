"""Compile the engine hosts: Oblivion's and Skyrim's own condition functions, straight from the decomps.

Nothing of the decomps ships; the programs land in `temp/engine_compare/`.
See: docs/plans/converter_confidence.md#calling

Usage:
  python -m tools.engine_compare.build
"""
import subprocess
import sys
from pathlib import Path

from core.subprocess_flags import POPEN_FLAGS
from native.build import find_vcvars

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
OUT = ROOT / 'temp' / 'engine_compare'

_OBLIVION = ROOT / 'references' / 'tes4decomp' / 'src'
_SKYRIM = ROOT / 'references' / 'skyrim_decomp' / 'reconstruction'

#: host -> (vcvars script, compiler flags, include folders, engine sources, linker flags)
HOSTS = {
    'oblivion': (
        'vcvars32.bat',
        '/std:c++17 /permissive /D_CRT_SECURE_NO_DEPRECATE /DWIN32 /DNDEBUG /D_WINDOWS',
        [_OBLIVION, _OBLIVION / 'Havok/sdk/include/common', _OBLIVION / 'Havok/sdk/include/physics'],
        [_OBLIVION / 'TESShared' / f for f in ('TESCondition.cpp', 'TESConditionItem.cpp')],
        '/FORCE:UNRESOLVED'),
    'skyrim': (
        'vcvars64.bat', '/std:c++20', [_SKYRIM],
        [_SKYRIM / 'skyrim_shared/conditions/TESConditionItem_4a7b10.cpp',
         _SKYRIM / 'skyrim_shared/conditions/TESCondition_4a6fa0.cpp',
         _SKYRIM / 'skyrim_shared/forms/TESParameters_4a8dc0.cpp',
         _SKYRIM / 'unmapped/support/FreeFunction_4a6eb0.cpp'],
        ''),
}


def build(name: str) -> int:
    """Compile one host into OUT/<name>_host.exe; returns the compiler's exit code."""
    script, flags, includes, sources, link = HOSTS[name]
    objects = OUT / name
    objects.mkdir(parents=True, exist_ok=True)
    vcvars = Path(find_vcvars()).with_name(script)
    paths = ' '.join(f'/I"{d}"' for d in includes)
    files = ' '.join(f'"{s}"' for s in [HERE / f'{name}_host.cpp', *sources])
    bat = objects / 'build.bat'
    bat.write_text(
        '@echo off\n'
        r'set "PATH=%ProgramFiles(x86)%\Microsoft Visual Studio\Installer;%PATH%"' '\n'
        f'call "{vcvars}" >nul || exit /b 1\n'
        f'cl /nologo /O2 /EHsc /W0 {flags} /I"{HERE}" {paths} /Fo:"{objects}\\\\" /Fe:"{OUT / name}_host.exe" {files}'
        f' /link /INCREMENTAL:NO {link}\n', encoding='utf-8')
    return subprocess.run([str(bat)], cwd=objects, shell=True, **POPEN_FLAGS).returncode


def host(name: str) -> str:
    """The path of one host, compiled first when it is missing."""
    exe = OUT / f'{name}_host.exe'
    if not exe.exists() and build(name):
        raise RuntimeError(f'the {name} host did not compile; see {OUT / name / "build.bat"}')
    return str(exe)


def main() -> int:
    """Build every host; the exit code counts the failures."""
    return sum(build(name) != 0 for name in HOSTS)


if __name__ == '__main__':
    sys.exit(main())
