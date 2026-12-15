"""xWMAEncode, its known build patched so one process encodes every file its thread sends.

Any other build, a path outside the ANSI code page, or an oversized frame runs one process per file.
See: docs/commentary/asset_convert_audio.md#xwmaencode-job-loop
"""
import subprocess
from pathlib import Path

from asset_convert import paths
from core.job_loop import JobLoop, patched_copy
from core.subprocess_flags import POPEN_FLAGS, to_wine_path, windows_cmd

#: SHA-1 of the xWMAEncode build LOOP_PATCH is written for (the DirectX SDK's 684,376-byte exe).
LOOP_BUILD_SHA1 = '56baf3c14743b939ff539e8cd12188ea26f75cf0'
#: (file offset, bytes) runs of the job loop patch. See: docs/commentary/asset_convert_audio.md#xwmaencode-job-loop
LOOP_PATCH = (
    (0x106, '03'),
    (0x14e, '00'),
    (0x192, '00000000'),
    (0x240, '00d0'),
    (0x290, '0024'),
    (0x2ac, '20000060'),
    (0x218bf, '3ddb0800'),
    (0xa3600, '5356575564a1300000008b40108b58188b681cc70508e10a010a40300a6a046804e10a01e8ae00000085c00f849f0000'
              '008b0d04e10a0181f9c00e00000f878d000000516840e10a01e88900000085c0747ebe40e10a0189f2031504e10a018b'
              '4424188b00a310e10a01b90100000039d6731883f908731389348d10e10a014139d67307ac84c075f7ebe4c7048d10e1'
              '0a0100000000ff74241c6810e10a0151b8b0200201ffd083c40c85c00f95c00430a20ae10a016a006800e10a016a0468'
              '08e10a0155ff1524100001e94dffffff31c05d5f5e5bc356578b74240c8b7c241085ff74236a006800e10a01575653ff'
              '152810000185c07416a100e10a0185c0740d01c629c7ebd9b801000000eb0231c05f5ec20800'),
)
#: Largest stdin frame (the job's arguments, each NUL-terminated) the patched exe's buffer holds.
FRAME_MAX = 0xec0
#: Seconds one encode may take.
ENCODE_TIMEOUT = 60
#: Voice bitrate in bits per second (48 kbps: a good balance for speech).
VOICE_BITRATE = 48000


class XwmaEncoder:
    """One xWMAEncode, used by one thread at a time: a live patched process when there is one, else a launch per
    file."""

    def __init__(self, exe, looping_exe=None):
        """Encode with `exe`, or through a live copy of `looping_exe` when given."""
        self.exe = str(exe)
        self._loop = JobLoop(looping_exe, ENCODE_TIMEOUT) if looping_exe else None

    def encode(self, wav: Path, xwm: Path, bitrate: int = VOICE_BITRATE) -> bool:
        """Encode `wav` to `xwm`; True when a non-empty file was written."""
        args = ['-b', str(bitrate), str(wav), str(xwm)]
        try:
            frame = b''.join(a.encode('mbcs') + b'\0' for a in args)
        except (UnicodeEncodeError, LookupError):
            frame = None
        if self._loop is not None and frame is not None and len(frame) <= FRAME_MAX:
            ok = self._loop.run(frame)
        else:
            run = subprocess.run(windows_cmd([self.exe, *args[:2], to_wine_path(args[2]), to_wine_path(args[3])]),
                                 capture_output=True, timeout=ENCODE_TIMEOUT, **POPEN_FLAGS)
            ok = run.returncode == 0
        return ok and xwm.is_file() and xwm.stat().st_size > 0

    def close(self) -> None:
        """End the live process, if any."""
        if self._loop is not None:
            self._loop.close()


def encoder_pool(exe, count: int) -> list:
    """`count` XwmaEncoders for `exe`, looping when it is the known build."""
    looping = patched_copy(exe, LOOP_BUILD_SHA1, LOOP_PATCH, paths.DATA_ROOT / 'temp', 'xwmaencode_loop')
    return [XwmaEncoder(exe, looping) for _ in range(count)]
