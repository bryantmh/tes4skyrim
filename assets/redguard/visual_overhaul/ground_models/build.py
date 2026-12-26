"""Build the models that stand in for land: cave mouth, catacomb pit, dwarven hill and cliffs, the mill's fall, and the
boulders on it, and the shelves the conversion adds in the goblin caverns.

Each keeps the converted collision and the faces that are not ground. Build the land's textures (land/build.py) as well.
See: docs/commentary/assets_redguard_visual_overhaul.md#ground-models
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import os
from pathlib import Path, PureWindowsPath
import sys

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

import numpy as np

from asset_convert.nif.render_shapes import diffuse_of, replace_geometry, shapes_of
from core.heavy_lock import hold_heavy_lock
from asset_convert.nif.sse_nif import NifFormat, read_nif
from asset_convert.nif.shape_export import build_shape, lighting
from overhaul_build import ARCHIVE, OUTPUT, ROOT, model_references, publish
from refine import read_shell
from remodel import BLENDER, WORK, bake_openness, build_shapes, finish_job, payloads, shaded
from terrain import Terrain, placements
from town.build import FAMILY as TOWN
import tufts
from works import ROCK, Work, land_uv, layers, materials, mossed, paged, roughened

CLIFF = Work(105.0, 40.0, calm=300.0)
#: Boulders, which stand in many places: worked alone, mossy where they face up.
BOULDERS = dict.fromkeys(("rock1", "rock2", "rock3", "rock4", "rock5"), Work(24.0, 6.0, 4.0)) | {
    "cv_shelf": Work(20.0, 9.0, 2.0), "cv_ledge": Work(20.0, 9.0, 2.0), "watrock1": Work(14.0, 3.5, 2.0), "ncrock00": Work(70.0, 12.0, 5.0)}
#: The shoals off N'Gasta's isle, large and small, and the textures of their two pages.
SHOALS = {**{f"ncshol{n:02d}": Work(84.0, 13.0, 4.0) for n in (1, 2, 3, 4, 5, 6, 7, 9, 10)}, "ncshols1": Work(44.0, 13.0, 5.0), "ncshols2": Work(44.0, 13.0, 5.0)}
BOULDERS |= SHOALS
SHORE = {"261_2": "ground_models/shoal", "264_13": "ground_models/shoal_top"}
#: {boulder: its stone, what grows on it, up to how much}; a shelf's is its wall's.
LOOKS = dict.fromkeys(BOULDERS, ("ground_models/boulder", "island/302_28", .8)) | {
    "cv_shelf": ("goblin_caverns/164_1", "island/302_28", 0), "cv_ledge": ("goblin_caverns/160_1", "island/302_28", 0),
    "watrock1": ("ground_models/boulder", "island/302_28", 0)}
WORKS = {"cave": Work(42.0, 13.0), "cavfak": Work(64.0, 6.0, 1.5, ("302_2", "302_49", "302_63")), "dr_ext1": Work(140.0, 85.0, calm=600.0),
         "dr_ext2a": CLIFF, "dr_ext2b": CLIFF, "dr_ext2c": CLIFF, "dr_ext2d": CLIFF,
         "waterfal": Work(40.0, 12.0), "waterpat": Work(30.0, 7.0), **BOULDERS}
#: Models with a house on them, whose other faces the town's builder makes.
HOUSES = ("waterfal",)
#: Alpha blending by the source's alpha, and an alpha test at the plants' own threshold.
BLEND, TEST, CUT = 0x10ED, 0x12EC, 100
#: Opacity under which a layer is not drawn.
FAINT = .012


def alpha(flags, threshold=0):
    """An alpha property."""
    prop = NifFormat.NiAlphaProperty()
    prop.flags, prop.threshold = flags, threshold
    return prop


def ground_shader(icon, over):
    """The lighting of one ground texture, the land's own files; `over` is one drawn on another."""
    folder, stem = icon.rsplit("/", 1)
    shader = lighting(Path("textures/redguard") / folder, stem, False, 30.0, .25)
    if over:
        flags = shader.shader_flags_1
        flags.slsf_1_vertex_alpha = flags.slsf_1_decal = flags.slsf_1_dynamic_decal = 1
        flags.slsf_1_cast_shadows = 0
        shader.shader_flags_2.slsf_2_z_buffer_write = 0
    return shader


def layer_shapes(name, rows, shares, shell, under):
    """The ground's shapes: `under` whole, then every other texture at its opacity where it shows and is not hidden.

    The first is never left out: it alone writes depth.
    """
    drawn = [(under, np.ones(len(rows)))] + [(icon, part[shell.faces].ravel()) for icon, part in layers(shares, under)]
    hidden, out = np.zeros(len(rows) // 3, bool), []
    for place, (icon, part) in reversed(list(enumerate(drawn))):
        corner = part.reshape(-1, 3)
        seen = np.repeat(~hidden & (corner.max(1) > FAINT) | (place == 0), 3)
        hidden |= corner.min(1) > .995
        if not seen.any():
            continue
        for payload in payloads(np.column_stack([rows[seen], part[seen]])):
            shape = build_shape(f"{name}_{icon.rsplit('/', 1)[1]}", payload, ground_shader(icon, place > 0))
            if place:
                shape.bs_properties[1] = alpha(BLEND)
            out.append(shape)
    return out[::-1]


def tuft_shapes(name, spots, place):
    """One shape for each plant kind on the model."""
    out = []
    for kind, own in spots.items():
        shader = lighting(Path("textures/redguard/grass"), kind, True, 20.0, .05)
        shader.texture_set.textures[1] = b"textures\\redguard\\default_n.dds"
        shape = build_shape(f"{name}_{kind}", tufts.tuft_payload(kind, own, tufts.patch_tints(own, place)), shader)
        shape.bs_properties[1] = alpha(TEST, CUT)
        out.append(shape)
    return out


def worked(job):
    """(name, ground shell, its shares, its spots of plants, its corner rows, the house's rows) of one model."""
    name, raw, where, export = job
    if name in BOULDERS:
        return worked_boulder(name, read_shell(raw))
    cell, at, turn = where
    work, shell = WORKS[name], read_shell(raw)
    spin = np.array([[np.cos(turn), np.sin(turn), 0], [-np.sin(turn), np.cos(turn), 0], [0, 0, 1]])
    place = Placed(spin, at)
    ends = place(shell.points)
    terrain = Terrain(export, cell, ends.min(0) - 130, ends.max(0) + 130)
    keep = np.isin(shell.page, work.pages)
    ground = roughened(shell, keep, work, place, terrain)
    rows = ground.rows(60.0)
    ground.uv = land_uv(ground, place, rows[:, 3:6].reshape(-1, 3, 3) @ spin.T)
    rows[:, 6:8] = ground.uv.reshape(-1, 2)
    shares = materials(ground, place, spin, terrain)
    house = {}
    if name in HOUSES:
        house = TOWN.models["tavern"](shell.pick(np.isin(shell.page, list(TOWN.skins)) & ~keep)).joined()
    return name, ground, shares, tufts.sown(ground, place, shares, terrain), rows, house, terrain.icon(ROCK), place


def worked_boulder(name, shell):
    """What `worked` gives, for a boulder."""
    place = Placed(np.eye(3), np.zeros(3))
    stone = roughened(shell, np.ones(len(shell.faces), bool), WORKS[name], place)
    rows = stone.rows(50.0)
    stone.uv = land_uv(stone, place, rows[:, 3:6].reshape(-1, 3, 3))
    rows[:, 6:8] = stone.uv.reshape(-1, 2)
    shares = paged(stone, SHORE, "ground_models/shoal") if name in SHOALS or name == "ncrock00" else mossed(stone, *LOOKS[name])
    return name, stone, shares, {}, rows, {}, next(iter(shares)), place


class Placed:
    """Carries a model's points to where it stands in the world."""

    def __init__(self, turn, at):
        """`turn` is the rotation and `at` the place."""
        self.turn, self.at = turn, at

    def __call__(self, points):
        """World points of model points."""
        return points @ self.turn.T + self.at


def kept_shapes(raw, name):
    """The converted model's own shapes that neither the ground nor the house replaces."""
    if name in BOULDERS:
        return []
    gone = {*WORKS[name].pages, *(TOWN.skins if name in HOUSES else ())}
    return [shape for shape in shapes_of(read_nif(raw)) if PureWindowsPath(diffuse_of(shape)).stem not in gone]


def finished(result, openness, sources):
    """{relative path: NIF bytes} of one worked model, lit by its baked `openness`."""
    name, ground, shares, spots, rows, house, under, place = result
    lit = shaded(np.column_stack([rows, np.ones((len(rows), 3))]), openness[:len(rows)], .55)
    shapes = layer_shapes(name, lit, shares, ground, under) + tuft_shapes(name, spots, place)
    if house:
        cuts = finish_job((house, openness[len(rows):], TOWN.shade, TOWN.thin))
        shapes += build_shapes(TOWN, name, cuts)[""]
    print(f"{name}: {sum(s.data.num_triangles for s in shapes):,} triangles in {len(shapes)} shapes, "
          f"{sum(map(len, spots.values()))} plants", flush=True)
    return {rel: replace_geometry(raw, shapes + kept_shapes(raw, name)) for rel, raw in sources.items()
            if Path(rel).stem == name}


def main():
    """Build the chosen models into the loose mod."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--models", nargs="*", choices=list(WORKS), default=list(WORKS))
    parser.add_argument("--export", default=ROOT / "export/Redguard.esm", type=Path, help="Redguard's export folder")
    parser.add_argument("--blender", default=BLENDER, type=Path, help="Blender executable")
    parser.add_argument("--archive", default=ARCHIVE, type=Path, help="Converted Redguard.bsa")
    parser.add_argument("--output", default=OUTPUT, type=Path, help="Loose mod directory")
    args = parser.parse_args()
    sources = model_references(args.archive, args.models)
    first, where = {Path(rel).stem: raw for rel, raw in sources.items()}, placements(args.export, set(args.models))
    hold_heavy_lock("Redguard ground models")
    with ProcessPoolExecutor(min(4, len(args.models), os.cpu_count())) as pool:
        results = list(pool.map(worked, [(name, first[name], where.get(name), args.export) for name in args.models]))
    baked = {r[0]: {"ground": np.column_stack([r[4], np.ones((len(r[4]), 3))]), **r[5]} for r in results}
    openness = bake_openness(baked, args.blender, WORK / "ground_models", 160.0)
    files = {rel: raw for result in results for rel, raw in finished(result, openness[result[0]], sources).items()}
    publish(args.output, files, args.models)
    print(f"Wrote {len(files)} files")


if __name__ == "__main__":
    main()
