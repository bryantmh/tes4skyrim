"""Baked faces: carrying a head's offsets over, the age axis, a race's kind, Fallout head parts.

See: docs/commentary/asset_convert_facegen.md#baked-faces
"""

import struct
from pathlib import PureWindowsPath
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image

from asset_convert.character import ear_cover, face_bake, face_light, face_paint_kept, face_range, face_skin, face_stage, facegen_shape, hair_layers, head_parts, race_parts
from asset_convert.character.face_stage_falloutnv import resolved_people
from asset_convert.character.facegen_ctl import read_age_axis
from asset_convert.character.facegen_egt import own_texture_tint
from asset_convert.character.race_skin_falloutnv import own_skin_folder
from tes5_import.actors.npc_face_mapper import build_pnam_subs
from tes5_import.base import vanilla_races
from tes5_import.record_types import race_falloutnv as rf
from tes5_import.record_types import race_parts as head_part_records
from tes5_import.record_types.face_falloutnv import convert_HDPT

QUAD = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [1, 1, 0]], dtype=float), np.array([[0, 1, 2], [1, 3, 2]])


def test_a_point_reads_the_nearest_spot_on_the_surface():
    """A point above a quad lands on it, between the corners it stands over."""
    verts, faces = QUAD
    ids, weights = facegen_shape.nearest_on(np.array([[0.25, 0.25, 3.0]]), verts, faces)
    assert np.einsum('vk,vkc->vc', weights, verts[ids])[0] == pytest.approx((0.25, 0.25, 0.0))


def test_an_egm_mode_is_scaled_by_its_own_factor():
    """Each mode's int16 offsets are multiplied by the float before them."""
    head = b'FREGM002' + struct.pack('<4I', 1, 2, 0, 0) + bytes(40)
    data = head + struct.pack('<f3h', 0.5, 2, 4, 6) + struct.pack('<f3h', 2.0, 1, 1, 1)
    assert facegen_shape.read_egm(data).tolist() == [[[1, 2, 3]], [[2, 2, 2]]]


def test_the_age_axis_follows_the_linear_controls():
    """Age sits past every basis's named controls."""
    sizes = (2, 1, 1, 1)
    data = b'FRCTL001' + bytes(8) + struct.pack('<4I', *sizes)
    for size in sizes:
        data += struct.pack('<I', 1) + bytes(4 * size) + struct.pack('<I', 3) + b'abc'
    weights, offset = read_age_axis(data + struct.pack('<3f', 1.5, -2.0, 30.0))
    assert weights.tolist() == [1.5, -2.0] and offset == 30.0


def _flat_layout(keep):
    """A 2x2 head texture whose texels read a source texture of the same layout."""
    cells = np.array([[0, 0], [1, 0], [0, 1], [1, 1]])
    return face_skin.Layout(2, cells, (cells + 0.5) / 2, np.full((4, 1), keep), np.tile(np.eye(2), (4, 1, 1)),
                            np.tile(np.eye(3)[:2], (4, 1, 1)))


def test_the_bald_name_an_empty_hair_and_the_bake_draws_none():
    """A FaceGen face without hair names Skyrim's model-less part, which keeps the race's default hair out of the head."""
    rec = {'FormID': '00000001', 'RNAM.Race': '00000907', 'FGGS': '00'}
    assert struct.pack('<4sHI', b'PNAM', 4, 0xEE85C) in build_pnam_subs(rec, 'NordRace')
    assert struct.pack('<I', 0xEE85C) not in build_pnam_subs({**rec, 'FGGS': ''}, 'NordRace')
    hair, empty = (b'PNAM', struct.pack('<I', face_bake.HAIR)), ('skyrim.esm', 0xEE85C)
    default = ('skyrim.esm', 1)
    world = SimpleNamespace(parts={empty: [hair], default: [hair, (b'MODL', b'hair.nif')]})
    race = [(b'NAM0', b''), (b'MNAM', b''), (b'INDX', b''), (b'HEAD', default)]
    assert face_stage.head_parts(world, [(b'PNAM', empty)], race, 0) == []


def test_pores_carry_over_but_a_crease_does_not():
    """Skyrim's fine relief is kept on plain skin and fades out at a sculpted feature."""
    side = 1024
    cells = np.stack(np.meshgrid(np.arange(side), np.arange(side)), axis=-1).reshape(-1, 2)
    layout = face_skin.Layout(side, cells, cells / side, np.ones((len(cells), 1)), None, None)
    tilt = np.random.default_rng(1).normal(0, 0.02, (len(cells), 2)).astype(np.float32)
    crease = np.abs(cells[:, 0] - 512) < 2
    tilt[crease] += 0.6
    fine, plain = face_skin.pores(layout, tilt)
    far = np.abs(cells[:, 0] - 512) > 60
    assert plain[crease].max() < 0.1 and np.median(plain[far]) > 0.8
    assert np.abs(fine[crease]).max() < 0.1 and fine[far].std() > 0.004


def _tinted(layout, colors, shown, own, skin):
    """The FaceTint of a face whose source paint is all kept."""
    return face_skin.solve_tint(layout, face_skin.toned(layout, colors.reshape(-1, 3), own, skin), shown, skin, 1.0, 0.0)


def test_a_solved_tint_draws_the_sources_shades_around_the_bodys_tone():
    """A texel twice as dark as the others is drawn twice as dark; the average is the body's; the neck is the body's tint."""
    wanted, plain, skin = np.full((2, 2, 3), 0.5), np.full((2, 2, 3), 0.3), np.array([0.6, 0.6, 0.6])
    wanted[0, 0] = 0.25
    texels = plain.reshape(-1, 3)
    drawn = face_skin.blended(plain, _tinted(_flat_layout(1.0), wanted, texels, texels, skin))
    assert drawn[0, 0, 0] == pytest.approx(drawn[1, 1, 0] / 2)
    assert drawn[..., 0].mean() == pytest.approx(face_skin.blended(0.3, 0.6))
    assert _tinted(_flat_layout(0.0), wanted, texels, texels, skin) == pytest.approx(0.6)


def test_a_shared_texture_is_what_mid_gray_leaves_alone():
    """The shared color is drawn at the wearers' own brightness, so their usual tint is mid gray."""
    face, own, skin = np.full((2, 2, 3), 0.5), np.full((2, 2, 3), 0.3), np.array([0.2, 0.2, 0.2])
    shown = face_skin.shared_diffuse(_flat_layout(1.0), face, own, skin)
    assert _tinted(_flat_layout(1.0), face, shown.reshape(-1, 3), own.reshape(-1, 3), skin) == pytest.approx(0.5)


def _square_layout(side):
    """A head texture of `side` texels, all of it skin on the source's face."""
    cells = np.stack(np.meshgrid(np.arange(side), np.arange(side)), axis=-1).reshape(-1, 2)
    return face_skin.Layout(side, cells, cells / side, np.ones((side * side, 1)), None, None, np.zeros((side * side, 1)))


def test_a_marked_skin_keeps_all_its_paint_and_a_plain_one_its_features():
    """Stripes as strong as a Dremora's count as paint, a slow gradient does not."""
    layout = _square_layout(128)
    across = layout.cells[:, :1] / 128
    assert face_paint_kept.kept_paint(layout, np.repeat(0.5 + 0.05 * across, 3, axis=1)).max() == 0
    assert face_paint_kept.kept_paint(layout, np.repeat(0.5 + 0.2 * np.sin(across * 80), 3, axis=1)).min() == 1


def test_a_races_dark_forehead_is_evened_but_the_textures_marks_stay():
    """A half darkened by the color shift ends near the other; a half dark in the texture itself stays dark."""
    layout = _square_layout(128)
    top = layout.cells[:, 1:] < 64
    dark, bare = np.where(top, 0.3, 0.5) * np.ones(3), np.full((128 * 128, 3), 0.5)
    ratio = lambda colors: colors[5 * 128].mean() / colors[-5 * 128].mean()
    assert ratio(face_paint_kept.evened(layout, dark, face_paint_kept.unevenness(layout, bare))) > 0.8
    assert ratio(face_paint_kept.evened(layout, dark, face_paint_kept.unevenness(layout, dark))) == pytest.approx(0.6)


def _face_layout(side):
    """A square of skin without lips, eyes or brows."""
    layout = _square_layout(side)
    layout.lips, layout.plain = np.zeros((side * side, 1)), np.ones((side * side, 1))
    return layout


def _socket(layout, color):
    """How the middle of a spot of `color` on pale skin is drawn without its painted light."""
    spot = np.linalg.norm(layout.cells - layout.size / 2, axis=1, keepdims=True) < layout.size / 10
    return face_light.unlit(layout, np.where(spot, color, (0.5, 0.45, 0.4)))[layout.size * layout.size // 2 + layout.size // 2]


def test_a_painted_shadow_is_lifted_and_a_trace_of_it_stays():
    """A socket at 0.3 of the skin's brightness is drawn at over 0.6 of it, and still darker than the skin."""
    lit = _socket(_face_layout(128), np.array((0.15, 0.135, 0.12)))
    assert 0.6 < lit.mean() / 0.45 < 0.95


def test_a_sick_eyes_red_is_no_shadow():
    """A red ring stays much redder than a brown shadow is drawn."""
    redness, layout = lambda color: color[0] / color[2], _face_layout(128)
    assert redness(_socket(layout, np.array((0.3, 0.05, 0.05)))) > 1.2 * redness(_socket(layout, np.array((0.15, 0.135, 0.12))))


def test_a_small_bump_map_is_smoothed_and_a_steep_one_held():
    """The edge of a texel softens more for a 256 map than for a 1024 one, and no slope passes the limit."""
    layout = _face_layout(256)
    tilt = np.where(layout.cells[:, :1] < 128, 0.8, 0.0) * np.array((1.0, 0.0))
    edge = lambda side: np.ptp(face_light.eased(layout, tilt, side, 0.3)[127:129, 0])
    assert edge(256) < edge(1024) and np.abs(face_light.eased(layout, tilt, 1024, 0.3)).max() <= 0.3


@pytest.mark.parametrize('female', (0, 1))
def test_a_face_is_held_to_skyrims_range(female):
    """The average head stays, a feature ten deviations out ends within 2.5, and a child's head or a race's own shape is not judged."""
    with np.load(face_range.table(female)) as shapes:
        average, feature = shapes['average'].astype(float), shapes['features'][0].astype(float) * shapes['spreads'][0]
    free = np.ones((len(average), 1))
    transfer = SimpleNamespace(target=SimpleNamespace(verts=average), strength=free, on_ears=lambda points: np.zeros(len(points)))
    still, wild = np.zeros_like(average), 10 * feature.reshape(-1, 3)
    assert np.allclose(face_range.held(transfer, still, female, 0.0), 0)
    assert face_range.held(transfer, wild, female, 0.0).ravel() @ feature / (feature @ feature) == pytest.approx(2.5, abs=0.05)
    assert np.allclose(face_range.held(transfer, wild, female, wild), wild)
    assert face_range.held(transfer, still[:9] + 9, female, 0.0).max() == 9
    transfer.strength = np.where(average[:, 2:] < 0, 0.0, 1.0)
    neck = average[:, 2] < 0
    assert np.array_equal(face_range.held(transfer, wild, female, 0.0)[neck], wild[neck])


def test_an_ear_keeps_its_shape():
    """Every vertex wholly on an ear moves alike, by what the skin around it moves."""
    moves, ears = np.array([[5.0], [9.0], [1.0], [2.0]]), np.array([[1.0], [1.0], [0.3], [0.0]])
    assert np.allclose(face_range.beside_ears(moves, ears, np.ones((4, 1))).ravel(), (1, 1, 1, 2))


def test_skyrims_detail_survives_the_tint_away_from_the_sources_paint():
    """A speck of Skyrim's skin is drawn where only soft colors are kept, and tinted away where the paint is."""
    layout = _square_layout(64)
    shown, wanted, skin = np.full((64 * 64, 3), 0.3), np.full((64 * 64, 3), 0.3), np.full(3, 0.5)
    speck = 32 * 64 + 32
    shown[speck] = 0.25
    for paint, there in ((0.0, True), (1.0, False)):
        tint = face_skin.solve_tint(layout, wanted, shown, skin, paint, 0.1)
        drawn = face_skin.blended(shown, tint.reshape(-1, 3))
        assert (drawn[speck, 0] < 0.95 * drawn[0, 0]) == there


def test_the_rows_of_an_egt_are_read_from_the_chin_up():
    """The file's first row is the image's last."""
    data = b'FREGT003' + struct.pack('<3I', 2, 1, 1) + bytes(44) + struct.pack('<f', 255.0) + bytes([1, 2] * 3)
    scale, plane = face_skin.color_planes(data)[0]
    assert (scale * plane[:, 0, 0]).tolist() == pytest.approx([2, 1])


def test_a_point_passes_over_a_nearer_surface_that_faces_away():
    """A cheek reads the skin above it, not the mouth's lining just beneath."""
    verts, faces = QUAD
    both = np.vstack([verts + (0, 0, 1.0), verts])
    ids, _weights = facegen_shape.nearest_on(np.array([[0.4, 0.4, 0.2]]), both, np.vstack([faces, faces[:, ::-1] + 4]),
                                             told=(np.array([[0.0, 0.0, 1.0]]), np.repeat([[0, 0, 1.0], [0, 0, -1.0]], 4, axis=0)))
    assert ids.max() < 4


def test_an_eyeball_grows_and_moves_with_its_lids():
    """Lids twice as far apart and one unit up take the ball along."""
    lids = np.array([[-1.0, 0, 0], [1, 0, 0], [0, 0, 1], [0, 0, -1]])
    eye = lids * 0.9
    moved = face_bake._follow(face_bake.EYES, eye + (5, 0, 0), lids + (5, 0, 0), None, lids + (0, 0, 1.0))
    assert moved == pytest.approx(eye + (0, 0, 1.0))


def test_a_mouth_goes_where_its_lips_go_and_is_not_pushed_through_them():
    """The lining behind a flat face keeps its depth when the face moves; it is moved by nothing else."""
    grid = np.array([(x, 0.0, z) for x in range(9) for z in range(9)], dtype=float)
    lining = np.array([[4.0, -0.05, 4.0], [4.5, -2.0, 4.0], [3.5, 0.3, 4.5]])
    moved = face_bake._follow(face_bake.MOUTH, lining, grid, None, np.tile([0.5, -1.0, 0.25], (len(grid), 1)))
    assert moved == pytest.approx(np.tile([0.5, -1.0, 0.25], (3, 1)))


def test_the_whole_edge_of_a_neck_stays_on_the_body_where_it_rises_at_the_back():
    """A tube with a slanted open bottom keeps every vertex of that edge, however high, and none of its open top."""
    turn = np.linspace(0, 2 * np.pi, 12, endpoint=False)
    rings = [np.stack([4 * np.cos(turn), 4 * np.sin(turn), low + (3 - low / 3) * (1 - np.sin(turn))], axis=1) for low in (0.0, 5.0, 9.0)]
    faces = [face for r in (0, 12) for i in range(12) for j in [(i + 1) % 12]
             for face in ((r + i, r + j, r + 12 + i), (r + j, r + 12 + j, r + 12 + i))]
    neck = SimpleNamespace(verts=np.vstack(rings), faces=np.array(faces))
    assert sorted(facegen_shape.neck_edge(neck)) == list(range(12))


def test_a_hair_with_its_extra_part_is_drawn_solid_and_once_more_for_its_ends():
    """The extra part that repeats a hair's mesh is that hair's see-through ends; any other part stays as it is."""
    hair, mouth = ('Hair', face_bake.HAIR, 'hair.nif'), ('Mouth', face_bake.MOUTH, 'mouth.nif')
    ends = ('HairEnds', face_bake.EXTRA, 'hair.nif')
    assert face_stage._layers([hair, mouth, ends]) == [(hair, False), (mouth, None), (('HairEnds', face_bake.HAIR, 'hair.nif'), True)]
    assert face_stage._layers([hair, mouth]) == [(hair, None), (mouth, None)]
    beard = ('Beard', face_bake.BEARD, 'beard.nif')
    assert face_stage._layers([beard, ('BeardEnds', face_bake.EXTRA, 'beard.nif')])[1] == (('BeardEnds', face_bake.BEARD, 'beard.nif'), True)


@pytest.mark.parametrize('kind, ends, flags, threshold', [
    (face_bake.HAIR, False, 0x12EC, 128), (face_bake.HAIR, True, 0x12ED, 16), (face_bake.HAIR, None, 0x12ED, 16),
    (face_bake.BEARD, False, 0x12EC, 128), (face_bake.BEARD, True, 0x10ED, 16), (face_bake.BEARD, None, 0x10ED, 16)])
def test_solid_hair_is_cut_and_its_ends_blend(kind, ends, flags, threshold):
    """Only the solid layer stops blending, so that nothing shows through it."""
    prop = face_bake.NifFormat.NiAlphaProperty()
    prop.flags, prop.threshold = 0x12EC, 16
    face_bake._paint(SimpleNamespace(bs_properties=[prop]), face_bake.Part('Hair', kind, b'', ends=ends), face_bake.Look(''))
    assert (prop.flags, prop.threshold) == (flags, threshold)


def test_a_race_beard_brings_an_extra_part_for_its_ends():
    """The beard's HNAM is the extra part, which shares its mesh and is not offered to the player."""
    written = {}
    writer = SimpleNamespace(derive_formid=lambda site, key: len(site), add_record=lambda sig, blob: written.setdefault(struct.unpack_from('<I', blob, 12)[0], blob))
    fid = head_part_records._write_part(writer, race_parts.RacePart('Beard', 'beard.nif', 'beard.dds', 'beard'))
    beard, ends = written.pop(fid), *written.values()
    assert b'HNAM' + struct.pack('<HI', 4, next(iter(written))) in beard and b'HNAM' not in ends
    assert b'PNAM' + struct.pack('<HI', 4, face_bake.BEARD) in beard and b'PNAM' + struct.pack('<HI', 4, face_bake.EXTRA) in ends
    assert b'DATA' + struct.pack('<HB', 1, 14) in ends


def test_only_hair_on_the_skin_keeps_its_soft_ends(monkeypatch):
    """Of two strands, the one a unit and more off the skin loses its see-through ends; a shape that never blends has none."""
    prop, (skin, faces) = face_bake.NifFormat.NiAlphaProperty(), QUAD
    strands, tris, kept = np.vstack([skin[:3] + (0, 0, .5), skin[:3] + (0, 0, 2.0)]), np.array([[0, 1, 2], [3, 4, 5]]), []
    monkeypatch.setattr(face_bake, 'positions', lambda shape: strands)
    monkeypatch.setattr(face_bake, 'slot_shape', lambda shape: SimpleNamespace(tris=tris))
    monkeypatch.setattr(face_bake, 'keep_triangles', lambda cut, keep: kept.extend(keep.tolist()) or keep.any())
    head = skin, faces, np.zeros(skin.shape)
    assert face_bake._ends_on_skin(SimpleNamespace(bs_properties=[prop]), head) and kept == [True, False]
    assert not face_bake._ends_on_skin(SimpleNamespace(bs_properties=[]), head)


def test_the_neck_thins_as_the_weight_falls():
    """Weight 100 keeps the head's neck, weight 0 takes the whole thinning morph."""
    thin = np.array([[0.0, -2.0, 0.0]])
    transfer = SimpleNamespace(target=SimpleNamespace(moved={'skinnymorph': thin}), offsets=lambda face: np.zeros((1, 3)))
    for weight, share in ((100.0, 0.0), (75.0, 0.25), (0.0, 1.0)):
        moved = face_stage.head_offsets(transfer, {'face': None, 'weight': weight, 'whole': False})
        assert np.allclose(moved, thin * share)


def test_a_painted_skin_keeps_its_color_under_mid_gray():
    """A race's own texture drawn as itself takes Skyrim's neutral tint."""
    assert own_texture_tint((120, 80, 60), (120, 80, 60)) == pytest.approx((128, 128, 128), abs=1)


def _race(head, texture, body, flags='0'):
    """A Fallout RACE export record."""
    return {'FormID': '00003B3E', 'DATA.Flags': flags, 'MalePart[0].Model': 'Characters/Head/' + head,
            'MalePart[0].Texture': 'Characters/' + texture, 'MaleBody[0].Texture': 'Characters/' + body}


def test_only_the_ghoul_has_a_skin_of_its_own():
    """Raiders share the human head, elders the human body, and a child is never repainted."""
    ghoul = _race('HeadGhoul.NIF', 'Ghoul/HeadHuman.dds', 'Ghoul/UpperBodyMale.dds')
    assert own_skin_folder(ghoul, False) == str(PureWindowsPath('Characters/Ghoul'))
    assert not own_skin_folder(_race('HeadHuman.NIF', 'Raider/HeadHuman.dds', 'Raider/UpperBodyMale.dds'), False)
    assert not own_skin_folder(_race('HeadOld.NIF', 'Old/HeadHuman.dds', 'Male/UpperBodyMale.dds'), False)
    assert not own_skin_folder(_race('HeadChild.NIF', 'Child/HeadHuman.dds', 'Child/UpperBodyMale.dds', '4'), False)


def test_old_is_an_age_and_old_aged_is_the_elder(monkeypatch):
    """The aged texture keeps the grown race; the sagging head mesh is Skyrim's elder."""
    monkeypatch.setattr(rf, 'is_fallout_source', lambda: True)
    rf.register_races({'RACE': [_race('HeadHuman.NIF', 'Male/HeadHumanOld.dds', 'Male/UpperBodyMale.dds'),
                                dict(_race('HeadOld.NIF', 'Old/HeadHuman.dds', 'Male/UpperBodyMale.dds'), FormID='000987DF')]}, None)
    dad, lyons = (race for _fid, race in sorted(rf.races().items()))
    assert (dad.vanilla, dad.old) == (rf.NORD, True) and (lyons.vanilla, lyons.old) == (rf.ELDER, False)
    rf.register_races({}, None)


def test_a_head_whose_expressions_move_nothing_has_no_face():
    """Morroblivion's Ash Ghoul has every expression, all empty: no eyes or lips to find."""
    still = {name: np.zeros((4, 3)) for name in ('blinkleft', 'blinkright', 'browupleft', 'browupright', 'bmp')}
    assert not facegen_shape.expressive(SimpleNamespace(moved=still))
    assert facegen_shape.expressive(SimpleNamespace(moved={name: offsets + 1 for name, offsets in still.items()}))


def test_a_beard_is_facial_hair_with_its_texture_swap():
    """BeardThin converts to HDPT type 4 naming its mesh and the swapped texture set."""
    data = convert_HDPT({'FormID': '0002F21F', 'EditorID': 'BeardThin', 'Model.MODL': 'Characters/Hair/BeardThin.NIF',
                         'Model.MODS[0].TextureSet': '0009F926'})
    assert b'PNAM\x04\x00\x04\x00\x00\x00' in data and b'beardthin.nif\x00' in data and b'TNAM' in data


def test_an_esp_measures_faces_against_its_masters_and_keeps_an_overrides_owner(tmp_path):
    """One Nord in an ESP still differs from the average, and an override stays its master's NPC."""
    def npc(fid, first):
        """An NPC record whose first coefficient is `first`."""
        face = struct.pack('<50f', first, *[0.0] * 49).hex()
        return f"---RECORD_BEGIN---\nSignature=NPC_\nFormID={fid}\nRNAM.Race=00000007\nACBS.Flags=0\nFGGS={face}\nFGGA={'00' * 120}\n"
    race = (f"---RECORD_BEGIN---\nSignature=RACE\nFormID=00000007\nFacePart[0].Model=head.nif\nFGGS={'00' * 200}\nFGGA={'00' * 120}\n")
    (tmp_path / 'sources.json').write_text('{}', encoding='utf-8')
    for name, header, people in (('Base.esm', '', npc('00000100', 1.0) + npc('00000101', 3.0)),
                                 ('Add.esp', 'Master[0]=Base.esm\n', npc('01000200', 6.0) + npc('00000100', 2.0))):
        folder = tmp_path / name
        folder.mkdir()
        (folder / '_HEADER.txt').write_text(f'---RECORD_BEGIN---\nSignature=TES4\n{header}', encoding='utf-8')
        (folder / 'NPC_.txt').write_text(people, encoding='utf-8')
    (tmp_path / 'Base.esm' / 'RACE.txt').write_text(race, encoding='utf-8')
    faces = face_stage.source_faces(tmp_path / 'Add.esp')
    assert {who: face[2][1][0] for who, face in faces.items()} == {('', 0x200): 3.0, ('base.esm', 0x100): -1.0}


def test_a_fallout_stub_wears_its_templates_face(tmp_path):
    """A mod's stub reaches its master's raider through a list: that face, race and sex, not its placeholder's.

    See: docs/commentary/tes5_import_falloutnv_actors.md#a-claimed-category-is-never-the-stubs
    """
    def record(sig, fid, *lines):
        """One export record."""
        return '\n'.join(['---RECORD_BEGIN---', f'Signature={sig}', f'FormID={fid}', *lines, ''])
    texts = {'sources.json': '{}',
             'Base.esm/_HEADER.txt': record('TES4', '00000000'),
             'Base.esm/NPC_.txt': record('NPC_', '00000100', 'RNAM.Race=0000BF72', 'FGGS=AA', 'ACBS.Flags=1'),
             'Base.esm/LVLN.txt': record('LVLN', '00000200', 'Entry[0].FormID=00000100'),
             'Add.esp/_HEADER.txt': record('TES4', '00000000', 'Master[0]=Base.esm'),
             'Add.esp/NPC_.txt': record('NPC_', '01000300', 'RNAM.Race=00000019', 'FGGS=BB', 'ACBS.Flags=8',
                                        'ACBS.TemplateFlags=65', 'TPLT.Template=00000200')}
    for name, text in texts.items():
        (tmp_path / name).parent.mkdir(exist_ok=True)
        (tmp_path / name).write_text(text, encoding='utf-8')
    stub, = resolved_people(tmp_path / 'Add.esp')
    assert (stub['RNAM.Race'], stub['FGGS'], stub['ACBS.Flags']) == ('0000BF72', 'AA', '9')


def test_a_bake_keeps_the_skins_a_sibling_plugins_faces_wear(tmp_path):
    """Plugins of one mod share a folder: a texture no face there names is dropped, and a face whose texture is gone."""
    shared = tmp_path / 'textures' / face_stage.face_paint.shared_folder()
    heads = tmp_path / 'meshes/actors/character/facegendata/facegeom/first.esm'
    for folder in (shared, heads):
        folder.mkdir(parents=True)
    for name in ('head_new', 'head_new_n', 'head_sibling', 'head_sibling_n', 'head_old', 'head_old_n'):
        (shared / f'{name}.dds').write_bytes(b'')
    for number, worn in ((1, 'head_sibling'), (2, 'head_old'), (3, 'head_gone')):
        (heads / f'{number:08x}.nif').write_bytes(f'|{face_stage.face_paint.shared_folder()}/{worn}.dds|'.encode())
    face_stage.prune_shared(tmp_path, {'head_new'}, {'first.esm\\00000002.nif'})
    assert {p.stem for p in shared.iterdir()} == {'head_new', 'head_new_n', 'head_sibling', 'head_sibling_n'}
    assert {p.stem for p in heads.iterdir()} == {'00000001', '00000002'}


def test_a_strand_layer_covers_the_hair_by_its_alpha():
    """Where the layer is opaque it shows, elsewhere the diffuse does; transparency stays the diffuse's."""
    layer = Image.fromarray(np.array([[[200, 100, 50, 255], [200, 100, 50, 0]]], dtype=np.uint8), 'RGBA')
    out = np.asarray(hair_layers.blended(Image.new('RGBA', (2, 1), (10, 20, 30, 77)), layer))
    assert out.tolist() == [[[200, 100, 50, 77], [10, 20, 30, 77]]]


def test_a_part_sunk_into_the_skin_is_raised_clear_of_it():
    """Every corner of a flat part under a flat skin ends the asked distance above it."""
    verts, faces = QUAD
    part = verts * 0.5 + (0.25, 0.25, -0.2)
    raised = facegen_shape.clear_of_skin(part, faces, verts, faces, 0.1)
    assert raised[:, 2] == pytest.approx([0.1] * 4)


def test_a_childs_tint_is_scaled_by_its_races_default_tone(monkeypatch):
    """A child's brighter texture takes the darker tint its race defaults to; a grown one's stays."""
    tones = {vanilla_races.NORD: (200, 100, 50), vanilla_races.NORD_CHILD: (100, 50, 25)}
    monkeypatch.setattr(vanilla_races, '_vanilla_options', lambda race, female: SimpleNamespace(usual=tones[race]))
    assert vanilla_races.child_tint((80, 60, 40), vanilla_races.NORD_CHILD, False) == (40, 30, 20)
    assert vanilla_races.child_tint((80, 60, 40), vanilla_races.NORD, False) == (80, 60, 40)


def test_a_skin_tint_keeps_to_the_tones_skyrim_offers():
    """A near-black orange is lifted to a Redguard's darkest hue; a tone inside the range stays as it is."""
    dark, inside = (vanilla_races.within_tones(rgb, rf.NORD, False) for rgb in ((28, 14, 0), (171, 137, 108)))
    assert inside == (171, 137, 108)
    assert sum(dark) / 3 >= 33 and dark[2] / dark[0] > 0.4


def test_a_part_that_shows_with_the_mouth_shut_is_worn(tmp_path, monkeypatch):
    """A race's beard in the tongue's slot becomes a part; its teeth behind the face do not."""
    corner = lambda y: SimpleNamespace(data=SimpleNamespace(vertices=[SimpleNamespace(x=0.2, y=y, z=0.2)]))
    wall = np.array([[-5, 0, -5], [5, 0, -5], [0, 0, 9]], dtype=float)
    monkeypatch.setattr(race_parts.face_heads, 'drawn', lambda *_a: SimpleNamespace(verts=wall, faces=np.array([[0, 1, 2]])))
    monkeypatch.setattr(race_parts.face_heads, 'textured', lambda _f, model: [corner(1.0 if 'beard' in model else -1.0)])
    lines = ['---RECORD_BEGIN---', 'Signature=RACE', 'FormID=0005308E', 'FacePart[0].Model=a/Head.nif', 'FacePart[5].Model=a/Teeth.nif',
             'FacePart[6].Model=a/Beard04.nif', 'FacePart[6].Texture=a/Beard03.dds', '---RECORD_END---', '']
    (tmp_path / 'RACE.txt').write_text(chr(10).join(lines))
    assert race_parts.worn_parts(tmp_path) == {
        0x5308E: [race_parts.RacePart('TES4race_beard04_beard03', 'a/beard04.nif', 'a/beard03.dds', 'race_beard04_beard03')]}


@pytest.mark.parametrize('shipped, drawn', [(True, 'beard04'), (False, 'beard03')])
def test_a_beard_wears_the_texture_it_was_modeled_for(monkeypatch, shipped, drawn):
    """The mesh's own texture is drawn where the game ships it, the race's where it does not."""
    prop = head_parts.NifFormat.NiTexturingProperty()
    prop.has_base_texture, prop.base_texture.source = True, head_parts.NifFormat.NiSourceTexture()
    prop.base_texture.source.file_name = PureWindowsPath('Program Files/Data/textures/hair/Beard04.dds').__bytes__()
    monkeypatch.setattr(head_parts.face_heads, 'ships', lambda *_a: shipped)
    head_parts._dress(SimpleNamespace(properties=[prop]), 'export', 'hair/beard03.dds')
    assert PureWindowsPath(prop.base_texture.source.file_name.decode()) == PureWindowsPath(f'textures/hair/{drawn}.dds')


def test_gear_hides_the_ears_only_where_it_covers_them(monkeypatch):
    """A wall beside the ears covers them, one above them does not, and a missing mesh is taken to."""
    ears, side = np.array([[6.0, 0, 0], [-6.0, 0, 0]]), lambda x, z: [[x, -9, z], [x, 9, z], [x, 0, z + 9]]
    meshes = {'hood': np.array(side(8.0, -2) + side(-8.0, -2)), 'cap': np.array(side(8.0, 5) + side(-8.0, 5))}
    monkeypatch.setattr(ear_cover, '_ears', lambda _race: ears)
    monkeypatch.setattr(ear_cover.source_files, 'exists', lambda path: path in meshes)
    monkeypatch.setattr(ear_cover, 'head_space', lambda path: (meshes[path], np.arange(6).reshape(2, 3)))
    monkeypatch.setattr(ear_cover.head_fit, 'field_deltas', lambda verts, *_a, **_k: np.zeros_like(verts))
    assert [ear_cover._share(name, None, 'test') for name in ('hood', 'cap', 'gone')] == [1.0, 0.0, 1.0]
