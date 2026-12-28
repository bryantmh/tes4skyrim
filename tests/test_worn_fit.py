"""Rings on the finger, kept skin round openings, and the worn sweep's flaw finder."""

from types import SimpleNamespace

import numpy as np

from asset_convert.character import body_cutouts, jewelry, skin_patch
from asset_convert.character.body_slots import SlotShape, set_vectors
from asset_convert.character.skin_replacement import _joined, build_clipped_geom
from asset_convert.nif.nifcore import NifFormat
from tools.nif import worn_sweep


def _torus(radius, tube, tilt=0.0, shift=(0.0, 0.0, 0.0)):
    """A ring's (vertices, triangles): its hole along Z, turned `tilt` about X, then moved."""
    turn, round_ = np.meshgrid(np.arange(32) * 2 * np.pi / 32, np.arange(12) * 2 * np.pi / 12, indexing='ij')
    reach = radius + tube * np.cos(round_)
    verts = np.stack((reach * np.cos(turn), reach * np.sin(turn), tube * np.sin(round_)), axis=-1).reshape(-1, 3)
    i, j = np.meshgrid(np.arange(32), np.arange(12), indexing='ij')
    a, b = i * 12 + j, (i + 1) % 32 * 12 + j
    c, d = (i + 1) % 32 * 12 + (j + 1) % 12, i * 12 + (j + 1) % 12
    tris = np.concatenate([np.stack(t, axis=-1).reshape(-1, 3) for t in ((a, b, c), (a, c, d))])
    cos, sin = np.cos(tilt), np.sin(tilt)
    return verts @ np.array([[1, 0, 0], [0, cos, sin], [0, -sin, cos]]) + shift, tris


def _sheet(size, hole=(), height=0.0):
    """A flat `size` x `size` SlotShape grid facing +Z, without the cells in `hole`."""
    spots = np.arange((size + 1) ** 2).reshape(size + 1, size + 1)
    x, y = np.meshgrid(np.arange(size + 1.0), np.arange(size + 1.0), indexing='ij')
    verts = np.stack((x, y, np.full_like(x, height)), axis=-1).reshape(-1, 3)
    tris = []
    for i, j in np.ndindex(size, size):
        if (i, j) not in hole:
            a, b, c, d = spots[i, j], spots[i + 1, j], spots[i + 1, j + 1], spots[i, j + 1]
            tris += [(a, b, c), (a, c, d)]
    shape = SimpleNamespace(translation=SimpleNamespace(x=0.0, y=0.0, z=0.0))
    return SlotShape(shape, [], {'verts': verts}, np.array(tris), np.zeros(len(tris), dtype=int))


def test_a_tilted_ring_is_seated_on_the_finger():
    """The measured band lands on the target's center and axis, at the target's outer size."""
    target = jewelry.measure_band([_torus(1.05, 0.1)])._replace(facing=np.array([0.0, 1.0, 0.0]))
    verts, tris = _torus(2.1, 0.2, tilt=0.7, shift=(5.0, -3.0, 9.0))
    seat = jewelry.seat_matrix(jewelry.measure_band([(verts, tris)]), target)
    seated = jewelry.measure_band([(verts @ seat[:3, :3] + seat[3, :3], tris)])
    assert np.linalg.norm(seated.center - target.center) < 0.1
    assert abs(seated.axis @ target.axis) > 0.99
    assert abs(seated.outer - target.outer) < 0.1


def test_a_thin_band_never_grows_past_the_finger():
    """Matching the target's outside may not open the hole wider than the finger."""
    target = jewelry.measure_band([_torus(1.2, 0.3)])._replace(facing=np.array([0.0, 1.0, 0.0]))
    band = jewelry.measure_band([_torus(3.0, 0.05)])
    scale = np.linalg.norm(jewelry.seat_matrix(band, target)[0, :3])
    assert abs(band.radius * scale - 1.0) < 1e-3


def test_only_a_ringed_patch_is_kept():
    """A dropped patch inside kept skin counts as ringed; one that reaches the outer border does not."""
    skin = _sheet(8)
    middle = skin.arrays['verts'][skin.tris].mean(axis=1)
    inside = (np.abs(middle[:, :2] - 4) < 1).all(axis=1)
    edge = middle[:, 0] < 1
    ringed = body_cutouts.ringed_patches(body_cutouts.find_openings(skin, []), ~(inside | edge))
    assert (ringed == inside).all()


def _underwear_over(covering):
    """The underwear triangles spliced over a skin opening when armor covers its cells with x < `covering`."""
    cells = set(np.ndindex(24, 24))
    hole = {(i, j) for i, j in cells if 4 <= i < 20 and 4 <= j < 20}
    skin = _sheet(24, hole)
    cloth = _sheet(24, cells - hole, height=0.1)
    used = np.unique(cloth.tris)
    cloth = cloth._replace(arrays={'verts': cloth.arrays['verts'][used]}, tris=np.searchsorted(used, cloth.tris))
    armor = _sheet(24, {(i, j) for i, j in cells if i >= covering}, height=1.0)
    cloud = body_cutouts.armor_cloud([(armor.arrays['verts'], armor.tris)]) if covering else None
    openings = body_cutouts.find_openings(skin, [cloth])
    assert len(openings.rims) == 1
    return body_cutouts.opening_fills(skin, openings, body_cutouts.placed(skin), [cloth], cloud), len(cloth.tris)


def test_underwear_fills_only_the_bare_part_of_an_opening():
    """All of it over a bare opening, the bare side of a half-covered one, none under a full cover."""
    (bare,), whole = _underwear_over(0)
    assert len(bare[1]) == whole
    (half,), _ = _underwear_over(12)
    assert 0 < len(half[1]) < whole
    assert _underwear_over(24)[0] == []


def test_enclosed_drops_a_small_notch_but_keeps_a_ringed_hole():
    """A small gap that opens onto the background is an outline difference; a ringed one is a hole."""
    figure = np.zeros((40, 40), dtype=bool)
    figure[5:35, 5:35] = True
    notch, ringed = np.zeros_like(figure), np.zeros_like(figure)
    notch[5:7, 10:12] = True
    ringed[20:22, 20:22] = True
    hole = notch | ringed
    kept = worn_sweep._enclosed(hole, ~figure | hole)
    assert (kept == ringed).all()


def test_spliced_geometry_keeps_its_source_colors_and_place():
    """The shape's vertices move by its translation and take the nearest source vertex's color."""
    source = NifFormat.NiTriShape()
    source.translation.z = 120.0
    source.data = NifFormat.NiTriShapeData()
    source.data.num_vertices, source.data.has_vertices, source.data.has_vertex_colors = 3, True, True
    corners = np.array([[0.0, 0, 0], [4, 0, 0], [0, 4, 0]])
    set_vectors(source.data.vertices, corners, 'xyz')
    set_vectors(source.data.vertex_colors, np.array([[1.0, 0, 0, 1], [0, 1, 0, 1], [0, 0, 1, 1]]), 'rgba')
    clip = (corners[::-1].tolist(), [], [], [(0, 1, 2)], [{0: 1.0}, {0: 0.5, 2: 0.5}, {2: 1.0}], {0: 'A', 2: 'B'})
    made = build_clipped_geom(source, clip, NifFormat.NiNode(), {}, b'BodyFill')
    assert [(c.r, c.g, c.b) for c in made.data.vertex_colors] == [(0, 0, 1), (0, 1, 0), (1, 0, 0)]
    assert [v.z for v in made.data.vertices] == [120.0] * 3
    assert [bone.name for bone in made.skin_instance.bones] == [b'A', b'B']
    assert [entry.num_vertices for entry in made.skin_instance.data.bone_list] == [2, 2]


def test_underwear_is_added_only_for_claimed_parts():
    """A bare opening gets the underwear of the item's own body parts; the actor's body draws the rest."""
    skin = _sheet(6, hole={(2, 2), (2, 3), (3, 2), (3, 3)})
    cloth = _sheet(6)._replace(parts=np.full(72, 49))
    openings = body_cutouts.find_openings(skin, (cloth,))
    kept = body_cutouts.placed(skin)
    found = {claimed: body_cutouts.opening_fills(skin, openings, kept, (cloth,), None, claimed)
             for claimed in (None, (49,), (32,))}
    assert found[None] and found[(49,)] and not found[(32,)]


def test_skin_patch_meets_the_rim_and_follows_the_skin():
    """The patch closes the opening on the skin's own plane, facing its way, its weights summing to one."""
    skin = _sheet(6, hole={(2, 2), (2, 3), (3, 2), (3, 3)})
    verts = skin.arrays['verts']
    skin = skin._replace(arrays={'verts': verts, 'uvs': verts[:, :2] / 6, 'weights': np.ones((len(verts), 1))})
    rim = np.flatnonzero((abs(verts[:, :2] - 3).max(axis=1) == 1))
    patch = skin_patch.patch_over(skin, rim)
    corners = patch.arrays['verts'][patch.tris]
    facing = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    assert (facing[:, 2] > 0).all()
    np.testing.assert_allclose(facing[:, 2].sum() / 2, 4.0, atol=1e-3)
    np.testing.assert_allclose(patch.arrays['verts'][:, 2], 0.0, atol=1e-6)
    np.testing.assert_allclose(patch.arrays['weights'].sum(axis=1), 1.0)


def test_joined_clips_reindex_the_second():
    """One shape's vertices and triangles follow the other's."""
    clip = ([(0, 0, 0)] * 3, [], [(0, 0)] * 3, [(0, 1, 2)], [{0: 1.0}] * 3, {0: 'bone'})
    joined = _joined(clip, clip)
    assert joined[3] == [(0, 1, 2), (3, 4, 5)] and len(joined[0]) == len(joined[4]) == 6 and joined[5] == clip[5]
