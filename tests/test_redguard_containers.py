"""Redguard's crates, barrels and scripted chests as containers, and what they hold."""

import json
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace

from tes4_export import redguard_chests, redguard_containers, redguard_stations
from tes4_export.redguard_additions import line_value
from tes4_export.redguard_items import REAGENTS
from tes4_export.redguard_weapons import load_table

CRATE, WALL, CHEST = 'stat:crate', 'stat:wall', 'stat:chest'
TABLE = redguard_containers.TABLE
SEP = chr(92) * 2
#: Our own ingredients, and the effects of Skyrim's that the island's shops, crates and dead hold (Skyrim.esm).
REAGENT_LIST = [*REAGENTS['ingredients'].values(), *REAGENTS['placed'].values()]
SKYRIM_REAGENTS = {
    'Ectoplasm': '03EB17 03EB26 03EAF8 03EB42', 'Wheat': '03EB15 03EAF3 073F2C 10DE5F',
    'BeeHoneyComb': '03EB16 03EB1C 03EB1F 073F23', 'MudcrabChitin': '03EB16 0AE722 090041 03EAEA',
    'HawkBeak': '03EB16 03EAEB 03EB01 03EAEC', 'SaltPile': '073F51 03EB28 073F25 03EB07',
    'BoneMeal': '03A2C6 03EAEA 03EB25 073F23', 'glowDust': '03A2B6 073F2B 03EB26 03EAEC',
    'PearlSmall': '03EB16 03EB19 03EB28 03EAEB', 'Pearl': '03EB16 03EB1C 03EB17 03EAEC',
    'DaedraHeart': '03EB15 073F2C 03A2B6 073F20'}


def _at(name: str, cell: str, x: float, *more) -> list:
    """The lines of a placed `name`."""
    return [f'NAME={name}', f'ParentCELL={cell}', f'PosX={x}', 'PosY=0', 'PosZ=0', *more]


def _run() -> SimpleNamespace:
    """An export holding crates in the catacombs and in town, a wall, a scripted crate and a one-piece chest."""
    out = defaultdict(list)
    out['ACTI'] = [('acti:crate', ['Model.MODL=catacomb\\mkcrate1.nif']),
                   ('acti:keg', ['Model.MODL=catacomb\\mkcrate1.nif', 'FULL=Keg'])]
    out['STAT'] = [(CRATE, ['Model.MODL=catacomb\\mkcrate1.nif']), (WALL, ['Model.MODL=catacomb\\wall.nif']),
                   (CHEST, ['Model.MODL=palace00\\ar_chest.nif'])]
    out['CELL'] = [('c1', ['EditorID=RGCATACOMB']), ('c2', ['EditorID=RGSILVER2'])]
    out['REFR'] = [('r1', _at(CRATE, 'c1', 0)), ('r2', _at(CRATE, 'c2', 0)), ('r3', _at(WALL, 'c1', 500)),
                   ('r4', _at(CRATE, 'c1', 900, 'Papyrus.Script=TMRgX')), ('r5', _at(CHEST, 'c2', 900))]
    names = {i for place in TABLE['loot'].values() for goods in place['goods'] for i in goods['items']}
    known = json.loads((Path('tes4_export') / 'redguard_skyrim_items.json').read_text(encoding='utf-8'))
    out['ALCH'] = [(f'alch:{n}', [f'EditorID={n}']) for n in sorted(names - set(known))]
    out['NPC_'] = [('npc:krisand', ['EditorID=RGKRISAND'])]
    out['FACT'] = [('fact:actors', ['EditorID=RGActors'])]
    return SimpleNamespace(out=out, form_id=lambda key: key, meshes=Path('no such folder'))


def test_only_unscripted_crates_become_containers():
    """Each crate stands on its own place's container, of the same model; the wall and the scripted crate stay."""
    run = _run()
    redguard_containers.export_containers(run)
    catacomb, town, wall, scripted = (line_value(lines, 'NAME') for _, lines in run.out['REFR'][:4])
    held = dict(run.out['CONT'])
    assert (wall, scripted) == (WALL, CRATE) and catacomb != town
    assert all(line_value(held[fid], 'Model.MODL') == 'catacomb\\mkcrate1.nif' for fid in (catacomb, town))


def test_a_scripted_crate_is_a_container_unless_its_script_uses_it():
    """A crate whose script only watches it keeps the script and opens; one used by name, or moved, stays as it is."""
    run = _run()
    run.out['REFR'] = [('r1', _at('acti:crate', 'c2', 0, 'Papyrus.Script=TMRgG')), ('r2', _at('acti:keg', 'c2', 0, 'Papyrus.Script=TMRgK')),
                       ('r3', _at('acti:crate', 'c2', 0, 'Papyrus.Script=TMRgM', 'ScriptMoved=1'))]
    redguard_containers.export_containers(run)
    watched, keg, moved = (lines for _, lines in run.out['REFR'])
    assert line_value(watched, 'NAME') in dict(run.out['CONT']) and 'Papyrus.Script=TMRgG' in watched
    assert (line_value(keg, 'NAME'), line_value(moved, 'NAME')) == ('acti:keg', 'acti:crate')


def test_a_container_belongs_to_whoever_lives_there():
    """The crate in Krisand's house is Krisand's, one on the town's docks is everyone's, one in the catacombs nobody's."""
    run = _run()
    run.out['CELL'].append(('c3', ['EditorID=RGISLANDX1Y1']))
    run.out['REFR'].append(('r6', [f'NAME={CRATE}', 'ParentCELL=c3', 'PosX=4652', 'PosY=6653', 'PosZ=0']))
    redguard_containers.export_containers(run)
    refs = dict(run.out['REFR'])
    assert [line_value(refs[r], 'XOWN.Owner') for r in ('r1', 'r2', 'r6')] == ['', 'npc:krisand', 'fact:actors']


def test_a_container_holds_one_kind_of_goods():
    """A container rolls one list once, which picks one entry: an item in some amount, or a set given whole."""
    run = _run()
    redguard_containers.export_containers(run)
    lists = dict(run.out['LVLI'])
    for _, lines in run.out['CONT']:
        assert line_value(lines, 'ItemCount') == '1'
        roll = lists[line_value(lines, 'Item[0].FormID')]
        assert line_value(roll, 'LVLF.Flags') == '0' and int(line_value(roll, 'EntryCount')) > 1


def test_every_place_stocks_every_kind_and_no_jump_potion():
    """No container kind is left without goods anywhere, and a jump potion is only ever bought."""
    kinds = set(TABLE['models'].values())
    for place in TABLE['loot'].values():
        assert all(any(kind in g.get('kinds', kinds) for g in place['goods']) for kind in kinds)
        assert not any('RGJumpPotion' in g['items'] for g in place['goods'])


def test_a_locked_chest_needs_a_key():
    """The chest whose script only says it is locked is a container with Skyrim's key lock, and its base goes."""
    run = _run()
    redguard_chests.export_chests(run, SimpleNamespace(replaced={'r5': 'XCHEST'}), None)
    chest = dict(run.out['REFR'])['r5']
    assert line_value(chest, 'NAME') in dict(run.out['CONT']) and 'XLOC.Level=100' in chest
    assert CHEST not in dict(run.out['STAT']) and CRATE in dict(run.out['STAT'])


def test_every_shop_and_crate_effect_is_known():
    """Each reagent has Skyrim's four effects, all of them known."""
    for reagent in REAGENT_LIST:
        assert len(set(reagent['effects'])) == 4 and set(reagent['effects']) <= set(REAGENTS['effects'])


def test_every_effect_can_be_matched():
    """Each effect of the island's ingredients, ours and Skyrim's, is on two of them."""
    held = [REAGENTS['effects'][name][0] for reagent in REAGENT_LIST for name in reagent['effects']]
    held += [form for forms in SKYRIM_REAGENTS.values() for form in forms.split()]
    assert {form for form in held if held.count(form) < 2} == set()


def test_falicia_sells_every_reagent():
    """What N'Gasta mixes with, and the potion makers' other things, are for sale at the Mages Guild."""
    added = load_table()['people']['FALICIA']['merchant']['added']
    names = {'RG' + ''.join(c for c in reagent['name'] if c.isalpha()) for reagent in REAGENTS['placed'].values()}
    assert names | {'DaedraHeart', 'Ectoplasm'} <= set(added)


def test_a_station_stands_by_its_model():
    """A station keeps its offset, and replaces the model it stands instead of."""
    run = _run()
    run.out['REFR'], cells = [], {}
    for number, station in enumerate(redguard_stations.STATIONS):
        cell = cells.setdefault(station['cell'], f'cell:{station["cell"]}')
        stem = station['by']
        run.out['STAT'].append((f'stat:{stem}', [f'Model.MODL=x{SEP}{stem}.nif']))
        run.out['REFR'].append((f'ref:{number}:{stem}', _at(f'stat:{stem}', cell, 100)))
    run.out['CELL'] = [(fid, [f'EditorID={name}']) for name, fid in cells.items()]
    run.static_for = lambda scene, palette, name: f'stat:{name}'
    redguard_stations.export_stations(run)
    refs = dict(run.out['REFR'])
    for number, station in enumerate(redguard_stations.STATIONS):
        placed = refs[f'refr:station:{station["key"]}']
        assert line_value(placed, 'NAME') == (f'Skyrim:{station["form"]}' if 'form' in station else f'stat:{station["model"]}')
        assert float(line_value(placed, 'PosX')) == 100 + station['at'][0]
        assert (f'ref:{number}:{station["by"]}' in refs) != bool(station.get('instead'))
