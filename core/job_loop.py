"""A patched tool exe that keeps one process across jobs (LipGenerator, the MOPP bridge, xWMAEncode).

The patched exe reads jobs from stdin as frames (u32 length, then the frame) and writes one
line per job: ``@0`` when it succeeded, ``@1`` when it failed. Any other output is ignored.

See: docs/commentary/asset_convert_audio.md#lipgenerator-job-loop
"""
import errno
import hashlib
import os
import queue
import struct
import subprocess
import threading
import uuid
from pathlib import Path

from core.subprocess_flags import POPEN_FLAGS, windows_cmd

#: Lines a patched exe writes after each job: success, failure.
DONE = (b'@0', b'@1')


def patched_bytes(exe_bytes: bytes, runs) -> bytes:
    """`exe_bytes` with each (file offset, hex bytes) run of `runs` written over it."""
    out = bytearray(exe_bytes)
    for offset, data in runs:
        patch = bytes.fromhex(data)
        out[offset:offset + len(patch)] = patch
    return bytes(out)


def patched_copy(src, sha1: str, runs, dest_dir, stem: str) -> 'Path | None':
    """`src` with `runs` written over it, kept as `dest_dir/<stem>_<hash>.exe`; None when `src` is not build `sha1`.

    Raises OSError when the copy cannot be written.
    """
    exe_bytes = Path(src).read_bytes()
    if hashlib.sha1(exe_bytes).hexdigest() != sha1:
        return None
    data = patched_bytes(exe_bytes, runs)
    dest = Path(dest_dir) / ('%s_%s.exe' % (stem, hashlib.sha1(data).hexdigest()[:12]))
    if dest.is_file() and dest.read_bytes() == data:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name('%s_%s.tmp' % (dest.stem, uuid.uuid4().hex))
    tmp.write_bytes(data)
    try:
        os.replace(tmp, dest)
    except OSError:
        tmp.unlink()
        if not (dest.is_file() and dest.read_bytes() == data):
            raise
    return dest


class StockExe:
    """The unpatched exe that workers share once their patched copy cannot run. Each warning prints once.

    See: docs/commentary/asset_convert_audio.md#blocked-voice-tools
    """

    def __init__(self, exe, slower: str, lost: str):
        """`slower` says what using `exe` costs, `lost` what happens to the lines when it cannot run either."""
        self.exe = str(exe)
        self.lock = threading.Lock()
        self._slower = slower
        self._lost = lost
        self._warned = set()
        self._warn_lock = threading.Lock()

    def take_over(self, error: OSError) -> None:
        """Warn that a patched copy could not run, so this exe does its work."""
        self._warn('copy', f'the faster copy of {Path(self.exe).name} could not run ({error}). Antivirus software may '
                           f'have blocked it. Using the original instead: {self._slower}.')

    def failed(self, error: OSError) -> None:
        """Warn that this exe could not run either."""
        self._warn('stock', f'{self.exe} could not run ({error}): {self._lost}. If antivirus software blocked it, '
                            'restore and exclude it, then run this step again.')

    def _warn(self, kind: str, text: str) -> None:
        """Print `text` unless a warning of its `kind` was printed."""
        with self._warn_lock:
            if kind in self._warned:
                return
            self._warned.add(kind)
        print(f'  WARNING: {text}', flush=True)


def _read_done(stdout, done: queue.Queue) -> None:
    """Put each job-done line of `stdout` on `done`, then None at end of stream."""
    for line in stdout:
        if line.strip() in DONE:
            done.put(line.strip())
    done.put(None)


class JobLoop:
    """One live process of a patched exe, used by one thread at a time."""

    def __init__(self, exe, timeout: float):
        """Loop over `exe`; a job not done within `timeout` seconds kills the process."""
        self.exe = str(exe)
        self.timeout = timeout
        self._proc = None
        self._done = None

    @property
    def pid(self) -> 'int | None':
        """The live process's id, or None."""
        return self._proc.pid if self._proc is not None else None

    def run(self, frame: 'bytes | None', start_argv: 'list | None' = None) -> bool:
        """Run one job; True when the exe reports success.

        `frame` goes to the live process. Without one (or when `frame` is None) a new process
        starts: with `start_argv`, which then carries the job itself, or bare, and is sent `frame`.
        Raises OSError when the exe cannot be started or was deleted during the job: neither says anything
        about the job.
        """
        sent = frame is not None and self._proc is not None and self._proc.poll() is None and self._send(frame)
        if not sent:
            self.close()
            self._start(start_argv or [self.exe])
        try:
            if not sent and start_argv is None and not self._send(frame):
                raise OSError('job loop closed its input')
            done = self._done.get(timeout=self.timeout)
        except (queue.Empty, OSError):
            done = None
        if done is None:
            self.close(kill=True)
            if not os.path.isfile(self.exe):
                raise FileNotFoundError(errno.ENOENT, 'deleted while it ran', self.exe)
        return done == DONE[0]

    def _send(self, frame: bytes) -> bool:
        """Write one length-prefixed frame to the live process; False when its input is closed."""
        try:
            self._proc.stdin.write(struct.pack('<I', len(frame)) + frame)
            self._proc.stdin.flush()
        except OSError:
            return False
        return True

    def _start(self, argv: list) -> None:
        """Launch the exe in its own folder, with a thread collecting job-done lines."""
        self._proc = subprocess.Popen(windows_cmd(argv), cwd=str(Path(self.exe).parent), stdin=subprocess.PIPE,
                                      stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, **POPEN_FLAGS)
        self._done = queue.Queue()
        threading.Thread(target=_read_done, args=(self._proc.stdout, self._done), daemon=True).start()

    def close(self, kill: bool = False) -> None:
        """End the live process: end of input lets it shut down cleanly, `kill` (or a stall) ends it at once."""
        proc, self._proc = self._proc, None
        if proc is None:
            return
        try:
            if not kill:
                proc.stdin.close()
                proc.wait(self.timeout)
        except (OSError, subprocess.TimeoutExpired):
            kill = True
        if kill:
            proc.kill()
            proc.wait()
