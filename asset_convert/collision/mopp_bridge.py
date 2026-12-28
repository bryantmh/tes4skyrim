"""Havok's MOPP compiler, run through dovah_hkp_mesh_mopp_bridge.exe.

The known build is patched so one process per converter process runs every job (stdin frames of
input and report paths); any other build, a patched copy that cannot start, a second thread, or a
path outside the ANSI code page runs one process of the bundled exe per job.

See: docs/commentary/asset_convert_collision.md#mopp-bridge-job-loop
"""
import json
import os
import subprocess
import threading
import time
import uuid

from asset_convert import paths
from core.job_loop import JobLoop, patched_copy
from core.subprocess_flags import POPEN_FLAGS, windows_cmd
from core.tool_paths import tool_temp

#: Seconds one bridge job may take.
BRIDGE_TIMEOUT = 300
#: Seconds to wait before each new try of a bridge that did not start (a machine briefly out of handles recovers).
RETRY_WAITS = (0.5, 2.0)
#: SHA-1 of the bridge build LOOP_PATCH is written for.
LOOP_BUILD_SHA1 = '1419672e4301187e51159bec9f8e17b9474b7594'
#: (file offset, bytes) runs of the job loop patch. See: docs/commentary/asset_convert_collision.md#mopp-bridge-job-loop
LOOP_PATCH = (
    (0x166, '00'),
    (0x208, '0012'),
    (0x258, '0040'),
    (0x3bf73, '69550200'),
    (0x614e0, '5356576af6ff151831460089c3c70530a447000a40300a6a046804a44700e8aa00000085c00f849c0000008b0d04a4'
              '470081f9c00b00000f878a000000516840a44700e88500000085c0747bbf40a4470031c083c9fff2aebe10a447008b'
              '4424148b008906c74604283a4600c7460840a44700c7460c303a4600897e10c746147c3a460083661800ff7424185'
              '66a06b8c09e4300ffd083c40c85c00f95c00430a232a447006a006800a447006a046830a447006af5ff151831460050'
              'ff151c314600e950ffffff31c05f5e5bc356578b74240c8b7c241085ff74236a006800a44700575653ff151031460085'
              'c07416a100a4470085c0740d01c629c7ebd9b801000000eb0231c05f5ec208'),
)
#: Largest stdin frame (input and report paths, each NUL-terminated) the patched exe's buffer holds.
FRAME_MAX = 0xbc0
#: This process's looping bridge: [JobLoop, or False when there is none to run; None until first use].
_LOOP = [None]
_LOOP_LOCK = threading.Lock()


class BridgeUnavailable(BaseException):
    """The bridge itself cannot run, so no mesh can get collision and the conversion must stop.

    Not an Exception: the per-mesh handlers would otherwise drop the collision and carry on.
    See: docs/commentary/asset_convert_collision.md#mopp-bridge-unavailable
    """


def _make_loop():
    """A JobLoop over a patched copy of the bridge in the data temp folder, or False for an unknown build."""
    exe = patched_copy(paths.MOPP_BRIDGE, LOOP_BUILD_SHA1, LOOP_PATCH, paths.DATA_ROOT / 'temp', 'moppbridge_loop')
    return JobLoop(exe, BRIDGE_TIMEOUT) if exe else False


def job_loop() -> 'JobLoop | None':
    """This process's looping bridge, made on first use; None for an unknown build or a copy that cannot start."""
    if _LOOP[0] is None:
        _LOOP[0] = _make_loop()
    return _LOOP[0] or None


def _run_on_loop(frame: bytes) -> 'bool | None':
    """One job on this process's loop: whether it succeeded, or None when there is no loop that can start.

    See: docs/commentary/asset_convert_collision.md#mopp-bridge-unavailable
    """
    try:
        loop = job_loop()
        return loop.run(frame) if loop is not None else None
    except OSError:
        _LOOP[0] = False
        return None


def _run_job(tmp_in: str, tmp_out: str) -> bool:
    """Run one bridge job, on this process's live loop when it is free; True when the exe succeeded.

    Raises OSError when the bundled exe cannot be started either.
    """
    try:
        frame = tmp_in.encode('mbcs') + b'\0' + tmp_out.encode('mbcs') + b'\0'
    except (UnicodeEncodeError, LookupError):
        frame = None
    if frame is not None and len(frame) <= FRAME_MAX and _LOOP_LOCK.acquire(blocking=False):
        try:
            done = _run_on_loop(frame)
            if done is not None:
                return done
        finally:
            _LOOP_LOCK.release()
    result = subprocess.run(windows_cmd([str(paths.MOPP_BRIDGE), '--input', tmp_in, '--output', tmp_out,
                                         '--no-stdout']), capture_output=True, timeout=BRIDGE_TIMEOUT, **POPEN_FLAGS)
    return result.returncode == 0


def _run_job_retrying(tmp_in: str, tmp_out: str) -> bool:
    """`_run_job`, tried again after each of RETRY_WAITS when the exe cannot run; then BridgeUnavailable."""
    for wait in (*RETRY_WAITS, None):
        try:
            return _run_job(tmp_in, tmp_out)
        except OSError as exc:
            if wait is None:
                raise BridgeUnavailable(
                    f'The Havok collision tool could not run ({exc}). Without it converted meshes have no '
                    'collision, so the conversion was stopped. Antivirus software may have blocked or '
                    f'quarantined it: restore and exclude {paths.MOPP_BRIDGE}, then run this step again.') from exc
            time.sleep(wait)


def run_mopp_bridge(vertices, triangles, shape_keys):
    """Run the Havok MOPP bridge over an indexed triangle soup.

    vertices: [(x, y, z), ...] havok units; triangles: [(a, b, c), ...];
    shape_keys: engine shape key per triangle (unique).
    Returns the report dict (mopp_origin/mopp_scale/mopp_data_hex/
    welding_info), or None when the bridge cannot build this soup.
    Raises BridgeUnavailable when the bridge itself cannot run.
    """
    temp_dir = tool_temp(paths.DATA_ROOT / 'temp')
    uid = uuid.uuid4().hex
    tmp_in = os.path.join(temp_dir, f'moppbridge_{uid}.json')
    tmp_out = os.path.join(temp_dir, f'moppbridge_{uid}_report.json')
    try:
        with open(tmp_in, 'w', encoding='utf-8') as f:
            f.write(json.dumps({
                'vertices': [c for v in vertices for c in v],
                'triangles': [i for tri in triangles for i in tri],
                'shape_keys': list(shape_keys),
            }))
        if not _run_job_retrying(tmp_in, tmp_out) or not os.path.exists(tmp_out):
            return None
        with open(tmp_out, 'r', encoding='utf-8') as f:
            report = json.load(f)
        if report.get('status') != 'ok' or not report.get('mopp_keys_match_shape_keys'):
            return None
        return report
    except Exception:
        return None
    finally:
        for p in (tmp_in, tmp_out):
            try:
                os.unlink(p)
            except OSError:
                pass
