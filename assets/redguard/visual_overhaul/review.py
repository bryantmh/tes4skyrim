"""Picture a remodel beside its source, from the shipped NIF and textures, and measure how well the outlines agree.

Run: python assets/redguard/visual_overhaul/review.py <model>... --out <folder> [--views 30:8,120:8,210:25]
     [--focus x,y,z,size] [--inside] [--size 900] [--only-new]
Writes <folder>/<model>.png: the source above, the remodel below, one column per yaw:pitch view.
"""
import argparse
import io
import json
from pathlib import Path, PureWindowsPath
import subprocess
import sys

import numpy as np
from PIL import Image

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[2]), str(SOURCE)]

from asset_convert.nif.sse_nif import NifFormat, read_nif
from asset_convert.sources import output_files
from asset_convert.sources.skyrim_assets import get_asset_bytes
from core.subprocess_flags import POPEN_FLAGS
from overhaul_build import ARCHIVE, OUTPUT, archive_files, model_references
from remodel import BLENDER, WORK


def shape_arrays(shape):
    """{array name: values} of one NiTriShape: points, triangles, uv, normals and vertex colors."""
    data = shape.data
    out = {"points": [(p.x, p.y, p.z) for p in data.vertices], "uv": [(t.u, t.v) for t in data.uv_sets[0]],
           "tris": [(t.v_1, t.v_2, t.v_3) for t in data.triangles]}
    if data.has_normals:
        out["normals"] = [(n.x, n.y, n.z) for n in data.normals]
    if data.has_vertex_colors:
        out["colors"] = [(c.r, c.g, c.b, 1.0) for c in data.vertex_colors]
    return {name: np.array(values) for name, values in out.items()}


def texture_bytes(path):
    """DDS bytes of a Data-relative texture: the overhaul's own file, else the converted archive's, else Skyrim's."""
    if output_files.exists(OUTPUT / path):
        return output_files.read_bytes(OUTPUT / path)
    return next(iter(archive_files(ARCHIVE, {path}).values()), None) or get_asset_bytes(path)


def save_texture(path, folder):
    """Save a texture as PNGs in `folder` once; its stem there."""
    stem = path.replace("/", "_")[:-4]
    if not (folder / f"{stem}.png").exists():
        with Image.open(io.BytesIO(texture_bytes(path))) as image:
            image.convert("RGBA" if image.mode == "RGBA" and image.getextrema()[3][0] < 100 else "RGB").save(folder / f"{stem}.png")
            if path.endswith("_n.dds"):
                image.convert("RGBA").getchannel("A").save(folder / f"{stem}_gloss.png")
    return stem


def unpack(raw, tag, folder):
    """Store a NIF's shapes for the renderer; a list of {file, color, normal, both_sides}."""
    shapes = []
    for i, shape in enumerate(b for b in read_nif(raw).blocks if isinstance(b, NifFormat.NiTriShape)):
        np.savez(folder / f"{tag}_{i}.npz", **shape_arrays(shape))
        shader = shape.bs_properties[0]
        names = [PureWindowsPath(t.decode()).as_posix().lower() for t in shader.texture_set.textures[:2]]
        shapes.append({"file": f"{tag}_{i}.npz", "color": save_texture(names[0], folder),
                       "normal": save_texture(names[1], folder) if tag == "new" and names[1] else None,
                       "both_sides": bool(shader.shader_flags_2.slsf_2_double_sided), "solid": float(shader.alpha)})
    return shapes


def overlap(first, second):
    """Shared share of two renders' outlines."""
    a, b = (np.asarray(image.getchannel("A")) > 127 for image in (first, second))
    return (a & b).sum() / max((a | b).sum(), 1)


def review(name, args):
    """Render one model's source and remodel and save the comparison."""
    folder = WORK / "review" / name
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("*"):
        old.unlink()
    rel, raw = sorted(model_references(ARCHIVE, [name]).items())[0]
    plan = {"old": unpack(raw, "old", folder), "new": unpack(output_files.read_bytes(OUTPUT / rel), "new", folder),
            "views": [[float(x) for x in view.split(":")] for view in args.views.split(",")],
            "focus": [float(x) for x in args.focus.split(",")] if args.focus else None, "size": args.size, "inside": args.inside}
    (folder / "plan.json").write_text(json.dumps(plan))
    subprocess.run([str(BLENDER), "--background", "--factory-startup", "--python-exit-code", "1", "--python",
                    str(SOURCE / "review_blender.py"), "--", str(folder)], check=True, stdout=subprocess.DEVNULL,
                   **POPEN_FLAGS)
    tags = ("new",) if args.only_new else ("old", "new")
    sheet = Image.new("RGB", (args.size * len(plan["views"]), args.size * len(tags)), (150, 165, 180))
    shares = []
    for i in range(len(plan["views"])):
        pair = {tag: Image.open(folder / f"{tag}_{i}.png").convert("RGBA") for tag in ("old", "new")}
        shares.append(overlap(pair["old"], pair["new"]))
        for row, tag in enumerate(tags):
            sheet.paste(pair[tag], (i * args.size, row * args.size), pair[tag])
    sheet.save(Path(args.out) / f"{name}.png")
    print(f"{name}: outlines overlap {', '.join(f'{share:.0%}' for share in shares)}", flush=True)


def main():
    """Review every named model."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("models", nargs="+")
    parser.add_argument("--out", default=str(WORK / "review"))
    parser.add_argument("--views", default="30:8,120:8,210:25", help="yaw:pitch pairs in degrees")
    parser.add_argument("--focus", help="x,y,z,size of a close-up instead of the whole model")
    parser.add_argument("--inside", action="store_true", help="Stand at the focus, in a room, and look out of it")
    parser.add_argument("--size", type=int, default=800, help="Pixels per picture side")
    parser.add_argument("--only-new", action="store_true", help="Leave the source out of the sheet")
    args = parser.parse_args()
    Path(args.out).mkdir(parents=True, exist_ok=True)
    for name in args.models:
        review(name, args)


if __name__ == "__main__":
    main()
