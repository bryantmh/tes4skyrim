"""FO3/FNV terminal hacking: what FalloutRuntime's hacking screen needs from the source.

The game's HackingMenu reads its words from `Data\\Menus\\FalloutDict.txt` (a
space-separated list in the game's misc archive, `misc/menus/falloutdict.txt`
under the export), and its settings from the exe; a plugin GMST of
the same name overrides one. A terminal's word length is
min(12, 4 + 2 * lock level + (TERM FormID & 1)).

See: docs/commentary/tes_runtime_terminals.md#hacking
"""

import os

from asset_convert.sources import source_files

from ..base.text_reader import get_formid, get_int, get_str
from .sound import get_sndr_for_soun, master_sound_descriptor
from .sound_falloutnv import TERMINAL_SOUNDS

#: The hacking dictionary, by its path under the export.
DICTIONARY = os.path.join('misc', 'menus', 'falloutdict.txt')

#: HackingMenu's settings and their FalloutNV.exe defaults (tes_runtime_terminals.md#hacking).
HACKING_SETTINGS = {
    'iHackingMinWords': 5, 'iHackingMaxWords': 20,
    'sHackingHeader': 'ROBCO INDUSTRIES (TM) TERMLINK PROTOCOL', 'sHackingHeader2': 'ENTER PASSWORD NOW',
    'sHackingHeader3': 'ATTEMPT(S) LEFT:', 'sHackingWarning': '!!! WARNING: LOCKOUT IMMINENT !!!',
    'sHackingDenied': 'Entry denied', 'sHackingCorrect': 'correct', 'sHackingDudRemoved': 'Dud removed.',
    'sHackingToleranceReset1': 'Allowance', 'sHackingToleranceReset2': 'replenished.',
    'sHackingGranted': 'Exact match!', 'sHackingAccessing1': 'Please wait',
    'sHackingAccessing2': 'while system', 'sHackingAccessing3': 'is accessed.',
    'sHackingLockout1': 'Lockout in', 'sHackingLockout2': 'progress.',
    'sHackingLockout3': 'TERMINAL LOCKED', 'sHackingLockout4': 'PLEASE CONTACT AN ADMINISTRATOR',
}

#: The longest word HackingMenu deals in.
_MAX_LENGTH = 12


def word_length(rec: dict) -> int:
    """The length of a TERM's words: GetHackMiniGameValue."""
    level = min(get_int(rec, 'DNAM.Difficulty'), 4)
    return min(_MAX_LENGTH, 4 + 2 * level + (get_formid(rec, 'FormID') & 1))


def dictionary_words(export_dir: str) -> list:
    """The game's hacking words, uppercase, unique and sorted, from the export or the archives; [] when it has none."""
    path = os.path.join(export_dir or '', DICTIONARY)
    if not source_files.exists(path):
        return []
    text = source_files.read_bytes(path).decode('cp1252', errors='replace')
    return sorted({word.upper() for word in text.split() if word.isalpha()})


def terminal_sounds(by_type: dict, master_index) -> dict:
    """{role: converted SNDR FormID} of every terminal sound this plugin or a master converted.

    See: docs/commentary/tes_runtime_terminals.md#sounds
    """
    own = {get_str(r, 'EditorID'): get_formid(r, 'FormID') for r in by_type.get('SOUN', ())}
    sounds = {}
    for role, edid in TERMINAL_SOUNDS.items():
        fid = get_sndr_for_soun(own[edid]) if edid in own else 0
        if not fid and master_index is not None:
            fid = master_sound_descriptor(master_index, master_index.find_by_edid(b'SOUN', edid))
        if fid:
            sounds[role] = fid
    return sounds


def hacking_block(by_type: dict, export_dir: str) -> dict:
    """The sidecar's `hacking` block: every setting (a plugin GMST wins) and the words."""
    own = {r.get('EditorID'): r.get('DATA.Value') for r in by_type.get('GMST', ())}
    settings = {name: own.get(name, value) for name, value in HACKING_SETTINGS.items()}
    return {**settings, 'words': dictionary_words(export_dir)}
