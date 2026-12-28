"""Seat rings on Skyrim's finger and hang Morrowind's pendants on a neck chain.

A source ring is sized for its own game's finger (Oblivion) or modeled to lie on a table
(Morrowind, which never shows jewelry worn), so its band is measured and moved onto the band of
Skyrim's own gold ring. A Morrowind amulet is a pendant with a stub of chain, so it is hung on the
chain of Skyrim's own gold necklace.

See: docs/commentary/asset_convert_armor.md#worn-jewelry
"""

from functools import lru_cache
from typing import NamedTuple, Optional

import numpy as np
from scipy.spatial import ConvexHull, cKDTree

from asset_convert.character.prn_skin import rigid_skin_data, rigid_skin_instance
from asset_convert.character.skin_retarget import (m44_to_np, regen_skin_partition, skin_transform_to_np,
                                                   write_node_transform)
from asset_convert.character.skyrim_overrides import SBP_35_AMULET
from asset_convert.nif.nifcore import NifFormat
from asset_convert.nif.sse_nif import read_nif
from asset_convert.sources.skyrim_assets import get_asset_bytes
from tes4_export.morrowind_armor import PENDANT_DIR

#: Skyrim's jewelry folder.
_JEWELRY = chr(92).join(('meshes', 'armor', 'amuletsandrings', ''))

#: Skyrim's plain band, and the same band with a stone, which shows the side a stone faces.
_BAND_NIF, _STONE_NIF = _JEWELRY + 'goldring_1.nif', _JEWELRY + 'goldringdiamond_1.nif'

#: Skyrim's necklace by gender and weight, and the bone its pendant hangs from.
_NECKLACE_NIF = _JEWELRY + 'goldamulet%s_%d.nif'
_PENDANT_BONE = b'NPC Spine2 [Spn2]'

#: The widest hole a band keeps on Skyrim's finger. See: docs/commentary/asset_convert_armor.md#worn-jewelry
_FINGER_RADIUS = 1.0

#: A Morrowind ground jewel's size over its worn size: the common ring's hole over `_FINGER_RADIUS`.
GROUND_OVERSIZE = 1.56

#: The longest a worn pendant gets: Morrowind's larger artifacts are modeled as lanterns and tusks.
_LONGEST_PENDANT = 7.0

#: How much of a jewel's height, from its top, counts as where it hangs from.
_GRIP = 0.05

#: Directions tried for a ring's hole, points per area sample, and cells per side of the center search.
_AXES, _SAMPLES, _CELLS = 400, 2500, 24

#: How far a stone must shift a ring's mass off its hole, in hole radii, to count as facing a side.
_FACING = 0.05

#: Units of a necklace chain, up from its ends, over which the two ends are drawn together.
_CLOSE_HEIGHT = 6.0

_SHAPES = (NifFormat.NiTriShape, NifFormat.NiTriStrips)


# ---------------------------------------------------------------------------
# Geometry
# ---------------------------------------------------------------------------

class Band(NamedTuple):
    """A ring's hole: center, unit axis, radius, the unit side its stone faces (None if plain), band's outer radius."""

    center: np.ndarray
    axis: np.ndarray
    radius: float
    facing: Optional[np.ndarray]
    outer: float


def vectors(rows) -> np.ndarray:
    """An (N,3) array of a shape's vertices or normals."""
    return np.array([(r.x, r.y, r.z) for r in rows], dtype=np.float64).reshape(-1, 3)


def _write(geom, matrix) -> None:
    """Move a shape's vertices by a row-vector 4x4 and turn its normals with them."""
    linear = matrix[:3, :3]
    rows = [(geom.vertices, vectors(geom.vertices) @ linear + matrix[3, :3])]
    if geom.has_normals:
        turned = vectors(geom.normals) @ linear
        rows.append((geom.normals, turned / np.maximum(np.linalg.norm(turned, axis=1, keepdims=True), 1e-9)))
    for targets, values in rows:
        for target, value in zip(targets, values.tolist()):
            target.x, target.y, target.z = value
    geom.update_center_radius()


def drawn_shapes(root) -> list:
    """The shapes under `root` that hold geometry."""
    return [b for b in root.tree() if isinstance(b, _SHAPES) and b.data is not None and b.data.num_vertices]


def _surface(parts) -> np.ndarray:
    """Points spread evenly by area over `parts`, each (vertices, triangles)."""
    corners = np.concatenate([v[np.asarray(t, dtype=int)] for v, t in parts if len(t)])
    area = np.linalg.norm(np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]), axis=1)
    rng = np.random.default_rng(0)
    picked = corners[rng.choice(len(corners), _SAMPLES, p=area / area.sum())]
    a, b = rng.random((2, _SAMPLES, 1))
    over = a + b > 1
    a, b = np.where(over, 1 - a, a), np.where(over, 1 - b, b)
    return picked[:, 0] + a * (picked[:, 1] - picked[:, 0]) + b * (picked[:, 2] - picked[:, 0])


def _hole(points: np.ndarray, axis: np.ndarray) -> tuple:
    """(radius, center) of the largest circle seen along `axis` that no point enters and the outline holds."""
    side = np.cross(axis, np.eye(3)[np.argmin(np.abs(axis))])
    side /= np.linalg.norm(side)
    plane = np.stack((side, np.cross(axis, side)), axis=1)
    flat = points @ plane
    edges = ConvexHull(flat).equations
    tree = cKDTree(flat)
    low, high = flat.min(0), flat.max(0)
    radius, center, span = 0.0, (low + high) / 2, (high - low) / 2
    for _ in range(3):
        grid = np.stack(np.meshgrid(*(np.linspace(-s, s, _CELLS) for s in span)), axis=-1).reshape(-1, 2) + center
        room = np.minimum(tree.query(grid)[0], -(grid @ edges[:, :2].T + edges[:, 2]).max(1))
        at = int(np.argmax(room))
        if room[at] > radius:
            radius, center = float(room[at]), grid[at]
        span = span * 3 / _CELLS
    return radius, plane @ center


def _directions() -> np.ndarray:
    """The three axes, then `_AXES` unit vectors spread evenly over a half sphere."""
    i = np.arange(_AXES) + 0.5
    z, turn = i / _AXES, i * np.pi * (1 + 5 ** 0.5)
    flat = np.sqrt(1 - z * z)
    return np.concatenate((np.eye(3), np.stack((flat * np.cos(turn), flat * np.sin(turn), z), axis=1)))


def _outer(spokes: np.ndarray, axis: np.ndarray) -> float:
    """The median, over a ring's 24 directions, of how far its metal reaches: a stone is a few of them."""
    side = np.cross(axis, np.eye(3)[np.argmin(np.abs(axis))])
    side /= np.linalg.norm(side)
    x, y = spokes @ side, spokes @ np.cross(axis, side)
    sector = ((np.arctan2(y, x) / (2 * np.pi) + 0.5) * 24).astype(int) % 24
    reach = np.hypot(x, y)
    return float(np.median([reach[sector == k].max() for k in np.unique(sector)]))


def measure_band(parts) -> Band:
    """The Band of a ring's (vertices, triangles) parts: the direction with the widest hole through it."""
    points = _surface(parts)
    axis = max(_directions(), key=lambda d: _hole(points, d)[0])
    for reach in (0.05, 0.015):
        nearby = [axis] + [axis + reach * (np.array(step) - 1) for step in np.ndindex(3, 3, 3)]
        axis = max((d / np.linalg.norm(d) for d in nearby), key=lambda d: _hole(points, d)[0])
    radius, center = _hole(points, axis)
    center = center + axis * np.median(points @ axis)
    lean = points.mean(0) - center
    lean -= axis * (lean @ axis)
    size = np.linalg.norm(lean)
    return Band(center, axis, radius, lean / size if size > _FACING * radius else None, _outer(points - center, axis))


def seat_matrix(band: Band, target: Band) -> np.ndarray:
    """The row-vector 4x4 that lays `band` on `target`, stone to stone.

    The band's outside is scaled to the target's, its hole never past the finger.
    """
    axis = band.axis if band.axis @ target.axis >= 0 else -band.axis
    facing = band.facing if band.facing is not None else np.cross(axis, np.eye(3)[np.argmin(np.abs(axis))])
    facing = facing / np.linalg.norm(facing)
    ours = np.stack((axis, facing, np.cross(axis, facing)))
    theirs = np.stack((target.axis, target.facing, np.cross(target.axis, target.facing)))
    out = np.eye(4)
    out[:3, :3] = ours.T @ theirs * min(target.outer / band.outer, _FINGER_RADIUS / band.radius)
    out[3, :3] = target.center - band.center @ out[:3, :3]
    return out


# ---------------------------------------------------------------------------
# Rings
# ---------------------------------------------------------------------------

def _bone_bind(shape) -> np.ndarray:
    """The 4x4 that takes a rigid shape's vertices into its bone's frame."""
    return skin_transform_to_np(shape.skin_instance.data.bone_list[0].skin_transform)


def bone_parts(shapes) -> list:
    """(vertices in the bone's frame, triangles) of each rigid shape."""
    out = []
    for shape in shapes:
        bind = _bone_bind(shape)
        out.append((vectors(shape.data.vertices) @ bind[:3, :3] + bind[3, :3], shape.data.get_triangles()))
    return out


@lru_cache(maxsize=1)
def finger_band() -> Optional[Band]:
    """Skyrim's own gold ring in its finger bone's frame, facing the way its diamond does; None without Skyrim."""
    raw = [get_asset_bytes(path) for path in (_BAND_NIF, _STONE_NIF)]
    if None in raw:
        return None
    plain, stone = (measure_band(bone_parts(drawn_shapes(read_nif(data).roots[0]))) for data in raw)
    return plain._replace(facing=stone.facing)


def seat_ring(data) -> int:
    """Move every rigid ring shape so its band sits where Skyrim's gold ring does; how many moved."""
    shapes = [s for root in data.roots if root is not None for s in drawn_shapes(root)
              if s.skin_instance is not None and s.skin_instance.num_bones == 1]
    target = finger_band() if shapes else None
    if target is None:
        return 0
    seat = seat_matrix(measure_band(bone_parts(shapes)), target)
    for shape in shapes:
        bind = _bone_bind(shape)
        _write(shape.data, bind @ seat @ np.linalg.inv(bind))
    return len(shapes)


# ---------------------------------------------------------------------------
# Pendants
# ---------------------------------------------------------------------------

def is_pendant(src_path) -> bool:
    """Whether a worn mesh is a Morrowind ground amulet that still needs its chain."""
    return f'/{PENDANT_DIR}/' in str(src_path).replace(chr(92), '/').lower()


def _texture(shape) -> str:
    """The lowercase diffuse path of a converted shape."""
    for prop in shape.bs_properties:
        textures = getattr(prop, 'texture_set', None)
        if textures is not None:
            return bytes(textures.textures[0]).decode('latin-1', errors='replace').lower()
    return ''


def _pieces(vertices: np.ndarray, triangles: np.ndarray) -> np.ndarray:
    """Each vertex's connected-piece number, vertices at one spot counted as joined."""
    _, group = np.unique(np.round(vertices, 3), axis=0, return_inverse=True)
    group = group.reshape(-1)
    while True:
        corner = group[triangles]
        least = np.arange(group.max() + 1)
        np.minimum.at(least, corner, corner.min(axis=1, keepdims=True))
        if (least[corner] == corner).all():
            return group
        group = least[group]


def _split_necklace(shape) -> tuple:
    """(chain triangles, chain vertices, pendant vertices): the widest piece is the chain, the next the pendant."""
    verts, tris = vectors(shape.data.vertices), np.array(shape.data.get_triangles())
    piece = _pieces(verts, tris)
    chain, pendant = sorted(np.unique(piece), key=lambda p: -np.ptp(verts[piece == p, 0]))[:2]
    return tris[piece[tris[:, 0]] == chain], verts[piece == chain], verts[piece == pendant]


def _close_chain(verts: np.ndarray, chain: np.ndarray) -> np.ndarray:
    """`verts` with the chain's two lower ends drawn together over `_CLOSE_HEIGHT`."""
    low = chain[:, 2].min()
    gap = np.abs(chain[chain[:, 2] < low + 0.5, 0]).min()
    near = np.clip(1 - (verts[:, 2] - low) / _CLOSE_HEIGHT, 0, 1)
    out = verts.copy()
    out[:, 0] -= np.sign(verts[:, 0]) * np.minimum(gap * near, np.abs(verts[:, 0]))
    return out


def _chest_frame(plate: np.ndarray, hook: np.ndarray) -> np.ndarray:
    """Where a pendant hangs, as a row-vector 4x4: right, up and outward along the chest, its back at `hook`."""
    normal = np.linalg.svd(plate - plate.mean(0))[2][2]
    normal = normal * (1 if normal[1] > 0 else -1)
    up = np.array([0, 0, 1.0]) - normal * normal[2]
    up /= np.linalg.norm(up)
    out = np.eye(4)
    out[:3, :3] = np.stack((np.cross(up, normal), up, normal))
    out[3, :3] = hook + normal * ((plate @ normal).min() - hook @ normal)
    return out


def _jewel_frame(points: np.ndarray) -> np.ndarray:
    """A ground jewel's own right, up and outward, from its topmost point and its back, at its worn size.

    A jewel lying flat faces up and its top is +Y; one standing upright faces -Y and its top is +Z.
    """
    lying = np.argmin(np.ptp(points, axis=0)) == 2
    face, top = np.array([[0, 0, 1.0], [0, 1.0, 0]] if lying else [[0, -1.0, 0], [0, 0, 1.0]])
    size, height = np.ptp(points, axis=0).max(), points @ top
    grip = points[height > height.max() - _GRIP * np.ptp(height)].mean(0)
    out = np.eye(4)
    out[:3, :3] = np.stack((np.cross(top, face), top, face)) * max(GROUND_OVERSIZE, size / _LONGEST_PENDANT)
    out[3, :3] = grip + top * (height.max() - grip @ top) + face * ((points @ face).min() - grip @ face)
    return out


def _adopt(shape, necklace, matrix, root) -> None:
    """Hang a jewel shape under the necklace's root, moved by `matrix` and bound to the pendant's bone."""
    skin = necklace.skin_instance
    index = next(i for i, bone in enumerate(skin.bones) if bone.name == _PENDANT_BONE)
    _write(shape.data, matrix)
    write_node_transform(shape, m44_to_np(necklace.get_transform(root)))
    shape.skin_instance = rigid_skin_instance(root, skin.bones[index], rigid_skin_data(shape.data),
                                              SBP_35_AMULET, False)
    shape.skin_instance.data.skin_transform = skin.data.skin_transform
    entry, bind = shape.skin_instance.data.bone_list[0], skin.data.bone_list[index].skin_transform
    entry.skin_transform = bind
    center, matrix = entry.bounding_sphere_offset, skin_transform_to_np(bind)
    center.x, center.y, center.z = (np.array((center.x, center.y, center.z, 1.0)) @ matrix)[:3].tolist()
    root.add_child(shape)
    regen_skin_partition(shape, shape.skin_instance, '', authored_body_part=SBP_35_AMULET)


def _necklace(female: bool, weight: int) -> Optional[tuple]:
    """Skyrim's necklace at a weight: (root, shape, chain triangles, closed vertices, chest frame); None without it."""
    raw = get_asset_bytes(_NECKLACE_NIF % ('f' if female else '', weight))
    if raw is None:
        return None
    root = read_nif(raw).roots[0]
    shape = drawn_shapes(root)[0]
    kept, chain, plate = _split_necklace(shape)
    ends = chain[chain[:, 2] < chain[:, 2].min() + 0.5].mean(0) * (0, 1, 1)
    return root, shape, kept, _close_chain(vectors(shape.data.vertices), chain), _chest_frame(plate, ends)


def _put(geom, places: np.ndarray) -> None:
    """Move a shape's vertices to `places`."""
    for target, value in zip(geom.vertices, places.tolist()):
        target.x, target.y, target.z = value
    geom.update_center_radius()


def hang_pendant(data, female: bool) -> bool:
    """Replace `data`'s scene with Skyrim's necklace, its pendant swapped for `data`'s jewel; False without Skyrim.

    The jewel's own stub of chain goes, its texture taken by the full chain.
    See: docs/commentary/asset_convert_armor.md#worn-jewelry
    """
    parts = _necklace(female, 0)
    if parts is None:
        return False
    root, necklace, kept, places, chest = parts
    old = data.roots[0]
    placed = [(s, m44_to_np(s.get_transform(old))) for s in drawn_shapes(old)]
    stub = next((s for s, _ in placed if 'chain' in _texture(s)), None) if len(placed) > 1 else None
    jewel = [(s, m) for s, m in placed if s is not stub]
    _put(necklace.data, places)
    necklace.data.set_triangles(kept.tolist())
    regen_skin_partition(necklace, necklace.skin_instance, '', authored_body_part=SBP_35_AMULET)
    if stub is not None:
        necklace.bs_properties[0] = stub.bs_properties[0]
    points = np.concatenate([vectors(s.data.vertices) @ m[:3, :3] + m[3, :3] for s, m in jewel])
    hang = np.linalg.inv(_jewel_frame(points)) @ chest
    for shape, matrix in jewel:
        _adopt(shape, necklace, matrix @ hang, root)
    data.roots[0] = root
    return True


def pendant_to_weight1(data, female: bool) -> bool:
    """Move a weight-0 pendant `hang_pendant` made onto Skyrim's weight-1 necklace; False without Skyrim."""
    thin, full = _necklace(female, 0), _necklace(female, 1)
    if thin is None or full is None:
        return False
    chain, *jewel = drawn_shapes(data.roots[0])
    _put(chain.data, full[3])
    shift = np.linalg.inv(thin[4]) @ full[4]
    for shape in jewel:
        _write(shape.data, shift)
    return True
