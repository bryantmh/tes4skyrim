"""Redguard's monsters as Oblivion's creatures: when Oblivion is a master, what a kind stands on, what the GUI owes."""
from types import SimpleNamespace

import pytest

from asset_convert.game_paths import namespace_for
from core.gui import redguard
from tes4_export import redguard_oblivion as oblivion
from tes4_export.export_morrowind import write_header
from tes4_export.export_redguard import RedguardExport
from tes4_export.redguard_actors import _creature
from tes4_export.redguard_weapons import load_table

LISTS = {'LL1Goblin100': '000340B6', 'LL0Xivilai100': '0003265D'}


@pytest.fixture
def converted(tmp_path):
    """A function that makes a config whose Oblivion is exported and converted as asked, and its export folder."""
    def make(exported: bool = True, built: bool = True, **config) -> tuple:
        """(config, export folder)."""
        records, out = tmp_path / 'export' / oblivion.OBLIVION, tmp_path / 'output' / oblivion.OBLIVION
        records.mkdir(parents=True)
        out.mkdir(parents=True)
        if exported:
            text = ''.join(f'---RECORD_BEGIN---\nFormID={fid}\nEditorID={edid}\n' for edid, fid in LISTS.items())
            (records / 'LVLC.txt').write_text(text)
            (records / 'CREA.txt').write_text('---RECORD_BEGIN---\nFormID=0000C20D\nEditorID=CreatureOgre\n')
            (records / 'ARMO.txt').write_text('---RECORD_BEGIN---\nFormID=0001C6D1\nEditorID=IronCuirass\n')
            for name in ('INGR.txt', 'LVLI.txt'):
                (records / name).write_text('')
            write_header(str(records), [], 1, '', 1, '')
        if built:
            (out / oblivion.OBLIVION).write_bytes(b'TES4')
        return {'outputDir': str(tmp_path / 'output'), **config}, tmp_path / 'export'
    return make


def kind(prefix: str) -> dict:
    """The table's creature kind."""
    return next(k for k in load_table()['creatures'] if k['prefix'] == prefix)


@pytest.mark.parametrize('state, masters', [({}, ['Oblivion.esm']), ({'built': False}, []), ({'exported': False}, []),
                                            ({oblivion.CREATURES_KEY: False}, [])])
def test_oblivion_is_a_master_once_converted_unless_turned_off(converted, state, masters):
    """On by default, and never without both Oblivion's export and its converted plugin."""
    assert oblivion.redguard_masters(*converted(**state)) == masters


def test_a_kind_stands_on_oblivions_own_list(converted, tmp_path):
    """The goblin takes the list's names, the guardian keeps its own; the plugin's ids move to index 1, same objects."""
    run = RedguardExport(None, tmp_path, *oblivion.open_oblivion(*converted()))
    alone = RedguardExport(None, tmp_path)
    goblin, guardian = (_creature(run, kind(p)) for p in ('GOBLIN', 'VR_GARD'))
    made = dict(run.out['NPC_'])
    assert goblin == '01' + _creature(alone, kind('GOBLIN'))[2:]
    assert 'Template=000340B6' in made[goblin] and not [ln for ln in made[goblin] if ln.startswith('FULL=')]
    assert {'Template=0003265D', 'FULL=Guardian'} <= set(made[guardian])


def test_oblivions_armor_is_named_by_its_own_form(converted):
    """A shop's Oblivion armor is Oblivion.esm's record, by its own FormID."""
    assert oblivion.open_oblivion(*converted())[1]['IronCuirass'] == '0001C6D1'


def test_a_master_moves_no_id_made_from_another(tmp_path):
    """A record keyed by another record's FormID keeps its object id at any master count."""
    runs = [RedguardExport(None, tmp_path, masters) for masters in ([], ['Oblivion.esm'])]
    alone, mastered = (run.form_id(f'acti:{run.form_id("stat:a")}:x') for run in runs)
    assert alone[2:] == mastered[2:] and mastered.startswith('01')


def test_without_oblivion_a_kind_stands_on_skyrims_list(tmp_path):
    """The goblin is drawn from Skyrim's leveled Falmer, under its own name."""
    run = RedguardExport(None, tmp_path)
    goblin = _creature(run, kind('GOBLIN'))
    assert {'Template=Skyrim:01E77D', 'FULL=Goblin'} <= set(dict(run.out['NPC_'])[goblin])


def test_which_kinds_are_oblivions():
    """Goblin, ogre, zombie and guardian; the troll stays Skyrim's."""
    assert {k['prefix'] for k in load_table()['creatures'] if 'oblivion' in k} == {'GOBLIN', 'OGRE', 'ZOMBIE', 'VR_GARD', 'VERMAI'}


def test_redguards_files_keep_their_folder_with_a_master(converted):
    """Its own asset namespace, not Oblivion's, so the choice moves no mesh or texture."""
    export = converted()[1]
    folder = export / 'Redguard.esm'
    folder.mkdir()
    write_header(str(folder), ['Oblivion.esm'], 1, '', 1, 'Redguard')
    assert namespace_for(folder) == 'redguard'


@pytest.mark.parametrize('exported, choice, owed', [(None, True, 0), ([], True, 4), (['Oblivion.esm'], True, 0),
                                                    (['Oblivion.esm'], False, 4)])
def test_a_redguard_with_the_other_creatures_owes_their_steps(monkeypatch, converted, exported, choice, owed):
    """A changed choice, or an Oblivion converted since, converts Redguard again; a match or no export owes nothing."""
    config, export = converted(**{oblivion.CREATURES_KEY: choice})
    monkeypatch.setattr(redguard, 'forget_step', lambda _step, plugins: len(plugins))
    if exported is not None:
        folder = export / 'Redguard.esm'
        folder.mkdir()
        (folder / 'NPC_.txt').write_text('x')
        write_header(str(folder), exported, 1, '', 1, 'Redguard')
    assert redguard.owe_creatures(SimpleNamespace(cfg=config), export) == owed


@pytest.mark.parametrize('built', [True, False])
def test_the_question_waits_for_oblivion(monkeypatch, converted, built):
    """Oblivion's creatures are recommended and picked when it is converted; until then that answer is not kept."""
    config, export = converted(built=built)
    monkeypatch.setattr(redguard, 'EXPORT_DIR', export)
    options = redguard.creature_options(config)
    assert [(o['ok'], o['tag']) for o in options] == [(built, 'Recommended'), (True, '')]
    assert redguard.creature_index(config) == (0 if built else 1)
    config[redguard.MODELS_KEY] = redguard.MODELS_VANILLA
    assert redguard.mode_asked(config) is not built
    redguard.save_creatures(SimpleNamespace(cfg=config, save=config.__setitem__), 1)
    assert config.get(oblivion.CREATURES_KEY) is (False if built else None) and redguard.mode_asked(config)
