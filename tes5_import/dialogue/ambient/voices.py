"""Which voice types speak each recorded line, routed as the sound stage routes its files.

A line is spoken only by voice types it was recorded for: the race folder's voice
type, or the NPC-specific voice types the voicemap names for that line.

See: docs/commentary/tes5_import_ambient_conversations.md#voice-files
"""

from ..voice_gate import recorded_index


def voicemap_targets(voice_map: dict, fid24: int) -> list:
    """The NPC-specific VTYP EditorIDs a voicemap entry names for a line."""
    entry = voice_map.get(fid24) or ''
    return [v for v in entry.partition('\t')[2].split(',') if v]


def recorded_voices(voice_map: dict, vtyp_by_edid: dict) -> dict:
    """{source INFO low 24: frozenset of VTYP FormIDs a recording of it is filed under}.

    A recording made for none of the line's targets is filed under all of them.
    """
    out = {}
    for fid24, recorded in recorded_index().items():
        targets = {vtyp_by_edid.get(edid) for edid in voicemap_targets(voice_map, fid24)} - {None}
        out[fid24] = frozenset(targets if targets and recorded - targets else recorded)
    return out
