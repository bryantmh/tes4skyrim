"""Build Clavicus Vile's floating island: turf with its own plants over a hanging cliff of red earth, a stream and its fall.

Build the land's textures (land/build.py vile_meadow vile_earth) as well.
See: docs/commentary/assets_redguard_visual_overhaul.md#ground-models
"""
import argparse
from functools import partial
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE.parent / "ground_models")]

from asset_convert.nif.render_shapes import replace_geometry
from ground_models.build import layer_shapes, tuft_shapes
from overhaul_build import ARCHIVE, OUTPUT, model_references, publish
from refine import crosses, read_shell
from remodel import BLENDER, WORK, Family, Look, bake_openness, build_shapes, finish_job, shaded, skin_files
from scans import Stuff, surface
from works import Work, land_uv, paged, roughened

NAME, TURF, EARTH = "vr_isl00", "ground_models/vile_meadow", "ground_models/vile_earth"
GROUND = {"280_0": TURF, **dict.fromkeys(("280_1", "280_4", "280_5", "280_6"), EARTH)}
#: Height above which people walk, so that banks stay near the source's; under it the cliff breaks up freely.
WALKED = 1000.0
WORK_DONE = Work(84.0, 110.0, 2.0, tuple(GROUND), calm=420.0)
#: The plants of the turf, and the chance of one for each 85 units square.
PLANTS = {"paspalum": .2, "swordfern": .16, "basketgrass": .3}
WATER = Stuff("Concrete034", 1.4, relief=1.2, contrast=.3, gloss=.8, hue=.1)
WET = Look(True, glossiness=90, specular=.9)
STREAM = Family("vile_isle", {}, {page: partial(surface, page, WATER, blur=blur, form=.7) for page, blur in (("39_0", 1.6), ("3_0", 1.4), ("3_1", 1.4))},
                dict.fromkeys(("39_0", "3_0", "3_1"), WET), reach=160.0, shade=.3)


class Hanging:
    """Stands in for the land under the island: as far below a point as the point lies below the walked top."""

    @staticmethod
    def height(spots):
        """The height the cliff's calm is measured from."""
        return 2 * spots[:, 2] - WALKED


def sown(shell, turf, seed=9):
    """{plant: [(point, up, turn, size)]} over the level turf."""
    rng, way = np.random.default_rng(seed), crosses(shell.points, shell.faces)
    area = np.linalg.norm(way, axis=1)
    level, out = np.flatnonzero(way[:, 2] > .7 * area), {}
    for name, chance in PLANTS.items():
        faces = np.repeat(level, rng.poisson(area[level] / 2 / 85 ** 2 * chance))
        weight = rng.dirichlet((1, 1, 1), len(faces))
        kept = np.flatnonzero((turf[shell.faces[faces]] * weight).sum(1) > .8)
        spots = np.einsum("nk,nkj->nj", weight, shell.points[shell.faces[faces]])[kept]
        out[name] = list(zip(spots, way[faces[kept]] / area[faces[kept], None], rng.random(len(kept)) * 2 * np.pi, .8 + .4 * rng.random(len(kept))))
    return out


def island(raw, blender):
    """The shapes of the island."""
    whole = read_shell(raw)
    keep = np.isin(whole.page, tuple(GROUND))
    ground = roughened(whole, keep, WORK_DONE, np.asarray, Hanging)
    rows = ground.rows(60.0)
    ground.uv = land_uv(ground, np.asarray, rows[:, 3:6].reshape(-1, 3, 3))
    rows[:, 6:8] = ground.uv.reshape(-1, 2)
    shares = paged(ground, GROUND, EARTH)
    water = whole.pick(~keep).split(200)
    stream = {str(page): np.column_stack([water.pick(water.page == page).rows(60.0), np.ones((3 * (water.page == page).sum(), 3))]) for page in sorted(set(water.page))}
    openness = bake_openness({NAME: {"ground": np.column_stack([rows, np.ones((len(rows), 3))]), **stream}}, blender, WORK / "vile_isle", 160.0)[NAME]
    lit = shaded(np.column_stack([rows, np.ones((len(rows), 3))]), openness[:len(rows)], .55)
    plants = sown(ground, shares[TURF])
    shapes = layer_shapes(NAME, lit, shares, ground, EARTH) + tuft_shapes(NAME, plants, np.asarray)
    shapes += build_shapes(STREAM, NAME, finish_job((stream, openness[len(rows):], STREAM.shade, STREAM.thin)))[""]
    print(f"{NAME}: {sum(shape.data.num_triangles for shape in shapes):,} triangles, {sum(map(len, plants.values()))} plants", flush=True)
    return shapes


def main():
    """Build the island into the loose mod."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--blender", default=BLENDER, type=Path, help="Blender executable")
    parser.add_argument("--archive", default=ARCHIVE, type=Path, help="Converted Redguard.bsa")
    parser.add_argument("--output", default=OUTPUT, type=Path, help="Loose mod directory")
    args = parser.parse_args()
    sources = model_references(args.archive, [NAME])
    shapes = island(next(iter(sources.values())), args.blender)
    publish(args.output, {rel: replace_geometry(raw, shapes) for rel, raw in sources.items()} | skin_files(STREAM, list(STREAM.skins)), [NAME])


if __name__ == "__main__":
    main()
