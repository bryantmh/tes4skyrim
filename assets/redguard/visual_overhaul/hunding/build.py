"""Build the work-in-progress Hunding statue and approach wall in scratch space."""
import argparse
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from PIL import Image

SOURCE = Path(__file__).resolve().parent
ROOT = SOURCE.parents[3]
sys.path[:0] = [str(ROOT), str(SOURCE.parent)]

from asset_convert.texture.image_transcode import encode_dds
from nif_export import build_shape, lighting, replace_geometry
from overhaul_build import ARCHIVE, blender_geometry, model_references, publish

BLEND = SOURCE / "Hunding Statue.blend"
OUTPUT = ROOT / "temp/redguard-hunding/wip"
MODELS = ("hunding", "hundwl01")
TEX_DIR = Path("textures/redguard/hunding_overhaul")
SURFACES = {
    "bronze": (True, 24.0, .78),
    "gilt": (False, 30.0, .83),
    "basalt": (False, 10.0, .27),
    "sandstone": (False, 8.0, .20),
    "terracotta": (False, 8.0, .23),
}


def build_model(key, groups, raw):
    """Apply Skyrim lighting and preserve the original collision exactly."""
    shapes = []
    for material, parts in groups.items():
        for index, mesh in enumerate(parts):
            shader = lighting(TEX_DIR, material, *SURFACES[material])
            shapes.append(build_shape(f"{key}_{material}_{index}", mesh, shader))
    print(f"{key} · {sum(s.data.num_triangles for s in shapes):,} triangles in {len(shapes)} shapes")
    return replace_geometry(raw, shapes)


def build_files(blender, blend, archive, scratch):
    """Build both NIFs and all packed texture maps before publishing."""
    geometry = blender_geometry(blender, blend, SOURCE / "export_blender.py", scratch)
    if set(geometry) != set(MODELS):
        raise ValueError("Both Hunding models are required")
    result = {Path(rel): build_model(Path(rel).stem, geometry[Path(rel).stem], raw)
              for rel, raw in sorted(model_references(archive, MODELS).items())}
    for material in SURFACES:
        for suffix in ("", "_n"):
            name = material + suffix
            with Image.open(scratch / (name + ".png")) as img:
                result[TEX_DIR / (name + ".dds")] = encode_dds(img)
    return result


def main():
    """Write the Hunding files to the work-in-progress staging folder."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--blender", default="blender", help="Blender executable")
    parser.add_argument("--blend", type=Path, default=BLEND, help="Source Blender file")
    parser.add_argument("--archive", default=ARCHIVE, type=Path, help="Converted Redguard.bsa")
    parser.add_argument("--output", default=OUTPUT, type=Path, help="Loose mod directory")
    args = parser.parse_args()
    with TemporaryDirectory(prefix="redguard-hunding-") as scratch:
        files = build_files(args.blender, args.blend, args.archive, Path(scratch))
    publish(args.output, files, MODELS)
    print(f"Wrote {len(files)} loose Hunding assets to {args.output}")


if __name__ == "__main__":
    main()
