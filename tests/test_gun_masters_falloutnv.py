"""A DLC's gun set holds its masters' guns, and exactly one installed set outranks the others."""
import pytest

from asset_convert.havok import gun_masters_falloutnv as gm


@pytest.fixture
def export(tmp_path):
    """Writes export folders of (plugin, masters), each with a WEAP.txt; returns a function to their paths."""
    (tmp_path / 'sources.json').write_text('{}', encoding='utf-8')

    def add(name, *masters):
        """One plugin's export folder, as a string."""
        folder = tmp_path / name
        folder.mkdir()
        (folder / 'WEAP.txt').write_text('', encoding='utf-8')
        (folder / '_HEADER.txt').write_text(
            ''.join(f'Master[{i}]={m}\n' for i, m in enumerate(masters)), encoding='utf-8')
        return str(folder)
    return add


def test_a_dlc_knows_the_official_dlcs_before_it(export):
    """Honest Hearts masters New Vegas alone; its set holds Dead Money's guns too, not as a master's."""
    export('FalloutNV.esm')
    export('DeadMoney.esm', 'FalloutNV.esm')
    hearts = export('HonestHearts.esm', 'FalloutNV.esm')
    assert [(n, m) for n, _folder, m in gm.gun_sources(hearts)] == [('FalloutNV.esm', True), ('DeadMoney.esm', False)]


def test_each_set_outranks_its_sources(export):
    """New Vegas < Dead Money < Honest Hearts < a mod over both; every Fallout 3 set stays under New Vegas's."""
    chain = [export('FalloutNV.esm'), export('DeadMoney.esm', 'FalloutNV.esm'), export('HonestHearts.esm', 'FalloutNV.esm'),
             export('Mod.esp', 'FalloutNV.esm', 'DeadMoney.esm', 'HonestHearts.esm')]
    ranks = [gm.set_precedence(folder, 'falloutnv') for folder in chain]
    assert ranks == sorted(set(ranks)) and ranks[0] == 2
    export('Fallout3.esm')
    assert gm.set_precedence(export('Anchorage.esm', 'Fallout3.esm'), 'fallout3') < 2


def test_two_mods_beside_each_other_do_not_tie(export):
    """Both master New Vegas alone; a tie would apply both graphs."""
    export('FalloutNV.esm')
    assert (gm.set_precedence(export('A.esp', 'FalloutNV.esm'), 'falloutnv')
            != gm.set_precedence(export('B.esp', 'FalloutNV.esm'), 'falloutnv'))


def test_only_clips_from_new_files_are_converted():
    """A master's clip is kept unless one of the files it is composed from, however nested, is new."""
    plan = [('a', 'nv/a.kf', (), False, None), ('b', 'nv/b.kf', (), False, {'aim': ('dlc/aim.kf',)}),
            ('c', 'dlc/c.kf', (), False, None)]
    shipped = {'a': {'stem': 'a'}, 'b': {'stem': 'b'}}
    todo, kept = gm.split_plan(plan, shipped, {'dlc/aim.kf', 'dlc/c.kf'})
    assert [p[0] for p in todo] == ['b', 'c'] and kept == [{'stem': 'a'}]


def test_a_master_gives_only_what_it_converted():
    """A middle DLC names New Vegas's clips in its own manifest; they stay New Vegas's entries."""
    game = {'clips': [{'stem': 'a', 'n': 1}, {'stem': 'b', 'n': 1}]}
    dlc = {'clips': [{'stem': 'a', 'n': 2}, {'stem': 'b', 'n': 2}], 'converted': ['b']}
    assert gm.converted_clips([game, dlc]) == {'a': {'stem': 'a', 'n': 1}, 'b': {'stem': 'b', 'n': 2}}
