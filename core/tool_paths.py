"""Folders the bundled tools can read whatever the user is called.

hkxcmd, xWMAEncode, LipGenerator and the MOPP bridge take paths in Windows' ANSI code page: a letter outside it (a Cyrillic
or Chinese user name on an English PC) becomes "?" and the file is not found.
See: docs/commentary/performance.md#ansi-tools
"""

import ctypes
import functools
import os
import sys
import tempfile
from pathlib import Path


def ansi(path) -> bool:
    """Whether every letter of `path` exists in this PC's ANSI code page (always, off Windows)."""
    if sys.platform != "win32":
        return True
    try:
        str(path).encode("mbcs")
    except UnicodeEncodeError:
        return False
    return True


def short_name(path) -> str:
    """The 8.3 name of an existing `path`, or `path` itself on a drive that keeps none."""
    buffer = ctypes.create_unicode_buffer(32768)
    return buffer.value if ctypes.windll.kernel32.GetShortPathNameW(str(path), buffer, len(buffer)) else str(path)


@functools.lru_cache(maxsize=8)
def _readable(folder: str) -> str:
    """`folder`, its 8.3 name, or a folder in ProgramData: the first the tools can read."""
    if ansi(folder):
        return folder
    short = short_name(folder)
    if ansi(short):
        return short
    shared = Path(os.environ.get("ProgramData", r"C:\ProgramData"), "TESRACT", "temp")
    shared.mkdir(parents=True, exist_ok=True)
    return str(shared)


def tool_temp(folder=None) -> str:
    """`folder` (made when missing; the temp folder by default) under a name every bundled tool can read."""
    folder = str(folder or tempfile.gettempdir())
    os.makedirs(folder, exist_ok=True)
    return _readable(folder)
