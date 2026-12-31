"""FaceGen shape: a source head's modes carried onto a Skyrim head.

A face is `head + sum(coefficient_i * scale_i * offsets_i)` over the `.egm`
beside the head (50 symmetric then 30 asymmetric modes), the race's
coefficients added to the NPC's. Skyrim's head keeps its own base shape and
takes only those offsets, so its detail, seams and expressions stay.

The two heads are lined up by the expressions both games' `.tri` files name
(blinks, brow raises, closed lips), then each Skyrim vertex reads the offset at
the nearest point of the source head.

See: docs/commentary/asset_convert_facegen.md#baked-faces
"""

import struct

import numpy as np
from scipy.interpolate import RBFInterpolator
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

_TRI_HEADER = 64
_EGM_HEADER = 64

#: Expressions whose moving region marks the same feature on every game's head.
_LANDMARK_MORPHS = ('blinkleft', 'blinkright', 'browupleft', 'browupright', 'bmp')

#: Height above the neck's lowest vertex where offsets start, and the height over which they reach full strength.
_NECK_HOLD, _NECK_RAMP = 1.0, 6.0

#: Distance from the neck's edge, which the body meets, over which offsets reach full strength.
_SEAM_RAMP = 3.0

#: Places on a triangle tested against the skin: corners, edge middles, center.
_SPOTS = np.array([[1, 0, 0], [0, 1, 0], [0, 0, 1], [.5, .5, 0], [0, .5, .5], [.5, 0, .5], [1 / 3, 1 / 3, 1 / 3]])

#: Farthest skin is taken to poke through a part lying on it.
_POKE = 0.6


class Tri:
    """A `.tri` head: `verts` (V,3), `faces` (T,3), (V,2) `uvs` or None, `moved` {lowercase morph: offsets}, `names`."""

    def __init__(self, data: bytes):
        """Parse every block; both morph kinds become per-vertex offsets."""
        count, tris, quads, labels, points, uvs, ext, diffs, stats, extra = struct.unpack_from('<10I', data, 8)
        if data[:8] != b'FRTRI003' or labels or points:
            raise ValueError('not a FaceGen head this reader knows')
        every = np.frombuffer(data, '<f4', (count + extra) * 3, _TRI_HEADER).reshape(-1, 3).astype(np.float64)
        at = _TRI_HEADER + (count + extra) * 12
        faces = np.frombuffer(data, '<u4', tris * 3, at).reshape(-1, 3).astype(np.int64)
        at += tris * 12
        square = np.frombuffer(data, '<u4', quads * 4, at).reshape(-1, 4).astype(np.int64)
        at += quads * 16
        self.verts, self.uvs = every[:count], None
        if ext & 1:
            self.uvs = self._read_uvs(data, at, uvs, faces, square)
            at += uvs * 8 + tris * 12 + quads * 16 if uvs else count * 8
        self.faces = np.vstack([faces, square[:, [0, 1, 2]], square[:, [0, 2, 3]]])
        self.moved, self.names = {}, {}
        at = self._read_diffs(data, at, diffs)
        self._read_stats(data, at, stats, every[count:])

    def _read_uvs(self, data: bytes, at: int, count: int, *polygons) -> np.ndarray:
        """(V,2) image coordinates, from a table the polygons index or one per vertex; a seam keeps one side.

        Oblivion counts v from the image's top, the later games from its bottom; the crown is always at the top.
        """
        out = np.frombuffer(data, '<f4', (count or len(self.verts)) * 2, at).reshape(-1, 2).astype(np.float64)
        if count:
            table, out, at = out, np.zeros((len(self.verts), 2)), at + count * 8
            for corners in polygons:
                out[corners] = table[np.frombuffer(data, '<u4', corners.size, at).reshape(corners.shape)]
                at += corners.size * 4
        upward = np.corrcoef(self.verts[:, 2], out[:, 1])[0, 1] > 0
        return out * (1, -1) + (0, 1) if upward else out

    def _name(self, data: bytes, at: int) -> tuple:
        """(lowercase morph name, offset past it)."""
        size = struct.unpack_from('<I', data, at)[0]
        name = data[at + 4:at + 4 + size].split(b'\0')[0].decode('latin-1')
        self.names[name.lower()] = name
        return name.lower(), at + 4 + size

    def _read_diffs(self, data: bytes, at: int, count: int) -> int:
        """Morphs stored as scaled offsets of every vertex; the offset past them."""
        size = len(self.verts)
        for _ in range(count):
            name, at = self._name(data, at)
            scale = struct.unpack_from('<f', data, at)[0]
            self.moved[name] = np.frombuffer(data, '<i2', size * 3, at + 4).reshape(-1, 3) * float(scale)
            at += 4 + size * 6
        return at

    def _read_stats(self, data: bytes, at: int, count: int, targets: np.ndarray) -> None:
        """Morphs stored as target positions of a few vertices, taken in turn from `targets`."""
        used = 0
        for _ in range(count):
            name, at = self._name(data, at)
            size = struct.unpack_from('<I', data, at)[0]
            ids = np.frombuffer(data, '<u4', size, at + 4).astype(np.int64)
            at += 4 + size * 4
            offsets = np.zeros_like(self.verts)
            offsets[ids] = targets[used:used + size] - self.verts[ids]
            self.moved[name] = offsets
            used += size


def read_egm(data: bytes) -> np.ndarray:
    """(modes, V, 3) scaled offsets, symmetric modes first."""
    if data[:8] != b'FREGM002':
        raise ValueError('not an .egm')
    count, symmetric, asymmetric = struct.unpack_from('<3I', data, 8)
    step = 4 + count * 6
    return np.array([np.frombuffer(data, '<i2', count * 3, at + 4).reshape(-1, 3)
                     * float(struct.unpack_from('<f', data, at)[0])
                     for at in range(_EGM_HEADER, _EGM_HEADER + (symmetric + asymmetric) * step, step)])


def expressive(tri: Tri) -> bool:
    """Whether each landmark expression moves something; a faceless head's (an Ash Ghoul) do not."""
    return all(np.any(tri.moved.get(name, 0)) for name in _LANDMARK_MORPHS)


def _feature_points(tri: Tri) -> list:
    """Center and half-width points of each landmark expression's moving region."""
    points = []
    for name in _LANDMARK_MORPHS:
        weight = (tri.moved[name] ** 2).sum(axis=1)
        weight = weight ** 1.0 / weight.sum()
        center = weight @ tri.verts
        half = np.array([np.sqrt(weight @ (tri.verts[:, 0] - center[0]) ** 2), 0.0, 0.0])
        points += [center, center + half, center - half]
    return points


def landmarks(tri: Tri) -> np.ndarray:
    """The same named points on any head: eyelids, brows, lips, nose, chin, crown, nape and jaw sides."""
    v, points = tri.verts, _feature_points(tri)
    lip, eyes = points[12], (points[0] + points[3]) / 2
    middle = np.abs(v[:, 0]) < 0.5
    nose = v[middle][v[middle][:, 1].argmax()]
    below = v[middle & (v[:, 2] < lip[2] - 1) & (v[:, 2] > lip[2] - 5)]
    crown = v[v[:, 2].argmax()] * (0, 1, 1)
    nape = np.array([0.0, v[np.abs(v[:, 2] - eyes[2]) < 1.5][:, 1].min(), eyes[2]])
    level = v[np.abs(v[:, 2] - lip[2]) < 0.8]
    sides = [np.array([x, level[np.abs(level[:, 0] - x) < 0.6][:, 1].max(), lip[2]])
             for x in (level[:, 0].min(), level[:, 0].max())]
    return np.array(points + [nose, below[below[:, 1].argmax()], crown, nape] + sides)


#: Units of distance that a unit normal, and an expression's largest movement, are worth when two heads are matched.
_TURN, _STIR = 1.5, 1.2

#: Marks closer than this are one spot; past it they count this many times over in the final choice.
_ALIKE, _STRICT = 1.0, 2.0

#: Expressions that tell an upper lip from a lower one and a lid from the skin around it.
_TELLING_MORPHS = ('bigaah', 'oohq', 'blinkleft', 'blinkright')

#: Smoothing passes of each step that bends one head onto another.
_BENDS = (40, 30, 20, 14, 10, 7, 5, 4, 3, 3)

#: A vertex further than this from the other head has no counterpart there.
_NO_TWIN = 1.5


def marks(tri: Tri, verts: np.ndarray) -> np.ndarray:
    """(V,15) telling a head's vertices apart beyond their place: normals and moves in shared expressions."""
    moves = [tri.moved.get(name, np.zeros_like(tri.verts)) for name in _TELLING_MORPHS]
    moves = [m * _STIR / max(np.linalg.norm(m, axis=1).max(), 1e-6) for m in moves]
    return np.hstack([vertex_normals(verts, tri.faces) * _TURN, *moves])


def nearest_on(points: np.ndarray, verts: np.ndarray, faces: np.ndarray, tries: int = 24, told: tuple = None) -> tuple:
    """(vertex ids (N,3), weights (N,3)) of the surface point nearest each of `points`.

    `told` is the `marks` of the points and of the vertices; a point then takes the spot that is most alike, not only nearest.
    """
    corners, places, wanted = verts[faces], verts[faces].mean(axis=1), points
    if told is not None:
        places, wanted = np.hstack([places, told[1][faces].mean(axis=1)]), np.hstack([points, told[0]])
    cand = cKDTree(places).query(wanted, k=min(tries, len(faces)))[1]
    a, b, c = (corners[cand, i] for i in range(3))
    ab, ac, ap = b - a, c - a, points[:, None] - a
    d00, d01, d11, d20, d21 = (np.einsum('pki,pki->pk', x, y)
                               for x, y in ((ab, ab), (ab, ac), (ac, ac), (ap, ab), (ap, ac)))
    den = np.maximum(d00 * d11 - d01 * d01, 1e-12)
    v, w = (d11 * d20 - d01 * d21) / den, (d00 * d21 - d01 * d20) / den
    weights = np.clip(np.stack([1 - v - w, v, w], axis=-1), 0, None)
    weights /= weights.sum(axis=-1, keepdims=True)
    hit = (weights[..., None] * np.stack([a, b, c], axis=2)).sum(axis=2)
    distance = ((hit - points[:, None]) ** 2).sum(axis=-1)
    if told is not None:
        found = np.einsum('pkc,pkcm->pkm', weights, told[1][faces[cand]])
        unlike = np.linalg.norm(found - told[0][:, None], axis=-1)
        distance = distance + (_STRICT * (unlike - _ALIKE).clip(0)) ** 2
    best = distance.argmin(axis=1)
    rows = np.arange(len(points))
    return faces[cand[rows, best]], weights[rows, best]


def bent_onto(verts: np.ndarray, source: Tri, target: Tri) -> np.ndarray:
    """The source head's vertices, already lined up by landmarks, drawn step by step onto the target's surface.

    See: docs/commentary/asset_convert_facegen.md#baked-faces
    """
    theirs, out = marks(target, target.verts), verts.copy()
    for passes in _BENDS:
        ids, weights = nearest_on(out, target.verts, target.faces, told=(marks(source, out), theirs))
        pull = np.einsum('vk,vkc->vc', weights, target.verts[ids]) - out
        pull *= np.clip(2 - np.linalg.norm(pull, axis=1, keepdims=True) / _NO_TWIN * 2, 0, 1)
        out += _smoothed(pull, source.verts, source.faces, passes)
    return out


def _pushed_out(verts: np.ndarray, faces: np.ndarray, skin: np.ndarray, skin_faces: np.ndarray, gap: float) -> np.ndarray:
    """One round of `clear_of_skin`: every vertex raised by the largest shortfall found on its triangles."""
    corners = skin[skin_faces]
    up = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    normals = np.zeros_like(skin)
    for corner in range(3):
        np.add.at(normals, skin_faces[:, corner], up)
    normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-9)
    spots = (np.einsum('sk,fkc->fsc', _SPOTS, verts[faces])).reshape(-1, 3)
    ids, weights = nearest_on(spots, skin, skin_faces, 8)
    under, rise = (np.einsum('vk,vkc->vc', weights, table[ids]) for table in (skin, normals))
    owners, short = np.repeat(faces, len(_SPOTS), axis=0), gap - ((spots - under) * rise).sum(axis=1)
    near = np.unique(ids)
    ids, weights = nearest_on(skin[near], verts, faces, 8)
    away = np.einsum('vk,vkc->vc', weights, verts[ids]) - skin[near]
    beside = np.linalg.norm(away, axis=1) < _POKE
    owners = np.vstack([owners, ids[beside]])
    short = np.concatenate([short, (gap - (away * normals[near]).sum(axis=1))[beside]])
    rise = np.vstack([rise, normals[near][beside]])
    lift, way = np.zeros(len(verts)), np.zeros_like(verts)
    for corner in range(3):
        np.maximum.at(lift, owners[:, corner], short.clip(0, _POKE))
        np.add.at(way, owners[:, corner], rise)
    return verts + way / np.maximum(np.linalg.norm(way, axis=1, keepdims=True), 1e-9) * lift[:, None]


def clear_of_skin(verts: np.ndarray, faces: np.ndarray, skin: np.ndarray, skin_faces: np.ndarray, gap: float) -> np.ndarray:
    """A thin part's vertices raised until its triangles, not only its corners, stand `gap` off the skin.

    See: docs/commentary/asset_convert_facegen.md#fallout-head-parts
    """
    for _ in range(3):
        verts = _pushed_out(verts, faces, skin, skin_faces, gap)
    return verts


def vertex_normals(verts: np.ndarray, faces: np.ndarray) -> np.ndarray:
    """(V,3) unit normals of a surface, seam twins sharing one."""
    group = np.unique(verts.round(3), axis=0, return_inverse=True)[1].ravel()
    total = np.zeros((group.max() + 1, 3))
    across = np.cross(verts[faces[:, 1]] - verts[faces[:, 0]], verts[faces[:, 2]] - verts[faces[:, 0]])
    for corner in range(3):
        np.add.at(total, group[faces[:, corner]], across)
    total /= np.maximum(np.linalg.norm(total, axis=1, keepdims=True), 1e-9)
    return total[group]


def _smoothed(offsets: np.ndarray, verts: np.ndarray, faces: np.ndarray, passes: int) -> np.ndarray:
    """Each vertex's offset averaged with its neighbors', seam twins sharing one value."""
    group = np.unique(verts.round(3), axis=0, return_inverse=True)[1].ravel()
    count = group.max() + 1
    edges = np.vstack([group[faces[:, pair]] for pair in ([0, 1], [1, 2], [2, 0])])
    edges = np.unique(np.vstack([edges, edges[:, ::-1]]), axis=0)
    degree = np.maximum(np.bincount(edges[:, 0], minlength=count), 1)[:, None]
    total = np.zeros((count, 3))
    np.add.at(total, group, offsets)
    total /= np.bincount(group)[:, None]
    for _ in range(passes):
        around = np.zeros_like(total)
        np.add.at(around, edges[:, 0], total[edges[:, 1]])
        total = (total + around / degree) / 2
    return total[group]


#: A target vertex this near the source skin is that skin; from the second distance on it is its own (an ear, a nostril).
_ON_SKIN, _OFF_SKIN = 0.6, 1.4

#: Added to a point's distance from the source's ear mesh: an ear ends sooner than skin does.
_EAR = 0.2

#: A target vertex turned further from the source skin than this cosine is the inside of a lip, lid or nostril.
_FACING = 0.5


def off_skin(distance: np.ndarray) -> np.ndarray:
    """0 for a point on the source skin, 1 for one that is a part the source head lacks, smoothly between."""
    far = np.clip((distance - _ON_SKIN) / (_OFF_SKIN - _ON_SKIN), 0, 1)
    return far * far * (3 - 2 * far)


#: Lip vertices this near at rest touch, and the distance over which closing a gap between them fades.
_TOUCH, _LIP_FADE = 0.2, 0.4

#: The expression that opens the mouth, and the shares of its drop that make a vertex the lower and the upper lip's.
_OPEN, _LOWER, _UPPER = 'bigaah', 0.6, 0.15


def _touching_lips(tri: Tri) -> tuple:
    """(upper, lower) vertex ids of a head's lips that rest on each other."""
    drop, lip = tri.moved[_OPEN][:, 2], landmarks(tri)[12]
    near = np.linalg.norm(tri.verts - lip, axis=1) < 2.5
    most = drop[near].min()
    upper, lower = np.flatnonzero(near & (drop > _UPPER * most)), np.flatnonzero(near & (drop < _LOWER * most))
    apart, twin = cKDTree(tri.verts[lower]).query(tri.verts[upper])
    return upper[apart < _TOUCH], lower[twin[apart < _TOUCH]]


def neck_edge(tri: Tri) -> np.ndarray:
    """The vertex ids of a head's open edge at the neck: the one its lowest open vertex is on.

    See: docs/commentary/asset_convert_facegen.md#neck-seam
    """
    first, group = np.unique(tri.verts.round(3), axis=0, return_index=True, return_inverse=True)[1:]
    group = group.ravel()
    sides, shared = np.unique(np.sort(group[tri.faces[:, [[0, 1], [1, 2], [2, 0]]]].reshape(-1, 2), axis=1), axis=0, return_counts=True)
    a, b = sides[shared == 1].T
    ring = connected_components(coo_matrix((np.ones(len(a)), (a, b)), shape=(len(first),) * 2), directed=False)[1]
    lowest = a[tri.verts[first[a], 2].argmin()]
    return np.flatnonzero(ring[group] == ring[lowest])


class HeadTransfer:
    """One source head's offsets on one Skyrim head; `base` is the plain head a variant (old, ghoul) departs from."""

    def __init__(self, source: Tri, modes: np.ndarray, target: Tri, base: Tri = None, ears: tuple = None):
        """Line the heads up and resample every mode; `ears`: (vertices, modes) of ears the source keeps in their own mesh."""
        plain = base or source
        warp = RBFInterpolator(landmarks(plain), landmarks(target), kernel='thin_plate_spline', smoothing=0.05)
        self.warp, self.source, self.plain = warp, source, bent_onto(warp(plain.verts), plain, target)
        self.told = marks(target, target.verts), marks(plain, self.plain)
        self.ids, self.weights = nearest_on(target.verts, self.plain, plain.faces, told=self.told)
        self.modes = self._carried(modes[:, :len(source.verts)])
        self.variant = self._carried((source.verts - plain.verts)[None])[0]
        rise = np.clip((target.verts[:, 2] - target.verts[:, 2].min() - _NECK_HOLD) / _NECK_RAMP, 0, 1)
        rise = np.minimum(rise, cKDTree(target.verts[neck_edge(target)]).query(target.verts)[0] / _SEAM_RAMP)
        self.strength = (rise * rise * (3 - 2 * rise))[:, None]
        self.target, self.lips = target, _touching_lips(target)
        spots, goal = landmarks(plain), landmarks(target)
        spread = spots - spots.mean(axis=0)
        self.scale = (spread * (goal - goal.mean(axis=0))).sum() / (spread * spread).sum()
        self.centers = spots.mean(axis=0), goal.mean(axis=0)
        apart = target.verts - np.einsum('vk,vkc->vc', self.weights, self.plain[self.ids])
        beneath = self.told[1][self.ids][..., :3] / _TURN
        along = (np.einsum('vk,vkc->vc', self.weights, beneath) * self.told[0][:, :3] / _TURN).sum(axis=1)
        tucked = np.clip((_FACING - along) / _FACING, 0, 1)
        self.own = np.maximum(off_skin(np.linalg.norm(apart, axis=1)), tucked)
        self.ears, self.ear_mesh = None if ears is None else warp(ears[0]), ears
        self.own = np.maximum(self.own, self.on_ears(target.verts))[:, None]
        self.head = self._carried((self.stood(source.verts) - self.plain)[None])[0] - apart * (1 - self.own)

    def on_ears(self, points: np.ndarray) -> np.ndarray:
        """1 on an ear the source head lacks, 0 away from it."""
        return np.zeros(len(points)) if self.ears is None else 1 - off_skin(cKDTree(self.ears).query(points)[0] + _EAR)

    def _carried(self, offsets: np.ndarray) -> np.ndarray:
        """(M, V_source, 3) offsets read at each target vertex."""
        return np.einsum('vk,mvkc->mvc', self.weights, offsets[:, self.ids])

    def offsets(self, coefficients: np.ndarray) -> np.ndarray:
        """(V,3) offsets of the Skyrim head for (80,) coefficients, held at the neck seam."""
        moved = self.variant + np.tensordot(coefficients, self.modes, 1)
        return _smoothed(moved, self.target.verts, self.target.faces, 2) * self.strength

    def stood(self, verts: np.ndarray) -> np.ndarray:
        """Points of the source head's space, sized and placed as `whole` places the head."""
        return self.scale * (verts - self.centers[0]) + self.centers[1]

    def whole(self, coefficients: np.ndarray, race: np.ndarray = 0.0) -> np.ndarray:
        """(V,3) offsets giving the Skyrim head the source face, held at the neck seam; `race` is the morph added later."""
        moved = self.head + self.scale * np.tensordot(coefficients, self.modes, 1)
        moved = self._shut(_smoothed(moved, self.target.verts, self.target.faces, 1))
        return (moved if self.ears is None else self._with_ears(moved, coefficients, self.target.verts + race * self.own)) * self.strength

    def _shut(self, moved: np.ndarray) -> np.ndarray:
        """`moved` with lips that rest on each other brought back together, half the way each."""
        (upper, lower), out = self.lips, moved.copy()
        if not len(upper):
            return out
        gap, verts = (moved[upper] - moved[lower])[:, 2].clip(0), self.target.verts
        drop = self.target.moved[_OPEN][:, 2]
        for ids, way, side in ((upper, -0.5, drop > _UPPER * drop.min()), (lower, 0.5, drop < _LOWER * drop.min())):
            away, nearest = cKDTree(verts[ids]).query(verts)
            out[:, 2] += side * way * gap[nearest] * np.clip(1 - away / _LIP_FADE, 0, 1)
        return out

    def _with_ears(self, moved: np.ndarray, coefficients: np.ndarray, shaped: np.ndarray) -> np.ndarray:
        """`moved` with each ear of the head `shaped` by its race set where, and as large as, the source's own ear is."""
        verts, modes = self.ear_mesh
        ears, share, out = self.stood(verts + np.tensordot(coefficients, modes, 1)), self.on_ears(self.target.verts), moved.copy()
        for side in (-1, 1):
            mine = (share > 0.5) & (self.target.verts[:, 0] * side > 0)
            theirs = ears[ears[:, 0] * side > 0]
            if not mine.any() or not len(theirs):
                continue
            was = shaped[mine]
            low, high, to_low, to_high = was.min(0), was.max(0), theirs.min(0), theirs.max(0)
            size = np.linalg.norm(to_high - to_low) / np.linalg.norm(high - low)
            near = (share > 0) & (self.target.verts[:, 0] * side > 0)
            placed = size * (shaped[near] - (low + high) / 2) + (to_low + to_high) / 2
            out[near] += (placed - shaped[near] - moved[near]) * share[near, None]
        return out

    def seated(self, verts: np.ndarray, moved: np.ndarray = None) -> np.ndarray:
        """Where a part modeled on the source head sits on the Skyrim head (its vertices `moved`), its stand-off from the skin kept."""
        ids, weights = nearest_on(verts, self.source.verts, self.source.faces)
        skin, plain = (np.einsum('vk,vkc->vc', weights, surface[ids]) for surface in (self.source.verts, self.plain))
        ids, weights = nearest_on(plain, self.target.verts, self.target.faces)
        head = self.target.verts if moved is None else self.target.verts + moved
        return np.einsum('vk,vkc->vc', weights, head[ids]) + self.scale * (verts - skin)
