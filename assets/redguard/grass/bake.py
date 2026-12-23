"""A big-leaf plant's full model painted onto three crossed cards, the shape the generator gives its own grasses.

See: docs/commentary/tes4_export_redguard.md#grass
"""
import numpy as np

#: Side of one of the atlas's four pictures, and how much finer it is painted before averaging down.
PICTURE = 256
FINER = 3
#: Turn between two cards, and the fourth picture's own view, radians.
VIEWS = (0.0, np.pi / 3, 2 * np.pi / 3, np.pi / 6)
#: Alpha the game cuts at; smaller mip levels keep the share of the picture above it.
CUTOFF = 100 / 255
GAMMA = 2.2
#: Share of light a face standing upright, and a leaf at the ground, keeps.
UPRIGHT, FOOT = 0.72, 0.6


def _face_colors(points: np.ndarray, faces: np.ndarray, colors: np.ndarray, top: float) -> np.ndarray:
    """Each triangle's linear color, lit from above and darker near the ground."""
    corners = points[faces]
    normal = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    up = np.abs(normal[:, 1]) / np.maximum(np.linalg.norm(normal, axis=1), 1e-12)
    height = np.clip(corners[:, :, 1].mean(1) / top * 1.5, 0, 1)
    return colors[faces].mean(1) * ((UPRIGHT + (1 - UPRIGHT) * up) * (FOOT + (1 - FOOT) * height))[:, None]


def _covered(tri: np.ndarray, side: int) -> tuple:
    """(rows, columns, corner shares) of the pixels a triangle of (column, row) corners covers."""
    lo = np.maximum(np.floor(tri.min(0)).astype(int), 0)
    hi = np.minimum(np.ceil(tri.max(0)).astype(int) + 1, side)
    (ax, ay), (bx, by), (cx, cy) = tri
    area = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)
    if abs(area) < 1e-9 or (hi <= lo).any():
        return None
    x, y = np.meshgrid(np.arange(lo[0], hi[0]) + .5, np.arange(lo[1], hi[1]) + .5)
    v = ((x - ax) * (cy - ay) - (y - ay) * (cx - ax)) / area
    w = ((bx - ax) * (y - ay) - (by - ay) * (x - ax)) / area
    inside = (v >= 0) & (w >= 0) & (v + w <= 1)
    shares = np.stack([1 - v - w, v, w], -1)[inside]
    return (y[inside]).astype(int), (x[inside]).astype(int), shares


def _picture(points, faces, colors, uvs, leaf, frame) -> np.ndarray:
    """One view, bottom row first, as linear RGB with coverage; `frame` is (turn, half width, height)."""
    turn, half, top = frame
    side = PICTURE * FINER
    along = points[:, 0] * np.cos(turn) + points[:, 2] * np.sin(turn)
    depth = points[:, 2] * np.cos(turn) - points[:, 0] * np.sin(turn)
    flat = np.stack([(along / half + 1) / 2 * side, points[:, 1] / top * side], 1)
    image, near = np.zeros((side, side, 4)), np.full((side, side), -np.inf)
    for face, color in zip(faces, colors):
        found = _covered(flat[face], side)
        if found is None:
            continue
        rows, columns, shares = found
        toward, at = shares @ depth[face], shares @ uvs[face]
        texel = leaf[(at[:, 1] * leaf.shape[0]).astype(int) % leaf.shape[0],
                     (at[:, 0] * leaf.shape[1]).astype(int) % leaf.shape[1]]
        seen = (toward > near[rows, columns]) & (texel[:, 3] > CUTOFF)
        rows, columns = rows[seen], columns[seen]
        near[rows, columns] = toward[seen]
        image[rows, columns, :3] = texel[seen, :3] * color
        image[rows, columns, 3] = 1
    return image


def _halved(image: np.ndarray, by: int = 2) -> np.ndarray:
    """An image averaged down `by` times, its color weighed by coverage."""
    side = image.shape[0] // by
    weighed = np.concatenate([image[..., :3] * image[..., 3:], image[..., 3:]], -1)
    mean = weighed.reshape(side, by, side, by, 4).mean((1, 3))
    mean[..., :3] /= np.maximum(mean[..., 3:], 1e-6)
    return mean


def _filled(levels: list) -> list:
    """The levels with empty pixels colored from the next smaller one, so blade edges take no dark fringe."""
    out = [levels[-1]]
    for level in reversed(levels[:-1]):
        under = out[0][..., :3].repeat(2, 0).repeat(2, 1)
        out.insert(0, np.concatenate([np.where(level[..., 3:] > 0, level[..., :3], under), level[..., 3:]], -1))
    return out


def _kept_cover(alpha: np.ndarray, share: float) -> np.ndarray:
    """Alpha raised, never lowered, until `share` of the pixels stay above the cutoff."""
    at_share = np.quantile(alpha, 1 - share)
    return np.clip(alpha * max(1, CUTOFF / max(at_share, 1e-3)), 0, 1)


def bake(plant: dict, leaf: np.ndarray) -> tuple:
    """(plant of three crossed cards, its atlas's mip levels) from a full model and its leaf texture (RGBA bytes)."""
    points = np.array(plant['points'], float).reshape(-1, 3)
    faces = np.array(plant['triangles']).reshape(-1, 3)
    half, top = np.hypot(points[:, 0], points[:, 2]).max() * 1.02, points[:, 1].max() * 1.02
    colors = _face_colors(points, faces, np.array(plant['colors'], float).reshape(-1, 3), top)
    uvs = np.array(plant['uvs'], float).reshape(-1, 2)
    texture = leaf / 255.0
    texture[..., :3] **= GAMMA
    views = [_halved(_picture(points, faces, colors, uvs, texture, (turn, half, top)), FINER) for turn in VIEWS]
    levels = [np.concatenate([np.concatenate(views[:2], 1), np.concatenate(views[2:], 1)])]
    while levels[-1].shape[0] > 1:
        levels.append(_halved(levels[-1]))
    share = (levels[0][..., 3] > CUTOFF).mean()
    mips = []
    for level in _filled(levels):
        level[..., 3] = _kept_cover(level[..., 3], share)
        level[..., :3] = np.clip(level[..., :3], 0, 1) ** (1 / GAMMA)
        mips.append((level * 255).round().astype(np.uint8))
    return _cards(half, top), mips


def _cards(half: float, top: float) -> dict:
    """Three upright cards crossed on the plant's middle, card k showing the atlas's picture k."""
    points, uvs, triangles = [], [], []
    for k, turn in enumerate(VIEWS[:3]):
        x, z = half * np.cos(turn), half * np.sin(turn)
        points += [-x, 0, -z, x, 0, z, -x, top, -z, x, top, z]
        u, v = k % 2 / 2, k // 2 / 2
        uvs += [u, v, u + .5, v, u, v + .5, u + .5, v + .5]
        triangles += [4 * k + i for i in (0, 1, 3, 0, 3, 2)]
    return {'points': points, 'normals': [0, 1, 0] * 12, 'uvs': uvs, 'triangles': triangles}
