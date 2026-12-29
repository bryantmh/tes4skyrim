"""Redguard's searched bodies and loose things: no script hands anything over, the engine's own items do."""

import math
from collections import defaultdict
from types import SimpleNamespace

import pytest

from tes4_export.redguard_clutter import TAKEN, export_clutter
from tes4_export.redguard_items import GOLD
from tes4_export.redguard_remains import Remains, carried
from tes4_export.redguard_soup import AssignStmt, CallStmt, FnValue, IfStmt, JumpStmt, Local, Num, Program
from tes5_import.actors.leveled_actors import template_npc

NAMES = ['NullFunction', 'ACTIVATE', 'AddItem', 'isDead', 'HaveItem', 'QuickRnd', 'PlayerDistance', 'resurrect']
USED, GIVES, DEAD, HAS, RANDOM, NEAR, RISES = range(1, 8)
LIBRARY = SimpleNamespace(function_id=NAMES.index)
SEARCHED, ROLL = Local(2), Local(3)


def _if(left, compare: int, right: int, *body) -> IfStmt:
    """if (left compare right) {body}."""
    return IfStmt(0, [(left, compare, Num(right), 0)], list(body))


def _gives(item: int, count: int) -> list:
    """AddItem(item, count) and the goto past the rest of the search."""
    return [CallStmt(0, GIVES, (Num(item), Num(count))), JumpStmt(0, 'goto', 99)]


def _fighter(*search, after=()) -> Program:
    """A program that waits for its actor's death, rolls 0 to 2, and has Cyrus `search` the body."""
    return Program('A', [
        _if(FnValue(DEAD, ()), 0, 1, AssignStmt(0, ROLL, [(FnValue(RANDOM, (Num(2),)), 0)])),
        _if(FnValue(NEAR, ()), 2, 65536, _if(FnValue(USED, ()), 0, 1, AssignStmt(0, SEARCHED, [(Num(1), 0)]), *search)),
        *after], [], [], 0)


def _run() -> SimpleNamespace:
    """A run that numbers what it makes."""
    ids = {}
    return SimpleNamespace(out=defaultdict(list), form_id=lambda key: ids.setdefault(key, f'01{len(ids) + 0x800:06X}'))


ROLLS = [_if(ROLL, 4, 1, *_gives(2, 5)), _if(ROLL, 0, 2, *_gives(4, 1))]
ITEMS = {2: (GOLD, 'Gold001'), 4: ('01000004', 'Potion'), 83: ('01000083', 'Map')}


def test_the_search_leaves_the_script():
    """Nothing is given any more, and the rest of the program stands."""
    remains, program = Remains(LIBRARY), _fighter(*ROLLS)
    assert remains.without(program).body == program.body[:1]


def test_what_waits_for_the_search_still_hears_the_use():
    """A skeleton rises once searched: the use still sets the variable that asks, and gives nothing."""
    rises = _if(SEARCHED, 0, 1, CallStmt(0, RISES, ()))
    remains = Remains(LIBRARY)
    _, search, last = remains.without(_fighter(*ROLLS, after=(rises,))).body
    assert search.body[0].body == [AssignStmt(0, SEARCHED, [(Num(1), 0)])] and last is rises


def test_a_living_giver_keeps_its_gift():
    """A program that never asks about its actor's death is left as it is."""
    program = _fighter(*ROLLS)
    program.body.pop(0)
    assert Remains(LIBRARY).without(program) is program


def test_a_body_carries_every_roll_once_for_each_number():
    """Two numbers of three give 5 gold, one a potion: the list has those three entries."""
    run = _run()
    (fid, count), = carried(run, Remains(LIBRARY), _fighter(*ROLLS), ITEMS, 'RGRemainsA')
    (made, lines), = run.out['LVLI']
    assert (made, count) == (fid, 1)
    assert [ln.split('=')[1] for ln in lines if ln.endswith(('Count=5', 'Count=1')) and 'Entry[' in ln] == ['5', '5', '1']


def test_what_is_always_there_is_carried_itself():
    """A thug gives his map to a Cyrus without one, else his roll: he carries the map and the list."""
    first = _if(FnValue(HAS, (Num(83),)), 0, 0, *_gives(83, 1))
    held = carried(_run(), Remains(LIBRARY), _fighter(first, *ROLLS), ITEMS, 'RGRemainsB')
    assert len(held) == 2 and held[1] == ('01000083', 1)
    assert carried(_run(), Remains(LIBRARY), _fighter(*_gives(2, 300)), ITEMS, 'RGRemainsC') == [(GOLD, 300)]


def test_a_stand_in_with_an_inventory_does_not_take_its_templates():
    """The shell of a kind that carries something holds it, with Use Inventory (0x100) off."""
    rec = {'FormID': '01000900', 'EditorID': 'RGOGREKind', 'Template': '0000C20D'}
    plain, own = template_npc(rec), template_npc(rec | {'ItemCount': '1', 'Item[0].FormID': '0000000F', 'Item[0].Count': '300'})
    flags = [int.from_bytes(npc[npc.index(b'ACBS') + 6 + 18:][:2], 'little') for npc in (plain, own)]
    assert flags[0] & 0x100 and not flags[1] & 0x100
    assert b'CNTO' in own and b'CNTO' not in plain


@pytest.fixture(name='loose')
def _loose() -> tuple:
    """(the run after its loose things are taken, {script: lines of its reference})."""
    run = _run()
    run.meshes = SimpleNamespace(joinpath=lambda *_a: SimpleNamespace(unlink=lambda missing_ok: None))
    for item in ('RGItem04HealthPotion', 'RGItem03PotionofIronskin', 'RGItem67StrengthPotion'):
        run.out['ALCH'].append((run.form_id(item), [f'EditorID={item}']))
    run.out['ACTI'].append(('01000A00', ['Model.MODL=island\\\\thing.nif']))
    refs = {script: ['NAME=01000A00', 'ParentCELL=01000001', 'PosX=10.0', 'PosY=20.0', 'PosZ=30.0',
                     f'RotX={math.pi * 1.5}', f'RotY={math.pi / 8}', f'RotZ={math.tau}'] for script in TAKEN}
    run.out['REFR'] = [(f'010001{i:02X}', lines) for i, lines in enumerate(refs.values())]
    export_clutter(run, {fid: script for (fid, _), script in zip(run.out['REFR'], refs)})
    return run, refs


def test_loose_things_stand_on_real_items(loose):
    """Potions, Skyrim's torch, and one coin purse with Redguard's 2 to 16 gold; the activator goes."""
    run, refs = loose
    assert 'NAME=Skyrim:01D4EC' in refs['XTORCHP'] and not run.out['ACTI']
    (purse, lines), = run.out['FLOR']
    assert f'NAME={purse}' in refs['XMONEY'] and f'NAME={purse}' in refs['XGOLD05']
    gold = next(held for fid, held in run.out['LVLI'] if f'PFIG={fid}' in lines)
    assert [int(ln.split('=')[1]) for ln in gold if '.Count=' in ln] == list(range(2, 17, 2))


def test_a_torch_lies_the_way_redguards_lay(loose):
    """Flat on the ground, along the line Redguard's upright model was laid down on."""
    torch = dict(ln.split('=') for ln in loose[1]['XTORCHP'])
    assert (torch['RotX'], torch['RotY']) == ('0.0', '0.0')
    assert math.isclose(math.sin(float(torch['RotZ'])), -math.sin(math.pi / 8), abs_tol=1e-6)
    assert math.isclose(math.cos(float(torch['RotZ'])), -math.cos(math.pi / 8), abs_tol=1e-6)
