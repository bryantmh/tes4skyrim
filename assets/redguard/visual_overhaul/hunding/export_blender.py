"""Export the two local-origin Hunding collections and their packed maps."""
import json
from pathlib import Path
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from blender_mesh import mesh_groups

SCENE = "Redguard · Hunding game meshes"
MODELS = ("hunding", "hundwl01")
MATERIALS = ("bronze", "gilt", "basalt", "sandstone", "terracotta")
LOOSE_MAPS = tuple(key + suffix + ".png" for key in MATERIALS for suffix in ("", "_n"))


def make_bvh(groups):
    """Create a local raycast from the exact triangles going into a NIF."""
    verts, tris = [], []
    for parts in groups.values():
        for mesh in parts:
            offset = len(verts)
            verts.extend(Vector(v[:3]) for v in mesh["verts"])
            tris.extend(tuple(i + offset for i in tri) for tri in mesh["tris"])
    return BVHTree.FromPolygons(verts, tris, all_triangles=True)


def check_room(statue):
    """Check the hidden room floor, ceiling, and the walk-in doorway height."""
    for x in (-133, -78, -26):
        point = Vector((x, -76, -160))
        floor = statue.ray_cast(point, Vector((0, 0, -1)), 120)[0]
        ceiling = statue.ray_cast(point, Vector((0, 0, 1)), 240)[0]
        if floor is None or abs(floor.z + 268) > .1:
            raise ValueError(f"Missing walkable floor inside the talisman chamber at x={x}")
        if ceiling is None or abs(ceiling.z - 60) > .1:
            raise ValueError(f"Missing interior roof above the talisman chamber at x={x}")
    door = statue.ray_cast(Vector((0, 73, -158)), Vector((0, 0, 1)), 120)[0]
    if door is None or not -86 <= door.z <= -82:
        raise ValueError("The restored doorway must retain its original headroom")
    for direction, expected in ((-1, -55.87), (1, 45.6)):
        jamb = statue.ray_cast(Vector((0, 70, -158)), Vector((direction, 0, 0)), 64)[0]
        if jamb is None or abs(jamb.x - expected) > .15:
            raise ValueError("The talisman doorway returns must meet the chamber lining")


def check_approach(models):
    """Verify the rendered walk seam and a clear sightline to the pickup."""
    statue, wall = [make_bvh(models[key]) for key in MODELS]
    for y in (695, 790, 925):
        for x, bvh, map_point in (
            (53.5, statue, lambda x, y: (x, y)),
            (54.5, wall, lambda x, y: (818 - y, x - 1005)),
        ):
            px, py = map_point(x, y)
            z = -268 if bvh is statue else 118
            hit = bvh.ray_cast(Vector((px, py, z + 12)), Vector((0, 0, -1)), 20)[0]
            if hit is None or abs(hit.z - z) > .1:
                raise ValueError(f"Hunding's walkway seam is obstructed near {(x, y)}")
    check_room(statue)
    pickup = Vector((-78, -131, -163))
    sight = Vector((0, 160, -163))
    ray = pickup - sight
    if statue.ray_cast(sight, ray.normalized(), ray.length)[0] is not None:
        raise ValueError("New render geometry obstructs the talisman sightline")


def main(output):
    """Write two game model payloads and copy the packed source texture bytes."""
    scene = bpy.data.scenes[SCENE]
    with bpy.context.temp_override(scene=scene, view_layer=scene.view_layers[0]):
        graph = bpy.context.evaluated_depsgraph_get()
        models = {key: mesh_groups(scene.collection.children[key], graph) for key in MODELS}
    check_approach(models)
    (output / "geometry.json").write_text(json.dumps(models, separators=(",", ":")))
    for name in LOOSE_MAPS:
        img = bpy.data.images[name]
        if img.packed_file is None:
            raise ValueError(f"Pack {name} into the Blender file before export")
        (output / name).write_bytes(img.packed_file.data)


if __name__ == "__main__":
    main(Path(sys.argv[sys.argv.index("--") + 1]))
