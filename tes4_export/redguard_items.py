"""Redguard's items (ITEM.INI) as records, one per index, so scripts and dialogue can name any of them.

Ported from TamrielMerge's RgItems.cs, permission granted: gold is Skyrim's gold, swords the weapons
(redguard_weapons), reagents INGR (redguard_ingredients.json), Ectoplasm and the torch Skyrim's own, usable items ALCH,
keys KEYM, books and papers BOOK (text: the description), the rest MISC.
See: docs/commentary/tes4_export_redguard.md#items
"""

import json
import re
from collections import Counter
from pathlib import Path

from .record_types.common import escape_value
from .redguard_item_art import item_model
from .redguard_nif import model_nif, model_shapes, nif_bytes
from .redguard_script import sentence_case, title_case
from .redguard_weapons import ITEM_SCENE, model_stem

#: Item 2 is gold: the engine-fixed id every TES4 export's gold references (Skyrim's Gold001).
GOLD_INDEX, GOLD, GOLD_NAME = 2, '0000000F', 'Gold001'
#: The generic "I can't use this by itself" use script; any other makes the item usable.
NO_USE = 'INOUSE'
#: Items whose name tag is copied from another item: the name of each, by inventory model (TamrielMerge).
NAMES_BY_MODEL = {'ISIGNT': 'Tavern Sign', 'ISIGND': 'Dwarven Sign', 'IWANTED': 'Wanted Poster', 'IPLAN': 'Plans'}
#: Name words that make an item a book (the note words make it read as a note).
BOOK_WORDS = re.compile(r'\b(BOOK|JOURNAL|MAP|LETTER|PLANS|POSTER|SPELL|PARCHMENT|NOTE)\b')
#: TES4 BOOK DATA.Flags: a scroll (a note).
SCROLL = 0x01
#: The items Skyrim's alchemy takes: their effects and values, and the ones that are Skyrim's own ingredient.
REAGENTS = json.loads(Path(__file__).with_name('redguard_ingredients.json').read_text(encoding='utf-8'))
#: Skyrim.esm forms by EditorID.
SKYRIM_ITEMS = json.loads(Path(__file__).with_name('redguard_skyrim_items.json').read_text(encoding='utf-8'))
#: The items that are a Skyrim.esm form, by index. The torch: one lights fires with it in hand, as only a LIGH is held.
SKYRIM_OWN = {**REAGENTS['skyrim'], '45': 'Torch01'}
#: What the Examine view says of an item with more to it than its description (the engine's own list).
SEQUENCES = {36: ('cibe', 'cibl'), 53: tuple(f'iij{n}' for n in range(2, 9)), 55: ('cikj', *(f'ny{n:02d}' for n in range(1, 12)))}
#: The scene all the reagents N'Gasta asks for stand in.
REAGENT_SCENE = 'NECRTOWR'
#: Teaches no skill.
TEACHES_NOTHING = 255


def export_items(run, items: dict, weapons: dict, nouns: set) -> dict:
    """A record for every ITEM.INI index; {index: (FormID, EditorID)}."""
    out, names = {}, item_names(run.library.rtx_entries(), items)
    for index, fields in sorted(items.items()):
        if index == GOLD_INDEX:
            out[index] = _gold(run, index, fields)
        elif index in weapons:
            out[index] = (weapons[index], _edid_of(run, weapons[index]))
        elif str(index) in SKYRIM_OWN:
            edid = SKYRIM_OWN[str(index)]
            out[index] = (f'Skyrim:{SKYRIM_ITEMS[edid]}', edid)
        else:
            out[index] = _make_item(run, index, fields, nouns, names[index])
    return out


def _gold(run, index: int, fields: dict) -> tuple:
    """Gold as Oblivion.esm writes it, MISC Gold001 at the engine-fixed id, so references and scripts naming it reach
    Skyrim's gold; Oblivion.esm's own when it is a master."""
    run.taken.add(GOLD)
    name = item_name(run.library.rtx_entries(), index, fields)
    if not run.masters:
        run.out['MISC'].append((GOLD, [f'EditorID={GOLD_NAME}', f'FULL={escape_value(name)}', *_model_lines(run, index, fields),
                                       'DATA.Value=1', 'DATA.Weight=0.0']))
    return GOLD, GOLD_NAME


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


def item_names(rtx: dict, items: dict) -> dict:
    """{index: display name}; items of one name that Redguard's descriptions tell apart get the words after it there:
    "Rune (with 2 lines on it)", "Glass Vial (filled with a golden elixir)"."""
    names = {index: item_name(rtx, index, fields) for index, fields in items.items()}
    said = {index: _rtx_text(rtx, fields.get('description', '')) or '' for index, fields in items.items()}
    for name in {n for n, count in Counter(names.values()).items() if count > 1}:
        alike = [index for index in names if names[index] == name]
        if len({said[index] for index in alike}) == 1:
            continue
        for index in alike:
            words = re.fullmatch(rf'AN? (?:\w+ )?{re.escape(name)}\W+(\w.*?)\W*', said[index], re.IGNORECASE)
            names[index] += f' ({words[1].lower()})' if words else ''
    return names


def _rtx_text(rtx: dict, tag: str):
    """An RTX entry's text by a tag ITEM.INI may write in another case ("?xPI" is "?xpi")."""
    if tag in rtx:
        return rtx[tag].text
    return next((e.text for t, e in rtx.items() if t.lower() == tag.lower()), None) if len(tag) == 4 else None


def description_tags(rtx: dict, index: int, fields: dict) -> list:
    """The RTX tags of what Cyrus reads or says as he examines an item, in order."""
    known = {tag.lower(): tag for tag in rtx}
    return [known[tag.lower()] for tag in SEQUENCES.get(index, (fields.get('description', ''),)) if tag.lower() in known]


def _make_item(run, index: int, fields: dict, nouns: set, shown: str) -> tuple:
    """The item's record by kind, named `shown` to the player; (FormID, EditorID)."""
    rtx = run.library.rtx_entries()
    name = item_name(rtx, index, fields)
    description = '<br><br>'.join(sentence_case(rtx[tag].text, nouns) for tag in description_tags(rtx, index, fields))
    edid = f'RGItem{index:02d}{re.sub(r"[^A-Za-z0-9]", "", name)}'
    usable = fields.get('use_script', '').upper() not in ('', NO_USE)
    fid = run.form_id(f'item:{index}')
    lines = [f'EditorID={edid}', f'FULL={escape_value(shown)}'] + _model_lines(run, index, fields)
    upper = name.upper()
    if str(index) in REAGENTS['ingredients']:
        run.out['INGR'].append((fid, lines + _reagent_lines(REAGENTS['ingredients'][str(index)])))
    elif usable:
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


def export_reagents(run) -> None:
    """An INGR for each thing that stands about as an ingredient and is no item of ITEM.INI, its mesh written."""
    palette = run.library.scene_palette(REAGENT_SCENE)
    for stem, reagent in REAGENTS['placed'].items():
        model = run.library.model(REAGENT_SCENE, stem.upper())
        rel = run.write_mesh(f'items\\{stem}.nif', nif_bytes(model_shapes(model, palette, run.textures, 'RGItem')))
        run.out['INGR'].append((run.form_id(f'ingr:placed:{stem}'), [
            f'EditorID=RG{re.sub(r"[^A-Za-z]", "", reagent["name"])}', f'FULL={escape_value(reagent["name"])}',
            f'Model.MODL={escape_value(rel)}', *_reagent_lines(reagent)]))


def form_number(fid: str) -> int:
    """An item's FormID as a condition holds it: a Skyrim.esm form at index FF, the one before this file's own."""
    return 0xFF000000 | int(fid[7:], 16) if fid.startswith('Skyrim:') else int(fid, 16)


def _reagent_lines(reagent: dict) -> list:
    """The value and the four alchemy effects of a reagent, and Skyrim's mesh for one Redguard has none for."""
    lines = [f'DATA.Value={reagent["value"]}', f'DATA.Weight={reagent.get("weight", 0.5)}', 'ENIT.Flags=0',
             f'EffectCount={len(reagent["effects"])}']
    if 'model' in reagent:
        lines.append(f'Skyrim.GroundModel={escape_value(reagent["model"])}')
    for i, name in enumerate(reagent['effects']):
        form, magnitude, duration = REAGENTS['effects'][name]
        lines += [f'Effect[{i}].EFID=Skyrim:{form}', f'Effect[{i}].Magnitude={magnitude}', f'Effect[{i}].Area=0',
                  f'Effect[{i}].Duration={duration}']
    return lines


def _model_lines(run, index: int, fields: dict) -> list:
    """Model.MODL of the item's one model (redguard_item_art); [] when it has none."""
    model = item_model(run.library, index, fields)
    if model is None:
        return []
    rel = run.write_mesh(f'items\\rgitem{index:02d}.nif', model_nif(model, ITEM_SCENE, run.textures))
    return [f'Model.MODL={escape_value(rel)}']
