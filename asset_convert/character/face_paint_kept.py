"""Where a baked face keeps the source's paint, and where Skyrim's sharper skin shows under the source's soft colors.

See: docs/commentary/asset_convert_facegen.md#skyrim-skin
"""

import numpy as np
from scipy.spatial import cKDTree

#: Spreads, as shares of a texture's side, that tell a pattern: finer is grain, broader is shading.
_GRAIN, _SHADING = 8 / 1024, 40 / 1024

#: Contrast of such a pattern from which a skin is all paint. See: docs/commentary/asset_convert_facegen.md#patterned-skins
_PATTERNED = 0.06

#: Spread of what counts as a broad area of the face, and how far its color may stray from the face's average.
_BROAD, _STRAY = 0.05, 0.10

#: On a young face and an old one: spread of the source's soft colors, share of its relief kept, and its steepest slope.
_SOFT, _RELIEF, _STEEP = (24 / 1024, 12 / 1024), (0.5, 0.9), (0.22, 0.37)

#: How little the skin at the eyes and at the brows counts, and is changed, when light is told from pigment.
_EYE_SHARE, _BROW_SHARE = 0.8, 0.9

#: Years at which a face starts to be old, and at which it is.
_YOUNG, _OLD = 30, 55


def _step(values: np.ndarray, low: float, high: float) -> np.ndarray:
    """0 at `low` and under it, 1 at `high` and over it."""
    return ((values - low) / (high - low)).clip(0, 1)


def _stirred(head, *names) -> np.ndarray:
    """How much each vertex moves in the expressions, 1 being the most."""
    size = np.max([np.linalg.norm(head.moved[name], axis=1) for name in names], axis=0)
    return size / size.max()


def painted_features(head) -> tuple:
    """Per vertex of a Skyrim head's `Tri`, 0..1: (eyes, lips and the groove above them; brows, the skin between, the nose's sides).

    Skyrim paints a line in that groove, beside the nose and at the eye's corner, where another face's do not fall.
    """
    verts, lids = head.verts, head.verts[_stirred(head, 'blinkleft', 'blinkright') > 0.25]
    eyes = 1 - _step(cKDTree(lids).query(verts)[0], 0.25, 1.0)
    lips = _step(_stirred(head, 'bmp'), 0.25, 0.55)
    brows = _step(_stirred(head, 'browupleft', 'browupright'), 0.12, 0.37)
    off, up = np.abs(verts[:, 0]), verts[:, 2]
    front = verts[:, 1] > np.percentile(verts[:, 1], 60)
    mouth, brow = verts[lips > 0.5], verts[brows > 0.5]
    half, nose, level = np.ptp(mouth[:, 0]) / 2, verts[verts[:, 1].argmax()][2], lids[:, 2].mean()
    groove = (1 - _step(off, 0.4 * half, 0.75 * half)) * (up > mouth[:, 2].mean()) * (1 - _step(up, nose - 0.3, nose)) * front
    inner, low, high = np.abs(brow[:, 0]).min() + 1.0, brow[:, 2].min(), brow[:, 2].max()
    between = (1 - _step(off, inner, inner + 0.5)) * _step(up, low - 0.4, low) * (1 - _step(up, high, high + 0.4)) * front
    beside = (1 - _step(off, 0.75 * half, half)) * _step(up, nose - 0.6, nose - 0.2) * (1 - _step(up, level - 0.3, level + 0.2)) * front
    return np.max([eyes, lips, groove], axis=0), np.max([brows, between, beside], axis=0)


def pigment(head) -> tuple:
    """Per vertex of a Skyrim head's `Tri`, 0..1: (the lips, how plain the skin is: least at the brows and the rims of the eyes)."""
    lids = head.verts[_stirred(head, 'blinkleft', 'blinkright') > 0.25]
    eyes = 1 - _step(cKDTree(lids).query(head.verts)[0], 0.15, 0.6)
    brows = _step(_stirred(head, 'browupleft', 'browupright'), 0.12, 0.37)
    return _step(_stirred(head, 'bmp'), 0.25, 0.55), (1 - _EYE_SHARE * eyes) * (1 - _BROW_SHARE * brows)


def contrast(layout, colors: np.ndarray) -> float:
    """The contrast of the pattern in a skin's (N,3) `colors`, outside its features."""
    gray = colors.mean(axis=1, keepdims=True).astype(np.float32) + 0.02
    band = np.log(layout.spread(gray, _GRAIN) / layout.spread(gray, _SHADING))
    weight = layout.keep * (1 - layout.paint)
    middle = (band * weight).sum() / weight.sum()
    return float(np.sqrt(((band - middle) ** 2 * weight).sum() / weight.sum()))


def patterned(layout, colors: np.ndarray) -> bool:
    """Whether a skin's (N,3) `colors` are markings, flesh or dirt rather than plain skin."""
    return contrast(layout, colors) > _PATTERNED


def kept_paint(layout, colors: np.ndarray) -> np.ndarray:
    """(N,1) share of the source's paint kept at each texel: its features, or all of a patterned skin."""
    return np.ones_like(layout.paint) if patterned(layout, colors) else layout.paint


def aged(decade: int) -> tuple:
    """(spread of the source's soft colors, share of its relief, its steepest slope) for a face of an age in decades."""
    old = float(_step(np.float64(decade * 10 + 5), _YOUNG, _OLD))
    return tuple(young + (elder - young) * old for young, elder in (_SOFT, _RELIEF, _STEEP))


def unevenness(layout, colors: np.ndarray) -> np.ndarray:
    """(N,3) logarithm of the color of the broad area around each texel over the face's average."""
    weight = (layout.keep + 1e-4).astype(np.float32)
    broad = layout.spread((colors * weight).astype(np.float32), _BROAD) / layout.spread(weight, _BROAD)
    return np.log(np.maximum(broad, 1e-3) / np.maximum((colors * weight).sum(axis=0) / weight.sum(), 1e-3))


def evened(layout, colors: np.ndarray, bare: np.ndarray) -> np.ndarray:
    """(N,3) `colors`, broad areas straying at most `_STRAY` more than the bare texture's `unevenness`.

    See: docs/commentary/asset_convert_facegen.md#two-tone
    """
    stray = unevenness(layout, colors) - bare
    return colors * np.exp(_STRAY * np.tanh(stray / _STRAY) - stray)
