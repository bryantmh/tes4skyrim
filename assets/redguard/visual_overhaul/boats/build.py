"""Build the covered skiff and painted cutters as loose Skyrim overrides."""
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

BLEND = SOURCE / "Harbor Boats.blend"
MODELS = ("boat3up", "boat4up", "boat5")
TEX_DIR = Path("textures/redguard/harbor_boats")
SURFACES = {
    "oak": (False, 12.0, .34),
    "oak_dark": (False, 11.0, .29),
    "oak_bleach": (False, 10.0, .28),
    "tar": (False, 9.0, .24),
    "ocher": (False, 13.0, .30),
    "red": (False, 13.0, .31),
    "green": (False, 13.0, .31),
    "blue": (False, 13.0, .28),
    "tarp": (True, 7.0, .19),
    "canvas": (True, 8.0, .22),
    "stripe": (True, 8.0, .22),
    "hemp": (False, 8.0, .22),
    "bronze": (False, 25.0, .65),
    "skiff_hull": (False, 11.0, .30),
    "skiff_rudder": (False, 12.0, .29),
    "skiff_sail": (True, 8.0, .20),
}


def build_shapes(key, groups):
    """Apply the Skyrim material profiles to one Blender hull."""
    shapes = []
    for material, parts in groups.items():
        for index, mesh in enumerate(parts):
            shader = lighting(TEX_DIR, material, *SURFACES[material])
            shapes.append(build_shape(f"{key}_{material}_{index}", mesh, shader))
    print(f"{key} · {sum(s.data.num_triangles for s in shapes):,} triangles in {len(shapes)} shapes")
    return shapes


def build_files(blender, blend, archive, scratch):
    """Build every boat NIF path and their material maps before publishing."""
    geometry = blender_geometry(blender, blend, SOURCE / "export_blender.py", scratch)
    if set(geometry) != set(MODELS):
        raise ValueError("All three boat models are required")
    shapes = {key: build_shapes(key, data) for key, data in geometry.items()}
    result = {Path(rel): replace_geometry(raw, shapes[Path(rel).stem])
              for rel, raw in sorted(model_references(archive, MODELS).items())}
    used_materials = {material for model in geometry.values() for material in model}
    for material in sorted(used_materials):
        for suffix in ("", "_n"):
            name = material + suffix
            with Image.open(scratch / (name + ".png")) as img:
                result[TEX_DIR / (name + ".dds")] = encode_dds(img)
    return result


def main():
    """Write only the harbor boat files into the loose visual overhaul."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--blender", default="blender", help="Blender executable")
    parser.add_argument("--blend", type=Path, default=BLEND, help="Source Blender file")
    parser.add_argument("--archive", default=ARCHIVE, type=Path, help="Converted Redguard.bsa")
    parser.add_argument("--output", default=OUTPUT, type=Path, help="Loose mod directory")
    args = parser.parse_args()
    with TemporaryDirectory(prefix="redguard-boats-") as scratch:
        files = build_files(args.blender, args.blend, args.archive, Path(scratch))
    publish(args.output, files, MODELS)
    print(f"Wrote {len(files)} loose boat assets to {args.output}")


if __name__ == "__main__":
    main()
