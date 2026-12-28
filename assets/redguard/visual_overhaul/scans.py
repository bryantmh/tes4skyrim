"""Scanned CC0 materials (ambientCG), and the pages made of a single one, colored as the source paints them.

See: docs/commentary/assets_redguard_visual_overhaul.md#scanned-materials
"""
from dataclasses import dataclass
from functools import lru_cache
import io
import json
from pathlib import Path
import shutil
import tempfile
import urllib.request
import zipfile

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, median_filter

from overhaul_build import ROOT, source_image
from ornament import jointed
from skins import Skin, enlarge, noise, source_pixels, step

#: Where scans of each size are kept once downloaded.
CACHES = {"1K": ROOT / "temp/redguard_remodels/scans", "2K": ROOT / "temp/redguard_remodels/scans2k"}
SOURCE = "https://ambientcg.com/get?file=%s_%s-JPG.zip"
#: Poly Haven's list of a model's files, and where the models (CC0) are kept once downloaded.
HAVEN, MODELS = "https://api.polyhaven.com/files/%s", ROOT / "temp/redguard_remodels/haven"
#: Painted pages are lit a little brighter than their source, for the shadows baked into the models.
LIFT = 1.12


def fetched(name, size, kinds):
    """The folder of the scan `name` at `size` holding its maps `kinds`, downloaded once."""
    folder = CACHES[size] / name
    if not folder.exists():
        asked = urllib.request.Request(SOURCE % (name, size), headers={"User-Agent": "texture-build/1.0"})
        with urllib.request.urlopen(asked, timeout=120) as answer:
            with zipfile.ZipFile(io.BytesIO(answer.read())) as archive:
                maps = {kind: archive.read(f"{name}_{size}-JPG_{kind}.jpg") for kind in kinds}
        folder.parent.mkdir(parents=True, exist_ok=True)
        whole = Path(tempfile.mkdtemp(prefix=f"{name}_", dir=folder.parent))
        for kind, raw in maps.items():
            (whole / f"{kind}.jpg").write_bytes(raw)
        try:
            whole.rename(folder)
        except FileExistsError:
            shutil.rmtree(whole)
    return folder


def downloaded(url, target):
    """The path of the file at `url`, kept at `target`, downloaded once."""
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        asked = urllib.request.Request(url, headers={"User-Agent": "texture-build/1.0"})
        with urllib.request.urlopen(asked, timeout=300) as answer:
            raw = answer.read()
        part = target.with_name(f"{target.name}.part")
        part.write_bytes(raw)
        part.replace(target)
    return str(target)


def haven_model(name, size="2k"):
    """{"model", "color", "alpha", "dry": files} of a scanned plant of Poly Haven, "" for a map it lacks."""
    folder = MODELS / f"{name}_{size}"
    listed = json.loads(Path(downloaded(HAVEN % name, folder / "files.json")).read_text("utf-8"))
    model = listed["gltf"][size]["gltf"]
    for rel, file in model["include"].items():
        downloaded(file["url"], folder / rel)
    maps = {kind: downloaded(listed[key][size]["png"]["url"], folder / f"{kind}.png") if key in listed else ""
            for kind, key in (("color", "Diffuse"), ("alpha", "Alpha"), ("dry", "dry_diff"))}
    return {"model": downloaded(model["url"], folder / f"{name}.gltf"), **maps}


def haven_maps(name, kinds, size="2k"):
    """The maps `kinds` of a texture of Poly Haven as (h, w, 3) arrays 0..255."""
    folder = MODELS / f"{name}_{size}"
    listed = json.loads(Path(downloaded(HAVEN % name, folder / "files.json")).read_text("utf-8"))
    files = [downloaded(listed[kind][size]["jpg"]["url"], folder / f"{kind}.jpg") for kind in kinds]
    return [np.asarray(Image.open(file).convert("RGB"), np.float32) for file in files]


def scan_maps(name, size, kinds):
    """The maps `kinds` of a scan as (h,w,3) arrays 0..1."""
    folder = fetched(name, size, kinds)
    return [np.asarray(Image.open(folder / f"{kind}.jpg").convert("RGB"), np.float32) / 255 for kind in kinds]


@lru_cache(None)
def scan(name, size="1K"):
    """(color 0..1, height about 0 in units of its spread) of the scan `name` at `size`, downloaded once."""
    color, height = scan_maps(name, size, ("Color", "Displacement"))
    color, height = (np.tile(a, (a.shape[1] // a.shape[0] or 1, a.shape[0] // a.shape[1] or 1, 1)) for a in (color, height))
    height = height.mean(-1)
    return color, (height - height.mean()) / max(height.std(), 1e-6)


@dataclass(frozen=True)
class Stuff:
    """How a scan is used: its name, texels of the page per texel of the scan, relief in texels, contrast, gloss."""

    name: str
    size: float = 1.0
    relief: float = 1.5
    contrast: float = 1.0
    gloss: float = .16
    turn: float = 0.0
    hue: float = .5


@lru_cache(None)
def evenly_lit(name):
    """The color of a scan divided by its own broad light and dark."""
    color = scan(name)[0]
    broad = np.dstack([gaussian_filter(color[..., i], 110, mode="wrap") for i in range(3)])
    return color / np.maximum(broad, .02)


def picked(stuff, rows, cols):
    """(tone (h,w,3) about 1, relief) of `stuff` at the scan's texels `rows`, `cols`, which wrap."""
    height = scan(stuff.name)[1]
    pick = tuple(np.floor(place).astype(int) % size for place, size in zip((rows, cols), height.shape))
    tone = evenly_lit(stuff.name)[pick]
    gray = tone.mean(-1, keepdims=True)
    return np.maximum(1 + (gray + (tone - gray) * stuff.hue - 1) * stuff.contrast, .1), height[pick] * stuff.relief


def cut(stuff, shape, seed=0, tiling=False, turn=0.0):
    """(tone (h,w,3) about 1, relief) of a piece `shape` of `stuff`, its grain turned `turn` more degrees.

    A `tiling` page repeats the scan whole times, so its edges meet; it may only turn by quarters.
    """
    height = scan(stuff.name)[1]
    side, angle = height.shape[0], np.radians(stuff.turn + turn)
    if tiling:
        rows, cols = (np.arange(n) * max(1, round(n / side / stuff.size)) * side / n for n in shape)
    else:
        start = np.random.default_rng(seed).integers(0, side, 2)
        rows, cols = (start[i] + np.arange(shape[i]) / stuff.size for i in (0, 1))
    down, across = np.meshgrid(rows, cols, indexing="ij")
    cos, sin = np.round([np.cos(angle), np.sin(angle)], 6)
    return picked(stuff, down * cos - across * sin, down * sin + across * cos)


def smooth_colors(pixels, blur):
    """The source's broad colors without its dither or painted grain; under a blur of 1 its drawing is kept."""
    grain = 5 if blur >= 1 else 1
    return np.dstack([gaussian_filter(median_filter(pixels[..., i], grain, mode="wrap"), blur, mode="wrap") for i in range(3)])


def drawn_lines(pixels, shape, sharp=.75):
    """(form about 0, dark lines 0..1) of what a page paints in light and shadow, enlarged to `shape`."""
    light = median_filter(pixels.mean(-1), 3, mode="wrap")
    drawn = enlarge(light - gaussian_filter(light, 6, mode="wrap"), shape, .5)
    drawn /= max(np.percentile(np.abs(drawn), 96), 1e-6)
    return drawn, 1 / (1 + np.exp(7 * (drawn + sharp)))


def surface(stem, stuff, scale=8, blur=5.0, joints=0.0, form=0.0, sharp=.75, seed=0):
    """A page of one material: the source's broad colors over the scan.

    `joints` cuts the source's dark lines in that deep (texels) and `form` keeps its painted shapes as low relief.
    """
    pixels = source_pixels(source_image(stem))
    shape = tuple(n * scale for n in pixels.shape[:2])
    base = np.dstack([enlarge(layer, shape) for layer in np.moveaxis(smooth_colors(pixels, blur), -1, 0)])
    tone, relief = cut(stuff, shape, seed, tiling=True)
    drawn, dark = drawn_lines(pixels, shape, sharp)
    dark = dark if joints else np.zeros(shape)
    color = base * tone * (1 - .7 * dark[..., None]) * (1 + .16 * min(form, 1) * np.tanh(drawn))[..., None]
    height = relief * (1 - dark) - joints * dark + 5 * form * np.tanh(drawn)
    return leveled(Skin(aged(color, height, seed), height, np.full(shape, stuff.gloss, np.float32)), pixels)


def unlit(light, way=(0, -1), least=.12):
    """The height (about 0) whose slopes, lit from `way` (right, down) in the page, give the painted `light`; swells broader
    than 1 / `least` pixels are left out."""
    down, across = np.meshgrid(*(np.fft.fftfreq(n) for n in light.shape), indexing="ij")
    slope = -2j * np.pi * (across * way[0] + down * way[1])
    low = (2 * np.pi * least) ** 2
    return np.fft.ifft2(np.fft.fft2(light - light.mean()) * np.conj(slope) / (np.abs(slope) ** 2 + low)).real


def carving(stem, stuff, deep=26.0, scale=8, blur=5.0, seed=0, way=(0, -1), sharp=.5):
    """A page whose picture is stone carving lit from `way`: its forms as real relief `deep` texels high, in even light."""
    pixels = source_pixels(source_image(stem))
    shape = tuple(n * scale for n in pixels.shape[:2])
    form = unlit(gaussian_filter(pixels.mean(-1), sharp, mode="wrap"), way)
    strength = np.sqrt(gaussian_filter(form ** 2, 4, mode="wrap"))
    form = np.tanh(form / (1.6 * form.std())) * step(.25, .6, strength / np.percentile(strength, 95))
    form = enlarge(form, shape, .4)
    base = np.dstack([enlarge(layer, shape) for layer in np.moveaxis(smooth_colors(pixels, blur), -1, 0)])
    tone, relief = cut(stuff, shape, seed, tiling=True)
    height = relief + deep * form
    color = base * tone * (1 + .42 * np.tanh(2 * form))[..., None]
    return leveled(Skin(aged(color, height, seed), height, np.full(shape, stuff.gloss, np.float32)), pixels)


def pattern(stem, stuff, scale=8, dark=0.0, seed=0):
    """A page whose own stones are the scan's: only its average colors come from the source."""
    pixels = source_pixels(source_image(stem))
    shape = tuple(n * scale for n in pixels.shape[:2])
    tone, relief = cut(stuff, shape, seed, tiling=True)
    low = step(-.4, -1.8, relief / max(stuff.relief, 1e-6))
    color = pixels.mean((0, 1)) * tone * (1 - dark * low[..., None])
    return leveled(Skin(aged(color, relief, seed), relief, np.full(shape, stuff.gloss, np.float32)), pixels)


def aged(color, height, seed):
    """`color` with dirt settled in the hollows of `height` and broad uneven staining, as years outdoors leave it."""
    hollow = np.clip((gaussian_filter(height, 5, mode="wrap") - height) / 5, 0, 1)
    stain = noise(height.shape, (7, 7), 5, seed + 31, .7)
    gray = color.mean(-1, keepdims=True)
    faded = color + (gray - color) * (.08 + .08 * np.clip(stain, -1, 1))[..., None]
    return faded * ((1 - .4 * hollow) * (1 + .08 * np.clip(stain, -1.5, 1.2)))[..., None]


def leveled(skin, pixels, bright=1.0):
    """`skin` as bright on average as its source, lifted for the baked shadows, or `bright` times that."""
    skin.color = np.clip(skin.color * LIFT * bright * pixels.mean() / skin.color.mean(), 0, 1)
    return skin


def tiled(stem, folder="island", down=5, across=43, scale=16, bright=.85, fine=1.0):
    """A page of glazed tiles, `down` by `across`, each in the color the source of the scene `folder` paints there.

    `fine` is how many times narrower than usual its joints are.
    """
    pixels = source_pixels(source_image(stem, folder))
    rows, cols = (np.minimum(((np.arange(n) + .5) * size / n).astype(int), size - 1) for n, size in zip((down, across), pixels.shape))
    shape = tuple(n * scale for n in pixels.shape[:2])
    y, x = np.mgrid[:shape[0], :shape[1]] / scale
    tall, wide = pixels.shape[0] / down, pixels.shape[1] / across
    shade, laid = jointed(y / tall, x / wide, tall * fine, wide * fine)
    pick = np.minimum((y / tall).astype(int), down - 1), np.minimum((x / wide).astype(int), across - 1)
    tone, relief = cut(Stuff("Concrete034", relief=.5, contrast=.5), shape, 3, tiling=True)
    color = pixels[np.ix_(rows, cols)][pick] * shade * tone
    return leveled(Skin(color, 5 * laid + relief, np.clip(.15 + .5 * laid, 0, 1).astype(np.float32)), pixels, bright)
