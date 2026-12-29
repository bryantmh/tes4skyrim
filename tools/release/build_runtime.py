"""Build LegacyRuntime.dll incrementally: only the sources whose text or headers changed, in parallel.

Reads the compile steps, flags and link line from tes_runtime/legacy/build.bat, so that file stays the one list of
sources. Objects go to `--obj` (default temp/runtime_obj/<session folder>), never build.bat's own folder, so two
sessions can build at once. `--compile-only` checks the sources without writing the DLL.

Usage: python -m tools.release.build_runtime [--obj DIR] [--out DLL] [--compile-only]
"""

import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from core.subprocess_flags import POPEN_FLAGS

ROOT = Path(__file__).resolve().parents[2]
LEGACY = ROOT / 'tes_runtime' / 'legacy'
DEFAULT_OBJ = ROOT / 'temp' / 'runtime_obj'


def msvc_environment() -> dict:
    """The environment tes_runtime/common/msvc.bat sets up."""
    script = ROOT / 'tes_runtime' / 'common' / 'msvc.bat'
    out = subprocess.run(f'cmd /c "call "{script}" >nul && set"', capture_output=True, text=True, check=True,
                         **POPEN_FLAGS).stdout
    return dict(line.split('=', 1) for line in out.splitlines() if '=' in line)


def _joined_lines() -> list:
    """build.bat's lines up to its tests, `^` continuations joined and variables put in."""
    text = (LEGACY / 'build.bat').read_text().replace('\r\n', '\n').split('\n:tests')[0]
    lines = re.sub(r'\^\n\s*', ' ', text).splitlines()
    names = {'~dp0': str(LEGACY) + os.sep}
    out = []
    for line in lines:
        line = line.replace('%~dp0', names['~dp0'])
        line = re.sub(r'%(\w+)%', lambda m: names.get(m.group(1), m.group(0)), line)
        found = re.match(r'set (\w+)=(.*)', line)
        if found:
            names[found.group(1)] = found.group(2)
        out.append(line)
    return out


def compile_steps() -> list:
    """`(working folder, flags, sources, object folder name)` for every cl step."""
    steps, folder = [], str(LEGACY)
    for line in _joined_lines():
        if line.startswith('pushd '):
            folder = line[6:].strip().strip('"')
        elif line.startswith('popd'):
            folder = str(LEGACY)
        elif line.startswith('cl '):
            words = re.findall(r'(?:[^\s"]|"[^"]*")+', line[3:])
            words = [w.replace('"', '') for w in words]
            name = next(w for w in words if w.startswith('/Fo:')).rstrip('\\').rsplit('\\', 1)[1]
            flags = [w for w in words if w.startswith('/') and not w.startswith('/Fo:')]
            sources = [str(Path(s).resolve()) for w in words if not w.startswith('/')
                       for s in sorted(glob.glob(os.path.join(folder, w)))]
            steps.append((folder, flags, sources, name))
    return steps


def _stale(obj: Path, deps: Path, flags: list) -> bool:
    """Whether `obj` is missing, older than a file it was made from, or made with other flags."""
    if not obj.exists() or not deps.exists():
        return True
    made = json.loads(deps.read_text(encoding='utf-8'))
    stamp = obj.stat().st_mtime
    return made['flags'] != flags or any(not os.path.exists(f) or os.path.getmtime(f) > stamp for f in made['files'])


def _compile(job: tuple) -> str:
    """Compile one source; its error text, or '' when it compiled."""
    folder, flags, source, obj, deps, env = job
    raw = deps.with_suffix('.raw')
    run = subprocess.run(['cl', *flags, source, f'/Fo:{obj}', '/sourceDependencies', str(raw)], cwd=folder, env=env,
                         capture_output=True, text=True, errors='replace', shell=True, **POPEN_FLAGS)
    if run.returncode:
        obj.unlink(missing_ok=True)
        return run.stdout + run.stderr
    includes = json.loads(raw.read_text(encoding='utf-8-sig'))['Data']['Includes']
    own = [f for f in includes if f.lower().startswith(str(ROOT).lower())]
    deps.write_text(json.dumps({'flags': flags, 'files': [source, *own]}), encoding='utf-8')
    raw.unlink()
    return ''


def _jobs(obj_root: Path, env: dict) -> tuple:
    """(every object, the jobs for the stale ones)."""
    objects, jobs = [], []
    for folder, flags, sources, name in compile_steps():
        (obj_root / name).mkdir(parents=True, exist_ok=True)
        for source in sources:
            obj = obj_root / name / (Path(source).stem + '.obj')
            deps = obj.with_suffix('.json')
            objects.append(obj)
            if _stale(obj, deps, flags):
                jobs.append((folder, flags, source, obj, deps, env))
    return objects, jobs


def _library_line() -> str:
    """build.bat's line of system libraries."""
    lines = (LEGACY / 'build.bat').read_text(encoding='utf-8').splitlines()
    return next(line for line in lines if 'kernel32.lib' in line)


def _link(objects: list, obj_root: Path, out: Path, env: dict) -> int:
    """Link `objects` into `out`, printing what the linker says; its exit code. A failed link leaves `out` as it was."""
    response = obj_root / 'link.rsp'
    libs = _library_line().split()
    made = obj_root / out.name
    options = ['/nologo', '/DLL', f'/OUT:"{made}"', f'/IMPLIB:"{obj_root / "LegacyRuntime.lib"}"',
               f'/MAP:"{obj_root / "LegacyRuntime.map"}"']
    response.write_text('\n'.join([*options, *(f'"{o}"' for o in objects), *libs]))
    run = subprocess.run(f'link @"{response}"', env=env, shell=True, capture_output=True, text=True,
                         errors='replace', **POPEN_FLAGS)
    print(run.stdout + run.stderr, end='')
    if not run.returncode:
        shutil.copyfile(made, out)
    return run.returncode


def main() -> int:
    """Compile what changed, then link."""
    parser = argparse.ArgumentParser(description=__doc__.split('\n', 1)[0])
    parser.add_argument('--obj', type=Path, default=DEFAULT_OBJ)
    parser.add_argument('--out', type=Path, default=ROOT / 'tes_runtime' / 'dist' / 'LegacyRuntime.dll')
    parser.add_argument('--compile-only', action='store_true')
    args = parser.parse_args()
    env = msvc_environment()
    obj_root = args.obj.resolve()
    objects, jobs = _jobs(obj_root, env)
    print(f'{len(jobs)} of {len(objects)} sources to compile', flush=True)
    with ThreadPoolExecutor(max(1, (os.cpu_count() or 2) - 1)) as pool:
        errors = [e for e in pool.map(_compile, jobs) if e]
    for error in errors:
        print(error)
    if errors or args.compile_only:
        return int(bool(errors))
    code = _link(objects, obj_root, args.out.resolve(), env)
    print('link FAILED' if code else f'OK -> {args.out}')
    return code


if __name__ == '__main__':
    sys.exit(main())
