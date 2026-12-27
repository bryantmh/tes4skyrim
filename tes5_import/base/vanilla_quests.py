"""Quest and sound EditorIDs the vanilla Skyrim masters already use, and our clash-free rename.

See: docs/commentary/tes5_import_quest.md#quest-editorids-that-clash-with-skyrim
See: docs/commentary/tes5_import_sound.md#sound-names-that-clash-with-skyrim
"""

import functools
import mmap
import os

from asset_convert.sources.skyrim_assets import find_skyrim_data

from .tes5_reader import records, zstr

#: The masters every SSE install loads, in load order.
VANILLA_MASTERS = ('Skyrim.esm', 'Update.esm', 'Dawnguard.esm',
                   'HearthFires.esm', 'Dragonborn.esm')

#: Prefix that moves a clashing EditorID off the vanilla name.
CLASH_PREFIX = 'TES4'


def _edids(path: str, signatures: tuple) -> set:
    """Lowercased EditorIDs of the given record types in one plugin file."""
    with open(path, 'rb') as fh, mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ) as raw:
        return {zstr(edid).lower() for signature in signatures for rec in records(raw, signature)
                if (edid := rec.sub(b'EDID'))}


@functools.lru_cache(maxsize=None)
def vanilla_edids(*signatures: bytes) -> frozenset:
    """Lowercased EditorIDs of the given types across the installed vanilla masters; empty if none is found."""
    data = find_skyrim_data()
    found = set()
    for esm in VANILLA_MASTERS:
        path = os.path.join(data, esm) if data else ''
        if os.path.isfile(path):
            found |= _edids(path, signatures)
    return frozenset(found)


def _clash_free(edid: str, *signatures: bytes) -> str:
    """`edid`, prefixed only when a vanilla record of one of the given types owns it."""
    if edid and edid.lower() in vanilla_edids(*signatures):
        return CLASH_PREFIX + edid
    return edid


def engine_quest_edid(edid: str) -> str:
    """The quest EditorID we write: prefixed only when a vanilla quest owns it."""
    return _clash_free(edid, b'QUST')


def engine_sound_edid(edid: str) -> str:
    """The sound EditorID we write: prefixed only when a vanilla sound or descriptor owns it."""
    return _clash_free(edid, b'SOUN', b'SNDR')
