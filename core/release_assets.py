"""Files the converter downloads from its GitHub releases: where they are, whether the user allows it, the transfer.

See: docs/commentary/tes5_import_navmesh.md#the-download-path-never-runs-git
"""
import hashlib
import json
import os
import urllib.request
from pathlib import Path

#: Repo the downloads are published from; a constant, so no end-user path runs git.
CACHE_REPO = 'bryantmh/tes4skyrim'
#: Env var: 1/true skips every automatic download for this run.
NO_DOWNLOAD_ENV_VAR = 'TESCONV_NO_CACHE_DOWNLOAD'
#: conversion_config.json key for Settings > Download navmesh cache. Absent reads as ON.
DOWNLOAD_CONFIG_KEY = 'navmeshCacheDownload'
_CHUNK = 1 << 20


def download_allowed(config: dict) -> bool:
    """False when the saved setting or NO_DOWNLOAD_ENV_VAR turns downloads off."""
    opted_out = os.environ.get(NO_DOWNLOAD_ENV_VAR, '').strip().lower() in ('1', 'true')
    return not opted_out and config.get(DOWNLOAD_CONFIG_KEY) is not False


def _print_progress(label: str, done: int, total: int) -> None:
    """One attributable progress line."""
    if total:
        print('    %s: %d%% (%.1f/%.1f MB)' % (label, done * 100 // total, done / _CHUNK, total / _CHUNK), flush=True)
    else:
        print('    %s: %.1f MB' % (label, done / _CHUNK), flush=True)


def _stream(resp, path: str, label: str, quiet: bool) -> None:
    """Copy a response to `path`, reporting about every tenth under `label`."""
    total, done = int(resp.headers.get('Content-Length') or 0), 0
    step = max(1, total // 10) if total else 8 * _CHUNK
    due = step
    with open(path, 'wb') as out:
        while chunk := resp.read(_CHUNK):
            out.write(chunk)
            done += len(chunk)
            if not quiet and done >= due:
                due += step
                _print_progress(label, done, total)


def download(url: str, dest: str, label: str, quiet: bool = False, timeout: int = 60) -> bool:
    """Stream `url` to `dest`, which appears only when complete; False (reason printed) on failure."""
    request = urllib.request.Request(url, headers={'User-Agent': 'tes4skyrim-downloads'})
    part = dest + '.part'
    try:
        with urllib.request.urlopen(request, timeout=timeout) as resp:
            _stream(resp, part, label, quiet)
        os.replace(part, dest)
        return True
    except Exception as exc:
        if not quiet:
            print('    download failed (%s)' % exc)
        if os.path.exists(part):
            os.remove(part)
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
