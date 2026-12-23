"""Blender side of a remodel: bake how open to the sky each triangle corner is.

Run: blender -b -P ao_blender.py -- <in.npz> <out.npz>
The input holds `<model>` arrays of corner positions (n,3,3) and `<model>.reach` distances; the output the same names,
(n,3) amounts from 0 (closed in) to 1 (open).
"""
import sys

import bpy
import numpy as np


def bake_open(corners, reach):
    """Ambient occlusion within `reach` at every corner of the triangle soup `corners`."""
    count = len(corners)
    mesh = bpy.data.meshes.new("soup")
    mesh.vertices.add(count * 3)
    mesh.vertices.foreach_set("co", corners.astype(np.float32).ravel())
    mesh.loops.add(count * 3)
    mesh.loops.foreach_set("vertex_index", np.arange(count * 3))
    mesh.polygons.add(count)
    mesh.polygons.foreach_set("loop_start", np.arange(0, count * 3, 3))
    mesh.update(calc_edges=True)
    mesh.color_attributes.active_color = mesh.color_attributes.new("open", "FLOAT_COLOR", "CORNER")
    mesh.materials.append(bpy.data.materials.new("plain"))
    obj = bpy.data.objects.new("soup", mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.context.scene.world.light_settings.distance = reach
    bpy.ops.object.bake(type="AO", target="VERTEX_COLORS")
    out = np.empty(count * 12, np.float32)
    mesh.color_attributes["open"].data.foreach_get("color", out)
    bpy.data.objects.remove(obj)
    return out.reshape(count, 3, 4)[:, :, 0]


def main(source, target):
    """Bake every model in `source`."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.world = bpy.data.worlds.new("sky")
    scene.render.engine, scene.cycles.samples = "CYCLES", 48
    jobs = np.load(source)
    np.savez(target, **{name: bake_open(jobs[name], float(jobs[name + ".reach"]))
                        for name in jobs.files if not name.endswith(".reach")})


if __name__ == "__main__":
    main(*sys.argv[sys.argv.index("--") + 1:])
