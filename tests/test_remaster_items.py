"""Oblivion Remastered's item models: finding the game, unpacking it, and when the step has work."""
import struct
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from asset_convert.nif.sse_nif import NifFormat
from asset_convert.remaster import game_files, install, item_models, plans
from asset_convert.remaster.materials import MASTER, Look, Materials, linear, srgb, texture_key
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


def test_a_changed_choice_owes_that_games_step_and_the_same_one_does_not(monkeypatch):
    """Saving what was already chosen rebuilds nothing, and the other game keeps its answer from an older build."""
    owed = []
    monkeypatch.setattr(remaster, 'forget_step', lambda step, plugins: owed.append((step, list(plugins))))
    cfg = {install.ITEMS_KEY: install.ITEMS_REMASTER}
    session = SimpleNamespace(cfg=cfg, save=cfg.__setitem__)
    nehrim = remaster.ItemModels('Nehrim.esm', 'Nehrim')
    every = nehrim.chosen_groups(cfg)
    nehrim.save_mode(session, 1, every)
    assert not owed and len(every) == len(install.GROUPS)
    nehrim.save_mode(session, 0, every)
    assert owed == [('remaster', ['Nehrim.esm'])]
    assert install.wants_remaster(cfg, 'OBLIVION.esm') and not install.wants_remaster(cfg, 'Nehrim.esm')
    nehrim.save_mode(session, 1, {'weapons'})
    assert len(owed) == 2 and install.chosen_groups(cfg, 'Nehrim.esm') == {'weapons'}
    assert install.chosen_groups(cfg, 'Oblivion.esm') == every


def test_only_models_of_the_ticked_groups_are_redrawn():
    """A static is furniture by its folder; a model two groups share is redrawn with either."""
    models = {path: plans.Users(frozenset(kinds), ()) for path, kinds in (
        ('weapons/a.nif', [b'WEAP']), ('clutter/bowl.nif', [b'MISC', b'STAT']), ('clutter/magesguild/magetable.nif', [b'STAT']),
        ('clutter/soulgem.nif', [b'SLGM']), ('clutter/apple.nif', [b'INGR', b'STAT']))}
    assert set(plans.in_groups(models, {'weapons', 'alchemy'})) == {'weapons/a.nif', 'clutter/soulgem.nif'}
    assert set(plans.in_groups(models, {'furniture', 'ingredients'})) == {'clutter/magesguild/magetable.nif', 'clutter/apple.nif'}
    assert set(plans.in_groups(models, {key for key, _ in install.GROUPS})) == set(models)
    parsed = build_parser().parse_args(['--remaster-groups', 'weapons', 'plants'])
    assert parsed.remaster_groups == ['weapons', 'plants']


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


def test_mesh_sections_are_read_in_any_order_but_must_draw_the_whole_mesh():
    """Unreal need not save sections by first index; a set that leaves triangles out is not the mesh."""
    def body(*rows):
        """A section list as saved, and the offset of the position buffer after it."""
        saved = b''.join(struct.pack('<5i', *row, 0, 0).ljust(game_files.SECTION, b'\0') for row in rows)
        data = bytes(64) + struct.pack('<i', len(rows)) + saved + bytes(game_files.SECTION_TAIL)
        return data, len(data)

    data, at = body((1, 30, 5), (0, 0, 10))
    assert game_files.mesh_sections(data, at, 45) == [(1, 30, 5), (0, 0, 10)]
    with pytest.raises(ValueError):
        game_files.mesh_sections(data, at, 60)


def test_a_mesh_whose_petals_shrank_to_single_triangles_has_lost_parts():
    """Thirty stray triangles beside a stem are lost petals; the same thirty as squares are whole ones."""
    rng = np.random.default_rng(1)
    petals = rng.random((30, 4, 3)) + np.arange(30)[:, None, None] * 5
    corners = np.arange(120).reshape(30, 4)
    assert game_files.lost_parts(petals.reshape(-1, 3), corners[:, :3])
    assert not game_files.lost_parts(petals.reshape(-1, 3), np.vstack([corners[:, :3], corners[:, 1:]]))
    assert not game_files.lost_parts(petals.reshape(-1, 3), corners[:15, :3])


def test_a_model_that_moves_or_burns_is_left_alone():
    """Only lit shapes that never move are redrawn; flames, billboards, hinges and animation would be lost. A glow counts
    when it shows."""
    def model(*blocks, glow=0, strength=1.0):
        """A root holding one lit shape and `blocks`."""
        root, shape, shader = NifFormat.BSFadeNode(), NifFormat.NiTriShape(), NifFormat.BSLightingShaderProperty()
        shader.shader_flags_1.slsf_1_own_emit, shader.emissive_multiple = glow, strength
        shader.emissive_color.r = 1.0
        shape.bs_properties[0] = shader
        root.set_children([shape, *blocks])
        return root

    assert item_models.still(model()) and item_models.still(model(NifFormat.NiNode()))
    for strength, seen in ((0.0, False), (0.3, False), (1.0, True)):
        assert item_models.shines(model(glow=1, strength=strength), Path('.')) is seen
    animated = NifFormat.NiNode()
    animated.controller = NifFormat.NiTransformController()
    for block in (NifFormat.NiParticleSystem(), NifFormat.NiBillboardNode(), animated):
        assert not item_models.still(model(block))
    hinged = model()
    hinged.collision_object = NifFormat.bhkCollisionObject()
    hinged.collision_object.body = NifFormat.bhkRigidBody()
    assert item_models.still(hinged)
    hinged.collision_object.body.num_constraints = 1
    hinged.collision_object.body.constraints.update_size()
    hinged.collision_object.body.constraints[0] = NifFormat.bhkLimitedHingeConstraint()
    assert not item_models.still(hinged)


def _materials(values: dict, shaders: bytes) -> Materials:
    """Materials holding one instance `m` with `values`, whose master draws with `shaders`."""
    out = Materials(SimpleNamespace(references=lambda name: []))
    out.compiled = {MASTER: ({'MetalicMin': (0.0,), 'MetalicMax': (1.0,)}, {})}
    out.read = {'m': (MASTER, {'BaseColor Map': 'a/T_x_D', 'NNRM Map': 'a/T_x_NNRM', **values}, b''), MASTER: ('', {}, shaders)}
    return out


def test_a_recolor_counts_only_when_the_drawing_shaders_name_it():
    """The pewter tableware sets a dark tint that its shaders never use; an unread recolor keeps the original."""
    maps, tint = b'BaseColor Map NNRM Map ', {'BaseTint': (0.5, 0.5, 0.5, 1.0)}
    assert not _materials(tint, maps).look('m').recolored
    adjusted = {**tint, 'Base Color Adjustment': (0.25, 0.8, 0.1, 1.0)}
    look = _materials(adjusted, maps + b'BaseTint Base Color Adjustment').look('m')
    assert (look.tint, look.tint_amount, look.brightness, look.desaturation) == ((0.5, 0.5, 0.5), 0.25, 0.8, 0.1)
    with pytest.raises(ValueError, match='recolors'):
        _materials({'LiquidColor': (1.0, 0.0, 0.0, 1.0)}, maps + b'LiquidColor').look('m')


def test_a_tint_is_laid_over_the_texture_as_much_as_the_material_says():
    """Overlay in linear light, as the game's shader does: dark halves are doubled and multiplied, light ones screened."""
    look = Look('a/T_x_D', 'a/T_x_NNR', False, tint=(0.5, 0.25, 1.0))
    dark = np.full((1, 1, 3), srgb(np.array(0.2)) * 255)
    assert np.allclose(linear(look.recolor(dark) / 255)[0, 0], [0.2, 0.1, 0.4], atol=1e-6)
    half = replace(look, tint_amount=0.5)
    assert np.allclose(linear(half.recolor(dark) / 255)[0, 0], [0.2, 0.15, 0.3], atol=1e-6)


def test_desaturated_gold_is_gray_and_has_a_texture_of_its_own():
    """The silver nugget is the gold one without its color; both may share a sheet but not a file."""
    gold = Look('a/T_nugget_D', 'a/T_nugget_NNRM', False)
    silver = replace(gold, desaturation=1.0)
    pixel = silver.recolor(np.array([[[200.0, 160.0, 40.0]]]))[0, 0]
    assert np.ptp(pixel) < 0.01 and 40 < pixel[0] < 200
    assert np.allclose(gold.recolor(np.array([[[200.0, 160.0, 40.0]]])), [200, 160, 40], atol=0.01)
    assert texture_key('mic_gold', gold) == 'nugget' != texture_key('mic_silver', silver)
    assert texture_key('a/MIC_pod', replace(gold, glow=(1.0, 0.0, 1.0, None))) == 'pod_glow'


def test_a_glow_map_gives_back_the_light_the_game_adds():
    """Skyrim multiplies the surface, the glow map and its strength; half the mask of a glow of 2 is the surface itself."""
    drawn, share = np.full((1, 1, 3), 100.0), np.full((1, 1), 0.5)
    look = Look('a/T_x_D', 'a/T_x_NNRE', False, glow=(1.0, 0.0, 2.0, None))
    assert np.allclose(look.glow_map(drawn, share) / 255 * look.glow_times, 1.0)
    red = replace(look, glow=(0.1, 0.0, 1.0, (1.0, 0.0, 0.0)))
    seen = drawn / 255 * red.glow_map(drawn, share) / 255 * red.glow_times
    assert np.allclose(seen[0, 0], [0.05 ** (1 / 2.2), 0, 0], atol=0.01)
    assert replace(look, glow=None).glow_times == 0


def test_metal_is_read_from_its_slot_not_from_the_file_name():
    """The daedric dagger's metal map is called NNRE; in the metal slot it is metal, and gives off no light."""
    maps = b'BaseColor Map NNRM Map Opacity & Emissive Adjustment'
    look = _materials({'NNRM Map': 'a/T_x_NNRE', 'Emissive_Intensity': (1.0,)}, maps).look('m')
    assert look.metal == (0.0, 1.0) and look.glow is None
    rough, metal = look.surface(np.array([[[0, 0, 51, 255]]], np.uint8))
    assert np.isclose(rough[0, 0], 0.2) and metal[0, 0] == 1


def test_a_pane_keeps_its_original():
    """The glass of a lantern is seen through, which no plain look is."""
    with pytest.raises(ValueError, match='seen through'):
        _materials({}, b'BaseColor Map NNRM Map RefractionDepthBias').look('m')


def test_a_cooked_mesh_is_read_whole(monkeypatch):
    """A square of two triangles: axes and scale turned, one section with its material."""
    corners = np.array([[0, 0, 0], [0, 1, 0], [1, 1, 0], [1, 0, 0]], '<f4') * game_files.UNIT_CM
    up = np.tile(np.array([127, 0, 0, 0, 0, 0, 127, 0], 'i1'), (4, 1))
    index = np.array([0, 1, 2, 0, 2, 3], '<u2')
    array = lambda data, size, count: struct.pack('<2I', size, count) + data.tobytes()
    section = struct.pack('<5i', 0, 0, 2, 0, 0).ljust(game_files.SECTION, bytes(1))
    body = (bytes(8) + struct.pack('<i', 1) + game_files.SLOT + struct.pack('<i', -1) + bytes(8)
            + struct.pack('<i', 1) + section + bytes(range(1, game_files.SECTION_TAIL + 1))
            + struct.pack('<2I', 12, 4) + array(corners, 12, 4) + bytes(2) + struct.pack('<4I', 1, 4, 0, 0)
            + array(up, 8, 4) + array(np.zeros((4, 2), '<f2'), 4, 4) + bytes(10) + struct.pack('<I', 0) + array(index, 2, 6))
    package = SimpleNamespace(body=lambda: body, imported=lambda number: 'Art/MIC_square')
    monkeypatch.setattr(game_files, 'Package', lambda file: package)
    (material, rows, triangles), = game_files.static_mesh(Path('SM_square.uasset'))
    assert material == 'Art/MIC_square' and len(triangles) == 2
    assert np.allclose(rows[:, :3], [[0, 0, 0], [0, -1, 0], [1, -1, 0], [1, 0, 0]])
    a, b, c = (rows[triangles[0, i], :3] for i in range(3))
    assert np.cross(b - a, c - a)[2] > 0
