"""Blender side of the grass: clumps of scanned plants, each seen from the side as the picture of one card.

Run: blender -b -P render_blender.py -- <job.json>
The job: {"side": pixels, "out": folder, "plants": {key: {"model", "color", "dry", "alpha": files, "parts", "half", "foot",
"top", "dryness", "count", "tall", "seed"}}}. Writes <out>/<key>_<0 to 3>.npy: (side, side, 4) linear color and coverage, foot first.
See: docs/commentary/tes4_export_redguard.md#grass
"""
import json
from pathlib import Path
import sys

import bpy
from mathutils import Matrix
import numpy as np

SAMPLES = 40
#: Share of the light that goes through a leaf, of the sky's light the sun adds, and how far out clumps stand in depth.
THROUGH, SUN, DEEP = .4, 1.6, .55
#: The darkest and lightest a blade may be, as shares of the scan's color: from the side they all take the same light.
BLADES = .3, 1.7
#: Share of a card's half width that a clump may fill.
FILL = .97


def scene_for(side):
    """An empty scene lit by an even sky and a high sun, seen by an orthographic camera along +y."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine, scene.cycles.device = "CYCLES", "CPU"
    scene.cycles.samples, scene.cycles.use_denoising = SAMPLES, False
    scene.cycles.max_bounces, scene.cycles.transparent_max_bounces = 5, 24
    scene.render.film_transparent = True
    scene.render.resolution_x = scene.render.resolution_y = side
    scene.render.image_settings.file_format, scene.render.image_settings.color_depth = "OPEN_EXR", "32"
    scene.world = bpy.data.worlds.new("sky")
    scene.world.use_nodes = True
    scene.world.node_tree.nodes["Background"].inputs[0].default_value = (1, 1, 1, 1)
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
    sun.data.energy, sun.data.angle, sun.rotation_euler = SUN, .6, (.5, .25, 0)
    camera = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
    camera.data.type, camera.rotation_euler = "ORTHO", (np.pi / 2, 0, 0)
    camera.data.sensor_fit, camera.data.clip_end = "HORIZONTAL", 1000
    for one in (sun, camera):
        scene.collection.objects.link(one)
    scene.camera = camera
    return scene


def picture(nodes, path, space):
    """A texture node of an image file."""
    node = nodes.new("ShaderNodeTexImage")
    node.image = bpy.data.images.load(path)
    node.image.colorspace_settings.name = space
    return node


def blade_color(plant, nodes, links):
    """The socket of the scan's colors, `dryness` of them its dry ones, with a shade of its own for each blade."""
    color = picture(nodes, plant["color"], "sRGB").outputs[0]
    if plant["dry"]:
        mix = nodes.new("ShaderNodeMixRGB")
        mix.inputs[0].default_value = plant["dryness"]
        links.new(color, mix.inputs[1])
        links.new(picture(nodes, plant["dry"], "sRGB").outputs[0], mix.inputs[2])
        color = mix.outputs[0]
    shade, tone = nodes.new("ShaderNodeMapRange"), nodes.new("ShaderNodeVectorMath")
    links.new(nodes.new("ShaderNodeNewGeometry").outputs["Random Per Island"], shade.inputs["Value"])
    shade.inputs["To Min"].default_value, shade.inputs["To Max"].default_value = BLADES
    tone.operation = "SCALE"
    links.new(color, tone.inputs[0])
    links.new(shade.outputs[0], tone.inputs["Scale"])
    return tone.outputs[0]


def leaf_material(plant):
    """A two-sided leaf of the scan's colors, `dryness` of them its dry ones, each blade its own shade, that light shines through."""
    made = bpy.data.materials.new("leaf")
    made.use_nodes = True
    nodes, links = made.node_tree.nodes, made.node_tree.links
    nodes.clear()

    color = blade_color(plant, nodes, links)
    face, through, both = (nodes.new(f"ShaderNode{kind}") for kind in ("BsdfDiffuse", "BsdfTranslucent", "MixShader"))
    both.inputs[0].default_value = THROUGH
    for shader, slot in ((face, 1), (through, 2)):
        links.new(color, shader.inputs[0])
        links.new(shader.outputs[0], both.inputs[slot])
    shown = both.outputs[0]
    if plant["alpha"]:
        cut, clear, seen = nodes.new("ShaderNodeMath"), nodes.new("ShaderNodeBsdfTransparent"), nodes.new("ShaderNodeMixShader")
        cut.operation, cut.inputs[1].default_value = "GREATER_THAN", .5
        links.new(picture(nodes, plant["alpha"], "Non-Color").outputs[0], cut.inputs[0])
        links.new(cut.outputs[0], seen.inputs[0])
        links.new(clear.outputs[0], seen.inputs[1])
        links.new(shown, seen.inputs[2])
        shown = seen.outputs[0]
    links.new(shown, nodes.new("ShaderNodeOutputMaterial").inputs[0])
    return made


def parts_of(plant):
    """[(mesh, its points)] of the scan's parts whose names end in one that the plant wants, each on its own foot."""
    bpy.ops.import_scene.gltf(filepath=plant["model"])
    material, out = leaf_material(plant), []
    for one in [one for one in bpy.context.selected_objects if one.type == "MESH"]:
        if one.name.removesuffix("_LOD0").endswith(tuple(plant["parts"])):
            mesh = one.data.copy()
            mesh.materials.clear()
            mesh.materials.append(material)
            points = np.empty(len(mesh.vertices) * 3)
            mesh.vertices.foreach_get("co", points)
            points = points.reshape(-1, 3)
            mesh.transform(Matrix.Translation((0, 0, -points[:, 2].min())))
            out.append((mesh, points - (0, 0, points[:, 2].min())))
    for one in list(bpy.context.selected_objects):
        bpy.data.objects.remove(one)
    if len(out) != len(plant["parts"]):
        raise ValueError(f"{plant['model']} has {len(out)} of the parts {plant['parts']}")
    return out


def clump(plant, parts, rng):
    """New objects: `count` of the `parts`, the tallest near the middle, all within the card."""
    out, half, tall = [], plant["half"] * FILL, plant["top"] * FILL
    for i in range(plant["count"]):
        mesh, points = parts[rng.integers(len(parts))]
        turn, away = rng.uniform(0, 2 * np.pi), (i + rng.uniform(.1, .9)) / plant["count"] * 2 - 1
        across = points[:, 0] * np.cos(turn) - points[:, 1] * np.sin(turn)
        wanted = tall * rng.uniform(*plant["tall"]) * (1 - .45 * abs(away) ** 2)
        size = min(wanted / points[:, 2].max(), 2 * half / np.ptp(across))
        low, high = -half - across.min() * size, half - across.max() * size
        spot = np.clip(away * half * .8, low, high)
        one = bpy.data.objects.new("tuft", mesh)
        one.matrix_world = (Matrix.Translation((spot, rng.uniform(-DEEP, DEEP) * half, 0)) @ Matrix.Rotation(turn, 4, "Z")
                            @ Matrix.Scale(size, 4))
        bpy.context.scene.collection.objects.link(one)
        out.append(one)
    return out


def main():
    """Render every plant of the job."""
    job = json.loads(Path(sys.argv[sys.argv.index("--") + 1]).read_text("utf-8"))
    out = Path(job["out"])
    for key, plant in job["plants"].items():
        scene, rng = scene_for(job["side"]), np.random.default_rng(plant["seed"])
        parts, camera = parts_of(plant), scene.camera
        wide, tall = plant["half"] * 2, plant["top"] - plant["foot"]
        camera.data.ortho_scale = wide
        camera.location = (0, -50, (plant["top"] + plant["foot"]) / 2)
        scene.render.pixel_aspect_x, scene.render.pixel_aspect_y = (1, tall / wide) if tall >= wide else (wide / tall, 1)
        for view in range(4):
            tufts = clump(plant, parts, rng)
            scene.render.filepath = str(out / "view.exr")
            bpy.ops.render.render(write_still=True)
            image = bpy.data.images.load(scene.render.filepath)
            pixels = np.empty(job["side"] ** 2 * 4, np.float32)
            image.pixels.foreach_get(pixels)
            np.save(out / f"{key}_{view}.npy", pixels.reshape(job["side"], job["side"], 4))
            bpy.data.images.remove(image)
            for tuft in tufts:
                bpy.data.objects.remove(tuft)


main()
