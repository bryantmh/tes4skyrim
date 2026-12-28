"""A Windows job that kills every process in it when its last handle closes, so when the process that made it dies.

See: docs/commentary/performance.md#process-containment-orphaned-workers
"""

import ctypes
from ctypes import wintypes

#: JOBOBJECT_EXTENDED_LIMIT_INFORMATION class for SetInformationJobObject.
EXTENDED_LIMIT_CLASS = 9
_LIMIT_JOB_MEMORY = 0x00000200
_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000


class _BasicLimits(ctypes.Structure):
    """JOBOBJECT_BASIC_LIMIT_INFORMATION."""

    _fields_ = (("PerProcessUserTimeLimit", ctypes.c_longlong), ("PerJobUserTimeLimit", ctypes.c_longlong),
                ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                ("Affinity", ctypes.POINTER(ctypes.c_ulong)), ("PriorityClass", wintypes.DWORD),
                ("SchedulingClass", wintypes.DWORD))


class ExtendedLimits(ctypes.Structure):
    """JOBOBJECT_EXTENDED_LIMIT_INFORMATION (144 bytes on x64)."""

    _fields_ = (("BasicLimitInformation", _BasicLimits), ("IoInfo", ctypes.c_ulonglong * 6),
                ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t))


def kernel32():
    """kernel32 with pointer-sized handles declared: the default `c_int` truncates them, and an assignment then
    reports success against a garbage handle."""
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateJobObjectW.restype = ctypes.c_void_p
    k32.CreateJobObjectW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
    k32.OpenJobObjectW.restype = ctypes.c_void_p
    k32.OpenJobObjectW.argtypes = [wintypes.DWORD, wintypes.BOOL, ctypes.c_wchar_p]
    k32.OpenProcess.restype = ctypes.c_void_p
    k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k32.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    k32.SetInformationJobObject.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    k32.CloseHandle.argtypes = [ctypes.c_void_p]
    return k32


def create_kill_job(name: str = None, memory_limit: int = 0):
    """The handle of a new kill-on-close job, None when Windows refuses. `memory_limit` caps its committed bytes."""
    k32 = kernel32()
    handle = k32.CreateJobObjectW(None, name)
    if not handle:
        return None
    info = ExtendedLimits()
    info.BasicLimitInformation.LimitFlags = _LIMIT_KILL_ON_JOB_CLOSE | (_LIMIT_JOB_MEMORY if memory_limit else 0)
    info.JobMemoryLimit = memory_limit
    if k32.SetInformationJobObject(handle, EXTENDED_LIMIT_CLASS, ctypes.byref(info), ctypes.sizeof(info)):
        return handle
    k32.CloseHandle(handle)
    return None
