"""FO3/FNV gun scopes as Skyrim overlay movies: the Scope Model (WEAP MOD3) drawn flat, and the host that shows one.

The game draws a scoped gun's model full-screen while the player zooms, the camera looking along +Y. Here
each shape is rasterized front-on in that order, far to near, through its own NiAlphaProperty blend, into
one premultiplied bitmap: an additive shape leaves color above alpha, which Scaleform's premultiplied
blend adds to the game behind. The host movie loads the picture movie `_root.scopeMovie` names.

See: docs/commentary/tes_runtime_guns.md#scope-overlay
"""

import re
from pathlib import Path

import numpy as np

from asset_convert.nif.sse_nif import read_nif
from asset_convert.ui import swf
from asset_convert.ui.avm1 import assemble, call, get, set_member

#: The host movie under Interface/, as LegacyRuntime loads it.
HOST_MOVIE = 'fallout_scope.swf'

#: The picture movies' folder under Interface/.
SCOPE_DIR = 'TESRuntime/Scopes'

#: Both movies' stage, pixels.
STAGE_W, STAGE_H = 1280, 720

#: Model units New Vegas shows top to bottom, around the model's origin (measured on its own screen).
VIEW_UNITS = 592.0

#: Bitmap pixels per model unit (the mil-dot reticle's texture has 1.38 texels per unit).
PIXELS_PER_UNIT = 1.5

#: The NiAlphaProperty blend factors (by enum) that read only the shape's own color and alpha.
_FACTORS = {0: lambda c, a: np.ones_like(c), 1: lambda c, a: np.zeros_like(c), 2: lambda c, a: c,
            3: lambda c, a: 1.0 - c, 6: lambda c, a: np.repeat(a[:, None], 3, 1),
            7: lambda c, a: np.repeat(1.0 - a[:, None], 3, 1)}

_HOLDER = 'holder'
_VARIABLE = 'scopeMovie'


# ---------------------------------------------------------------------------
#  Names
# ---------------------------------------------------------------------------

def model_key(model: str) -> str:
    """A model path as the archives key it: lowercase, single backslashes, under meshes\\."""
    path = re.sub(r'[\\/]+', r'\\', model.strip()).lower()
    return path if path.startswith('meshes\\') else 'meshes\\' + path


def scope_movie_path(plugin: str, model: str) -> str:
    """Where `plugin`'s picture of scope `model` ships, relative to Interface/."""
    return f'{SCOPE_DIR}/{Path(plugin).stem}/{model_key(model).rsplit(chr(92), 1)[-1].rsplit(".", 1)[0]}.swf'


# ---------------------------------------------------------------------------
#  Drawing the model
# ---------------------------------------------------------------------------

def _shapes(nif) -> list:
    """[(shape, data, 4x4 row-vector world transform)] of every shown geometry."""
    out = []

    def walk(node, parent):
        """Record `node`'s geometry, then walk its children."""
        if node is None or getattr(node, 'flags', 0) & 1:
            return
        m = np.array(node.get_transform().as_list()) @ parent
        data = getattr(node, 'data', None)
        if data is not None and hasattr(data, 'get_triangles') and getattr(data, 'num_vertices', 0):
            out.append((node, data, m))
        for child in getattr(node, 'children', None) or []:
            walk(child, m)

    for root in nif.roots:
        walk(root, np.eye(4))
    return out


def _texture(shape) -> str:
    """The base texture path a shape names, lowercase, or ''."""
    for prop in list(shape.properties) + [getattr(shape, 'shader_property', None)]:
        tset = getattr(prop, 'texture_set', None)
        if tset is not None and tset.num_textures and tset.textures[0]:
            return tset.textures[0].decode('latin-1').lower()
        if getattr(prop, 'has_base_texture', False) and prop.base_texture.source is not None:
            return bytes(prop.base_texture.source.file_name).decode('latin-1').lower()
    return ''


def scope_textures(nif_bytes: bytes) -> set:
    """The texture paths a scope model's shapes name."""
    return {t for t in (_texture(s) for s, _d, _m in _shapes(read_nif(nif_bytes))) if t}


def _blend(shape) -> tuple:
    """(source factor, destination factor, alpha-test threshold 0..1 or None) of a shape; opaque without blending.

    See: docs/commentary/tes_runtime_guns.md#scope-overlay
    """
    for prop in shape.properties:
        if type(prop).__name__ != 'NiAlphaProperty':
            continue
        flags = prop.flags
        test = prop.threshold / 255.0 if flags & 0x200 else None
        if not flags & 1:
            return _FACTORS[0], _FACTORS[1], test
        src, dst = (flags >> 1) & 0xF, (flags >> 5) & 0xF
        if src not in _FACTORS or dst not in _FACTORS:
            raise ValueError(f'{shape.name!r}: blend factors {src}/{dst} have no overlay equivalent')
        return _FACTORS[src], _FACTORS[dst], test
    return _FACTORS[0], _FACTORS[1], None


def _vertex_rgba(shape, data) -> np.ndarray:
    """Per-vertex RGBA 0..1: vertex colors where the data has them, times the material's alpha."""
    n = len(data.vertices)
    rgba = (np.array([(c.r, c.g, c.b, c.a) for c in data.vertex_colors], np.float64)
            if data.has_vertex_colors else np.ones((n, 4)))
    for prop in shape.properties:
        if type(prop).__name__ == 'NiMaterialProperty':
            rgba[:, 3] *= prop.alpha
    return rgba.clip(0.0, 1.0)


class _Canvas:
    """Premultiplied color and background transmittance over the model's X/Z extent."""

    def __init__(self, bounds: tuple):
        """An empty canvas over `bounds` (x0, z0, x1, z1) in model units."""
        self.bounds = bounds
        self.w = max(1, int(np.ceil((bounds[2] - bounds[0]) * PIXELS_PER_UNIT)))
        self.h = max(1, int(np.ceil((bounds[3] - bounds[1]) * PIXELS_PER_UNIT)))
        self.color = np.zeros((self.h, self.w, 3))
        self.through = np.ones((self.h, self.w))

    def project(self, verts: np.ndarray) -> np.ndarray:
        """Pixel (x, y) of each model-space vertex."""
        x0, z1 = self.bounds[0], self.bounds[3]
        return np.stack([(verts[:, 0] - x0) * PIXELS_PER_UNIT, (z1 - verts[:, 2]) * PIXELS_PER_UNIT], 1)

    def draw(self, p: np.ndarray, rgba, blend: tuple) -> None:
        """Blend one triangle; `rgba(weights)` gives its straight RGBA at the covered pixel centers."""
        x0, y0 = np.maximum(np.floor(p.min(0)).astype(int), 0)
        x1, y1 = np.minimum(np.ceil(p.max(0)).astype(int), [self.w - 1, self.h - 1])
        (ax, ay), (bx, by), (cx, cy) = p
        den = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        if x1 < x0 or y1 < y0 or abs(den) < 1e-12:
            return
        ys, xs = np.mgrid[y0:y1 + 1, x0:x1 + 1] + 0.5
        w0 = ((by - cy) * (xs - cx) + (cx - bx) * (ys - cy)) / den
        w1 = ((cy - ay) * (xs - cx) + (ax - cx) * (ys - cy)) / den
        w2 = 1.0 - w0 - w1
        hit = (w0 >= 0) & (w1 >= 0) & (w2 >= 0)
        col = rgba((w0[hit], w1[hit], w2[hit]))
        src, dst, test = blend
        if test is not None:
            keep = col[:, 3] >= test
            hit[hit] = keep
            col = col[keep]
        c, a = col[:, :3], col[:, 3]
        keep_dst = dst(c, a)
        sub, through = self.color[y0:y1 + 1, x0:x1 + 1], self.through[y0:y1 + 1, x0:x1 + 1]
        sub[hit] = src(c, a) * c + keep_dst * sub[hit]
        through[hit] = keep_dst.mean(1) * through[hit]

    def argb(self) -> bytes:
        """The bitmap as DefineBitsLossless2 ARGB bytes: alpha the cover, color premultiplied (above alpha where added)."""
        out = np.concatenate([(1.0 - self.through)[..., None], self.color], 2)
        return (out.clip(0.0, 1.0) * 255.0 + 0.5).astype(np.uint8).tobytes()


def _sampler(vrgba: np.ndarray, uv, tri, image):
    """`rgba(weights)` for one triangle: interpolated vertex RGBA times the texture's nearest texel."""
    def rgba(w):
        """Straight RGBA at the pixels whose barycentric weights are `w`."""
        col = sum(w[k][:, None] * vrgba[tri[k]] for k in range(3))
        if image is None or uv is None:
            return col
        th, tw = image.shape[:2]
        u = sum(w[k] * uv[tri[k], 0] for k in range(3))
        v = sum(w[k] * uv[tri[k], 1] for k in range(3))
        tx = (np.mod(u, 1.0) * tw).astype(np.int64).clip(0, tw - 1)
        ty = (np.mod(v, 1.0) * th).astype(np.int64).clip(0, th - 1)
        return col * image[ty, tx]
    return rgba


def _layers(nif_bytes: bytes) -> list:
    """[(depth along +Y, shape, data, model-space verts, triangles)] of a model's shown shapes."""
    layers = []
    for shape, data, m in _shapes(read_nif(nif_bytes)):
        verts = (np.array([(v.x, v.y, v.z, 1.0) for v in data.vertices]) @ m)[:, :3]
        tris = np.array(list(data.get_triangles()), np.int64).reshape(-1, 3)
        layers.append((verts[:, 1].mean(), shape, data, verts, tris))
    return layers


def render_scope(nif_bytes: bytes, textures: dict) -> _Canvas:
    """Draw a scope model front-on, far shapes first; `textures` is {lowercase path: RGBA PIL image}."""
    layers = _layers(nif_bytes)
    allv = np.vstack([layer[3] for layer in layers])
    canvas = _Canvas((allv[:, 0].min(), allv[:, 2].min(), allv[:, 0].max(), allv[:, 2].max()))
    for _depth, shape, data, verts, tris in sorted(layers, key=lambda layer: -layer[0]):
        image = textures.get(_texture(shape))
        image = None if image is None else np.asarray(image.convert('RGBA'), np.float64) / 255.0
        uv = np.array([(t.u, t.v) for t in data.uv_sets[0]]) if len(data.uv_sets) else None
        vrgba, blend, p = _vertex_rgba(shape, data), _blend(shape), canvas.project(verts)
        for tri in tris:
            canvas.draw(p[tri], _sampler(vrgba, uv, tri, image), blend)
    return canvas


# ---------------------------------------------------------------------------
#  Movies
# ---------------------------------------------------------------------------

def _movie(tags: list) -> bytes:
    """A compressed one-frame AS2 movie of `tags` on the STAGE_W x STAGE_H stage."""
    movie = swf.Swf(8, swf.pack_rect(0, STAGE_W * swf.TWIPS, 0, STAGE_H * swf.TWIPS), 30 << 8, 1,
                    tags + [swf.Tag(swf.TAG_SHOW_FRAME, b''), swf.Tag(swf.TAG_END, b'')])
    return movie.serialize(compress=True)


def scope_movie(canvas: _Canvas) -> bytes:
    """The picture movie: the drawn model placed so the stage shows VIEW_UNITS tall around its origin."""
    k = STAGE_H / VIEW_UNITS
    x0, _z0, _x1, z1 = canvas.bounds
    rect = (STAGE_W / 2 + x0 * k, STAGE_H / 2 - z1 * k, canvas.w / PIXELS_PER_UNIT * k, canvas.h / PIXELS_PER_UNIT * k)
    return _movie([swf.define_bits_lossless2(1, canvas.w, canvas.h, canvas.argb()),
                   swf.define_shape3_bitmap_rects(2, [(1, *rect, (canvas.w, canvas.h))]),
                   swf.place_object2(1, 2)])


def host_movie() -> bytes:
    """The host: an empty `holder` clip that loads `_root.scopeMovie` each time that variable changes."""
    changed = (get('_root', _VARIABLE) + get('_root', 'shown') + ['Equals2', ('if', 'same')]
               + set_member(('_root',), 'shown', get('_root', _VARIABLE))
               + call(('_root', _HOLDER), 'loadMovie', [get('_root', _VARIABLE)]) + ['Pop', ('label', 'same')])
    program = set_member(('_root',), 'onEnterFrame', [('function', (), changed)]) + ['Stop']
    return _movie([swf.define_sprite(1, []), swf.place_object2(1, 1, name=_HOLDER),
                   swf.do_action(assemble(program))])
