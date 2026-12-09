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
            for start, segments in contours:
                points = [start] + [(seg[-2], seg[-1]) for seg in segments]
                draw.polygon([(pen + x * fine, baseline + y * fine) for x, y in points], fill=255)
            pen += advance * fine
        small = mask.resize((max(1, width // SUPERSAMPLE), max(1, height // SUPERSAMPLE)), Image.BOX)
        layer = Image.new('RGBA', small.size, rgba[:3] + (0,))
        layer.putalpha(small.point(lambda v: v * rgba[3] // 255))
        canvas.alpha_composite(layer, (round(xy[0]), round(xy[1])))
