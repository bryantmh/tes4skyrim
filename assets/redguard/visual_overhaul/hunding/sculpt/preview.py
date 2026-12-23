"""Mesh a part at a chosen resolution and save it: preview.py <figure|room> <out.npz> <step> [low x y z high x y z]."""
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import os
from pathlib import Path
import sys

os.environ["OPENBLAS_NUM_THREADS"] = "1"
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1]), str(HERE.parents[4])]

import numpy as np

from cage_sculpt import load_cage
from figure import Figure
from overhaul_build import ARCHIVE, model_references
from heads import goblin_shade
import room
from source_cage import save_cage
from surface_nets import mesh_form

BOUNDS = {"figure": ((-420, -960, -1350), (420, 360, 1360)), "room": room.BOUNDS}
FORMS = {"figure": (Figure, save_cage), "room": (room.Room, room.save_room)}


def tint(form, points):
    """(gilt, robe, goblin, painted shade) amounts at `points`; the chamber has no robe or goblin."""
    amounts = np.zeros((len(points), 4), np.float32)
    amounts[:, 0] = form(points).material
    if isinstance(form, Figure):
        cage = load_cage(form.folder)
        amounts[:, 1] = cage.mask("robe", points) * (points[:, 0] < 318)
        amounts[:, 2] = cage.mask("goblin", points)
        amounts[:, 3] = goblin_shade(points) * amounts[:, 2]
    return amounts


def trim(name, verts, quads):
    """Drop the faces where the two parts overlap in the doorway: the figure's inner end and the room's outer end."""
    x, y, z = verts[quads].mean(1).T
    if name == "room":
        return quads[y < 76]
    return quads[~((x > -62) & (x < 58) & (y > 40) & (y < 72) & (z > -272) & (z < -80))]


def sculpt(name, folder, step, bounds):
    """(vertices, quads, gilt/robe/goblin amounts) of one part; its sampled cage is built once into `folder`."""
    kind, save = FORMS[name]
    if not (Path(folder) / "cage.json").exists():
        save(next(iter(model_references(ARCHIVE, ["hunding"]).values())), folder)
    form = kind(folder)
    verts, quads = mesh_form(form, bounds, step)
    with ProcessPoolExecutor(max(1, os.cpu_count() - 1)) as pool:
        amounts = np.concatenate(list(pool.map(partial(tint, form), np.array_split(verts, len(verts) // 20000 + 1))))
    return verts, trim(name, verts, quads), amounts


def main():
    """Sculpt one part, save it and report."""
    name, out, step, *box = sys.argv[1:]
    limits = np.array(box, float).reshape(2, 3) if box else BOUNDS[name]
    verts, quads, amounts = sculpt(name, Path(out).resolve().parent / f"cage_{name}", float(step), limits)
    np.savez(out, verts=verts.astype(np.float32), quads=quads.astype(np.int32), material=amounts[:, 0],
             region=amounts[:, 1:])
    print(f"{name}: {len(verts):,} vertices, {len(quads):,} quads", verts.min(0), verts.max(0))


if __name__ == "__main__":
    main()
