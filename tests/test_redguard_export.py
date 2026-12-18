"""Redguard export rules that turn authored data into Skyrim records."""

from tes4_export.export_redguard import RedguardExport, adding_light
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
