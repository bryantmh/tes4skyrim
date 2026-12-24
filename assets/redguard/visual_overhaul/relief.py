"""Carved pages: raised and sunk shapes drawn once, that both cut the model and paint its texture.

A shape is a function of source-pixel places (x, y) giving how far each lies inside it. A page's layers go from the
top down: where two overlap, the first one wins. See: docs/commentary/assets_redguard_visual_overhaul.md#carved-pages
"""
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from scipy.ndimage import distance_transform_edt, gaussian_filter, map_coordinates
from scipy.spatial import ConvexHull, cKDTree

from building import LONGEST, fanned, raised, settled, sliced, welded
from inlay import divided, magnified, split_along
from overhaul_build import source_image
from refine import corner_normals, crosses, unit
from remodel import Model
from scans import Stuff, aged, cut, drawn_lines, leveled, smooth_colors
from setpiece import add_faces
from skins import Skin, enlarge, noise, source_pixels, step
from thin import thinned

#: Field samples per source pixel for cutting the model.
FINE = 4
#: And for a shape traced from what the page paints.
SHARP = 8


# ---------------------------------------------------------------------------
# Shapes
# ---------------------------------------------------------------------------

def box(left, top, right, bottom, corner=0.0):
    """A rectangle with corners rounded by `corner`."""
    def depth(x, y):
        """Distance inside."""
        across = np.abs(x - (left + right) / 2) - (right - left) / 2 + corner
        down = np.abs(y - (top + bottom) / 2) - (bottom - top) / 2 + corner
        return corner - np.hypot(np.maximum(across, 0), np.maximum(down, 0)) - np.minimum(np.maximum(across, down), 0)
    return depth


def oval(x0, y0, wide, tall=None):
    """A disc or ellipse of the half sizes `wide` and `tall`."""
    tall = tall or wide
    return lambda x, y: (1 - np.hypot((x - x0) / wide, (y - y0) / tall)) * min(wide, tall)


def polygon(*corners):
    """A convex or concave outline through `corners`."""
    spots = np.array(corners, float)

    def depth(x, y):
        """Distance to the nearest side, positive inside by the even-odd rule."""
        near, odd = np.full(np.shape(x), 1e9), np.zeros(np.shape(x), bool)
        for (ax, ay), (bx, by) in zip(spots, np.roll(spots, -1, 0)):
            share = np.clip(((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / ((bx - ax) ** 2 + (by - ay) ** 2), 0, 1)
            near = np.minimum(near, np.hypot(x - ax - share * (bx - ax), y - ay - share * (by - ay)))
            if ay != by:
                odd ^= ((y < ay) != (y < by)) & (x < ax + (y - ay) * (bx - ax) / (by - ay))
        return np.where(odd, near, -near)
    return depth


def stroke(wide, *corners):
    """A line `wide` across through `corners`, its ends round."""
    spots = np.array(corners, float)

    def depth(x, y):
        """Distance inside the line."""
        near = np.full(np.shape(x), 1e9)
        for (ax, ay), (bx, by) in zip(spots, spots[1:]):
            share = np.clip(((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / ((bx - ax) ** 2 + (by - ay) ** 2), 0, 1)
            near = np.minimum(near, np.hypot(x - ax - share * (bx - ax), y - ay - share * (by - ay)))
        return wide / 2 - near
    return depth


def star(x, y, size):
    """An eight-pointed star: two crossed squares."""
    side = .72 * size
    return every(box(x - side, y - side, x + side, y + side), polygon((x, y - size), (x + size, y), (x, y + size), (x - size, y)))


def rim(shape, wide):
    """The band `wide` across just inside a shape's outline."""
    return lambda x, y: wide / 2 - np.abs(shape(x, y) - wide / 2)


def every(*shapes):
    """All of the shapes together."""
    return lambda x, y: np.maximum.reduce([shape(x, y) for shape in shapes])


def less(shape, *holes):
    """A shape without the `holes`."""
    return lambda x, y: np.minimum(shape(x, y), -every(*holes)(x, y))


def within(*shapes):
    """What all of the shapes share."""
    return lambda x, y: np.minimum.reduce([shape(x, y) for shape in shapes])


def moved(shape, right=0.0, down=0.0):
    """A shape pushed over the page."""
    return lambda x, y: shape(x - right, y - down)


def mirrored(shape, middle, axis=0):
    """A shape and its reflection about the upright (0) or level (1) line `middle`."""
    if axis:
        return lambda x, y: np.maximum(shape(x, y), shape(x, 2 * middle - y))
    return lambda x, y: np.maximum(shape(x, y), shape(2 * middle - x, y))


@lru_cache(None)
def inked(page, ink, ground, level, soft=.32, even=0.0):
    """How deep each spot of `page` lies in what is painted in the color `ink` over `ground`, in source pixels.

    `even` takes out light and dark broader than that many pixels first.
    """
    pixels, way = source_pixels(source_image(page)), (np.array(ink) - ground) / 255.0
    if even:
        pixels = pixels * (np.array(ground) / 255) / gaussian_filter(pixels, (even, even, 0))
    share = np.clip((pixels - np.array(ground) / 255) @ way / (way @ way), 0, 1)
    on = magnified(gaussian_filter(share, soft), tuple(n * SHARP for n in share.shape)) > level
    away = distance_transform_edt(on) - distance_transform_edt(~on)
    return gaussian_filter(away.astype(np.float32), .3 * SHARP) / FINE


def traced(page, ink, ground, level, *areas, even=0.0):
    """What `page` paints in `ink`, inside the boxes `areas`, as a shape of the carving tools; `even` as for `inked`."""
    inside = every(*(box(*area) for area in areas))

    def depth(x, y):
        """Distance inside the paint."""
        found = map_coordinates(inked(page, ink, ground, level, even=even), [np.ravel(y) * SHARP - .5, np.ravel(x) * SHARP - .5], order=1, mode="nearest")
        return np.minimum(found.reshape(np.shape(x)), inside(x, y))
    return depth


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Layer:
    """One shape in one material: world units off the wall (sunk below zero), color (0..255) or the source's own.

    `lift` and `dome` are how much its edge and its middle rise in the texture, in texels; `flat` keeps it out of the model;
    `fade` is how much of its paint has worn off. With neither `height` nor `lift` it is paint alone, without dirt at its foot.
    """

    shape: object
    height: float
    stuff: Stuff
    color: tuple = None
    lift: float = 8.0
    dome: float = 0.0
    flat: bool = False
    wear: float = .25
    fade: float = 0.0


def places(stem, scale):
    """(x, y) in source pixels of every texel of a page drawn at `scale` texels per pixel."""
    wide, tall = source_image(stem).size
    down, across = (np.mgrid[:tall * scale, :wide * scale] + .5) / scale
    return across, down


def carved(stem, ground, layers, color=None, scale=8, blur=3.0, form=0.0, seed=0, bright=1.0, tiling=True):
    """The texture of a carved page: `layers` over `ground`, which keeps the source's broad colors when `color` is None.

    `form` keeps that much of what the source draws on the ground as low relief.
    """
    pixels = source_pixels(source_image(stem))
    shape, spots = tuple(n * scale for n in pixels.shape[:2]), places(stem, scale)
    own = np.dstack([enlarge(layer, shape) for layer in np.moveaxis(smooth_colors(pixels, blur), -1, 0)])
    tone, height = cut(ground, shape, seed, tiling=tiling)
    paint = own if color is None else np.array(color, float) / 255
    drawn = np.tanh(drawn_lines(pixels, shape)[0]) if form else np.zeros(shape)
    page, height = paint * tone * (1 + .18 * form * drawn)[..., None], height + 6 * form * drawn
    gloss, stains = np.full(shape, ground.gloss, np.float32), noise(shape, (9, 9), 4, seed + 3)
    for number, layer in enumerate(reversed(layers)):
        lay((page, height, gloss), layer, layer.shape(*spots) * scale, own, stains, seed + 17 * number + 5)
    return leveled(Skin(aged(page, height, seed), height, gloss), pixels, bright)


def lay(page, layer, depth, own, stains, seed):
    """Set one layer into the arrays `page` (color, height, gloss): bright worn edge, dirt at its foot, its own scan."""
    color, height, gloss = page
    depth = depth + .8 * stains
    cover = step(-.7, .7, depth)
    tone, relief = cut(layer.stuff, depth.shape, seed)
    paint = own if layer.color is None else np.array(layer.color, float) / 255
    rubbed = layer.wear * np.exp(-((depth - 7) / 6) ** 2) * np.clip(.7 + .6 * stains, 0, 1.4)
    foot = .55 * bool(layer.height or layer.lift) * np.exp(-np.maximum(-depth if layer.height >= 0 else depth, 0) / 9)
    color *= (1 - foot * (1 - cover) * (layer.height >= 0))[..., None]
    shade = 1 + rubbed - (.75 * foot if layer.height < 0 else 0)
    kept = cover * (1 - layer.fade * step(-.5, .7, stains + .35 * relief / max(layer.stuff.relief, 1e-6)))
    color += (paint * tone * shade[..., None] - color) * kept[..., None]
    rise = np.sign(layer.height or 1) * layer.lift * step(-1, 9, depth) + layer.dome * (1 - np.exp(-np.maximum(depth, 0) / 30))
    height += (relief + rise - height * (layer.height < 0)) * cover - 2 * foot * (1 - cover)
    gloss += (layer.stuff.gloss * (1 + .5 * rubbed) - gloss) * cover


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------

@lru_cache(None)
def fields(stem, layers):
    """The depth fields of the layers the model carries, FINE samples per source pixel."""
    spots = places(stem, FINE)
    return [np.asarray(layer.shape(*spots), np.float32) for layer in layers if not layer.flat]


def on_one_page(shell):
    """The (n,3,5) corner rows of a shell's faces cut at the edges of the repeating page and moved onto its first copy."""
    rings = list(np.dstack([shell.points[shell.faces], shell.uv]))
    for axis in (0, 1):
        place = shell.uv[..., axis]
        rings = sliced(rings, axis, np.arange(np.ceil(place.min() - 1e-3), np.floor(place.max() + 1e-3) + 1))
    corners = fanned(rings)
    corners[..., 3:] -= np.floor(corners[..., 3:].mean(1, keepdims=True))
    return corners


def emboss(model, shell, page, layers, fineness=5.0, ground=0.0, stain=.05, limit=(6.0, 3.0, 2.0, 2.0)):
    """Build the faces of `page`: each layer cut out along its outline and set at its height, the rest at `ground`.

    It is thinned to `limit` here, before the baked shading makes every point of the cut outlines differ a little.
    """
    whole, model = model, Model()
    part, solid = shell.on(page), [layer for layer in layers if not layer.flat]
    if ground:
        back = raised(part, ground)
        add_faces(model, back.pick(np.arange(len(part.faces), len(back.faces))), 30, 0)
        part = back.pick(np.arange(len(part.faces)))
    outlines = fields(page, layers)
    fine = split_along(welded(on_one_page(part), page).split(LONGEST), outlines, fineness)
    rest = np.dstack([fine.points[fine.faces], fine.uv])
    for layer, outline in zip(solid, outlines):
        shown, rest = divided(rest, outline)
        if len(shown):
            add_faces(model, raised(welded(shown, page), layer.height - ground), 40, stain)
    if len(rest):
        add_faces(model, welded(rest, page), 40, stain)
    for skin, rows in thinned(model.joined(), limit, held=True).items():
        whole.rows.setdefault(skin, []).append(rows)


def slab(layers, fineness, limit, shell):
    """A slab with its broad faces carved with `layers` ({page: layers}) and its narrow ones left dressed."""
    model, shell = Model(), settled(shell)
    way = np.abs(crosses(shell.points, shell.faces)).argmax(1)
    broad = way == np.ptp(shell.points, axis=0).argmin()
    for page in np.unique(shell.page):
        cut_here = (shell.page == page) & broad & (page in layers)
        if cut_here.any():
            emboss(model, shell.pick(cut_here), page, layers[page], fineness, limit=limit)
        rest = shell.pick((shell.page == page) & ~cut_here)
        if len(rest.faces):
            add_faces(model, rest.split(40), 40, .04)
    return model


# ---------------------------------------------------------------------------
# Ruins
# ---------------------------------------------------------------------------

def crags(points, wide, seed=0):
    """Broken stone's rise and fall at `points`, about -1..1: tilted flat facets `wide` across with smaller ones on them."""
    out = np.zeros(len(points))
    for turn, (size, share) in enumerate(((1.0, .6), (.42, .28), (.17, .12))):
        rng = np.random.default_rng(seed + turn)
        ways = rng.normal(size=(4, 3))
        ways *= 2 / (wide * size * np.linalg.norm(ways, axis=1, keepdims=True))
        folded = np.abs((points @ ways.T + rng.uniform(0, 2, 4)) % 2 - 1) * 2 - 1
        out += share * (folded[:, 0] + folded[:, 1] * folded[:, 2] + .6 * folded[:, 3]) / 1.7
    return out


def split_near(rows, near, longest):
    """(3n, k) corner rows with every edge longer than `longest` halved whose middle `near` marks; no cracks open.

    Slivers thinner than a twentieth of a unit stay whole.
    """
    tris, done = rows.reshape(-1, 3, rows.shape[1]), []
    while len(tris):
        after = np.roll(tris, -1, 1)
        middle = (tris + after) / 2
        long = np.linalg.norm(tris[..., :3] - after[..., :3], axis=2)
        area = np.linalg.norm(np.cross(tris[:, 1, :3] - tris[:, 0, :3], tris[:, 2, :3] - tris[:, 0, :3]), axis=1)
        cuts = (long > longest) & (area > .05 * long.max(1, initial=0))[:, None]
        cuts[cuts] = near(middle[..., :3][cuts].round(3))
        side, chosen = np.where(cuts, long, 0).argmax(1), cuts.any(1)
        done.append(tris[~chosen])
        tris, spot, middle = tris[chosen], side[chosen], middle[chosen]
        halves, each = np.stack([tris, tris]), np.arange(len(tris))
        halves[0, each, (spot + 1) % 3] = middle[each, spot]
        halves[1, each, spot] = middle[each, spot]
        tris = halves.reshape(-1, 3, rows.shape[1])
    return np.concatenate(done).reshape(-1, rows.shape[1])


def met(rows, corners, near=.03):
    """(3n, k) corner rows cut wherever one of the `corners` of any part lies along an edge, so both sides of a joint bend alike.

    Slivers thinner than twice `near` are left out: their long sides then share every corner. The few
    whose corners all but touch would be cut without end, so the passes are counted.
    """
    tris, done, tree = rows.reshape(-1, 3, rows.shape[1]), [], cKDTree(corners)
    for _ in range(24):
        first, along = tris[..., :3], np.roll(tris, -1, 1)[..., :3] - tris[..., :3]
        long = np.linalg.norm(along, axis=2)
        solid = np.linalg.norm(np.cross(along[:, 0], along[:, 1]), axis=1) > 2 * near * long.max(1)
        tris, first, along, long = tris[solid], first[solid], along[solid], long[solid]
        found = tree.query_ball_point((first + along / 2).reshape(-1, 3), long.ravel() / 2 - near)
        edge = np.repeat(np.arange(len(found)), [len(some) for some in found])
        spot = corners[np.array([one for some in found for one in some], int)]
        way, start = along.reshape(-1, 3)[edge], first.reshape(-1, 3)[edge]
        share = np.einsum("ij,ij->i", spot - start, way) / np.maximum(np.einsum("ij,ij->i", way, way), 1e-9)
        on = np.linalg.norm(start + share[:, None] * way - spot, axis=1) < near
        order = np.flatnonzero(on)[np.argsort(np.abs(share[on] - .5))]
        edge, share, spot = edge[order], share[order], spot[order]
        _, pick = np.unique(edge // 3, return_index=True)
        chosen, side, share = edge[pick] // 3, edge[pick] % 3, share[pick][:, None]
        done.append(np.delete(tris, chosen, 0))
        tris, each = tris[chosen], np.arange(len(pick))
        middle = tris[each, side] * (1 - share) + tris[each, (side + 1) % 3] * share
        middle[:, :3] = spot[pick]
        halves = np.stack([tris, tris])
        halves[0, each, (side + 1) % 3] = halves[1, each, side] = middle
        tris = halves.reshape(-1, 3, rows.shape[1])
    return np.concatenate([*done, tris]).reshape(-1, rows.shape[1])


def off_lines(at, lines):
    """How far each of the points `at` is from the nearest of the (n,2,3) `lines`."""
    nearest = np.full(len(at), np.inf)
    for start, end in lines:
        way = end - start
        share = np.clip((at - start) @ way / max(way @ way, 1e-9), 0, 1)
        nearest = np.minimum(nearest, np.linalg.norm(at - start - share[:, None] * way, axis=1))
    return nearest


def broken(model, spots, amount=6.0, reach=26.0, longest=9.0, wide=46.0, seed=0, footing=None):
    """Warp a finished model round its broken faces, `spots` being points spread over them, into rough torn stone.

    Everything within `reach` moves together, so the parts stay joined and the skins' edges turn ragged with the break.
    The (n,2,3) edges `footing`, where the model meets the ground, may sink but not rise.
    """
    tree, worn, parts = cKDTree(spots), Model(), dict(model.joined())
    for skin, rows in parts.items():
        for far, size in ((3 * reach, 3 * longest), (reach, longest)):
            rows = split_near(rows, lambda at, far=far: tree.query(at)[0] < far, size)
        parts[skin] = rows
    corners = np.unique(np.concatenate(list(parts.values()))[:, :3].round(3), axis=0)
    corners = corners[tree.query(corners)[0] < 1.2 * reach]
    for skin, rows in parts.items():
        rows = met(rows, corners)
        at = rows[:, :3].round(3)
        share = np.clip(1 - tree.query(at)[0] / reach, 0, 1)[:, None]
        moved_to = at + amount * share ** .7 * np.stack([crags(at, wide, seed + 10 * axis) for axis in range(3)], 1)
        if footing is not None:
            low = off_lines(at, footing) < 2
            moved_to[low, 2] = np.minimum(moved_to[low, 2], at[low, 2])
        points, index = np.unique(moved_to.round(2), axis=0, return_inverse=True)
        turned = corner_normals(points, index.reshape(-1, 3), 38.0).reshape(-1, 3)
        normal = unit(rows[:, 3:6] + np.clip(2 * share, 0, 1) * (turned - rows[:, 3:6]))
        worn.rows[skin] = [np.column_stack([moved_to, normal, rows[:, 6:]])]
    return worn


def evened(model, longest):
    """`model` with long edges split, so its baked shading falls off from the corners instead of filling the faces."""
    model.rows = {skin: [split_near(np.concatenate(parts), lambda middles: np.ones(len(middles), bool), longest)] for skin, parts in model.rows.items()}
    return model


def loose_stone(spot, size, rng):
    """A loose stone about `size` across from its middle, sunk a third into the ground at `spot`: a chipped block with its corners off."""
    ways = np.array(np.meshgrid((-1, 0, 1), (-1, 0, 1), (-1, 0, 1))).reshape(3, -1).T
    ways = ways[np.abs(ways).sum(1) > 0] / np.linalg.norm(ways[np.abs(ways).sum(1) > 0], axis=1)[:, None]
    points = ways * rng.uniform(.72, 1.05, (len(ways), 1)) * size * rng.uniform(.6, 1.1, 3)
    hull = ConvexHull(points)
    corners = points[hull.simplices]
    flip = np.einsum("ij,ij->i", np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]), corners.mean(1)) < 0
    corners[flip] = corners[flip][:, ::-1]
    normal = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    normal = np.repeat(normal / np.linalg.norm(normal, axis=1)[:, None], 3, 0)
    flat = corners.reshape(-1, 3)
    return np.column_stack([flat + spot + (0, 0, .3 * size), normal, (flat[:, :2] + flat[:, 2:]) / 60 + rng.random(2)])
