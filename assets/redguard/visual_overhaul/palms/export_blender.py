"""Extract editable palm meshes and packed maps from the Blender source."""
import json
from pathlib import Path
import sys

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from blender_mesh import game_geometry

GALLERY_SOURCE = "Redguard · Game meshes (local origins)"
MAPS = ("bark.png", "bark_n.png", "foliage.png", "foliage_n.png")


def extract_collection(collection, depsgraph):
    """Export the evaluated trunk and canopy at their authored local origins."""
    objects = sorted(collection.objects, key=lambda ob: ob.name, reverse=True)
    if [ob.name.rsplit(" ", 1)[-1] for ob in objects] != ["trunk", "canopy"]:
        raise ValueError(f"{collection.name} must contain its canopy and trunk")
    result = {}
    for key, obj in zip(("bark", "foliage"), objects):
        if not obj.matrix_basis.is_identity:
            raise ValueError(f"Apply local transforms before exporting {obj.name}")
        result[key] = game_geometry(obj.evaluated_get(depsgraph))
    return result


def main(output):
    """Write mesh corner data and copy the packed image bytes without transcoding."""
    scene = bpy.data.scenes[GALLERY_SOURCE]
    with bpy.context.temp_override(scene=scene, view_layer=scene.view_layers[0]):
        depsgraph = bpy.context.evaluated_depsgraph_get()
        meshes = {coll.name: extract_collection(coll, depsgraph) for coll in scene.collection.children}
    (output / "geometry.json").write_text(json.dumps(meshes, separators=(",", ":")))
    for name in MAPS:
        img = bpy.data.images[name]
        if img.packed_file is None:
            raise ValueError(f"Pack {name} into the Blender file before exporting")
        (output / name).write_bytes(img.packed_file.data)


if __name__ == "__main__":
    main(Path(sys.argv[sys.argv.index("--") + 1]))
