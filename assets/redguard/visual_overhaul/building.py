"""House parts cut from the source's own faces: timbers that stand out of the plaster and roofs of real courses.

See: docs/commentary/assets_redguard_visual_overhaul.md#houses
"""
from dataclasses import dataclass, replace

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

from compose import Piece
from overhaul_build import source_image
from refine import Shell, crosses, unit
from remodel import Model
from setpiece import add_faces, dressed, molding, piece
from traced import quoined


#: The longest edge left on built walls and parts, for the baked shading to have points to lie on.
LONGEST = 56.0


def offsets(shell, out):
    """How far each point moves for every face around it to stand `out` units farther along its own normal."""
    normal, around = unit(crosses(shell.points, shell.faces)), [[] for _ in shell.points]
    for face, corners in enumerate(shell.faces):
        for corner in corners:
            around[corner].append(face)
    move = np.zeros_like(shell.points)
    for point, faces in enumerate(around):
        ways = np.unique(normal[faces].round(2), axis=0)
        move[point] = np.linalg.lstsq(ways, np.full(len(ways), out), rcond=.2)[0]
    size = np.linalg.norm(move, axis=1, keepdims=True)
    return move * np.minimum(1, 1.8 * abs(out) / np.maximum(size, 1e-9))


def raised(shell, out):
    """`shell` standing `out` units off its place, with sides back down along its open edges."""
    count, edges = len(shell.points), {tuple(edge) for edge in shell.open_edges()}
    owners = [(face, i) for face, corners in enumerate(np.sort([shell.faces, np.roll(shell.faces, -1, 1)], 0).transpose(1, 2, 0))
              for i in range(3) if tuple(corners[i]) in edges]
    top = shell.points + offsets(shell, out)
    if not owners:
        return Shell(np.concatenate([top, shell.points]), shell.faces, shell.uv, shell.page)
    face, i = np.array(owners).T
    a, b = shell.faces[face, i], shell.faces[face, (i + 1) % 3]
    first, second = shell.uv[face, i], shell.uv[face, (i + 1) % 3]
    near, far = inward(np.r_[a, b], first, second, shell.uv[face, (i + 2) % 3])
    faces = np.stack([np.stack([a, a + count, b], 1), np.stack([b, a + count, b + count], 1)], 1)
    uv = np.stack([np.stack([first + .2 * near, first + near, second + .2 * far], 1),
                   np.stack([second + .2 * far, first + near, second + far], 1)], 1)
    return Shell(np.concatenate([top, shell.points]), np.concatenate([shell.faces, faces.reshape(-1, 3)]),
                 np.concatenate([shell.uv, uv.reshape(-1, 3, 2)]), np.concatenate([shell.page, np.repeat(shell.page[face], 2)]))


def inward(points, first, second, third, reach=.03):
    """The short texture steps into a part from the two ends of its edges `first`-`second`, `third` being across.

    Edges that meet in one of the `points` share their step there, so a curved side can still be thinned.
    """
    along = unit(second - first)
    way = third - first
    way = unit(way - (way * along).sum(1, keepdims=True) * along)
    spots = np.column_stack([points, np.concatenate([first, second]).round(4)])
    _, index = np.unique(spots, axis=0, return_inverse=True)
    index = index.ravel()
    mean = np.stack([np.bincount(index, np.tile(way[:, axis], 2)) for axis in (0, 1)], 1)
    return np.split(reach * unit(mean)[index], 2)


@dataclass(frozen=True)
class Courses:
    """How a roof page is laid: the texture lines its courses and tile joints lie on, rise, tile arch, slab thickness."""

    rows: tuple
    joints: tuple = ()
    rise: float = 5.0
    arch: float = 0.0
    slab: float = 7.0

    @staticmethod
    def lines(spots, place):
        """Every repeat of the texture lines `spots` from below the coordinates `place` to above them."""
        shifts = np.arange(np.floor(place.min()) - 1, np.ceil(place.max()) + 2)
        return np.unique(np.add.outer(shifts, spots).ravel())


#: The rows and the tiles of the clay roof page 133_1.
CLAY_TILES = Courses((.039, .242, .445, .664, .875), (.05, .2, .345, .5, .655, .8, .95), 7.0, 5.0)


def loose(corners, page=""):
    """(n,3,5) corner rows of position and uv as a Shell with no shared points."""
    return Shell(corners[..., :3].reshape(-1, 3), np.arange(len(corners) * 3).reshape(-1, 3), corners[..., 3:],
                 np.full(len(corners), page))


def halves(ring, far):
    """The parts of the convex polygon `ring` on either side of a line, `far` being its corners' distances from it."""
    if far.min() > -1e-5 or far.max() < 1e-5:
        return [ring]
    after, beyond = np.roll(ring, -1, 0), np.roll(far, -1)
    out = []
    for sign in (1, -1):
        part = []
        for corner, following, here, there in zip(ring, after, far, beyond):
            if sign * here >= 0:
                part.append(corner)
            if here * there < 0:
                part.append(corner + (following - corner) * here / (here - there))
        out.append(np.array(part))
    return out


def sliced(rings, axis, values):
    """Convex polygons ((k,5) rows of position and uv) cut along the texture lines `values` of `axis`."""
    done = []
    for ring in rings:
        place = ring[:, 3 + axis]
        parts, rest = [], ring
        for value in values[(values > place.min()) & (values < place.max())]:
            cut = halves(rest, rest[:, 3 + axis] - value)
            if len(cut) == 2:
                rest = cut[0]
                parts.append(cut[1])
        done += [*parts, rest]
    return done


def fanned(rings):
    """(n,3,5) triangles of convex polygons, without slivers."""
    corners = np.array([ring[[0, i, i + 1]] for ring in rings for i in range(1, len(ring) - 1)])
    first, second = corners[:, 1, :3] - corners[:, 0, :3], corners[:, 2, :3] - corners[:, 0, :3]
    return corners[np.linalg.norm(np.cross(first, second), axis=1) > 1e-2]


def downhill(patch):
    """Whether the texture's rows run down the roof."""
    spots, uv = patch.points[patch.faces.ravel()], patch.uv.reshape(-1, 2)
    return np.linalg.lstsq(np.column_stack([uv, np.ones(len(uv))]), spots[:, 2], rcond=None)[0][1] < 0


def lifted(courses, share, across, row):
    """How far a point stands off the roof plane: up toward its course's lower edge, over the arch of its tile."""
    if not courses.joints:
        return 1.0 + courses.rise * share
    joints = courses.lines(courses.joints, across)
    tile = np.searchsorted(joints, across.mean(1)) - 1
    left, wide = joints[tile][:, None], np.diff(joints)[tile][:, None]
    tone = .5 + .5 * np.sin(row * 12.9898 + tile[:, None] * 78.233)
    arch = np.sin(np.pi * np.clip((across - left) / wide, 0, 1)) ** .8
    return 1.0 + courses.rise * share * (.85 + .3 * tone) + courses.arch * arch * (.55 + .45 * share)


def lay_patch(model, skin, patch, courses):
    """One flat run of roof: every triangle of every course lifted by where it lies in its course."""
    up = unit(crosses(patch.points, patch.faces).sum(0))
    cuts = courses.lines(courses.rows, patch.uv[..., 1])
    whole = np.dstack([patch.points[patch.faces], patch.uv])
    rings = sliced(whole, 1, cuts)
    if courses.joints:
        joints = courses.lines(courses.joints, whole[..., 3])
        rings = sliced(rings, 0, np.unique(np.linspace(joints[:-1], joints[1:], 4)))
    base = fanned(rings)
    row = np.searchsorted(cuts, base[..., 4].mean(1)) - 1
    share = np.clip((base[..., 4] - cuts[row][:, None]) / np.diff(cuts)[row][:, None], 0, 1)
    share = share if downhill(patch) else 1 - share
    top = base.copy()
    top[..., :3] += lifted(courses, share, base[..., 3], row[:, None])[..., None] * up
    model.add(skin, joined_by(top, row).rows(50))
    close(model, skin, base, top, share, row, courses.slab * up)
    under = whole[:, ::-1].copy()
    under[..., :3] -= courses.slab * up
    model.add(skin, loose(under).rows(20), .55)


def joined_by(corners, row, page=""):
    """Corner rows as a Shell welded within each course only, so the step between two courses stays a hard edge."""
    shell = loose(corners, page)
    close_by = cKDTree(np.column_stack([shell.points, 10.0 * np.repeat(row, 3)])).query_pairs(.03, output_type="ndarray")
    count = len(shell.points)
    _, index = connected_components(coo_matrix((np.ones(len(close_by)), close_by.T), (count, count)), directed=False)
    first = np.unique(index, return_index=True)[1]
    faces = index.reshape(-1, 3)
    whole = (faces != np.roll(faces, 1, 1)).all(1)
    return Shell(shell.points[first], faces[whole], shell.uv[whole], shell.page[whole])


def close(model, skin, base, top, share, row, slab):
    """The faces that close a roof: each course's front, and the edges of the run down to `slab` below."""
    keys = np.unique(base[..., :3].reshape(-1, 3).round(2), axis=0, return_inverse=True)[1].reshape(-1, 3)
    met, quads = {}, []
    for face in range(len(base)):
        for i in range(3):
            a, b = keys[face, i], keys[face, (i + 1) % 3]
            met.setdefault((min(a, b), max(a, b)), []).append((face, i))
    for owners in met.values():
        rim = len(owners) == 1
        if not rim and len({row[face] for face, _ in owners}) == 1:
            continue
        face, i = max(owners, key=lambda own: share[own[0], own[1]] + share[own[0], (own[1] + 1) % 3])
        ends = [i, (i + 1) % 3]
        low = base[face, ends].copy()
        low[:, :3] -= slab * rim
        low[:, 4] += .02
        high = top[face, ends]
        quads += [[high[0], low[0], high[1]], [high[1], low[0], low[1]]]
    model.add(skin, loose(np.array(quads)).rows(20), .8)


@dataclass(frozen=True)
class Fitting:
    """What a page shows that is built: how deep it all sits in the wall, its solid parts, their joints, its openings.

    `parts` are (pieces in source texels, height off the wall[, height they stand on]) and `holes` (pieces, depth);
    a later hole may lie in the back of an earlier one. With no depth the page stays the wall.
    """

    depth: float = 0.0
    parts: tuple = ()
    gap: float = 0.0
    holes: tuple = ()

    @property
    def is_wall(self):
        """Whether the page's own faces can stay as the source has them."""
        return not self.depth and not self.holes


def shallower(fittings, share):
    """The `fittings` of a page table with every part standing only `share` as high, for small models."""
    return {page: replace(one, parts=tuple((part[0], *(share * high for high in part[1:])) for part in one.parts)) for page, one in fittings.items()}


def cut_to(corners, piece, size, shift, gap):
    """The triangles of `corners` inside a traced `piece` of a page of `size` texels, repeated `shift` pages along.

    Half the `gap` comes off each side but those on the page's edge, where the next wall carries the piece on.
    """
    piece = on_page(piece, size)
    left, top, right, bottom = piece.box()
    low, high = np.array([left, top]) / size + shift, np.array([right, bottom]) / size + shift
    near = (corners[..., 3:].max(1) > low + 1e-4).all(1) & (corners[..., 3:].min(1) < high - 1e-4).all(1)
    rings = list(corners[near])
    for a, b, c in piece.sides():
        at_edge = 0 in (a, b) and min(abs(abs(c) - end) for end in (0, size[0 if a else 1])) < .01
        inset = 0 if at_edge else gap / 2
        rings = [part for ring in rings for part in inside(ring, ((ring[:, 3:] - shift) * size) @ (a, b) + c - inset)]
    return fanned(rings) if rings else np.empty((0, 3, 5))


def on_page(piece, size):
    """`piece`, a full-width or full-height one ending at the page's edges, where its own next repeat takes over."""
    left, top, right, bottom = piece.box()
    wide, tall = right - left >= size[0], bottom - top >= size[1]
    if not (wide or tall):
        return piece
    return Piece(0 if wide else left, 0 if tall else top, size[0] if wide else right, size[1] if tall else bottom)


def once(pieces, size):
    """`pieces` without those that another one already is, a whole page along."""
    kept = {}
    for piece in pieces:
        left, top, right, bottom = piece.box()
        kept.setdefault((round(left % size[0], 1), round(top % size[1], 1), round(right - left, 1), round(bottom - top, 1)), piece)
    return kept.values()


def inside(ring, far):
    """[the part of the convex polygon `ring` where `far`, its corners' distances from a line, is positive]."""
    return [halves(ring, far)[0]] if far.max() > 1e-3 else []


def one_door(shell):
    """`shell` with its left door leaf (16_6) drawn by the right one's page, turned over."""
    left, uv = shell.page == "16_6", shell.uv.copy()
    uv[left, :, 0] *= -1
    return replace(shell, uv=uv, page=np.where(left, "16_7", shell.page))


def fit(model, shell, page, fitting):
    """Build what `page` shows: its doors, windows, stones or tiles, every traced part a solid that turns with the wall."""
    size, part = np.array(source_image(page).size), shell.on(page)
    if fitting.depth:
        back = raised(part, -fitting.depth)
        add_faces(model, back, 30, 0)
        part = Shell(back.points, back.faces[:len(part.faces)], part.uv, part.page)
    floor, shifts = np.dstack([part.points[part.faces], part.uv]), repeats(part)
    if fitting.holes:
        add_faces(model, opened(model, floor, fitting.holes, size, shifts, page), 30, .07)
    for pieces, height, *base in fitting.parts:
        corners = np.concatenate([cut_to(floor, piece, size, shift, fitting.gap) for piece in once(pieces, size) for shift in shifts])
        if len(corners):
            solid = welded(corners, page)
            if base:
                solid = Shell(solid.points + offsets(solid, 1.0) * base[0], solid.faces, solid.uv, solid.page)
            add_faces(model, raised(solid, height - sum(base)).split(LONGEST), 40, .04)


def welded(corners, page):
    """Corner rows as one Shell with shared points."""
    return joined_by(corners, np.zeros(len(corners), int), page)


def opened(model, floor, holes, size, shifts, page):
    """The wall `floor` with its `holes` cut and their backs set in; the sides of the holes go into `model`."""
    wall, whole = {0.0: list(floor)}, welded(floor, page)
    border = whole.points[whole.open_edges()]
    for piece, depth, shift in ((piece, depth, shift) for pieces, depth in holes for piece in pieces for shift in shifts):
        for at in [level for level in wall if level != depth]:
            halved = [parted(ring, piece, size, shift) for ring in wall[at]]
            wall[at] = [part for outside, _ in halved for part in outside]
            taken = [ring for _, ring in halved if ring is not None]
            hole = welded(fanned(taken), page) if taken else None
            if hole is None or not len(hole.faces):
                continue
            back, count = raised(hole, at - depth), len(hole.faces)
            sides = back.pick(outlining(back, count, piece, size, shift) | ending(back, count, border))
            if len(sides.faces):
                add_faces(model, sides, 30, .04)
            wall.setdefault(depth, []).extend(np.dstack([back.points[back.faces[:count]], back.uv[:count]]))
    return welded(fanned([ring for rings in wall.values() for ring in rings]), page).split(LONGEST)


def outlining(back, count, piece, size, shift):
    """Which faces of `back` after the first `count` stand on the outline of `piece`.

    Others stand where the source's triangles meet halfway along each other's edges, which is no edge of the hole.
    """
    near, far = back.uv[count::2], back.uv[count + 1::2]
    ends = np.stack([1.25 * near[:, 0] - .25 * near[:, 1], 1.25 * far[:, 0] - .25 * far[:, 2]], 1)
    ends = (ends - shift) * size
    on = np.zeros(len(ends), bool)
    for a, b, c in piece.sides():
        on |= (np.abs(ends @ (a, b) + c) < .05).all(1)
    return np.r_[np.zeros(count, bool), np.repeat(on, 2)]


def ending(back, count, border, near=.05):
    """Which faces of `back` after the first `count` close a hole that runs off the page's faces, over one of the `border` edges."""
    corners, way = back.points[back.faces[count:]], border[:, 1] - border[:, 0]
    off = corners[:, :, None] - border[None, None, :, 0]
    share = np.clip(np.einsum("ncbk,bk->ncb", off, way) / np.maximum((way ** 2).sum(1), 1e-9), 0, 1)
    on = (np.linalg.norm(off - share[..., None] * way, axis=3) < near).sum(1).max(1, initial=0) > 1
    return np.r_[np.zeros(count, bool), np.repeat(on[::2] | on[1::2], 2)]


def parted(ring, piece, size, shift):
    """([parts of the polygon `ring` outside `piece`], its part inside or None)."""
    outside, inner = [], ring
    for a, b, c in piece.sides():
        far = ((inner[:, 3:] - shift) * size) @ (a, b) + c
        if far.max() <= 1e-3:
            return [ring], None
        cut = halves(inner, far)
        inner, outside = cut[0], outside + cut[1:]
    return outside, inner


def repeats(shell):
    """The whole-page shifts (n,2) at which a page's pieces can show on `shell`."""
    low, high = np.floor(shell.uv.min((0, 1))) - 1, np.ceil(shell.uv.max((0, 1))) + 1
    return np.indices((high - low).astype(int)).reshape(2, -1).T + low


def on_walls(shell, timbers):
    """Which faces of the `timbers` pages belong to a part that touches other pages: free posts stay as they are."""
    wood = np.isin(shell.page, timbers)
    marked = Shell(shell.points, shell.faces, shell.uv, np.arange(len(shell.faces)))
    for part in marked.pieces():
        if wood[part.page].all():
            wood[part.page] = False
    return wood


def settled(shell, near=.03):
    """`shell` with texture corners that nearly agree at a shared point made equal, so parts cut there still meet."""
    page = np.unique(shell.page, return_inverse=True)[1].repeat(3)
    spots = np.column_stack([1e3 * shell.faces.ravel(), 1e3 * page, shell.uv.reshape(-1, 2)])
    pairs, count = cKDTree(spots).query_pairs(near, output_type="ndarray"), len(spots)
    _, index = connected_components(coo_matrix((np.ones(len(pairs)), pairs.T), (count, count)), directed=False)
    mean = np.stack([np.bincount(index, spots[:, i]) for i in (2, 3)], 1) / np.bincount(index)[:, None]
    return Shell(shell.points, shell.faces, mean[index].reshape(-1, 3, 2), shell.page)


def sloped(shell, page, edge, least=120.0):
    """`shell` with each slope of the roof `page` drawn by one map, its largest face's; faces of no slope get the page `edge`.

    For roofs whose source triangles are each mapped a little apart, which would be laid as tiles in pieces.
    """
    chosen, uv, pages = np.flatnonzero(shell.page == page), shell.uv.copy(), shell.page.astype("<U24")
    cross = crosses(shell.points, shell.faces[chosen])
    area, spots = np.linalg.norm(cross, axis=1), shell.points[shell.faces[chosen]]
    normal, left = cross / np.maximum(area, 1e-9)[:, None], np.ones(len(chosen), bool)
    pages[chosen] = edge
    for first in np.argsort(-area):
        flat = left & (normal @ normal[first] > .997) & (np.abs((spots - spots[first, 0]) @ normal[first]).max(1) < 9)
        if not left[first] or normal[first, 2] < .3 or np.ptp(spots[flat].reshape(-1, 3), axis=0).max() < least:
            continue
        way = np.linalg.pinv(np.array([spots[first, 1] - spots[first, 0], spots[first, 2] - spots[first, 0]]))
        across = way @ (shell.uv[chosen[first], 1:] - shell.uv[chosen[first], 0])
        uv[chosen[flat]] = shell.uv[chosen[first], 0] + (spots[flat] - spots[first, 0]) @ across
        pages[chosen[flat]], left = page, left & ~flat
    return Shell(shell.points, shell.faces, uv, pages)


def house(shell, skins, timbers=(), roofs=None, fittings=None, frames=(), out=4.0, stones=None, **how):
    """A `piece` whose `timbers` pages stand `out` units off the wall, its `roofs` laid and its `fittings` set in.

    `roofs` is {page: Courses}, `fittings` {page: Fitting} and `frames` the moldings (skin, first pages, second pages,
    shape) round them. `stones` are the layouts of the pages whose stones go on round an edge.
    """
    whole = settled(shell)
    shell = quoined(whole, stones, how.get("crease", 40)) if stones else whole
    roofs = {page: courses for page, courses in (roofs or {}).items() if page in shell.page}
    fittings = {page: fitting for page, fitting in (fittings or {}).items() if page in shell.page}
    wood = on_walls(shell, timbers)
    built = [*roofs, *(page for page, fitting in fittings.items() if not fitting.is_wall)]
    rest = shell.pick(~(wood | np.isin(shell.page, built)))
    model = piece(rest, skins, hold=tuple(fittings), **how) if len(rest.faces) else Model()
    if wood.any():
        frame = raised(shell.pick(wood), out)
        add_faces(model, dressed(frame, skins, dict.fromkeys(np.unique(frame.page), 0.0), 34.0, 0.0, .15))
    for page, courses in roofs.items():
        for patch in shell.on(page).uv_patches():
            lay_patch(model, page, patch, courses)
    for page, fitting in fittings.items():
        fit(model, shell, page, fitting)
    for skin, first, second, shape in frames:
        molding(model, skin, whole, first, second, shape)
    return model
