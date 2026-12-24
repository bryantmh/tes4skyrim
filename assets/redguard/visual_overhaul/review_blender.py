"""Blender side of `review.py`: render the unpacked source and remodel from the same views in the same light.

Run: blender -b -P review_blender.py -- <folder holding plan.json>
Writes old_<view>.png and new_<view>.png with clear backgrounds.
"""
import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector
import numpy as np


def picture(tree, path, data=False, sharp=False):
    """An image node's color output."""
    node = tree.nodes.new("ShaderNodeTexImage")
    node.image = bpy.data.images.load(str(path), check_existing=True)
    node.image.colorspace_settings.name = "Non-Color" if data else "sRGB"
    node.interpolation = "Closest" if sharp else "Linear"
    return node.outputs[0]


def bend_normal(tree, path, surface):
    """Feed a Skyrim normal map (green down) into the surface shader, and its gloss into the roughness."""
    split, join = tree.nodes.new("ShaderNodeSeparateColor"), tree.nodes.new("ShaderNodeCombineColor")
    turn, bump = tree.nodes.new("ShaderNodeInvert"), tree.nodes.new("ShaderNodeNormalMap")
    tree.links.new(picture(tree, path, data=True), split.inputs[0])
    tree.links.new(split.outputs[1], turn.inputs["Color"])
    for source, target in ((split.outputs[0], 0), (turn.outputs[0], 1), (split.outputs[2], 2)):
        tree.links.new(source, join.inputs[target])
    tree.links.new(join.outputs[0], bump.inputs["Color"])
    tree.links.new(bump.outputs[0], surface.inputs["Normal"])
    rough = tree.nodes.new("ShaderNodeMapRange")
    rough.inputs[3].default_value, rough.inputs[4].default_value = .9, .35
    tree.links.new(picture(tree, path.with_name(path.stem + "_gloss.png"), data=True), rough.inputs[0])
    tree.links.new(rough.outputs[0], surface.inputs["Roughness"])


def material(folder, shape, painted):
    """The shape's textures, tinted by its vertex colors when it has them."""
    made = bpy.data.materials.new(shape["color"])
    made.use_nodes, made.use_backface_culling = True, not shape["both_sides"]
    tree = made.node_tree
    surface = tree.nodes["Principled BSDF"]
    surface.inputs["Roughness"].default_value = .85
    color = picture(tree, folder / f"{shape['color']}.png", sharp=not shape["normal"])
    if color.node.image.depth == 32:
        solid = tree.nodes.new("ShaderNodeMath")
        solid.operation, solid.inputs[1].default_value = "GREATER_THAN", .43
        tree.links.new(color.node.outputs[1], solid.inputs[0])
        tree.links.new(solid.outputs[0], surface.inputs["Alpha"])
    elif shape["solid"] < 1:
        surface.inputs["Alpha"].default_value = shape["solid"]
    if painted:
        tint, mix = tree.nodes.new("ShaderNodeVertexColor"), tree.nodes.new("ShaderNodeMixRGB")
        tint.layer_name, mix.blend_type, mix.inputs[0].default_value = "tint", "MULTIPLY", 1.0
        tree.links.new(color, mix.inputs[1])
        tree.links.new(tint.outputs[0], mix.inputs[2])
        color = mix.outputs[0]
    tree.links.new(color, surface.inputs[0])
    if shape["normal"]:
        bend_normal(tree, folder / f"{shape['normal']}.png", surface)
    return made


def add_shape(folder, shape):
    """Add one unpacked shape to the scene."""
    data = np.load(folder / shape["file"])
    points, tris = data["points"], data["tris"]
    mesh = bpy.data.meshes.new(shape["file"])
    mesh.from_pydata(points.tolist(), [], tris.tolist())
    index = np.empty(len(mesh.loops), np.int32)
    mesh.loops.foreach_get("vertex_index", index)
    uv = data["uv"][index]
    mesh.uv_layers.new().data.foreach_set("uv", np.column_stack([uv[:, 0], 1 - uv[:, 1]]).astype(np.float32).ravel())
    if "colors" in data.files:
        layer = mesh.color_attributes.new("tint", "FLOAT_COLOR", "POINT")
        linear = np.column_stack([data["colors"][:, :3] ** 2.2, np.ones(len(points))])
        layer.data.foreach_set("color", linear.astype(np.float32).ravel())
    if shape["normal"]:
        mesh.shade_smooth()
        mesh.normals_split_custom_set_from_vertices(data["normals"].tolist())
    mesh.materials.append(material(folder, shape, "colors" in data.files))
    made = bpy.data.objects.new(shape["file"], mesh)
    bpy.context.scene.collection.objects.link(made)
    return made, points


def light_scene():
    """A sun, a sky and a camera; returns (sun, camera)."""
    scene = bpy.context.scene
    scene.world = bpy.data.worlds.new("sky")
    scene.world.use_nodes = True
    sky = scene.world.node_tree.nodes["Background"]
    sky.inputs[0].default_value, sky.inputs[1].default_value = (.55, .62, .72, 1), .9
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
    sun.data.energy, sun.data.color = 3.6, (1, .94, .85)
    camera = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
    camera.data.lens, camera.data.clip_end = 85, 90000
    for item in (sun, camera):
        scene.collection.objects.link(item)
    scene.camera = camera
    scene.render.engine, scene.eevee.taa_render_samples = "BLENDER_EEVEE_NEXT", 24
    scene.render.film_transparent = True
    scene.view_settings.view_transform = "Standard"
    return sun, camera


def main(folder):
    """Render every view of both models."""
    folder = Path(folder)
    plan = json.loads((folder / "plan.json").read_text())
    bpy.ops.wm.read_factory_settings(use_empty=True)
    shown = {tag: [add_shape(folder, shape) for shape in plan[tag]] for tag in ("old", "new")}
    spots = np.concatenate([points for _, points in shown["old"]])
    middle = (spots.min(0) + spots.max(0)) / 2
    size = np.linalg.norm(np.ptp(spots, axis=0)) * .95
    if plan["focus"]:
        middle, size = plan["focus"][:3], plan["focus"][3]
    sun, camera = light_scene()
    if plan.get("inside"):
        size, camera.data.lens, sun.data.use_shadow = 0, 20, False
    scene = bpy.context.scene
    scene.render.resolution_x = scene.render.resolution_y = plan["size"]
    for i, (yaw, pitch) in enumerate(plan["views"]):
        turn, tilt = math.radians(yaw), math.radians(pitch)
        way = Vector((-math.sin(turn) * math.cos(tilt), -math.cos(turn) * math.cos(tilt), math.sin(tilt)))
        camera.location = Vector(middle) + way * size * 2.35
        camera.rotation_euler = (-way).to_track_quat("-Z", "Y").to_euler()
        sun.rotation_euler = (.85, 0, -turn - .75)
        for tag, items in shown.items():
            for other, others in shown.items():
                for made, _ in others:
                    made.hide_render = other != tag
            scene.render.filepath = str(folder / f"{tag}_{i}.png")
            bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1])
