"""Look at the laid-out scenery from many cameras and report every hole: a ray that first meets the back of a surface.

Run it after `place.py`, before building anything. It writes a sheet of the pictures, holes in magenta.
See: docs/commentary/assets_redguard_visual_overhaul.md#scenery
"""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE.parent / "ground_models")]

import numpy as np
from PIL import Image
import shapely

from core.subprocess_flags import POPEN_FLAGS
from overhaul_build import ROOT
from remodel import BLENDER, Model
from scenery import cliffs, grade, moat, stonework
from scenery.build import island
from scenery.place import PLACED
from tes5_import.navmesh.world import rot_matrix

#: Pixels of a picture, half its field of view as a tangent, pictures in a row of the sheet, and Blenders at once.
WIDTH, HEIGHT, SPREAD, ROW, AT_ONCE = 240, 135, .75, 6, 10
#: Rays into a hole that may meet at one spot: a seam between two faces lets that many through.
STRAY = 6
#: How far from a cliff and how high over the ground a camera stands, and how far apart along the moat, over its bed.
AWAY, OVER, STEPS, LEVELS = (700, 6000), (130, 600), 1500.0, (180.0, 560.0, 1300.0)


def land_triangles(heights):
    """The (n, 3, 3) triangles of the island's land."""
    x, y = np.meshgrid(*[np.arange(len(heights)) * moat.VERTEX + moat.FIRST] * 2)
    grid = np.dstack([x, y, heights])
    a, b, c, d = grid[:-1, :-1], grid[:-1, 1:], grid[1:, 1:], grid[1:, :-1]
    return np.concatenate([np.stack([a, b, c], 2).reshape(-1, 3, 3), np.stack([a, c, d], 2).reshape(-1, 3, 3)])


def standing(listed, heights):
    """The (n, 3, 3) triangles of the masonry, the bridge's heads and every cliff of the list."""
    out = [part[:, :3].reshape(-1, 3, 3) for models in stonework.laid(heights, Model)
           for model in models.values() for part in model.joined().values()]
    shapes = {name: cliffs.triangles(name) for name in cliffs.TABLE["scenery"]}
    for one in listed:
        name = Path(one["model"]).stem
        if name in shapes:
            out.append(shapes[name] * one["scale"] @ np.asarray(rot_matrix(*one["turn"])).T + one["at"])
    return np.concatenate(out)


def views(listed, land, rng):
    """[(eye, target)] as rows of six: one toward every cliff from somewhere round it, and along the moat both ways at each level."""
    out, walls = [], moat.built()
    for one in listed:
        if one["id"].startswith(("cliff", "climb", "canyon")):
            turn, away = rng.uniform(0, 2 * np.pi), np.exp(rng.uniform(*np.log(AWAY)))
            eye = np.array(one["at"][:2]) + away * np.array([np.cos(turn), np.sin(turn)])
            floor = moat.RAMPART if shapely.contains_xy(walls, *eye) else max(moat.land_at(land, eye[None])[0], 0)
            out.append((*eye, floor + rng.uniform(*OVER), *one["at"][:2], one["at"][2] + 250))
    for line in moat.shores(190.0):
        run = line.run(0, line.along[-1])
        keep = np.searchsorted(run.along, np.arange(0, line.along[-1], STEPS))
        for a, b in zip(keep[:-1], keep[1:]):
            for level in LEVELS:
                low = moat.land_at(land, run.points[a:a + 1])[0]
                out += [(*run.points[a], low + level, *run.points[b], low + 300), (*run.points[b], low + level, *run.points[a], low + 300)]
    return np.array(out, float)


def read(done):
    """(pictures, holes) one Blender wrote."""
    with np.load(done) as saved:
        return saved["pictures"], saved["holes"]


def looked(land, stands, eyes, blender):
    """(pictures, holes) of all the views."""
    with tempfile.TemporaryDirectory() as name:
        jobs = []
        for i, part in enumerate(np.array_split(eyes, min(AT_ONCE, len(eyes)))):
            job, done = Path(name) / f"{i}.npz", Path(name) / f"{i}_done.npz"
            np.savez(job, land=land, stands=stands, views=part, width=WIDTH, height=HEIGHT, spread=SPREAD)
            command = [str(blender), "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(SOURCE / "holes_blender.py"), "--"]
            jobs.append((subprocess.Popen([*command, str(job), str(done)], stdout=subprocess.DEVNULL, **POPEN_FLAGS), done))
        if any(process.wait() for process, _ in jobs):
            raise RuntimeError("Blender failed")
        found = [read(done) for _, done in jobs]
        return tuple(np.concatenate(parts) for parts in zip(*found))


def main():
    """Look, write the sheet and list the holes; fails when there are more than stray rays of them."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--placed", default=PLACED, type=Path)
    parser.add_argument("--export", default=ROOT / "export/Redguard.esm", type=Path, help="Redguard's export folder")
    parser.add_argument("--blender", default=BLENDER, type=Path, help="Blender executable")
    parser.add_argument("--sheet", required=True, type=Path)
    args = parser.parse_args()
    listed, heights = json.loads(args.placed.read_text("utf-8"))["placed"], island(args.export).heights
    land = grade.reshaped(heights)
    eyes = views(listed, land, np.random.default_rng(0))
    pictures, holes = looked(land_triangles(land), standing(listed, heights), eyes, args.blender)
    sheet = Image.new("RGB", (WIDTH * ROW, HEIGHT * -(-len(pictures) // ROW)))
    for i, picture in enumerate(pictures):
        sheet.paste(Image.fromarray((picture * 255).astype(np.uint8)), (i % ROW * WIDTH, i // ROW * HEIGHT))
    sheet.save(args.sheet)
    places, count = np.unique(holes[:, :3] // 256 * 256, axis=0, return_counts=True)
    for i in np.argsort(-count)[:20]:
        print(f"  {count[i]} rays near {places[i].astype(int).tolist()}")
    print(f"{len(pictures)} views, {len(holes)} rays into holes")
    return int(len(holes) > len(pictures) or count.max(initial=0) > STRAY)


if __name__ == "__main__":
    sys.exit(main())
