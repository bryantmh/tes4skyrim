"""The pack step of a push: what it uploads, what it leaves alone, and what blocks the push.

See: docs/commentary/core_gui.md#pack-releases
"""
import dataclasses
import hashlib
import json
import subprocess

import pytest

from tools.release import publish_release, release_packs

PACK = release_packs.Pack('demo_pack', 'assets/demo', 'pack.py', 'Demo', ('review.py',))


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """A git repo holding one pack's sources and zip, and a GitHub that is a dict of {release: {file: digest}}."""
    monkeypatch.setattr(release_packs, 'REPO_ROOT', tmp_path)
    monkeypatch.setattr(release_packs, 'PACKS', (PACK,))
    for folder in (PACK.source, 'tes4_export', PACK.name):
        (tmp_path / folder).mkdir(parents=True)
    (tmp_path / '.gitignore').write_text('/demo_pack/\n')
    (tmp_path / PACK.source / 'model.py').write_text('one\n')
    PACK.zip.write_bytes(b'pack one')
    real, github = release_packs.run, {}

    def run(*args):
        """git for real; gh against the dict."""
        return fake_gh(github, args) if args[0] == 'gh' else real(*args)

    monkeypatch.setattr(release_packs, 'run', run)
    real('git', 'init', '-q')
    real('git', 'config', 'core.autocrlf', 'true')
    return tmp_path, github


def fake_gh(github: dict, args: tuple) -> str:
    """The three gh calls the step makes."""
    if args[1] == 'api':
        release = args[2].rsplit('/', 1)[1]
        if release not in github:
            raise subprocess.CalledProcessError(1, args, stderr='gh: Not Found (HTTP 404)')
        return json.dumps({'assets': [{'name': n, 'digest': f'sha256:{d}'} for n, d in github[release].items()]})
    release, path = args[3], args[4]
    assert (args[2] == 'create') == (release not in github)
    assert args[2] == 'upload' or {'--prerelease', '--latest=false'} <= set(args)
    with open(path, 'rb') as handle:
        github.setdefault(release, {})[path.replace('\\', '/').rsplit('/', 1)[1]] = hashlib.sha256(handle.read()).hexdigest()
    return ''


def commit() -> str:
    """Commit everything; the commit."""
    release_packs.run('git', 'add', '-A')
    release_packs.run('git', '-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-q', '-m', 'x')
    return release_packs.run('git', 'rev-parse', 'HEAD').strip()


def pack_and_commit() -> str:
    """What the developer does: pin the built pack, then commit."""
    release_packs.record_pack(PACK.name)
    return commit()


def test_a_new_pack_is_uploaded_once(repo):
    """The first push creates the release; the next one finds the same file there."""
    _, github = repo
    sha = pack_and_commit()
    assert release_packs.publish_packs(sha, dry_run=True) == 1 and not github
    assert release_packs.publish_packs(sha) == 1
    assert github == {'demo-pack-1': {'demo_pack.zip': hashlib.sha256(b'pack one').hexdigest()}}
    assert release_packs.publish_packs(sha) == 0


def test_a_changed_pack_takes_the_next_release(repo):
    """The published pack stays for older converters; the new one gets a release of its own."""
    root, github = repo
    release_packs.publish_packs(pack_and_commit())
    (root / PACK.source / 'model.py').write_text('two\n')
    PACK.zip.write_bytes(b'pack two')
    release_packs.publish_packs(pack_and_commit())
    assert [github[r]['demo_pack.zip'] for r in ('demo-pack-1', 'demo-pack-2')] == [
        hashlib.sha256(raw).hexdigest() for raw in (b'pack one', b'pack two')]


def test_an_unpublished_pack_keeps_its_release_name(repo):
    """Packing again before the first push burns no number."""
    pack_and_commit()
    PACK.zip.write_bytes(b'pack two')
    assert release_packs.record_pack(PACK.name)['release'] == 'demo-pack-1'


def test_a_pack_too_big_for_a_release_is_refused(repo, monkeypatch):
    """GitHub takes no file of 2 GiB, so the pack is never pinned."""
    monkeypatch.setattr(release_packs, 'FILE_LIMIT', len(b'pack one'))
    with pytest.raises(RuntimeError, match='2 GiB'):
        release_packs.record_pack(PACK.name)
    assert not (repo[0] / PACK.pin).exists()


def test_a_release_left_empty_by_a_failed_upload_is_filled(repo):
    """The release exists without the zip: upload to it instead of creating it."""
    _, github = repo
    sha = pack_and_commit()
    github['demo-pack-1'] = {}
    assert release_packs.publish_packs(sha) == 1 and 'demo_pack.zip' in github['demo-pack-1']


def test_sources_changed_without_packing_block_the_push(repo):
    """A changed model blocks; a changed README, review tool or uncommitted edit does not."""
    root, github = repo
    pack_and_commit()
    (root / PACK.source / 'README.md').write_text('words')
    (root / PACK.source / 'review.py').write_text('look')
    sha = commit()
    (root / PACK.source / 'model.py').write_text('uncommitted\n')
    assert release_packs.publish_packs(sha, dry_run=True) == 1
    with pytest.raises(RuntimeError, match='changed since its pack was made'):
        release_packs.publish_packs(commit())
    assert not github


def test_a_frozen_pack_stays_as_released_when_its_sources_change(repo, monkeypatch):
    """What changed ships in the patch, whose pin follows the sources; the parts are never uploaded again."""
    root, _github = repo
    monkeypatch.setattr(release_packs, 'PACKS', (dataclasses.replace(PACK, frozen=True),))
    release_packs.publish_packs(pack_and_commit())
    (root / PACK.source / 'model.py').write_text('two\n')
    assert release_packs.publish_packs(commit()) == 0


@pytest.mark.parametrize('zip_bytes', [None, b'another build'])
def test_a_missing_or_different_zip_blocks_the_push(repo, zip_bytes):
    """Only the exact file the commit pins may go up."""
    _, github = repo
    sha = pack_and_commit()
    PACK.zip.unlink()
    if zip_bytes:
        PACK.zip.write_bytes(zip_bytes)
    with pytest.raises(RuntimeError, match='is missing or is not the pack'):
        release_packs.publish_packs(sha)
    assert not github


def test_a_taken_release_name_blocks_the_push(repo):
    """Published packs are never replaced."""
    _, github = repo
    sha = pack_and_commit()
    github['demo-pack-1'] = {'demo_pack.zip': 'f' * 64}
    with pytest.raises(RuntimeError, match='already carries a different'):
        release_packs.publish_packs(sha)


def test_a_commit_from_before_the_packs_publishes_nothing(repo):
    """No pin in the commit, nothing to do."""
    assert release_packs.publish_packs(commit()) == 0


def test_the_release_step_publishes_packs_before_it_builds(monkeypatch):
    """A blocked pack stops the release before anything is built or tagged."""
    def blocked(sha, dry_run):
        """A pack that cannot be published."""
        raise RuntimeError('blocked')

    monkeypatch.setattr(publish_release, 'publish_packs', blocked)
    monkeypatch.setattr(publish_release, 'next_tag', lambda: pytest.fail('went on after a blocked pack'))
    with pytest.raises(RuntimeError, match='blocked'):
        publish_release.release('a' * 40, 'origin')
