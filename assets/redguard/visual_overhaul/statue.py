"""Statues: a source model as clay, its painted armor and carving sculpted for real, then baked onto a game mesh.

A statue names its strokes (functions of a Brush, in the source's own units), and which parts are which material.
See: docs/commentary/assets_redguard_visual_overhaul.md#statues
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from copy import copy
from dataclasses import dataclass, replace
from functools import lru_cache, partial
import hashlib
import json
import os
from pathlib import Path
import subprocess

import cv2
import numpy as np
from PIL import Image
from scipy.ndimage import map_coordinates

from asset_convert.nif.render_shapes import replace_geometry
from asset_convert.texture.image_transcode import encode_dds
from cage_sculpt import Clay, capped, load_cage, save_fields, spline
from core.subprocess_flags import POPEN_FLAGS
from asset_convert.nif.shape_export import build_shape, corner_payload, lighting
from overhaul_build import ARCHIVE, OUTPUT, ROOT, model_references, publish
from refine import read_shell
from remodel import BLENDER, BRONZE, doubled_area, model_shapes, skin_files
from surface_nets import mesh_form, sculptors

WORK = ROOT / "temp/redguard_remodels/statues"
GILT, TEXELS = 1.0, 8


@dataclass(frozen=True)
class Statue:
    """One model: its strokes, material amounts, rounding, how much larger it is sculpted, mesh and texture sizes.

    `tones(points)` gives (dark cloth, gold, painted shade) amounts; `paint` names the colors `bake_blender` uses; work
    farther than `reach` from the source's surface is not seen. `painter(points, material)`, for the paint "painted", gives
    each place its own (red, green, blue, gloss) instead. The game mesh is reduced from the strokes `base` (all, when empty)
    sampled `coarse` times wider than the detail; the boxes `fine`, (low, high) corners, keep more of its triangles, and a
    `mirrored` one is reduced alike on both sides of x = 0. `fittings` is a Family with joined parts for the same model.
    """

    strokes: tuple
    tones: object
    rounding: float = 1.6
    size: float = 5.0
    triangles: int = 12000
    texture: int = 2048
    paint: str = "bronze"
    cube: str = BRONZE
    glossiness: float = 45.0
    specular: float = 1.1
    detail: float = 1.75
    reach: float = 70.0
    fittings: object = None
    painter: object = None
    base: tuple = ()
    coarse: float = 1.7
    fine: tuple = ()
    mirrored: bool = False


@lru_cache(64)
def grooves(lines, rings):
    """((low corner), distances to the nearest drawn line) on a flat grid of TEXELS per unit; drawn once per process."""
    curves = [spline(line) for line in lines]
    turn = np.linspace(0, 2 * np.pi, 72)
    curves += [np.column_stack([a + radius * np.cos(turn), b + radius * np.sin(turn)]) for a, b, radius in rings]
    spots = np.concatenate(curves)
    low = np.floor(spots.min(0)) - 10
    size = ((np.ceil(spots.max(0)) + 10 - low) * TEXELS).astype(int)
    canvas = np.full((size[1], size[0]), 255, np.uint8)
    for curve in curves:
        path = np.round((curve - low) * TEXELS * 16).astype(np.int32)
        cv2.polylines(canvas, [path], False, 0, 1, cv2.LINE_8, 4)
    return low, cv2.distanceTransform(canvas, cv2.DIST_L2, 5) / TEXELS


@lru_cache(64)
def outlines(shapes):
    """((low corner), signed distance, positive inside) of flat closed `shapes`, on a grid of TEXELS per unit."""
    spots = np.concatenate([np.array(shape, float) for shape in shapes])
    low = np.floor(spots.min(0)) - 10
    size = ((np.ceil(spots.max(0)) + 10 - low) * TEXELS).astype(int)
    canvas = np.zeros((size[1], size[0]), np.uint8)
    for shape in shapes:
        cv2.fillPoly(canvas, [np.round((np.array(shape, float) - low) * TEXELS * 16).astype(np.int32)], 1, cv2.LINE_8, 4)
    return low, (cv2.distanceTransform(canvas, cv2.DIST_L2, 5) - cv2.distanceTransform(1 - canvas, cv2.DIST_L2, 5)) / TEXELS


def inside(points, shapes):
    """How far each flat point lies inside the closed `shapes` (tuples of points); negative outside."""
    low, depth = outlines(shapes)
    return map_coordinates(depth, ((points - low) * TEXELS).T[::-1], order=1, mode="nearest")


class Brush:
    """A Clay worked in the source's units, although it is sampled `size` times larger; `middle` folds x about it."""

    def __init__(self, clay, size, middle=None):
        """Wrap `clay`."""
        self.clay = clay if middle is None else clay.fold(middle * size)
        self.size, self.points = size, self.clay.points / size
        self.depth = None

    def fold(self, middle):
        """The same brush mirrored about x=`middle`: a stroke at +x lands on both sides."""
        return Brush(self.clay, self.size, middle)

    def local(self, origin, rows):
        """The same brush in the frame `rows` around `origin`."""
        return Brush(self.clay.local(np.asarray(origin, float) * self.size, rows), self.size)

    def ball(self, center, radii, k=1.0, **how):
        """Blend an ellipsoid."""
        self.clay.ball(np.multiply(center, self.size), np.multiply(radii, self.size), k=k * self.size, **how)

    def tube(self, points, radii, k=.8, **how):
        """Blend a round stroke along `points`."""
        self.clay.tube(np.multiply(points, self.size), np.multiply(radii, self.size), k=k * self.size, **how)

    def slab(self, center, half, rounding=.4, k=.6, **how):
        """Blend a rounded box."""
        self.clay.slab(np.multiply(center, self.size), np.multiply(half, self.size), rounding * self.size,
                       k=k * self.size, **how)

    def cut(self, amount, k=.4):
        """Keep only the clay where `amount` (units, per point) is below zero."""
        near = np.arange(len(self.points))
        self.clay.blend(near, -np.asarray(amount) * self.size, k * self.size, carve=True)

    def swell(self, height, gilt=0.0):
        """Push the surface out by `height` per point, tinted toward gilt by `gilt`."""
        self.clay.dist -= height * self.size
        self.clay.material[:] = np.maximum(self.clay.material, gilt)

    def engrave(self, where, axes, lines=(), rings=(), high=1.2, soft=1.4, bead=.45, edge=1.0, gilt=.8):
        """Plates between grooves drawn on the plane `axes`: `lines` of points and `rings` of (a, b, radius).

        `where` (0..1 per point) limits it; each groove gets a bead, tinted `gilt`, `edge` units beside it.
        """
        near = np.flatnonzero(where > .02)
        if not len(near):
            return
        low, gaps = grooves(tuple(tuple(map(tuple, line)) for line in lines), tuple(rings))
        gap = map_coordinates(gaps, ((self.points[near][:, axes] - low) * TEXELS).T[::-1], order=1, mode="nearest")
        full = 1 - np.exp(-(gap / soft) ** 1.3)
        rim = np.exp(-((gap - edge) / (.45 * edge)) ** 2)
        height, tint = np.zeros(len(self.points)), np.zeros(len(self.points))
        height[near], tint[near] = where[near] * (high * (full - .7) + bead * rim), gilt * rim * where[near]
        self.swell(height, tint)

    def lens(self, axis, middle, half, where=None):
        """Work a flat slab of the source, `half` thick each way about `middle` on `axis`, to a blade with rounded edges."""
        flat = self.points.copy()
        flat[:, axis] = middle
        inside = self.depth(flat)
        thick = half * np.clip(inside / half, 0, 1) ** .62
        dist = np.maximum(np.abs(self.points[:, axis] - middle) - thick, -inside) * .8 * self.size
        return dist if where is None else np.where(where, dist, 1e3)

    def rough(self, height, wide, seed=0):
        """Uneven, weathered hollows and humps about `wide` units across."""
        ways = np.random.default_rng(seed).normal(size=(14, 4))
        total = np.zeros(len(self.points))
        for i, (x, y, z, turn) in enumerate(ways):
            way = np.array((x, y, z)) / np.linalg.norm((x, y, z)) * 2 * np.pi / wide * 1.35 ** (i / 2)
            total += np.sin(self.points @ way + 9 * turn + 1.5 * np.sin(self.points[:, i % 3] / wide)) / 1.18 ** i
        self.swell(height * total / 3)

    def nicks(self, line, count, size, seed=0):
        """Chips knocked out along `line`."""
        rng = np.random.default_rng(seed)
        line = np.asarray(line, float)
        for at in rng.uniform(0, len(line) - 1.001, count):
            spot = line[int(at)] + (at % 1) * (line[int(at) + 1] - line[int(at)]) + rng.normal(size=3) * size * .4
            self.ball(spot, size * rng.uniform(.5, 1.2, 3), k=.3 * size, carve=True)

    def boss(self, center, way, radius, height=1.0, reach=0.0):
        """A round boss facing `way`: a ring, a dished field and a domed stud, on whatever lies within `reach` of it."""
        way = np.asarray(way, float) / np.linalg.norm(way)
        gap = self.points - np.asarray(center, float)
        deep = gap @ way
        out = np.linalg.norm(gap - deep[:, None] * way, axis=1)
        near = np.flatnonzero((out < radius * 1.5) & (np.abs(deep) < (reach or radius * 1.2)))
        r = out[near] / radius
        ring = np.exp(-((r - .88) / .13) ** 4)
        stud = np.sqrt(np.clip(1 - (r / .42) ** 2, 0, 1))
        dish = -.55 * (r < .8) * (1 - np.exp(-((.8 - r) / .12) ** 2))
        lift, gilt = np.zeros(len(self.points)), np.zeros(len(self.points))
        lift[near], gilt[near] = height * (ring + 1.2 * stud + dish), np.maximum(ring, stud > 0) * .9
        self.swell(lift, gilt)


class Form:
    """Points in, sculpted clay out; carries only names so workers can unpickle it cheaply."""

    def __init__(self, folder, statue):
        """Work from the cage saved in `folder`."""
        self.folder, self.statue, self.reach = str(folder), statue, statue.reach

    def guide(self, points):
        """A rough distance to the finished surface."""
        return np.abs(load_cage(self.folder).distance(points, np.full(len(points), 8.0)))

    def depth(self, points, rounding=0.0):
        """How deep `points` lie inside the source's shape, its edges rounded by `rounding`; all in the source's units."""
        size = self.statue.size
        return -load_cage(self.folder).distance(points * size, np.full(len(points), max(3.0, rounding * size))) / size

    def __call__(self, points):
        """Sculpt the clay at `points`."""
        statue = self.statue
        rounding = np.full(len(points), statue.rounding * statue.size)
        brush = Brush(Clay(points, load_cage(self.folder).distance(points, rounding).astype(np.float32)), statue.size)
        brush.depth = self.depth
        for stroke in statue.strokes:
            stroke(brush)
        return brush.clay


#: How far beyond itself, in the clay's units, a stroke of a Drawn form is felt: the coarsest sampling must notice it.
SPREAD = 36.0


class Drawn(Form):
    """A form with no source model below it: its first stroke clears the clay, and it is sampled wherever clay is near."""

    def __init__(self, statue):
        """Sculpt `statue` in empty space."""
        self.statue, self.reach = statue, statue.reach

    def guide(self, points):
        """The distance to the finished surface itself."""
        return self(points).dist

    def __call__(self, points):
        """Sculpt the clay at `points`."""
        brush = Brush(Clay(points, np.full(len(points), 60.0 * self.statue.size, np.float32), spread=SPREAD), self.statue.size)
        for stroke in self.statue.strokes:
            stroke(brush)
        return brush.clay


def amounts(form, points):
    """(gilt, cloth, gold, shade) of the finished surface at `points`, in a worker."""
    material, spots = form(points).material, points / form.statue.size
    if form.statue.painter:
        return np.clip(form.statue.painter(spots, material), 0, 1).astype(np.float32)
    return np.column_stack([material, form.statue.tones(spots)]).astype(np.float32)


#: The most vertices a sculpt may have; the largest sound one so far has 3.8 million.
MOST = 6_000_000


def sculpted(form, bounds, step, out):
    """Mesh `form` at `step` and store vertices, quads and material amounts in `out`."""
    verts, quads = mesh_form(form, bounds, step)
    if len(verts) > MOST:
        raise ValueError(f"{len(verts):,} vertices at step {step}: a sound sculpt has under {MOST:,}, and baking this one would use up the memory")
    with ProcessPoolExecutor(sculptors()) as pool:
        tint = np.concatenate(list(pool.map(partial(amounts, form), np.array_split(verts, len(verts) // 20000 + 1))))
    np.savez(out, verts=verts.astype(np.float32), quads=quads.astype(np.int32), material=tint[:, 0], region=tint[:, 1:])
    return len(quads)


def caged(work, tris):
    """The folder with the fields of the closed source `tris`, sampled once for each shape."""
    folder = work / f"cage_{hashlib.md5(tris.tobytes()).hexdigest()[:10]}"
    if not (folder / "cage.json").exists():
        save_fields(tris, {"all": np.ones(len(tris), bool)}, folder, 5.0, pad=45.0)
    return folder


def bake(name, statue, raw, blender):
    """Sculpt one statue at both resolutions and bake it; returns its work folder."""
    work = WORK / name
    work.mkdir(parents=True, exist_ok=True)
    shell = read_shell(raw)
    corners = np.round(shell.points[shell.faces], 1)
    tris = capped(corners[doubled_area(corners) > 1e-6]) * statue.size
    return bake_form(name, Form(caged(work, tris), statue), (tris.min((0, 1)) - 40, tris.max((0, 1)) + 40), blender)


def bake_form(name, form, bounds, blender):
    """Sculpt `form` within `bounds`, (low, high) in its clay's units, and bake it; returns its work folder."""
    work, statue = WORK / name, form.statue
    work.mkdir(parents=True, exist_ok=True)
    meshes = [str(work / f"{kind}.npz") for kind in ("base", "detail")]
    plain = copy(form)
    plain.statue = replace(statue, strokes=statue.base or statue.strokes)
    for path, shape, step in zip(meshes, (plain, form), (statue.detail * statue.coarse, statue.detail)):
        print(name, f"{sculpted(shape, bounds, step, path):,} quads", flush=True)
    boxes = (np.array(statue.fine, float) * statue.size).tolist()
    script = str(Path(__file__).with_name("bake_blender.py"))
    subprocess.run([str(blender), "--background", "--factory-startup", "--python-exit-code", "1", "--python", script,
                    "--", *meshes, str(work), str(statue.triangles), str(statue.texture), json.dumps(boxes), statue.paint, str(int(statue.mirrored))],
                   check=True, stdout=subprocess.DEVNULL, **POPEN_FLAGS)
    return work


def baked_textures(folder, name, baked, grade=None):
    """{path: DDS bytes} of one bake: color (put through `grade`), normal with gloss in alpha, and the reflection mask."""
    color = Image.open(baked / "color.png").convert("RGB")
    gloss = Image.open(baked / "gloss.png").convert("L")
    normal = Image.open(baked / "normal.png").convert("RGB")
    normal.putalpha(gloss.point(lambda v: min(254, int(20 + v * 1.1))))
    mask = gloss.point(lambda v: min(255, int(v * .8))).resize((gloss.width // 2,) * 2)
    return {folder / f"{name}.dds": encode_dds(grade(color) if grade else color),
            folder / f"{name}_n.dds": encode_dds(normal), folder / f"{name}_m.dds": encode_dds(mask)}


def files_of(folder, name, statue, sources, blender, packed):
    """Every loose file of one statue; `packed` reuses the last bake."""
    baked = WORK / name if packed else bake(name, statue, next(iter(sources.values())), blender)
    corners = np.load(baked / "mesh.npz")["corners"].copy()
    corners[:, :3] /= statue.size
    payload = corner_payload(corners)
    print(f"{name}: {len(payload['tris']):,} triangles, {len(payload['verts']):,} vertices", flush=True)
    files, joined = baked_textures(folder, name, baked), []
    if statue.fittings:
        shapes, used = model_shapes(statue.fittings, [name], sources, blender)
        joined = shapes[name][""]
        files.update(skin_files(statue.fittings, used))
    for rel, raw in sources.items():
        shader = lighting(folder, name, False, statue.glossiness, statue.specular, statue.cube, .8)
        files[Path(rel)] = replace_geometry(raw, [build_shape(name, payload, shader), *joined])
    return files


def run(folder, statues, doc):
    """The command line of a statue family's build.py; `folder` is its texture folder's name."""
    parser = argparse.ArgumentParser(description=doc)
    parser.add_argument("--models", nargs="*", choices=list(statues), help="Only these models")
    parser.add_argument("--packed", action="store_true", help="Only write the last bake's files again")
    parser.add_argument("--blender", default=BLENDER, type=Path, help="Blender executable")
    parser.add_argument("--archive", default=ARCHIVE, type=Path, help="Converted Redguard.bsa")
    parser.add_argument("--output", default=OUTPUT, type=Path, help="Loose mod directory")
    args = parser.parse_args()
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    for name in args.models or list(statues):
        files = files_of(Path("textures/redguard") / folder, name, statues[name],
                         model_references(args.archive, [name]), args.blender, args.packed)
        publish(args.output, files, [name])
