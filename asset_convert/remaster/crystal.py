"""The settings of the game's crystal material, which draws its gems, glass blades and amber.

See: docs/commentary/asset_convert_remaster.md#crystal
"""
from dataclasses import dataclass

#: The master material of every crystal.
CRYSTAL = 'materials/m_prop_crystal'
#: A crystal's layers, outermost first.
LAYERS = ('FirstLayer', 'SecondLayer', 'ThirdLayer')
#: The settings of a last layer that is seen through a surface: its repeats, and its depth in DEEP_SHIFT.
DEEP_REPEAT, DEEP_HEIGHT, DEEP_SHIFT = 'ThirdParallaxTiling', 'ThirdHeightRatio', 0.3
#: The settings that name the noise in the layers, the one read first.
NOISES = ('EmissiveLayerMap_Override', 'FirstLayerMap')
#: The engine's normal texture of a flat surface, which the game does not ship as its own.
NO_BUMPS = '/Engine/Engine_MI_Shaders/T_Normal'
#: What only a stone that flickers has.
FLICKERS = 'CustomEmissiveIntensity'


@dataclass(frozen=True)
class Crystal:
    """A crystal material: its color and normal textures, the noise in its layers, in its surface and the one that bends
    that, and its settings as (name, numbers)."""

    color: str
    normal: str
    noise: str
    bumps: str
    bend: str
    settings: tuple

    @property
    def textures(self) -> set:
        """The texture packages it is painted from."""
        return {self.color, self.normal, self.noise, self.bumps, self.bend} - {''}

    @property
    def layers(self) -> list:
        """[(layer, whether it is seen through a surface)], outermost first."""
        names = dict(self.settings)
        return [(layer, layer == LAYERS[2] and DEEP_REPEAT in names) for layer in LAYERS if f'{layer}_ColorB' in names]


def crystal(values: dict, numbers: dict, shaders: bytes) -> Crystal:
    """The Crystal of the `values` a material sets, the `numbers` its `shaders` read and their defaults; raises ValueError for
    one that flickers or whose textures are not known."""
    if FLICKERS in numbers:
        raise ValueError('its stone flickers')
    settings = tuple(sorted((name, tuple(values.get(name, default))) for name, default in numbers.items() if isinstance(name, str)))
    noise = next((n for n in NOISES if n.encode() in shaders), '')
    inside = ('Normal Inside Map', 'Refraction Noise') if 'InnerNormal_Strength' in numbers else ('', '')
    color, normal, noise, bumps, bend = (values.get(name, '') for name in ('BaseColor Map', 'NNR Map', noise, *inside))
    found = Crystal(color, '' if normal == NO_BUMPS else normal, noise, bumps, bend, settings)
    if not color or not normal or (found.layers and not noise):
        raise ValueError('a crystal without its textures')
    return found
