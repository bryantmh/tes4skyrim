"""A page set anew where the source set it: its words in type, its drawings traced, on scanned paper or leather.

Places are the source page's own pixels, turned upright to read.
"""
from functools import lru_cache

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter, maximum_filter

from joinery import material
from overhaul_build import source_image
from papers.charts import INK, lay_ink, paper
from papers.pages import lines_of
from scans import Stuff
from skins import Skin, noise, step

#: The finished page's size, and how long the page's long side is drawn before it is fitted to that.
PAGE, DRAWN = 1024, 1536
RED = np.array((.50, .055, .035))
LEATHER = Stuff("Leather026", .8, relief=1.6, contrast=1.1, gloss=.34)


@lru_cache(None)
def face(name, size):
    """A font at a size in drawn pixels."""
    return ImageFont.truetype(name, max(4, int(round(size))))


def traced(gray, scale, low, high, least=0.0):
    """0 to 1 where the source draws darker than the page round it, `scale` times larger, smooth, without marks under `least` source pixels."""
    gray = gaussian_filter(gray.astype(float), .55)
    ground = gaussian_filter(maximum_filter(gray, 9), 5)
    dark = np.clip((ground - gray) / np.maximum(ground, 1), 0, 1)
    size = (int(round(gray.shape[1] * scale)), int(round(gray.shape[0] * scale)))
    drawn = step(low, high, gaussian_filter(cv2.resize(dark, size, interpolation=cv2.INTER_CUBIC), scale * .22))
    if least:
        _, label, sizes, _ = cv2.connectedComponentsWithStats((drawn > .25).astype(np.uint8))
        drawn = drawn * (sizes[label, cv2.CC_STAT_AREA] >= least * scale ** 2)
    return drawn


class Sheet:
    """One upright page being set; `turns` quarter turns lay it back into the source's texture."""

    def __init__(self, stem, turns=0, image=None):
        """Start an empty page the shape of the source's `stem`, or of an upright `image` put together from several."""
        self.turns = turns
        self.pixels = np.asarray(image if image is not None else source_image(stem).rotate(-90 * turns, expand=True))
        self.tall, self.wide = self.pixels.shape[:2]
        self.scale = DRAWN / max(self.tall, self.wide)
        size = (int(round(self.wide * self.scale)), int(round(self.tall * self.scale)))
        self.masks = {name: Image.new("L", size) for name in ("ink", "red")}

    def draw(self, mask="ink"):
        """A pen on one of the masks."""
        return ImageDraw.Draw(self.masks[mask])

    def line(self, text, x, y, size, font="GARA.TTF", anchor="lm", mask="ink", angle=0.0, wide=None):
        """One line of type about (x, y); `wide` spreads its letters over that width, `angle` tilts it."""
        k, letters = self.scale, face(font, size * self.scale)
        if angle:
            stamp = Image.new("L", self.masks[mask].size)
            ImageDraw.Draw(stamp).text((x * k, y * k), text, font=letters, fill=255, anchor=anchor)
            stamp = stamp.rotate(angle, resample=Image.BICUBIC, center=(x * k, y * k))
            self.masks[mask].paste(255, (0, 0), stamp)
        elif wide:
            gap = (wide * k - sum(letters.getlength(c) for c in text)) / max(len(text) - 1, 1)
            at = x * k
            for letter in text:
                self.draw(mask).text((at, y * k), letter, font=letters, fill=255, anchor="lm")
                at += letters.getlength(letter) + gap
        else:
            self.draw(mask).text((x * k, y * k), text, font=letters, fill=255, anchor=anchor)

    def column(self, text, left, right, top, size, pitch, font="GARA.TTF", even=True):
        """Text in a column whose first line's middle is at `top`; returns where the next line would be."""
        k, letters = self.scale, face(font, size * self.scale)
        room = (right - left) * k
        for number, (words, full) in enumerate(lines_of(text, letters, lambda _: room)):
            at, y, words = left * k, (top + number * pitch) * k, words.split()
            space = letters.getlength(" ")
            spare = (room - sum(letters.getlength(w) for w in words)) / max(len(words) - 1, 1)
            space = spare if even and full and spare < 2.6 * space else space
            for word in words:
                self.draw().text((at, y), word, font=letters, fill=255, anchor="lm")
                at += letters.getlength(word) + space
            end = top + (number + 1) * pitch
        return end

    def trace(self, box=None, low=.16, high=.34, mask="ink", without=(), least=0.0):
        """Trace what the source draws inside `box` (left, top, right, bottom), leaving out the boxes `without`."""
        left, top, right, bottom = box or (0, 0, self.wide, self.tall)
        gray = np.asarray(Image.fromarray(self.pixels).convert("L"))[top:bottom, left:right].copy()
        cover = traced(gray, self.scale, low, high, least)
        for a, b, c, d in without:
            rows, columns = (slice(int(max(m - o, 0) * self.scale), int((n - o) * self.scale)) for m, n, o in ((b, d, top), (a, c, left)))
            cover[rows, columns] = 0
        stamp = Image.fromarray((cover * 255).astype(np.uint8))
        self.masks[mask].paste(255, (int(left * self.scale), int(top * self.scale)), stamp)

    def cover(self, mask):
        """One mask at the finished size, 0 to 1."""
        fitted = self.masks[mask].resize((PAGE, PAGE), Image.LANCZOS)
        return np.asarray(fitted, np.float32) / 255

    def tints(self, boxes, blur=1.2):
        """The source page's broad colors at the finished size, as shares of its paper's; inside `boxes` only, if there are any."""
        color = np.dstack([gaussian_filter(self.pixels[..., i].astype(float), blur) for i in range(3)])
        color = cv2.resize(color, (PAGE, PAGE), interpolation=cv2.INTER_CUBIC)
        tint = np.clip(color / np.percentile(color, 78, axis=(0, 1)), .15, 1.12)
        if not boxes:
            return tint
        shown = np.zeros((PAGE, PAGE))
        for left, top, right, bottom in boxes:
            shown[int(top / self.tall * PAGE):int(bottom / self.tall * PAGE), int(left / self.wide * PAGE):int(right / self.wide * PAGE)] = 1
        shown = gaussian_filter(shown, 9)[..., None]
        return 1 - shown + shown * tint

    def laid_back(self, color, height, gloss):
        """The finished Skin, turned as the source stores the page."""
        return Skin(*(np.ascontiguousarray(np.rot90(part, self.turns)) for part in (np.clip(color, 0, 1), height, gloss)))

    def printed(self, seed, tone=(.77, .66, .47), gutter=None, tint=0.0, burnt=0.0, inks=None, plates=()):
        """The page on old paper: shaded into its `gutter`, colored by the source as far as `tint` (on its `plates`), its edges `burnt`."""
        shape = (PAGE, PAGE)
        color, height = paper(shape, seed, tone)
        across, down = np.linspace(0, 1, PAGE)[None], np.linspace(0, 1, PAGE)[:, None]
        if gutter is not None:
            color = color * (1 - .42 * np.exp(-np.abs(across - gutter) / .045))[..., None]
        if tint:
            color = color * (1 - tint + tint * self.tints(plates))
        if burnt:
            rim = np.minimum(np.minimum(across, 1 - across), np.minimum(down, 1 - down)) + .035 * noise(shape, (9, 9), 5, seed + 3)
            char = burnt * np.clip(1 - rim / .13, 0, 1)[..., None] ** 1.5
            color = color * (1 - char) + np.array((.20, .085, .035)) * char
        fade = np.clip(.88 + .16 * noise(shape, (60, 60), 4, seed + 7), .45, 1)
        for name, ink in (inks or {"red": RED, "ink": INK}).items():
            lay_ink(color, self.cover(name) * fade, np.array(ink))
        return self.laid_back(color, height, np.full(shape, .08, np.float32))

    def tooled(self, seed, tone, leaf=(.60, .42, .13), deep=3.0, shine=.5, bands=()):
        """The page as a leather board: worn at its edges, what is set on it pressed in and laid with `leaf`, pale where hands rub its raised `bands`."""
        skin = material(LEATHER, np.array(tone) * 255, seed, PAGE, .35)
        across = np.minimum(np.linspace(0, 1, PAGE), np.linspace(1, 0, PAGE))
        rim = np.minimum(across[None], across[:, None]) + .02 * noise((PAGE, PAGE), (12, 12), 4, seed + 1)
        scuffed = (step(.03, .0, rim) + .35 * step(1.3, 2.1, noise((PAGE, PAGE), (10, 10), 5, seed + 2)))[..., None]
        color = skin.color * (1 - .45 * scuffed) + (skin.color * 1.5 + .05) * .45 * scuffed
        for band in bands:
            pale = .7 * np.exp(-((np.linspace(0, 1, PAGE)[:, None] - band) / .028) ** 4) * np.clip(.75 + .4 * noise((PAGE, PAGE), (30, 14), 4, seed + 4), 0, 1)
            color = color * (1 - pale[..., None]) + np.array((.43, .28, .17)) * pale[..., None]
        rubbed = np.clip(1.0 - .55 * step(.6, 1.6, noise((PAGE, PAGE), (26, 26), 4, seed + 3)), 0, 1)
        press = self.cover("ink")
        gilt = (press * rubbed)[..., None] * .92
        color = color * (1 - gilt) + np.array(leaf) * gilt
        gloss = skin.gloss * (1 - gilt[..., 0]) + shine * gilt[..., 0]
        return self.laid_back(color, skin.height - deep * press, gloss)
