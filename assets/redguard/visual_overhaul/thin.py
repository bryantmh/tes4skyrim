"""Triangles a remodel does not need, taken out: points go where shape, normals, texture and shading hardly change.

See: docs/commentary/assets_redguard_visual_overhaul.md#polygon-count
"""
import numpy as np
from scipy.sparse import coo_matrix

#: What counts as one whole error: units off the surface, change of normal, of texture coordinate and of tint.
LIMITS, WIDTHS = np.array((.45, .22, .012, .06)), (3, 3, 2, 3)
#: The least cosine between a triangle's old and new way for a point to go.
LEAST_TURN = .5
#: How far, in units, a held open border may move.
HELD = .1


class Net:
    """The triangles of a whole model: `spot` numbers their corners' places, `wedge` their places with all they carry."""

    def __init__(self, rows, skin, limits, held=False):
        """Number the corners of the (3n, 11) `rows`, drawn with the numbered `skin`; `limits` is one error per column, `held` keeps open borders."""
        self.limits, self.held = limits, held
        self.rows, self.skin = rows, skin
        self.spot = self.numbered(rows[:, :3].round(2))
        self.wedge = self.numbered(np.column_stack([rows.round(3), np.repeat(skin, 3)]))
        self.count = self.spot.max() + 1
        self.place = rows[np.unique(self.wedge, return_index=True)[1]] / limits
        self.spot = self.whole(self.spot)
        self.at = np.zeros(self.count, int)
        self.at[self.spot.ravel()] = self.wedge.ravel()
        self.form, self.line, self.rest = self.quadrics()
        self.weight = np.bincount(self.wedge.ravel(), minlength=len(self.place)).astype(float)

    @staticmethod
    def numbered(values):
        """(n,3) numbers of the distinct rows of `values`."""
        return np.unique(values, axis=0, return_inverse=True)[1].reshape(-1, 3)

    def whole(self, spot):
        """`spot` without the triangles that have no area, dropped from every array."""
        a, b, c = spot.T
        keep = (a != b) & (b != c) & (a != c)
        self.wedge, self.skin = self.wedge[keep], self.skin[keep]
        return spot[keep]

    def quadrics(self):
        """Per wedge the summed squared distance (matrix, vector, constant) from its triangles and the seams it is on."""
        a, b, c = (self.place[self.wedge[:, i]] for i in range(3))
        first = b - a
        first /= np.maximum(np.linalg.norm(first, axis=1, keepdims=True), 1e-9)
        second = c - a - ((c - a) * first).sum(1, keepdims=True) * first
        second /= np.maximum(np.linalg.norm(second, axis=1, keepdims=True), 1e-9)
        sides = self.wedge[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2)
        lone = self.unpaired(sides)
        start = self.place[sides[lone, 0]]
        way = self.place[sides[lone, 1]] - start
        way /= np.maximum(np.linalg.norm(way, axis=1, keepdims=True), 1e-9)
        owners = [self.wedge[:, 0], self.wedge[:, 1], self.wedge[:, 2], sides[lone, 0], sides[lone, 1]]
        flat, seam = (a, first, second), (start, way, np.zeros_like(way))
        edge = np.ones(len(lone))
        if self.held:
            spots = self.spot[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2)
            edge[self.unpaired(spots)] = (self.limits[0] / HELD) ** 2
        edge = edge[lone]
        size = self.place.shape
        out = np.zeros((size[0], size[1], size[1])), np.zeros(size), np.zeros(size[0])
        for owner, (base, one, two), share in zip(owners, (flat, flat, flat, seam, seam), (*np.ones((3, 1)), edge, edge)):
            for low in range(0, len(owner), 20000):
                part = slice(low, low + 20000)
                form = np.eye(size[1]) - one[part, :, None] * one[part, None] - two[part, :, None] * two[part, None]
                form *= share[part if len(share) > 1 else slice(None), None, None]
                line = np.einsum("nij,nj->ni", form, base[part])
                np.add.at(out[0], owner[part], form)
                np.add.at(out[1], owner[part], line)
                np.add.at(out[2], owner[part], (line * base[part]).sum(1))
        return out

    @staticmethod
    def unpaired(sides):
        """Which of the triangle `sides` have no triangle on the other side that carries the same."""
        _, index, count = np.unique(np.sort(sides, axis=1), axis=0, return_inverse=True, return_counts=True)
        return count[index.ravel()] != 2

    def moves(self):
        """Every way a place can move onto its neighbor: (from, to), and per wedge taken along (move, from, to)."""
        turns = [(0, 1), (1, 2), (2, 0), (1, 0), (2, 1), (0, 2)]
        spots = np.concatenate([self.spot[:, pair] for pair in turns])
        wedges = np.concatenate([self.wedge[:, pair] for pair in turns])
        move, index = np.unique(spots, axis=0, return_inverse=True)
        return move, np.unique(np.column_stack([index.ravel(), wedges]), axis=0)

    def costs(self, move, taken):
        """The error of each of the moves, infinite where a wedge would have nowhere, or two places, to go."""
        carried = np.bincount(np.unique(np.column_stack([self.spot.ravel(), self.wedge.ravel()]), axis=0)[:, 0],
                              minlength=self.count)
        which, old, new = taken.T
        to = self.place[new]
        error = np.einsum("ni,ni->n", np.einsum("nij,nj->ni", self.form[old], to) - 2 * self.line[old], to) + self.rest[old]
        cost = np.zeros(len(move))
        np.maximum.at(cost, which, np.maximum(error, 0) / np.sqrt(self.weight[old]))
        cost[np.bincount(which, minlength=len(move)) != carried[move[:, 0]]] = np.inf
        return cost

    def pinched(self, move):
        """Which moves would fold the surface: the two places share neighbors beyond those of their common triangles."""
        ends = np.concatenate([self.spot[:, pair] for pair in ([0, 1], [1, 2], [2, 0])])
        across = np.concatenate([self.spot[:, i] for i in (2, 0, 1)])
        size = self.count
        near = coo_matrix((np.ones(len(ends)), ends.T), (size, size)).tocsr()
        near = ((near + near.T) > 0).astype(int)
        shared = np.asarray((near[move[:, 0]].multiply(near[move[:, 1]])).sum(1)).ravel()
        key = np.unique(np.column_stack([np.sort(ends, axis=1), across]), axis=0)
        met = coo_matrix((np.ones(len(key)), key[:, :2].T), (size, size)).tocsr()
        low, high = np.sort(move, axis=1).T
        return shared != np.asarray(met[low, high]).ravel()

    def around(self, move):
        """(move, triangle, corner) for each triangle at the place each move leaves."""
        order = np.argsort(self.spot.ravel(), kind="stable")
        starts = np.searchsorted(self.spot.ravel()[order], np.arange(self.count + 1))
        low, count = starts[move[:, 0]], np.diff(starts)[move[:, 0]]
        which = np.repeat(np.arange(len(move)), count)
        corner = order[np.arange(len(which)) - np.repeat(np.cumsum(count) - count, count) + np.repeat(low, count)]
        return which, corner // 3, corner % 3

    def flipped(self, move, which, face, corner):
        """Which moves turn a triangle too far or leave a sliver."""
        spots = self.place[self.at, :3] * self.limits[:3]
        old = spots[self.spot[face]]
        new = old.copy()
        new[np.arange(len(face)), corner] = spots[move[which, 1]]
        stays = ~(self.spot[face] == move[which, 1][:, None]).any(1)
        before, after = (np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]) for t in (old, new))
        size = np.linalg.norm(before, axis=1) * np.linalg.norm(after, axis=1)
        longest = np.max([((new[:, i] - new[:, i - 1]) ** 2).sum(1) for i in range(3)], axis=0)
        bad = ((before * after).sum(1) < LEAST_TURN * size) | (np.linalg.norm(after, axis=1) < .01 * longest)
        return np.bincount(which, bad & stays, len(move)) > 0

    def step(self, limit):
        """Make every move under the squared error `limit` that no cheaper one nearby stands in the way of."""
        move, taken = self.moves()
        cost = self.costs(move, taken)
        good = np.flatnonzero(cost < limit)
        good = good[~self.pinched(move[good])]
        good = good[~self.flipped(move[good], *self.around(move[good]))]
        good = good[np.lexsort((good * 7919 % 10007, cost[good].round(3)))]
        good = good[np.sort(np.unique(move[good, 0], return_index=True)[1])]
        which, face, _ = self.around(move[good])
        rank = np.full(len(self.spot), len(good))
        np.minimum.at(rank, face, which)
        chosen = good[np.bincount(which, rank[face] != which, len(good)) == 0]
        going = np.isin(taken[:, 0], chosen)
        old, new = taken[going, 1], taken[going, 2]
        for part in (self.form, self.line, self.rest, self.weight):
            np.add.at(part, new, part[old])
        spots, wedges = np.arange(self.count), np.arange(len(self.place))
        spots[move[chosen, 0]], wedges[old] = move[chosen, 1], new
        self.wedge = wedges[self.wedge]
        self.spot = self.whole(spots[self.spot])
        return len(chosen)


def thinned(model, limit=1.0, held=False):
    """`model` ({skin: (3n, 11) rows}) with only the triangles it needs to stay within `limit` times LIMITS.

    `limit` is one number, or four for place, normal, texture coordinate and tint. `held` is for a part whose open borders
    must go on meeting its neighbors.
    """
    names = list(model)
    skin = np.repeat(np.arange(len(names)), [len(model[name]) // 3 for name in names])
    net = Net(np.concatenate([model[name] for name in names]), skin, np.repeat(LIMITS * limit, WIDTHS), held)
    for _ in range(60):
        if net.step(1.0) < len(net.spot) * .002 + 1:
            break
    rows = (net.place * net.limits)[net.wedge]
    return {name: rows[net.skin == at].reshape(-1, 11) for at, name in enumerate(names)}
