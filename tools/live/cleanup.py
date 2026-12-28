"""Delete what test runs and sessions leave behind; `.claude/hooks/cleanup.py` runs it as a session stops.

Usage: python -m tools.live.cleanup [--dry-run]

- the test instances' saves, all but the newest checkpoint of each current case;
- in temp/: crash dumps after two hours, and the oldest files of each kind past its size limit (LIMITS), so
  temp/ cannot fill the drive; with little space left, all bulk not from the last two hours;
- old folders our tools left in the system temp folder;
- copies of another drive's game files that no instance links.

See: docs/commentary/headless_testing.md#cleanup
"""
import argparse
import glob
import os
import re
import shutil
import tempfile
import time

from tools.live import test_instance

HOUR = 3600
DAY = 24 * HOUR
TEMP = os.path.join(test_instance.REPO, 'temp')
#: How long a save, and a crash dump, stays whatever it is: a run may still be using it.
RECENT = 2 * HOUR
#: Most bytes each kind of temp/ file may take; past it the oldest go first (never one from the last RECENT).
LIMITS = {'proof': 30e9, 'bulk': 25e9, 'picture': 5e9, 'note': 5e9}
#: With less than this free on the drive, bulk keeps only what is RECENT.
LOW_DISK = 50e9
PICTURES = ('.png', '.gif', '.jpg', '.jpeg', '.bmp', '.webp')
#: Copies of game files, arrays, build products and logs: what fills temp/, all of it made again by a rerun.
BULK = ('.esm', '.esp', '.esl', '.bsa', '.ba2', '.nif', '.bto', '.btr', '.tri', '.hkx', '.dds', '.tga', '.rgba', '.exr', '.obj',
        '.wav', '.xwm', '.fuz', '.lip', '.mp3', '.mp4', '.mkv', '.psc', '.pex', '.swf', '.ess', '.skse', '.npz', '.npy', '.pkl',
        '.pack', '.bin', '.dll', '.exe', '.pyd', '.pdb', '.lib', '.map', '.zip', '.7z', '.bak', '.out', '.log')
#: Any other file this large is bulk too.
BULK_SIZE = 5_000_000
#: Children of temp/ that other sessions read: the session records and the full runs' results.
KEPT = ('__init__.py', 'full_run', 'session_state')
#: Case files of every game.
CASE_FILES = os.path.join(test_instance.REPO, 'tes_runtime', '*', 'testdata', '**', '*.*test')
#: What our tools name their folders and files in the system temp folder (Python's own `tmp` names included).
OURS = re.compile(r'(?:(?:tmp|redguard_treble_|redguard_movie_|voice_|lipgen_pool_|music_|music_src_|hkx_|moved_twin_'
                  r'|tesconv_[a-z]+_|source_view_|hybrid_split_|face_src_|tes4hair_|tes4helmfit_|assembled_armor_'
                  r'|nifperf_|ckcompile_|fidelity_|animcache_|animcache_names_|hkxdiff_|banner_)[a-z0-9_]{8}'
                  r'|pool_init_[a-z0-9_]{8}\.pkl|tes_source_views_\d+\.pkl(?:\.tmp)?)')


class Sweep:
    """One cleanup: what it deleted, or would with `dry`."""

    def __init__(self, dry: bool = False):
        """Start with nothing deleted."""
        self.dry, self.files, self.size, self.now = dry, 0, 0, time.time()

    def delete(self, path: str, size: int) -> None:
        """Delete one file; one in use or already gone is left alone."""
        try:
            if not self.dry:
                os.remove(path)
        except OSError:
            return
        self.files += 1
        self.size += size

    def prune(self, folder: str) -> None:
        """Remove `folder` when it is empty."""
        try:
            if not self.dry:
                os.rmdir(folder)
        except OSError:
            pass


def written(stat: os.stat_result) -> float:
    """When a file came to be as it is here: a copy keeps the older date of its source."""
    return max(stat.st_mtime, stat.st_birthtime)


def tree(folder: str) -> tuple:
    """(files as (path, stat), folders deepest last) under `folder`; a link or junction is never entered."""
    files, folders, stack = [], [], [folder]
    while stack:
        folders.append(stack.pop())
        try:
            entries = list(os.scandir(folders[-1]))
        except OSError:
            continue
        for entry in entries:
            if entry.is_symlink() or entry.is_junction():
                continue
            if entry.is_dir(follow_symlinks=False):
                stack.append(entry.path)
            else:
                files.append((entry.path, entry.stat(follow_symlinks=False)))
    return files, folders


def checkpoints() -> set:
    """The save name, lower case, of every current case's checkpoint."""
    return {test_instance.checkpoint_name(name).lower()
            for path in glob.glob(CASE_FILES, recursive=True) for name in test_instance.case_names(path)}


def sweep_saves(sweep: Sweep, folder: str, wanted: set) -> None:
    """Delete the saves in `folder` but the `wanted` checkpoints and the recent ones."""
    for path, stat in tree(folder)[0]:
        name, ext = os.path.splitext(os.path.basename(path).lower())
        if not (name in wanted and ext in ('.ess', '.skse')) and sweep.now - written(stat) > RECENT:
            sweep.delete(path, stat.st_size)


def kind(path: str, size: int) -> str:
    """Which of LIMITS the file `path` of temp/ counts toward."""
    name = path.lower()
    if 'proof' in os.path.relpath(name, TEMP.lower()).split(os.sep)[:-1]:
        return 'proof'
    if name.endswith(PICTURES):
        return 'picture'
    return 'bulk' if name.endswith(BULK) or size > BULK_SIZE else 'note'


def over_limit(files: list, limit: float) -> list:
    """The (path, stat) of `files` that do not fit in `limit` bytes, counted from the newest."""
    total, over = 0, []
    for path, stat in sorted(files, key=lambda f: written(f[1]), reverse=True):
        total += stat.st_size
        if total > limit:
            over.append((path, stat))
    return over


def sweep_temp(sweep: Sweep) -> None:
    """Delete old crash dumps and what is over LIMITS in temp/, then the folders that leaves empty."""
    kinds, folders = {name: [] for name in LIMITS}, []
    for entry in os.scandir(TEMP):
        if entry.name.startswith(KEPT) or entry.is_symlink() or entry.is_junction():
            continue
        files, inside = tree(entry.path) if entry.is_dir() else ([(entry.path, entry.stat())], [])
        folders += inside
        for path, stat in files:
            kinds[kind(path, stat.st_size)].append((path, stat))
    low = shutil.disk_usage(TEMP).free < LOW_DISK
    doomed = [f for files in kinds.values() for f in files if f[0].lower().endswith('.dmp')]
    for name, files in kinds.items():
        doomed += over_limit([f for f in files if not f[0].lower().endswith('.dmp')],
                             0 if low and name == 'bulk' else LIMITS[name])
    for path, stat in doomed:
        if sweep.now - written(stat) > RECENT:
            sweep.delete(path, stat.st_size)
    for folder in reversed(folders):
        if sweep.now - os.stat(folder).st_birthtime > DAY:
            sweep.prune(folder)


def sweep_system_temp(sweep: Sweep, root: str) -> None:
    """Delete what our tools left in the system temp folder `root` and last wrote over a day ago."""
    for entry in os.scandir(root):
        if not OURS.fullmatch(entry.name) or entry.is_symlink() or entry.is_junction():
            continue
        files, folders = tree(entry.path) if entry.is_dir() else ([(entry.path, entry.stat())], [])
        if all(sweep.now - written(stat) > DAY for _path, stat in files):
            for path, stat in files:
                sweep.delete(path, stat.st_size)
            for folder in reversed(folders):
                if sweep.now - os.stat(folder).st_birthtime > DAY:
                    sweep.prune(folder)


def sweep_other_drive(sweep: Sweep, folder: str) -> None:
    """Delete the copies of another drive's files in `folder` that no instance has a hard link to."""
    for path, _stat in tree(folder)[0]:
        stat = os.stat(path)
        if stat.st_nlink == 1 and sweep.now - written(stat) > RECENT:
            sweep.delete(path, stat.st_size)


def run(dry: bool = False) -> list:
    """Clean everything; a line per kind that had something to delete."""
    lines, wanted = [], checkpoints()
    profiles = glob.glob(test_instance.FIRST_INSTANCE + '*/_profile/Documents/My Games/*/*Saves')
    jobs = [('test saves', sweep_saves, (folder, wanted)) for folder in profiles
            if wanted and not os.path.isjunction(folder)]
    jobs += [('temp/', sweep_temp, ()), ('system temp', sweep_system_temp, (tempfile.gettempdir(),)),
             ('unused game copies', sweep_other_drive, (test_instance.OTHER_DRIVE,))]
    for label, job, args in jobs:
        sweep = Sweep(dry)
        job(sweep, *args)
        if sweep.files:
            lines.append('%s: %d files, %.1f GB' % (label, sweep.files, sweep.size / 1e9))
    return lines


def main() -> int:
    """Clean, or with --dry-run list what would go."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--dry-run', action='store_true', help='delete nothing; say what would go')
    args = parser.parse_args()
    print('\n'.join(run(args.dry_run)) or 'nothing to clean')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
