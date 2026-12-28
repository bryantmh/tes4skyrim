"""Decide where the island's rocks, masonry and aloe stand, and write `tes4_export/redguard_scenery.json`.

Run it only to lay something out anew (`--only canyon`): the file is the authored list, which the export places as it is, and its ids
give the references their FormIDs. Look at a layout with `tools/cellview/world_pic.py --extra`, before building anything.
See: docs/commentary/assets_redguard_visual_overhaul.md#scenery
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import os
from pathlib import Path
import re
import struct
import sys

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE.parent / "ground_models")]

import numpy as np
from scipy import ndimage
from scipy.spatial import cKDTree

from asset_convert.nif.sse_nif import read_nif
from asset_convert.sources import output_files
from overhaul_build import OUTPUT, ROOT
from refine import unit
from remodel import Model
from scenery import aloe, cliffs, climbs, grade, moat, moat_water, routes
from scenery.build import MESHES, island
from tes4_export.redguard_scene import skyrim_angles
from tes4_export.redguard_swaps import TABLE
from tes5_import.base.tes5_reader import walk
from tes5_import.navmesh.edge_links import NavMeshView
from tes5_import.navmesh.world import rot_matrix
from tools.nif.nif_render import collect_shapes

PLACED = ROOT / "tes4_export/redguard_scenery.json"
#: Models that are no obstacle: they float, fly or lie in the water, or are grass.
FREE = ("sealow", "dolphin", "shark", "island_stream", "island_fall", "megafish", "xm", "boat")
#: Aloe: how many clusters, plants in each, how far they spread, and units between two clusters.
CLUSTERS, EACH, SPREAD, BETWEEN = 24, (1, 4), 110.0, 1500.0
#: The dry grounds aloe grows on, and those that are trodden or laid.
DRY, TRODDEN = {3, 35, 36, 37, 38, 42, 63}, {43, 55, 59}
#: What the list holds, by the start of its ids: walls, rocks of coast and hills, steps, rocks of the canyon, plants.
KINDS = ("moat", "cliff", "climb", "canyon", "aloe")
#: The number and the twin in the name of a ground's picture.
GROUND = re.compile(r"302_(\d+)(\w*)$")


# ----------------------------------------------------------------------------
# What must stay clear
# ----------------------------------------------------------------------------

def read_plugin(path, bounds):
    """(points over every walkable triangle, points of every model, points of the palms and plants) of the island."""
    models, paths, solid, plants, space = {}, [], [], [], None
    for rec, stack in walk(Path(path).read_bytes(), b"STAT", b"ACTI", b"DOOR", b"CONT", b"FURN", b"TREE", b"WRLD", b"REFR", b"NAVM"):
        if rec.sig == b"WRLD":
            space = rec.form_id if rec.string(b"EDID") == "RGISLAND" else space
        elif rec.sig in (b"REFR", b"NAVM"):
            if stack.worldspace != space or space is None:
                continue
            if rec.sig == b"NAVM":
                view = NavMeshView(rec.form_id, rec.sub(b"NVNM"))
                paths.append(cliffs.spread(view.verts[view.tris[:, :3]], 60.0))
                continue
            model = models.get(struct.unpack_from("<I", rec.sub(b"NAME"))[0])
            if model and not Path(model).stem.startswith(FREE):
                (plants if Path(model).stem.startswith(("palm", "plant")) else solid).append(filled(rec, bounds.get(model)))
        elif rec.sub(b"MODL"):
            models[rec.form_id] = rec.string(b"MODL").replace(chr(92), "/").lower()
    return np.concatenate(paths), np.concatenate(solid), np.concatenate(plants)


def drawn_points(path):
    """Every point that a NIF of the mod, loose or packed, draws."""
    return np.concatenate([shape[0] for shape in collect_shapes(read_nif(output_files.read_bytes(path)))])


def filled(rec, box):
    """Points through the box of a placed reference's model, at most 120 units apart; its place alone without one."""
    x, y, z, *turn = struct.unpack_from("<6f", rec.sub(b"DATA"))
    if not box:
        return np.array([(x, y, z)])
    low, high = np.array(box[:3], float), np.array(box[3:], float)
    axes = [np.linspace(a, b, int(np.clip((b - a) // 120, 1, 24)) + 1) for a, b in zip(low, high)]
    grid = np.stack(np.meshgrid(*axes, indexing="ij"), -1).reshape(-1, 3)
    return grid @ np.asarray(rot_matrix(*turn)).T + (x, y, z)


# ----------------------------------------------------------------------------
# The cliffs
# ----------------------------------------------------------------------------

def placement(kind, number, model, at, turn, scale):
    """One entry of the list; `turn` is a row-vector matrix, or an angle counterclockwise about z."""
    turn = skyrim_angles(tuple(map(tuple, turn))) if np.ndim(turn) else (0.0, 0.0, -turn % (2 * np.pi))
    return {"id": f"{kind}-{number:03d}", "model": f"{MESHES.removeprefix('meshes/')}/{model}.nif", "at": np.round(at, 1).tolist(),
            "turn": np.round(turn, 4).tolist(), "scale": round(float(scale), 3)}


def rocks(kind, heights, paths, models, standing):
    """Skyrim's cliffs on the steep land (`cliff`) or the moat's own banks (`canyon`), clear of the paths and the models.

    The placements `standing` there already count as rock.
    """
    heights = grade.reshaped(heights) if kind == "canyon" else heights
    ground = cliffs.Ground(heights, paths, models, climbs.ways(heights) if kind == "canyon" else None)
    pieces = {name: cliffs.rock(name) for name in TABLE["scenery"]}
    covered = np.zeros(ground.land.shape, bool)
    for one in standing:
        points = cliffs.spread(cliffs.triangles(Path(one["model"]).stem), 48.0) * one["scale"] @ np.asarray(rot_matrix(*one["turn"])).T + one["at"]
        covered[ground.cells(points[points[:, 2] > moat.land_at(heights, points[:, :2])])] = True
    fall = -np.stack(np.gradient(ndimage.gaussian_filter(heights, 1.5), moat.VERTEX)[::-1], -1)
    apart = 2 if kind == "canyon" else 3
    places = np.argwhere(ground.steep[::apart, ::apart]) * apart
    spots = (places[:, ::-1] + .5) * cliffs.CELL + moat.FIRST
    ways = unit(np.stack([moat.land_at(fall[..., k], spots) for k in (0, 1)], -1))
    jobs = [(ground, pieces, spot, way) for spot, way in zip(spots, ways)]
    with ProcessPoolExecutor(max((os.cpu_count() or 2) - 1, 1)) as pool:
        found = [one for own in pool.map(cliffs.candidates, jobs, chunksize=16) for one in own]
    print(f"{len(found)} ways to stand at {len(jobs)} places")
    return [placement(kind, i, name, at, pieces[name].turn + turn, scale)
            for i, (name, at, turn, scale, _) in enumerate(cliffs.chosen(ground, pieces, found, covered), 1)]


# ----------------------------------------------------------------------------
# Aloe and masonry
# ----------------------------------------------------------------------------

def aloes(land, solid, rng):
    """Small clusters of aloe on dry, level ground off the paths' middles, apart from one another."""
    heights, out, held = land.heights, [], []
    slope = np.hypot(*np.gradient(heights, moat.VERTEX))
    dry, trodden = np.zeros_like(heights), np.zeros_like(heights)
    for icon, field in land.grounds.items():
        number, twin = GROUND.search(icon).groups()
        dry += field * (int(number) in DRY and twin != "path")
        trodden += field * (int(number) in TRODDEN or twin == "path")
    good = (dry > .6) & (trodden < .1) & (slope < .4) & (heights > 70)
    models = cKDTree(solid[:, :2])
    for row, col in rng.permutation(np.argwhere(good)):
        middle = np.array([col, row]) * moat.VERTEX + moat.FIRST
        if len(held) == CLUSTERS or any(np.linalg.norm(middle - other) < BETWEEN for other in held) or models.query(middle)[0] < 260:
            continue
        held.append(middle)
        for _ in range(rng.integers(*EACH, endpoint=True)):
            turn = rng.uniform(0, 2 * np.pi)
            spot = middle + rng.uniform(0, SPREAD) * np.array([np.cos(turn), np.sin(turn)])
            matrix = np.array([(np.cos(turn), -np.sin(turn), 0), (np.sin(turn), np.cos(turn), 0), (0, 0, 1.0)])
            at = np.array([*spot, moat.land_at(heights, spot[None])[0] - 1.5])
            out.append(placement("aloe", len(out) + 1, rng.choice(list(aloe.LEAVES)), at, matrix, rng.uniform(1.2, 1.9)))
    print(f"{len(out)} aloe plants in {len(held)} clusters")
    return out


def box_of(points):
    """The box round (..., 3) points, in whole units."""
    points = points.reshape(-1, 3)
    return [*np.floor(points.min(0)).astype(int).tolist(), *np.ceil(points.max(0)).astype(int).tolist()]


def moved(heights):
    """[(row, column, height)] of the island's land vertices that the moat's masonry moves."""
    fitted = grade.reshaped(heights)
    return [(row, col, int(fitted[row, col])) for row, col in np.argwhere(fitted != heights).tolist()]


def covered(size):
    """[(row, first column, last column)] of the land vertices under the moat's masonry."""
    edges = np.diff(np.pad(moat.paved(size), ((0, 0), (1, 1))).astype(int))
    return [(int(row), int(first), int(last) - 1) for (row, first), (_, last) in zip(np.argwhere(edges > 0), np.argwhere(edges < 0))]


def waters(mod):
    """The names of the mod's models of the moat's water."""
    return sorted(Path(name).stem for name in output_files.files_under(mod / MESHES, ".nif") if name.startswith(moat_water.MODEL))


def main():
    """Lay everything out and write the list."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--export", default=ROOT / "export/Redguard.esm", type=Path, help="Redguard's export folder")
    parser.add_argument("--plugin", default=ROOT / "output/Redguard.esm/Redguard.esm", type=Path, help="Converted Redguard.esm")
    parser.add_argument("--mod", default=OUTPUT, type=Path, help="Loose mod with the scenery's models")
    parser.add_argument("--only", nargs="*", choices=KINDS, default=KINDS, help="What to lay out anew; the rest of the list stays")
    parser.add_argument("--seed", default=1998, type=int)
    parser.add_argument("--out", default=PLACED, type=Path)
    args = parser.parse_args()
    land, rng = island(args.export), np.random.default_rng(args.seed)
    paths, solid, plants = read_plugin(args.plugin, json.loads((args.export / "mesh_bounds_cache.json").read_text("utf-8")))
    models = np.concatenate([solid, plants])
    listed = json.loads(args.out.read_text("utf-8"))["placed"] if args.out.exists() else []
    kinds = {kind: [one for one in listed if one["id"].startswith(kind)] for kind in KINDS}
    if "moat" in args.only:
        walls = json.loads((SOURCE / "moat.json").read_text("utf-8"))
        kinds["moat"] = [placement("moat", i, name, at, np.eye(3), 1.0) for i, (name, at) in enumerate(walls.items(), 1)]
    if "climb" in args.only:
        kinds["climb"] = [placement("climb", i, *one) for i, one in enumerate(climbs.laid(grade.reshaped(land.heights), TABLE["scenery"]), 1)]
    for kind, others in (("cliff", ()), ("canyon", ("cliff", "climb"))):
        if kind in args.only:
            kinds[kind] = rocks(kind, land.heights, paths, models, [one for other in others for one in kinds[other]])
    if "aloe" in args.only:
        kinds["aloe"] = aloes(land, models, rng)
    placed = [one for kind in KINDS for one in kinds[kind]]
    boxes = {model: box_of(cliffs.triangles(Path(model).stem) if Path(model).stem in TABLE["scenery"] else drawn_points(args.mod / f"meshes/{model}")) for model in sorted({one["model"] for one in placed})}
    rows = ",\n".join(json.dumps(one) for one in placed)
    args.out.write_text(f'{{"bounds": {json.dumps(boxes)}, "land": {json.dumps(moved(land.heights))}, "paved": {json.dumps(covered(len(land.heights)))}, "water": {json.dumps(waters(args.mod))},\n"walk": {json.dumps(routes.laid_out(moat.Mason(land.heights, Model)))},\n"placed": [\n{rows}\n]}}\n', "utf-8")
    print(f"{len(placed)} placements in {args.out}")


if __name__ == "__main__":
    main()
