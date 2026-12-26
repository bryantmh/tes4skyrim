"""Refine a source mesh in place: split, round and soften its own triangles, and find where its textures paint things.

The source's vertices, page borders and UVs are the base of everything here, so a remodel keeps the original outline.
See: docs/commentary/assets_redguard_visual_overhaul.md
"""
from collections import defaultdict
from dataclasses import dataclass
from pathlib import PureWindowsPath

import numpy as np

from asset_convert.nif.render_shapes import carried_uv
from asset_convert.nif.sse_nif import read_nif
from tools.nif.nif_render import collect_shapes

WELD = .4


def unit(vectors):
    """`vectors` scaled to length one along the last axis; zero stays zero."""
    return vectors / np.maximum(np.linalg.norm(vectors, axis=-1, keepdims=True), 1e-9)


def crosses(points, faces):
    """Each face's edge cross product: its normal times twice its area."""
    return np.cross(points[faces[:, 1]] - points[faces[:, 0]], points[faces[:, 2]] - points[faces[:, 0]])


def corner_normals(points, faces, crease):
    """(m,3,3) normals averaged at each corner over the faces that turn less than `crease` degrees from its own."""
    cross = crosses(points, faces)
    flat = unit(cross)
    order = np.argsort(faces.ravel(), kind="stable")
    owner, spot = order // 3, faces.ravel()[order]
    starts = np.flatnonzero(np.r_[True, spot[1:] != spot[:-1]])
    out, limit = np.empty((len(faces) * 3, 3)), np.cos(np.radians(crease)) - 1e-6
    for low, high in zip(starts, np.r_[starts[1:], len(spot)]):
        around = owner[low:high]
        out[order[low:high]] = ((flat[around] @ flat[around].T) > limit) @ cross[around]
    out = unit(out).reshape(-1, 3, 3)
    empty = np.linalg.norm(out, axis=2) < .5
    out[empty] = np.repeat(flat[:, None], 3, 1)[empty]
    return out


def project(spots, corners, normals):
    """Each spot dropped onto the tangent plane at each of its triangle's three corners: (n,3,3)."""
    gap = np.einsum("nkj,nkj->nk", spots[:, None] - corners, normals)
    return spots[:, None] - gap[..., None] * normals


@dataclass
class Shell:
    """Welded points, faces, a UV per face corner and a texture page per face."""

    points: np.ndarray
    faces: np.ndarray
    uv: np.ndarray
    page: np.ndarray

    def pick(self, faces):
        """The shell of the chosen `faces` (mask or indices)."""
        used, index = np.unique(self.faces[faces], return_inverse=True)
        return Shell(self.points[used], index.reshape(-1, 3), self.uv[faces], self.page[faces])

    def on(self, *pages):
        """The shell of the faces drawn with `pages`."""
        return self.pick(np.isin(self.page, pages))

    def pieces(self):
        """The connected parts, each its own shell."""
        root = np.arange(len(self.points))
        while True:
            after = root.copy()
            np.minimum.at(after, self.faces.ravel(), np.repeat(root[self.faces].min(1), 3))
            after = after[after]
            if (after == root).all():
                break
            root = after
        own = root[self.faces[:, 0]]
        return [self.pick(own == label) for label in np.unique(own)]

    def split(self, longest):
        """Halve edges longer than `longest` until none is left; shared edges split alike, so no cracks open."""
        shell = self
        while True:
            after = halve(shell, longest)
            if len(after.faces) == len(shell.faces):
                return shell
            shell = after

    def rounded(self, crease=40.0, pull=.75, longest=20.0, bulge=None, hold=()):
        """Split, bulging flat facets into the curve their neighbors suggest; edges sharper than `crease` stay.

        `bulge` caps how far a point leaves its facet, as a share of the facet's width across its longest edge.
        The faces of the pages in `hold` keep their places.
        """
        normals, count = corner_normals(self.points, self.faces, crease), len(self.faces)
        marks = np.dstack([self.uv, np.tile(np.eye(3), (count, 1, 1)),
                           np.repeat(np.arange(count), 3).reshape(-1, 3, 1)])
        fine = Shell(self.points, self.faces, marks, self.page).split(longest)
        weight, face = fine.uv[:, :, 2:5].reshape(-1, 3), fine.uv[:, 0, 5].astype(int).repeat(3)
        spots = project(fine.points[fine.faces.ravel()], self.points[self.faces[face]], normals[face])
        away = np.einsum("nk,nkj->nj", weight, spots) - fine.points[fine.faces.ravel()]
        if bulge is not None:
            sides = np.linalg.norm(self.points[self.faces] - self.points[np.roll(self.faces, 1, 1)], axis=2)
            most = bulge * (np.linalg.norm(crosses(self.points, self.faces), axis=1) / sides.max(1))[face]
            away *= np.minimum(1, most / np.maximum(np.linalg.norm(away, axis=1), 1e-9))[:, None]
        moved = fine.averaged(away)
        moved[fine.faces[np.isin(fine.page, hold)]] = 0
        return Shell(fine.points + pull * moved, fine.faces, fine.uv[:, :, :2], fine.page)

    def averaged(self, values):
        """Per-corner `values` (3m, k) averaged at each point."""
        total, count = np.zeros((len(self.points), values.shape[1])), np.zeros(len(self.points))
        np.add.at(total, self.faces.ravel(), values)
        np.add.at(count, self.faces.ravel(), 1)
        return total / np.maximum(count, 1)[:, None]

    def softened(self, rounds=2, amount=.5, crease=30.0):
        """Relax the points on edges sharper than `crease`, wearing corners round; open edges stay to meet neighbors."""
        edge, points = np.setdiff1d(self.sharp(crease), self.open_edges()), self.points.copy()
        links = np.unique(np.sort(self.faces[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2)), axis=0)
        links = np.concatenate([links, links[:, ::-1]])
        for _ in range(rounds):
            total, count = np.zeros_like(points), np.zeros(len(points))
            np.add.at(total, links[:, 0], points[links[:, 1]])
            np.add.at(count, links[:, 0], 1)
            points[edge] += amount * (total[edge] / count[edge][:, None] - points[edge])
        return Shell(points, self.faces, self.uv, self.page).painted_as(self)

    def edge_faces(self):
        """{(low point, high point): faces using that edge}; faces without area are left out."""
        met = defaultdict(list)
        for face in np.flatnonzero(np.linalg.norm(crosses(self.points, self.faces), axis=1) > 1e-3):
            for a, b in zip(self.faces[face], np.roll(self.faces[face], -1)):
                met[min(a, b), max(a, b)].append(face)
        return met

    def open_edges(self):
        """The edges (n,2) without exactly two faces: where the mesh ends, often against another model."""
        return np.array([edge for edge, sides in self.edge_faces().items() if len(sides) != 2], int).reshape(-1, 2)

    def sharp(self, crease):
        """The edges (n,2) whose two faces turn more than `crease` degrees, and the open edges."""
        normal, limit = unit(crosses(self.points, self.faces)), np.cos(np.radians(crease))
        found = [edge for edge, sides in self.edge_faces().items()
                 if len(sides) != 2 or normal[sides[0]] @ normal[sides[1]] < limit]
        return np.array(found, int).reshape(-1, 2)

    def border(self, first, second):
        """World polylines along the edges where a page in `first` meets one in `second`."""
        links = []
        for edge, sides in self.edge_faces().items():
            pages = [self.page[side] for side in sides]
            if len(sides) == 2 and any(p in first and q in second for p, q in (pages, pages[::-1])):
                links.append(edge)
        return [self.points[line] for line in chains(links)]

    def contour(self, page, value):
        """World polylines on `page` where `value`, a function of (n,2) uv, crosses zero."""
        part = self.on(page)
        amount = value(part.uv.reshape(-1, 2)).reshape(-1, 3)
        spots, places, links = {}, [], []
        for face, high in zip(part.faces, amount):
            ends = []
            for i, j in ((0, 1), (1, 2), (2, 0)):
                if (high[i] < 0) != (high[j] < 0):
                    key = min(face[i], face[j]), max(face[i], face[j])
                    if key not in spots:
                        spots[key] = len(places)
                        share = high[i] / (high[i] - high[j])
                        places.append(part.points[face[i]] * (1 - share) + part.points[face[j]] * share)
                    ends.append(spots[key])
            if len(ends) == 2 and ends[0] != ends[1]:
                links.append(ends)
        return [np.array(places)[line] for line in chains(links)]

    def displaced(self, height):
        """Push every point along its normal by `height`, a value per face corner, averaged over the corners there."""
        way = self.averaged(corner_normals(self.points, self.faces, 180.0).reshape(-1, 3))
        moved = self.points + way * self.averaged(np.asarray(height).reshape(-1, 1))
        return Shell(moved, self.faces, self.uv, self.page).painted_as(self)

    def painted_as(self, before):
        """`self`, its points moved from those of `before`, with the texture lying as it lay.

        See: docs/commentary/assets_redguard_visual_overhaul.md#worn-texture
        """
        return Shell(self.points, self.faces, carried_uv(before.points, self.points, self.faces, before.uv), self.page)

    def rows(self, crease=40.0):
        """(3m, 8) corner rows of position, normal and uv, shaded smooth across edges under `crease`."""
        return np.dstack([self.points[self.faces], corner_normals(self.points, self.faces, crease),
                          self.uv]).reshape(-1, 8)

    def locate(self, page, spots, lift=0.0):
        """Every place `page` draws the texture polyline `spots` ((n,2) uv), as (n,3) world lines.

        The texture repeats, so one stroke can land many times; strokes reaching past the faces are dropped.
        """
        spots, lines = np.asarray(spots, float), []
        for patch in self.on(page).uv_patches():
            low = np.floor(patch.uv.min((0, 1)) - spots.max(0)).astype(int)
            high = np.ceil(patch.uv.max((0, 1)) - spots.min(0)).astype(int) + 1
            for shift in np.indices(high - low).reshape(2, -1).T + low:
                line = patch.lift_uv(spots + shift, lift)
                if line is not None:
                    lines.append(line)
        return lines

    def uv_patches(self):
        """The parts whose neighbors also agree on the UVs of the edge they share."""
        keys = np.column_stack([self.points[self.faces.ravel()], self.uv.reshape(-1, 2)]).round(2)
        unique, index = np.unique(keys, axis=0, return_inverse=True)
        numbered = Shell(unique[:, :3], index.reshape(-1, 3), self.uv, np.arange(len(self.faces)))
        return [self.pick(piece.page) for piece in numbered.pieces()]

    def lift_uv(self, spots, lift):
        """World points of the uv `spots` on this shell, raised by `lift`; None when one falls off it."""
        a, b, c = self.uv.transpose(1, 0, 2)
        area = flat_cross(b - a, c - a)
        solid = np.abs(area) > 1e-9
        a, b, c, faces, spots = a[solid], b[solid], c[solid], self.faces[solid], spots[:, None]
        first, second = flat_cross(b - spots, c - spots) / area[solid], flat_cross(c - spots, a - spots) / area[solid]
        weight = np.dstack([first, second, 1 - first - second])
        best, rows = weight.min(2).argmax(1), np.arange(len(spots))
        if (weight[rows, best].min(1) < -.02).any():
            return None
        way = unit(crosses(self.points, faces[best]))
        return np.einsum("nk,nkj->nj", weight[rows, best], self.points[faces[best]]) + way * lift


def flat_cross(a, b):
    """The z of the cross product of two sets of 2-D vectors."""
    return a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]


def halve(shell, longest, near=None):
    """Split every edge longer than `longest` once, at its middle.

    `near` limits it to the edges it marks: (m,3) for the edges 0-1, 1-2 and 2-0 of the (m,3,2) corner uvs it gets.
    """
    faces, points = shell.faces, shell.points
    pairs, index = np.unique(np.sort(faces[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2)), axis=0, return_inverse=True)
    index = index.reshape(-1, 3)
    long = np.linalg.norm(points[pairs[:, 0]] - points[pairs[:, 1]], axis=1) > longest
    if near is not None:
        long &= np.bincount(index.ravel(), near(shell.uv).ravel(), len(pairs)) > 0
    middle = np.where(long, len(points) + np.cumsum(long) - 1, -1)
    ids = np.column_stack([faces, middle[index]])
    uv = np.concatenate([shell.uv, (shell.uv + np.roll(shell.uv, -1, 1)) / 2], 1)
    out = []
    for pattern in np.unique(long[index], axis=0):
        chosen = np.flatnonzero((long[index] == pattern).all(1))
        out += [(ids[chosen][:, tri], uv[chosen][:, tri], shell.page[chosen]) for tri in split_pattern(pattern)]
    return Shell(np.concatenate([points, points[pairs[long]].mean(1)]), *(np.concatenate(part) for part in zip(*out)))


def split_pattern(cut):
    """Triangles over corners 0-2 and edge middles 3-5 (3 lies on edge 0-1) for the edges marked in `cut`."""
    ring = [spot for i in range(3) for spot in ((i, i + 3) if cut[i] else (i,))]
    if len(ring) == 6:
        return [[0, 3, 5], [3, 1, 4], [5, 4, 2], [3, 4, 5]]
    if len(ring) == 5:
        lone = next(k for k in range(5) if ring[k - 1] > 2 and ring[(k + 1) % 5] > 2)
        a, b, c, d, e = ring[lone:] + ring[:lone]
        return [[e, a, b], [e, b, c], [e, c, d]]
    turn = next((k for k, spot in enumerate(ring) if spot > 2), 0)
    ring = ring[turn:] + ring[:turn]
    return [[ring[0], ring[k], ring[k + 1]] for k in range(1, len(ring) - 1)]


def chains(links):
    """Join edges into the longest runs of point indices, stopping where more than two edges meet."""
    after = defaultdict(set)
    for a, b in links:
        after[a].add(b)
        after[b].add(a)
    left, lines = {frozenset(link) for link in links}, []
    for start in [p for p in after if len(after[p]) != 2] + list(after):
        for ahead in sorted(after[start]):
            if frozenset((start, ahead)) in left:
                lines.append(follow(start, ahead, after, left))
    return lines


def follow(start, ahead, after, left):
    """Walk one run of edges from `start` through `ahead`, taking them out of `left`."""
    line = [start, ahead]
    left.discard(frozenset(line))
    while len(after[line[-1]]) == 2:
        onward = frozenset((line[-1], next(p for p in after[line[-1]] if p != line[-2])))
        if onward not in left:
            break
        left.discard(onward)
        line.append(next(iter(onward - {line[-1]})))
    return line


def read_shell(raw):
    """The render mesh of NIF bytes as one welded Shell; pages are texture file stems."""
    points, uvs, pages = [], [], []
    for spots, faces, uv, texture, *_ in collect_shapes(read_nif(raw)):
        points.append(np.asarray(spots, float)[faces])
        uvs.append(np.asarray(uv, float)[faces])
        pages += [PureWindowsPath(texture).stem.lower()] * len(faces)
    soup = np.concatenate(points).reshape(-1, 3)
    _, index = np.unique(np.round(soup / WELD).astype(int), axis=0, return_inverse=True)
    place = np.stack([np.bincount(index, soup[:, i]) for i in range(3)], 1) / np.bincount(index)[:, None]
    return Shell(place, index.reshape(-1, 3), np.concatenate(uvs), np.array(pages))


def spar_ends(piece):
    """((first end, second end), (their radii)) of a prism-shaped piece, from the corners at its two ends."""
    middle = piece.points.mean(0)
    way = np.linalg.svd(piece.points - middle)[2][0]
    place, ends, radii = (piece.points - middle) @ way, [], []
    for side in (place < 0, place >= 0):
        spots = piece.points[side]
        ends.append(spots.mean(0))
        flat = spots - ends[-1] - ((spots - ends[-1]) @ way)[:, None] * way
        radii.append(np.linalg.norm(flat, axis=1).mean())
    return np.array(ends), radii
