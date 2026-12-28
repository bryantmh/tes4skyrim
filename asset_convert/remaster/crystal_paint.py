"""Paint a crystal for Skyrim's own multi-layer parallax shader, the one its Blackreach crystals are drawn with.

See: docs/commentary/asset_convert_remaster.md#crystal
"""
from pathlib import Path

import numpy as np

from asset_convert.remaster.bake import contrasted, sampled
from asset_convert.remaster.crystal import DEEP_HEIGHT, DEEP_REPEAT, DEEP_SHIFT, Crystal
from asset_convert.remaster.materials import srgb

#: What a surface reflects seen straight on, and how much more at its edge.
HEAD_ON, TO_EDGE = 0.04, 0.96
#: The normal, roughness and metal texture of a flat surface.
FLAT = (0.5, 0.5, 1.0, 1.0)
#: Cosines between view and surface that the drawn colors are fitted at, each counted by the area seen so.
ANGLES = np.linspace(0.1, 1, 10)
#: How far Skyrim's shader shifts the inner layer on the uv map for a thickness of 1.
SKYRIM_SHIFT = 0.0009765625
#: The least the inner layer covers where there is crystal: covering nothing it has no color.
LEAST_COVER = 0.05
#: Rows of a texture painted at once, to keep the memory small.
STRIP = 256
#: How bright metal among the crystal is painted.
METAL_SHADE = 0.55
#: Vanilla Skyrim's reflection for glass, and how strong its own crystals reflect.
CUBEMAP, REFLECTION = 'textures/cubemaps/shinyglass_e.dds'.replace('/', chr(92)), 0.3


# ----------------------------------------------------------------------------
#  The game's arithmetic
# ----------------------------------------------------------------------------

class Painter:
    """Draws a Crystal over one square of its uv map, seen from any angle."""

    def __init__(self, look: Crystal, files: dict, side: int, rows: slice):
        """Read the textures of `look` from `files`, {package in lower case: file}, for some `rows` of a square of `side` pixels."""
        self.look, self.of, self.files, self.side = look, dict(look.settings), files, side
        middle = (np.arange(side, dtype=np.float32) + 0.5) / side
        self.places = np.dstack(np.meshgrid(middle, middle[rows]))
        self.color = self._texture(look.color, self.places, 1)
        self.normal = self._texture(look.normal, self.places, 1) if look.normal else np.full(self.color.shape, FLAT, np.float32)
        self.layers = [(layer, *self._layer(layer, deep)) for layer, deep in look.layers]

    def number(self, name: str, otherwise: float = 0.0) -> float:
        """The setting's number."""
        return self.of.get(name, (otherwise,))[0]

    def _texture(self, name: str, places: np.ndarray, repeat: float) -> np.ndarray:
        """The texture `name` at `places`, repeated about `repeat` times over the square, 0 to 1 and as linear light."""
        shown = sampled(self.files[name.lower()], places.reshape(-1, 2), repeat / self.side)
        return shown.reshape(*places.shape[:2], 4).astype(np.float32)

    def _turned(self, x, y, angle: float) -> tuple:
        """The places x, y turned by `angle` around the middle of the texture."""
        sine, cosine = np.float32(np.sin(angle)), np.float32(np.cos(angle))
        return (x - 0.5) * cosine - (y - 0.5) * sine + 0.5, (x - 0.5) * sine + (y - 0.5) * cosine + 0.5

    def _layer(self, layer: str, deep: bool) -> tuple:
        """(cover over the square without the fading at the edge, depth as a shift on the uv map) of a layer."""
        x, y = self.places[..., 0], self.places[..., 1]
        if deep:
            across = down = self.number(DEEP_REPEAT, 1.0)
            places = self.places * across
        else:
            across, down, right, low = self.of[f'{layer}_TilingOffset']
            x, y = self._turned(x, y, np.radians(self.number(f'{layer}_Rotation')))
            places = np.dstack([x * across + right, y * down + low])
        channel = self.of['FirstLayerMap_Channel' if layer == 'FirstLayer' else f'{layer}_Channel']
        repeat = max(abs(across), abs(down), 1e-3)
        shown = self._texture(self.look.noise, places, repeat) @ np.asarray(channel, np.float32)
        if deep:
            depth = np.full(shown.shape, DEEP_SHIFT * self.number(DEEP_HEIGHT), np.float32)
        else:
            depth = self.number(f'{layer}_HeightRatioInput') * (0.5 - self.number(f'{layer}_BumpHeight') * shown)
        return contrasted(shown, self.number(f'{layer}_Contrast')), depth / repeat

    def _edge(self, part: str, facing: float) -> float:
        """How far `part` has gone over to how it looks at the edge, at the cosine `facing`."""
        share = HEAD_ON + TO_EDGE * max(1 - facing, 1e-4) ** self.number(f'{part}_FresnelExponent', 5.0)
        return float(contrasted(share, self.number(f'{part}_FresnelContrast')))

    def seen(self, facing: float) -> tuple:
        """(linear color, how much the layers cover) over the square, seen at the cosine `facing`."""
        plain = self.color[..., :3] * np.asarray(self.of.get('BC_ColorTint', (1.0,) * 3)[:3], np.float32)
        color, bare, light = plain, np.ones(plain.shape[:2], np.float32), self.number('EmissiveLayers_Intensity', 1.0)
        for layer, cover, _ in self.layers:
            cover = cover * (1 - self._edge(layer, facing))
            low, high = (np.asarray(self.of[f'{layer}_Color{end}'][:3], np.float32) for end in 'AB')
            own = (low + (high - low) * (cover * self.number(f'{layer}_Intensity', 1.0))[..., None]) * light
            color, bare = color + (own - color) * cover[..., None], bare * (1 - cover)
        if 'Silhouette_Color' in self.of:
            edge = self._edge('Silhouette', facing) * self.number('Silhouette_Intensity', 1.0)
            color = color + np.asarray(self.of['Silhouette_Color'][:3], np.float32) * edge
        color = color * self.number('LayerColorAdjustment', 1.0) * self._velvet(facing)
        return np.clip(plain + (color - plain) * self.solid()[..., None], 0, 1), 1 - bare

    def _velvet(self, facing: float) -> float:
        """How much darker the middle and brighter the edge of a velvety crystal is."""
        if 'FuzzyPower' not in self.of:
            return 1.0
        return 1 - self.number('FuzzyCoreDarkness') * facing + self.number('FuzzyEdgeBrightness') * (1 - facing) ** self.number('FuzzyPower')

    def solid(self) -> np.ndarray:
        """Where the crystal is, 0 to 1: a blade's grip can be on the same texture."""
        if 'OpacityMax' not in self.of:
            return np.ones(self.color.shape[:2], np.float32)
        least = self.number('OpacityMin')
        return np.clip(least + (self.number('OpacityMax', 1.0) - least) * self.color[..., 3], 0, 1)

    def depth(self) -> np.ndarray:
        """How far below the surface lies what is seen, as a shift on the uv map: each layer's by its cover."""
        total = weight = np.zeros(self.color.shape[:2], np.float32)
        for _, cover, depth in self.layers:
            total, weight = total * (1 - cover) + depth * cover, weight * (1 - cover) + cover
        return np.maximum(total / np.maximum(weight, 1e-3), 0)

    def surface(self) -> tuple:
        """(bumps as a normal texture's 0 to 255, roughness, metal) over the square."""
        x, y = (self.normal[..., i] * 2 - 1 for i in range(2))
        up, strength = np.sqrt(np.clip(1 - x * x - y * y, 0, 1)), self.number('Normal Strength', 1.0)
        x, y = x * strength, y * strength
        if self.look.bumps:
            inner, bent = self._inner_bumps()
            solid = self.solid()
            x, y, up = x + inner * solid, y + inner * solid, up + (0.675 * (bent + up * 0.5) - up) * solid
        bumps = np.dstack([x, y, up]) / np.sqrt(x * x + y * y + up * up)[..., None]
        rough = self._between('Roughness', self.normal[..., 2], 1.0)
        metal = self._between('Metallic', self.normal[..., 3], 0.0) if 'MetallicMax' in self.of else np.full(rough.shape, self.number('Metallic'))
        return (bumps + 1) * 127.5, np.clip(rough, 0, 1), np.clip(metal, 0, 1)

    def _between(self, name: str, share: np.ndarray, most: float) -> np.ndarray:
        """`share` of the way from the setting's least to its most."""
        least = self.number(f'{name}Min')
        return least + (self.number(f'{name}Max', most) - least) * share

    def _inner_bumps(self) -> tuple:
        """(how far the noise inside the crystal tilts its surface, how much that is bent)."""
        shift, repeat = self.of['ReflectionNoise_UVTranslation'], self.number('ReflectionNoise_Tiling', 1.0)
        more, wide = self.number('InnerNormals_Tiling', 1.0), self.number('Refraction', 1.0)
        turned = self._turned(*(self.places[..., i] * repeat + shift[i] for i in range(2)), self.number('ReflectionNoise_Rotation'))
        places = np.dstack(turned) + self.places * more
        noise = self._texture(self.look.bumps, places, repeat + more)[..., 0]
        inner = self._between('InnerNormal_', noise, 1.0) * self.number('InnerNormal_Strength', 1.0)
        bent = 1.0
        if self.look.bend:
            noise = self._texture(self.look.bend, places * wide, (repeat + more) * wide)[..., 0]
            bent = self.number('Refraction_Value', 1.0) * np.clip(self.number('RefractionNoise_Value', 1.0) * noise, 0, 1)
            bent = 1 + (bent - 1) * self.number('InnerNormal_RefractionInfluence')
        return inner * bent, bent


# ----------------------------------------------------------------------------
#  Skyrim's shader
# ----------------------------------------------------------------------------

def thickness(look: Crystal) -> float:
    """How thick Skyrim is told the inner layer is: enough for the deepest layer of `look`."""
    of, deepest = dict(look.settings), 0.0
    for layer, deep in look.layers:
        if deep:
            shift, repeat = DEEP_SHIFT * of[DEEP_HEIGHT][0], of[DEEP_REPEAT][0]
        else:
            shift = of[f'{layer}_HeightRatioInput'][0] * (0.5 - min(of[f'{layer}_BumpHeight'][0], 0))
            repeat = max(abs(r) for r in of[f'{layer}_TilingOffset'][:2])
        deepest = max(deepest, shift / max(repeat, 1e-3))
    return deepest / SKYRIM_SHIFT


def crystal_pages(look: Crystal, files: dict, side: int) -> tuple:
    """(RGBA of the outer layer, its bumps, roughness and reflection, RGBA of the inner one)."""
    strips = [_strip(look, files, side, slice(at, at + STRIP)) for at in range(0, side, STRIP)]
    return tuple(np.concatenate(pages) for pages in zip(*strips))


def _strip(look: Crystal, files: dict, side: int, rows: slice) -> tuple:
    """Some `rows` of `crystal_pages`, colors and bumps 0 to 255 and the others 0 to 1.

    Skyrim mixes the inner layer in by `facing * (1 - the outer one's alpha)`, a straight line: the one nearest to what the
    game draws at each angle.
    """
    painter = Painter(look, files, side, rows)
    solid, weights = painter.solid(), ANGLES / ANGLES.sum()
    middle = float(weights @ ANGLES)
    spread = float(weights @ (ANGLES - middle) ** 2)
    mean = slope = 0
    bumps, rough, metal = painter.surface()
    shade = (1 - (1 - METAL_SHADE) * metal)[..., None]
    for facing, weight in zip(ANGLES, weights):
        color = srgb(painter.seen(facing)[0]) * shade
        mean, slope = mean + weight * color, slope + weight * (facing - middle) / spread * color
    outer = np.clip(mean - slope * middle, 0, 1)
    front = np.clip(mean + slope * (1 - middle), 0, 1)
    needed = np.where(front > outer, (front - outer) / np.maximum(1 - outer, 1e-3), (outer - front) / np.maximum(outer, 1e-3)).max(2)
    cover = np.clip(np.maximum(painter.seen(1.0)[1], needed), LEAST_COVER, 1) * solid
    wide = np.maximum(cover, 1e-3)[..., None]
    inner = np.clip((front - (1 - wide) * outer) / wide, 0, 1)
    depth = np.clip(painter.depth() / max(thickness(look) * SKYRIM_SHIFT, 1e-6), 0, 1)
    return _bytes(outer, 1 - cover), bumps, rough, np.maximum(metal, solid), _bytes(inner, depth)


def _bytes(color: np.ndarray, alpha: np.ndarray) -> np.ndarray:
    """RGBA bytes of a color and alpha of 0 to 1."""
    return (np.dstack([color, alpha]) * 255).round().astype(np.uint8)


def layered(shader, folder: Path, key: str, thick: float):
    """`shader`, a plain lighting property, as Skyrim's own crystals have it: `<key>_i` seen below the surface."""
    shader.skyrim_shader_type = 11
    shader.shader_flags_2.slsf_2_multi_layer_parallax = shader.shader_flags_2.slsf_2_env_map_light_fade = 1
    shader.parallax_inner_layer_thickness, shader.parallax_refraction_scale = thick, 0.0
    shader.parallax_inner_layer_texture_scale.u = shader.parallax_inner_layer_texture_scale.v = 1.0
    shader.parallax_envmap_strength = REFLECTION
    textures = shader.texture_set.textures
    textures[4] = CUBEMAP.encode()
    for slot, suffix in ((5, '_m'), (6, '_i')):
        textures[slot] = str(folder / f'{key}{suffix}.dds').replace('/', chr(92)).encode()
    return shader
