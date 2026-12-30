"""Redguard export rules that turn authored data into Skyrim records."""
import io
from types import SimpleNamespace

from asset_convert.nif.nif_converter_morrowind import root_flag_extras
from asset_convert.nif.nifcore import NifFormat
from asset_convert.nif.timeline_morrowind import groups, text_keys
from asset_convert.nif.trigger_volume import LAYER_ACTOR_ZONE, LIVING_ONLY_EXTRA, stops_the_living_nif, twin_path, write_living_only_twin
from tes4_export import redguard_actors
from tes4_export.export_redguard import RedguardExport, adding_light
from tes4_export.redguard_groups import FRAME_RATE, Clip
from tes4_export.redguard_model import Face, Model
from tes4_export.redguard_nif import TextureWriter, living_only, nif_bytes, performing_nif, waving_nif
from tes4_export.redguard_pathgrid import neighbor_routes
from tes5_import.actors.leveled_actors import template_npc
from tes5_import.record_types.actor_common import convert_FACT


def test_adding_light_keeps_positive_part_rounded():
    """A warm light keeps its positive channels, rounded to 32, and 2/3 of its range, rounded to 64."""
    assert adding_light((255, 121, -255), 1281) == ((255, 128, 0), 832)


def test_adding_light_clamps_radius():
    """Far-reaching lights stop at 1024; short ones start at 256."""
    assert adding_light((255, 121, -255), 4033)[1] == 1024
    assert adding_light((64, 64, 64), 100)[1] == 256


def test_darkening_light_places_nothing():
    """A light whose channels only subtract has no Skyrim equivalent."""
    assert adding_light((-83, -255, -255), 1878) is None
    assert adding_light((10, -255, -255), 1878) is None


class _Images:
    """A library whose bank image 1 is red in every palette, and blue in SUNSET."""

    @staticmethod
    def image_rgba(_bank, _image, palette):
        """A 2 x 2 opaque image in the palette's color."""
        return 2, 2, (b'\x00\x00\xff\xff' if palette == 'SUNSET' else b'\xff\x00\x00\xff') * 4


def test_identical_meshes_are_written_once(tmp_path):
    """A second NIF with the same bytes reuses the first path; different bytes get their own file."""
    run = RedguardExport(_Images(), tmp_path)
    assert run.write_mesh('island\\palm.nif', b'nif-a') == 'island\\palm.nif'
    assert run.write_mesh('sunset\\palm.nif', b'nif-a') == 'island\\palm.nif'
    assert run.write_mesh('sunset\\bush.nif', b'nif-b') == 'sunset\\bush.nif'
    assert sorted(p.relative_to(tmp_path / 'meshes').as_posix() for p in tmp_path.rglob('*.nif')) == \
        ['island/palm.nif', 'sunset/bush.nif']


def test_pixel_identical_textures_are_written_once(tmp_path):
    """An image that draws the same through two palettes is one file; one that differs keeps its own."""
    run = RedguardExport(_Images(), tmp_path)
    assert run.textures.image('ISLAND', 5, 1)[0] == 'island\\5_1.dds'
    assert run.textures.image('NECRO', 5, 1)[0] == 'island\\5_1.dds'
    assert run.textures.image('SUNSET', 5, 1)[0] == 'sunset\\5_1.dds'
    assert len(list(tmp_path.rglob('*.dds'))) == 2


def test_an_actors_body_rests_in_its_idle_pose(monkeypatch):
    """A prop stands in the first frame of the group its script idles in; one past the frames it has is left as it is."""
    model = Model('v4.0', [(0, 0, 0)], frames=[[(1, 0, 0)], [(2, 0, 0)]])
    monkeypatch.setattr(redguard_actors, 'animation_frames', lambda *_: [model.vertices, *model.frames])
    for idle, stands in (((2, 1), (2, 0, 0)), ((), (0, 0, 0)), ((9,), (0, 0, 0))):
        monkeypatch.setattr(redguard_actors, 'idle_frames', lambda *_, idle=idle: idle)
        assert redguard_actors.idle_pose(None, 'VILE', 'VR_DOOR', model).vertices == [stands]


def test_a_missing_texture_is_drawn_plain(tmp_path, capsys):
    """A copy that lacks an image gets the palette's first color instead, and one warning for that image."""
    library = SimpleNamespace(image_rgba=lambda *_: None, palette=lambda _name: [(1, 2, 3)])
    textures = TextureWriter(library, tmp_path)
    assert [textures.image_or_plain(p, 164, 1)[0] for p in ('REDCAVE', 'ISLAND')] == ['solid\\010203.dds'] * 2
    assert capsys.readouterr().out.count('texture 164, image 1 is missing') == 1


def test_neighbor_routes_drop_a_route_with_a_shorter_detour():
    """a-b goes when a-c and c-b are both shorter; a lone far route with no detour stays."""
    nodes = [(0, 0, 0), (100, 0, 0), (50, 10, 0), (500, 0, 0)]
    assert neighbor_routes(nodes, {(0, 1), (0, 2), (1, 2), (1, 3)}) == {(0, 2), (1, 2), (1, 3)}


def test_a_relation_keeps_its_own_reaction():
    """A relation naming a Reaction keeps it (Friend to itself); one with only a disposition derives Ally."""
    rec = {'FormID': '00000ABC', 'EditorID': 'RGActors', 'RelationCount': '1', 'Relation[0].Faction': '00000ABC',
           'Relation[0].Disposition': '100'}
    xnam = b'XNAM' + (12).to_bytes(2, 'little') + (0xABC).to_bytes(4, 'little') + bytes(4)
    assert xnam + (3).to_bytes(4, 'little') in convert_FACT(dict(rec, **{'Relation[0].Reaction': '3'}))
    assert xnam + (2).to_bytes(4, 'little') in convert_FACT(rec)


def _template_flags(record: bytes) -> int:
    """ACBS Template Flags (u16 at byte 18 of ACBS's data) of a packed NPC_."""
    at = record.index(b'ACBS') + 6 + 18
    return int.from_bytes(record[at:at + 2], 'little')


def test_a_kind_with_factions_keeps_its_own():
    """A creature kind listing a faction gets its SNAM and stops inheriting factions; one listing none inherits them."""
    rec = {'FormID': '00000ABC', 'EditorID': 'RGRATKind', 'FULL': 'Rat', 'Template': 'Skyrim:023AB7'}
    own = template_npc(dict(rec, **{'FactionCount': '1', 'Faction[0].FormID': '00000DEF', 'Faction[0].Rank': '0'}))
    plain = template_npc(rec)
    snam = b'SNAM' + (8).to_bytes(2, 'little') + (0xDEF).to_bytes(4, 'little') + bytes(4)
    assert snam in own and b'SNAM' not in plain
    assert _template_flags(plain) & 4 and not _template_flags(own) & 4


def _lifted_model():
    """A triangle at rest at 0, lifted to 10, 20 and 30 in its three frames."""
    corners = [(0, 0, 0), (1, 0, 0), (0, 0, 1)]
    frames = [[(x, -lift, z) for x, y, z in corners] for lift in (10, 20, 30)]
    return Model('v2.7', corners, [Face([0, 1, 2], solid=True, uv=[(0, 0)] * 3)], frames)


def _flipbook(raw: bytes):
    """(the NIF read back, its flipbook node, the height each turn shows)."""
    data = NifFormat.Data()
    with io.BytesIO(raw) as file:
        data.read(file)
    [turns] = [b for b in data.blocks if isinstance(b, NifFormat.NiFltAnimationNode)]
    return data, turns, [kid.children[0].data.vertices[0].z for kid in turns.children]


def _textures(folder):
    """A texture writer over a palette of one color."""
    return TextureWriter(SimpleNamespace(palette=lambda _name: [(1, 2, 3)] * 256), folder)


def test_a_waving_model_shows_its_frames_in_turn(tmp_path):
    """Each turn is a child of one flipbook node lasting one of Redguard's frames; a frame shown twice is held once."""
    _, turns, heights = _flipbook(waving_nif(_lifted_model(), (2, 3, 0, 0), 'ISLAND', _textures(tmp_path)))
    assert heights == [20, 30, 0, 0] and turns.children[2] is turns.children[3]
    assert abs(turns.duration - 4 / FRAME_RATE) < 1e-6


def test_a_performer_rests_and_has_its_clips(tmp_path):
    """The rest pose comes first, then each clip under its name; an idle one is a loop."""
    clips = {'Push10': Clip((1, 2), False), 'Idle0': Clip((3,), True)}
    data, _, heights = _flipbook(performing_nif(_lifted_model(), clips, 'ISLAND', _textures(tmp_path)))
    assert heights == [0, 10, 20, 30]
    found = groups(text_keys(data))[0]
    assert {name: {mark: round(time * FRAME_RATE) for mark, time in marks.items()} for name, marks in found.items()} == {
        'push10': {'start': 1, 'stop': 3}, 'idle0': {'start': 3, 'stop': 4, 'loop start': 3, 'loop stop': 4}}


def test_spikes_stop_the_living_alone(tmp_path):
    """A mesh noted `living_only` gets a twin on Skyrim's actor layer, which corpses and arrows pass; itself it stays solid."""
    note = NifFormat.NiNode()
    note.add_extra_data(living_only())
    assert root_flag_extras(note) == [LIVING_ONLY_EXTRA]
    assert stops_the_living_nif(nif_bytes([], extra=living_only())) and not stops_the_living_nif(nif_bytes([]))
    data = NifFormat.Data(version=0x14020007, user_version=12, user_version_2=83)
    root, held = NifFormat.NiNode(), NifFormat.bhkCollisionObject()
    held.target, held.body = root, NifFormat.bhkRigidBody()
    held.body.shape, held.body.havok_col_filter.layer = NifFormat.bhkBoxShape(), 1
    root.collision_object, data.roots = held, [root]
    write_living_only_twin(data, str(tmp_path / 'spike.nif'))
    twin = NifFormat.Data()
    with open(twin_path(str(tmp_path / 'spike.nif')), 'rb') as file:
        twin.read(file)
    [body] = [b for b in twin.blocks if isinstance(b, NifFormat.bhkRigidBody)]
    assert body.havok_col_filter.layer == LAYER_ACTOR_ZONE and held.body.havok_col_filter.layer == 1
