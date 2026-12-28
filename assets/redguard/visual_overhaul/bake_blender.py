"""Blender side of a cage sculpt: reduce the sculpt to a game mesh, unwrap it, and bake its maps from the full detail.

Run: blender -b -P bake_blender.py -- <base.npz> <detail.npz> <out folder> <triangles> <texture size> <fine boxes> <paint>
     [<mirrored> [<scan.png> <units>]]
The fine boxes, JSON [[low xyz, high xyz], ...], keep more triangles and texels. The scan (red: light and dark, half of it
being 1; green: height) is laid over the metal from all sides, once every `units`.
Writes low.blend, mesh.npz (corner positions, normals, uv), normal.png, color.png and gloss.png.
"""
import json
from pathlib import Path
import sys
import time

import bpy
import numpy as np

RAY, EXTRUDE, FINER = 22.0, 7.0, 1.7
ROCKY = ("swamp", "mossy", "bone", "cavestone", "oldbone", "clawstone", "darkstone", "greenstone", "palegreen", "jade", "barkear", "salamander", "blackheart", "unicorn", "sac")
#: {paint: darkest and lightest metal, cloth, gold, patina; patina in stains and crevices; what fills the cut lines}
PAINTS = {
    "bronze": ((.040, .017, .004), (.205, .092, .018), (.030, .012, .004), (.120, .053, .014), (.230, .108, .010),
               (.640, .345, .045), (.045, .058, .016), (.150, .165, .050), .45, .35, None),
    "dwarven": ((.040, .017, .004), (.170, .076, .013), (.030, .008, .004), (.110, .028, .012), (.250, .118, .016),
                (.620, .330, .048), (.014, .010, .005), (.058, .044, .020), .45, .62, (.007, .004, .002)),
    "demon": ((.022, .002, .002), (.105, .009, .005), (.016, .013, .012), (.075, .062, .054), (.200, .046, .006),
              (.560, .190, .030), (.005, .002, .001), (.026, .006, .003), .75, .60, (.006, .001, .001)),
    "iron": ((.017, .015, .014), (.050, .044, .040), (.020, .012, .008), (.060, .036, .022), (.125, .113, .102),
             (.300, .275, .250), (.026, .009, .003), (.100, .036, .012), .75, .55, (.006, .005, .004)),
    "swamp": ((.008, .007, .003), (.062, .048, .014), (.020, .004, .002), (.120, .032, .009), (.050, .040, .008),
              (.200, .155, .045), (.006, .009, .002), (.036, .044, .010), .80, .60, (.005, .004, .002)),
    "mossy": ((.006, .012, .007), (.085, .140, .092), (.002, .004, .003), (.020, .036, .024), (.050, .082, .055),
              (.270, .360, .280), (.004, .014, .010), (.022, .056, .040), .75, .50, (.003, .005, .004)),
    "palegreen": ((.080, .115, .083), (.215, .285, .220), (.024, .038, .026), (.070, .104, .074), (.165, .222, .170),
                  (.400, .480, .410), (.026, .046, .031), (.080, .120, .085), .65, .45, (.010, .015, .011)),
    "bone": ((.480, .405, .270), (.720, .655, .490), (.050, .022, .009), (.180, .088, .036), (.230, .082, .044),
             (.430, .215, .130), (.160, .115, .060), (.330, .265, .160), .35, .60, None),
    "oldbone": ((.215, .135, .066), (.440, .310, .180), (.036, .016, .007), (.130, .062, .026), (.110, .044, .020),
                (.250, .120, .064), (.060, .036, .016), (.150, .096, .046), .55, .75, None),
    "cavestone": ((.135, .105, .074), (.300, .245, .175), (.012, .016, .005), (.060, .070, .024), (.200, .160, .110),
                  (.440, .370, .270), (.014, .020, .006), (.070, .082, .030), .60, .70, (.010, .009, .005)),
    "greenstone": ((.034, .055, .037), (.105, .155, .108), (.012, .021, .014), (.040, .062, .045), (.140, .190, .145),
                   (.260, .325, .260), (.020, .035, .024), (.052, .082, .055), .65, .45, (.004, .006, .005)),
    "clawstone": ((.050, .026, .017), (.150, .098, .062), (.030, .012, .007), (.090, .036, .022), (.052, .011, .002),
                  (.310, .078, .007), (.060, .075, .052), (.180, .215, .160), .70, .35, (.012, .007, .004)),
    "oldbronze": ((.045, .019, .008), (.185, .084, .032), (.026, .014, .014), (.120, .058, .048), (.140, .080, .026),
                  (.430, .280, .105), (.030, .044, .030), (.095, .130, .085), .50, .45, (.006, .004, .003)),
    "dragon": ((.032, .036, .040), (.150, .158, .162), (.040, .005, .002), (.200, .026, .008), (.110, .100, .085),
               (.420, .390, .320), (.030, .035, .035), (.080, .090, .085), .50, .50, (.010, .010, .010)),
    "roast": ((.085, .022, .005), (.270, .082, .018), (.022, .022, .026), (.090, .088, .092), (.220, .080, .018),
              (.430, .190, .048), (.018, .009, .005), (.070, .028, .010), .55, .65, None),
    "barkear": ((.009, .004, .002), (.115, .043, .008), (.006, .003, .001), (.050, .018, .004), (.050, .046, .010),
                (.190, .120, .028), (.016, .018, .005), (.050, .052, .016), .45, .55, (.004, .003, .001)),
    "salamander": ((.230, .260, .480), (.380, .410, .660), (.085, .105, .155), (.150, .180, .250), (.010, .009, .012),
                   (.030, .026, .034), (.120, .130, .210), (.220, .240, .360), .30, .40, (.050, .058, .090)),
    "blackheart": ((.006, .006, .008), (.040, .040, .044), (.004, .005, .020), (.016, .018, .062), (.060, .064, .066),
                   (.210, .220, .215), (.006, .012, .008), (.022, .036, .024), .40, .40, (.002, .002, .004)),
    "unicorn": ((.300, .300, .295), (.560, .555, .550), (.110, .080, .050), (.260, .200, .130), (.500, .490, .480),
                (.720, .710, .690), (.170, .160, .145), (.340, .325, .300), .35, .60, (.150, .138, .120)),
    "sac": ((.230, .078, .042), (.430, .165, .092), (.120, .046, .022), (.220, .082, .040), (.200, .024, .018),
            (.360, .060, .040), (.200, .110, .042), (.330, .200, .085), .40, .40, (.100, .030, .018)),
    "jade": ((.006, .062, .022), (.030, .215, .060), (.004, .036, .016), (.014, .115, .040), (.060, .260, .050),
             (.200, .560, .120), (.003, .024, .012), (.010, .070, .030), .35, .55, (.002, .010, .006)),
    "darkstone": ((.020, .018, .016), (.078, .069, .058), (.060, .015, .004), (.200, .062, .018), (.080, .072, .062),
                  (.240, .220, .190), (.030, .018, .009), (.070, .045, .026), .60, .60, (.005, .004, .003)),
}


def add_mesh(name, data, colors=False):
    """A smooth-shaded object from saved vertices and quads, with the material amounts as a color attribute."""
    verts, quads = data["verts"], data["quads"]
    mesh = bpy.data.meshes.new(name)
    mesh.vertices.add(len(verts))
    mesh.vertices.foreach_set("co", verts.ravel())
    mesh.loops.add(quads.size)
    mesh.loops.foreach_set("vertex_index", quads.ravel())
    mesh.polygons.add(len(quads))
    mesh.polygons.foreach_set("loop_start", np.arange(0, quads.size, 4))
    mesh.update(calc_edges=True)
    mesh.shade_smooth()
    if colors:
        amounts = np.column_stack([data["material"], data["region"]]).astype(np.float32)
        layer = mesh.color_attributes.new("amounts", "FLOAT_COLOR", "POINT")
        layer.data.foreach_set("color", np.clip(amounts, 0, 1).ravel())
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def only(obj):
    """Make `obj` the sole selected, active object."""
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


def face_links(mesh):
    """(face pairs sharing an edge, that edge's index)."""
    owner = np.repeat(np.arange(len(mesh.polygons)), 3)
    edge = np.empty(len(mesh.loops), np.int32)
    mesh.loops.foreach_get("edge_index", edge)
    order = np.argsort(edge, kind="stable")
    same = edge[order][1:] == edge[order][:-1]
    return np.stack([owner[order][:-1][same], owner[order][1:][same]]), edge[order][1:][same]


def spread(values, pairs, rounds):
    """Average per-face `values` with their neighbors `rounds` times."""
    for _ in range(rounds):
        total = values.copy()
        np.add.at(total, pairs[0], values[pairs[1]])
        np.add.at(total, pairs[1], values[pairs[0]])
        values = total / np.maximum(np.linalg.norm(total, axis=1), 1e-9)[:, None]
    return values


def connected(labels, pairs):
    """Renumber `labels` so every connected patch of one label gets its own number."""
    patch = np.arange(len(labels))
    joined = pairs[:, labels[pairs[0]] == labels[pairs[1]]]
    while True:
        low = np.minimum(patch[joined[0]], patch[joined[1]])
        after = patch.copy()
        np.minimum.at(after, joined[0], low)
        np.minimum.at(after, joined[1], low)
        after = after[after]
        if (after == patch).all():
            return np.unique(patch, return_inverse=True)[1]
        patch = after


def charts(mesh, least=60):
    """A chart number per triangle: patches facing one way, with patches under `least` faces merged into a neighbor."""
    pairs, edges = face_links(mesh)
    normals = np.empty((len(mesh.polygons), 3))
    mesh.polygons.foreach_get("normal", normals.ravel())
    normals = spread(normals, pairs, 6)
    ways = np.vstack([np.eye(3), -np.eye(3)])
    label = connected((normals @ ways.T).argmax(1), pairs)
    for _ in range(40):
        size = np.bincount(label)
        a, b = label[pairs]
        way = np.stack([np.bincount(label, normals[:, i]) for i in range(3)], 1)
        way /= np.maximum(np.linalg.norm(way, axis=1), 1e-9)[:, None]
        agree = ((way[a] * way[b]).sum(1) > .35) | (np.minimum(size[a], size[b]) < 6)
        cross = (a != b) & (np.minimum(size[a], size[b]) < least) & agree
        if not cross.any():
            break
        small = np.where(size[a] <= size[b], a, b)[cross]
        large = np.where(size[a] <= size[b], b, a)[cross]
        links, count = np.unique(np.stack([small, large], 1), axis=0, return_counts=True)
        best = links[np.lexsort((-count, links[:, 0]))]
        first = np.unique(best[:, 0], return_index=True)[1]
        target = np.arange(len(size))
        target[best[first, 0]] = best[first, 1]
        label = connected(target[label], pairs)
    return split_folds(mesh, label, pairs), pairs, edges


def chart_frames(label, normals, area):
    """(side, up, way) per chart: its mean normal and two directions across it."""
    way = np.stack([np.bincount(label, normals[:, i] * area) for i in range(3)], 1)
    way /= np.maximum(np.linalg.norm(way, axis=1), 1e-9)[:, None]
    side = np.cross(np.where(np.abs(way[:, 2:]) < .9, (0, 0, 1), (0, 1, 0)), way)
    side /= np.maximum(np.linalg.norm(side, axis=1), 1e-9)[:, None]
    return np.stack([side, np.cross(way, side), way], 1)


def spots_on(corners, spacing):
    """(face index, point) samples about `spacing` apart over every triangle."""
    size = np.linalg.norm(corners - np.roll(corners, 1, axis=1), axis=2).max(1)
    steps = np.clip(np.ceil(size / spacing).astype(int), 1, 80)
    faces, points = [], []
    for n in np.unique(steps):
        i, j = (x.ravel() for x in np.mgrid[0:n, 0:n])
        i, j = i[i + j < n], j[i + j < n]
        weight = np.stack([i + 1 / 3, j + 1 / 3, n - i - j - 2 / 3], 1) / n
        chosen = np.flatnonzero(steps == n)
        faces.append(np.repeat(chosen, len(weight)))
        points.append(np.einsum("sc,fcx->fsx", weight, corners[chosen]).reshape(-1, 3))
    return np.concatenate(faces), np.concatenate(points)


def split_folds(mesh, label, pairs, spacing=2.0, depth=7.0):
    """Give faces that lie behind another face of their own chart a chart of their own, so no chart overlaps itself."""
    corners, normals, area = triangle_arrays(mesh)
    face, points = spots_on(corners, spacing)
    for _ in range(6):
        local = np.einsum("nij,nj->ni", chart_frames(label, normals, area)[label[face]], points)
        cell = np.floor(local[:, :2] / spacing).astype(np.int64) + (1 << 15)
        _, key = np.unique((label[face].astype(np.int64) << 34) | (cell[:, 0] << 17) | cell[:, 1], return_inverse=True)
        front = np.full(key.max() + 1, -1e9)
        np.maximum.at(front, key, local[:, 2])
        behind = np.bincount(face, local[:, 2] < front[key] - depth, minlength=len(label)) > 0
        if not behind.any():
            break
        label = connected(np.where(behind, label + label.max() + 1, label), pairs)
    return label


def triangle_arrays(mesh):
    """(corner positions (n,3,3), face normals, areas) of a triangle mesh."""
    normals, index = np.empty((len(mesh.polygons), 3)), np.empty(len(mesh.loops), np.int32)
    points = np.empty((len(mesh.vertices), 3))
    mesh.polygons.foreach_get("normal", normals.ravel())
    mesh.loops.foreach_get("vertex_index", index)
    mesh.vertices.foreach_get("co", points.ravel())
    corners = points[index].reshape(-1, 3, 3)
    area = np.linalg.norm(np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]), axis=1)
    return corners, normals, area


def is_fine(points, boxes):
    """Whether each point lies in one of the fine `boxes`."""
    inside = [((points > low) & (points < high)).all(1) for low, high in boxes]
    return np.any(inside, axis=0) if inside else np.zeros(len(points), bool)


def flatten(mesh, label, boxes):
    """UVs that project every chart along its own mean normal at one scale; charts mostly in the fine `boxes` get FINER texels."""
    corners, normals, area = triangle_arrays(mesh)
    fine = is_fine(corners.mean(1), boxes)
    scale = 1 + (FINER - 1) * (np.bincount(label, fine) > .5 * np.bincount(label))
    axes = chart_frames(label, normals, area)[:, :2] * scale[:, None, None] / 4000
    return np.einsum("fij,fcj->fci", axes[label], corners).reshape(-1, 2)


def unwrap(obj, boxes):
    """Cut the mesh into charts, flatten them and pack one atlas."""
    mesh = obj.data
    label, pairs, edges = charts(mesh)
    seam = np.zeros(len(mesh.edges), bool)
    seam[edges[label[pairs[0]] != label[pairs[1]]]] = True
    mesh.edges.foreach_set("use_seam", seam)
    layer = mesh.uv_layers.new(name="atlas")
    spots = flatten(mesh, label, boxes) + np.repeat(label, 3)[:, None] * (2.0, 0.0)
    layer.data.foreach_set("uv", spots.astype(np.float32).ravel())
    print("CHARTS", label.max() + 1)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.pack_islands(margin=.0012, rotate=True, shape_method="CONCAVE")
    bpy.ops.object.mode_set(mode="OBJECT")


def reduce_mesh(obj, triangles, boxes, mirrored=False):
    """Collapse to about `triangles`, keeping the silhouette, and alike on both sides of x = 0 when `mirrored`."""
    only(obj)
    points = np.empty((len(obj.data.vertices), 3), np.float32)
    obj.data.vertices.foreach_get("co", points.ravel())
    fine = is_fine(points, boxes)
    group = obj.vertex_groups.new(name="coarse")
    group.add(np.flatnonzero(~fine).tolist(), 1.0, "REPLACE")
    group.add(np.flatnonzero(fine).tolist(), .55, "REPLACE")
    for name, kind, settings in (("ease", "SMOOTH", {"factor": .4, "iterations": 1}),
                                 ("reduce", "DECIMATE", {"ratio": triangles / (2 * len(obj.data.polygons)),
                                                         "use_collapse_triangulate": True, "use_symmetry": mirrored,
                                                         "vertex_group": "coarse", "vertex_group_factor": 1.0})):
        modifier = obj.modifiers.new(name, kind)
        for key, value in settings.items():
            setattr(modifier, key, value)
        bpy.ops.object.modifier_apply(modifier=name)


class Graph:
    """A short way to write a shader node tree."""

    def __init__(self, name):
        """An empty emission material called `name`."""
        self.material = bpy.data.materials.new(name)
        self.material.use_nodes = True
        self.tree = self.material.node_tree
        self.tree.nodes.clear()

    def node(self, kind, *inputs, out=0, **settings):
        """Add a node, link or set its inputs in order (None skips one), and return its output."""
        node = self.tree.nodes.new("ShaderNode" + kind)
        for key, value in settings.items():
            setattr(node, key, value)
        for socket, value in zip(node.inputs, inputs):
            if isinstance(value, bpy.types.NodeSocket):
                self.tree.links.new(value, socket)
            elif value is not None:
                socket.default_value = value
        return node.outputs[out] if node.outputs else None

    def math(self, operation, *inputs):
        """A clamped math node."""
        return self.node("Math", *inputs, operation=operation, use_clamp=True)

    def ramp(self, value, low, high):
        """`value` remapped so `low`..`high` becomes 0..1 (either order)."""
        return self.node("MapRange", value, low, high, 0.0, 1.0)

    def mix(self, amount, first, second):
        """Blend two colors."""
        return self.node("MixRGB", amount, first, second)

    def finish(self, color):
        """Emit `color` and return the material."""
        self.node("OutputMaterial", self.node("Emission", color))
        return self.material


def surface_wear(g):
    """(gilt, robe, goblin, crevice, edge, stain, grain) amounts shared by the color and gloss bakes."""
    split = g.tree.nodes.new("ShaderNodeSeparateColor")
    g.tree.links.new(g.node("VertexColor", layer_name="amounts"), split.inputs[0])
    place = g.node("NewGeometry", out=0)
    streak = g.node("Mapping", place, None, None, (1.0, 1.0, .16))
    ao = g.tree.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples, ao.inputs["Distance"].default_value = 12, 45.0
    crevice = g.ramp(ao.outputs["AO"], .82, .22)
    edge = g.ramp(g.node("NewGeometry", out=7), .515, .60)
    stain = g.ramp(g.node("TexNoise", streak, None, .021, 7.0, .62), .47, .68)
    grain = g.node("TexNoise", place, None, .11, 8.0, .7)
    return (*split.outputs, crevice, edge, stain, grain)


def scanned(g, scan):
    """(light and dark, height) of the `scan` (picture path, units to a repeat) laid on the sculpt from all sides."""
    place = g.node("Mapping", g.node("NewGeometry", out=0), None, None, (1 / float(scan[1]),) * 3)
    image = bpy.data.images.load(scan[0], check_existing=True)
    image.colorspace_settings.name = "Non-Color"
    split = g.tree.nodes.new("ShaderNodeSeparateColor")
    g.tree.links.new(g.node("TexImage", place, image=image, projection="BOX", projection_blend=.3), split.inputs[0])
    return split.outputs[0], split.outputs[1]


def aged(paint, scan=None):
    """Weathered metal: dark cloth, golden trims, patina in crevices and streaks, bright worn edges."""
    *tones, stained, gathered, lines = PAINTS[paint]
    tones = iter([(*tone, 1) for tone in tones])
    g = Graph("color")
    gilt, robe, goblin, crevice, edge, stain, grain = surface_wear(g)
    if paint in ROCKY:
        grain = g.ramp(grain, .36, .66)
    metal = g.mix(grain, next(tones), next(tones))
    cloth = g.mix(grain, next(tones), next(tones))
    gold = g.mix(grain, next(tones), next(tones))
    green = g.mix(grain, next(tones), next(tones))
    color = g.mix(robe, metal, cloth)
    color = g.mix(g.math("MULTIPLY", goblin, g.ramp(grain, .38, .66)), color, gold)
    color = g.mix(g.math("MULTIPLY", gilt, .9), color, gold)
    color = g.mix(g.math("MULTIPLY", edge, .55), color, g.mix(robe, gold, metal))
    patina = g.math("MAXIMUM", g.math("MULTIPLY", stain, stained), g.math("MULTIPLY", crevice, gathered))
    color = g.mix(g.math("MULTIPLY", patina, g.math("SUBTRACT", 1.0, g.math("MULTIPLY", edge, .8))), color, green)
    shade = g.node("VertexColor", layer_name="amounts", out=1)
    dark = g.math("MAXIMUM", g.math("MULTIPLY", crevice, .88), g.math("MULTIPLY", shade, .9))
    if lines:
        color = g.mix(g.math("MULTIPLY", g.ramp(g.node("NewGeometry", out=7), .495, .43), .9), color, (*lines, 1))
    if scan:
        color = g.node("VectorMath", color, scanned(g, scan)[0], operation="MULTIPLY")
        color = g.node("VectorMath", color, (2.0, 2.0, 2.0), operation="MULTIPLY")
    return g.finish(g.mix(dark, color, (.012, .009, .005, 1)))


def cast_metal(scan=None):
    """The sculpt's own surface plus fine casting pits, for the normal map."""
    g = Graph("cast")
    place = g.node("NewGeometry", out=0)
    pits = g.node("TexNoise", place, None, .16, 6.0, .65)
    dents = g.node("TexNoise", place, None, .035, 3.0, .5)
    height = g.node("Math", pits, dents, operation="ADD")
    height = g.node("Math", height, scanned(g, scan)[1], operation="ADD") if scan else height
    bump = g.node("Bump", .55, 1.6, None, height)
    shader = g.tree.nodes.new("ShaderNodeBsdfDiffuse")
    g.tree.links.new(bump, shader.inputs["Normal"])
    g.node("OutputMaterial", shader.outputs[0])
    return g.material


def painted(shadowed, channel):
    """The sculpt's own painted color, or with `channel` its gloss, darkened by `shadowed` in the hollows."""
    g = Graph(f"painted{channel}")
    ao = g.tree.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples, ao.inputs["Distance"].default_value = 16, 30.0
    hollow = g.math("MULTIPLY", g.ramp(ao.outputs["AO"], .95, .30), shadowed)
    return g.finish(g.mix(hollow, g.node("VertexColor", layer_name="amounts", out=channel), (.004, .002, .002, 1)))


def own_surface():
    """The sculpt's own surface alone, for the normal map."""
    g = Graph("own")
    g.node("OutputMaterial", g.node("BsdfDiffuse"))
    return g.material


def polish():
    """Gloss: worn edges and gilt shine, patina and crevices are dull."""
    g = Graph("gloss")
    gilt, robe, _, crevice, edge, stain, grain = surface_wear(g)
    shine = g.math("ADD", g.math("MULTIPLY", grain, .55), g.math("MULTIPLY", g.math("MAXIMUM", gilt, edge), .45))
    dull = g.math("MAXIMUM", g.math("MULTIPLY", stain, .7), g.math("MAXIMUM", crevice, g.math("MULTIPLY", robe, .35)))
    return g.finish(g.math("MULTIPLY", shine, g.math("SUBTRACT", 1.0, g.math("MULTIPLY", dull, .85))))


def bake(low, high, name, kind, size, out, samples):
    """Bake one map from `high` onto `low` and save it."""
    image = bpy.data.images.new(name, size, size, alpha=False, float_buffer=False)
    image.colorspace_settings.name = "sRGB" if name == "color" else "Non-Color"
    target = low.data.materials[0].node_tree
    node = target.nodes.new("ShaderNodeTexImage")
    node.image, target.nodes.active = image, node
    bpy.context.scene.cycles.samples = samples
    bpy.ops.object.select_all(action="DESELECT")
    high.select_set(True)
    low.select_set(True)
    bpy.context.view_layer.objects.active = low
    bpy.ops.object.bake(type=kind, use_selected_to_active=True, cage_extrusion=EXTRUDE, max_ray_distance=RAY,
                        margin=12, normal_g="NEG_Y")
    print("BAKED", name, round(time.process_time()), "s")
    image.filepath_raw, image.file_format = str(out / f"{name}.png"), "PNG"
    image.save()


def use_gpu():
    """Bake with Cycles on the graphics card."""
    preferences = bpy.context.preferences.addons["cycles"].preferences
    preferences.compute_device_type = "OPTIX"
    preferences.get_devices()
    for device in preferences.devices:
        device.use = device.type == "OPTIX"
    scene = bpy.context.scene
    scene.render.engine, scene.cycles.device = "CYCLES", "GPU"


def save_mesh(mesh, path):
    """Store every triangle corner's position, normal and uv."""
    count = len(mesh.loops)
    normals, uv, index = np.empty((count, 3), np.float32), np.empty((count, 2), np.float32), np.empty(count, np.int32)
    points = np.empty((len(mesh.vertices), 3), np.float32)
    mesh.corner_normals.foreach_get("vector", normals.ravel())
    mesh.uv_layers.active.data.foreach_get("uv", uv.ravel())
    mesh.loops.foreach_get("vertex_index", index)
    mesh.vertices.foreach_get("co", points.ravel())
    np.savez(path, corners=np.column_stack([points[index], normals, uv]))


def main(base, detail, out, triangles, size, fine="[]", paint="bronze", mirrored="0", *scan):
    """Build the game mesh and all of its maps."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    use_gpu()
    out = Path(out)
    low = add_mesh("low", np.load(base))
    boxes = json.loads(fine)
    reduce_mesh(low, int(triangles), boxes, mirrored == "1")
    unwrap(low, boxes)
    save_mesh(low.data, out / "mesh.npz")
    slot = bpy.data.materials.new("target")
    slot.use_nodes = True
    low.data.materials.append(slot)
    high = add_mesh("high", np.load(detail), colors=True)
    own = paint == "painted"
    high.data.materials.append(own_surface() if own else cast_metal(scan))
    bake(low, high, "normal", "NORMAL", int(size), out, 4)
    high.data.materials[0] = painted(.72, 0) if own else aged(paint, scan)
    bake(low, high, "color", "EMIT", int(size), out, 16)
    high.data.materials[0] = painted(.6, 1) if own else polish()
    bake(low, high, "gloss", "EMIT", int(size), out, 16)
    bpy.data.objects.remove(high)
    bpy.ops.wm.save_as_mainfile(filepath=str(out / "low.blend"))
    print("LOW", len(low.data.polygons), "triangles", len(low.data.vertices), "vertices")


if __name__ == "__main__":
    main(*sys.argv[sys.argv.index("--") + 1:])
