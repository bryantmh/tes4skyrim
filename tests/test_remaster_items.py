"""Oblivion Remastered's item models: finding the game, unpacking it, and when the step has work."""
import struct
from pathlib import Path
from types import SimpleNamespace

import pytest

from asset_convert.remaster import game_files, install
from convert_cli import build_parser, selected_steps, unscoped_steps
from core.gui import remaster


@pytest.fixture
def game(tmp_path):
    """An install folder holding only the two files that identify the game."""
    root = tmp_path / 'Oblivion Remastered'
    for file in (root / install.PAKS / 'OblivionRemastered-Windows.utoc', root / install.DATA / 'Oblivion.esm'):
        file.parent.mkdir(parents=True)
        file.touch()
    return root


def test_the_install_is_found_from_any_folder_in_or_just_above_it(game):
    """The user may pick the game's folder, its Data folder or the Steam library folder; another game is refused."""
    assert install.install_root(game) == game
    assert install.install_root(game / install.DATA) == game
    assert install.install_root(game.parent) == game
    other = game.parent / 'Oblivion'
    other.mkdir()
    assert install.install_root(other) is None


def test_a_chosen_folder_that_is_gone_is_not_replaced_by_steams(tmp_path, monkeypatch, game):
    """Steam's copy serves only a user who never picked one."""
    monkeypatch.setattr(install, 'steam_installs', lambda: [str(game)])
    assert install.find_install({}) == game
    assert install.find_install({install.ROOT_KEY: str(tmp_path / 'gone')}) is None


def test_the_step_has_work_only_for_its_games_while_chosen_or_still_built(tmp_path):
    """Off with nothing built is no work; off with the mod still there is its removal."""
    on, off = {install.ITEMS_KEY: install.ITEMS_REMASTER}, {}
    assert install.has_work('nehrim.ESM', on, tmp_path)
    assert not install.has_work('Knights.esp', on, tmp_path)
    assert not install.has_work('Oblivion.esm', off, tmp_path)
    (tmp_path / install.MOD_NAMES['Oblivion.esm']).mkdir()
    assert install.has_work('Oblivion.esm', off, tmp_path)


def test_meshes_bring_the_items_and_the_step_runs_alone_after_the_pack():
    """A redrawn model carries the converted model's collision, so it follows Meshes."""
    parser = build_parser()
    assert selected_steps(parser.parse_args(['--meshes-only'])) == ['meshes', 'pack_bsa', 'remaster']
    assert selected_steps(parser.parse_args(['--import-only'])) == ['import', 'pack_bsa']
    alone = parser.parse_args(['--remaster-only', '--only', 'apple01'])
    assert selected_steps(alone) == ['remaster'] and unscoped_steps(alone, ['remaster']) == ['remaster']


def test_a_changed_choice_owes_the_step_and_the_same_one_does_not(monkeypatch):
    """Saving what was already chosen rebuilds nothing."""
    owed = []
    monkeypatch.setattr(remaster, 'forget_step', lambda step, plugins: owed.append((step, sorted(plugins))))
    cfg = {}
    session = SimpleNamespace(cfg=cfg, save=cfg.__setitem__)
    remaster.save_mode(session, 0)
    assert not owed
    remaster.save_mode(session, 1)
    assert owed == [('remaster', ['Nehrim.esm', 'Oblivion.esm'])] and install.wants_remaster(cfg)


def _unpacker(tmp_path, monkeypatch, lost=()):
    """A Remaster over nine packages whose unpacker writes all but `lost`, and the list its runs are recorded in."""
    names, runs = [f'Art/SM_{i}' for i in range(9)], []

    def run(self, command, *args):
        """List the packages, or write the ones asked for."""
        if command == 'list':
            return '\n'.join(f'../Content/{n}.uasset' for n in names)
        asked = [a for a in args if a.startswith('Content/')]
        runs.append((len(asked), (tmp_path / game_files.OODLE).is_file()))
        (tmp_path / game_files.OODLE).touch()
        for name in (a.removeprefix('Content/').removesuffix('.uasset') for a in asked):
            if name not in lost:
                self.path(name).parent.mkdir(parents=True, exist_ok=True)
                self.path(name).touch()
        return ''

    monkeypatch.setattr(game_files.Remaster, '_run', run)
    return game_files.Remaster(tmp_path / 'retoc.exe', tmp_path / 'x.utoc', tmp_path / 'work'), names, runs


def test_the_first_unpacker_run_goes_alone(tmp_path, monkeypatch):
    """Runs started together would each download the Oodle library over the others' copy, and fail."""
    remade, names, runs = _unpacker(tmp_path, monkeypatch)
    remade.unpack(names)
    assert sum(count for count, _ in runs) == 9 and [ready for _, ready in runs] == [False] + [True] * (len(runs) - 1)
    remade.unpack(names)
    assert sum(count for count, _ in runs) == 9


def test_a_package_the_unpacker_leaves_out_stops_the_step(tmp_path, monkeypatch):
    """retoc exits with success even when it could not read a package."""
    remade, names, _ = _unpacker(tmp_path, monkeypatch, lost=['Art/SM_4'])
    with pytest.raises(RuntimeError, match='SM_4'):
        remade.unpack(names)


def test_a_texture_is_read_at_the_mip_just_large_enough(tmp_path):
    """Three mips of one color each; the one read is the smallest with the wanted side."""
    file = Path(tmp_path, 'T_x_D.uasset')
    kind = b'PF_DXT1\0'
    file.with_suffix('.uexp').write_bytes(struct.pack('<i', len(kind)) + kind + bytes(12) + struct.pack('<2i', 64, 64))
    mips = [struct.pack('<2HI', color, color, 0) * (side // 4) ** 2 for side, color in ((64, 0xF800), (32, 0x07E0), (16, 0x001F))]
    file.with_suffix('.ubulk').write_bytes(b''.join(mips))
    for side, shown, color in ((64, 64, (255, 0, 0)), (32, 32, (0, 255, 0)), (20, 32, (0, 255, 0)), (4, 16, (0, 0, 255))):
        pixels = game_files.texture_pixels(file, side)
        assert pixels.shape == (shown, shown, 4) and tuple(pixels[0, 0, :3]) == color
