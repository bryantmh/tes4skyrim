"""Files the converter downloads from its GitHub releases: where they are, whether the user allows it, the transfer.

See: docs/commentary/tes5_import_navmesh.md#the-download-path-never-runs-git
"""
import hashlib
import http.client
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

from core import json_files

#: Repo the downloads are published from; a constant, so no end-user path runs git.
CACHE_REPO = 'bryantmh/tes4skyrim'
#: Env var: 1/true skips every automatic download for this run.
NO_DOWNLOAD_ENV_VAR = 'TESCONV_NO_CACHE_DOWNLOAD'
#: conversion_config.json key for Settings > Download navmesh cache. Absent reads as ON.
DOWNLOAD_CONFIG_KEY = 'navmeshCacheDownload'
_CHUNK = 1 << 20
#: A connection that brings fewer than this many bytes in this many seconds is dropped and made again.
STALL_BYTES, STALL_SECONDS = 64 << 10, 30
#: Connections in a row that may bring nothing new, and the seconds waited before each next one, times their count.
TRIES, RETRY_WAIT = 6, 3
#: How long an answer of GitHub's is reused: it allows an address 60 anonymous requests an hour.
KEEP_SECONDS = 3600


def download_allowed(config: dict) -> bool:
    """False when the saved setting or NO_DOWNLOAD_ENV_VAR turns downloads off."""
    opted_out = os.environ.get(NO_DOWNLOAD_ENV_VAR, '').strip().lower() in ('1', 'true')
    return not opted_out and config.get(DOWNLOAD_CONFIG_KEY) is not False


def progress_line(label: str, done: int, total: int) -> str:
    """One attributable progress line; the window reads its `done/total MB`."""
    if total:
        return '    %s: %d%% (%.1f/%.1f MB)' % (label, done * 100 // total, done / _CHUNK, total / _CHUNK)
    return '    %s: %.1f MB' % (label, done / _CHUNK)


def recent_json(url: str, kept, agent: str, timeout: float):
    """`url`'s JSON, asked for at most once in KEEP_SECONDS; the last copy, in the file `kept`, when it cannot be had.

    None when there is neither. See: docs/commentary/core_gui.md#release-list
    """
    kept = Path(kept)
    if kept.is_file() and 0 <= time.time() - kept.stat().st_mtime < KEEP_SECONDS and (saved := json_files.read_object(kept)):
        return saved.get('data')
    request = urllib.request.Request(url, headers={'User-Agent': agent, 'Accept': 'application/vnd.github+json'})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as resp:
            data = json.load(resp)
    except (OSError, ValueError, http.client.HTTPException):
        return json_files.read_object(kept).get('data')
    try:
        kept.parent.mkdir(parents=True, exist_ok=True)
        json_files.write_object(kept, {'data': data})
    except OSError:
        pass
    return data


def _chunks(resp):
    """The response's data as it arrives; TimeoutError when fewer than STALL_BYTES came in STALL_SECONDS."""
    since, came = time.monotonic(), 0
    while chunk := resp.read1(_CHUNK):
        yield chunk
        came += len(chunk)
        if time.monotonic() - since >= STALL_SECONDS:
            if came < STALL_BYTES:
                raise TimeoutError('the connection stalled')
            since, came = time.monotonic(), 0


def _transfer(url: str, part: Path, timeout: float, progress) -> None:
    """Fetch what `part` still lacks of `url` over one connection; ConnectionError when it ends early."""
    have = part.stat().st_size if part.exists() else 0
    headers = {'User-Agent': 'tes4skyrim-downloads', **({'Range': f'bytes={have}-'} if have else {})}
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout) as resp:
        have = have if resp.status == 206 else 0
        length = int(resp.headers.get('Content-Length') or 0)
        total = have + length if length else 0
        with open(part, 'ab' if have else 'wb') as out:
            for chunk in _chunks(resp):
                out.write(chunk)
                have += len(chunk)
                progress(have, total)
    if total and have != total:
        raise ConnectionError(f'it stopped at {have:,} of {total:,} bytes')


def _refused(exc) -> bool:
    """Whether the server answered that it will not serve the file, so asking again is no use."""
    return isinstance(exc, urllib.error.HTTPError) and 400 <= exc.code < 500 and exc.code not in (408, 416, 429)


def fetch(url: str, dest, progress, log=print, timeout: float = 30) -> None:
    """Download `url` to `dest`, which appears only when complete, reconnecting and resuming when it stalls or drops.

    `progress(done, total)` runs as data arrives (total 0: unknown). Raises after `TRIES` connections in a row that
    brought nothing new, or at once when the server refuses or the disk cannot take the file.
    See: docs/commentary/core_gui.md#downloads
    """
    part, failed, best = Path(f'{dest}.part'), 0, 0
    part.unlink(missing_ok=True)
    try:
        while True:
            try:
                _transfer(url, part, timeout, progress)
                break
            except (urllib.error.URLError, http.client.HTTPException, ConnectionError, TimeoutError) as exc:
                have = part.stat().st_size if part.exists() else 0
                failed, best = (1, have) if have > best + STALL_BYTES else (failed + 1, best)
                if _refused(exc) or failed >= TRIES:
                    raise
                log(f'    The download was interrupted ({exc}); connecting again')
                time.sleep(RETRY_WAIT * failed)
        os.replace(part, dest)
    finally:
        part.unlink(missing_ok=True)


def download(url: str, dest: str, label: str, quiet: bool = False) -> bool:
    """`fetch` `url` to `dest`, printing about every twentieth under `label`; False (reason printed) on failure."""
    say = (lambda _line: None) if quiet else (lambda line: print(line, flush=True))
    shown = [-1]

    def progress(done: int, total: int) -> None:
        """Print each new twentieth, or each 8 MB of a file of unknown size."""
        mark = done * 20 // total if total else done // (8 * _CHUNK)
        if not quiet and mark > shown[0]:
            shown[0] = mark
            print(progress_line(label, done, total), flush=True)

    try:
        fetch(url, dest, progress, say)
        return True
    except Exception as exc:
        say('    download failed (%s)' % exc)
        return False


def read_pin(pin_file) -> dict:
    """The pin `pin_file` holds: a pack's `sha256`, and the `release` carrying it or the `url` it has elsewhere."""
    with open(pin_file, encoding='utf-8') as handle:
        return json.load(handle)


def file_sha256(path) -> str:
    """The SHA-256 of the file `path`, read in pieces."""
    with open(path, 'rb') as handle:
        return hashlib.file_digest(handle, 'sha256').hexdigest()


def has_pack(pin_file, path) -> bool:
    """Whether `path` is the pack `pin_file` names, by SHA-256."""
    path = Path(path)
    return path.is_file() and file_sha256(path) == read_pin(pin_file)['sha256']


def pinned_pack(pin_file, path, label: str, allowed: bool = True):
    """`path` once it is the pack `pin_file` names, downloaded when absent and `allowed`; None (reason printed) if not."""
    path = Path(path)
    if has_pack(pin_file, path):
        return path
    pin = read_pin(pin_file)
    url = pin.get('url') or f'https://github.com/{CACHE_REPO}/releases/download/{pin["release"]}/{path.name}'
    if not allowed:
        print(f'  {label}: downloads are off. Put {url} in {path.parent}.')
        return None
    path.parent.mkdir(parents=True, exist_ok=True)
    fetched = path.with_suffix('.new')
    print(f'  {label}: downloading {url}')
    if not download(url, str(fetched), label):
        print(f'  {label}: {url} could not be downloaded. Convert again to retry, or put the file in {path.parent}.')
        return None
    if has_pack(pin_file, fetched):
        return fetched.replace(path)
    fetched.unlink()
    print(f'  {label}: {url} is not the file this version expects (its SHA-256 differs), so it was not used. '
          f'Put the right one in {path.parent}.')
    return None
