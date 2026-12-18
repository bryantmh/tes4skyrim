"""Rebuild the palm assets from Blender and the converted Redguard archive."""
import argparse
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from PIL import Image

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent)]

from asset_convert.texture.image_transcode import encode_dds
from nif_export import build_shape, lighting, replace_geometry
from overhaul_build import ARCHIVE, OUTPUT, blender_geometry, model_references, publish

BLEND = SOURCE / "Redguard Palms.blend"
MODELS = ("palmtr01", "palmtr02", "palmtr03", "palmtr04")
TEX_DIR = Path("textures/redguard/palm_remodel")
MAPS = ("bark", "bark_n", "foliage", "foliage_n")


def palm_shape(key, mesh):
    """Apply the palm material profile to one mesh."""
    leaf = key == "foliage"
    shader = lighting(TEX_DIR, key, leaf, 22.0 if leaf else 10.0, .62 if leaf else .35)
    return build_shape(key, mesh, shader)


def build_files(blender, archive, scratch):
    """Build the palm loose files in memory before touching an existing output."""
    geometry = blender_geometry(blender, BLEND, SOURCE / "export_blender.py", scratch)
    if set(geometry) != set(MODELS):
        raise ValueError("Blender variants and palm model names differ")
    shapes = {name: [palm_shape(key, mesh) for key, mesh in parts.items()]
              for name, parts in geometry.items()}
    files = {Path(rel): replace_geometry(raw, shapes[Path(rel).stem])
             for rel, raw in model_references(archive, MODELS).items()}
    for name in MAPS:
        with Image.open(scratch / (name + ".png")) as img:
            files[TEX_DIR / (name + ".dds")] = encode_dds(img)
    return files


def main():
    """Export the committed palm source as loose meshes and textures."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--blender", default="blender", help="Blender executable")
    parser.add_argument("--archive", type=Path, default=ARCHIVE, help="Converted Redguard.bsa")
    parser.add_argument("--output", type=Path, default=OUTPUT, help="Loose mod directory")
    args = parser.parse_args()
    with TemporaryDirectory(prefix="redguard-palms-") as scratch:
        files = build_files(args.blender, args.archive, Path(scratch))
    publish(args.output, files, MODELS)
    print(f"Wrote {len(files)} loose palm assets to {args.output}")


if __name__ == "__main__":
    main()
