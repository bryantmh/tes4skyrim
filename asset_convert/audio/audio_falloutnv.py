"""FO3/FNV voice layout: no gender level, Ogg Vorbis, VTYP-named folders.

Oblivion records a voice line under a race folder split by gender, as MP3:

    sound/voice/<plugin>/<race FULL>/<m|f>/<topic>_<fid>_<n>.mp3

FO3/FNV names the folder after the VOICE TYPE itself and carries the gender in
that name, so there is no gender level to descend and no race to map:

    sound/voice/<plugin>/femaleadult01default/<topic>_<fid>_<n>.ogg

The folder name is the VTYP EditorID lowercased, so it needs no translation --
the importer stamps NPC_.VTCK straight through and the two sides agree by
construction. Gender is read off the name only to satisfy callers that still
want it; a folder matching neither prefix is left as male, which is what the
robot and creature voices are.

See: docs/commentary/tes4_export_falloutnv.md#voice-files
"""

import re
from pathlib import Path

from asset_convert.sources import source_files

#: FO3/FNV ships Ogg Vorbis where Oblivion ships MP3; ffmpeg reads both.
FALLOUT_VOICE_EXT = 'ogg'

_FEMALE_PREFIX = re.compile(r'^(female|playervoicefemale)', re.IGNORECASE)


def is_fallout_voice_root(plugin_dir) -> bool:
    """True when an .ogg sits one level under a voice folder (FO3/FNV; Oblivion has only folders there)."""
    found = source_files.files_under(plugin_dir, '.' + FALLOUT_VOICE_EXT)
    return any(rel.count('\\') == 1 for rel in found)


def folder_gender(folder: str) -> str:
    """'F' for a female-named voice folder, else 'M' (robots and creatures)."""
    return 'F' if _FEMALE_PREFIX.match(folder or '') else 'M'


def load_voice_type_edids(export_dir) -> dict:
    """lowercased VTYP EditorID -> the EditorID as authored, from VTYP.txt.

    The folder on disk is lowercase while the record keeps its authored case,
    and the engine matches the folder to the actor's VTCK by EditorID, so both
    halves must spell it the way the record does.
    """
    txt = Path(export_dir) / 'VTYP.txt'
    if not txt.is_file():
        return {}
    out = {}
    for line in txt.read_text(encoding='utf-8', errors='replace').splitlines():
        if line.startswith('EditorID='):
            edid = line[9:].strip()
            if edid:
                out[edid.lower()] = edid
    return out


def voice_type_edid(folder: str, edids: dict = None) -> str:
    """VTYP EditorID a FO3/FNV voice folder names (the folder IS the type)."""
    name = (folder or '').strip()
    return (edids or {}).get(name.lower(), name)
