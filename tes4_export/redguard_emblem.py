"""The emblem of a Redguard gravestone, cut into the marble of the Skyrim stone that takes its place.

The stone's front becomes a shape of its own with a picture of its own: Skyrim's marble as the stone shows it, with the
light and dark of Redguard's drawing as color and as relief. Fronts face +y.
See: docs/commentary/assets_redguard_visual_overhaul.md#skyrim-swaps
"""
import numpy as np
from PIL import Image, ImageFilter

from asset_convert.nif.nifcore import NifFormat
from asset_convert.nif.render_shapes import bake, diffuse_of, lighting_of, points_of, triangles_of

#: The picture's width and height, how much a texel darkens the marble, and its height in the normal map.
SIZE, DEPTH, RELIEF = (512, 672), 70.0, 2.2
#: Where the emblem is on the source's front: its middle, down from the top, and half its width and height, as shares.
SPOT, REACH = (.5, .40), (.33, .29)
#: Texels the source's drawing is smoothed by, and those its stone is told by.
SOFT, STONE = 2.5, 34
#: How squarely a triangle must face the front.
FRONT = .8


def engraved(stone, old: list, read, page_of) -> tuple:
    """(front shape, color, normal map) of `stone` with the emblem of the source shapes `old`; `read` gives a texture of
    Skyrim's as an RGBA array, `page_of` the one a source shape is drawn with."""
    front = facing(stone)
    points = points_of(stone)[triangles_of(stone)[front]].reshape(-1, 3)
    bounds = points.min(0), points.max(0)
    drawn, marble = emblem_height(old, page_of), diffuse_of(stone)
    down, across = np.gradient(drawn)
    color, normal = (seen(stone, front, bounds, read(path)) for path in (marble, marble[:-4] + '_n.dds'))
    color[..., :3] *= np.clip(1 + drawn / DEPTH, .35, 1.6)[..., None]
    normal[..., 0] -= across * RELIEF
    normal[..., 1] -= down * RELIEF
    return cut_out(stone, front, bounds), color, normal


def facing(shape):
    """Which triangles of a shape face the front."""
    return np.array([n.y for n in shape.data.normals])[triangles_of(shape)].min(1) > FRONT


def emblem_height(old: list, page_of):
    """How much lighter or darker each texel of the source's emblem is than the stone round it."""
    points = np.vstack([points_of(s) for s in old])
    bounds, light = (points.min(0), points.max(0)), np.zeros(SIZE[::-1])
    for shape in old:
        front = facing(shape)
        if front.any():
            light = np.maximum(light, seen(shape, front, bounds, page_of(shape))[..., :3].mean(-1))
    picture = Image.fromarray(light.astype(np.uint8))
    soft, stone = (np.asarray(picture.filter(ImageFilter.GaussianBlur(r)), float) for r in (SOFT, STONE))
    y, x = np.mgrid[0:SIZE[1], 0:SIZE[0]]
    out = np.maximum(abs(x / SIZE[0] - SPOT[0]) / REACH[0], abs(y / SIZE[1] - SPOT[1]) / REACH[1])
    return (soft - stone) * np.clip(4 * (1 - out), 0, 1)


def flat(points, bounds):
    """Points seen from the front, as shares of the bounds: right from the left edge, down from the top."""
    low, high = bounds
    return np.stack([(high[0] - points[:, 0]) / (high[0] - low[0]), (high[2] - points[:, 2]) / (high[2] - low[2])], 1)


def seen(shape, chosen, bounds, page):
    """The `chosen` triangles from the front within `bounds`, drawn with the texture `page`."""
    wide, tall = SIZE
    out = np.zeros((tall, wide, 4), np.float32)
    uvs, spots = np.array([(uv.u, uv.v) for uv in shape.data.uv_sets[0]]), flat(points_of(shape), bounds) * SIZE
    y, x = np.mgrid[0:tall, 0:wide] + .5
    for tri in triangles_of(shape)[chosen]:
        a, b, c = spots[tri]
        area = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        if abs(area) < 1e-6:
            continue
        v = ((x - a[0]) * (c[1] - a[1]) - (y - a[1]) * (c[0] - a[0])) / area
        w = ((b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0])) / area
        within = (v >= -.01) & (w >= -.01) & (v + w <= 1.01)
        at = uvs[tri[0]] + v[within, None] * (uvs[tri[1]] - uvs[tri[0]]) + w[within, None] * (uvs[tri[2]] - uvs[tri[0]])
        column, row = (np.floor(at * page.shape[1::-1]).astype(int) % page.shape[1::-1]).T
        out[within] = page[row, column]
    return out


def cut_out(stone, front, bounds):
    """The `front` triangles of `stone` as a shape of its own, a hair before the stone's and mapped flat."""
    shape = NifFormat.NiTriShape().deepcopy(stone)
    shape.data = NifFormat.NiTriShapeData().deepcopy(stone.data)
    lighting = NifFormat.BSLightingShaderProperty().deepcopy(lighting_of(stone))
    lighting.texture_set = NifFormat.BSShaderTextureSet().deepcopy(lighting.texture_set)
    shape.bs_properties[0] = lighting
    shape.name = stone.name + b' emblem'
    for uv, (u, v) in zip(shape.data.uv_sets[0], flat(points_of(stone), bounds).tolist()):
        uv.u, uv.v = u, v
    tris = triangles_of(stone)[front].tolist()
    shape.data.num_triangles, shape.data.num_triangle_points = len(tris), 3 * len(tris)
    shape.data.triangles.update_size()
    for tri, (a, b, c) in zip(shape.data.triangles, tris):
        tri.v_1, tri.v_2, tri.v_3 = a, b, c
    bake(shape, np.eye(3), np.array((0.0, .15, 0.0)))
    return shape


def drawn_with(shape, rel: str):
    """`shape` drawn with the texture `rel` (without its extension) and its normal map."""
    textures = lighting_of(shape).texture_set.textures
    for slot, suffix in enumerate(('', '_n')):
        textures[slot] = f'{rel}{suffix}.dds'.replace('/', '\\').encode()
    return shape
