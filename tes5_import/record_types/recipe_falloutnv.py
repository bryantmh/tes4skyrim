"""FNV recipes as COBJ records, crafted in Skyrim's own crafting menu.

Each bench category is a keyword plus an invisible furniture a converted script
activates; the campfire is Skyrim's cooking pot.  A recipe with several outputs
creates a token item that swaps itself for them.

See: docs/commentary/tes5_import_recipes_falloutnv.md#benches
"""

import struct

from script_convert.pipeline import build_vmad_object_script

from ..base.conditions import convert_ctda
from ..base.owned_records import adopt_or_write, global_record
from ..base.text_reader import get_formid, get_int, get_str
from ..base.writer import (pack_formid_subrecord, pack_obnd, pack_record,
                           pack_string_subrecord, pack_subrecord)
from ..packages.aliases import master_records
from .common import common_header_subs, pack_keywords, prefix_path

#: Category EditorID (lower) shared with Skyrim: (CraftingCookpot, CraftingCookingPotInvisible).
_VANILLA_BENCHES = {'campfirerecipes': (0x000A5CB3, 0x0010BFE3)}

#: Vanilla CraftingTanningRackMarker's model, bounds and seat: the invisible bench of every other category.
_BENCH_MODEL = 'Furniture' + chr(92) + 'TanningRackMarker.nif'
_BENCH_BOUNDS = (-56, -10, -34, 56, 112, 120)
_BENCH_MNAM = 0x40000001

#: Skyrim.esm FurnitureForce3rdPerson, FurnitureSpecial, RaceToScale: on every vanilla bench.
_BENCH_KEYWORDS = (0x000A56D8, 0x0006E9C7, 0x000FD0E1)

#: WBDT: bench type Create Object, no skill.
_CREATE_OBJECT_WBDT = struct.pack('<Bb', 1, -1)

#: FNV condition function -> (global it reads instead, value): HasPerk is never true.
_UNCONVERTED = {449: ('TES4RecipePerk', 0.0)}

#: Skyrim GetGlobalValue, and the plain GetActorValue a skill requirement is written as.
_GET_GLOBAL_VALUE, _GET_ACTOR_VALUE = 74, 14

#: CTDA operator "greater than or equal".
_AT_LEAST = 0x60

#: Signatures an ingredient or output may be; anything else is not converted.
_CARRIABLE = ('MISC', 'AMMO', 'ALCH', 'WEAP', 'ARMO', 'BOOK', 'KEYM', 'LIGH')

#: This run's bench keyword by source category FormID.
_keywords: dict = {}

#: This run's stand-in global by FNV condition function.
_globals: dict = {}


def _categories(by_type: dict, master_export: dict) -> list:
    """[(own-space FormID, record)] of every bench category, masters' first."""
    rows = list(master_records(master_export, 'RCCT'))
    rows += [(get_formid(rec, 'FormID'), rec) for rec in by_type.get('RCCT', ())]
    return [(fid, rec) for fid, rec in rows if not get_int(rec, 'DATA.Subcategory') & 1]


def _furniture(fid: int, edid: str, name: str, keyword: int) -> bytes:
    """The invisible crafting furniture of one category."""
    subs = pack_string_subrecord('EDID', edid) + pack_obnd(*_BENCH_BOUNDS)
    subs += pack_string_subrecord('FULL', name) + pack_string_subrecord('MODL', _BENCH_MODEL)
    subs += pack_keywords((*_BENCH_KEYWORDS, keyword))
    subs += pack_subrecord('PNAM', bytes(4)) + pack_subrecord('FNAM', bytes(2))
    subs += pack_subrecord('MNAM', struct.pack('<I', _BENCH_MNAM)) + pack_subrecord('WBDT', _CREATE_OBJECT_WBDT)
    return pack_record('FURN', fid, 0, subs + pack_subrecord('FNPR', struct.pack('<HH', 1, 2)))


def _bench(writer, master_index, edid: str, name: str) -> tuple:
    """(keyword, furniture) of one category, a master's adopted."""
    if edid.lower() in _VANILLA_BENCHES:
        return _VANILLA_BENCHES[edid.lower()]
    kwd_edid, furn_edid = f'TES4Recipe{edid}', f'TES4Bench{edid}'
    keyword, _ = adopt_or_write(
        writer, master_index, 'KYWD', kwd_edid,
        lambda fid: pack_record('KYWD', fid, 0, pack_string_subrecord('EDID', kwd_edid)))
    furniture, _ = adopt_or_write(writer, master_index, 'FURN', furn_edid,
                                  lambda fid: _furniture(fid, furn_edid, name, keyword))
    return keyword, furniture


def create_recipe_benches(writer, master_index, by_type: dict, master_export: dict) -> dict:
    """Write each category's bench; returns {TES4Bench<category>: furniture FormID} for scripts."""
    _keywords.clear()
    _globals.clear()
    props = {}
    for fid, rec in _categories(by_type, master_export):
        edid = get_str(rec, 'EditorID')
        keyword, furniture = _bench(writer, master_index, edid, get_str(rec, 'FULL') or edid)
        _keywords[fid] = keyword
        props[f'TES4Bench{edid}'] = furniture
    for func, (edid, value) in _UNCONVERTED.items() if props else ():
        _globals[func], _ = adopt_or_write(writer, master_index, 'GLOB', edid,
                                           lambda fid, e=edid, v=value: global_record(fid, e, 's', v))
    return props


def _authored_condition(raw: bytes) -> 'bytes | None':
    """One authored recipe CTDA, a perk test read from its global."""
    func = struct.unpack_from('<H', raw, 8)[0]
    if func not in _globals:
        return convert_ctda(raw)
    return struct.pack('<B3x4sH2xIIIIi', raw[0], raw[4:8], _GET_GLOBAL_VALUE, _globals[func], 0, 0, 0, -1)


def _conditions(rec: dict) -> bytes:
    """The skill requirement (none for a skill with no equivalent), then the authored conditions."""
    level = get_int(rec, 'DATA.Level')
    skill = get_int(rec, 'DATA.Skill', -1)
    out = []
    if level > 0 and skill >= 0:
        out.append(convert_ctda(struct.pack('<B3xfH2xIIII', _AT_LEAST, level, _GET_ACTOR_VALUE, skill, 0, 0, 0)))
    out += [_authored_condition(bytes.fromhex(rec[f'Condition[{i}].Raw']))
            for i in range(get_int(rec, 'ConditionCount'))]
    return b''.join(pack_subrecord('CTDA', ctda) for ctda in out if ctda)


def _items(rec: dict, name: str) -> list:
    """[(item FormID, count)] of the recipe's `Ingredient` or `Output` list."""
    return [(get_formid(rec, f'{name}[{i}].Item'), get_int(rec, f'{name}[{i}].Count', 1))
            for i in range(get_int(rec, f'{name}Count'))]


def _bundle(writer, rec: dict, outputs: list, first: dict) -> int:
    """The token item standing for several outputs, shown with the first output's model."""
    fid = writer.derive_formid('RCPE_BUNDLE', rec['FormID'])
    vmad = build_vmad_object_script('TES4_RecipeBundle', {'Bundle': fid}, {
        'Items': ('objects', [item for item, _ in outputs]),
        'Counts': ('ints', [count for _, count in outputs])})
    shown = {key: value for key, value in first.items() if key not in ('EditorID', 'FormID')}
    shown['FULL'] = get_str(rec, 'FULL')
    subs = pack_string_subrecord('EDID', f"TES4Bundle{get_str(rec, 'EditorID')}")
    subs += pack_subrecord('VMAD', vmad) + common_header_subs(shown, obnd_sig='MISC')
    if get_str(first, 'Model.MODL'):
        subs += pack_string_subrecord('MODL', prefix_path(get_str(first, 'Model.MODL')))
    writer.add_record('MISC', pack_record('MISC', fid, 0, subs + pack_subrecord('DATA', struct.pack('<if', 0, 0.0))))
    return fid


def _cobj(writer, rec: dict, keyword: int, items: dict) -> bytes:
    """One RCPE as a COBJ."""
    ingredients, outputs = _items(rec, 'Ingredient'), _items(rec, 'Output')
    created, count = outputs[0]
    if len(outputs) > 1:
        created, count = _bundle(writer, rec, outputs, items.get(created, {})), 1
    subs = pack_string_subrecord('EDID', get_str(rec, 'EditorID'))
    subs += pack_subrecord('COCT', struct.pack('<I', len(ingredients)))
    subs += b''.join(pack_subrecord('CNTO', struct.pack('<Ii', item, n)) for item, n in ingredients)
    subs += _conditions(rec)
    subs += pack_formid_subrecord('CNAM', created) + pack_formid_subrecord('BNAM', keyword)
    return pack_record('COBJ', get_formid(rec, 'FormID'), 0, subs + pack_subrecord('NAM1', struct.pack('<H', count)))


def _carriable(by_type: dict, master_export: dict) -> dict:
    """{own-space FormID: record} of every converted record a recipe may name."""
    items = dict(master_records(master_export, *_CARRIABLE))
    items.update({get_formid(rec, 'FormID'): rec for sig in _CARRIABLE for rec in by_type.get(sig, ())})
    return items


def create_recipes(writer, by_type: dict, master_export: dict) -> None:
    """Write every RCPE's COBJ; one with no bench or an unconverted item is named and skipped."""
    recipes = by_type.get('RCPE', ())
    if not recipes:
        return
    items = _carriable(by_type, master_export)
    skipped = []
    for rec in recipes:
        keyword = _keywords.get(get_formid(rec, 'DATA.Category'))
        named = _items(rec, 'Ingredient') + _items(rec, 'Output')
        if keyword and _items(rec, 'Output') and all(item in items or not item >> 24 for item, _ in named):
            writer.add_record('COBJ', _cobj(writer, rec, keyword, items))
        else:
            skipped.append(get_str(rec, 'EditorID'))
    print(f'  Recipes: {len(recipes) - len(skipped)} COBJ'
          + (f'; skipped (no bench or unconverted item): {", ".join(skipped)}' if skipped else ''))
