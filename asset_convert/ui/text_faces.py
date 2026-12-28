"""
The faces the menu preview measures and draws text with, so it shows each look's
own type: a TrueType file (MysticCards, the shared face), or a look's embedded
glyph outlines (`define_font2`'s contours, e.g. Fallout's Monofonto).

Both answer `getlength`, `getmetrics` (as Pillow's `FreeTypeFont` does, so the
preview's layout code takes either) and `draw`.

See: docs/commentary/morrowind_runtime.md#menu-previews
"""

from PIL import Image, ImageDraw, ImageFont

from asset_convert.ui.swf import FONT_EM

#: How many times finer a glyph is drawn before it is reduced, for smooth edges.
SUPERSAMPLE = 4


class TtfFace:
    """A TrueType face at `px` pixels."""

    def __init__(self, path: str, px: int):
        """Open `path` at `px`."""
        self.font = ImageFont.truetype(path, px)

    def getlength(self, text: str) -> float:
        """`text`'s advance in pixels."""
        return self.font.getlength(text)

    def getmetrics(self) -> tuple:
        """`(ascent, descent)` in pixels."""
        return self.font.getmetrics()

    def draw(self, canvas, xy: tuple, text: str, rgba: tuple) -> None:
        """`text` onto `canvas` with its top at `xy`."""
        ImageDraw.Draw(canvas).text(xy, text, font=self.font, fill=rgba)


def outline(start: tuple, segments: list) -> tuple:
    """`(signed area, points)` of a contour, each curve by its middle and end; a hole's area has the other sign."""
    points = [start]
    for segment in segments:
        if segment[0] == 'q':
            (x0, y0), (cx, cy, x, y) = points[-1], segment[1:]
            points.append(((x0 + 2 * cx + x) / 4, (y0 + 2 * cy + y) / 4))
        points.append(segment[-2:])
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1])) / 2, points


class GlyphFace:
    """A look's embedded glyphs, `(glyphs, ascent, descent, leading)` as `define_font2` takes them, at `px`."""

    def __init__(self, font: tuple, px: int):
        """Index the glyphs by character code; a code with none draws nothing and advances like a space."""
        glyphs, ascent, descent, _leading = font
        self.scale = px / FONT_EM
        self.glyphs = {code: (advance, contours) for code, advance, contours in glyphs}
        self.ascent, self.descent = ascent, descent
        self.blank = self.glyphs.get(32, (FONT_EM // 4, []))

    def getlength(self, text: str) -> float:
        """`text`'s advance in pixels."""
        return sum(self.glyphs.get(ord(c), self.blank)[0] for c in text) * self.scale

    def getmetrics(self) -> tuple:
        """`(ascent, descent)` in pixels."""
        return round(self.ascent * self.scale), round(self.descent * self.scale)

    def draw(self, canvas, xy: tuple, text: str, rgba: tuple) -> None:
        """`text` onto `canvas` with its top at `xy`: each glyph's contours filled at SUPERSAMPLE, reduced."""
        if not text:
            return
        fine = self.scale * SUPERSAMPLE
        width = int(self.getlength(text) * SUPERSAMPLE) + 2 * SUPERSAMPLE
        height = int((self.ascent + self.descent) * fine) + 2 * SUPERSAMPLE
        mask = Image.new('L', (width, height), 0)
        draw = ImageDraw.Draw(mask)
        pen, baseline = 0.0, self.ascent * fine
        for c in text:
            advance, contours = self.glyphs.get(ord(c), self.blank)
            outlines = sorted((outline(*contour) for contour in contours), key=lambda o: -abs(o[0]))
            for area, points in outlines:
                draw.polygon([(pen + x * fine, baseline + y * fine) for x, y in points],
                             fill=255 if area * outlines[0][0] > 0 else 0)
            pen += advance * fine
        small = mask.resize((max(1, width // SUPERSAMPLE), max(1, height // SUPERSAMPLE)), Image.BOX)
        layer = Image.new('RGBA', small.size, rgba[:3] + (0,))
        layer.putalpha(small.point(lambda v: v * rgba[3] // 255))
        canvas.alpha_composite(layer, (round(xy[0]), round(xy[1])))
