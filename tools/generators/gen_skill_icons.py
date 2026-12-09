"""Make the shipped skill-icon art for icons a source game has no picture for.

    python -m tools.generators.gen_skill_icons --refs <folder>

`--refs` holds the reference pictures the glyphs are traced from (not
committed): `pistol.png` (Guns), `grenade.png` (Explosives), `pickpocket.png`
and `enchanting.png` (Skyrim's skill drawings). Writes, under
asset_convert/generated/skill_icons/:

- `morrowind/<specialization>_<skill>.png`: an 8x (256 px) outline mask per
  glyph; `morrowind_made_icons` lays it on the player's own Morrowind stone at
  build time.
- `oblivion/load_image_<skill>_small.png`: the finished 64 px Oblivion-style
  icon. Nothing in it is read from Oblivion: the parchment, motif, edge and
  glyph tones are drawn here from sampled colors.

See: docs/plans/character_sheet.md#icon-sets
"""

import argparse
import math
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps

OUT = Path(__file__).resolve().parents[2] / 'asset_convert' / 'generated' / 'skill_icons'

# ---------------------------------------------------------------------------
# Tracing a reference picture
# ---------------------------------------------------------------------------


def crop_to_alpha(image: Image.Image) -> Image.Image:
    """`image` cropped to its visible pixels."""
    return image.crop(image.getchannel('A').point(lambda a: 255 if a > 128 else 0).getbbox())


def drop_flourish(image: Image.Image) -> Image.Image:
    """`image` without pixels whose green or blue beats red: Skyrim's cool flourishes go."""
    r, g, b, a = image.split()
    keep = ImageChops.subtract(ImageChops.lighter(g, b), r).point(lambda v: 0 if v > 0 else 255)
    return Image.merge('RGBA', (r, g, b, ImageChops.multiply(a, keep)))


def prepared(path: Path, turn: float = 0.0, flourish: bool = False) -> Image.Image:
    """A reference picture, flourish dropped, turned `turn` degrees counterclockwise, cropped."""
    image = Image.open(path).convert('RGBA')
    if flourish:
        image = drop_flourish(image)
    if turn:
        image = image.rotate(turn, Image.BICUBIC, expand=True)
    return crop_to_alpha(image)


def fit(image: Image.Image, box: tuple, scale: int, size: int) -> Image.Image:
    """`image` fitted into `box` (icon pixels) on a transparent canvas `size` icon pixels at `scale`x, centered."""
    w, h = (box[2] - box[0]) * scale, (box[3] - box[1]) * scale
    k = min(w / image.width, h / image.height)
    fitted = image.resize((max(1, round(image.width * k)), max(1, round(image.height * k))), Image.LANCZOS)
    out = Image.new('RGBA', (size * scale, size * scale), (0, 0, 0, 0))
    out.paste(fitted, (box[0] * scale + (w - fitted.width) // 2, box[1] * scale + (h - fitted.height) // 2))
    return out


def solid(image: Image.Image) -> Image.Image:
    """`image`'s alpha cut to on or off."""
    return image.getchannel('A').point(lambda a: 255 if a > 128 else 0)


def band(mask: Image.Image, width: float, scale: int) -> Image.Image:
    """The band `width` icon pixels wide inside `mask`'s edge."""
    return ImageChops.subtract(mask, mask.filter(ImageFilter.MinFilter(2 * round(width * scale) + 1)))


def grown(lines: Image.Image, grow: float, scale: int) -> Image.Image:
    """`lines` thickened by `grow` icon pixels each side."""
    return lines.filter(ImageFilter.MaxFilter(2 * round(grow * scale) + 1)) if grow else lines


# ---------------------------------------------------------------------------
# Morrowind: outline masks
# ---------------------------------------------------------------------------

MW_SIZE, MW_SCALE, MW_BOX = 32, 8, (4, 4, 28, 28)

#: Morrowind mask -> (reference, darkness cut, blur and outline width in icon px, turn, grow, flourish).
MW_TRACED = {
    'combat_guns': ('pistol.png', 30, 0.25, 1.0, 25, 0.0, False),
    'combat_explosives': ('grenade.png', 45, 0.25, 1.0, 0, 0.0, False),
    'stealth_pickpocket': ('pickpocket.png', 120, 0.02, 0.5, 0, 0.3, True),
}


def mw_traced(refs: Path, spec: tuple) -> Image.Image:
    """An 8x mask: the reference's silhouette outline plus its darkest lines."""
    name, cut, blur, width, turn, grow, flourish = spec
    image = fit(prepared(refs / name, turn, flourish), MW_BOX, MW_SCALE, MW_SIZE)
    mask = solid(image)
    gray = ImageOps.grayscale(image.convert('RGB')).filter(ImageFilter.GaussianBlur(blur * MW_SCALE))
    dark = ImageChops.multiply(gray.point(lambda v: 255 if v < cut else 0), mask)
    return ImageChops.lighter(band(mask, width, MW_SCALE), grown(dark, grow, MW_SCALE))


def mw_science() -> Image.Image:
    """An 8x mask of an atom: a nucleus and three crossing orbits."""
    size, s = MW_SIZE * MW_SCALE, MW_SCALE
    mask = Image.new('L', (size, size), 0)
    for angle in (0, 60, 120):
        orbit = Image.new('L', (size, size), 0)
        ImageDraw.Draw(orbit).ellipse((3.5 * s, 12 * s, 28.5 * s, 20 * s), outline=255, width=s)
        mask.paste(255, (0, 0), orbit.rotate(angle, center=(16 * s, 16 * s)))
    ImageDraw.Draw(mask).ellipse((14 * s, 14 * s, 18 * s, 18 * s), fill=255)
    return mask


# ---------------------------------------------------------------------------
# Oblivion: finished icons
# ---------------------------------------------------------------------------

OB_SIZE, OB_SCALE = 64, 4

#: Oblivion's glyph tones, the halo, its parchment's centre and edge, and its painted edge's two rows.
DARK, MID, CREAM, HALO = (74, 44, 24), (124, 92, 58), (238, 222, 197), (246, 236, 214)
PARCHMENT_IN, PARCHMENT_OUT = (232, 214, 184), (192, 170, 138)
EDGE_OUTER, EDGE_INNER = (139, 113, 90), (164, 141, 110)

#: Each specialization's motif color and strength (blunt's teal, alchemy's salmon, hand to hand's orange).
ACCENT = {'combat': ((24, 128, 150), 0.5), 'magic': ((192, 104, 80), 0.45), 'stealth': ((204, 136, 80), 0.6)}


def mix(a: tuple, b: tuple, t: float) -> tuple:
    """`a` toward `b` by `t`."""
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


def motif(spec: str, size: int) -> tuple:
    """(accent mask, pale mask) of `spec`'s motif: combat rays, magic rings, stealth swirls."""
    accent, pale = Image.new('L', (size, size), 0), Image.new('L', (size, size), 0)
    da, dp, c, s = ImageDraw.Draw(accent), ImageDraw.Draw(pale), size / 2, OB_SCALE
    if spec == 'combat':
        for i in range(32):
            reach = size * (0.45 + 0.35 * ((i * 7) % 5) / 4)
            (da if i % 2 else dp).pieslice((c - reach, c - reach, c + reach, c + reach), i * 11.25,
                                           i * 11.25 + 5.625 * (1.4 if i % 3 else 0.8), fill=255)
    elif spec == 'magic':
        for k, r in enumerate(range(s * 9, int(size * 0.75), s * 6)):
            (da if k % 2 else dp).ellipse((c - r, c - r, c + r, c + r), outline=255, width=s * (3 if k % 2 else 2))
    else:
        for k, r in enumerate(range(s * 6, int(size * 0.9), s * 4)):
            ring = Image.new('L', (size, size), 0)
            ImageDraw.Draw(ring).ellipse((c - r * 1.35, c - r * 0.55, c + r * 1.35, c + r * 0.55), outline=255,
                                         width=s * (3 if k % 2 else 1))
            (accent if k % 2 else pale).paste(255, (0, 0), ring.rotate(-30, center=(c, c)))
    return accent, pale


def ground(spec: str) -> Image.Image:
    """The parchment and `spec`'s motif, reduced to 64 px and sharpened, RGBA."""
    size = OB_SIZE * OB_SCALE
    img, c = Image.new('RGB', (size, size)), size / 2
    img.putdata([mix(PARCHMENT_IN, PARCHMENT_OUT, min(1.0, math.hypot(x - c, y - c) / (c * 1.15)))
                 for y in range(size) for x in range(size)])
    color, strength = ACCENT[spec]
    accent, pale = motif(spec, size)
    soften = ImageFilter.GaussianBlur(OB_SCALE * 0.2)
    img = Image.composite(Image.new('RGB', img.size, color), img,
                          accent.filter(soften).point(lambda v: v * strength))
    img = Image.composite(Image.new('RGB', img.size, HALO), img, pale.filter(soften).point(lambda v: v * 0.55))
    small = img.resize((OB_SIZE, OB_SIZE), Image.LANCZOS)
    return small.filter(ImageFilter.UnsharpMask(1.2, 80, 2)).convert('RGBA')


def finish(tone: Image.Image, alpha: Image.Image) -> Image.Image:
    """`tone` inside `alpha`, a dark outline 1.5 px in and a pale halo 1.5 px out, RGBA."""
    body = Image.composite(Image.new('RGB', tone.size, DARK), tone, band(alpha, 1.5, OB_SCALE))
    out = Image.new('RGBA', tone.size, HALO + (0,))
    out.putalpha(alpha.filter(ImageFilter.MaxFilter(2 * round(OB_SCALE * 1.5) + 1)))
    out.paste(body, (0, 0), alpha)
    return out


#: Oblivion glyph -> (reference, box, turn, flourish, light and dark tone shares, blur, grow).
OB_TRACED = {
    'guns': ('pistol.png', (6, 8, 58, 56), 25, False, 0.7, 0.25, 0.4, 0.0),
    'explosives': ('grenade.png', (8, 6, 56, 58), 0, False, 0.7, 0.25, 0.4, 0.0),
    'pickpocket': ('pickpocket.png', (8, 6, 56, 58), 0, True, 0.45, 0.12, 0.05, 0.6),
    'enchanting': ('enchanting.png', (8, 6, 56, 58), 0, True, 0.45, 0.12, 0.05, 0.6),
}


def ob_traced(refs: Path, spec: tuple) -> Image.Image:
    """A reference picture in Oblivion's three tones (its darkest share dark brown, lightest cream), 4x RGBA."""
    name, box, turn, flourish, light, dark, blur, grow = spec
    image = fit(prepared(refs / name, turn, flourish), box, OB_SCALE, OB_SIZE)
    alpha = solid(image)
    gray = ImageOps.grayscale(image.convert('RGB')).filter(ImageFilter.GaussianBlur(OB_SCALE * blur))
    values = sorted(v for v, a in zip(gray.get_flattened_data(), alpha.get_flattened_data()) if a)
    lo, hi = values[int(len(values) * dark)], values[int(len(values) * light)]
    tone = Image.new('RGB', gray.size)
    tone.putdata([DARK if v <= lo else CREAM if v >= hi else MID for v in gray.get_flattened_data()])
    if grow:
        lines = grown(gray.point(lambda v: 255 if v <= lo else 0), grow, OB_SCALE)
        tone.paste(DARK, (0, 0), ImageChops.multiply(lines, alpha))
    return finish(tone, alpha)


def p(v: float) -> float:
    """Oblivion icon pixels to 4x pixels."""
    return v * OB_SCALE


def ob_science(td, ad) -> None:
    """An atom: three crossing brown orbits round a cream nucleus."""
    size = OB_SIZE * OB_SCALE
    for angle in (0, 60, 120):
        orbit = Image.new('L', (size, size), 0)
        ImageDraw.Draw(orbit).ellipse((p(8), p(24), p(56), p(40)), outline=255, width=round(p(3.2)))
        orbit = orbit.rotate(angle, center=(p(32), p(32)))
        td.bitmap((0, 0), orbit, fill=MID)
        ad.bitmap((0, 0), orbit, fill=255)
    ad.ellipse((p(26), p(26), p(38), p(38)), fill=255)
    td.ellipse((p(26), p(26), p(38), p(38)), fill=CREAM)


def ob_unarmored(td, ad) -> None:
    """Morrowind's Unarmored, abstracted: a cream cartouche, its brown inner ring, a hieroglyph figure."""
    ad.ellipse([p(v) for v in (17, 5, 47, 59)], fill=255)
    td.ellipse([p(v) for v in (17, 5, 47, 59)], fill=CREAM)
    td.ellipse([p(v) for v in (20.5, 8.5, 43.5, 55.5)], outline=MID, width=round(p(1.6)))
    td.ellipse((p(28.5), p(13), p(35.5), p(20)), fill=MID)
    strokes = (([(32, 21), (32, 37)], 4.2), ([(32, 24), (26.5, 27.5), (25, 21)], 2.2),
               ([(32, 24), (37.5, 27.5), (39, 21)], 2.2), ([(30.5, 36.5), (29.5, 50)], 2.6),
               ([(33.5, 36.5), (34.5, 50)], 2.6), ([(29.5, 50), (27.5, 50.5)], 2.0), ([(34.5, 50), (36.5, 50.5)], 2.0))
    for pts, w in strokes:
        td.line([(p(x), p(y)) for x, y in pts], fill=MID, width=round(p(w)), joint='curve')
        for x, y in (pts[0], pts[-1]):
            td.ellipse((p(x - w / 2), p(y - w / 2), p(x + w / 2), p(y + w / 2)), fill=MID)


def drawn(draw_fn) -> Image.Image:
    """A glyph `draw_fn(tone_draw, alpha_draw)` draws, finished, 4x RGBA."""
    size = OB_SIZE * OB_SCALE
    tone, alpha = Image.new('RGB', (size, size), CREAM), Image.new('L', (size, size), 0)
    draw_fn(ImageDraw.Draw(tone), ImageDraw.Draw(alpha))
    return finish(tone, alpha)


def grain(x: int, y: int) -> int:
    """A fixed per-pixel jitter, -6..6: the painted texture's unevenness, the same every run."""
    return ((x * 73856093) ^ (y * 19349663)) % 13 - 6


def framed(icon: Image.Image) -> Image.Image:
    """`icon` (64 px) with grain and Oblivion's painted edge: 2 px of gray-brown, a third half over the art."""
    out = icon.convert('RGB')
    for y in range(OB_SIZE):
        for x in range(OB_SIZE):
            ring = min(x, y, OB_SIZE - 1 - x, OB_SIZE - 1 - y)
            q = out.getpixel((x, y))
            q = mix(EDGE_OUTER, q, 0.08) if ring <= 1 else mix(EDGE_INNER, q, 0.55) if ring == 2 else q
            out.putpixel((x, y), tuple(max(0, min(255, v + grain(x, y))) for v in q))
    return out


#: Oblivion icon -> its specialization.
OB_SPECS = {'guns': 'combat', 'explosives': 'combat', 'pickpocket': 'stealth', 'unarmored': 'stealth',
            'science': 'magic', 'enchanting': 'magic'}


def ob_icon(refs: Path, name: str) -> Image.Image:
    """The finished 64 px Oblivion icon `name`."""
    if name in OB_TRACED:
        glyph = ob_traced(refs, OB_TRACED[name])
    else:
        glyph = drawn({'science': ob_science, 'unarmored': ob_unarmored}[name])
    icon = ground(OB_SPECS[name])
    icon.alpha_composite(glyph.resize((OB_SIZE, OB_SIZE), Image.LANCZOS))
    return framed(icon)


def main() -> None:
    """Write every Morrowind mask and Oblivion icon."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--refs', required=True, type=Path, help='folder of the reference pictures')
    refs = ap.parse_args().refs
    (OUT / 'morrowind').mkdir(parents=True, exist_ok=True)
    (OUT / 'oblivion').mkdir(parents=True, exist_ok=True)
    masks = {name: mw_traced(refs, spec) for name, spec in MW_TRACED.items()}
    masks['magic_science'] = mw_science()
    for name, mask in masks.items():
        mask.point(lambda v: 255 if v >= 128 else 0).convert('1').save(OUT / 'morrowind' / f'{name}.png', optimize=True)
        print('morrowind', name)
    for name in OB_SPECS:
        ob_icon(refs, name).save(OUT / 'oblivion' / f'load_image_{name}_small.png', optimize=True)
        print('oblivion', name)


if __name__ == '__main__':
    main()
