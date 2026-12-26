"""Build the Hunding statue: sculpt the source cage, bake the game meshes and write the loose replacement files."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
from PIL import Image

SOURCE = Path(__file__).resolve().parent
ROOT = SOURCE.parents[3]
sys.path[:0] = [str(ROOT), str(SOURCE.parent), str(SOURCE.parent / "town"),
                 str(SOURCE.parent / "harbor_wall")]

from asset_convert.nif.render_shapes import replace_geometry
from asset_convert.texture.image_transcode import encode_dds
from core.subprocess_flags import POPEN_FLAGS
from asset_convert.nif.shape_export import build_shape, corner_payload, lighting
from overhaul_build import ARCHIVE, OUTPUT, model_references, publish
from refine import read_shell
from remodel import BLENDER, Model, build_shapes, skin_files
from scans import evenly_lit, scan
from thin import thinned
import wall

WORK = ROOT / "temp/hunding_build"
TEX_DIR = Path("textures/redguard/hunding_overhaul")
CUBEMAP = "textures" + chr(92) + "cubemaps" + chr(92) + "bronze_e.dds"
#: The scan of old bronze over all of its metal, and how many units one repeat covers.
METAL, REPEAT = "Metal017", 460
FINE = [[[-150, -150, 180], [-10, -55, 350]], [[-370, -960, -1340], [-20, -650, -1090]]]
PARTS = {
    "room": {"base": 2.0, "detail": .8, "triangles": 16000, "texture": 4096, "fine": []},
    "figure": {"base": 3.0, "detail": 1.75, "triangles": 56000, "texture": 4096, "fine": FINE},
}


def metal_map(work):
    """Save the scan's light and dark (half of it being 1) and its height as one picture for the bake; its path."""
    tone = evenly_lit(METAL).mean(-1)
    tone = (1 + (tone / tone.mean() - 1) * 1.6).clip(.3) ** 2.2 / 2
    height = np.clip(.5 + scan(METAL)[1] / 6, 0, 1)
    path = work / "metal.png"
    Image.fromarray((np.clip(np.dstack([tone, height, height]), 0, 1) * 255).astype(np.uint8)).save(path)
    return path


def sculpt_and_bake(name, blender, work, keep):
    """Mesh one part at both resolutions (or `keep` the last meshes) and bake it into `work/<name>`."""
    plan, out = PARTS[name], work / name
    out.mkdir(parents=True, exist_ok=True)
    meshes = []
    for kind in ("base", "detail"):
        meshes.append(str(work / f"{name}_{kind}.npz"))
        if not (keep and Path(meshes[-1]).exists()):
            subprocess.run([sys.executable, str(SOURCE / "sculpt/preview.py"), name, meshes[-1], str(plan[kind])],
                           check=True, **POPEN_FLAGS)
    subprocess.run([str(blender), "--background", "--factory-startup", "--python-exit-code", "1", "--python",
                    str(SOURCE.parent / "bake_blender.py"), "--", *meshes, str(out), str(plan["triangles"]),
                    str(plan["texture"]), json.dumps(plan["fine"]), "bronze", "0", str(metal_map(work)), str(REPEAT)], check=True, **POPEN_FLAGS)


def part_textures(name, baked):
    """{path: DDS bytes} of one part: color, normal with gloss in alpha, and the reflection mask."""
    gloss = Image.open(baked / "gloss.png").convert("L")
    normal = Image.open(baked / "normal.png").convert("RGB")
    shine = gloss.point(lambda v: min(254, int(20 + v * 1.1)))
    normal.putalpha(shine)
    mask = gloss.point(lambda v: min(255, int(v * .8))).resize((gloss.width // 2,) * 2)
    return {TEX_DIR / f"{name}.dds": encode_dds(Image.open(baked / "color.png").convert("RGB")),
            TEX_DIR / f"{name}_n.dds": encode_dds(normal), TEX_DIR / f"{name}_m.dds": encode_dds(mask)}


def wall_shapes(raw):
    """The piece of approach wall inside the statue's own model, in the harbor wall's masonry."""
    model = Model()
    model.add("90_5", wall.roughened(read_shell(raw).on("90_5")).rows(50))
    return build_shapes(wall.FAMILY, "hunding_wall", thinned(model.joined()))[""]


def assemble(work, archive):
    """Every loose file of the statue from the baked parts, over the converted NIF's collision."""
    files, shapes = skin_files(wall.FAMILY, {"90_5"}), []
    for name in PARTS:
        files.update(part_textures(name, work / name))
        payload = corner_payload(np.load(work / name / "mesh.npz")["corners"])
        shader = lighting(TEX_DIR, name, False, 45.0, 1.1, CUBEMAP, .8)
        shapes.append(build_shape(f"hunding_{name}", payload, shader))
        print(f"{name}: {len(payload['tris']):,} triangles, {len(payload['verts']):,} vertices")
    for rel, raw in model_references(archive, ["hunding"]).items():
        files[Path(rel)] = replace_geometry(raw, shapes + wall_shapes(raw))
    return files


def main():
    """Rebuild the statue, or only some of its parts."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--blender", default=BLENDER, type=Path, help="Blender executable")
    parser.add_argument("--archive", default=ARCHIVE, type=Path, help="Converted Redguard.bsa")
    parser.add_argument("--output", default=OUTPUT, type=Path, help="Loose mod directory")
    parser.add_argument("--work", default=WORK, type=Path, help="Scratch directory for meshes and bakes")
    parser.add_argument("--parts", nargs="*", default=list(PARTS), choices=list(PARTS),
                        help="Parts to sculpt again; none only repacks the last bake")
    parser.add_argument("--keep-sculpt", action="store_true", help="Bake the last sculpts again instead of sculpting")
    args = parser.parse_args()
    for name in args.parts:
        sculpt_and_bake(name, args.blender, args.work, args.keep_sculpt)
    files = assemble(args.work, args.archive)
    publish(args.output, files, ["hunding"])
    print(f"Wrote {len(files)} loose Hunding files to {args.output}")


if __name__ == "__main__":
    main()
