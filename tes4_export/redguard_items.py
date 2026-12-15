"""Redguard's items (ITEM.INI) as records, one per index, so scripts and dialogue can name any of them.

Ported from TamrielMerge's RgItems.cs, permission granted: gold is Skyrim's gold, swords the weapons
(redguard_weapons), usable items ALCH, keys KEYM, books and papers BOOK (text: the description), the rest MISC.
See: docs/commentary/tes4_export_redguard.md#items
"""

import re
from dataclasses import replace

from .record_types.common import escape_value
from .redguard_nif import model_nif
from .redguard_script import sentence_case, title_case
from .redguard_weapons import ITEM_SCENE, model_stem

#: Item 2 is gold: the engine-fixed id every TES4 export's gold references (Skyrim's Gold001).
GOLD_INDEX, GOLD = 2, '0000000F'
#: The generic "I can't use this by itself" use script; any other makes the item usable.
NO_USE = 'INOUSE'
#: An inventory model is shrunk so its longest side is at most this (they are drawn large).
MAX_SIZE = 40
#: Items whose name tag is copied from another item: the name of each, by inventory model (TamrielMerge).
NAMES_BY_MODEL = {'ISIGNT': 'Tavern Sign', 'ISIGND': 'Dwarven Sign', 'IWANTED': 'Wanted Poster', 'IPLAN': 'Plans'}
#: Name words that make an item a book (the note words make it read as a note).
BOOK_WORDS = re.compile(r'\b(BOOK|JOURNAL|MAP|LETTER|PLANS|POSTER|SPELL|PARCHMENT|NOTE)\b')
#: TES4 BOOK DATA.Flags: a scroll (a note).
SCROLL = 0x01
#: Teaches no skill.
TEACHES_NOTHING = 255


def export_items(run, items: dict, weapons: dict, nouns: set) -> dict:
    """A record for every ITEM.INI index; {index: (FormID, EditorID)}."""
    out = {}
    for index, fields in sorted(items.items()):
        if index == GOLD_INDEX:
            out[index] = _gold(run, index, fields)
        elif index in weapons:
            out[index] = (weapons[index], _edid_of(run, weapons[index]))
        else:
            out[index] = _make_item(run, index, fields, nouns)
    return out


def _gold(run, index: int, fields: dict) -> tuple:
    """Gold as Oblivion.esm writes it, MISC Gold001 at the engine-fixed id, so references and scripts naming it reach
    Skyrim's gold."""
    run.taken.add(GOLD)
    name = item_name(run.library.rtx_entries(), index, fields)
    run.out['MISC'].append((GOLD, ['EditorID=Gold001', f'FULL={escape_value(name)}', *_model_lines(run, index, fields),
                                   'DATA.Value=1', 'DATA.Weight=0.0']))
    return GOLD, 'Gold001'


def _edid_of(run, fid: str) -> str:
    """The EditorID of a WEAP already made."""
    lines = next(lines for f, lines in run.out['WEAP'] if f == fid)
    return next(ln.split('=', 1)[1] for ln in lines if ln.startswith('EditorID='))


def item_name(rtx: dict, index: int, fields: dict) -> str:
    """An item's display name: the fixed name for a copied tag, else its RTX name tag in title case."""
    fixed = NAMES_BY_MODEL.get(model_stem(fields.get('inventory_object_file', '')))
    if fixed:
        return fixed
    return title_case(_rtx_text(rtx, fields.get('name', '')) or f'Item {index}')


def _rtx_text(rtx: dict, tag: str):
    """An RTX entry's text by a tag ITEM.INI may write in another case ("?xPI" is "?xpi")."""
    if tag in rtx:
        return rtx[tag].text
    return next((e.text for t, e in rtx.items() if t.lower() == tag.lower()), None) if len(tag) == 4 else None


def _make_item(run, index: int, fields: dict, nouns: set) -> tuple:
    """The item's record by kind; (FormID, EditorID)."""
    rtx = run.library.rtx_entries()
    name = item_name(rtx, index, fields)
    description = sentence_case(_rtx_text(rtx, fields.get('description', '')) or '', nouns)
    edid = f'RGItem{index:02d}{re.sub(r"[^A-Za-z0-9]", "", name)}'
    usable = fields.get('use_script', '').upper() not in ('', NO_USE)
    fid = run.form_id(f'item:{index}')
    lines = [f'EditorID={edid}', f'FULL={escape_value(name)}'] + _model_lines(run, index, fields)
    upper = name.upper()
    if usable:
        run.out['ALCH'].append((fid, lines + ['DATA.Weight=0.5', 'ENIT.Value=0', 'ENIT.Flags=1', 'EffectCount=0']))
    elif 'KEY' in upper:
        run.out['KEYM'].append((fid, lines + ['DATA.Value=0', 'DATA.Weight=0.1']))
    elif BOOK_WORDS.search(upper) or 'IBOOK' in fields.get('inventory_object_file', '').upper():
        note = not ('BOOK' in upper or 'JOURNAL' in upper)
        text = f'<p align="center">{name}</p><br><br>{description}' if description else name
        run.out['BOOK'].append((fid, lines + [f'DESC={escape_value(text)}', f'DATA.Flags={SCROLL if note else 0}',
                                              f'DATA.Teaches={TEACHES_NOTHING}', 'DATA.Value=0', 'DATA.Weight=0.5']))
    else:
        run.out['MISC'].append((fid, lines + ['DATA.Value=0', 'DATA.Weight=0.5']))
    return fid, edid


def _model_lines(run, index: int, fields: dict) -> list:
    """Model.MODL of the item's game model, else its inventory model shrunk to MAX_SIZE; [] when it has neither."""
    for key, shrink in (('game_object_file', False), ('inventory_object_file', True)):
        stem = model_stem(fields.get(key, ''))
        model = run.library.model(ITEM_SCENE, stem) if stem else None
        if model is None or not model.vertices:
            continue
        if shrink:
            longest = max(max(v[k] for v in model.vertices) - min(v[k] for v in model.vertices) for k in range(3))
            if longest > MAX_SIZE:
                model = replace(model, vertices=[tuple(c * MAX_SIZE / longest for c in v) for v in model.vertices])
        rel = f'items\\rgitem{index:02d}.nif'
        path = run.meshes / 'items' / f'rgitem{index:02d}.nif'
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(model_nif(model, path.stem, ITEM_SCENE, run.textures))
        return [f'Model.MODL={escape_value(rel)}']
    return []
