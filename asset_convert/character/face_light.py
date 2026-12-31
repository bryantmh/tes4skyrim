"""A painted face without its painted light: the older engines' textures and FaceGen shifts carry shadows that Skyrim lights itself.

See: docs/commentary/asset_convert_facegen.md#painted-light
"""

import numpy as np

#: Spread, as a share of a texture's side, of what counts as light and shadow rather than detail.
_BROAD = 0.012

#: Most (as a logarithm) a broad area may differ from the face in brightness and in hue, and one texel in hue.
_LIGHT, _HUE, _SPOT = 0.08, 0.07, 0.10

#: The share of a shadow beyond `_LIGHT` that stays: some people do have dark eyes.
_TRACE = 0.18

#: The hue a shadow brings along: at any depth, and for each step of depth. More is the person's own color.
_SHADOW_HUE, _HUE_A_STEP = 0.08, 0.22

#: How much of that own color is let through, and the most of it.
_OWN, _MOST_OWN = 1.5, 0.3

#: Smallest and largest side of a source bump map one texel is smoothed for.
_SMALL_MAP, _LARGE_MAP = 256, 1024


def soft(values: np.ndarray, limit) -> np.ndarray:
    """`values` bent so that none passes `limit`; small ones hardly change."""
    return limit * np.tanh(values / limit)


def unlit(layout, colors: np.ndarray) -> np.ndarray:
    """(N,3) `colors` whose broad light and shadow are held near the face's average; lips are left as they are.

    See: docs/commentary/asset_convert_facegen.md#painted-light
    """
    weight = (layout.keep * layout.plain + 1e-3).astype(np.float32)
    cover, skin = layout.spread(weight, _BROAD), 1 - layout.lips
    average = lambda values: (values * weight).sum(axis=0) / weight.sum()
    level = lambda values: np.log(np.maximum(layout.spread((values * weight).astype(np.float32), _BROAD) / cover, 1e-3) / average(values))
    light, each = level(colors.mean(axis=1, keepdims=True)), level(colors)
    hue, held = each - light, soft(light, _LIGHT)
    held = held + _TRACE * np.minimum(light - held, 0)
    own = np.linalg.norm(hue, axis=1, keepdims=True) - _SHADOW_HUE - _HUE_A_STEP * np.abs(light)
    own = (_OWN * own).clip(0, _MOST_OWN)
    lit = colors * np.exp((held + soft(hue, _HUE + own) - each) * skin)
    shade = lit.mean(axis=1, keepdims=True)
    off = np.log(np.maximum(lit / np.maximum(shade, 1e-3), 1e-3) / (average(lit) / average(shade)))
    return lit * np.exp((soft(off, _SPOT + own) - off) * skin)


def eased(layout, tilt: np.ndarray, side: int, steepest: float) -> np.ndarray:
    """(N,2) `tilt` of a `side` texels wide bump map, its stretched texels smoothed, at most `steepest`.

    See: docs/commentary/asset_convert_facegen.md#bump-size
    """
    tilt = layout.spread(tilt.astype(np.float32), 1 / min(max(side, _SMALL_MAP), _LARGE_MAP))
    steep = np.linalg.norm(tilt, axis=1, keepdims=True)
    return tilt * soft(steep, steepest) / np.maximum(steep, 1e-6)
