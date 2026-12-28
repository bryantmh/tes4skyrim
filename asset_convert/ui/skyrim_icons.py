"""
Skyrim's icon set for the converted games' menus, flat white or the blue of its perks menu.

- Attributes: drawn here, after the emblems of the perks menu; Skyrim has none of its own.
- Classes: two of the perks menu's own emblems each (`INTConstellationImages`), by the class's main skills.
- Birthsigns: the carvings of its Standing Stones, with the stars their glow maps light.

The pictures come from the player's Skyrim archives when the menus are packaged; none is committed.

See: docs/commentary/morrowind_runtime.md#skyrim-icons
"""

import functools
import io

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from asset_convert.nif.sse_nif import read_nif
from asset_convert.sources.skyrim_assets import get_asset_bytes, has_asset
from asset_convert.ui.pictures import PICTURE, fit_picture
from asset_convert.ui.svg_paths import fill_mask, stroke_mask

#: The flat set's white, and the blue set's line, glow and star colors.
WHITE = (232, 238, 238)
BLUE, BLUE_GLOW, STAR = (108, 198, 245), (47, 143, 208), (255, 255, 255)

#: An attribute emblem's drawing space, line width there, its pixels, and its stars' radius.
SPACE, LINE_W, ICON_PIXELS, STAR_R = 48, 2.6, 128, 2.4

#: The attribute emblems in TES3 order: a sword, a book, a flame, a bow, a wing, a shield, a mask and a star.
EMBLEMS = (
    'M8 38L27 19M11 41L30 22M20 12L30 3L45 18L36 28ZM26 9L39 22',
    'M24 12C18 7 10 7 4 9V38C10 36 18 36 24 41C30 36 38 36 44 38V9C38 7 30 7 24 12ZM24 12V41M10 17C14 16 17 17 19 19'
    'M10 25C14 24 17 25 19 27M38 17C34 16 31 17 29 19M38 25C34 24 31 25 29 27',
    'M24 3C27 13 38 18 38 30C38 38 32 44 24 44C16 44 10 38 10 30C10 23 16 20 17 12C21 15 22 19 22 22C25 17 25 10 24 3Z'
    'M24 28C27 31 29 33 29 36C29 39 27 41 24 41C21 41 19 39 19 36C19 33 22 32 24 28Z',
    'M19 3C24 5 22 10 25 14C32 19 32 29 25 34C22 38 24 43 19 45M19 3L11 24L19 45M11 24H45M45 24L38 19M45 24L38 29'
    'M11 24L6 20M11 24L6 28',
    'M5 38C8 18 21 7 44 6C42 12 38 15 33 16C36 17 38 17 40 17C36 23 32 25 27 25C29 26 31 26 33 26C28 33 20 35 13 32L7 43'
    'M13 32C17 24 23 18 32 13',
    'M24 4L42 10V22C42 33 35 40 24 45C13 40 6 33 6 22V10ZM24 11L35 15V22C35 29 31 34 24 37C17 34 13 29 13 22V15Z',
    'M8 7C18 11 30 11 40 7C42 26 36 38 24 45C12 38 6 26 8 7ZM13 20C16 16 20 17 21 21M27 21C28 17 32 16 35 20'
    'M16 29C20 35 28 35 32 29',
    'M24 3L28 20L45 24L28 28L24 45L20 28L3 24L20 20ZM12 12L20 20M36 12L28 20M36 36L28 28M12 36L20 28')

#: Three stars on each emblem in the blue set.
STARS = (((8, 38), (30, 3), (45, 18)), ((24, 12), (4, 38), (44, 9)), ((24, 3), (38, 30), (24, 28)),
         ((19, 3), (19, 45), (45, 24)), ((44, 6), (13, 32), (33, 26)), ((24, 4), (42, 22), (6, 10)),
         ((8, 7), (40, 7), (24, 45)), ((24, 3), (45, 24), (3, 24)))

#: The perks menu's emblems (the texture's alpha), and its sky, whose `cImage<n>` meshes each show one.
EMBLEM_FILE = 'textures/interface/intconstellationimages.dds'
SKY_FILE, SKY_PICTURE = 'meshes/interface/intperkskydome.nif', b'cImage'

#: The skills in those meshes' order, which is the perks menu's own.
SKILLS = ('enchanting', 'smithing', 'heavy armor', 'block', 'two-handed', 'one-handed', 'archery', 'light armor', 'sneak',
          'lockpicking', 'pickpocket', 'speech', 'alchemy', 'illusion', 'conjuration', 'destruction', 'restoration',
          'alteration')

#: Each class's one picture: the perk emblem of its foremost skill, or the Standing Stone of its own name.
CLASS_PICTURES = {
    'acrobat': 'light armor', 'agent': 'lockpicking', 'archer': 'archery', 'assassin': 'sneak', 'barbarian': 'two-handed',
    'bard': 'speech', 'battlemage': 'destruction', 'crusader': 'heavy armor', 'healer': 'restoration', 'knight': 'one-handed',
    'mage': 'mage', 'monk': 'alteration', 'nightblade': 'illusion', 'pilgrim': 'alchemy', 'rogue': 'pickpocket',
    'scout': 'block', 'sorcerer': 'conjuration', 'spellsword': 'enchanting', 'thief': 'thief', 'warrior': 'warrior',
    'witchhunter': 'archery'}

#: How much brighter an emblem's thin lines are drawn on a panel than over the sky.
EMBLEM_GAIN = 1.6
#: How much of a picture's width and height an emblem may fill.
EMBLEM_SHARE = (0.8, 0.9)

#: The brightness from which a pixel is an emblem's line, not its glow.
LIT = 90

#: Each sign's name in the Standing Stones' textures, by its key in the menus.
STONES = {key: key.title() for key in ('apprentice', 'atronach', 'lady', 'lord', 'lover', 'ritual', 'serpent', 'shadow',
                                       'steed', 'thief', 'tower', 'warrior')} | {'mage': 'Wizard'}
STONE_FILE = 'textures/clutter/birthsign%s01%s.dds'

#: The size the stones are read at, and how a carving's darkness against the bare stone becomes a line.
STONE_PIXELS = 512
CARVED_GAIN, CARVED_FLOOR = 11, 55
#: How strongly the constellation shows over its figure.
STARS_SHARE = 0.75


def available() -> bool:
    """Whether the player's Skyrim holds the emblems and the stones."""
    return has_asset(EMBLEM_FILE) and has_asset(SKY_FILE) and all(has_asset(STONE_FILE % (stone, '')) for stone in STONES.values())


def _texture(rel: str) -> Image.Image:
    return Image.open(io.BytesIO(get_asset_bytes(rel)))


@functools.lru_cache(maxsize=1)
def emblems() -> dict:
    """{skill: its perk emblem as brightness, cropped to itself}, each cut out along its mesh in the perks menu's sky."""
    sheet = _texture(EMBLEM_FILE).convert('RGBA').getchannel('A')
    out = {}
    for block in read_nif(get_asset_bytes(SKY_FILE)).blocks:
        name = bytes(getattr(block, 'name', b'') or b'')
        if not name.startswith(SKY_PICTURE) or not getattr(block, 'data', None):
            continue
        corners = [(uv.u * sheet.width, uv.v * sheet.height) for uv in block.data.uv_sets[0]]
        area = Image.new('L', sheet.size, 0)
        draw = ImageDraw.Draw(area)
        for triangle in block.data.get_triangles():
            draw.polygon([corners[i] for i in triangle], fill=255)
        alone = Image.composite(sheet, Image.new('L', sheet.size, 0), area)
        out[SKILLS[int(name[len(SKY_PICTURE):])]] = alone.crop(alone.point(lambda v: 255 if v > LIT else 0).getbbox())
    return out


@functools.lru_cache(maxsize=1)
def _carvings() -> dict:
    """{sign key: figure as brightness}: each stone against what all thirteen share, the bare stone."""
    faces = {key: np.asarray(_texture(STONE_FILE % (stone, '')).convert('L').resize((STONE_PIXELS,) * 2, Image.LANCZOS), float)
             for key, stone in STONES.items()}
    bare = np.median(list(faces.values()), axis=0)
    return {key: Image.fromarray(np.clip((bare - face) * CARVED_GAIN - CARVED_FLOOR, 0, 255).astype('uint8'))
            for key, face in faces.items()}


@functools.lru_cache(maxsize=None)
def sign_figure(key: str) -> Image.Image:
    """A sign's carving with its constellation over it, as brightness."""
    lines = _carvings()[key].filter(ImageFilter.GaussianBlur(0.7)).point(lambda v: min(255, round(v * 1.5)))
    stars = _texture(STONE_FILE % (STONES[key], '_g')).convert('L').resize(lines.size, Image.LANCZOS)
    stars = stars.filter(ImageFilter.MaxFilter(3)).point(lambda v: round(v * STARS_SHARE))
    return Image.fromarray(np.maximum(np.asarray(lines), np.asarray(stars)))


def colored(mask: Image.Image, blue: bool, glow: float) -> Image.Image:
    """`mask` in the flat set's white, or in blue over a soft glow of `glow` px."""
    out = Image.new('RGBA', mask.size, (*(BLUE if blue else WHITE), 0))
    out.putalpha(mask)
    if not blue:
        return out
    halo = Image.new('RGBA', mask.size, (*BLUE_GLOW, 0))
    halo.putalpha(mask.filter(ImageFilter.GaussianBlur(glow)))
    return Image.alpha_composite(halo, out)


class SkyrimIcons:
    """The set's members, as `MorrowindIcons` has them; `blue` for the perks menu's color."""

    def __init__(self, blue: bool = False):
        self.blue = blue

    @functools.lru_cache(maxsize=None)
    def attribute(self, index: int) -> Image.Image:
        """Attribute `index`'s emblem (TES3 order)."""
        scale = ICON_PIXELS / SPACE
        image = colored(stroke_mask(EMBLEMS[index], (ICON_PIXELS,) * 2, scale, LINE_W), self.blue, 4)
        if self.blue:
            draw = ImageDraw.Draw(image)
            for x, y in STARS[index]:
                draw.ellipse([(v + r) * scale for v, r in ((x, -STAR_R), (y, -STAR_R), (x, STAR_R), (y, STAR_R))], fill=(*STAR, 255))
        return image

    @functools.lru_cache(maxsize=None)
    def class_image(self, name: str):
        """The class's emblem or figure, or None for a class Skyrim's menus were given none for."""
        picture = CLASS_PICTURES.get(name)
        if picture in STONES:
            return colored(fit_picture(sign_figure(picture), PICTURE), self.blue, 5)
        if not picture:
            return None
        room = tuple(round(side * share) for side, share in zip(PICTURE, EMBLEM_SHARE))
        alone = Image.new('L', PICTURE, 0)
        alone.paste(fit_picture(emblems()[picture], room), tuple((p - r) // 2 for p, r in zip(PICTURE, room)))
        return colored(alone.point(lambda v: min(255, round(v * EMBLEM_GAIN))), self.blue, 5)

    @functools.lru_cache(maxsize=None)
    def coin(self) -> Image.Image:
        """A coin with a star struck in it."""
        ring = 'M46 24C46 36 36 46 24 46C12 46 2 36 2 24C2 12 12 2 24 2C36 2 46 12 46 24Z'
        scale = ICON_PIXELS / SPACE
        disc = np.asarray(fill_mask(ring, (ICON_PIXELS,) * 2, scale), float)
        struck = np.asarray(stroke_mask(ring + 'M24 9L27 21L39 24L27 27L24 39L21 27L9 24L21 21Z', (ICON_PIXELS,) * 2, scale, 3), float)
        return colored(Image.fromarray(np.clip(disc * 0.35 + struck, 0, 255).astype('uint8')), self.blue, 4)

    @functools.lru_cache(maxsize=None)
    def birthsigns(self) -> dict:
        """{sign key: picture} of the thirteen."""
        return {key: colored(fit_picture(sign_figure(key), PICTURE), self.blue, 5) for key in STONES}


@functools.lru_cache(maxsize=None)
def icon_set(blue: bool) -> SkyrimIcons:
    """The one flat or blue set of a run: every look shares its pictures."""
    return SkyrimIcons(blue)
