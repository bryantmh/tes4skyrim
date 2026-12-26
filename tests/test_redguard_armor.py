"""Redguard's added armor and its recipes, Krisandra's trade, and whose line a shared Barter topic says first."""

import struct
from collections import defaultdict
from types import SimpleNamespace

from tes4_export import redguard_armor, redguard_dialogue, redguard_trade
from tes4_export.redguard_additions import line_value
from tes5_import.base.tes5_reader import subrecords
from tes5_import.dialogue.converter import convert_INFO
from tes5_import.record_types.recipe import convert_COBJ

HEADER = 24


def _run(oblivion: dict) -> SimpleNamespace:
    """An export with the Dwarven ruins and `oblivion`'s records, the wardrobe's armor in the overhaul's plugin."""
    out, own = defaultdict(list), defaultdict(list)
    own['ARMO'] = [(edid, [f'EditorID={edid}', 'BMDT.GeneralFlags=0']) for edid in redguard_armor.TABLE['own']]
    out['CELL'] = [('ruins', ['EditorID=RGDRINT'])]
    return SimpleNamespace(out=out, form_id=lambda key: key, meshes=None, oblivion=oblivion,
                           overhaul=SimpleNamespace(out=own, form_id=lambda key: key))


def _subs(record: bytes) -> list:
    """A built record's [(tag, data)]."""
    return subrecords(record[HEADER:])


def test_oblivions_armor_needs_oblivion():
    """Without Oblivion no piece of it and nothing in its place; the Watch's armor and Dram's can still be improved."""
    run = _run({})
    redguard_armor.export_armor(run)
    recipes = run.overhaul.out['COBJ']
    assert not run.out['ARMO'] and not run.out['COBJ'] and len(recipes) == len(redguard_armor.TABLE['own'])
    assert all(line_value(lines, 'Tempers') == '1' for _, lines in recipes)


def test_oblivions_armor_is_never_copied():
    """The recipes make and improve Oblivion's own records; no armor is written for them."""
    forms = {edid: f'0001C6{i:02X}' for i, edid in enumerate(redguard_armor.TABLE['oblivion'])}
    run = _run(forms)
    redguard_armor.export_armor(run)
    assert not run.out['ARMO'] and not run.out['WEAP']
    recipes = dict(run.out['COBJ'])
    for name, bench in (('RecipeIronCuirass', redguard_armor.FORGE), ('TemperIronCuirass', redguard_armor.WORKBENCH)):
        lines = recipes[f'cobj:{name}']
        assert (line_value(lines, 'Created'), line_value(lines, 'Bench')) == (forms['IronCuirass'], bench)


def test_an_improvement_asks_for_the_enchanting_perk_only_of_magic_items():
    """An improving recipe has Skyrim's two or-ed conditions, a forged one only its material's perk."""
    recipe = {'FormID': '01000001', 'EditorID': 'R', 'ItemCount': '1', 'Item[0].FormID': 'Skyrim:05ACE4',
              'Item[0].Count': '2', 'Created': '01000002', 'Bench': 'Skyrim:0ADB78'}
    tests = [data for tag, data in _subs(convert_COBJ({**recipe, 'Tempers': '1'})) if tag == b'CTDA']
    assert [struct.unpack_from('<H', data, 8)[0] for data in tests] == [659, 448] and tests[0][0] == 0x21
    assert not [tag for tag, _ in _subs(convert_COBJ(recipe)) if tag == b'CTDA']


def test_only_krisandra_is_ever_cold(tmp_path):
    """Her cold answer comes first and asks two variables, her first is said once, her usual always; the fence has no cold one."""
    run = SimpleNamespace(out=defaultdict(list), form_id=lambda key: f'01{abs(hash(key)) % 0xFFFFFF:06X}', meshes=tmp_path / 'meshes')
    people = SimpleNamespace(made={'KRISAND': '01000AAA', 'URIK': '01000AAB'}, voices={'KRISAND': ('redguard', True), 'URIK': ('nord', False)})
    dialogue = SimpleNamespace(global_for=lambda key, initial: key)
    lines = [{'key': key, 'text': key} for key in ('trade_first', 'trade_again', 'trade_cold', 'fence_first', 'fence_again')]
    redguard_trade.export_trade(run, people, dialogue, lines, {})
    said = [(line_value(info, 'Response[0].ResponseText'), line_value(info, 'ConditionCount')) for _, info in run.out['INFO']]
    assert said == [('trade_cold', '3'), ('trade_first', '2'), ('trade_again', '1'), ('fence_first', '2'), ('fence_again', '1')]


def test_our_barter_lines_come_before_oblivions():
    """Each Barter line names the one before it, the first none, which puts them ahead of a master's; others do not."""
    barter = [f'ParentDIAL={redguard_dialogue.BARTER}']
    run = SimpleNamespace(out={'INFO': [('01000001', [*barter]), ('01000002', ['ParentDIAL=x']), ('01000003', [*barter])]})
    redguard_dialogue.lead_barter(run)
    assert [line_value(lines, 'Skyrim.PrevInfo') for _, lines in run.out['INFO']] == ['00000000', '', '01000001']
    tags = [tag for tag, _ in _subs(convert_INFO({'FormID': '01000001', 'Skyrim.PrevInfo': '00000000'}))]
    assert tags.index(b'PNAM') < tags.index(b'CNAM')
    assert b'PNAM' not in dict(_subs(convert_INFO({'FormID': '01000001'})))
