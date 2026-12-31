"""The source game's face skin on Skyrim's head: color, bumps and each NPC's own shades.

The older engines draw a face as (texture + FaceGen color shift) * 4 * the age
map, bumped by the age map's normal map. Skyrim shows one texture through a
per-NPC tint, so the shared part is repainted into Skyrim's layout once and
the FaceTint is solved to draw the NPC's own colors.

See: docs/commentary/asset_convert_facegen.md#face-skin
"""

import io
import struct
from dataclasses import dataclass, field

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter

from asset_convert.character.face_light import eased
from asset_convert.character.face_paint_kept import painted_features, pigment
from asset_convert.character.facegen_egt import ENGINE_MODES
from asset_convert.character.facegen_shape import nearest_on, off_skin
from asset_convert.texture.dds_rgb import open_image

#: First bytes of an .egt and where its modes start.
_EGT_MAGIC, _EGT_HEADER = b'FREGT003', 64

#: The engines' plain age map times the 4 it is multiplied by.
_PLAIN_AGE = 4 * np.array([62.0, 65.0, 62.0]) / 255.0

#: Years between two age maps, and the oldest there can be.
_DECADE, _OLDEST = 10, 100

#: Barycentric slack that paints past a triangle's edge; points matched at once and triangles weighed for each.
_BLEED, _CHUNK, _TRIES = -0.2, 6000, 12

#: Darkest and brightest texture value the tint is solved for.
_DARK, _BRIGHT = 0.04, 0.96


#: Spread of a pore, of the skin judged around it and of the fade between, as shares of the texture's side.
_PORE, _AROUND, _FADE = 2.5 / 1024, 7.0 / 1024, 4.0 / 1024

#: Relief above this many times the usual skin's is a crease or a feature, not pores; and how much pores are raised.
_BUSY, _RAISED = 1.25, 1.3

#: Spread of Skyrim's skin relief that is not another face's features, and the share of it shown beside the pores.
_FOLD, _FOLDED = 9.0 / 1024, 0.5

#: Spreads of the edges of the source's paint: close around eyes and lips, wide around brows and nose.
_CLOSE_EDGE, _WIDE_EDGE = 0.004, 0.014

#: Spread of the edge between lips and skin, and between the skin and the eyes and brows.
_LIP_EDGE, _PLAIN_EDGE = 0.006, 0.004

#: Most a pore darkens or lightens the skin.
_PORE_SHADE = 0.15


# ---------------------------------------------------------------------------
# Images
# ---------------------------------------------------------------------------

def image(data: bytes, mode: str = 'RGB') -> np.ndarray:
    """An image file as (H,W,C) floats 0..1."""
    return np.asarray(open_image(io.BytesIO(data)).convert(mode), dtype=np.float32) / 255.0


def resized(pixels: np.ndarray, width: int, height: int) -> np.ndarray:
    """(height,width,C) floats of an (H,W,C) image."""
    if pixels.shape[:2] == (height, width):
        return pixels
    kind = Image.BOX if pixels.shape[1] > width else Image.BICUBIC
    return np.stack([np.asarray(Image.fromarray(pixels[..., c].astype(np.float32)).resize((width, height), kind))
                     for c in range(pixels.shape[2])], axis=-1)


def sampled(pixels: np.ndarray, uvs: np.ndarray) -> np.ndarray:
    """Bilinear samples (N,C) of an (H,W,C) image, wrapping."""
    size = np.array([pixels.shape[1], pixels.shape[0]])
    at = (uvs % 1.0) * size - 0.5
    low = np.floor(at).astype(np.int32)
    fx, fy = np.split((at - low).astype(np.float32), 2, axis=1)
    pick = lambda dx, dy: pixels[(low[:, 1] + dy) % size[1], (low[:, 0] + dx) % size[0]]
    return (pick(0, 0) * (1 - fx) + pick(1, 0) * fx) * (1 - fy) + (pick(0, 1) * (1 - fx) + pick(1, 1) * fx) * fy


def color_planes(data: bytes) -> list:
    """[(scale, (H, W, 3) signed bytes)] color shifts of an .egt, turned top row first: the file counts rows from the chin up."""
    if not data or data[:8] != _EGT_MAGIC:
        return []
    high, wide, count = struct.unpack_from('<3I', data, 8)
    step = 4 + 3 * wide * high
    return [(struct.unpack_from('<f', data, at)[0] / 255.0,
             np.frombuffer(data, 'i1', step - 4, at + 4).reshape(3, high, wide).transpose(1, 2, 0)[::-1])
            for at in range(_EGT_HEADER, _EGT_HEADER + min(count, ENGINE_MODES) * step, step)]


# ---------------------------------------------------------------------------
# The source head's own drawing
# ---------------------------------------------------------------------------

def age_maps(find, texture: str, female: int, age: float) -> tuple:
    """(age map bytes or None, normal map bytes or None) of a head texture for a face `age` years old.

    `find` gives a texture's bytes by path without extension. The nearest decade at or below the age that exists is taken.
    """
    stem = texture.rsplit('.', 1)[0]
    for decade in range(int(min(age, _OLDEST)) // _DECADE * _DECADE, -1, -_DECADE) if age >= 0 else ():
        name = f"{stem}{'MF'[female]}{decade}"
        detail = find(name)
        if detail:
            return detail, find(name + '_n') or find(stem + '_n')
    return None, find(stem + '_n')


def drawn_face(texture: np.ndarray, planes: list, tone: np.ndarray, detail) -> np.ndarray:
    """(H,W,3) colors the source engine lights, for FGTS `tone` and age map `detail` (None: the plain one)."""
    high, wide = texture.shape[:2]
    shift = np.zeros(planes[0][1].shape if planes else (1, 1, 3), np.float32)
    for much, (scale, plane) in zip(tone, planes):
        shift += plane * np.float32(much * scale)
    aged = _PLAIN_AGE.astype(np.float32) if detail is None else 4 * resized(detail, wide, high)
    return ((texture + resized(shift, wide, high)).clip(0, 1) * aged).clip(0, 1)


# ---------------------------------------------------------------------------
# From one layout to the other
# ---------------------------------------------------------------------------

def _cross(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """The 2D cross product along the last axis."""
    return a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]


def unit(vectors: np.ndarray) -> np.ndarray:
    """Vectors at length one."""
    return vectors / np.maximum(np.linalg.norm(vectors, axis=-1, keepdims=True), 1e-9)


def texels(uvs: np.ndarray, faces: np.ndarray, width: int, height: int) -> tuple:
    """(texel columns and rows (N,2), triangle (N,), corner weights (N,3)) covering a mesh's UV layout, each texel once."""
    cells, owners, shares = [], [], []
    for face, corners in enumerate(uvs[faces] * (width, height) - 0.5):
        low, high = np.floor(corners.min(0)).astype(int) - 1, np.ceil(corners.max(0)).astype(int) + 2
        xs, ys = np.meshgrid(np.arange(max(low[0], 0), min(high[0], width)), np.arange(max(low[1], 0), min(high[1], height)))
        area = _cross(corners[1] - corners[0], corners[2] - corners[0])
        if abs(area) < 1e-9 or not xs.size:
            continue
        cell = np.stack([xs.ravel(), ys.ravel()], axis=1)
        second = _cross(cell - corners[0], corners[2] - corners[0]) / area
        third = _cross(corners[1] - corners[0], cell - corners[0]) / area
        weights = np.stack([1 - second - third, second, third], axis=1)
        inside = weights.min(axis=1) > _BLEED
        cells.append(cell[inside].astype(np.int32))
        owners.append(np.full(int(inside.sum()), face, np.int32))
        shares.append(weights[inside].astype(np.float32))
    cells, owners, shares = np.vstack(cells), np.concatenate(owners), np.vstack(shares)
    once = len(cells) - 1 - np.unique((cells[:, 1] * width + cells[:, 0])[::-1], return_index=True)[1]
    return cells[once], owners[once], shares[once]


def tangents(verts: np.ndarray, faces: np.ndarray, uvs: np.ndarray) -> tuple:
    """Unit (V,3) directions of rising U and rising V at each vertex."""
    place, uv = verts[faces], uvs[faces]
    e1, e2, d1, d2 = place[:, 1] - place[:, 0], place[:, 2] - place[:, 0], uv[:, 1] - uv[:, 0], uv[:, 2] - uv[:, 0]
    sign = np.sign(_cross(d1, d2))[:, None]
    along_u, along_v = sign * (e1 * d2[:, 1:] - e2 * d1[:, 1:]), sign * (e2 * d1[:, :1] - e1 * d2[:, :1])
    out = []
    for along in (along_u, along_v):
        total = np.zeros_like(verts)
        for corner in range(3):
            np.add.at(total, faces[:, corner], unit(along))
        out.append(unit(total))
    return tuple(out)


@dataclass
class Layout:
    """Skyrim's head texture, texel by texel: `cells` (N,2), source `uvs` (N,2), `keep` (N,1) on the source's skin.

    `turn` (N,2,2) takes a source map's tilt to this layout's, `axes` (N,2,3) are the directions of rising U and V,
    `paint` (N,1) is how much of the source's paint its features keep, `lips` and `plain` (N,1) are `pigment`'s,
    `covers` {spread: what the layout covers of it}.
    """

    size: int
    cells: np.ndarray
    uvs: np.ndarray
    keep: np.ndarray
    turn: np.ndarray
    axes: np.ndarray
    paint: np.ndarray = None
    lips: np.ndarray = None
    plain: np.ndarray = None
    covers: dict = field(default_factory=dict)

    def filled(self, values: np.ndarray) -> np.ndarray:
        """A (size,size,C) image of (N,C) texel values, the space between charts their mean."""
        out = np.tile(values.mean(axis=0), (self.size, self.size, 1))
        out[self.cells[:, 1], self.cells[:, 0]] = values
        return out

    def spread(self, values: np.ndarray, sigma: float) -> np.ndarray:
        """(N,C) texel values averaged with those within `sigma` (a share of the side) on the layout."""
        columns, rows = self.cells.T
        image, out = np.zeros((self.size, self.size), np.float32), np.empty_like(values)
        if sigma not in self.covers:
            image[rows, columns] = 1
            self.covers[sigma] = gaussian_filter(image, sigma * self.size)[rows, columns]
        for channel in range(values.shape[1]):
            image[rows, columns] = values[:, channel]
            out[:, channel] = gaussian_filter(image, sigma * self.size)[rows, columns] / self.covers[sigma]
        return out

    def own(self, pixels: np.ndarray) -> np.ndarray:
        """(N,C) values of a texture already in Skyrim's layout."""
        return resized(pixels, self.size, self.size)[self.cells[:, 1], self.cells[:, 0]]

    def repaint(self, pixels: np.ndarray) -> np.ndarray:
        """(N,C) values of a source texture at every texel."""
        wide = max(self.size, 1)
        shrunk = pixels if pixels.shape[1] <= wide else resized(pixels, wide, wide * pixels.shape[0] // pixels.shape[1])
        return sampled(shrunk, self.uvs)


def lay_out(transfer, size: int) -> Layout:
    """Match every texel of the target head's texture to the source texture through the lined-up heads."""
    target, source = transfer.target, transfer.source
    cells, owner, weights = texels(target.uvs, target.faces, size, size)
    read = lambda values, part: np.einsum('nk,nkc->nc', weights[part], values[target.faces[owner[part]]])
    along, light = tangents(target.verts, target.faces, target.uvs), lambda values: values.astype(np.float32)
    plain, mine, theirs = light(transfer.plain), light(transfer.told[0]), light(transfer.told[1])
    own = tangents(transfer.plain, source.faces, source.uvs)
    uvs, turn, keep, axes = (np.empty((len(cells), *shape), np.float32) for shape in ((2,), (2, 2), (1,), (2, 3)))
    for at in range(0, len(cells), _CHUNK):
        part = slice(at, at + _CHUNK)
        points = read(target.verts, part)
        ids, near = nearest_on(light(points), plain, source.faces, _TRIES, (read(mine, part), theirs))
        from_source = lambda values: np.einsum('nk,nkc->nc', near, values[ids])
        uvs[part] = from_source(source.uvs)
        apart = np.linalg.norm(points - from_source(transfer.plain), axis=1)
        keep[part, 0] = (1 - off_skin(apart)) * (1 - transfer.on_ears(points)) * read(transfer.strength, part)[:, 0]
        for row, axis in enumerate(along):
            axes[part, row] = unit(read(axis, part))
        for column, direction in enumerate(own):
            turn[part, :, column] = np.einsum('nac,nc->na', axes[part], from_source(direction))
    layout = Layout(size, cells, uvs, keep, turn, axes)
    laid = lambda values, edge: layout.spread(light((weights * values[target.faces[owner]]).sum(axis=1, keepdims=True)), edge).clip(0, 1)
    layout.paint = np.maximum(*map(laid, painted_features(target), (_CLOSE_EDGE, _WIDE_EDGE)))
    layout.lips, layout.plain = map(laid, pigment(target), (_LIP_EDGE, _PLAIN_EDGE))
    return layout


# ---------------------------------------------------------------------------
# What Skyrim shows
# ---------------------------------------------------------------------------

def surface_tilt(layout: Layout, normals: np.ndarray, model_space: bool) -> np.ndarray:
    """(N,2) tilt along rising U and V of one of Skyrim's own normal maps; a model-space one has its Z in green."""
    at = layout.own(normals) * 2.0 - 1.0
    return np.einsum('nac,nc->na', layout.axes, at[:, [0, 2, 1]]) if model_space else at[:, :2]


def pores(layout: Layout, tilt: np.ndarray) -> tuple:
    """((N,2) the pores of a skin's `tilt`, (N,1) how plain the skin is there): 0 where it has creases or a feature.

    See: docs/commentary/asset_convert_facegen.md#pores
    """
    fine = tilt - layout.spread(tilt, _PORE)
    relief = np.sqrt(layout.spread((fine ** 2).sum(axis=1, keepdims=True), _AROUND))
    plain = np.minimum(1, _BUSY * np.median(relief) / np.maximum(relief, 1e-5)) ** 3
    plain = layout.spread(plain, _FADE)
    return fine * plain * _RAISED, plain


def folds(layout: Layout, tilt: np.ndarray, fine: np.ndarray, plain: np.ndarray) -> np.ndarray:
    """(N,2) what a Skyrim skin's `tilt` has between its pores `fine` and its sculpted features, where it is `plain`."""
    return _FOLDED * plain * (tilt - layout.spread(tilt.astype(np.float32), _FOLD) - fine)


def pored(layout: Layout, shown: np.ndarray, skyrim: np.ndarray, plain: np.ndarray) -> np.ndarray:
    """The (H,W,3) texture `shown` with the pores of Skyrim's color texture `skyrim` where the skin is `plain`."""
    gray = layout.own(skyrim).mean(axis=1, keepdims=True) + 0.02
    shade = (gray / layout.spread(gray, _PORE) - 1).clip(-_PORE_SHADE, _PORE_SHADE) * plain * layout.keep
    return layout.filled((layout.own(shown) * (1 + shade)).clip(0, 1))


def bump_map(layout: Layout, bumps: np.ndarray, shine: np.ndarray, own: np.ndarray, fine: np.ndarray, much, steepest: float) -> np.ndarray:
    """(H,W,4) tangent-space normal map of the target head from a source one; `shine` (H,W,1) is its alpha.

    `own` is the tilt of Skyrim's skin, shown where the source has none, and `fine` its finer relief, shown everywhere else.
    `much` is the share of the source's relief kept, `steepest` the most it tilts.
    """
    tilt = np.einsum('nrc,nc->nr', layout.turn, layout.repaint(bumps)[:, :2] * 2.0 - 1.0)
    tilt = (eased(layout, tilt, bumps.shape[0], steepest) * much + fine) * layout.keep + own * (1 - layout.keep)
    rise = np.sqrt((1.0 - (tilt ** 2).sum(axis=1, keepdims=True)).clip(0.05, 1))
    normal = layout.filled((np.hstack([tilt, rise]) + 1.0) / 2.0)
    return np.dstack([normal, resized(shine, layout.size, layout.size)])


def shared_diffuse(layout: Layout, face: np.ndarray, skyrim: np.ndarray, skin: np.ndarray) -> np.ndarray:
    """(H,W,3) source face texture in Skyrim's layout, meeting Skyrim's own `skyrim` texture at the neck.

    It is as bright as the bodies of its wearers, whose usual tint is `skin`, so each one's own tint has room both ways.
    """
    own, painted = layout.own(skyrim), layout.repaint(face)
    share = layout.keep / max(layout.keep.sum(), 1e-9)
    level = blended((own * share).sum(axis=0), skin)
    shown = _calmed(painted, (painted * share).sum(axis=0), level) * level
    return layout.filled((shown * layout.keep + own * (1 - layout.keep)).clip(0, 1))


def mixed(layout: Layout, shown: np.ndarray, skyrim: np.ndarray, paint: np.ndarray) -> np.ndarray:
    """(H,W,3) Skyrim's skin texture with the source's `shown` over it where its `paint` is kept."""
    own = layout.own(skyrim)
    return layout.filled(own + (layout.own(shown) - own) * paint)


def _shades(colors: np.ndarray, usual: np.ndarray, level: np.ndarray) -> np.ndarray:
    """Each color as a multiple of the average `usual`, calmed where the drawn `level` is brighter."""
    return 1 + (colors - usual) / np.maximum(np.maximum(usual, level), 1e-3)


def blended(base: np.ndarray, tint: np.ndarray) -> np.ndarray:
    """What Skyrim draws of texture `base` under `tint`."""
    return base * base + 2 * tint * base * (1 - base)


def _calmed(colors: np.ndarray, usual: np.ndarray, level: np.ndarray) -> np.ndarray:
    """`_shades` that stray in hue from the average as much less as skin of color `level` is less colorful than `usual`."""
    shades = _shades(colors, usual, level)
    gray = shades.mean(axis=1, keepdims=True)
    calm = np.clip((np.ptp(level) / max(level.mean(), 1e-3)) / max(np.ptp(usual) / usual.mean(), 1e-3), 0, 1)
    return gray + (shades - gray) * calm


def toned(layout: Layout, colors: np.ndarray, own: np.ndarray, skin: np.ndarray) -> np.ndarray:
    """The shades of the (N,3) `colors`, their average that of Skyrim's texels `own` under the tint `skin`."""
    share = layout.keep / max(layout.keep.sum(), 1e-9)
    usual, body = np.maximum((colors * share).sum(axis=0), 1e-3), (blended(own, skin) * share).sum(axis=0)
    return _calmed(colors, usual, body) * body


def solve_tint(layout: Layout, colors: np.ndarray, shown: np.ndarray, skin: np.ndarray, paint, soft: float) -> np.ndarray:
    """(H,W,3) FaceTint that draws the texels `shown` as the (N,3) `colors`, and the neck in the body's tint `skin`.

    Where the source's `paint` is not kept, only its colors spread by `soft` are, so what is finer in `shown` stays.
    """
    drawn, under = (part + (layout.spread(part.astype(np.float32), soft) - part) * (1 - paint) for part in (colors, shown))
    under = under.clip(_DARK, _BRIGHT)
    tint = ((drawn - under * under) / (2 * under * (1 - under))).clip(0, 1)
    return layout.filled(tint * layout.keep + skin * (1 - layout.keep))
