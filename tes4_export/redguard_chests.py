"""Redguard's scripted chests as Skyrim containers: one mesh whose lid opens and closes, a key lock, real contents.

Redguard builds a chest of two models, a body and a lid its script turns, with what is inside lying loose. The body's
reference becomes the container; the lid's, and those of the things inside, go.
See: docs/commentary/tes4_export_redguard.md#scripted-chests
"""

import math

from .record_types.common import escape_value
from .redguard_additions import form_named, line_value
from .redguard_containers import TABLE, goods_list, place_of
from .redguard_nif import lidded_nif
from .redguard_owners import owner_lines
from .redguard_script import papyrus_lines

#: TES4 lock level that needs a key (Skyrim's Requires Key).
KEY_LOCK = 100
#: What each chest script's chest holds and how it opens, by script name.
CHESTS = TABLE['chests']
#: The chest scripts and the scripts of the things inside, whose work the container does (`says` keeps its line).
REPLACED = frozenset(name for name, chest in CHESTS.items() if not chest.get('says')) | frozenset(TABLE['inside'])
#: The two models of a chest, the lid's hinge from the body's center, and how far apart their references may stand.
BODY, LID, HINGE, REACH = 'rr_chest', 'rr_chlid', (-21.0, 0.0, 12.0), 40.0
#: The sound Redguard opens a chest with (FlatSound 35).
OPEN_SOUND = 'soun:RGSfx035Flat'


def export_chests(run, attach, dialogue) -> None:
    """Turn every chest whose script the table names into a container."""
    models = {fid: line_value(lines, 'Model.MODL') for kind in ('STAT', 'ACTI') for fid, lines in run.out[kind]}
    cells = {fid: line_value(lines, 'EditorID') for fid, lines in run.out['CELL']}
    refs = dict(run.out['REFR'])
    bases = set()
    gone = {fid for fid, script in attach.replaced.items() if script in TABLE['inside']}
    chests = {fid: script for fid, script in attach.replaced.items() if script in CHESTS}
    lidded, made = None, {}
    for fid, script in sorted(chests.items()):
        near = _neighbors(refs, fid)
        stems = {other: model_stem_of(models.get(line_value(refs[other], 'NAME'), '')) for other in near}
        body = next((o for o in near if stems[o] == BODY), fid)
        bases |= {line_value(refs[o], 'NAME') for o in near if stems[o] in (BODY, LID) or o == body}
        gone |= {o for o in near if stems[o] == LID or stems[o] in CHESTS[script].get('pile', ())}
        model = models[line_value(refs[body], 'NAME')]
        if stems[body] == BODY:
            lidded = lidded or _lidded_mesh(run)
            model = lidded
        cell = cells[line_value(refs[body], 'ParentCELL')]
        place = place_of(cell)
        key = (script, place, model)
        if key not in made:
            made[key] = _container(run, script, place, model)
        _fill_reference(run, dialogue, refs[body], made[key], CHESTS[script])
        refs[body] += owner_lines(run, 'goods', cell, refs[body]) if 'roll' in CHESTS[script] else []
    run.out['REFR'] = [(fid, lines) for fid, lines in run.out['REFR'] if fid not in gone]
    drop_unused(run, bases | {line_value(refs[fid], 'NAME') for fid in gone}, models)
    print(f'[Redguard.esm] Scripted chests: {len(chests)} containers, {len(gone)} loose parts taken in')


def drop_unused(run, bases: set, models: dict) -> None:
    """Take out the `bases` no reference stands on any more, and the meshes only they drew."""
    bases = bases - {line_value(lines, 'NAME') for _, lines in run.out['REFR']}
    for kind in ('STAT', 'ACTI'):
        run.out[kind] = [(fid, lines) for fid, lines in run.out[kind] if fid not in bases]
    drawn = {line_value(lines, 'Model.MODL') for records in run.out.values() for _, lines in records}
    for model in {models[fid] for fid in bases} - drawn:
        run.meshes.joinpath(*model.split('\\\\')).unlink(missing_ok=True)


def _neighbors(refs: dict, fid: str) -> list:
    """The references of the same cell within REACH of `fid`, itself first."""
    cell, at = line_value(refs[fid], 'ParentCELL'), _position(refs[fid])
    near = [(math.dist(at, _position(lines)), other) for other, lines in refs.items()
            if line_value(lines, 'ParentCELL') == cell]
    return [other for far, other in sorted(near, key=lambda n: (n[0], n[1] != fid)) if far <= REACH]


def _position(lines: list) -> tuple:
    """A reference's position."""
    return tuple(float(line_value(lines, f'Pos{axis}')) for axis in 'XYZ')


def model_stem_of(model: str) -> str:
    """A Model.MODL value's file name without folder and extension."""
    return model.split('\\')[-1].split('.')[0]


def _lidded_mesh(run) -> str:
    """Write the chest with its lid on a hinge, marked as Morrowind marks an animated object (`x<model>.kf` beside it);
    its Model.MODL value."""
    body, lid = (run.library.model('ISLAND', name.upper()) for name in (BODY, LID))
    data = lidded_nif(body, lid, HINGE, 'ISLAND', run.textures)
    rel = run.write_mesh('island\\rr_lidded.nif', data)
    (run.meshes / 'island' / 'xrr_lidded.kf').write_bytes(data)
    return escape_value(rel)


def _container(run, script: str, place: str, model: str) -> str:
    """The CONT of a chest script's chest in a place: its items, and one roll of its `roll` goods (without items,
    of the place's); its FormID."""
    fid = run.form_id(f'cont:chest:{script}:{place}:{model}')
    chest = CHESTS[script]
    held = [(form_named(run, item), n) for item, n in chest.get('items', {}).items()]
    roll = chest.get('roll') or (place if 'items' not in chest else None)
    held += [(goods_list(run, roll, 'chest'), 1)] if roll else []
    contents = [ln for i, (item, n) in enumerate(held) for ln in (f'Item[{i}].FormID={item}', f'Item[{i}].Count={n}')]
    run.out['CONT'].append((fid, [f'EditorID=RGChest{script}{place.title()}', 'FULL=Chest', f'Model.MODL={model}',
                                  f'ItemCount={len(held)}', *contents, f'SNAM.OpenSound={run.form_id(OPEN_SOUND)}',
                                  'DATA.Flags=0', 'DATA.Weight=0.0']))
    return fid


def _fill_reference(run, dialogue, lines: list, base: str, chest: dict) -> None:
    """Stand the reference on container `base`, with the table's key lock and story script."""
    lines[lines.index(f'NAME={line_value(lines, "NAME")}')] = f'NAME={base}'
    if chest.get('locked'):
        lines.append(f'XLOC.Level={KEY_LOCK}')
    story = chest.get('story')
    if story:
        flag = {name: run.form_id(f'glob:{dialogue.global_for(story[name], [])}') for name in ('opens', 'told')}
        lines += papyrus_lines('RGStoryChest', [
            ('Opens', 'object', flag['opens']), ('Told', 'object', flag['told']),
            *((name.title(), 'object', form_named(run, story[name])) for name in ('before', 'after'))])
