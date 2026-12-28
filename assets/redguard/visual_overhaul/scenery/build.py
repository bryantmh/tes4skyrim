"""Build the scenery that Redguard never had: the moat's masonry with the bridge's heads and its water, aloe plants, and the pictures of the rock.

The rocks are Skyrim's own meshes (`tes4_export/redguard_swaps.py`). What stands where is `place.py`'s. See: docs/commentary/assets_redguard_visual_overhaul.md#scenery
"""
import argparse
from functools import partial
import json
from pathlib import Path
import sys

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE.parent / "ground_models")]

import numpy as np

from asset_convert.collision.cms_builder import GAME_UNITS_PER_HAVOK
from asset_convert.collision.collision_hulls import build_clutter_hull
from asset_convert.nif.nif_converter_morrowind import build_collision
from asset_convert.nif.render_shapes import nif_bytes
from asset_convert.nif.shape_export import build_shape, lighting, swaying
from asset_convert.nif.sse_nif import NifFormat
from asset_convert.sources import output_files
from overhaul_build import ARCHIVE, OUTPUT, ROOT, model_references, publish
from refine import read_shell
from remodel import BLENDER, WORK, Model, bake_openness, paint_job, payloads, shaded
from scans import pattern
from scenery import aloe, bridge, grade, moat, moat_water, sandstone, stonework
from scenery.ashlar import PICTURE
from terrain import Terrain, fields, records
from town.pages import ROCK

#: Where the models and the plant's texture go, below Data.
MESHES, TEXTURES = "meshes/redguard/scenery", Path("textures/redguard/scenery")
#: {skin: (texture folder, stem, glossiness, specular strength)}.
LOOKS = {"stone": ("scenery", "ashlar", 22.0, .3), "distant": ("harbor_wall", "90_5", 22.0, .3), "aloe": ("scenery", "aloe", 45.0, .6)}
#: How far occlusion looks and how dark it gets, for walls and for the plant.
OCCLUSION = {"stone": (200.0, .7), "plant": (16.0, .6)}
#: Skyrim's stone and organic surfaces, and the layer of plants, which stops nobody.
STONE, PLANT_LAYER = 3741512247, 15
#: What there is to build.
KINDS = ("moat", "aloe", "sandstone")
#: The unit cone a plant is picked by: its half width and height.
PICKED = (20.0, 24.0)


def island(export):
    """The heights of the island's land, a row a vertex northward."""
    worlds = {own["EditorID"]: own["FormID"] for own in map(fields, records(export, "WRLD"))}
    cell = next(own["FormID"] for own in map(fields, records(export, "CELL"))
                if own.get("ParentWRLD") == worlds["RGISLAND"] and "XCLC.X" in own)
    return Terrain(export, cell, np.full(2, -32768.0), np.full(2, 32767.0))


def shapes_of(name, rows, wind=None):
    """The NIF shapes of {skin: (n, 11) corner rows}; `wind` gives how far each row sways."""
    out = []
    for skin, part in rows.items():
        folder, stem, gloss, specular = LOOKS[skin]
        part = part if wind is None else np.column_stack([part, wind(part)])
        for payload in payloads(part):
            shader = lighting(Path("textures/redguard") / folder, stem, wind is not None, gloss, specular)
            out.append(build_shape(f"{name}_{skin}", payload, shader))
            if wind is not None:
                swaying(out[-1])
    return out


def finished(root, name, children, collision):
    """The bytes of a Skyrim NIF: `root` over its `children`, solid as the `collision` object made for it, if any."""
    root.name, root.flags = name.encode(), 14
    root.set_children(children)
    if collision:
        root.collision_object = collision
        solid = NifFormat.BSXFlags()
        solid.name, solid.integer_data = b"BSX", 130
        root.add_extra_data(solid)
    data = NifFormat.Data()
    data.version, data.user_version, data.user_version_2 = 0x14020007, 12, 83
    data.header.endian_type = 1
    data.roots = [root]
    return nif_bytes(data)


def havok(triangles):
    """(n, 3, 3) triangles as `build_collision` takes them."""
    return [tuple(map(tuple, tri)) for tri in (np.asarray(triangles, float) / GAME_UNITS_PER_HAVOK).tolist()]


def stone_nif(name, rows, solid):
    """A static of stone drawn with `rows` and as solid as the triangles `solid`."""
    root = NifFormat.BSFadeNode()
    tris = havok(solid)
    return finished(root, name, shapes_of(name, rows), build_collision(root, tris, own=[STONE] * len(tris)))


def distant_nif(name, solid):
    """What stands for a piece of wall far away: its `solid` corner rows, with a picture of courses that lies level."""
    out = np.tile(np.array([0, 0, 0, 0, 0, 0, 0, 0, .9, .88, .84]), (len(solid), 1))
    out[:, :6] = solid[:, :6]
    along = solid[:, 1] * solid[:, 3] - solid[:, 0] * solid[:, 4]
    level = np.abs(solid[:, 5:6]) > .5
    out[:, 6:8] = np.where(level, solid[:, :2], np.column_stack([solid[:, 2], along])) / PICTURE
    return finished(NifFormat.BSFadeNode(), name, shapes_of(name, {"distant": out}), None)


def plant_nif(name, whole, left):
    """A plant to harvest: `whole` until it is picked, then what is `left`, on the switch Skyrim turns."""
    root, switch = NifFormat.BSLeafAnimNode(), NifFormat.NiSwitchNode()
    switch.name, switch.flags = name.encode(), 14
    states = [NifFormat.NiNode(), NifFormat.NiNode()]
    for state, rows in zip(states, (whole, left)):
        state.flags = 14
        state.set_children(shapes_of(name, rows, aloe.sway))
    switch.set_children(states)
    around = np.linspace(0, 2 * np.pi, 7)
    edge = np.column_stack([PICKED[0] * np.cos(around), PICKED[0] * np.sin(around), np.zeros(7)])
    cone = [(edge[i], edge[i + 1], (0, 0, PICKED[1])) for i in range(6)] + [(edge[i + 1], edge[i], (0, 0, 0)) for i in range(6)]
    body = build_collision(root, havok(cone[:6]), own=[STONE] * 6)
    body.body.shape = build_clutter_hull(havok(cone), STONE)
    for place in (body.body.havok_col_filter, body.body.havok_col_filter_copy):
        place.layer = PLANT_LAYER
    return finished(root, name, [switch], body)


def lit(models, kind, blender):
    """`models` ({name: {skin: rows}}) with their baked occlusion in their tints."""
    reach, shade = OCCLUSION[kind]
    openness, out = bake_openness(models, blender, WORK / f"scenery_{kind}", reach), {}
    for name, rows in models.items():
        cuts = np.cumsum([len(part) for part in rows.values()])[:-1]
        out[name] = {skin: shaded(part, amount, shade) for (skin, part), amount in zip(rows.items(), np.split(openness[name], cuts))}
    return out


def masonry(heights, blender):
    """({path: NIF bytes}, {name: (x, y, z)}) of the masonry and the bridge's heads: shaded together, as they stand, and
    each wall piece about an origin of its own, which the second part gives."""
    cells, heads = stonework.laid(heights, Model)
    named = {cell: "moatwall_{}_{}".format(*cell) for cell in sorted(cells)}
    drawn = {**{named[cell]: cells[cell] for cell in named}, **heads}
    sources = model_references(ARCHIVE, list(heads))
    paths = {Path(rel).stem: rel for rel in sources}
    solid = {named[cell]: model for cell, model in moat.masonry(heights, Model).items()}
    solid |= {name: bridge.head(read_shell(sources[rel]), name, Model) for name, rel in paths.items()}
    seen = lit({name: model.joined() for name, model in drawn.items()}, "stone", blender)
    files, origins = {}, {}
    for name, rows in seen.items():
        body = solid[name].joined()["solid"]
        if name in paths:
            rows, body = bridge.placed_back(rows["stone"], name), bridge.placed_back(body, name)
        else:
            rows = rows["stone"]
            origin = rows[:, :3].mean(0).round()
            rows, body = (np.column_stack([part[:, :3] - origin, part[:, 3:]]) for part in (rows, body))
            origins[name] = origin.tolist()
            files[f"{MESHES}/{name}_far.nif"] = distant_nif(f"{name}_far", body)
        files[paths.get(name, f"{MESHES}/{name}.nif")] = stone_nif(name, {"stone": rows}, body[:, :3].reshape(-1, 3, 3))
    return files, origins


def drop_walls(output, files):
    """Delete the mod's pieces of wall and water that an older layout had and `files` does not."""
    folder = output / MESHES
    for old in output_files.files_under(folder, ".nif"):
        if old.startswith(("moatwall", moat_water.MODEL)) and f"{MESHES}/{old}" not in files:
            output_files.discard(folder / old)


def main():
    """Build the chosen kinds into the loose mod."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--only", nargs="*", choices=KINDS, default=KINDS)
    parser.add_argument("--export", default=ROOT / "export/Redguard.esm", type=Path, help="Redguard's export folder")
    parser.add_argument("--blender", default=BLENDER, type=Path, help="Blender executable")
    parser.add_argument("--output", default=OUTPUT, type=Path, help="Loose mod directory")
    args = parser.parse_args()
    files = {}
    if "moat" in args.only:
        heights = island(args.export).heights
        files, origins = masonry(heights, args.blender)
        files |= {f"{MESHES}/{name}.nif": nif for name, nif in moat_water.moat_water(args.export, grade.reshaped(heights)).items()}
        files |= {TEXTURES / f"ashlar{suffix}.dds": dds for suffix, dds in paint_job(("ashlar", partial(pattern, "90_5", ROCK), False))[1].items()}
        (SOURCE / "moat.json").write_text(json.dumps(origins, indent=1) + "\n", "utf-8")
    if "aloe" in args.only:
        plants = {f"{name}{'_cut' * back}": aloe.plant(Model(), name, back).joined() for name in aloe.LEAVES for back in (False, True)}
        plants = lit(plants, "plant", args.blender)
        files |= {f"{MESHES}/{name}.nif": plant_nif(name, plants[name], plants[f"{name}_cut"]) for name in aloe.LEAVES}
        files |= {TEXTURES / f"aloe{suffix}.dds": dds for suffix, dds in paint_job(("aloe", aloe.skin, False))[1].items()}
    if "sandstone" in args.only:
        files |= sandstone.pictures()
    if "moat" in args.only:
        drop_walls(args.output, files)
    publish(args.output, files, ())
    print(f"Wrote {len(files)} files: {sum(map(len, files.values())) / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
