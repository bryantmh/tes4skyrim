"""Presets a plugin adds to the race menu (an export's `XPRE`): an NPC of its own, listed after the race's others.

See: docs/commentary/tes4_export_redguard.md#new-character
"""

import struct

from ..base.text_reader import get_formid, get_str
from ..base.vanilla_races import skin_preset, updated_race, vanilla_subs
from ..base.writer import pack_formid_subrecord, pack_record, pack_subrecord

#: What the preset takes from the new face or goes without (no FTST: the race's usual head texture).
_FACE = {b'PNAM', b'HCLF', b'FTST', b'TINI', b'TINC', b'TINV', b'TIAS'}


def _numbers(rec: dict, key: str, base: int = 10) -> list:
    """The comma-separated numbers of one key."""
    return [int(v, 16) if base == 16 else float(v) for v in get_str(rec, key).split(',')]


def _preset(rec: dict) -> bytes:
    """A copy of the Skyrim preset NPC_ named, with its own ids, name, parts, hair color, skin tone and sliders."""
    tone, preset, rgb = skin_preset(int(get_str(rec, 'Race'), 16), int(get_str(rec, 'Skin'), 16))
    swaps = {b'EDID': get_str(rec, 'EditorID').encode('ascii') + b'\0', b'FULL': get_str(rec, 'FULL').encode('ascii') + b'\0',
             b'QNAM': struct.pack('<3f', *(v / 255 for v in rgb)), b'NAM9': struct.pack('<19f', *_numbers(rec, 'Morphs'))}
    out = []
    for tag, data in vanilla_subs(b'NPC_', int(get_str(rec, 'Copied'), 16)):
        if tag == b'NAM5':
            out += [pack_formid_subrecord('PNAM', part) for part in _numbers(rec, 'Parts', 16)]
            out.append(pack_formid_subrecord('HCLF', int(get_str(rec, 'HairColor'), 16)))
        if tag not in _FACE:
            out.append(pack_subrecord(tag.decode('ascii'), swaps.get(tag, data)))
    out += [pack_subrecord('TINI', struct.pack('<H', tone)), pack_subrecord('TINC', bytes((*rgb, 0))),
            pack_subrecord('TINV', struct.pack('<I', 100)), pack_subrecord('TIAS', struct.pack('<H', preset))]
    return pack_record('NPC_', get_formid(rec, 'FormID'), 0, b''.join(out))


def _listing(race: int, added: list) -> bytes:
    """Skyrim's race with the `added` NPCs after its own male presets."""
    subs = updated_race(race)
    last = max(i for i, (tag, _data) in enumerate(subs) if tag == b'RPRM')
    rows = [pack_subrecord(tag.decode('ascii'), data) for tag, data in subs]
    rows[last + 1:last + 1] = [pack_formid_subrecord('RPRM', fid) for fid in added]
    return pack_record('RACE', race, 0, b''.join(rows))


def build_race_presets(by_type: dict, writer) -> None:
    """Write this plugin's presets and list each with its race."""
    added = {}
    for rec in by_type.get('XPRE', ()):
        writer.add_record('NPC_', _preset(rec))
        added.setdefault(int(get_str(rec, 'Race'), 16), []).append(get_formid(rec, 'FormID'))
    for race, presets in added.items():
        writer.add_record('RACE', _listing(race, presets))
