"""What a cooked Oblivion Remastered material draws with: its textures, tint and color adjustment.

A material instance saves only what it changes; the rest is its parent's. See: docs/commentary/asset_convert_remaster.md#colors
"""
import re
import struct
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from asset_convert.remaster import layers
from asset_convert.remaster.package import Package, unversioned

#: Why a model with a layered, crystal or liquid material keeps its original.
PLAIN = 'its material is not one color and one normal texture'
RECOLORED = 'its material recolors the texture in a way not read'
#: The export class of a material that has a parent.
INSTANCE = 'MaterialInstanceConstant'
#: Unreal's property numbers of a material instance: its parent, then its scalar, color, double and texture values.
PARENT, SCALARS, COLORS, DOUBLES, TEXTURES = 10, 14, 15, 16, 17
#: How one value of each list is saved.
VALUE = {SCALARS: '<f', COLORS: '<4f', DOUBLES: '<4d', TEXTURES: '<i'}
#: The property between references and one-byte flags: a flag and a reference (4 bytes each), then a struct of flags.
NANITE_OVERRIDE = 11
#: What a package holding its own compiled shaders contains. The settings those shaders use are named in it.
SHADERS = b'FMaterialShaderMapContent'
#: A setting that changes the drawn color, or draws a liquid.
RECOLOR = re.compile(r'^(?!SubSurface|Emissive|Opacity|Specular|DirtMask).*(Tint|Adjustment|Desaturation|Control|ColorA|Liquid|Summon)')
#: Settings read: a color laid over, and (how much of it, brightness, desaturation); and one that varies placed copies.
TINT, ADJUSTMENT, VARIATION = 'BaseTint', 'Base Color Adjustment', 'ColorVariationDesaturation'
#: The color laid over where the shaders read one and nobody set it.
WHITE = (1.0, 1.0, 1.0)
#: The rarer master materials read: leaves, and the bones they draw as clutter. A ghost's or a crystal's is not.
OTHER_MASTERS = ('materials/m_foliage_nanite', 'materials/m_char_base')
#: The common master material, and the settings that name its color map and, by the kind it draws with, its normal map.
MASTER, COLOR_MAP, NORMAL_MAPS = 'materials/m_basematerial', 'BaseColor Map', ('NNRM Map', 'NNRE Map', 'NNR Map')
#: The normal map kinds read: normal x, normal y and roughness, then nothing, metal, glow, translucency or scatter.
NORMAL_KINDS = ('NNR', 'NNRM', 'NNRE', 'NNRT', 'NNRS')
#: The game's stand-ins for a texture a material leaves out, below their folder and `T_`.
DEFAULTS = ('/NNRE', '/NNR', '/NNRM')
#: How much each color counts in Unreal's desaturation.
GRAY = (0.3, 0.59, 0.11)


@dataclass(frozen=True)
class Look:
    """How a material is drawn: its color and normal texture packages, whether they cut out leaves, its recolor, and
    whether it reflects as metal."""

    color: str
    normal: str
    leaf: bool
    tint: tuple = None
    tint_amount: float = 1.0
    brightness: float = 1.0
    desaturation: float = 0.0
    metal: bool = False

    @property
    def kind(self) -> str:
        """The normal texture's kind, one of NORMAL_KINDS."""
        return self.normal.rsplit('_', 1)[1]

    @property
    def recolored(self) -> bool:
        """Whether the texture is drawn in other colors than its own."""
        return (self.tint, self.brightness, self.desaturation) != (None, 1.0, 0.0)

    def recolor(self, pixels: np.ndarray) -> np.ndarray:
        """RGB [h, w, 3] of 0 to 255 as the material draws them; the arithmetic is done on linear light."""
        light = linear(pixels / 255)
        if self.tint:
            light += (overlaid(light, np.asarray(self.tint, light.dtype)) - light) * self.tint_amount
        light *= self.brightness
        light += (light @ np.asarray(GRAY, light.dtype)[:, None] - light) * self.desaturation
        return srgb(np.clip(light, 0, 1)) * 255


def overlaid(below: np.ndarray, above) -> np.ndarray:
    """`above` laid over `below` as image editors' overlay does."""
    return np.where(below >= 0.5, 1 - 2 * (1 - below) * (1 - above), 2 * below * above)


def linear(color: np.ndarray) -> np.ndarray:
    """Linear light of sRGB values of 0 to 1."""
    return np.where(color <= 0.04045, color / 12.92, ((color + 0.055) / 1.055) ** 2.4)


def srgb(light: np.ndarray) -> np.ndarray:
    """sRGB values of linear light of 0 to 1."""
    return np.where(light <= 0.0031308, light * 12.92, 1.055 * light ** (1 / 2.4) - 0.055)


def _entry(package: Package, body: bytes, at: int, form: str) -> tuple:
    """(setting, its value, the offset after) of one saved value: what it sets, the value, and an id."""
    fields, zero, at = unversioned(body, at)
    setting, at = layers.setting(package, body, at)
    value = (0.0,) * (4 if '4' in form else 1)
    if 1 in fields and 1 not in zero:
        value = struct.unpack_from(form, body, at)
        at += struct.calcsize(form)
    return setting, value, at + (16 if 2 in fields and 2 not in zero else 0)


def _past(body: bytes, at: int, number: int) -> int:
    """The offset after the property `number`, one before SCALARS, saved at `at`."""
    if number == NANITE_OVERRIDE:
        flags, zero, at = unversioned(body, at + 8)
        return at + len(flags) - len(zero)
    return at + (1 if number > NANITE_OVERRIDE else 4)


def instance_values(package: Package) -> tuple:
    """(parent material package, {setting: tuple of numbers, or a texture package}, its layers.Stack) of a material
    instance; a setting is a name, or for one of a layer (name, owner, layer)."""
    body = package.body()
    found, zero, at = unversioned(body, 0)
    parent, values = '', {}
    for number in (n for n in found if n not in zero and n <= TEXTURES):
        if number < SCALARS:
            if number == PARENT:
                parent = package.imported(struct.unpack_from('<i', body, at)[0])
            at = _past(body, at, number)
            continue
        count = struct.unpack_from('<i', body, at)[0]
        at += 4
        for _ in range(count):
            name, value, at = _entry(package, body, at, VALUE[number])
            values[name] = package.imported(value[0]) if number == TEXTURES else value
    return parent, values, layers.stack(package, body, [n for n in found if n not in zero and n > TEXTURES], at)


class Materials:
    """The game's materials, each read once."""

    def __init__(self, remaster):
        """Read materials unpacked by `remaster`."""
        self.remaster, self.read, self.stacks = remaster, {}, {}

    def unpack(self, names) -> None:
        """Unpack and read the materials `names`, and every material above them."""
        wanted = {n.lower() for n in names} - self.read.keys()
        while wanted:
            wanted &= self.remaster.packages.keys()
            self.remaster.unpack(wanted)
            parents = set()
            for name in wanted:
                package = Package(self.remaster.path(name))
                parent, values, stack = instance_values(package) if INSTANCE in package.names else ('', {}, None)
                self.stacks[name] = stack
                self.read[name] = (parent.lower(), values, package.data if SHADERS in package.data else b'')
                parents.add(parent.lower())
            wanted = parents - self.read.keys() - {''}

    def _whole(self, name: str) -> tuple:
        """({setting: value} of the material `name` and those above it, the shaders it draws with, its master)."""
        values, shaders, master, name = {}, b'', '', name.lower()
        while name in self.read:
            master, (name, own, compiled) = name, self.read[name]
            values, shaders = {**own, **values}, shaders or compiled
        return values, shaders, master

    def look(self, name: str) -> Look:
        """How the material `name` is drawn; raises ValueError when it is not a plain one."""
        values, shaders, master = self._whole(name)
        if master == MASTER:
            color = [values.get(COLOR_MAP, '')]
            normal = [values.get(n, '') for n in NORMAL_MAPS if n.encode() in shaders]
        else:
            color, normal = self._named_textures(name) if master in OTHER_MASTERS else ([], [])
        if len(color) != 1 or len(normal) != 1 or normal[0].rsplit('_', 1)[-1] not in NORMAL_KINDS or not color[0]:
            raise ValueError(PLAIN)
        used = {n: v for n, v in values.items() if isinstance(n, str) and RECOLOR.search(n) and n.encode() in shaders}
        tint, adjustment = used.pop(TINT, WHITE if TINT.encode() in shaders else None), used.pop(ADJUSTMENT, (1.0, 1.0, 0.0, 1.0))
        used.pop(VARIATION, None)
        if used:
            raise ValueError(RECOLORED)
        named = self.remaster.references(name)
        return Look(color[0], normal[0], any('Foliage' in n or 'Bush' in n for n in named), tint and tint[:3],
                    *adjustment[:3])

    def coats(self, name: str) -> tuple:
        """The Coats the layered material `name` paints, bottom first; None when it is not layered, ValueError when they
        cannot be read."""
        values, _, master = self._whole(name)
        if master != layers.LAYERED:
            return None
        chain, above = [], name.lower()
        while self.stacks.get(above):
            chain.append(above)
            above = self.read[above][0]
        compiled = next((n for n in chain if self.read[n][2]), None)
        whole = next((self.stacks[n] for n in chain if self.stacks[n].layers), None)
        if not compiled or not whole:
            raise ValueError(PLAIN)
        switches = {k: v for n in reversed(chain) for k, v in self.stacks[n].switches.items()}
        found = layers.Settings(values, switches, layers.settings(Package(self.remaster.path(compiled))))
        return tuple(layers.coats(found, whole.layers, whole.blends))

    def _named_textures(self, name: str) -> tuple:
        """([color textures], [normal ones]) by file name of a material under a rarer master; none when it has others."""
        textures = {n for n in self._textures(name) if '/' + n.rsplit('/T_', 1)[1] not in DEFAULTS}
        color = [n for n in textures if n.endswith('_D')]
        normal = [n for n in textures if n.rsplit('_', 1)[-1] in NORMAL_KINDS]
        return (color, normal) if len(textures) == 2 else ([], [])

    def _textures(self, name: str) -> list:
        """The textures the material `name` names; a color or normal one it does not name is its parent's."""
        named = [n for n in self.remaster.references(name) if '/T_' in n]
        parent = self.read[name.lower()][0]
        if '/mic_' in parent and '/mic_t_' not in parent:
            above = self._textures(parent)
            for kinds in (('D',), NORMAL_KINDS):
                if not any(n.rsplit('_', 1)[-1] in kinds for n in named):
                    named += [n for n in above if n.rsplit('_', 1)[-1] in kinds]
        return named


def texture_key(look: Look) -> str:
    """The file stem of a look's textures; one drawn in other colors has a file of its own."""
    stem = Path(look.color).name.lower().removeprefix('t_').removesuffix('_d')
    if not look.recolored:
        return stem
    return stem + '_' + ''.join(f'{round(min(max(v, 0), 2.55) * 100):02x}' for v in (*(look.tint or ()), look.tint_amount, look.brightness, look.desaturation))
