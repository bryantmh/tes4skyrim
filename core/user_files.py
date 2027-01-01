"""Text files other programs wrote on the user's PC: read whatever their encoding or damage, written back whole.

Mod Organizer writes plugins.txt in the Windows code page and its other lists in UTF-8, Notepad adds a byte order
mark, and a hand edit can leave anything, so reading never fails.
See: docs/commentary/core_gui.md#damaged-files
"""

import os
import re
from pathlib import Path

from core import json_files

try:
    import winreg
except ImportError:
    winreg = None

#: Where Windows records the user's folders, OneDrive's and moved ones included.
_SHELL_FOLDERS = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
#: Names another Documents folder, so a made-up PC (tools/validate/setup_boxes.py) never reads the real one.
DOCUMENTS_ENV = "TESRACT_DOCUMENTS"
#: The Windows code page, or its usual one off Windows.
ANSI = "mbcs" if os.name == "nt" else "cp1252"
#: Qt's ini escapes: a hex code of any length, or one character.
_QT_ESCAPE = re.compile(r"\\(x[0-9a-fA-F]+|.)")
#: Qt's one-letter escapes that stand for a control character.
_QT_CONTROL = {"n": "\n", "r": "\r", "t": "\t", "0": "\0"}

# ---------------------------------------------------------------------------
#  Text
# ---------------------------------------------------------------------------


def decode(raw: bytes) -> str:
    """`raw` as text: UTF-16 or UTF-8 by its byte order mark, else UTF-8, else the Windows code page."""
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", errors="replace")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode(ANSI, errors="replace")


def read_lines(path) -> list:
    """The lines of `path`; [] when it cannot be opened."""
    try:
        return decode(Path(path).read_bytes()).splitlines()
    except OSError:
        return []


def write_lines(path, lines: list, encoding: str = "utf-8") -> None:
    """Replace `path` with `lines` in one step, in `encoding` unless a line has a letter it lacks (then UTF-8)."""
    text = "\r\n".join(lines) + "\r\n"
    try:
        raw = text.encode(encoding)
    except UnicodeEncodeError:
        raw = text.encode("utf-8")
    json_files.write_bytes(path, raw)

# ---------------------------------------------------------------------------
#  Ini files
# ---------------------------------------------------------------------------


def read_ini(path) -> dict:
    """{section: {key: raw value}} of an ini file, sections and keys lowercased; lines that are neither are skipped."""
    out, section = {}, {}
    for line in map(str.strip, read_lines(path)):
        if line.startswith("[") and "]" in line:
            section = out.setdefault(line[1:line.index("]")].strip().lower(), {})
        elif "=" in line and line[0] not in ";#":
            key, value = line.split("=", 1)
            section[key.strip().lower()] = value.strip()
    return out


def _qt_character(match) -> str:
    """The character one Qt escape stands for; an unknown escape as it is written."""
    code = match.group(1)
    if code[0] == "x" and len(code) > 1:
        return chr(min(int(code[1:], 16), 0xFFFD))
    return code if code in '\\"' else _QT_CONTROL.get(code, match.group(0))


def qt_value(raw: str) -> str:
    """The text a Qt ini value stands for: quotes, `@ByteArray(...)` (UTF-8 bytes) and escapes undone."""
    raw = (raw or "").strip()
    if len(raw) > 1 and raw[0] == raw[-1] == '"':
        raw = raw[1:-1]
    if not (raw.startswith("@ByteArray(") and raw.endswith(")")):
        return _QT_ESCAPE.sub(_qt_character, raw)
    text = _QT_ESCAPE.sub(_qt_character, raw[len("@ByteArray("):-1])
    try:
        return text.encode("latin-1").decode("utf-8")
    except UnicodeError:
        return text

# ---------------------------------------------------------------------------
#  Folders
# ---------------------------------------------------------------------------


def documents_dir() -> Path:
    """The user's Documents folder, wherever OneDrive or the user moved it."""
    if os.environ.get(DOCUMENTS_ENV):
        return Path(os.environ[DOCUMENTS_ENV])
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _SHELL_FOLDERS) as key:
            found = Path(os.path.expandvars(winreg.QueryValueEx(key, "Personal")[0]))
        if found.is_dir():
            return found
    except (OSError, AttributeError):
        pass
    return Path.home() / "Documents"
