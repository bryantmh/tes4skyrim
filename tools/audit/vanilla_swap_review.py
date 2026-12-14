"""Find vanilla Skyrim stand-ins for converted creatures, food, drink, plants, items and statics; write a review page.

Usage:
    python -m tools.audit.vanilla_swap_review -f Oblivion.esm [-f Morrowind.esm ...] [--out temp/vanilla_swap]
        [--kinds creature,ingredient,potion,flora,item,static] [--size 200] [--no-render]

Candidates come from names (see `match_quality`), UESP's cross-game pairs, for creatures the folder table in
`tes5_import.actors.vanilla_creature_swap`, and for Morrowind statics shared object words (`vanilla_swap_statics`). Each card renders the vanilla model (left) beside the source model
(right) at one scale and reports both bounds; `index.html` records approve/deny decisions as a JSON download,
and `candidates.json` keeps every card's records for building the curated table.
See: docs/plans/vanilla_swaps.md#review-page
"""

import argparse
import hashlib
import json
import os
import re
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from asset_convert.nif.sse_nif import read_nif
from asset_convert.sources import source_files
from asset_convert.sources.bsa_extract import read_bsa_files
from asset_convert.sources.skyrim_assets import find_skyrim_data, get_asset_bytes
from asset_convert.ui.skyrim_skills import parse_strings
from core.skyrim_language import language
from output_layout import asset_root, record_dir
from tes5_import.actors.vanilla_creature_swap import resolve as table_swap
from tes5_import.base.text_reader import parse_export_file
from tools.audit.vanilla_swap_records import all_values, card, first, global_id, header_masters, text
from tools.audit.vanilla_swap_statics import static_cards, static_pool
from tools.nif.nif_render import (BACKGROUND, camera_extent, collect_shapes, index_textures, load_shapes, render_masked,
                                  texture_keys)

ROOT = Path(__file__).resolve().parents[2]
VANILLA = ('Skyrim.esm', 'Dawnguard.esm', 'Dragonborn.esm')
VANILLA_SIGS = ('INGR', 'ALCH', 'MISC', 'SLGM', 'FLOR', 'TREE', 'NPC_', 'RACE', 'ARMO', 'ARMA', 'TXST')
KINDS = ('creature', 'ingredient', 'potion', 'flora', 'item', 'static')
#: UESP's cross-game equivalences, from `tools/generators/gen_uesp_cross_game_pairs.py`.
UESP_PAIRS = Path(__file__).with_name('uesp_cross_game_pairs.json')
#: Match qualities, weakest first: close name, UESP's cross-game link, the same name.
QUALITY_ORDER = ('', '~', 'uesp', '=')
#: The curated verdict per card key: {"verdict": "approve"|"deny", "why": text}, shown as each card's suggestion.
VERDICTS = Path(__file__).with_name('vanilla_swap_verdicts.json')
YAWS = (200.0, 290.0)
#: Words that decorate a name without naming the thing: "Fly Amanita Cap" is "Fly Amanita".
DECOR = frozenset('cap sprig grain leaf leave leaves petal flower of the a piece wedge slice loaf pod seed stalk '
                  'root bulb lump chunk bunch fresh plant pulp nectar bloom core ore'.split())
#: Words that only qualify: a match sharing nothing else is no match ("Silver Bowl" is not "Silver Jug").
QUALIFIERS = frozenset('silver gold golden metal clay tan pewter ceramic stone wooden red green blue black white '
                       'yellow purple small large giant old flawed flawless common raw cooked ancient'.split())
#: The same thing under another name: compact source name -> compact vanilla name.
ALIASES = {'mutton': 'leggoat', 'houndmeat': 'dogmeat', 'rawebony': 'ebony'}


# ---------------------------------------------------------------------------
# Names
# ---------------------------------------------------------------------------

def _words(name: str) -> list:
    """Lowercase singular words of `name`, possessives and decorations dropped."""
    out = []
    for w in re.findall(r'[a-z]+', name.lower().replace("'s", '')):
        stem = w[:-1] if len(w) > 3 and w.endswith('s') and not w.endswith('ss') else w
        if w not in DECOR and stem not in DECOR:
            out.append(stem)
    return out


def name_key(name: str) -> tuple:
    """(word set, the words run together) of `name`: what two names must share to match."""
    words = _words(name)
    return frozenset(words), ''.join(words)


def match_quality(src: tuple, van: tuple, aliases=frozenset()) -> str:
    """'=' for the same name, 'uesp' for a UESP cross-game pair in `aliases` ({(source, vanilla) run together}),
    '~' for the source name plus one word (or the vanilla one plus a qualifier), else ''.

    A name of qualifiers alone matches nothing.
    """
    (sw, sc), (vw, vc) = src, van
    if not sw - QUALIFIERS or not vw - QUALIFIERS:
        return ''
    if sw == vw or sc == vc or ALIASES.get(sc) == vc:
        return '='
    if (sc, vc) in aliases:
        return 'uesp'
    if vw < sw and len(sw - vw) == 1:
        return '~'
    return '~' if sw < vw and vw - sw <= QUALIFIERS and len(vw - sw) == 1 else ''


# ---------------------------------------------------------------------------
# Vanilla records
# ---------------------------------------------------------------------------

def load_strings(master: str) -> dict:
    """{string id: text} of a vanilla master's FULL names, in the install's language."""
    raw = get_asset_bytes(f'strings\\{master[:-4].lower()}_{language()}.strings')
    return parse_strings(raw, False) if raw else {}


def load_vanilla() -> dict:
    """{global id: record} of every needed record of the vanilla masters; each gains `_gid`, `_master`, `_name`."""
    out = {}
    for master in VANILLA:
        dump = ROOT / 'references' / master
        masters, strings = header_masters(dump), load_strings(master)
        for sig in VANILLA_SIGS:
            path = dump / f'{sig}.txt'
            for rec in parse_export_file(str(path)) if path.is_file() else []:
                full = str(rec.get('FULL', ''))
                rec['_name'] = strings.get(int(full[8:], 16), '') if full.startswith('LSTRING:') else full
                rec['_gid'] = global_id(rec['FormID'], masters, master)
                rec['_master'], rec['_masters'] = master, masters
                out[rec['_gid']] = rec
    return out


def ref(rec: dict, key: str) -> str:
    """The global id a vanilla record's FormID field names, or ''."""
    value = first(rec.get(key, ''))
    return global_id(value, rec['_masters'], rec['_master']) if value else ''


def by_sig(vanilla: dict, *sigs) -> list:
    """Vanilla records of these signatures."""
    return [r for r in vanilla.values() if r['Signature'] in sigs]


# ---------------------------------------------------------------------------
# Source records
# ---------------------------------------------------------------------------

def load_source(plugin: str) -> dict:
    """{signature: [record]} of the plugin's export for the types candidates come from."""
    export = record_dir(ROOT / 'export', plugin)
    out = {}
    for sig in ('INGR', 'ALCH', 'MISC', 'SLGM', 'FLOR', 'CONT', 'CREA', 'LVLI', 'STAT', 'LIGH'):
        path = export / f'{sig}.txt'
        out[sig] = parse_export_file(str(path)) if path.is_file() else []
    return out


@lru_cache(maxsize=None)
def source_roots(plugin: str) -> list:
    """Export folders a model resolves under: the plugin's, then every other one with meshes (hybrid borrows)."""
    export = ROOT / 'export'
    own = Path(asset_root(export, plugin))
    return [own] + sorted(p for p in export.iterdir() if p != own and source_files.is_dir(p / 'meshes'))


def find_file(rel: str, roots: list, top: str) -> str:
    """The first `roots/<top>/rel` that exists (a real file or its source), as a string, or ''."""
    rel = rel.replace('\\', '/').lstrip('/')
    for root in roots:
        path = root / top / rel
        if source_files.exists(path):
            return str(path)
    return ''


# ---------------------------------------------------------------------------
# Candidates
# ---------------------------------------------------------------------------

def item_matches(src_recs: list, vanilla_items: list, aliases=frozenset()) -> list:
    """[(quality, vanilla record)] for source records sharing one model: the exact or UESP matches, else close ones."""
    keys = {name_key(r.get('FULL', '')) for r in src_recs}
    found = []
    for v in vanilla_items:
        q = max((match_quality(k, v['_key'], aliases) for k in keys), key=QUALITY_ORDER.index, default='')
        if q:
            found.append((q, v))
    exact = [qv for qv in found if qv[0] in ('=', 'uesp')]
    return exact or found


def model_cards(kind, plugin, groups, vanilla_items, aliases=frozenset(), per_source=3) -> list:
    """Cards pairing each source model (records grouped by it) with up to `per_source` vanilla models."""
    cards = []
    for model, recs in sorted(groups.items()):
        by_model = {}
        for q, v in item_matches(recs, vanilla_items, aliases):
            by_model.setdefault(text(v.get('MODL', '')).lower(), (q, v))
        for vmodel, (q, v) in list(by_model.items())[:per_source]:
            if vmodel:
                cards.append(card(kind, plugin, [v], recs, text(v['MODL']), model, q))
                cards[-1]['matched'] = sorted({r.get('FULL', '') for r in recs
                                               if match_quality(name_key(r.get('FULL', '')), v['_key'], aliases) == q})
    return cards


def group_by_model(recs: list) -> dict:
    """{model path: [record]} of named records with a model."""
    groups = defaultdict(list)
    for r in recs:
        model = text(r.get('Model.MODL', ''))
        if model and r.get('FULL'):
            groups[model].append(r)
    return groups


def item_cards(plugin, src, vanilla, aliases) -> dict:
    """{kind: cards} for ingredients, potions (food and drink are either type in every game) and items.

    Ingredients also match vanilla MISC (Morrowind's Netch Leather is Dragonborn's crafting item).
    """
    edible = by_sig(vanilla, 'INGR', 'ALCH')
    return {'ingredient': model_cards('ingredient', plugin, group_by_model(src['INGR']),
                                      edible + by_sig(vanilla, 'MISC'), aliases),
            'potion': model_cards('potion', plugin, group_by_model(src['ALCH']), edible, aliases),
            'item': model_cards('item', plugin, group_by_model(src['MISC'] + src['SLGM']),
                                by_sig(vanilla, 'MISC', 'SLGM', 'INGR'), aliases)}


def yielded(fid: str, ingr_by_id: dict, lists: dict):
    """The ingredient a container item gives: itself, or the first entry of the leveled list it names."""
    if fid in lists:
        fid = first(lists[fid].get('Entry[0].FormID', ''))
    return ingr_by_id.get(fid)


def flora_ingredient(rec: dict, ingr_by_id: dict, lists: dict):
    """The ingredient a source plant yields: FLOR PFIG, or a respawning container holding only ingredients."""
    if rec['Signature'] == 'FLOR':
        return ingr_by_id.get(first(rec.get('PFIG', '')))
    if not int(rec.get('DATA.Flags', 0)) & 2:
        return None
    items = [yielded(first(rec.get(f'Item[{i}].FormID', '')), ingr_by_id, lists)
             for i in range(int(rec.get('ItemCount', 0)))]
    return items[0] if items and all(items) else None


def flora_cards(plugin, src, vanilla, aliases) -> list:
    """Cards pairing each source plant model with vanilla plants yielding a matched ingredient, or named alike."""
    ingr_by_id = {r['FormID']: r for r in src['INGR']}
    lists = {r['FormID']: r for r in src['LVLI']}
    vflora = by_sig(vanilla, 'FLOR', 'TREE')
    yields = defaultdict(list)
    for f in vflora:
        yields[ref(f, 'PFIG')].append(f)
    ingredients = by_sig(vanilla, 'INGR', 'ALCH')
    groups = defaultdict(list)
    for rec in src['FLOR'] + src['CONT']:
        ingr = flora_ingredient(rec, ingr_by_id, lists)
        if ingr is not None and text(rec.get('Model.MODL', '')):
            groups[text(rec['Model.MODL'])].append((rec, ingr))
    cards = []
    for model, pairs in sorted(groups.items()):
        recs = [p[0] for p in pairs]
        plants = [f for _q, v in item_matches([p[1] for p in pairs], ingredients, aliases)
                  for f in yields[v['_gid']]]
        plants += [v for _q, v in item_matches(recs, vflora, aliases)]
        cards += model_cards('flora', plugin, {model: recs}, list({p['_gid']: p for p in plants}.values()), aliases)
    return cards


# ---------------------------------------------------------------------------
# Creatures
# ---------------------------------------------------------------------------

def is_creature_race(race: dict) -> bool:
    """False for a playable or child race (DATA flags at byte 32, bits 0 and 2) or one on the human skeleton."""
    raw = str(race.get('DATA.hex', ''))
    if len(raw) >= 72 and int.from_bytes(bytes.fromhex(raw[64:72]), 'little') & 0x5:
        return False
    return not skeleton(race).startswith('actors\\character\\')


def own_race_npcs(vanilla: dict) -> list:
    """[(npc, race)] of vanilla NPC_ on creature races whose race is their own, not a traits template's."""
    out = []
    for npc in by_sig(vanilla, 'NPC_'):
        race = vanilla.get(ref(npc, 'RNAM'))
        uses_traits = npc.get('TPLT') and int(first(npc.get('ACBS.TemplateFlags', '0')), 16) & 1
        if race is not None and not uses_traits and is_creature_race(race):
            out.append((npc, race))
    return out


def alternate_textures(arma: dict, key: str, vanilla: dict) -> dict:
    """{shape name lower: diffuse} from an armature's alternate-texture list (`MO2S`/`MO3S`)."""
    raw, out, pos = bytes.fromhex(str(arma.get(f'{key}.hex', ''))), {}, 4
    for _ in range(int.from_bytes(raw[:4], 'little') if raw else 0):
        size = int.from_bytes(raw[pos:pos + 4], 'little')
        name, fid = raw[pos + 4:pos + 4 + size].decode('latin-1'), int.from_bytes(raw[pos + 4 + size:pos + 8 + size],
                                                                                   'little')
        tex = vanilla.get(global_id(f'{fid:08X}', arma['_masters'], arma['_master']), {}).get('TX00', '')
        if tex:
            out[name.lower()] = text(tex)
        pos += size + 12
    return out


def skin_armatures(skin: dict, race: dict, vanilla: dict) -> list:
    """The armatures of a skin record that dress this race (its own race or an additional race)."""
    out = []
    for arma_value in all_values(skin, 'MODL'):
        arma = vanilla.get(global_id(arma_value, skin['_masters'], skin['_master']))
        if arma is not None and race['_gid'] in {ref(arma, 'RNAM')} | {
                global_id(v, arma['_masters'], arma['_master']) for v in all_values(arma, 'MODL')}:
            out.append(arma)
    return out


def skin_looks(armas: list, vanilla: dict) -> list:
    """[(models '|'-joined, textures, gender)] of a skin's armatures drawn together; 'male+female' when alike.

    A female look falls back to an armature's male model; it is listed only when some armature has its own.
    """
    looks = []
    for model, alts, gender in (('MOD2', 'MO2S', 'male'), ('MOD3', 'MO3S', 'female')):
        own = [a for a in armas if a.get(model)]
        if gender == 'female' and not own:
            break
        parts = [a.get(model) or a.get('MOD2') for a in armas if a.get(model) or a.get('MOD2')]
        textures = {k: t for a in armas for k, t in alternate_textures(a, alts if a.get(model) else 'MO2S',
                                                                        vanilla).items()}
        looks.append(('|'.join(text(p) for p in parts), textures, gender))
    if len(looks) == 2 and looks[0][:2] == looks[1][:2]:
        return [(looks[0][0], looks[0][1], 'male+female')]
    return [look for look in looks if look[0]]


def race_variants(race: dict, skins: set, vanilla: dict) -> list:
    """Each way the race can look: {model, textures, race, skin, label} per skin and gender, armatures combined."""
    out = []
    for skin in sorted(skins):
        armas = skin_armatures(vanilla.get(skin, {'_masters': [], '_master': ''}), race, vanilla)
        for model, textures, gender in skin_looks(armas, vanilla):
            out.append({'model': model, 'race': race, 'skin': skin, 'textures': textures,
                        'label': f"{vanilla[skin].get('EditorID', '')} / {race.get('EditorID', '')} / {gender}"})
    return out


def creature_families(vanilla: dict) -> tuple:
    """({name key: race gids}, {race gid: variants}, {race gid: name words}) by NPCs owning their race.

    Skins come only from non-unique NPCs.
    """
    names, skins, words, called = defaultdict(set), defaultdict(set), defaultdict(set), defaultdict(Counter)
    for npc, race in own_race_npcs(vanilla):
        skin = ref(npc, 'WNAM') or ref(race, 'WNAM')
        if npc['_name']:
            names[name_key(npc['_name'])].add(race['_gid'])
            words[race['_gid']] |= name_key(npc['_name'])[0] - QUALIFIERS
            called[race['_gid'], skin][npc['_name']] += 1
        if not int(first(npc.get('ACBS.Flags', '0')), 16) & 0x20:
            skins[race['_gid']].add(skin)
    variants = {gid: race_variants(vanilla[gid], found - {''}, vanilla) for gid, found in skins.items()}
    for gid, found in variants.items():
        for v in found:
            named = called.get((gid, v['skin']))
            v['name'] = named.most_common(1)[0][0] if named else vanilla[gid]['_name']
    return names, variants, words


def skeleton(race: dict) -> str:
    """The race's male skeleton path, lowercase."""
    return text(race.get('ANAM', '')).lower()


def family(matched: set, variants: dict, words: dict, called: set) -> list:
    """Each matched race's variants, plus those of races sharing its mesh or skeleton and a word of its name.

    The word is one the source creature is `called` that a matched race's NPCs also use ("troll"), which keeps
    other species off a shared skeleton. One variant per (mesh, textures), matched races first.
    """
    mine = [v for gid in matched for v in variants.get(gid, [])]
    meshes = {m for v in mine for m in v['model'].lower().split('|')}
    skeletons = {skeleton(v['race']) for v in mine}
    named = set().union(*(words[gid] for gid in matched)) & called if matched else set()
    found = {}
    for gid in sorted(variants, key=lambda g: g not in matched):
        for v in variants[gid] if gid in matched or words[gid] & named else []:
            if meshes & set(v['model'].lower().split('|')) or skeleton(v['race']) in skeletons:
                found.setdefault((v['model'].lower(), tuple(sorted(v['textures'].items()))), v)
    return list(found.values())


def creature_parts(rec: dict) -> str:
    """The source creature's skeleton then body parts, '|'-joined; or its single Morrowind model."""
    skeleton = text(rec.get('Model.MODL', '')).replace('\\', '/')
    folder = os.path.dirname(skeleton)
    parts = all_values(rec, 'NIFZ') or [rec.get(f'NIFZ[{i}]', '') for i in range(int(rec.get('NIFZCount', 0)))]
    joined = '|'.join(f'{folder}/{p}' for p in parts if p)
    return f'{skeleton}|{joined}' if joined else text(rec.get('MorrowindModel', ''))


def matched_races(recs: list, names: dict, aliases=frozenset()) -> tuple:
    """(race gids, quality) one look's records name: exact names, else UESP's, else the source name plus one word,
    else the table."""
    found = defaultdict(set)
    for rec in recs:
        key = name_key(rec.get('FULL', ''))
        for vkey, gids in names.items():
            found[match_quality(key, vkey, aliases)] |= gids
        folder = Path(text(rec.get('Model.MODL', '')).replace('\\', '/')).parent.name
        swap = table_swap(rec.get('EditorID', ''), folder, allow_near=False)
        if swap is not None:
            found['table'].add(f'Skyrim.esm:{swap.race & 0xFFFFFF:06X}')
    quality = next((q for q in ('=', 'uesp', '~', 'table') if found[q]), '')
    return found[quality] if quality else set(), quality


def creature_cards(plugin, src, vanilla, families, aliases) -> list:
    """One card per (source look, vanilla variant of a matched family); `rank_variants` orders each look's variants."""
    names, variants, words = families
    looks = defaultdict(list)
    for rec in src['CREA']:
        looks[creature_parts(rec).lower()].append(rec)
    cards = []
    for parts, recs in sorted(looks.items()):
        gids, quality = matched_races(recs, names, aliases)
        called = set().union(*(name_key(r.get('FULL', ''))[0] for r in recs)) - QUALIFIERS
        for v in family(gids, variants, words, called) if parts else []:
            c = card('creature', plugin, [v['race']], recs, v['model'], parts, quality)
            c.update(vanilla=f"{v['label']} (NPC name: {v['name']})",
                     vanilla_textures=v['textures'], look=f'{plugin}:{parts.lower()}')
            c['key'] += '>' + v['label'].lower()
            cards.append(c)
    return cards


# ---------------------------------------------------------------------------
# Assets
# ---------------------------------------------------------------------------

def fetch_vanilla(rels: set, cache: Path, pattern: str) -> None:
    """Copy each missing data-relative file in `rels` out of the install's BSAs matching `pattern` into `cache`."""
    wanted = {r.lower().replace('/', '\\') for r in rels if not (cache / r.replace('\\', '/')).is_file()}
    data = find_skyrim_data()
    for bsa in sorted(Path(data).glob(pattern)) if wanted and data else []:
        for path, raw in read_bsa_files(str(bsa), wanted).items():
            out = cache / path.replace('\\', '/')
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(raw)
            wanted.discard(path)


def vanilla_mesh(rel: str, cache: Path) -> str:
    """A vanilla mesh on disk: the reference extraction, else the review cache; '' when neither has it."""
    rel = 'meshes/' + rel.replace('\\', '/').lstrip('/')
    for path in (ROOT / 'references' / 'Skyrim Meshes' / rel, cache / rel):
        if path.is_file():
            return str(path)
    return ''


def mesh_textures(path: str) -> set:
    """Data-relative texture paths the shapes of one NIF name."""
    out = set()
    try:
        data = read_nif(path)
    except Exception:
        return out
    for shape in collect_shapes(data):
        if shape[3]:
            out.add('textures\\' + texture_keys(shape[3])[0].replace('/', '\\') + os.path.splitext(shape[3])[1])
    return out


def stage_vanilla(cards: list, cache: Path) -> None:
    """Resolve every card's vanilla models to files, extracting meshes and their textures into `cache`."""
    rels = {m for c in cards for m in c['vanilla_model'].split('|')}
    missing = {'meshes\\' + r for r in rels if not vanilla_mesh(r, cache)}
    fetch_vanilla(missing, cache, 'Skyrim - Meshes*.bsa')
    for c in cards:
        c['vanilla_files'] = '|'.join(filter(None, (vanilla_mesh(m, cache) for m in c['vanilla_model'].split('|'))))
    textures = {'textures\\' + t for c in cards for t in c.get('vanilla_textures', {}).values()}
    for path in {p for c in cards for p in c['vanilla_files'].split('|') if p}:
        textures |= mesh_textures(path)
    fetch_vanilla(textures, cache, 'Skyrim - Textures*.bsa')


def stage_source(cards: list) -> None:
    """Resolve every card's source models to files under the plugin's export."""
    for c in cards:
        roots = source_roots(c['plugin'])
        c['source_files'] = '|'.join(filter(None, (find_file(m, roots, 'meshes')
                                                   for m in c['source_model'].split('|'))))


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------

def bounds(shapes) -> list:
    """Rounded x, y, z extents of every vertex."""
    return [round(float(v), 1) for v in np.ptp(np.vstack([s[0] for s in shapes]), axis=0)]


def box(shapes) -> list:
    """Rounded [min x, y, z, max x, y, z] of every vertex, in the model's own space (its origin at 0)."""
    every = np.vstack([s[0] for s in shapes])
    return [round(float(v), 1) for v in np.concatenate([every.min(axis=0), every.max(axis=0)])]


def long_axis(extent: np.ndarray) -> int:
    """The axis clearly longest (1.3x the next), or -1 for a shape without one."""
    order = np.argsort(extent)[::-1]
    return int(order[0]) if extent[order[0]] >= 1.3 * extent[order[1]] else -1


def fit_tags(van: list, src: list) -> list:
    """Placement warnings from the two boxes ([min xyz, max xyz]): what a model swap does to a placed reference.

    `size` when an axis differs past 1.5x, `turned` when the long axes differ, `origin` when the model's centre sits
    a quarter of its size away from the source's relative to the origin (it would float, sink or shift).
    """
    vb, sb = np.asarray(van, float), np.asarray(src, float)
    ve, se = np.maximum(vb[3:] - vb[:3], 1e-3), np.maximum(sb[3:] - sb[:3], 1e-3)
    ratio, tags = ve / se, []
    if ratio.min() < 1 / 1.5 or ratio.max() > 1.5:
        tags.append(f'size x{ratio.min():.2f}-x{ratio.max():.2f}')
    if long_axis(ve) != long_axis(se):
        tags.append('turned')
    off = np.abs((vb[3:] + vb[:3]) / 2 / ve - (sb[3:] + sb[:3]) / 2 / se)
    tags += [f'origin {"xyz"[i]}' for i in np.nonzero(off > 0.25)[0]]
    return tags


def _shapes(files: str, textures=None):
    """(`load_shapes` of '|'-joined files, error text)."""
    if not files:
        return [], 'model not found'
    try:
        shapes = load_shapes(files, textures)
        return shapes, '' if shapes else 'no geometry'
    except Exception as exc:
        return [], f'{type(exc).__name__}: {exc}'[:70]


def _silhouette(view: tuple):
    """(64x64 coverage mask cropped to its bounds, mean covered color) of a `render_masked` view, or None if empty."""
    rgb, drawn = np.asarray(view[0], np.float32), view[1]
    if drawn.sum() < 20:
        return None
    ys, xs = np.nonzero(drawn)
    crop = Image.fromarray(drawn[ys.min():ys.max() + 1, xs.min():xs.max() + 1])
    return np.asarray(crop.resize((64, 64), Image.NEAREST)), rgb[drawn].mean(axis=0)


def likeness(pairs: list) -> dict:
    """Mean silhouette IoU (`shape`) and each side's mean drawn color (`vrgb`, `srgb`) over (vanilla, source) views."""
    shape, vrgb, srgb = [], [], []
    for a, b in pairs:
        sa, sb = _silhouette(a), _silhouette(b)
        if sa is not None and sb is not None:
            shape.append((sa[0] & sb[0]).sum() / max((sa[0] | sb[0]).sum(), 1))
            vrgb.append(sa[1])
            srgb.append(sb[1])
    if not shape:
        return {}
    return {'shape': round(float(np.mean(shape)), 3), 'vrgb': np.mean(vrgb, axis=0).round(1).tolist(),
            'srgb': np.mean(srgb, axis=0).round(1).tolist()}


def render_card(job) -> dict:
    """Pool worker: draw one card (vanilla views, then source views, at one scale) and return its measurements."""
    c, out, size = job
    van, van_err = _shapes(c['vanilla_files'], c.get('vanilla_textures'))
    src, src_err = _shapes(c['source_files'])
    img = Image.new('RGB', (size * 2 * len(YAWS) + 12, size), BACKGROUND)
    draw = ImageDraw.Draw(img)
    turn = 180.0 if c.get('game') == 'Morrowind' and c['kind'] == 'creature' else 0.0
    views = []
    for i, yaw in enumerate(YAWS):
        extent = max([camera_extent(s, y) for s, y in ((van, yaw), (src, yaw + turn)) if s] or [0.0])
        views.append((render_masked(van, size, yaw, extent=extent), render_masked(src, size, yaw + turn, extent=extent)))
        img.paste(views[-1][0][0], (i * size, 0))
        img.paste(views[-1][1][0], ((len(YAWS) + i) * size + 12, 0))
    font = ImageFont.load_default(18)
    for x, err in ((6, van_err), (len(YAWS) * size + 18, src_err)):
        if err:
            draw.text((x, size // 2), err, fill=(255, 120, 120), font=font)
    img.save(out + '.png')
    result = {'vb': bounds(van) if van else [], 'sb': bounds(src) if src else [],
              'vbox': box(van) if van else [], 'sbox': box(src) if src else [], **likeness(views)}
    Path(out + '.json').write_text(json.dumps(result), encoding='utf-8')
    return result


def card_stem(c: dict) -> str:
    """The card's file stem under cards/: a hash of its key, so a rerun finds the cards it already drew."""
    return 'cards/' + hashlib.sha1(c['key'].encode('utf-8')).hexdigest()[:16]


def render_all(cards: list, out: Path, size: int) -> None:
    """Render each card not yet drawn to cards/<hash>.png in a process pool; record every card's measurements."""
    (out / 'cards').mkdir(parents=True, exist_ok=True)
    todo = [c for c in cards if not (out / (card_stem(c) + '.json')).is_file()]
    used = {p.split(os.sep + 'meshes' + os.sep)[0] for c in todo for p in c['source_files'].split('|') if p}
    roots = [str(out / 'vanilla')] + sorted(os.path.join(r, 'textures') for r in used)
    jobs = [(c, str(out / card_stem(c)), size) for c in todo]
    with ProcessPoolExecutor(max(1, (os.cpu_count() or 2) - 1), initializer=index_textures,
                             initargs=(roots,)) as pool:
        for i, (c, _result) in enumerate(zip(todo, pool.map(render_card, jobs))):
            print(f'{i + 1}/{len(todo)} {c["kind"]} {c["vanilla"]}', flush=True)
    for c in cards:
        c.update(json.loads((out / (card_stem(c) + '.json')).read_text(encoding='utf-8')), img=card_stem(c) + '.png')
        c['tags'] = fit_tags(c['vbox'], c['sbox']) if c['vbox'] and c['sbox'] else ['unreadable']


def brightness_ratio(cards: list) -> float:
    """Median vanilla-to-source mean brightness over the cards: Skyrim's textures are authored darker."""
    ratios = [sum(c['vrgb']) / sum(c['srgb']) for c in cards if c.get('vrgb') and sum(c['srgb']) > 1]
    return float(np.median(ratios)) if ratios else 1.0


def score_cards(cards: list) -> None:
    """Give each card `color` (mean-color distance 0..1, vanilla brightness evened by `brightness_ratio`) and `score`."""
    ratio = brightness_ratio(cards)
    for c in cards:
        if c.get('vrgb'):
            gap = np.asarray(c['vrgb']) / ratio - np.asarray(c['srgb'])
            c['color'] = round(float(np.linalg.norm(gap)) / 441.7, 3)
        c['score'] = round(c.get('shape', 0.0) - c.get('color', 1.0), 3)


def rank_variants(cards: list, keep: dict) -> list:
    """The cards with each look's candidates together, best `score_cards` score first, tagged.

    `keep` ({kind: count}) cuts a kind's looks to their best candidates (statics pair by loose words); others keep all.
    """
    looks = defaultdict(list)
    for c in cards:
        if c.get('look'):
            looks[c['look']].append(c)
    ranked = []
    for group in looks.values():
        group.sort(key=lambda c: c['score'], reverse=True)
        group = group[:keep.get(group[0]['kind'], len(group))]
        for rank, c in enumerate(group):
            c['tags'].append(f'variant {rank + 1} of {len(group)}')
        ranked += group
    return [c for c in cards if not c.get('look')] + ranked


# ---------------------------------------------------------------------------
# Page
# ---------------------------------------------------------------------------

def same_ingredient(c: dict) -> bool:
    """True for an ingredient card a UESP pair made, or whose matched source name, decorations dropped, is the
    vanilla name word for word ("Fly Amanita Cap" is Fly Amanita; "Poison" is not Poison Bloom)."""
    if c['kind'] != 'ingredient' or c['quality'] not in ('=', 'uesp'):
        return False
    def raw(name: str) -> str:
        """The name's letters run together, possessive dropped."""
        return ''.join(re.findall(r'[a-z]+', name.lower().replace("'s", '')))
    vanilla = raw(c['vanilla'])
    return c['quality'] == 'uesp' or any(name_key(n)[1] in (vanilla, vanilla.rstrip('s')) or raw(n) == vanilla or
                                         ALIASES.get(name_key(n)[1]) == name_key(c['vanilla'])[1]
                                         for n in c.get('matched', []))


def write_page(cards: list, out: Path, size: int) -> None:
    """Write index.html (the review page) and candidates.json (every card).

    The page lists the cards `VERDICTS` approves, plus every `same_ingredient` card: the same ingredient need not
    look the same.
    """
    verdicts = json.loads(VERDICTS.read_text(encoding='utf-8')) if VERDICTS.is_file() else {}
    shown = [c for c in cards if verdicts.get(c['key'], {}).get('verdict') == 'approve' or same_ingredient(c)]
    rows = [{k: c.get(k) for k in ('key', 'kind', 'plugin', 'quality', 'vanilla', 'vanilla_edid', 'vanilla_master',
                                   'vanilla_model', 'source', 'matched', 'source_model', 'vb', 'sb', 'tags', 'img')}
            for c in shown]
    for row, c in zip(rows, shown):
        row['n'] = len(c['source_ids'])
    template = (Path(__file__).with_name('vanilla_swap_review.html')).read_text(encoding='utf-8')
    page = template.replace('__DATA__', json.dumps(rows)).replace('__ASPECT__', f'{size * 2 * len(YAWS) + 12} / {size}')
    (out / 'index.html').write_text(page, encoding='utf-8')
    (out / 'candidates.json').write_text(json.dumps(cards, indent=1), encoding='utf-8')


def candidates(plugins: list, kinds: list) -> list:
    """Every card for these plugins and kinds, vanilla records loaded once."""
    vanilla = load_vanilla()
    for v in vanilla.values():
        v['_key'] = name_key(v['_name'])
    families, pool = creature_families(vanilla), static_pool()
    cards = []
    for plugin in plugins:
        src, game = load_source(plugin), plugin_game(plugin)
        aliases = uesp_aliases(game)
        found = item_cards(plugin, src, vanilla, aliases)
        found['flora'] = flora_cards(plugin, src, vanilla, aliases)
        found['creature'] = creature_cards(plugin, src, vanilla, families, aliases)
        found['static'] = static_cards(plugin, src, pool) if game == 'Morrowind' else []
        for kind in kinds:
            for c in found[kind]:
                c['game'] = game
            cards += found[kind]
            print(f'{plugin}: {len(found[kind])} {kind} cards', flush=True)
    return cards


def plugin_game(plugin: str) -> str:
    """'Morrowind' for a plugin exported from TES3 (its header says `Source=TES3`), else 'Oblivion'."""
    header = (ROOT / 'export' / plugin / '_HEADER.txt').read_text(encoding='utf-8', errors='replace')
    return 'Morrowind' if re.search(r'^Source=TES3$', header, re.M) else 'Oblivion'


def uesp_aliases(game: str) -> frozenset:
    """{(source name, Skyrim name)} run together, from UESP's cross-game pairs for `game` (see `UESP_PAIRS`)."""
    rows = json.loads(UESP_PAIRS.read_text(encoding='utf-8')) if UESP_PAIRS.is_file() else []

    def compact(name: str) -> str:
        """A UESP page name as `name_key` runs it together: underscores spaced, '(creature)'-style notes dropped."""
        return name_key(re.sub(r'\s*\([^)]*\)', '', name.replace('_', ' ')))[1]
    return frozenset((compact(src), compact(van)) for g, src, van, _page in rows if g == game)


def main():
    """Build the candidate cards, stage both sides' models, render, and write the page."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('-f', dest='plugins', action='append', required=True)
    ap.add_argument('--out', default='temp/vanilla_swap')
    ap.add_argument('--kinds', default=','.join(KINDS))
    ap.add_argument('--size', type=int, default=200)
    ap.add_argument('--no-render', action='store_true')
    args = ap.parse_args()
    out = ROOT / args.out
    cards = candidates(args.plugins, args.kinds.split(','))
    stage_source(cards)
    stage_vanilla(cards, out / 'vanilla')
    if not args.no_render:
        render_all(cards, out, args.size)
        score_cards(cards)
        cards = rank_variants(cards, {'static': 3})
    write_page(cards, out, args.size)
    print(out / 'index.html')


if __name__ == '__main__':
    main()
