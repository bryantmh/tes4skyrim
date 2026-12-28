"""What Skyrim.esm's RACE records offer a converted face: head texture sets, skin tone layer, dirt masks.

See: docs/commentary/asset_convert_facegen.md#age-and-dirt
"""

import struct
from collections import namedtuple
from functools import lru_cache
from pathlib import Path, PureWindowsPath

from asset_convert.sources.skyrim_assets import find_skyrim_data, get_asset_bytes
from asset_convert.ui.skyrim_skills import parse_strings
from core.skyrim_language import language, text_codec
from .tes5_reader import records, zstr

#: One gender's options: {detail map stem: TXST}, default TXST, skin tone TINI, dirt layers, skin tones, default tone.
FaceOptions = namedtuple('FaceOptions', 'textures default skin dirt tones usual')

#: A tint layer an NPC can wear: TINI, RGB, strength 0..100, TIAS preset.
Layer = namedtuple('Layer', 'index rgb strength preset')

#: TINP mask types: skin tone, dirt.
_SKIN_TONE, _DIRT = 6, 14

#: Subrecords of one tint layer after its TINI.
_LAYER_TAGS = (b'TINT', b'TINP', b'TIND', b'TINC', b'TINV', b'TIRS')

#: The dirt preset worn: the race's own dark brown.
_DIRT_COLOR = 'BrownTintDark'

#: The four child races, and the human ones: Breton, Imperial, Nord, Redguard, Elder and the children's.
NORD, NORD_CHILD, REDGUARD = 0x00013746, 0x0002C65B, 0x00013748
_CHILDREN = {0x0002C659, 0x0002C65A, NORD_CHILD, 0x0002C65C}
_HUMANS = {0x00013741, 0x00013744, NORD, REDGUARD, 0x00067CD8, *_CHILDREN}

#: A converted race -> the vanilla race it was copied from.
_COPIED_FROM: dict = {}


@lru_cache(maxsize=None)
def _tables() -> dict:
    """{signature: {FormID: [(tag, data)]}} of Skyrim.esm's races, texture sets, colors, skins and their armatures, spells and effects."""
    found = {sig: {} for sig in (b'RACE', b'TXST', b'CLFM', b'ARMO', b'ARMA', b'HDPT', b'NPC_', b'LVLN', b'VTYP', b'SPEL', b'MGEF')}
    data = find_skyrim_data()
    if data:
        for rec in records((Path(data) / 'Skyrim.esm').read_bytes(), *found):
            found[rec.sig][rec.form_id] = rec
    return found


def vanilla_subs(sig: bytes, fid: int) -> list:
    """[(tag, data)] of one Skyrim.esm record; [] when absent."""
    rec = _tables()[sig].get(fid)
    return list(rec.subs()) if rec else []


def updated_race(fid: int) -> list:
    """[(tag, data)] of a Skyrim race as Update.esm leaves it, its name and description as text; [] without Skyrim."""
    data = find_skyrim_data()
    update = Path(data) / 'Update.esm' if data else None
    rows = records(update.read_bytes(), b'RACE') if update and update.is_file() else ()
    subs = next((list(rec.subs()) for rec in rows if rec.form_id == fid), None) or vanilla_subs(b'RACE', fid)
    texts = {b'FULL': '.strings', b'DESC': '.dlstrings'}
    return [(tag, _text(sub, texts[tag]) if tag in texts else sub) for tag, sub in subs]


def _text(string_id: bytes, table: str) -> bytes:
    """A localized subrecord's text in the player's language, as a plugin of our own holds it."""
    raw = get_asset_bytes('strings' + chr(92) + 'skyrim_' + language() + table)
    return parse_strings(raw, table != '.strings')[_u32(string_id)].encode(text_codec(), 'replace') + b'\0'


def register_copy(race: int, vanilla: int) -> None:
    """Note that converted `race` carries `vanilla`'s face options."""
    _COPIED_FROM[race] = vanilla


def _u32(data: bytes) -> int:
    """A little-endian U32."""
    return struct.unpack('<I', data)[0]


def _tone(color: int) -> tuple:
    """The RGB of a CLFM."""
    return tuple(dict(vanilla_subs(b'CLFM', color)).get(b'CNAM', bytes(3))[:3])


def _layers(subs: list, at: int) -> dict:
    """The TINI block at `at`: its index, mask type and presets [(CLFM, strength, preset index)]."""
    end = next((i for i in range(at + 1, len(subs)) if subs[i][0] not in _LAYER_TAGS), len(subs))
    values = {tag: [d for t, d in subs[at + 1:end] if t == tag] for tag in _LAYER_TAGS}
    usual = _tone(_u32(values[b'TIND'][0])) if values[b'TIND'] else (0, 0, 0)
    presets = zip(values[b'TINC'], values[b'TINV'], values[b'TIRS'])
    return {'usual': usual, 'index': struct.unpack('<H', subs[at][1])[0], 'type': next((d[0] for d in values[b'TINP']), None),
            'presets': [(_u32(c), struct.unpack('<f', v)[0], struct.unpack('<H', p)[0]) for c, v, p in presets]}


def _dirt_layer(block: dict):
    """The dark brown preset of a dirt mask as a Layer, or None."""
    for color, strength, preset in block['presets']:
        subs = dict(vanilla_subs(b'CLFM', color))
        if zstr(subs.get(b'EDID', b'')) == _DIRT_COLOR:
            return Layer(block['index'], tuple(subs[b'CNAM'][:3]), round(100 * strength), preset)
    return None


def _detail(txst: int) -> str:
    """Lowercase stem of a head texture set's detail map."""
    return PureWindowsPath(zstr(dict(vanilla_subs(b'TXST', txst)).get(b'TX04', b''))).stem.lower()


@lru_cache(maxsize=None)
def _vanilla_options(race: int, female: bool) -> FaceOptions:
    """The face options one vanilla race gives a gender."""
    subs = vanilla_subs(b'RACE', race)
    head_block, gender = False, False
    skin, dirt, tones, usual = 0, [], [], (0, 0, 0)
    for at, (tag, _data) in enumerate(subs):
        head_block = head_block or tag == b'NAM0'
        if tag in (b'MNAM', b'FNAM'):
            gender = tag == b'FNAM'
        if tag != b'TINI' or not head_block or gender != female:
            continue
        block = _layers(subs, at)
        if block['type'] == _SKIN_TONE:
            skin, usual = block['index'], block['usual']
            tones = [_tone(color) for color, _strength, _preset in block['presets']]
        elif block['type'] == _DIRT:
            dirt.append(_dirt_layer(block))
    sets, default = (b'FTSF', b'DFTF') if female else (b'FTSM', b'DFTM')
    textures = {_detail(_u32(d)): _u32(d) for t, d in subs if t == sets}
    return FaceOptions(textures, next((_u32(d) for t, d in subs if t == default), 0), skin, [d for d in dirt if d],
                       tones, usual)


def skin_preset(race: int, color: int) -> tuple:
    """(TINI, preset index, RGB) of one of a vanilla race's male skin tones, by its CLFM."""
    subs = vanilla_subs(b'RACE', race)
    head = next(i for i, (tag, _data) in enumerate(subs) if tag == b'NAM0')
    blocks = (_layers(subs, i) for i in range(head, len(subs)) if subs[i][0] == b'TINI')
    tone = next(block for block in blocks if block['type'] == _SKIN_TONE)
    return tone['index'], next(preset for clfm, _strength, preset in tone['presets'] if clfm == color), _tone(color)


def face_options(race: int, female: bool) -> FaceOptions:
    """The face options of a vanilla race or of a converted copy of one."""
    return _vanilla_options(_COPIED_FROM.get(race, race), female)


def is_human(race: int) -> bool:
    """Whether a vanilla race, or a converted copy of one, is human."""
    return _COPIED_FROM.get(race, race) in _HUMANS


def child_tint(rgb: tuple, race: int, female: bool) -> tuple:
    """A grown human's skin tint as a child's brighter skin wears it; unchanged unless `race` is a child's."""
    if _COPIED_FROM.get(race, race) not in _CHILDREN:
        return rgb
    grown = face_options(NORD, female).usual
    return tuple(v * own / max(usual, 1) for v, own, usual in zip(rgb, _vanilla_options(NORD_CHILD, female).usual, grown))


def within_tones(rgb: tuple, race: int, female: bool) -> tuple:
    """A skin tint kept to the brightness and the hues of the tones Skyrim offers its race; any human also has a Redguard's.

    See: docs/commentary/asset_convert_facegen.md#skin-tint-blend
    """
    vanilla = _COPIED_FROM.get(race, race)
    kin = {vanilla, REDGUARD} if is_human(race) else {vanilla}
    tones = [tone for each in sorted(kin) for tone in face_options(each, female).tones]
    if not tones:
        return rgb
    light = [sum(tone) / 3 for tone in tones]
    hues = [[tone[c] / max(level, 1) for tone, level in zip(tones, light)] for c in range(3)]
    own = max(sum(rgb) / 3, 1.0)
    hue = [min(max(v / own, min(h)), max(h)) for v, h in zip(rgb, hues)]
    level = min(max(own, min(light)), max(light)) * 3 / max(sum(hue), 1e-6)
    return tuple(min(255, round(v * level)) for v in hue)


#: The FaceGen age from which a face wears its race's lined skin; it is read off the shape, and a third of men pass 50.
LINED_AGE = 60


def head_texture(race: int, female: bool, age: float) -> int:
    """The race's head texture set for a FaceGen age: its most lined set from `LINED_AGE`, else its default (0: none).

    See: docs/commentary/asset_convert_facegen.md#age-and-dirt
    """
    options = face_options(race, female)
    for endings in (('_age50', 'old'), ('_age40',)) if age >= LINED_AGE else ():
        aged = next((t for stem, t in options.textures.items() if stem.endswith(endings)), 0)
        if aged:
            return aged
    return options.default or options.textures.get('blankdetailmap', 0)
