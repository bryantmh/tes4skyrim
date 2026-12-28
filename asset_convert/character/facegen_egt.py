r"""FaceGen .egt texture-basis decoding and race skin-tone resolution (Oblivion, Fallout 3, New Vegas).

A RACE names its skin textures and carries an FGTS vector: it ships its own
textures (FGTS all zero) or shares another race's and recolors them, which is
where High Elf gold, Redguard brown and Nord pale come from. The basis is the
.egt beside the head mesh:

    char[8]  "FREGT003"
    uint32   width, height, symmetric modes (50), asymmetric modes, basis key
    ...      to byte 64
    then per mode: float32 scale, int8[w*h] red, green and blue planes

The engine draws  base + sum(FGTS[i] * scale_i * plane_i)  over the first 30.

See: docs/commentary/asset_convert_facegen.md#egt-facegen-texture-basis
"""

import os
import struct

import numpy as np
from PIL import Image

#: Symmetric texture modes both engines apply (`uiEGTClampSize`).
ENGINE_MODES = 30

#: Mean color of Skyrim's own head textures, male then female (0..255).
_SKYRIM_BASE = ((77, 69, 65), (75, 63, 58))

#: Skyrim's usual Nord man's skin tint: the tone an unrecolored source head stands for.
_SKYRIM_NEUTRAL = (183, 156, 145)

_EGT_MAGIC = b'FREGT003'
_EGT_HEADER = 64

_egt_cache = {}
_texture_cache = {}


def _mode_means(data: bytes):
    """[(dR, dG, dB), ...] of an .egt's bytes, or None when they are not a whole one."""
    if data[:8] != _EGT_MAGIC or len(data) <= _EGT_HEADER:
        return None
    width, height, count = struct.unpack_from('<3I', data, 8)
    texels = width * height
    step = 4 + 3 * texels
    if not texels or not count or _EGT_HEADER + count * step > len(data):
        return None
    modes = []
    for at in range(_EGT_HEADER, _EGT_HEADER + min(count, ENGINE_MODES) * step, step):
        scale = struct.unpack_from('<f', data, at)[0]
        planes = np.frombuffer(data, 'i1', 3 * texels, at + 4).reshape(3, texels)
        modes.append(tuple(float(m) * scale for m in planes.mean(axis=1)))
    return modes


def load_egt_mode_means(path):
    """The mean per-channel color shift of each mode the engine applies, scaled; None if unreadable."""
    key = os.path.normcase(os.path.abspath(path))
    if key not in _egt_cache:
        try:
            with open(path, 'rb') as f:
                _egt_cache[key] = _mode_means(f.read())
        except OSError:
            _egt_cache[key] = None
    return _egt_cache[key]


def _mean_rgb(path):
    """Mean RGB of an image's texels that are not near-black; None when none are, or it is greyscale."""
    with Image.open(path) as im:
        im = im.convert('RGB')
        im.thumbnail((64, 64))
        px = np.asarray(im, dtype=np.float64).reshape(-1, 3)
    px = px[px.sum(axis=1) > 30]
    if not len(px):
        return None
    rgb = px.mean(axis=0)
    return None if np.ptp(rgb) < 4.0 else tuple(float(v) for v in rgb)


def sample_texture_rgb(path):
    """Mean RGB of a diffuse texture, or None if it cannot be read or is greyscale.

    Oblivion's per-age head files (headhumanm40.dds and friends) are detail maps
    that sample to a flat gray and must never be mistaken for a skin color.
    """
    key = os.path.normcase(os.path.abspath(path))
    if key not in _texture_cache:
        try:
            _texture_cache[key] = _mean_rgb(path)
        except (OSError, ValueError, NotImplementedError):
            _texture_cache[key] = None
    return _texture_cache[key]


def reconstruct_skin_rgb(base_rgb, fgts, egt_modes):
    """base + sum(FGTS[i] * mode_i), clamped to 0..255."""
    if not base_rgb:
        return None
    out = list(base_rgb)
    for weight, mode in zip(fgts or (), egt_modes or ()):
        out = [v + weight * shift for v, shift in zip(out, mode)]
    return tuple(int(round(max(0.0, min(255.0, v)))) for v in out)


def parse_fgts_hex(hex_str):
    """Decode a 200-byte FGTS hex string into 50 floats; None if malformed or all zero."""
    try:
        raw = bytes.fromhex((hex_str or '').strip())
    except ValueError:
        return None
    if len(raw) != 200:
        return None
    vals = struct.unpack('<50f', raw)
    return vals if any(vals) else None


def skyrim_tint(rgb, neutral, female: bool) -> tuple:
    """The Skyrim skin tint that changes Skyrim's head as `rgb` differs from the game's `neutral` skin.

    Skyrim draws b*b + 2*t*b*(1-b) for texture b and tint t. A color strays in hue
    from the usual as much less as Skyrim's skin is less colorful than the source's.

    See: docs/commentary/asset_convert_facegen.md#skin-tint-blend
    """
    out = []
    usual = [b * b + 2 * t * b * (1 - b) for b, t in ((b / 255.0, t / 255.0) for b, t in zip(_SKYRIM_BASE[0], _SKYRIM_NEUTRAL))]
    calm = min(1.0, _colorful(usual) / max(_colorful(neutral), 1e-3))
    light = sum(rgb) / max(sum(neutral), 1.0)
    for value, plain, level, base in zip(rgb, neutral, usual, _SKYRIM_BASE[female]):
        b = base / 255.0
        drawn = level * (light + (value / max(plain, 1.0) - light) * calm)
        out.append(int(round(255 * max(0.0, min(1.0, (drawn - b * b) / (2 * b * (1 - b)))))))
    return tuple(out)


def _colorful(rgb) -> float:
    """How far a color's channels lie apart, as a share of their mean."""
    return (max(rgb) - min(rgb)) * 3 / max(sum(rgb), 1e-6)


def own_texture_tint(rgb, painted) -> tuple:
    """The Skyrim skin tint that draws a texture of mean color `painted` (0..255) as `rgb`; mid gray leaves it as is.

    See: docs/commentary/asset_convert_facegen.md#skin-tint-blend
    """
    out = []
    for value, base in zip(rgb, painted):
        b = min(max(base / 255.0, 0.02), 0.98)
        out.append(int(round(255 * max(0.0, min(1.0, (value / 255.0 - b * b) / (2 * b * (1 - b)))))))
    return tuple(out)
