#!/usr/bin/env python
"""Publish the asset packs a commit pins (Redguard's visual overhaul, guard voices and voice treble), each on a GitHub release of its own.

    python tools/release/release_packs.py --sha HEAD --dry-run   # what a push of this commit would upload
    python tools/release/release_packs.py --sha HEAD             # upload it by hand

`publish_release.py` runs it on every push to master, before the TESRACT build, so no release ships asking for a pack
that is not there. A pack that cannot be published blocks the push. `record_pack` writes a pin; each pack's build
script calls it. See: docs/commentary/core_gui.md#pack-releases
"""
import argparse
import hashlib
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from core.release_assets import CACHE_REPO, file_sha256
from core.subprocess_flags import POPEN_FLAGS
from output_layout import REPO_ROOT
from tes4_export.redguard_pack import PARTS, PATCH

#: The size every release file must stay under (GitHub).
FILE_LIMIT = 2 << 30


@dataclass(frozen=True)
class Pack:
    """One pack: its name (of the pin, the zip and, by default, its folder), its sources, build script and title."""

    name: str
    source: str
    script: str
    title: str
    #: Files in `source` that never change what the pack holds.
    beside: tuple = ()
    #: The zip's folder, for packs that share one.
    folder: str = ''
    #: Released for good: what its sources change later ships in a patch, whose pin follows them instead.
    frozen: bool = False

    @property
    def pin(self) -> str:
        """The pin's path in the repo."""
        return f'tes4_export/{self.name}.json'

    @property
    def zip(self) -> Path:
        """The built pack on this machine."""
        return REPO_ROOT / (self.folder or self.name) / f'{self.name}.zip'


#: The overhaul's tools, which never change a model.
OVERHAUL_BESIDE = ('pack.py', 'review.py', 'review_blender.py')
PACKS = (
    *(Pack(part, 'assets/redguard/visual_overhaul', 'pack.py', f'Redguard visual overhaul, part {part[-1].upper()},',
           OVERHAUL_BESIDE, 'redguard_overhaul', frozen=True) for part in PARTS),
    Pack(PATCH, 'assets/redguard/visual_overhaul', 'pack.py', 'Redguard visual overhaul, patch', OVERHAUL_BESIDE, 'redguard_overhaul'),
    Pack('redguard_voices', 'assets/redguard/guard_voices', 'build.py', 'Redguard guard voices'),
    Pack('redguard_her_voices', 'assets/redguard/her_voices', 'build.py', 'Redguard lines said to a woman'),
    Pack('redguard_treble', 'assets/redguard/voice_treble', 'build.py', 'Redguard voice treble'),
)


def run(*args: str) -> str:
    """Stdout of a command run in the repo; raises CalledProcessError on failure."""
    return subprocess.run(args, cwd=REPO_ROOT, check=True, capture_output=True, encoding='utf-8', errors='replace',
                          **POPEN_FLAGS).stdout


def fingerprint(pack: Pack, blobs: dict) -> str:
    """One hash of the pack's sources, from {repo path: git blob id}; documentation and `beside` are left out."""
    kept = [f'{path} {blob}' for path, blob in sorted(blobs.items())
            if not path.endswith('.md') and path.removeprefix(pack.source + '/') not in pack.beside]
    return hashlib.sha256('\n'.join(kept).encode()).hexdigest()


def committed_source(pack: Pack, sha: str) -> str:
    """The fingerprint of the pack's sources in commit `sha`."""
    rows = (line.split('\t', 1) for line in run('git', 'ls-tree', '-r', '-z', sha, '--', pack.source).split('\0') if line)
    return fingerprint(pack, {path: meta.split()[2] for meta, path in rows})


def working_source(pack: Pack) -> str:
    """The fingerprint the working tree's sources will have once committed."""
    listed = run('git', 'ls-files', '-z', '-co', '--exclude-standard', '--', pack.source).split('\0')
    paths = sorted({path for path in listed if path and (REPO_ROOT / path).is_file()})
    return fingerprint(pack, dict(zip(paths, run('git', 'hash-object', '--', *paths).split())))


def released_digest(pack: Pack, release: str):
    """The SHA-256 of the pack's zip on GitHub release `release`; "" when it has none, None when there is no release."""
    try:
        found = json.loads(run('gh', 'api', f'repos/{CACHE_REPO}/releases/tags/{release}'))
    except subprocess.CalledProcessError as exc:
        if 'HTTP 404' in exc.stderr:
            return None
        raise
    digests = [asset['digest'] or 'unknown' for asset in found['assets'] if asset['name'] == pack.zip.name]
    return digests[0].removeprefix('sha256:') if digests else ''


def free_release(pack: Pack, release: str, digest: str) -> str:
    """`release`, or the first later number that does not already carry a different pack."""
    while released_digest(pack, release) not in (None, '', digest):
        stem, number = re.fullmatch(r'(.*?)(\d+)', release).groups()
        release = f'{stem}{int(number) + 1}'
    return release


def record_pack(name: str) -> dict:
    """Pin the pack `name` as built on this machine, under a release name still free for it; the pin."""
    pack = next(p for p in PACKS if p.name == name)
    size = pack.zip.stat().st_size
    if size >= FILE_LIMIT:
        raise RuntimeError(f'{pack.zip} is {size / 2 ** 30:.2f} GiB; GitHub takes no release file of 2 GiB or more.')
    path, digest = REPO_ROOT / pack.pin, file_sha256(pack.zip)
    before = json.loads(path.read_text('utf-8')) if path.exists() else {}
    release = free_release(pack, before.get('release', f'{name.replace("_", "-")}-1'), digest)
    pin = {'release': release, 'sha256': digest, 'bytes': size, 'source': working_source(pack)}
    path.write_text(json.dumps(pin, indent=1) + '\n', 'utf-8')
    print(f'{pack.zip}: {pin["bytes"] / 1e6:.1f} MB, release {release}, sha256 {digest}')
    return pin


def committed_pin(pack: Pack, sha: str):
    """The pack's pin in commit `sha`, or None when that commit has none."""
    if not run('git', 'ls-tree', '--name-only', sha, '--', pack.pin).strip():
        return None
    return json.loads(run('git', 'show', f'{sha}:{pack.pin}'))


def owed(pack: Pack, pin: dict, sha: str):
    """Whether the pack still has to be uploaded, and to a release that exists; RuntimeError when it cannot be."""
    again = f'run python {pack.source}/{pack.script} and commit {pack.pin}'
    if not pack.frozen and pin.get('source') != committed_source(pack, sha):
        raise RuntimeError(f'{pack.source} changed since its pack was made. Build what changed, then {again}.')
    there = released_digest(pack, pin['release'])
    if there == pin['sha256']:
        return False, True
    if there:
        raise RuntimeError(f'release {pin["release"]} already carries a different {pack.zip.name}, which older '
                           f'converters still download. To get a new release name, {again}.')
    if not pack.zip.is_file() or file_sha256(pack.zip) != pin['sha256']:
        raise RuntimeError(f'{pack.zip} is missing or is not the pack {pack.pin} names. To pin the one you have, {again}.')
    return True, there is not None


def upload(pack: Pack, release: str, exists: bool) -> None:
    """Put the zip on `release`, made first as a pre-release: never "Latest", never announced."""
    repo = ('--repo', CACHE_REPO)
    if exists:
        run('gh', 'release', 'upload', release, str(pack.zip), *repo)
        return
    run('gh', 'release', 'create', release, str(pack.zip), *repo, '--prerelease', '--latest=false',
        '--title', f'{pack.title} {release.rsplit("-", 1)[1]} (not the converter)',
        '--notes', 'Downloaded by TESRACT when it converts Redguard. There is nothing to install from here by hand.')


def publish_packs(sha: str, dry_run: bool = False) -> int:
    """Upload each pack commit `sha` pins that its release lacks, once every pack has passed; how many were owed."""
    pins = [(pack, pin) for pack in PACKS if (pin := committed_pin(pack, sha))]
    todo = [(pack, pin['release'], exists) for pack, pin in pins
            for needed, exists in [owed(pack, pin, sha)] if needed]
    for pack, release, exists in todo:
        print(f'packs: {"would upload" if dry_run else "uploading"} {pack.zip.name} to {release}', flush=True)
        if not dry_run:
            upload(pack, release, exists)
    if not todo:
        print(f'packs: {len(pins)} pinned, all released', flush=True)
    return len(todo)


def main() -> int:
    """CLI: publish the packs of --sha, or say what would be with --dry-run."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--sha', required=True, help='the commit whose pins to publish')
    ap.add_argument('--dry-run', action='store_true', help='only check, and print what would be uploaded')
    args = ap.parse_args()
    try:
        publish_packs(run('git', 'rev-parse', args.sha).strip(), args.dry_run)
    except (subprocess.CalledProcessError, RuntimeError, OSError) as exc:
        print(f'packs: {getattr(exc, "stderr", None) or exc}')
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
