"""Leaf cards on the generated leaf positions: two crossed quads each, as Skyrim has no camera-facing leaves.

See: docs/commentary/asset_convert_speedtree.md#leaf-cards
"""
import math

import numpy as np

from asset_convert.speedtree.spt_parser import LeafMap, SptTree

#: Group key of the leaves textured by the tree's one composite map.
COMPOSITE = '__composite__'
#: Corner coordinates (TR, TL, BL, BR; v up) covering a whole texture.
_WHOLE_TEXTURE = (1.0, 1.0, 0.0, 1.0, 0.0, 0.0, 1.0, 0.0)
_UP = np.array([0.0, 0.0, 1.0])


def _unit(v: np.ndarray) -> np.ndarray:
    """`v` at length 1."""
    return v / (np.linalg.norm(v) + 1e-12)


def _rotate_toward(d: np.ndarray, target: np.ndarray, angle: float) -> np.ndarray:
    """Unit `d` turned toward unit `target` by `angle` radians, at most onto it."""
    total = math.acos(float(np.clip(np.dot(d, target), -1.0, 1.0)))
    if total < 1e-6 or angle <= 0.0:
        return d
    t = min(1.0, angle / total)
    return _unit((math.sin((1 - t) * total) * d + math.sin(t * total) * target) / math.sin(total))


def _perturb(d: np.ndarray, angle: float, rng: np.random.Generator) -> np.ndarray:
    """Unit `d` tilted by `angle` radians in a random direction."""
    if angle <= 0.0:
        return d
    side = _unit(np.cross(d, _UP if abs(d[2]) < 0.9 else np.array([1.0, 0.0, 0.0])))
    around = rng.uniform(0.0, 2.0 * math.pi)
    direction = math.cos(around) * side + math.sin(around) * np.cross(d, side)
    return _unit(math.cos(angle) * d + math.sin(angle) * direction)


def _card_size(leaf: LeafMap, tree_size: float, scale: float) -> list:
    """The card's [width, height] in world units: section 4006 where it agrees with 4005 times the tree's size.

    See: docs/commentary/asset_convert_speedtree.md#leaf-card-size
    """
    size = []
    for stored, share in zip(leaf.world_size[:2], leaf.size[:2]):
        expected = max(share, 1e-6) * tree_size
        current = stored > 1e-6 and abs(stored - expected) <= 0.01 * max(expected, 1e-6)
        size.append((stored if current else expected) * scale)
    return size


def _outward(position: np.ndarray, center: np.ndarray) -> np.ndarray:
    """The direction from the canopy's center to `position`, its height counted half."""
    out = position - center
    out[2] *= 0.5
    length = np.linalg.norm(out)
    return out / length if length > 1e-3 else _UP


def _card(leaf: LeafMap, position: np.ndarray, size: list, center: np.ndarray, rng: np.random.Generator) -> tuple:
    """(verts, normals) of a leaf's two crossed quads, corners in BL, BR, TR, TL order."""
    yaw = rng.uniform(0, 2 * math.pi)
    spread = math.radians(leaf.orientation_var * 90.0) or 0.25
    tilt = rng.uniform(-spread, spread)
    turn = math.radians(leaf.rotate) + rng.uniform(-0.3, 0.3)
    hang = float(np.clip(leaf.hang, 0.0, 1.0))
    outward = _outward(position, center)
    verts, normals = [], []
    for angle in (yaw, yaw + math.pi / 2):
        right = np.array([math.cos(angle), math.sin(angle), 0.0])
        up = _rotate_toward(_UP, right, turn * 0.5)
        up = _rotate_toward(up, -_UP, hang * math.pi / 3)
        up = _unit(_perturb(up, abs(tilt) * 0.5, rng))
        middle = position + right * ((0.5 - leaf.origin[0]) * size[0]) + up * ((0.5 - leaf.origin[1]) * size[1])
        half_right, half_up = right * (size[0] * 0.5), up * (size[1] * 0.5)
        verts += [middle - half_right - half_up, middle + half_right - half_up,
                  middle + half_right + half_up, middle - half_right + half_up]
        normals += [_unit(_unit(np.cross(right, up)) * 0.35 + outward * 0.65)] * 4
    return verts, normals


def _corner_uvs(quad) -> list:
    """`quad` (TR, TL, BL, BR; v up) as a card's corner coordinates, v down."""
    return [(quad[k], 1.0 - quad[k + 1]) for k in (4, 6, 0, 2)]


def _group(texture: str, cards: list) -> dict:
    """The arrays of one texture's (verts, normals, uvs, color) cards."""
    quads = len(cards) * 2
    first = np.arange(quads, dtype=np.int32)[:, None, None] * 4
    return {'texture': texture,
            'verts': np.asarray([v for card in cards for v in card[0]], np.float32),
            'normals': np.asarray([n for card in cards for n in card[1]], np.float32),
            'uvs': np.asarray([uv for card in cards for uv in card[2] * 2], np.float32),
            'colors': np.asarray([(*card[3], 1.0) for card in cards for _ in range(8)], np.float32),
            'tris': (first + np.array([(0, 1, 2), (0, 2, 3)], np.int32)).reshape(-1, 3)}


def leaf_groups(tree: SptTree, centers: np.ndarray, scale: float, seed: int | None) -> list:
    """One group of leaf cards per texture, on world-space `centers`; `scale` is world units per SpeedTree unit.

    Every leaf picks one of the tree's maps at random, as the engine does. A tree with composite-map quads
    has a single group.
    """
    usable = [i for i, m in enumerate(tree.leaf_maps) if m.texture and 'fileloaderror' not in m.texture.lower()]
    if not usable or not len(centers):
        return []
    rng = np.random.default_rng((seed or 0) & 0xFFFFFFFF)
    composite = len(tree.leaf_quads) >= len(tree.leaf_maps)
    cards = {COMPOSITE if composite else tree.leaf_maps[i].texture: [] for i in usable}
    middle = centers.mean(axis=0)
    for position, pick in zip(centers, rng.integers(0, len(usable), size=len(centers))):
        index = usable[pick]
        leaf = tree.leaf_maps[index]
        verts, normals = _card(leaf, position.astype(np.float64), _card_size(leaf, tree.size, scale), middle, rng)
        quad = tree.leaf_quads[index] if composite else _WHOLE_TEXTURE
        cards[COMPOSITE if composite else leaf.texture].append((verts, normals, _corner_uvs(quad), leaf.color))
    return [_group(texture, made) for texture, made in cards.items() if made]
