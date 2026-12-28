"""What marks the finds of Detect Key and Detect Enchantment: a shader in LegacyRuntime.esp and a light mesh for each.

The shader lights the thing or actor found; the runtime puts the light, which shows through walls, where a thing lies.

See: docs/commentary/morrowind_runtime.md#detect-key-and-enchantment
"""

import io
import struct
from pathlib import Path

from asset_convert.nif.nifcore import NifFormat
from asset_convert.nif.shape_export import build_shape
from tes5_import.base.writer import pack_record, pack_string_subrecord, pack_subrecord

#: Each glow's shader and name, both named in game_calls_detect.cpp, and its color: gold keys, blue magic.
GLOWS = ((0x01000A00, 'DetectKey', (255, 176, 48)), (0x01000A01, 'DetectEnchantment', (64, 160, 255)))

#: EFSH DATA's length, and the blend and z test values the glow uses.
_DATA_SIZE = 400
_ONE, _SOURCE_ALPHA, _INVERSE_SOURCE_ALPHA, _ADD, _NORMAL, _ALWAYS_SHOW = 2, 5, 6, 1, 4, 8

#: The fill texture of vanilla's glowing armor: without one the engine draws no membrane. Then the particles' own.
_FILL = 'Effects' + chr(92) + 'DarkSwirls.dds'
_PARTICLE = 'Effects' + chr(92) + 'SmallGlowSwirls.dds'

#: The spot's texture, vanilla's round flash, and half its width in game units.
_SPOT = chr(92).join(('textures', 'effects', 'FXBrightFash01.dds')).encode()
_SPOT_REACH = 20.0

#: A billboard that turns to the camera whole; additive blending (vanilla's fxda09meridiaswordglow.nif, both).
_FACE_CAMERA, _ADDITIVE = 2, 4109

#: Seconds the glow takes to come and go, and how much of what it covers it hides.
_FADE, _STRENGTH = 0.2, 0.8

#: The share of the color a particle has: they add up, and Detect Life's are as dark (4D4D4D).
_PARTICLE_SHARE = 0.3

#: Detect Life's (LifeDetected, 000146) particle births and lifetime, color key alphas and times, and texture frames.
_BIRTHS = (0.5, 1.0, 0.5, 300.0, 300.0, 0.4)
_ALPHAS = (0.0, 0.5, 0.75, 0.0, 0.2, 0.85)
_FRAMES = (0x14, 0x3F, 0, 0, 0x26, 2)


def _particles(data: bytearray, rgb: bytes) -> None:
    """Writes Detect Life's particles, the only part of a shader that shows through walls, in color `rgb` into `data`."""
    struct.pack_into('<4I6f', data, 96, _SOURCE_ALPHA, _ADD, _ALWAYS_SHOW, _ONE, *_BIRTHS)
    struct.pack_into('<f', data, 156, 15.0)
    struct.pack_into('<4f', data, 172, 10.0, 36.0, 0.0, 1.0)
    struct.pack_into('<4s4s4s6f', data, 188, rgb, rgb, rgb, *_ALPHAS)
    struct.pack_into('<3f', data, 232, 180.0, 10.0, 5.0)
    struct.pack_into('<2f', data, 252, 10.0, 255.0)
    struct.pack_into('<2I6f', data, 276, 4, 4, *[1.0] * 6)
    struct.pack_into('<6I', data, 360, *_FRAMES)


def _data(color: tuple) -> bytes:
    """EFSH DATA: a steady membrane of `color` and Detect Life's particles, which show whatever stands before them."""
    data = bytearray(_DATA_SIZE)
    rgb = bytes((*color, 0))
    steady = (_FADE, 0.0, _FADE, _STRENGTH, 0.0, 1.0)
    struct.pack_into('<4I4s6f', data, 0, 0, _SOURCE_ALPHA, _ADD, _NORMAL, rgb, *steady)
    struct.pack_into('<f4s6f2fI', data, 52, 1.0, rgb, *steady, _STRENGTH, _STRENGTH, _INVERSE_SOURCE_ALPHA)
    _particles(data, bytes(int(part * _PARTICLE_SHARE) for part in rgb))
    struct.pack_into('<4s4s3f', data, 312, rgb, rgb, 1.0, 1.0, 1.0)
    struct.pack_into('<f', data, 344, 1.5)
    struct.pack_into('<2f', data, 388, 1.0, 1.0)
    return bytes(data)


def _spot_shader(color: tuple):
    """An unlit shader of `color` that no depth test hides."""
    shader = NifFormat.BSEffectShaderProperty()
    shader.shader_flags_1.slsf_1_own_emit = 1
    shader.shader_flags_2.slsf_2_double_sided = 1
    shader.source_texture = _SPOT
    shader.texture_clamp_mode = 0xFF03
    shader.uv_scale.u = shader.uv_scale.v = 1.0
    shader.falloff_start_angle = shader.falloff_stop_angle = 1.0
    shader.falloff_start_opacity = shader.falloff_stop_opacity = 1.0
    emissive = shader.emissive_color
    emissive.r, emissive.g, emissive.b, emissive.a = (*(part / 255 for part in color), 1.0)
    shader.emissive_multiple = 1.0
    return shader


def _child(parent, child) -> None:
    """Makes `child` the one child of `parent`."""
    parent.num_children = 1
    parent.children.update_size()
    parent.children[0] = child


def spot_mesh(color: tuple) -> bytes:
    """The NIF of a round spot of light that faces the camera."""
    corners = ((-1, -1), (1, -1), (1, 1), (-1, 1))
    verts = [(x * _SPOT_REACH, y * _SPOT_REACH, 0.0, 0.0, 0.0, 1.0, (x + 1) / 2, (1 - y) / 2) for x, y in corners]
    shape = build_shape('Spot', {'verts': verts, 'tris': [(0, 1, 2), (0, 2, 3)]}, _spot_shader(color))
    alpha = NifFormat.NiAlphaProperty()
    alpha.flags = _ADDITIVE
    shape.bs_properties[1] = alpha
    board, root = NifFormat.NiBillboardNode(), NifFormat.BSFadeNode()
    board.name, board.flags, board.billboard_mode = b'Billboard', 14, _FACE_CAMERA
    root.name, root.flags = b'DetectSpot', 14
    _child(board, shape)
    _child(root, board)
    data = NifFormat.Data()
    data.version, data.user_version, data.user_version_2 = 0x14020007, 12, 83
    data.header.endian_type = 1
    data.roots = [root]
    out = io.BytesIO()
    data.write(out)
    return out.getvalue()


def glow_files() -> list:
    """Both lights' meshes as [(archive path, bytes)]."""
    return [(Path('Meshes') / 'LegacyRuntime' / f'{name}.nif', spot_mesh(color)) for _fid, name, color in GLOWS]


def glow_records() -> bytes:
    """Both EFSH records."""
    textures = b''.join(pack_string_subrecord(sig, name) for sig, name in (
        ('ICON', _FILL), ('ICO2', _PARTICLE), ('NAM7', ''), ('NAM8', ''), ('NAM9', '')))
    return b''.join(pack_record('EFSH', fid, 0, pack_string_subrecord('EDID', f'LegacyRuntime{name}Glow') + textures
                                + pack_subrecord('DATA', _data(color)))
                    for fid, name, color in GLOWS)


def last_glow() -> int:
    """The last shader's FormID."""
    return max(fid for fid, _name, _color in GLOWS)
