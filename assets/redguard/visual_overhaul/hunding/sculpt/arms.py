"""The raised sword and the emblazoned shield, rebuilt on the exact source outlines."""
import numpy as np

from cage_sculpt import Clay, frame, smoothstep

GILT = 1.0
SWORD_ORIGIN, SWORD_AXIS = (-318.0, -681.0, 480.0), (0.0, -.2807, .9598)
OUTLINE = np.array([(-246, -254), (138, -254), (228, -352), (138, -1036), (-54, -1336), (-246, -1036), (-336, -352)],
                   float)
FACE, BACK = 372.0, 324.0


def forge_sword(clay):
    """Blade with a fuller, a waisted guard, wire grip and pommel, on the source blade's center line."""
    c = clay.local(SWORD_ORIGIN, frame(SWORD_AXIS))
    across, flat, run = c.points.T
    idx = np.flatnonzero((np.abs(across) < 30) & (np.abs(flat) < 45) & (run > -10) & (run < 910))
    u, w, s = np.abs(across[idx]), np.abs(flat[idx]), run[idx]
    width = np.interp(s, (0, 40, 790, 893), (27, 24, 22, .5))
    thick = np.interp(s, (0, 790, 893), (12, 10, .5))
    blade = (u / thick + w / width - 1) / np.sqrt(thick ** -2 + width ** -2)
    fuller = 3.2 * np.exp(-(w / 5) ** 4) * smoothstep(660, 610, s)
    if len(idx):
        c.blend(idx, np.maximum(np.maximum(blade, u - thick * .72) + fuller, 4 - s), 1.0, material=GILT)
    guard = [(0, -104, -14), (0, -84, -10), (0, -34, -2), (0, 0, 0), (0, 34, -2), (0, 84, -10), (0, 104, -14)]
    c.tube(guard, (6, 11, 8.5, 14, 8.5, 11, 6), k=3, material=GILT)
    c.ball((0, 0, 2), (17, 23, 17), k=5, material=GILT)
    c.tube([(0, 0, 0), (0, 0, -335)], 10.5, k=2, smooth=False)
    wrapped = (np.hypot(across, flat) < 16) & (run < -20) & (run > -330)
    c.raise_by(1.5 * np.sin(run / 2.6 + np.arctan2(flat, across)) * wrapped)
    c.ball((0, 0, -346), (17, 17, 19), k=3, material=GILT)
    c.ball((0, 0, -326), (15, 15, 5), k=2, material=GILT)


def outline_distance(yz):
    """Signed distance to the shield outline (negative inside), its corners slightly rounded."""
    ends = np.roll(OUTLINE, -1, axis=0) - OUTLINE
    normals = np.stack([-ends[:, 1], ends[:, 0]], 1) / np.linalg.norm(ends, axis=1)[:, None]
    normals *= -np.sign(((OUTLINE.mean(0) - OUTLINE) * normals).sum(1))[:, None]
    sides = np.stack([(yz - a) @ n for a, n in zip(OUTLINE, normals)])
    return 12 * np.log(np.exp(np.clip(sides, -400, 400) / 12).sum(0)) - 4


def drawn(px, py):
    """World (y, z) of a point on the source emblem, given in 1100ths of its texture."""
    return -336 + 564 * px / 1100, -352 - 684 * py / 1100


def emblem_strokes():
    """(points, radii, gilt) of the emblem: ring, crossed and upright swords."""
    ring = np.linspace(0, 2 * np.pi, 49)
    yield [(548 + 360 * np.cos(a), 575 + 297 * np.sin(a)) for a in ring], 5, True
    yield [(548 + 330 * np.cos(a), 575 + 272 * np.sin(a)) for a in ring], 2.5, False
    for x, top, tip in ((250, 470, 800), (430, 500, 850), (666, 500, 850), (846, 470, 800)):
        yield [(x, top), (x, top + 78)], 4.5, True
        yield [(x - 36, top + 78), (x + 36, top + 78)], 4.5, True
        yield [(x, top + 78), (x, tip - 60), (x, tip)], (8, 6.5, 1), False
    for side in (-1, 1):
        yield [(548 + side * 348, 120), (548 + side * 312, 200)], 5, True
        yield [(548 + side * 366, 214), (548 + side * 260, 188)], 5, True
        yield [(548 + side * 312, 200), (548 + side * 190, 510), (548 + side * 130, 660)], (9, 8, 2), False
    yield [(548, 10), (548, 160)], 8, True
    yield [(462, 170), (505, 160), (548, 166), (591, 160), (634, 170)], (4, 7, 8, 7, 4), True
    yield [(548, 166), (548, 760), (548, 960)], (13, 11, 1), False


def emblem_axe():
    """(points, radii) of one side of the horned axe head at the shield's middle."""
    yield [(552, 520), (590, 505), (625, 455), (636, 400), (618, 352)], (22, 21, 16, 9, 1)
    yield [(556, 540), (610, 545), (665, 540), (728, 505)], (24, 19, 11, 1)
    yield [(556, 560), (590, 600), (606, 650), (598, 720)], (22, 16, 9, 1)


def raise_emblem(c):
    """Lay the emblem strokes on the shield face as low relief."""
    def lay(points, radii, gilt):
        yz = np.array([drawn(*p) for p in points])
        c.tube(np.column_stack([np.full(len(yz), FACE - 5), yz]), np.asarray(radii) + 3.5, k=2,
               material=GILT if gilt else None)
    for points, radii, gilt in emblem_strokes():
        lay(points, radii, gilt)
    for points, radii in emblem_axe():
        lay(points, radii, True)
        lay([(1096 - x, y) for x, y in points], radii, True)


def shrunk(across, down, drop=0.0):
    """The closed outline scaled about its middle."""
    ring = np.vstack([OUTLINE, OUTLINE[:1]])
    return (ring - OUTLINE.mean(0)) * (across, down) + OUTLINE.mean(0) + (0, drop)


def paced(ring, spacing):
    """(point, direction) at even steps of about `spacing` along each side of `ring`."""
    for a, b in zip(ring, ring[1:]):
        size = np.linalg.norm(b - a)
        count = max(1, round(size / spacing))
        for i in range(count):
            yield a + (b - a) * (i + .5) / count, (b - a) / size


def border_runes(seed=7):
    """Short strokes spelling worn runes along a line just inside the rim, as the source paints them."""
    rng = np.random.default_rng(seed)
    for spot, way in paced(shrunk(.80, .84, 10), 46):
        off = np.array([-way[1], way[0]])
        stem = spot + way * rng.uniform(-6, 6)
        yield [stem - off * 13, stem + off * 13]
        for _ in range(rng.integers(1, 4)):
            a, b = rng.choice((-12, -4, 4, 12), 2)
            yield [stem + off * a, stem + way * rng.choice((-11, 11)) + off * b]


def shield_body(c):
    """Lay out the plate: raised rim, sunk and slightly domed field, engraved border lines."""
    x, edge = c.points[:, 0], outline_distance(c.points[:, 1:])
    dome, rim = 9 * smoothstep(0, 230, -edge), smoothstep(-34, -30, edge)
    front = x - (FACE - 9 + dome * .6 + 9 * rim)
    c.dist[:] = np.maximum(np.maximum(edge, front), BACK + 9 - 9 * rim + dome * .4 - x) - 1
    c.raise_by(1.6 * np.exp(-((edge + 42) / 2) ** 2) - 2.6 * np.exp(-((edge + 17) / 2.2) ** 2))


def forge_shield(clay):
    """The shield on the source outline: riveted rim, emblem, runes and the inner grip."""
    idx = clay.near(np.array((BACK - 30, -340, -1340)), np.array((FACE, 232, -250)), 22)
    if not len(idx):
        return
    c = Clay(clay.points[idx], np.empty(len(idx), np.float32), clay.material[idx])
    shield_body(c)
    raise_emblem(c)
    c.material[:] = np.maximum(c.material, .8 * smoothstep(-760, -1240, c.points[:, 2]))
    for line in border_runes():
        c.tube([(FACE - 4.5, *p) for p in line], 1.6, k=1, carve=True, smooth=False)
    for spot, _ in paced(shrunk(.945, .966), 46):
        c.ball((FACE - 1, *spot), (5, 7, 7), k=1.5, material=GILT)
        c.ball((BACK + 1, *spot), (3, 6, 6), k=1.5)
    grip = [(BACK + 14, -158), (BACK - 24, -146), (BACK - 26, -94), (BACK - 24, -42), (BACK + 14, -30)]
    c.tube([(x, y, -580) for x, y in grip], 9, k=4)
    won = c.dist < clay.dist[idx]
    clay.dist[idx] = np.minimum(clay.dist[idx], c.dist)
    clay.material[idx] = np.where(won, c.material, clay.material[idx])
