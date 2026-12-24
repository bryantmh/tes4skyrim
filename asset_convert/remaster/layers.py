"""What a layered Oblivion Remastered material paints, coat by coat: a tiling texture or a flat color each, through a mask.

See: docs/commentary/asset_convert_remaster.md#layers
"""
import re
import struct
from dataclasses import dataclass, replace

from asset_convert.remaster.package import Package, unversioned

#: The master material of furniture, chests and rugs.
LAYERED = 'materials/m_layered_base'
#: Whose a setting is: a layer's, or the blend's that puts the next layer on.
LAYER, BLEND = 0, 1
#: Properties holding a material's drawing overrides (one byte a setting, but four for one) and its own layers.
OVERRIDES, STATICS, WIDE_OVERRIDE = 21, 22, 17
#: Bytes of an editor's id.
ID_BYTES = 16
#: The first name in the table of names before a compiled material, and how many bytes after it the image can start.
FIRST_NAME, IMAGE_HEADERS = b'FMaterialShaderMapContent', range(60, 100)
#: Where the image lists the sums done before drawing, the bytes of each, and where it lists their parts.
SUMS, SUM, PARTS = 112, 16, 128
#: Where the image lists the number and texture settings its shaders read, and the numbers' defaults.
NUMBERS, TEXTURES, DEFAULTS = 144, 160, 360
#: Bytes of one listed setting, and where in it are its layer, whose it is, its type and its default's place.
SETTING, INDEX, OWNER, TYPE, DEFAULT = 28, 12, 16, 20, 24
#: The first texture in every compiled material's list.
FIRST_TEXTURE = 'Good64x64TilingNoiseHighFreq'
#: The game's own copies of the engine's textures.
OWN_COPIES = {'/SpeedTreeImporter/SpeedTree9/game_wind_noise': 'Materials/T_game_wind_noise'}
#: How a default is saved, by type: a number, a color, four doubles.
SAVED = {0: '<f', 1: '<4f', 2: '<4d'}
#: What each blend calls its mask's settings, and what the ones for ready-made colors are called.
BASE_MASK, DIRT_MASK = 'Blend_Mask_', 'Dirt_Mask_'
#: Settings that draw something this leaves out: moving, see-through, shining or placed by where the thing stands.
UNREAD = ('WA_Tiling', 'Emissive_Power', 'EmissiveColor', 'Animation_Speed_X', 'Object_Radius', 'Outline_Color', 'Normal Map',
          'Breakup_WA_Tiling')
#: Functions that paint by weather or region, or not at all, and count for nothing indoors.
UNPAINTED = ('blenddebug', 'basedebug', 'autobiome', 'autosnow', 'empty', 'tamriel_moss', 'tamrielmoss')


# ----------------------------------------------------------------------------
#  Coats
# ----------------------------------------------------------------------------

@dataclass(frozen=True)
class Tiling:
    """How a texture lies on a mesh: repeats, shift, and turn in degrees."""

    repeat: tuple = (1.0, 1.0)
    shift: tuple = (0.0, 0.0)
    turn: float = 0.0


@dataclass(frozen=True)
class Grain:
    """A tiling texture that breaks up a mask: which channel, and its contrast, least value and power."""

    texture: str
    tiling: Tiling
    channel: tuple
    contrast: float
    least: float
    power: float
    alpha: float = 0.0
    reach: float = 1.0
    multiplied: bool = False


@dataclass(frozen=True)
class Rise:
    """A mask by height on the thing: its shift, share of the thing's radius, contrast and strength, and its noise."""

    shift: float
    radius: float
    contrast: float
    strength: float
    noise: Grain
    noise_strength: float


@dataclass(frozen=True)
class Mask:
    """Where a coat lies: a channel of the mesh's own mask `sheet` ('' without one) or a Rise, and what breaks it up;
    `cut` is what the coat's own alpha of 0 and 1 leaves of it."""

    sheet: str
    channel: tuple
    contrast: float
    power: float
    opacity: float
    detail: Grain = None
    breakup: Grain = None
    rise: Rise = None
    twice: bool = False
    cut: tuple = None


@dataclass(frozen=True)
class Coat:
    """One layer: its color texture or `flat` color, what is done to them, its shine, and how it goes on those below;
    `flat_below` is its color where the mask thins out, `relief` a second normal map: (texture, Tiling, strength)."""

    color: str
    normal: str
    tiling: Tiling
    flat: tuple
    tint: tuple = None
    tint_amount: float = 0.0
    flat_below: tuple = None
    multiply: float = 1.0
    desaturation: float = 0.0
    fuzz: float = 0.0
    bump: float = 1.0
    relief: tuple = None
    rough: tuple = (0.0, 1.0)
    metal: tuple = (0.0, 0.0)
    metal_map: bool = False
    varied: tuple = None
    mask: Mask = None
    dirt: bool = False
    overlay: bool = False
    amount: float = 1.0
    bumps_add: bool = False


def textures_of(coats: tuple) -> set:
    """Every texture package `coats` are painted with."""
    out = set()
    for coat in coats:
        mask = coat.mask or Mask('', (), 0, 0, 0)
        grains = [g for g in (mask.detail, mask.breakup, mask.rise and mask.rise.noise) if g]
        out |= {coat.color, coat.normal, mask.sheet, *(g.texture for g in grains)}
        out |= {coat.relief[0] if coat.relief else '', coat.varied[1] if coat.varied else ''}
    return out - {''}


# ----------------------------------------------------------------------------
#  A material's own stack
# ----------------------------------------------------------------------------

@dataclass(frozen=True)
class Stack:
    """What a layered material sets for good: {(name, owner, layer): on or off}, its layers' functions and its blends'."""

    switches: dict
    layers: list
    blends: list


def setting(package: Package, body: bytes, at: int) -> tuple:
    """(what a saved setting is called, the offset after it): its name, or for a layer's (name, owner, layer)."""
    parts, zero, at = unversioned(body, at)
    name, owner, layer = package.names[0], LAYER, 0
    for part in (p for p in parts if p not in zero):
        if part == 0:
            name, at = package.names[struct.unpack_from('<i', body, at)[0]], at + 8
        elif part == 1:
            owner, at = body[at], at + 1
        else:
            layer, at = struct.unpack_from('<i', body, at)[0], at + 4
    return (name if owner not in (LAYER, BLEND) or layer < 0 else (name, owner, layer)), at


def stack(package: Package, body: bytes, saved: list, at: int) -> Stack:
    """The Stack among the properties `saved` from offset `at`; None for a material without layers."""
    if not any('/ML_AddMask' in name for name, _ in package.imports):
        return None
    if OVERRIDES in saved:
        found, zero, at = unversioned(body, at)
        at += sum(4 if n == WIDE_OVERRIDE else 1 for n in found if n not in zero)
    switches, functions = {}, ([], [])
    if STATICS in saved:
        found, zero, at = unversioned(body, at)
        if 0 in found and 0 not in zero:
            switches, at = _switches(package, body, at)
        if 1 in found and 1 not in zero:
            functions = _functions(package, body, at)
    return Stack(switches, *functions)


def _switches(package: Package, body: bytes, at: int) -> tuple:
    """({setting: on or off}, the offset after) of the saved switches."""
    count, at = struct.unpack_from('<i', body, at)[0], at + 4
    out = {}
    for _ in range(count):
        found, zero, at = unversioned(body, at)
        value, name = False, ''
        for part in (p for p in found if p not in zero):
            if part == 1:
                name, at = setting(package, body, at)
            else:
                value, at = (bool(body[at]) if part == 0 else value), at + (ID_BYTES if part == 3 else 1)
        out[name] = value
    return out, at


def _functions(package: Package, body: bytes, at: int) -> tuple:
    """(the layers' functions, the blends') of the saved stack, bottom first."""
    found, zero, at = unversioned(body, at)
    out = [[], []]
    for part in (p for p in found if p not in zero and p < 2):
        count = struct.unpack_from('<i', body, at)[0]
        out[part] = [package.imported(n) for n in struct.unpack_from(f'<{count}i', body, at + 4)]
        at += 4 + 4 * count
    return tuple(out)


# ----------------------------------------------------------------------------
#  The settings the shaders read
# ----------------------------------------------------------------------------

def settings(package: Package) -> tuple:
    """({setting: default} of the numbers, the same of the textures) that a material's compiled shaders read;
    raises ValueError when they are saved another way."""
    data = package.data
    names, end = _names(data)
    image = _image(data, end)
    size = struct.unpack_from('<I', data, image - 4)[0]
    numbers, textures = (_array(data, image, at) for at in (NUMBERS, TEXTURES))
    places = [first + SETTING * i for first, count in (numbers, textures) for i in range(count)]
    layer = {place: struct.unpack_from('<i', data, image + place + INDEX)[0] for place in places}
    named = _named(data, names, image + size, {p for p in places if layer[p] >= 0} | {*places[:numbers[1]]})
    defaults = _array(data, image, DEFAULTS)[0]

    def key(place):
        """What the setting at `place` is, and whose; a texture of no layer may have no name."""
        name = named.get(place, '')
        return (name, data[image + place + OWNER], layer[place]) if layer[place] >= 0 else name

    out = {}
    for place in places[:numbers[1]]:
        form = SAVED[data[image + place + TYPE]]
        value = struct.unpack_from(form, data, image + defaults + struct.unpack_from('<I', data, image + place + DEFAULT)[0])
        out[key(place)] = value
    numbered = {place: struct.unpack_from('<i', data, image + place + TYPE)[0] for place in places[numbers[1]:]}
    referenced = _referenced(package, max(numbered.values(), default=0))
    return out, {key(place): referenced[number] for place, number in numbered.items()}


def _referenced(package: Package, most: int) -> list:
    """The textures a compiled material refers to by numbers up to `most`; the engine's noise is always the first,
    and without that list each is ''."""
    data, known = package.data, len(package.imports)
    firsts = [struct.pack('<i', -number - 1) for number, (name, _) in enumerate(package.imports) if name == FIRST_TEXTURE]
    for at in (m.start() - 4 for m in re.finditer(b'|'.join(re.escape(f) for f in firsts), data) if m.start() >= 4):
        count = struct.unpack_from('<i', data, at)[0]
        if most < count < known:
            numbers = struct.unpack_from(f'<{count}i', data, at + 4)
            if all(-known <= number <= 0 for number in numbers):
                return [package.imported(number) for number in numbers]
    return [''] * (most + 1)


def _names(data: bytes) -> tuple:
    """(the names a compiled material refers to, the offset after them)."""
    at = data.find(FIRST_NAME) - 4
    if at < 4:
        raise ValueError('a material without its shaders')
    names = []
    for _ in range(struct.unpack_from('<i', data, at - 4)[0]):
        size = struct.unpack_from('<i', data, at)[0]
        names.append(data[at + 4:at + 3 + size].decode('latin1'))
        at += 4 + size + 4
    return names, at


def _image(data: bytes, end: int) -> int:
    """The offset of the compiled image after the names that end at `end`: where its lists follow one another."""
    for image in (end + header for header in IMAGE_HEADERS):
        (sums, count), (numbers, read) = (_array(data, image, at) for at in (SUMS, NUMBERS))
        if (count and _array(data, image, PARTS)[0] == sums + SUM * count
                and _array(data, image, TEXTURES)[0] == numbers + SETTING * read):
            return image
    raise ValueError('its settings are saved another way')


def _array(data: bytes, image: int, at: int) -> tuple:
    """(offset in the image, count) of the array whose header is at `at` of the image."""
    pointer, count = struct.unpack_from('<qi', data, image + at)
    return at + (pointer >> 24), count


def _named(data: bytes, names: list, at: int, wanted: set) -> dict:
    """{place in the image: name} covering `wanted`, from the lists of places by name saved somewhere after `at`."""
    for start in range(at, len(data) - 12):
        found, here = {}, start
        while here + 12 <= len(data):
            index, number, count = struct.unpack_from('<2iI', data, here)
            if not 0 < index < len(names) or number or not 0 < count < 4096 or here + 12 + 4 * count > len(data):
                break
            found |= dict.fromkeys(struct.unpack_from(f'<{count}I', data, here + 12), names[index])
            here += 12 + 4 * count
        if wanted <= found.keys():
            return found
    raise ValueError('its settings have no names')


# ----------------------------------------------------------------------------
#  From settings to coats
# ----------------------------------------------------------------------------

class Settings:
    """The settings of one layered material by name, owner and layer: its own and its parents', else the defaults."""

    def __init__(self, values: dict, switches: dict, read: tuple):
        """`values` and `switches` are those set, `read` what `settings` returns."""
        self.values, self.switches = values, switches
        self.numbers, self.textures = read

    def reads(self, name: str, owner: int, layer: int) -> bool:
        """Whether the shaders read the setting."""
        return (name, owner, layer) in self.numbers or (name, owner, layer) in self.textures

    def numbers_of(self, name: str, owner: int, layer: int, otherwise: tuple = (0.0,)) -> tuple:
        """The setting's numbers, `otherwise` when the shaders do not read it."""
        key = (name, owner, layer)
        return tuple(self.values.get(key, self.numbers[key])) if key in self.numbers else otherwise

    def number(self, name: str, owner: int, layer: int, otherwise: float = 0.0) -> float:
        """The setting's one number."""
        return self.numbers_of(name, owner, layer, (otherwise,))[0]

    def texture(self, name: str, owner: int, layer: int) -> str:
        """The setting's texture package, '' when the shaders do not read it; raises ValueError when it is not known."""
        key = (name, owner, layer)
        texture = (self.values.get(key) or self.textures[key]) if key in self.textures else ''
        if key in self.textures and not texture:
            raise ValueError('a layer without its texture')
        return OWN_COPIES.get(texture, texture)

    def on(self, name: str, owner: int, layer: int) -> bool:
        """Whether the switch is set on."""
        return self.switches.get((name, owner, layer), False)

    def tiling(self, owner: int, layer: int, kind: str = '') -> Tiling:
        """The tiling of the setting's texture, of the `kind` its name starts with."""
        x, y, along, down = self.numbers_of(f'{kind}UVParameters', owner, layer, (1.0, 1.0, 0.0, 0.0))
        return Tiling((x, y), (along, down), self.number(f'{kind}UVParameters_Rotation', owner, layer))


def coats(found: Settings, layers: list, blends: list) -> list:
    """The Coats of a stack of `layers` put on by `blends`, bottom first; raises ValueError on what this cannot paint."""
    if any(key[0] in UNREAD for key in [*found.numbers, *found.textures] if isinstance(key, tuple)):
        raise ValueError('its layers are placed or lit in a way not read')
    out, sheet = [_coat(found, 0)], ''
    for layer, (kind, blend) in enumerate(zip(layers[1:], blends), 1):
        kind, blend = kind.lower(), blend.lower()
        if not kind or any(name in kind or name in blend for name in UNPAINTED):
            continue
        if kind.endswith('ml_addmask'):
            sheet = found.values.get(('Blendmask', LAYER, layer), sheet)
        elif not kind.endswith('ml_addworldmask'):
            coat = _coat(found, layer)
            if coat.color or coat.flat:
                out.append(_put_on(found, coat, layer - 1, sheet))
    return out


def _coat(found: Settings, layer: int) -> Coat:
    """The Coat a layer paints, not yet put on anything."""
    def number(name, otherwise=0.0):
        """One of the layer's numbers."""
        return found.number(name, LAYER, layer, otherwise)

    rough_flat = found.numbers_of('FlatORM Value', LAYER, layer, (1.0, 1.0, 0.0, 0.0))[1]
    textured = bool(found.texture('BaseColor Map', LAYER, layer))
    normal = found.texture('NNRE Map', LAYER, layer)
    metal_map = found.on('UseNNRMMap', LAYER, layer) and found.texture('NNRM Map', LAYER, layer)
    fixed_metal = (number('Metallic_Value'),) * 2
    relief = found.texture('Base Normal Map', LAYER, layer)
    if relief:
        relief = relief, found.tiling(LAYER, layer, 'BaseNormal_'), number('BaseNormal Strength', 1.0)
    return Coat(found.texture('BaseColor Map', LAYER, layer), metal_map or normal, found.tiling(LAYER, layer),
                () if textured else found.numbers_of('FlatColor Value', LAYER, layer, ())[:3],
                found.numbers_of('BaseTint', LAYER, layer, ())[:3] or None, number('BaseColor_TintAmount'),
                None, number('BaseColorMultiply', 1.0), number('BaseColorDesaturationAmount'), number('Fuzzy_CoreDarkness'),
                number('Normal Strength', 1.0), relief or None,
                (number('RoughnessMin'), number('RoughnessMax', 1.0)) if textured else (rough_flat,) * 2,
                (number('MetalicMin'), number('MetalicMax')) if metal_map else fixed_metal, bool(metal_map),
                _variation(found, layer))


def _variation(found: Settings, layer: int) -> tuple:
    """(tint, texture, channel, contrast, most, strength) of the color a layer varies by between places, or None."""
    if not found.texture('Variation Map', LAYER, layer):
        return None
    if found.on('VariationOverlay', LAYER, layer):
        raise ValueError('its layers are placed or lit in a way not read')
    return (found.numbers_of('VariationTint', LAYER, layer)[:3], found.texture('Variation Map', LAYER, layer),
            found.numbers_of('VariationMap_Channel', LAYER, layer, (1.0, 0.0, 0.0, 0.0)),
            *(found.number(f'Variation_{name}', LAYER, layer) for name in ('Contrast', 'Max', 'Intensity')))


def _put_on(found: Settings, coat: Coat, blend: int, sheet: str) -> Coat:
    """`coat` with the mask and the way blend number `blend` puts it on what is below."""
    dirt = found.reads(f'{DIRT_MASK}Power', BLEND, blend)
    kind = DIRT_MASK if dirt else BASE_MASK
    if not found.reads(f'{kind}Power', BLEND, blend):
        raise ValueError('a layer is put on in a way not read')
    rise = _rise(found, blend - 1)
    if not sheet and not rise:
        raise ValueError('a layer without its mask')
    detail = _grain(found, blend, 'Detail_Map_', 'DetailMap') if found.on('UseDetailMap', BLEND, blend) else None
    mask = Mask(sheet, found.numbers_of('Channel', BLEND, blend, (1.0, 0.0, 0.0, 0.0)),
                *(found.number(f'{kind}{name}', BLEND, blend, 1.0) for name in ('Contrast', 'Power', 'Opacity')),
                detail, _grain(found, blend, 'Breakup_Mask_', 'BreakupMap'), rise, bool(detail) and not dirt,
                _cut(found, blend))
    colors = {}
    if found.reads('Dirt_Color_A', BLEND, blend):
        colors = {name: found.numbers_of(f'Dirt_Color_{end}', BLEND, blend)[:3] for name, end in (('flat', 'A'), ('flat_below', 'B'))}
    return replace(coat, **{**colors, 'mask': mask, 'dirt': dirt, 'overlay': found.on('Overlay', BLEND, blend),
                   'amount': found.number('Blend_Amount', BLEND, blend, 1.0),
                   'bumps_add': found.on('UseBlendNormals', BLEND, blend)})


def _cut(found: Settings, blend: int) -> tuple:
    """What a coat's own alpha of 0 and 1 leaves of the mask of blend number `blend`; None when alpha does not count."""
    if not found.on('UseOpacity', BLEND, blend):
        return None
    return tuple(found.number(f'Opacity{name}', LAYER, blend + 1, float(name == 'Max')) for name in ('Min', 'Max'))


def _grain(found: Settings, blend: int, kind: str, texture: str) -> Grain:
    """The Grain a blend's mask is broken up by, of the settings called `kind`; None when it has no such `texture`."""
    if not found.reads(f'{texture}Channel', BLEND, blend):
        return None
    tiling = found.tiling(BLEND, blend, 'Breakup_' if texture == 'BreakupMap' else '')
    return Grain(found.texture(texture, BLEND, blend), tiling, found.numbers_of(f'{texture}Channel', BLEND, blend),
                 *(found.number(f'{kind}{name}', BLEND, blend) for name in ('Contrast', 'Min', 'Power')),
                 found.number(f'{kind}ThresholdAlpha', BLEND, blend), found.number(f'{kind}ThresholdRange', BLEND, blend, 1.0),
                 found.on('BreakupMapMultiply', BLEND, blend))


def _rise(found: Settings, blend: int) -> Rise:
    """The mask by height that blend number `blend` makes for the next one, None when it makes none."""
    kind = 'Gradient_ToTop_'
    if not found.reads(f'{kind}Contrast', BLEND, blend):
        return None

    def number(name, otherwise=0.0):
        """One of its numbers."""
        return found.number(kind + name, BLEND, blend, otherwise)

    names = [n for n, *whose in (key for key in found.textures if isinstance(key, tuple)) if whose == [BLEND, blend]]
    if len(names) != 1:
        raise ValueError('a mask by height with other textures')
    noise = Grain(found.texture(names[0], BLEND, blend), found.tiling(BLEND, blend),
                  found.numbers_of(f'{kind}NoiseChannel', BLEND, blend, (1.0, 0.0, 0.0, 0.0)), number('Noise_Contrast'), 0.0,
                  number('Noise_Power', 1.0), number('Noise_ThresholdAlpha'), number('Noise_ThresholdRange', 1.0))
    return Rise(number('Offset'), number('Object_Radius'), number('Contrast', 1.0), number('Intensity', 1.0), noise,
                number('Noise_Intensity', 1.0))
