"""LipGenerator.exe (SSE Creation Kit) workers: per-worker exe copies and the processes that run them.

See: docs/commentary/asset_convert_audio.md#lipgenerator-fonix-mutex
"""
import hashlib
import os
import shutil
import subprocess
from pathlib import Path

from core.job_loop import JobLoop, StockExe, patched_bytes
from core.subprocess_flags import POPEN_FLAGS, windows_cmd

#: Renamed per worker. See: docs/commentary/asset_convert_audio.md#lipgenerator-fonix-mutex
FONIX_MUTEX_NAME = b'FonixMemoryMutex'
#: Seconds one LipGenerator run may take. See: docs/commentary/asset_convert_audio.md#lipgenerator-timeout
LIP_TIMEOUT = 15
#: SHA-1 of the LipGenerator.exe build LOOP_PATCH is written for.
LOOP_BUILD_SHA1 = 'bd47496c2d2c763ac73951077bdef3218b40729d'
#: (file offset, bytes) runs of the job loop patch. See: docs/commentary/asset_convert_audio.md#lipgenerator-job-loop
LOOP_PATCH = (
    (0x186, '00'),
    (0x228, '00a2'),
    (0x278, '00a0'),
    (0x2320, 'c70530504c000a40300a89f8000532504c006a006834504c006a046830504c006af5ff151cc1480050ff1520c148'
             '006a046838504c00e80582080085c07451a138504c003db00f00007745506840504c00e8ea81080085c07436ba40'
             '504c00b9b8434a00e877200000bf40504c0031c083c9fff2ae89fab9d4434a00e85f200000e801820800bf010000'
             '00e9cb000000803d10ff4b0001e96b010000'),
    (0x242e, '9090909090'),
    (0x2520, 'e9fbfdffff9090'),
    (0x3748e, '01'),
    (0x8a560, '53568b5c240c8b74241085f6742b6a006834504c0056536af6ff151cc1480050ff15c0c0480085c07416a134504c'
              '0085c0740d01c329c6ebd1b801000000eb0231c05e5bc20800e83de2fdffc7401401000000c3'),
)
#: Largest stdin job frame (wav path and text, each NUL-terminated) the patched exe's buffer holds.
FRAME_MAX = 0xfb0
#: Encoding of the exe's char strings: the ANSI code page its CRT decodes argv with.
_ANSI = 'mbcs' if os.name == 'nt' else 'cp1252'


def build_lipgen_pool(lipgenerator: str, pool_dir, count: int) -> 'list[LipWorker]':
    """`count` LipWorkers on mutex-renamed copies of `lipgenerator`, each in its own folder beside FonixData.cdf.

    Copies of the LOOP_BUILD_SHA1 build also get LOOP_PATCH and keep one process across jobs. An exe
    without exactly one mutex string, or with no .cdf beside it, is returned as one unpatched worker.
    A copy that cannot be written leaves its worker on the stock exe.
    """
    src_exe = Path(lipgenerator)
    exe_bytes = src_exe.read_bytes()
    idx = exe_bytes.find(FONIX_MUTEX_NAME)
    src_cdf = src_exe.parent / 'FonixData.cdf'
    if idx < 0 or exe_bytes.find(FONIX_MUTEX_NAME, idx + 1) >= 0 or not src_cdf.is_file():
        return [LipWorker(lipgenerator, looping=False)]
    looping = hashlib.sha1(exe_bytes).hexdigest() == LOOP_BUILD_SHA1
    base = patched_bytes(exe_bytes, LOOP_PATCH if looping else ())
    stock = _stock(src_exe)
    workers = []
    for i in range(count):
        d = Path(pool_dir) / f'lg{i:03d}'
        d.mkdir(parents=True, exist_ok=True)
        exe_copy = bytearray(base)
        exe_copy[idx:idx + len(FONIX_MUTEX_NAME)] = b'FonixMemMtx_%04d' % i
        try:
            (d / 'LipGenerator.exe').write_bytes(exe_copy)
        except OSError as exc:
            stock.take_over(exc)
            workers.append(LipWorker(src_exe, False, stock))
            continue
        cdf = d / 'FonixData.cdf'
        if not cdf.exists():
            try:
                os.link(src_cdf, cdf)
            except OSError:
                shutil.copyfile(src_cdf, cdf)
        workers.append(LipWorker(d / 'LipGenerator.exe', looping, stock))
    return workers


def _stock(exe) -> StockExe:
    """The unpatched LipGenerator `exe`, one line at a time: its instances share one Fonix mutex."""
    return StockExe(exe, 'lip sync takes much longer, one line at a time', 'voice lines are written without lip sync')


def _clean_text(text: str) -> str:
    """The transcript as one argument: whitespace runs collapsed, double quotes made single."""
    return ' '.join(text.replace('"', "'").split())


class LipWorker:
    """One LipGenerator copy, used by one thread at a time; a looping copy keeps its process across jobs.

    A copy that cannot run hands its jobs to the stock exe.
    See: docs/commentary/asset_convert_audio.md#lipgenerator-job-loop
    """

    def __init__(self, exe, looping: bool, stock: 'StockExe | None' = None):
        """Worker for `exe`; `looping` when it carries LOOP_PATCH, `stock` (default `exe`) takes over from it."""
        self.exe = str(exe)
        self.looping = looping
        self._loop = JobLoop(exe, LIP_TIMEOUT)
        self._stock = stock or _stock(exe)

    def lip(self, wav_path, text: str) -> 'bytes | None':
        """The .lip bytes for `wav_path` spoken as `text`, or None. The exe writes them beside the wav."""
        wav_path = Path(wav_path)
        clean = _clean_text(text)
        if not clean:
            return None
        ok = self._run(wav_path, clean)
        lip_path = wav_path.with_suffix('.lip')
        if ok and lip_path.is_file() and lip_path.stat().st_size > 0:
            return lip_path.read_bytes()
        return None

    def _run(self, wav_path: Path, text: str) -> bool:
        """One job on this worker's copy, or on the stock exe once the copy could not run."""
        if self.exe != self._stock.exe:
            try:
                return self._run_loop(wav_path, text) if self.looping else self._run_once(wav_path, text)
            except OSError as exc:
                self._stock.take_over(exc)
                self.exe, self.looping = self._stock.exe, False
        try:
            with self._stock.lock:
                return self._run_once(wav_path, text)
        except OSError as exc:
            self._stock.failed(exc)
            return False

    def _run_once(self, wav_path: Path, text: str) -> bool:
        """One process for one job, run in the wav's folder (it writes tmp16khz.wav into its cwd)."""
        try:
            r = subprocess.run(windows_cmd([self.exe, wav_path.name, text]), cwd=str(wav_path.parent),
                               capture_output=True, timeout=LIP_TIMEOUT, **POPEN_FLAGS)
        except subprocess.TimeoutExpired:
            return False
        return r.returncode == 0

    def _run_loop(self, wav_path: Path, text: str) -> bool:
        """One job on the live process (started with this job's argv when absent or the frame is too long)."""
        frame = str(wav_path).encode(_ANSI, 'replace') + b'\0' + text.encode(_ANSI, 'replace') + b'\0'
        return self._loop.run(frame if len(frame) <= FRAME_MAX else None, [self.exe, str(wav_path), text])

    def close(self) -> None:
        """End the live process, if any."""
        self._loop.close()
