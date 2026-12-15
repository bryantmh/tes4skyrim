"""What Redguard's Cyrus could do and Skyrim's player can't, built for TMRgMove: ledges to catch and ropes to swing on.

Ported from TamrielMerge's RgEngine.cs (Surfaces, PlaceLedges, RopeMesh, PlaceRopes, RopeLandings), permission granted.
A place's walkable surfaces are its placed models' faces (under about 45 degrees) and, in a world, its land. A ledge
is a walkable edge with walkable ground 72-240 below just beyond it (too high to jump onto); a marker at its top tells
TMRgMove to carry a player jumping at it up. A rope (MPRP, a hanging stack of its link model) with two walkable places
in reach on opposite sides is an activator (TMRgRope) swinging the player between them; other ropes and chains hang.
The opening scene (START) gets neither, as in TamrielMerge.
See: docs/commentary/tes4_export_redguard.md#movement
"""

import math
from collections import defaultdict
from dataclasses import replace

from .redguard_model import Model
from .redguard_scene import skyrim_matrix, to_skyrim_dir, transform
from .redguard_script import papyrus_lines
from .redguard_world import place_point

MOVEMENT_QUEST, MOVE_SCRIPT, ROPE_SCRIPT = 'RGMovement', 'TMRgMove', 'TMRgRope'
OPENING_SCENE = 'START'
#: Surface lookup grid; a walkable face's normal z at least this (about 45 degrees).
GRID, WALKABLE = 128.0, 0.7
#: Land vertex spacing and the world's half extent (redguard_world.vertex_heights).
LAND_STEP, LAND_HALF = 128.0, 32768.0
LEDGE_MIN, LEDGE_MAX = 72.0, 240.0
#: Ledge sampling step along an edge and the marker's dedupe cell (xy, z).
LEDGE_STEP, LEDGE_CELL, LEDGE_CELL_Z = 96.0, 96.0, 64.0
#: Links a rope keeps at most; a link's least height.
MAX_LINKS, MIN_LINK = 200, 4.0
#: Landing search: directions around the rope, the first ring and step out, and how far past its length.
DIRECTIONS, RING_START, RING_STEP, REACH = 24, 64.0, 24.0, 1.1
#: TES4 QUST DATA.Flags: start game enabled.
START_GAME_ENABLED = 0x01


# ----------------------------------------------------------------------------
# Walkable surfaces
# ----------------------------------------------------------------------------

class Surfaces:
    """A place's walkable triangles in Skyrim space, on a lookup grid, and its land (513 x 513 heights) if any."""

    def __init__(self, land=None):
        """`land`: a world's vertex heights, None indoors."""
        self.tris, self.grid, self.land = [], defaultdict(list), land

    def add(self, t: tuple) -> None:
        """Keep triangle `t` (three xyz points) if it is walkable."""
        u = [t[1][k] - t[0][k] for k in range(3)]
        v = [t[2][k] - t[0][k] for k in range(3)]
        n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
        size = math.sqrt(sum(c * c for c in n))
        if size < 1e-3 or abs(n[2]) / size < WALKABLE:
            return
        index = len(self.tris)
        self.tris.append(t)
        xs, ys = [p[0] for p in t], [p[1] for p in t]
        for gx in range(math.floor(min(xs) / GRID), math.floor(max(xs) / GRID) + 1):
            for gy in range(math.floor(min(ys) / GRID), math.floor(max(ys) / GRID) + 1):
                self.grid[(gx, gy)].append(index)

    def below(self, x: float, y: float, top: float, bottom: float):
        """The highest walkable surface at (x, y) from `bottom` to `top`; None when there is none."""
        best = None
        for i in self.grid.get((math.floor(x / GRID), math.floor(y / GRID)), ()):
            z = _height_in(self.tris[i], x, y)
            if z is not None and bottom <= z <= top and (best is None or z > best):
                best = z
        z = self._land_at(x, y)
        if z is not None and bottom <= z <= top and (best is None or z > best):
            best = z
        return best

    def _land_at(self, x: float, y: float):
        """The land's height at (x, y), bilinear between vertices; None indoors or off the world."""
        if self.land is None:
            return None
        fx, fy = (x + LAND_HALF) / LAND_STEP, (y + LAND_HALF) / LAND_STEP
        ix, iy = math.floor(fx), math.floor(fy)
        if not (0 <= ix < self.land.shape[1] - 1 and 0 <= iy < self.land.shape[0] - 1):
            return None
        fx, fy = fx - ix, fy - iy
        h = self.land
        return float((h[iy, ix] * (1 - fx) + h[iy, ix + 1] * fx) * (1 - fy)
                     + (h[iy + 1, ix] * (1 - fx) + h[iy + 1, ix + 1] * fx) * fy)


def _height_in(t: tuple, x: float, y: float):
    """The height of triangle `t` at (x, y); None outside it."""
    d = (t[1][1] - t[2][1]) * (t[0][0] - t[2][0]) + (t[2][0] - t[1][0]) * (t[0][1] - t[2][1])
    if abs(d) < 1e-6:
        return None
    a = ((t[1][1] - t[2][1]) * (x - t[2][0]) + (t[2][0] - t[1][0]) * (y - t[2][1])) / d
    b = ((t[2][1] - t[0][1]) * (x - t[2][0]) + (t[0][0] - t[2][0]) * (y - t[2][1])) / d
    c = 1 - a - b
    if a < -0.001 or b < -0.001 or c < -0.001:
        return None
    return a * t[0][2] + b * t[1][2] + c * t[2][2]


def surfaces_of(run, scene: str, site) -> Surfaces:
    """The walkable surfaces of `scene` as placed in `site`: every placed model's faces, and the land."""
    s = Surfaces(site.land)
    data = run.library.scene(scene)
    for item in data.statics + data.objects:
        name = item.model.split('.')[0]
        model = run.library.model(scene, name) if name else None
        if model is None:
            continue
        m, origin = skyrim_matrix(item.rotation), place_point(item.position, site)
        pts = [tuple(a + b for a, b in zip(transform(to_skyrim_dir(v), m), origin)) for v in model.vertices]
        for face in model.faces:
            ring = [pts[i] for i in face.vertices if i < len(pts)]
            for k in range(1, len(ring) - 1):
                s.add((ring[0], ring[k], ring[k + 1]))
    return s


# ----------------------------------------------------------------------------
# Ledges
# ----------------------------------------------------------------------------

def ledges(s: Surfaces) -> dict:
    """{dedupe cell: (top point, facing angle)} of the ledges along the walkable triangles' edges."""
    found = {}
    for t in s.tris:
        c = [sum(p[k] for p in t) / 3 for k in range(3)]
        for e in range(3):
            _edge_ledges(s, t[e], t[(e + 1) % 3], c, found)
    return found


def _edge_ledges(s: Surfaces, a: tuple, b: tuple, c: list, found: dict) -> None:
    """The ledges along edge a-b of a triangle centered at `c`, every LEDGE_STEP, into `found`."""
    length = math.hypot(b[0] - a[0], b[1] - a[1])
    if length < 12 or abs(a[2] - b[2]) > length * 0.5:
        return
    nx, ny = (b[1] - a[1]) / length, -(b[0] - a[0]) / length
    if nx * ((a[0] + b[0]) / 2 - c[0]) + ny * ((a[1] + b[1]) / 2 - c[1]) < 0:
        nx, ny = -nx, -ny
    steps = max(1, int(length / LEDGE_STEP))
    for k in range(steps):
        f = (k + 0.5) / steps
        p = tuple(a[i] + (b[i] - a[i]) * f for i in range(3))
        if not _is_ledge(s, p, nx, ny):
            continue
        top = (p[0] - nx * 14, p[1] - ny * 14, p[2])
        key = (math.floor(top[0] / LEDGE_CELL), math.floor(top[1] / LEDGE_CELL), math.floor(top[2] / LEDGE_CELL_Z))
        found.setdefault(key, (top, math.atan2(-nx, -ny) % math.tau))


def _is_ledge(s: Surfaces, p: tuple, nx: float, ny: float) -> bool:
    """Whether the surface stops at `p` (outward `n`) over ground too far down to jump up from, with room on top."""
    x, y, z = p
    return (s.below(x + nx * 20, y + ny * 20, z + 40, z - 40) is None
            and s.below(x + nx * 48, y + ny * 48, z - LEDGE_MIN, z - LEDGE_MAX) is not None
            and s.below(x + nx * 48, y + ny * 48, z + 40, z - LEDGE_MIN + 1) is None
            and s.below(x - nx * 36, y - ny * 36, z + 16, z - 16) is not None)


# ----------------------------------------------------------------------------
# Ropes
# ----------------------------------------------------------------------------

def rope_model(link: Model, links: int) -> tuple:
    """(Model, length): the link model stacked `links` times down from the top (Redguard's y is down)."""
    y0, y1 = min(v[1] for v in link.vertices), max(v[1] for v in link.vertices)
    h = max(MIN_LINK, y1 - y0)
    count = min(links, MAX_LINKS)
    model = Model(link.version)
    for i in range(count):
        start = len(model.vertices)
        model.vertices += [(v[0], v[1] + i * h - y0, v[2]) for v in link.vertices]
        model.faces += [replace(f, vertices=[x + start for x in f.vertices], uv=list(f.uv)) for f in link.faces]
    return model, count * h


def landings(s: Surfaces, top: tuple, length: float):
    """The two landings of a rope hanging from `top` (x y z each), or None when there is nowhere to swing to."""
    bottom = top[2] - length
    under = s.below(top[0], top[1], top[2] - 40, bottom - 2000)
    under = bottom - 2000 if under is None else under
    best = [_nearest_place(s, top, bottom, under, d) for d in range(DIRECTIONS)]
    pair = None
    for i in range(DIRECTIONS):
        for j in range(i + 1, DIRECTIONS):
            apart = abs(i - j)
            if best[i] is None or best[j] is None or min(apart, DIRECTIONS - apart) < 9:
                continue
            score = min(best[i][1], best[j][1])
            if pair is None or score > pair[2]:
                pair = (best[i][0], best[j][0], score)
    if pair:
        return [*pair[0], *pair[1]]
    reachable = sorted((b for b in best if b), key=lambda b: -b[0][2])
    if reachable and reachable[0][1] > 0 and under > bottom - 400:
        return [*reachable[0][0], top[0], top[1] - 1, under]
    return None


def _nearest_place(s: Surfaces, top: tuple, bottom: float, under: float, d: int):
    """(point, height over the floor under the rope) of the nearest walkable place in direction `d`; None if none."""
    ang = d * math.pi * 2 / DIRECTIONS
    dx, dy = math.sin(ang), math.cos(ang)
    r = RING_START
    while r <= (top[2] - bottom) * REACH:
        x, y = top[0] + dx * r, top[1] + dy * r
        z = s.below(x, y, top[2] - 60, bottom - 120)
        if z is not None and z > under + 48:
            px, py = x + dx * 32, y + dy * 32
            pz = s.below(px, py, z + 40, z - 40)
            return (px, py, z if pz is None else pz), z - under
        r += RING_STEP
    return None



# ----------------------------------------------------------------------------
# Records
# ----------------------------------------------------------------------------

def export_movement(run, sites: dict, scripts_quest: str) -> dict:
    """The RGMovement quest, every place's ledge markers and ropes; the counts."""
    quest = run.form_id(f'qust:{MOVEMENT_QUEST}')
    ledge_base = run.form_id('stat:RGLedgeMarker')
    run.out['STAT'].append((ledge_base, ['EditorID=RGLedgeMarker']))
    props = [('RG', 'object', scripts_quest), ('LedgeMarker', 'object', ledge_base)]
    run.out['QUST'].append((quest, [f'EditorID={MOVEMENT_QUEST}', 'FULL=Redguard Movement',
                                    f'DATA.Flags={START_GAME_ENABLED}', 'DATA.Priority=10'] + papyrus_lines(MOVE_SCRIPT, props)))
    counts = defaultdict(int)
    for scene in sorted(sites):
        if scene == OPENING_SCENE:
            continue
        s = surfaces_of(run, scene, sites[scene])
        for key, (top, angle) in sorted(ledges(s).items()):
            run.out['REFR'].append((run.form_id(f'{scene}:ledge:{key[0]}:{key[1]}:{key[2]}'),
                                    _at(ledge_base, sites[scene], top, angle)))
            counts['ledges'] += 1
        _place_ropes(run, scene, sites[scene], s, quest, counts)
    print(f'[Redguard.esm] Movement: {dict(counts)}')
    return counts


def _place_ropes(run, scene: str, site, s: Surfaces, quest: str, counts) -> None:
    """A scene's ropes: a swinging activator where there are landings, else the hanging static."""
    palette = run.library.scene_palette(scene)
    for index, rope in enumerate(run.library.scene(scene).ropes):
        link = run.library.model(scene, rope.link) if rope.links > 0 else None
        if link is None or not link.vertices:
            continue
        model, length = rope_model(link, rope.links)
        stat = run.add_static(model, palette, f'rope_{rope.link.lower()}_{rope.links}')
        top = place_point(rope.top, site)
        found = landings(s, top, length) if not rope.hang and rope.link.upper().startswith('ROPE') else None
        base = stat
        if found:
            base = run.form_id(f'acti:rope:{scene}:{index}')
            mesh = next(ln for ln in dict(run.out['STAT'])[stat] if ln.startswith('Model.MODL='))
            props = [('Mover', 'object', quest), ('Landings', 'floats', ','.join(f'{v:.1f}' for v in found)),
                     ('RopeLength', 'float', f'{length:.1f}')]
            run.out['ACTI'].append((base, [f'EditorID=RGRope{scene.title()}{index}', 'FULL=Rope', mesh]
                                    + papyrus_lines(ROPE_SCRIPT, props)))
            counts['rope swings'] += 1
        run.out['REFR'].append((run.form_id(f'{scene}:mprp:{index}'), _at(base, site, top, 0.0)))
        counts['ropes'] += 1


def _at(base: str, site, point: tuple, angle: float) -> list:
    """A reference to `base` at a Skyrim point, turned `angle` about Z."""
    return [f'NAME={base}', f'ParentCELL={site.cell_at(point)}', f'PosX={point[0]}', f'PosY={point[1]}',
            f'PosZ={point[2]}', 'RotX=0.0', 'RotY=0.0', f'RotZ={angle}']

