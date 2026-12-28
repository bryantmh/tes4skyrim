"""The white water of a waterfall and its body, laid over its running water from the stream above to the pool below, and
the white water on a stream.

A waterfall's three layers are FXWaterfallBodyTall.nif's water, white water and cross stream: their textures, sizes and speeds.
The water under them is the stream's own surface (`water_surface`), which from below is clear: the body hides the sky.
See: docs/commentary/tes4_export_redguard.md#falls
"""

from dataclasses import dataclass

import numpy as np

from asset_convert.lava_surface import scroll_controller

from .nifcore import NifFormat
from .water_surface import NODE_FLAGS, geometry, nif_bytes, skyrim_root

#: BSXFlags: animated, external emittance.
BSX_FLAGS = 129
#: Units one texture coordinate covers across and down.
ACROSS, DOWN = 320.0, 3180.0
#: The controlled variable that is an effect shader's V offset.
V_OFFSET = 8
#: Vertex colors of a fall's body at the lip and at the foot.
BODY_COLORS = ((0.12, 0.19, 0.20), (0.30, 0.42, 0.42))
FALL_RAMP = rb'textures\effects\gradients\GradWhiteWaterMedSoft.dds'
CREEK_RAMP = rb'textures\effects\gradients\GradWhiteWater.dds'
BLEND_FLAGS, BLEND_THRESHOLD = 4333, 128
CLAMP_MODE = 48899


@dataclass
class Ribbon:
    """Foam's rows of points down a fall (rows x columns x 3), how far across and along the water each lies, and how much
    foam and how much body it has (0 to 1)."""
    points: np.ndarray
    across: np.ndarray
    along: np.ndarray
    foam: np.ndarray
    body: np.ndarray


@dataclass
class Layer:
    """One of the foam's textures: its repeats a texture coordinate, seconds a repeat takes, opacity, and how far it lies
    over the water. White water takes its color and
    opacity from a foam `ramp`; its thinnest is `dull`, its thickest white."""
    name: bytes
    texture: bytes
    repeats: tuple
    period: float
    opacity: float
    over: float
    soft: float
    white: bool = True
    ramp: bytes = FALL_RAMP
    dull: float = 0.6


LAYERS = (Layer(b'RGWaterfallBody', rb'textures\effects\FXwaterTile01.dds', (1.0, 1.0), 8.333333, 1.0, 1.5, 5.0, False),
          Layer(b'RGWaterfallFoam', rb'textures\effects\FXWhiteWater01.dds', (2.0, 3.0), 3.2, 1.0, 3.0, 5.0),
          Layer(b'RGWaterfallStrands', rb'textures\effects\FXfluidTile01.dds', (1.1, 3.2), 3.0, 0.75, 7.0, 10.0))


#: A stream's white water: units one texture coordinate covers, and its layers, which run with the water's own waves.
STREAM_TILE = 200.0
STREAM_LAYERS = (Layer(b'RGStreamFoam', rb'textures\effects\FXWhiteWater01.dds', (1.0, 0.75), 2.7, 1.0, 1.5, 5.0,
                       ramp=CREEK_RAMP, dull=1.0),
                 Layer(b'RGStreamFroth', rb'textures\effects\FXWhiteWater01.dds', (0.45, 0.35), 5.2, 0.85, 2.5, 5.0,
                       ramp=CREEK_RAMP, dull=1.0))


def grid_quads(rows: int, columns: int) -> np.ndarray:
    """The quads (point indices) between `rows` of `columns` points that run down and right to left, facing outward."""
    a = (np.arange(rows - 1)[:, None] * columns + np.arange(columns - 1)).ravel()
    return np.stack([a, a + columns, a + columns + 1, a + 1], 1)


def waterfall_nif(ribbon: Ribbon) -> bytes:
    """Skyrim NIF bytes of the foam of `ribbon`, its layers drawn in order."""
    uvs = np.stack([ribbon.across / ACROSS, ribbon.along / DOWN], 2).reshape(-1, 2)
    return _layered(LAYERS, ribbon.points.reshape(-1, 3), uvs, (ribbon.foam, ribbon.body),
                    grid_quads(*ribbon.foam.shape))


def whitewater_nif(points: np.ndarray, units: np.ndarray, white: np.ndarray, quads: np.ndarray) -> bytes:
    """A stream's white water as a Skyrim NIF; `units`: how far across and along it each point lies."""
    return _layered(STREAM_LAYERS, points, units / STREAM_TILE, (white, white), quads)


def _layered(layers: tuple, points: np.ndarray, uvs: np.ndarray, shares: tuple, quads: np.ndarray) -> bytes:
    """The NIF of `layers` drawn in order over `points`, `shares` the foam and the body at each."""
    root = skyrim_root(b'RGWhiteWater', BSX_FLAGS)
    triangles = np.concatenate([quads[:, [0, 1, 2]], quads[:, [0, 2, 3]]])
    ordered = NifFormat.BSOrderedNode()
    ordered.name, ordered.flags = b'OrderedRenderingNode', NODE_FLAGS
    root.add_child(ordered)
    foam, body = (share.reshape(-1, 1) for share in shares)
    for layer in layers:
        low, high = np.array(((layer.dull,) * 3, (1.0,) * 3) if layer.white else BODY_COLORS)
        colors = np.hstack([low + (high - low) * foam, layer.opacity * (foam if layer.white else body)])
        ordered.add_child(_shape(layer, points, uvs, colors, triangles))
    return nif_bytes(root)


def _shape(layer: Layer, points: np.ndarray, uvs: np.ndarray, colors: np.ndarray, triangles: np.ndarray):
    """The NiTriShape of one layer, lying `over` the points along their normals."""
    shape = NifFormat.NiTriShape()
    shape.name, shape.flags, shape.data = layer.name, NODE_FLAGS, geometry(points, uvs, colors, triangles)
    for vertex, normal in zip(shape.data.vertices, shape.data.normals):
        vertex.x, vertex.y, vertex.z = (getattr(vertex, k) + layer.over * getattr(normal, k) for k in 'xyz')
    alpha = NifFormat.NiAlphaProperty()
    alpha.flags, alpha.threshold = BLEND_FLAGS, BLEND_THRESHOLD
    shape.bs_properties[0], shape.bs_properties[1] = _shader(layer), alpha
    shape.update_tangent_space(as_extra=False)
    return shape


def _shader(layer: Layer):
    """The layer's texture running down."""
    shader = NifFormat.BSEffectShaderProperty()
    one, two = shader.shader_flags_1, shader.shader_flags_2
    one.slsf_1_vertex_alpha = 1
    one.slsf_1_greyscale_to_palette_color = one.slsf_1_greyscale_to_palette_alpha = int(layer.white)
    one.slsf_1_external_emittance = one.slsf_1_soft_effect = one.slsf_1_z_buffer_test = 1
    two.slsf_2_double_sided = two.slsf_2_vertex_colors = two.slsf_2_effect_lighting = 1
    shader.uv_scale.u, shader.uv_scale.v = layer.repeats
    shader.source_texture, shader.greyscale_texture = layer.texture, layer.ramp if layer.white else b''
    shader.texture_clamp_mode, shader.emissive_multiple, shader.soft_falloff_depth = CLAMP_MODE, 1.0, layer.soft
    shader.falloff_start_angle = shader.falloff_stop_angle = 1.0
    shader.falloff_start_opacity = shader.falloff_stop_opacity = 1.0
    color = shader.emissive_color
    color.r = color.g = color.b = color.a = 1.0
    shader.controller = scroll_controller(NifFormat.BSEffectShaderPropertyFloatController, shader, layer.period, V_OFFSET,
                                          -1.0)
    return shader
