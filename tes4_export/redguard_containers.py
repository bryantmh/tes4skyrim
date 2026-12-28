"""Redguard's crates, barrels, casks and loose chests as containers, each holding one kind of goods.

Redguard draws them as scenery. A placed one stands on a CONT of the same model instead of its STAT, with the script it
carries, unless that script has it used, broken or moved; the scripted chests are redguard_chests'.
See: docs/commentary/tes4_export_redguard.md#containers-loot
"""

import json
from pathlib import Path

from tes5_import.base.obstacles import REMOVES_ITSELF

from .redguard_additions import form_named, line_value
from .redguard_owners import owner_lines

#: The loot table: model kinds, the places (cells by EditorID) and each place's goods, with the amounts each comes in.
TABLE = json.loads((Path(__file__).parent / 'redguard_loot.json').read_text(encoding='utf-8'))
#: TES5 LVLI Flags: give every entry, not one of them.
USE_ALL = 0x04


def export_containers(run) -> None:
    """Point every crate, barrel, cask and loose chest that is scenery at its place's container."""
    models = _models(run.out['STAT'], '') | _models([a for a in run.out['ACTI'] if _is_scenery(a[1])], 'Papyrus.Script=')
    cells = {fid: line_value(lines, 'EditorID') for fid, lines in run.out['CELL']}
    made, count, owned = {}, 0, 0
    for _, lines in run.out['REFR']:
        static = line_value(lines, 'NAME')
        kind, model, script = models.get(static, ('', '', ''))
        if not kind or 'ScriptMoved=1' in lines or not script and any(ln.startswith('Papyrus.Script=') for ln in lines):
            continue
        cell = cells[line_value(lines, 'ParentCELL')]
        place = place_of(cell)
        key = (place, model)
        if key not in made:
            made[key] = _container(run, place, kind, model)
        lines[lines.index(f'NAME={static}')] = f'NAME={made[key]}'
        owner = owner_lines(run, 'goods', cell, lines)
        lines += owner
        owned += len(owner)
        count += 1
    print(f'[Redguard.esm] Containers: {count} placed, {owned} owned, {len(made)} kinds')


def place_of(cell: str) -> str:
    """The loot place of a cell: the longest EditorID prefix the table gives, else the town."""
    found = [(len(prefix), place) for place, prefixes in TABLE['places'].items() for prefix in prefixes
             if cell.startswith(prefix)]
    return max(found)[1] if found else TABLE['default']


def _is_scenery(activator: list) -> bool:
    """Whether a scripted prop's ACTI is no more than a script's place: not used by name, broken or taken away."""
    return not any(ln.startswith(('FULL=', 'DEST.', f'{REMOVES_ITSELF}=')) for ln in activator)


def _models(bases: list, script: str) -> dict:
    """{base FormID: (kind, Model.MODL value, `script`)} of the bases whose model the table calls a container."""
    out = {}
    for fid, lines in bases:
        model = line_value(lines, 'Model.MODL')
        kind = TABLE['models'].get(model.split('\\')[-1].split('.')[0])
        if kind:
            out[fid] = (kind, model, script)
    return out


def _container(run, place: str, kind: str, model: str) -> str:
    """The CONT of a model in a place, holding one roll of the goods its kind carries there; its FormID."""
    fid = run.form_id(f'cont:loot:{place}:{model}')
    name = f'RGLoot{place.title()}{"".join(c for c in model.title() if c.isalnum())}'
    run.out['CONT'].append((fid, [f'EditorID={name}', f'FULL={kind.title()}', f'Model.MODL={model}', 'ItemCount=1',
                                  f'Item[0].FormID={goods_list(run, place, kind)}', 'Item[0].Count=1',
                                  'DATA.Flags=0', 'DATA.Weight=0.0']))
    return fid


def goods_list(run, place: str, kind: str) -> str:
    """The LVLI that picks one kind of goods in one of its amounts, or nothing `none` percent of the time."""
    entries = []
    for goods in TABLE['loot'][place]['goods']:
        if kind not in goods.get('kinds', [kind]):
            continue
        for amounts in zip(*goods['items'].values()):
            held = [(form_named(run, item), n) for item, n in zip(goods['items'], amounts)]
            entries.append(held[0] if len(held) == 1 else (_set_list(run, held), 1))
    return _leveled(run, f'RGLoot{place.title()}{kind.title()}', TABLE['loot'][place]['none'], 0, entries)


def _set_list(run, held: list) -> str:
    """The LVLI that gives all of `held`."""
    name = 'RGLootSet' + ''.join(f'{fid.split(":")[-1]}x{n}' for fid, n in held)
    return _leveled(run, name, 0, USE_ALL, held)


def _leveled(run, name: str, none: int, flags: int, held: list) -> str:
    """An LVLI of (FormID, count) entries, all at level 1, made once for each name; its FormID."""
    fid = run.form_id(f'lvli:{name}')
    if any(made == fid for made, _ in run.out['LVLI']):
        return fid
    entries = [ln for i, (item, n) in enumerate(held)
               for ln in (f'Entry[{i}].Level=1', f'Entry[{i}].FormID={item}', f'Entry[{i}].Count={n}')]
    run.out['LVLI'].append((fid, [f'EditorID={name}', f'LVLD.ChanceNone={none}', f'LVLF.Flags={flags}',
                                  f'EntryCount={len(held)}', *entries]))
    return fid
