"""Export the game-space harbor boats and their packed textures from Blender."""
import json
from pathlib import Path
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from blender_mesh import mesh_groups

SCENE = "Redguard · Boat game meshes"
MODELS = ("boat3up", "boat4up", "boat5")


def deck_bvh(groups):
    """Build a raycast mesh of walkable materials and the cargo cover."""
    verts, tris = [], []
    for mat, parts in groups.items():
        if mat not in {"oak", "oak_dark", "oak_bleach", "tar", "tarp"}:
            continue
        for mesh in parts:
            shift = len(verts)
            verts.extend(Vector(v[:3]) for v in mesh["verts"])
            tris.extend(tuple(i + shift for i in tri) for tri in mesh["tris"])
    return BVHTree.FromPolygons(verts, tris, all_triangles=True)


def check_decks(models):
    """Confirm that decks, the canvas cover, and the aft stair stay in their reference envelope."""
    checks = {
        "boat3up": [((45, 3, 178), 144, 176), ((19, -450, 241), 173, 205)],
        "boat4up": [((56, 119, 152), 119, 123), ((0, 544, 276), 221, 248), ((28, 720, 335), 302, 316)],
        "boat5": [((56, 119, 152), 119, 123), ((0, 544, 276), 221, 248), ((28, 720, 335), 302, 316)],
    }
    for name, stations in checks.items():
        bvh = deck_bvh(models[name])
        for point, low, high in stations:
            hit = bvh.ray_cast(Vector(point), Vector((0, 0, -1)), 70)[0]
            if hit is None or not low <= hit.z <= high:
                raise ValueError(f"{name} deck station {point} is outside the reference height range: {hit}")


def main(output):
    """Write game meshes and unpack each of the materials used by them."""
    scene = bpy.data.scenes[SCENE]
    with bpy.context.temp_override(scene=scene, view_layer=scene.view_layers[0]):
        graph = bpy.context.evaluated_depsgraph_get()
        models = {key: mesh_groups(scene.collection.children[key], graph) for key in MODELS}
    check_decks(models)
    (output / "geometry.json").write_text(json.dumps(models, separators=(",", ":")))
    for material in sorted({key for model in models.values() for key in model}):
        for suffix in ("", "_n"):
            name = material + suffix + ".png"
            image = bpy.data.images[name]
            if image.packed_file is None:
                raise ValueError(f"Pack {name} before exporting the boat")
            (output / name).write_bytes(image.packed_file.data)


if __name__ == "__main__":
    main(Path(sys.argv[sys.argv.index("--") + 1]))
