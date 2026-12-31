"""NPC face records: head parts, head texture set, skin tone, age and dirt.

The face's shape is not here: the faces step bakes it into each NPC's
FaceGeom from the source's FaceGen coefficients. What the record says must
agree with that head, since the engine checks one against the other.

    PNAM        the converted hair and head parts, the mapped eyes
    FTST        the race's head texture set for the NPC's age
    QNAM        the skin tone as three floats; it must match the tone layer
    NAM9/NAMA   sliders and presets: zero but for a Morrowind NPC's measured ones
    TINI...     the skin tone layer, which also colors the body, then dirt

See: docs/commentary/asset_convert_facegen.md#baked-faces
"""

import os
import struct
import tempfile
from collections import Counter
from pathlib import PureWindowsPath

import numpy as np

from asset_convert.character import facegen_egt
from asset_convert.character.facegen_ctl import load_age_axis
from asset_convert.sources import source_files
from ..base.equivalents import (
    RACE_DEFAULT_EYES,
    RACE_MAP,
    map_eye_formid,
    resolve_eye_by_fid,
)
from asset_convert.character.hair_plan import variant_edid, variant_tag
from asset_convert.game_paths import find_nocase
from . import hair_variants
from ..base.vanilla_races import LINED_AGE, NORD_CHILD, REDGUARD, child_tint, face_options, head_texture, is_human, within_tones
from ..base.text_reader import get_formid, get_int, get_str
from ..base.writer import pack_formid_subrecord, pack_subrecord
from ..record_types.actors_falloutnv import borrows_face
from ..record_types.race_falloutnv import fallout_race, races
from ..record_types.race_parts import race_part_subs

# See: docs/commentary/asset_convert_facegen.md#skin-tint-blend

_SKIN_RACE_ALIAS = {
    'GoldenSaint': 'HighElf',
    'DarkSeducer': 'DarkElf',
    'SEDremora':   'Dremora',
    'Sheogorath':  'Imperial',
}

#: Skin colors measured from Oblivion's own race textures, for a race whose own cannot be read, by EditorID.
_SKIN_FALLBACK_RGB: dict[str, tuple] = {
    'Imperial':    (186, 120, 80),
    'Nord':        (234, 162, 145),
    'Breton':      (224, 164, 120),
    'HighElf':     (212, 183, 83),
    'WoodElf':     (198, 139, 107),
    'Redguard':    (118, 60, 35),
    'DarkElf':     (89, 88, 83),
    'Orc':         (103, 111, 45),
    'Khajiit':     (189, 124, 58),
    'Argonian':    (101, 56, 33),
    'Dremora':     (58, 38, 38),
    'GoldenSaint': (173, 119, 51),
    'DarkSeducer': (65, 51, 59),
}

#: Mean color of `Characters/Imperial/HeadHuman.dds` as shipped, which Oblivion's recolored races share.
_HUMAN_SKIN = (198.0, 140.0, 108.0)

#: Key of the darkest human race's average in `_USUAL_SKIN`, and the fewest people that make an average.
_DARKEST, _CROWD = 'darkest', 5

#: Strength (percent) a tint layer is worn at.
_FULL = 100


#: race EditorID -> {gender: (r, g, b)}, filled by load_race_skin_tones().
RACE_SKIN_RGB: dict[str, dict] = {}

#: Source race FormID (low 24 bits) -> {gender: (its `.egt` modes)}, for the NPC's own recoloring.
_RACE_MODES: dict[int, dict] = {}

#: Source race FormID (low 24 bits) -> its EditorID.
_RACE_EDID: dict[int, str] = {}

#: Source race FormID (low 24 bits) -> {gender: its symmetric shape coefficients}.
_RACE_SHAPE: dict[int, dict] = {}

#: The control file's (weights, offset) of age, once loaded; None without one.
_AGE_AXIS: list = [None]

#: (source race EditorID, gender) -> its head texture's mean color before recoloring.
_BASE_SKIN: dict[tuple, tuple] = {}

#: (source race FormID, gender) -> its NPCs' average skin color; under None the commonest race's, Skyrim's usual Nord.
_USUAL_SKIN: dict[tuple, tuple] = {}


# ---------------------------------------------------------------------------
# Source races: skin, age
# ---------------------------------------------------------------------------

def _first(rec: dict, key: str):
    """First value for `key` in an export record dict (values may be lists)."""
    v = rec.get(key)
    if isinstance(v, list):
        return v[0] if v else None
    return v


def load_race_skin_tones(by_type: dict, export_dirs=None) -> None:
    """Index each TES4 race's authored skin color for the skin-tone layer.

    Reconstructs base_texture + sum(race_FGTS[i] * egt_mode[i])
    per race and gender.  Safe to call repeatedly; races already indexed are
    not recomputed.  A race whose assets cannot be resolved is left out, and
    _SKIN_FALLBACK_RGB supplies its color.
    """
    races = by_type.get('RACE') or []
    if not races:
        return
    try:
        from asset_convert.character.facegen_egt import (
            load_egt_mode_means, sample_texture_rgb, reconstruct_skin_rgb,
            parse_fgts_hex)
    except ImportError:
        return

    roots = [d for d in (export_dirs or []) if d]
    _AGE_AXIS[0] = load_age_axis(roots)
    funcs = (load_egt_mode_means, sample_texture_rgb, reconstruct_skin_rgb, parse_fgts_hex)
    for rec in races:
        edid = _first(rec, 'EditorID')
        if not edid or edid in RACE_SKIN_RGB:
            continue
        modes = {}
        per_gender = _race_skin_colors(rec, roots, funcs, modes)
        if per_gender:
            RACE_SKIN_RGB[edid] = per_gender
        low = get_formid(rec, 'FormID') & 0x00FFFFFF
        _RACE_EDID[low], _RACE_MODES[low] = edid, modes
        own = _shape(_first(rec, 'FGGS'))
        female = _shape(_first(rec, 'Female.FGGS'))
        _RACE_SHAPE[low] = {'Male': own, 'Female': own if female is None else female}
    _measure_usual_skin(by_type.get('NPC_') or [])


def _pick_skin_tone(race_edid: str, gender: str) -> tuple:
    """The race's authored source skin color (r, g, b), its NPCs' own recoloring not applied."""
    alias = _SKIN_RACE_ALIAS.get(race_edid, race_edid)
    return tuple(RACE_SKIN_RGB.get(race_edid, {}).get(gender) or RACE_SKIN_RGB.get(alias, {}).get(gender)
                 or _SKIN_FALLBACK_RGB.get(race_edid) or _SKIN_FALLBACK_RGB.get(alias) or _SKIN_FALLBACK_RGB['Imperial'])


# ---------------------------------------------------------------------------
# Internal helper
# ---------------------------------------------------------------------------

def _shape(hex_str):
    """The 50 symmetric shape coefficients of an FGGS hex string, or None."""
    raw = bytes.fromhex(hex_str or '')
    return np.frombuffer(raw, '<f4').astype(np.float64) if len(raw) == 200 else None


def npc_age(rec: dict, gender: str) -> float:
    """The age FaceGen reads in an NPC's face, race and own coefficients together; 0 without a face.

    See: docs/commentary/asset_convert_facegen.md#age-and-dirt
    """
    own = _shape(get_str(rec, 'FGGS'))
    race = _RACE_SHAPE.get(get_formid(rec, 'RNAM.Race') & 0x00FFFFFF, {}).get(gender)
    if _AGE_AXIS[0] is None or own is None or race is None:
        return 0.0
    weights, offset = _AGE_AXIS[0]
    return float(offset + weights @ (own + race))


def _npc_tone(rec: dict, race_rgb: tuple, gender: str) -> tuple:
    """The NPC's skin color in its own game: its race's, recolored by its own FGTS; a dirty race's without the dirt."""
    race = get_formid(rec, 'RNAM.Race') & 0x00FFFFFF
    edid, kind = _RACE_EDID.get(race), fallout_race(get_formid(rec, 'RNAM.Race'))
    rgb = RACE_SKIN_RGB.get(edid, {}).get(gender) or race_rgb
    if kind and kind.dirty and (edid, gender) in _BASE_SKIN:
        rgb = tuple(c * clean / dirty for c, clean, dirty in zip(rgb, _plain_skin(gender), _BASE_SKIN[edid, gender]))
    own = facegen_egt.parse_fgts_hex(get_str(rec, 'FGTS'))
    return facegen_egt.reconstruct_skin_rgb(rgb, own, _RACE_MODES.get(race, {}).get(gender))


def _skyrim_skin(rec: dict, race_rgb: tuple, gender: str, race: int) -> tuple:
    """The NPC's Skyrim skin tint, in output `race`'s range: a human's measured against the game's commonest people,
    another's against its own, who wear that Skyrim race's default tone.
    """
    rgb, kind = _npc_tone(rec, race_rgb, gender), fallout_race(get_formid(rec, 'RNAM.Race'))
    source, female = get_formid(rec, 'RNAM.Race') & 0x00FFFFFF, gender == 'Female'
    painted = _BASE_SKIN.get((_RACE_EDID.get(source), gender)) if kind and kind.skin[female] else None
    if painted:
        return facegen_egt.own_texture_tint(rgb, painted)
    if is_human(race):
        tint = child_tint(_lifted(_human_tint(rgb, gender), gender), race, female)
    else:
        usual = _USUAL_SKIN.get((source, gender)) or rgb
        tint = tuple(min(255, round(tone * v / max(u, 1.0))) for tone, v, u in zip(face_options(race, female).usual, rgb, usual))
    return within_tones(tint, race, female)


def _human_tint(rgb: tuple, gender: str) -> tuple:
    """A human skin color as a Skyrim tint, the game's commonest men wearing the usual Nord's."""
    return facegen_egt.skyrim_tint(rgb, _USUAL_SKIN.get((None, 'Male')) or _plain_skin('Male'), gender == 'Female')


def _lifted(tint: tuple, gender: str) -> tuple:
    """A tint darker than the commonest people's, lifted so the game's darkest human race averages the Redguard's tone.

    See: docs/commentary/asset_convert_facegen.md#skin-tint-blend
    """
    if (_DARKEST, gender) not in _USUAL_SKIN:
        return tint
    own = max(sum(tint) / 3, 1.0)
    top, darkest = (sum(_human_tint(_USUAL_SKIN[key, gender], gender)) / 3 for key in (None, _DARKEST))
    floor = sum(face_options(REDGUARD, gender == 'Female').usual) / 3
    if own >= top or darkest >= floor:
        return tint
    return tuple(v / own * (top - (top - own) * (top - floor) / (top - darkest)) for v in tint)


def _plain_skin(gender: str) -> tuple:
    """The head texture color most races of a gender share before recoloring."""
    shared = Counter(rgb for (_race, sex), rgb in _BASE_SKIN.items() if sex == gender).most_common(1)
    return shared[0][0] if shared else _HUMAN_SKIN


def _measure_usual_skin(people: list) -> None:
    """Set the average skin of each race's NPCs by gender, the commonest race's also under None. A face counts once.

    See: docs/commentary/asset_convert_facegen.md#skin-tint-blend
    """
    _USUAL_SKIN.clear()
    tones, counts = {}, Counter()
    for rec in people:
        race, gender = get_formid(rec, 'RNAM.Race') & 0x00FFFFFF, 'Female' if get_int(rec, 'ACBS.Flags') & 1 else 'Male'
        if race in _RACE_EDID and _first(rec, 'FGTS') and not borrows_face(rec):
            counts[race] += 1
            tones.setdefault((race, gender), []).append(_npc_tone(rec, _pick_skin_tone(_RACE_EDID[race], gender), gender))
    for (race, gender), found in tones.items():
        average = tuple(sum(channel) / len(found) for channel in zip(*found))
        _USUAL_SKIN[race, gender] = average
        if race == counts.most_common(1)[0][0]:
            _USUAL_SKIN[None, gender] = average
    for gender in ('Male', 'Female'):
        human = [_USUAL_SKIN[race, sex] for (race, sex), found in tones.items()
                 if sex == gender and len(found) >= _CROWD and _is_human_source(race)]
        if human and (None, gender) in _USUAL_SKIN:
            _USUAL_SKIN[_DARKEST, gender] = min(human, key=sum)


def _is_human_source(race: int) -> bool:
    """Whether a source race (low id) is a clean human one, by the Skyrim race it becomes."""
    kind = next((kind for fid, kind in races().items() if fid & 0x00FFFFFF == race), None)
    if kind:
        return not kind.dirty and not any(kind.skin)
    return is_human(RACE_MAP.get(_RACE_EDID[race], 0))


def _export_asset(roots, scratch, rel):
    """A real file for a TES4 asset path against the export trees, ignoring case; None when none ships it."""
    for root in roots:
        for sub in ('textures', 'meshes'):
            cand = find_nocase(root, sub, rel, kind=source_files.exists)
            if cand:
                return str(source_files.real_path(cand, scratch))
    return None


def _race_skin_colors(rec: dict, roots, funcs, modes_out: dict) -> dict:
    """{gender: (r, g, b)} one RACE's textures and head `.egt` give; `funcs` are facegen_egt's four readers.

    Oblivion authors one head and FGTS for both genders, Fallout a pair (`Female.FGTS`). `modes_out` takes
    each gender's `.egt` modes. A recolored race whose texture a mod blanked keeps the shipped human base.
    """
    load_egt_mode_means, sample_texture_rgb, reconstruct_skin_rgb, parse_fgts_hex = funcs
    shared_head = _first(rec, 'FacePart[0].Model')
    out = {}
    with tempfile.TemporaryDirectory(prefix='face_src_') as scratch:
        for gender, key, own in (('Male', 'MalePart', 'FGTS'), ('Female', 'FemalePart', 'Female.FGTS')):
            tex = _first(rec, 'FacePart[0].Texture') or _first(rec, key + '[0].Texture')
            path = _export_asset(roots, scratch, tex) if tex else None
            fgts = parse_fgts_hex(_first(rec, own) or _first(rec, 'FGTS'))
            base = (sample_texture_rgb(path) if path else None) or (_HUMAN_SKIN if path and PureWindowsPath(tex).stem.lower() == 'headhuman' else None)
            if not base:
                continue
            _BASE_SKIN[_first(rec, 'EditorID'), gender] = tuple(base)
            head = shared_head or _first(rec, key + '[0].Model')
            egt = _export_asset(roots, scratch, os.path.splitext(head)[0] + '.egt') if head else None
            modes_out[gender] = load_egt_mode_means(egt) if egt else None
            out[gender] = reconstruct_skin_rgb(base, fgts, modes_out[gender])
    return out


#: Skyrim's hair part without a model (`HairKhajiit00`): the bald.
_NO_HAIR = 0x000EE85C


def _resolve_eyes_hdpt(rec: dict, race_edid: str, gender: str) -> int:
    """Return the Skyrim eye HDPT FormID for this NPC.

    Priority:
      1. Race-specific override (Argonian, Khajiit have unique eye geometry)
      2. Mapped from the TES4 EYES FormID via the full per-race/gender table
      3. Generic brown default (gender-appropriate)
    """
    fid = RACE_DEFAULT_EYES.get(race_edid)
    if fid:
        return fid
    tes4_eye_fid = get_formid(rec, 'ENAM.Eyes')
    if tes4_eye_fid:
        return resolve_eye_by_fid(tes4_eye_fid, gender)
    return map_eye_formid('', '', gender)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def _resolve_hair_part(rec: dict, hair_fid: int, race_edid: str,
                       gender: str, writer=None) -> int:
    """The HDPT FormID for this NPC's hair: its length, gender and race's head family.

    A variant this plugin emits derives here; one a master's plan baked is that
    master's record, found by EditorID in the converted master; anything else
    falls back to the base FormID the load-order remap resolves.
    record_types.npc is imported here because it imports this module.

    See: docs/commentary/asset_convert_armor.md#hair-variants-follow-the-wearer
    """
    from ..record_types.npc import hair_variant_formid
    e = hair_variants.entry(hair_fid)
    if writer is None or e is None:
        return hair_fid
    v = hair_variants.npc_variant(e, rec, race_edid, gender)
    if v in e['variants']:
        return hair_variant_formid(writer, hair_fid, v.bucket, v.female,
                                   e['base'].female, variant_tag(v, e))
    if v in e['master_variants']:
        return _master_hdpt(writer, e, v) or hair_fid
    return hair_fid


def _master_hdpt(writer, e: dict, v) -> int:
    """A converted master's HDPT for a variant its plan baked, by EditorID; 0 if none."""
    adoption = getattr(writer, 'adoption', None)
    if adoption is None:
        return 0
    family = None if v.family == e['home'] else v.family
    return adoption.master_index.find_by_edid(
        b'HDPT', variant_edid(e['edid'], v.bucket, v.female, family))


def build_pnam_subs(rec: dict, race_edid: str, gender: str = 'Male',
                    writer=None) -> bytes:
    """Build PNAM[] subrecords for NPC_ head parts.

    Writes (in order):
      • A Fallout NPC's own head parts (beards, brows), and those its race wears
      • Hair HDPT  — the TES4 HAIR's, by race and gender
      • Eyes HDPT  — mapped from TES4 EYES FormID or race override;
        a child keeps its race's, the only ones its size

    A FaceGen face without hair names Skyrim's empty one, or the game expects the race's default and
    draws it black. See: docs/commentary/asset_convert_facegen.md#bald
    """
    subs = race_part_subs(rec)

    i = 0
    while part := get_formid(rec, f'HeadPart[{i}]'):
        subs += pack_formid_subrecord('PNAM', part)
        i += 1

    hair_fid = get_formid(rec, 'HNAM.Hair')
    if hair_fid:
        subs += pack_formid_subrecord('PNAM', _resolve_hair_part(
            rec, hair_fid, race_edid, gender, writer))
    elif rec.get('FGGS'):
        subs += pack_formid_subrecord('PNAM', _NO_HAIR)

    kind = fallout_race(get_formid(rec, 'RNAM.Race'))
    if kind and kind.vanilla == NORD_CHILD:
        return subs
    return subs + pack_formid_subrecord('PNAM', _resolve_eyes_hdpt(rec, race_edid, gender))


def _tint_layer(index: int, rgb: tuple, strength: int, preset: int = -1) -> bytes:
    """TINI, TINC, TINV and TIAS of one layer; preset -1 is an explicit color."""
    return (pack_subrecord('TINI', struct.pack('<H', index)) + pack_subrecord('TINC', struct.pack('<4B', *rgb, 0))
            + pack_subrecord('TINV', struct.pack('<I', strength)) + pack_subrecord('TIAS', struct.pack('<h', preset)))


def build_face_tail_subs(rec: dict, race_edid: str, gender: str, race: int, morphs=None, skin=None) -> bytes:
    """The trailing face subrecords of an NPC_ of output `race`: FTST, QNAM, NAM9, NAMA and its tint layers.

    `morphs` are a Morrowind NPC's measured sliders and `skin` its color; any
    other's face is baked. The body takes its color from the skin tone layer.
    These come after DOFT/SOFT/DPLT/CRIF in the record.
    """
    kind, options = fallout_race(race), face_options(race, gender == 'Female')
    age = max(npc_age(rec, gender), LINED_AGE if kind and kind.old else 0)
    texture = 0 if kind and any(kind.skin) else head_texture(race, gender == 'Female', age)
    rgb = tuple(skin or _skyrim_skin(rec, _pick_skin_tone(race_edid, gender), gender, race))
    subs = pack_formid_subrecord('FTST', texture) if texture else b''
    subs += pack_subrecord('QNAM', struct.pack('<3f', *(c / 255.0 for c in rgb)))
    subs += pack_subrecord('NAM9', struct.pack('<19f', *(morphs or [0.0] * 19)))
    subs += pack_subrecord('NAMA', struct.pack('<IiII', 0, 0, 0, 0))
    subs += _tint_layer(options.skin, rgb, _FULL)
    if kind and kind.dirty and options.dirt:
        dirt = options.dirt[(get_formid(rec, 'FormID') & 0x00FFFFFF) % len(options.dirt)]
        subs += _tint_layer(*dirt)
    return subs
