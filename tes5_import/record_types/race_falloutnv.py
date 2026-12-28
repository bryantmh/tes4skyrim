"""FO3/FNV humanoid races as Skyrim RACE records of their own.

Each is a copy of the vanilla race its record describes: a child race of
NordRaceChild, a race with the elder head mesh of ElderRace, any other of
NordRace. `RNAM` and `NAM8` name the vanilla race whose armor and expressions
it wears, as Dragonborn's DLC2MiraakRace does. A race with its own skin
textures (the Ghoul), an elder's and a child's get a skin ARMO as DA13AfflictedRace has.

See: docs/commentary/tes4_export_falloutnv.md#humanoid-races
"""

import struct
from collections import namedtuple
from pathlib import PureWindowsPath

from asset_convert.character.race_skin_falloutnv import MADE_PARTS, made_texture, own_skin_folder
from ..base.race_factions import races_in_scope
from ..base.text_reader import get_float, get_formid, get_int, get_str
from ..base.vanilla_races import NORD, NORD_CHILD, register_copy, vanilla_subs
from ..base.writer import pack_formid_subrecord, pack_record, pack_string_subrecord, pack_subrecord
from .common import prefix_path
from .world_falloutnv import is_fallout_source

ELDER = 0x00067CD8

#: Skyrim races besides the playable ones whose armor race a Fallout race takes: its children's and the elder's.
WEARER_RACES = (NORD_CHILD, ELDER)

#: Oblivion race EditorID whose voices and human hair stand behind every Fallout race.
STAND_IN = 'Nord'

#: RACE DATA flags: playable (both games), child (Fallout's).
_PLAYABLE, _CHILD = 0x1, 0x4

#: RACE DATA offsets: the seven skill bonuses, male and female height, flags.
_SKILLS, _HEIGHTS, _FLAGS = slice(0, 14), 16, 32

#: SkinNaked, and the torso, hands and feet armatures of a grown body and of an elder's.
_SKIN = 0x00000D64
_GROWN_ARMATURES = {'body': 0x00000D67, 'hands': 0x00000D6C, 'feet': 0x00000D6E}
_ELDER_ARMATURES = {'body': 0x00067CDD, 'hands': 0x00067CDE, 'feet': 0x00067CE0}

#: A Fallout child has a grown body's hands, scaled with it, and so do the arms of the clothes.
_CHILD_ARMATURES = {'body': 0x0006C5FC, 'hands': _GROWN_ARMATURES['hands'], 'feet': 0x0006C5FA}

#: HDPT types a Fallout race gives no default of: hair (an NPC without one is bald), and a ghoul's brows.
_HAIR, _BROWS = 3, 6

#: `vanilla` is copied, `old` and `dirty` say how the head texture is painted, `skin` is its own texture folders.
Race = namedtuple('Race', 'vanilla old dirty skin')

#: Output FormID of each Fallout race in scope -> its Race.
_RACES: dict = {}


# ---------------------------------------------------------------------------
# What each race is
# ---------------------------------------------------------------------------

def _describe(rec: dict) -> Race:
    """Which vanilla race a Fallout RACE is a kind of, from its child flag, head mesh and head texture."""
    head = PureWindowsPath(get_str(rec, 'MalePart[0].Model')).stem.lower()
    texture = PureWindowsPath(get_str(rec, 'MalePart[0].Texture'))
    vanilla = NORD_CHILD if get_int(rec, 'DATA.Flags') & _CHILD else ELDER if head == 'headold' else NORD
    return Race(vanilla, texture.stem.lower() == 'headhumanold', texture.parent.name.lower() == 'raider',
                tuple(own_skin_folder(rec, female) for female in (False, True)))


def register_races(by_type: dict, master_export: dict) -> int:
    """Index the Fallout races of this plugin and its masters; how many."""
    _RACES.clear()
    if not is_fallout_source():
        return 0
    for fid, rec in races_in_scope(by_type, master_export).items():
        _RACES[fid] = _describe(rec)
        register_copy(fid, _RACES[fid].vanilla)
    return len(_RACES)


def races() -> dict:
    """{output FormID: Race} of every Fallout race in scope."""
    return dict(_RACES)


def fallout_race(race_fid: int):
    """The Race of a converted Fallout race, else None."""
    return _RACES.get(race_fid)


# ---------------------------------------------------------------------------
# The records
# ---------------------------------------------------------------------------

def _race_data(rec: dict, data: bytes, child: bool) -> bytes:
    """The vanilla DATA without skill bonuses, not playable, a grown race at its own height."""
    out = bytearray(data)
    out[_SKILLS] = b'\xff\x00' * 7
    flags = struct.unpack_from('<I', out, _FLAGS)[0]
    struct.pack_into('<I', out, _FLAGS, flags & ~_PLAYABLE)
    if not child:
        struct.pack_into('<2f', out, _HEIGHTS, get_float(rec, 'DATA.MaleHeight', 1.0),
                         get_float(rec, 'DATA.FemaleHeight', 1.0))
    return bytes(out)


def _without_heads(subs: list, dropped: set) -> list:
    """The subrecords less the INDX/HEAD pair of each default head part whose type is in `dropped`."""
    out = []
    for tag, data in subs:
        part = dict(vanilla_subs(b'HDPT', struct.unpack('<I', data)[0])) if tag == b'HEAD' else {}
        if part and struct.unpack('<I', part[b'PNAM'])[0] in dropped:
            out.pop()
        else:
            out.append((tag, data))
    return out


def _race_record(rec: dict, fid: int, race: Race, skin: int, heads: tuple) -> bytes:
    """One Fallout race: the vanilla race's record under its own name, skin, height and head textures."""
    replaced = {b'EDID', b'FULL', b'DESC', b'SPCT', b'SPLO', b'RNAM', b'NAM8'}
    subs = [(t, d) for t, d in vanilla_subs(b'RACE', race.vanilla) if t not in replaced]
    subs = _without_heads(subs, {_HAIR, _BROWS} if any(race.skin) else {_HAIR})
    swaps = {b'DATA': _race_data(rec, dict(subs)[b'DATA'], race.vanilla == NORD_CHILD)}
    if skin:
        swaps[b'WNAM'] = struct.pack('<I', skin)
    if any(heads):
        subs = [(t, d) for t, d in subs if t not in (b'FTSM', b'FTSF')]
        swaps.update({t: struct.pack('<I', h) for t, h in zip((b'DFTM', b'DFTF'), heads) if h})
    out = (pack_string_subrecord('EDID', get_str(rec, 'EditorID'))
           + pack_string_subrecord('FULL', get_str(rec, 'FULL'))
           + pack_string_subrecord('DESC', get_str(rec, 'DESC')))
    out += b''.join(pack_subrecord(t.decode('ascii'), swaps.get(t, d)) for t, d in subs)
    out += pack_formid_subrecord('NAM8', race.vanilla) + pack_formid_subrecord('RNAM', race.vanilla)
    return pack_record('RACE', fid, 0, out)


def _texture_set(writer, edid: str, plain: int, folder: str, part: str, female: bool) -> int:
    """A copy of vanilla TXST `plain` showing a race's repainted skin; its FormID."""
    fid = writer.derive_formid('TXST', ('RACE_SKIN', edid))
    made = {slot: prefix_path(made_texture(folder, part, female, suffix)) for slot, suffix in ((b'TX00', ''), (b'TX01', '_msn'))}
    subs = pack_string_subrecord('EDID', edid)
    for tag, data in vanilla_subs(b'TXST', plain):
        if tag in made:
            subs += pack_string_subrecord(tag.decode('ascii'), made[tag])
        elif tag != b'EDID':
            subs += pack_subrecord(tag.decode('ascii'), data)
    writer.add_record('TXST', pack_record('TXST', fid, 0, subs))
    return fid


def _armature(writer, edid: str, plain: int, races: list, textures: dict) -> int:
    """A copy of vanilla armature `plain` that `races` wear too, `textures` swapped in by tag; its FormID."""
    fid = writer.derive_formid('ARMA', ('RACE_SKIN', edid))
    subs = pack_string_subrecord('EDID', edid)
    tail = b''
    for tag, data in vanilla_subs(b'ARMA', plain):
        if tag == b'BODT':
            subs += pack_subrecord('BOD2', data[:4] + data[8:12])
        elif tag == b'SNDD':
            tail = pack_subrecord('SNDD', data)
        elif tag != b'EDID':
            subs += pack_subrecord(tag.decode('ascii'), textures.get(tag, data))
    subs += b''.join(pack_formid_subrecord('MODL', race) for race in races) + tail
    writer.add_record('ARMA', pack_record('ARMA', fid, 0, subs))
    return fid


def _skin(writer, name: str, armatures: dict, races: list, textures: dict) -> int:
    """A copy of SkinNaked for `races`, its armatures copied from `armatures`; `textures` is {part: {tag: TXST}}."""
    fid = writer.derive_formid('ARMO', ('RACE_SKIN', name))
    parts = [_armature(writer, f'TES4Naked{part.capitalize()}{name}', plain, races, textures.get(part, {}))
             for part, plain in armatures.items()]
    subs = pack_string_subrecord('EDID', f'TES4SkinNaked{name}')
    for tag, data in vanilla_subs(b'ARMO', _SKIN):
        if tag == b'DESC':
            subs += pack_string_subrecord('DESC', '') + b''.join(pack_formid_subrecord('MODL', p) for p in parts)
        elif tag not in (b'EDID', b'MODL'):
            subs += pack_subrecord(tag.decode('ascii'), data)
    writer.add_record('ARMO', pack_record('ARMO', fid, 0, subs))
    return fid


def _own_skin(writer, rec: dict, fid: int, race: Race) -> tuple:
    """(skin ARMO, (male, female) head TXST) of a race with skin textures of its own."""
    name = get_str(rec, 'EditorID')
    made = {}
    for female, folder in enumerate(race.skin):
        tag = b'NAM1' if female else b'NAM0'
        for part in MADE_PARTS if folder else ():
            plain = (struct.unpack('<I', dict(vanilla_subs(b'RACE', NORD))[b'DFTF' if female else b'DFTM'])[0] if part == 'head'
                     else struct.unpack('<I', dict(vanilla_subs(b'ARMA', _GROWN_ARMATURES[part]))[tag])[0])
            edid = f"TES4Skin{part.capitalize()}{name}{'F' if female else 'M'}"
            made[part, tag] = _texture_set(writer, edid, plain, folder, part, bool(female))
    textures = {part: {tag: struct.pack('<I', t) for (p, tag), t in made.items() if p == source}
                for part, source in (('body', 'body'), ('hands', 'hands'), ('feet', 'body'))}
    return (_skin(writer, name, _GROWN_ARMATURES, [fid], textures),
            (made.get(('head', b'NAM0'), 0), made.get(('head', b'NAM1'), 0)))


def build_races(by_type: dict, writer) -> int:
    """Write this plugin's own Fallout races and the skins they need; how many races."""
    own = [(get_formid(r, 'FormID'), r) for r in by_type.get('RACE', ()) if get_formid(r, 'FormID') in _RACES]
    shared = {}
    for vanilla, name, armatures in ((ELDER, 'Elder', _ELDER_ARMATURES), (NORD_CHILD, 'Child', _CHILD_ARMATURES)):
        wearers = [fid for fid, _r in own if _RACES[fid].vanilla == vanilla]
        shared[vanilla] = _skin(writer, name, armatures, [vanilla, *wearers], {}) if wearers else 0
    for fid, rec in own:
        race = _RACES[fid]
        skin, heads = _own_skin(writer, rec, fid, race) if any(race.skin) else (0, (0, 0))
        writer.add_record('RACE', _race_record(rec, fid, race, skin or shared.get(race.vanilla, 0), heads))
    return len(own)
