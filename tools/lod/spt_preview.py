"""Render converted SpeedTree geometry to PNG beside Oblivion's own billboard of the same tree.

Usage:
    python tools/lod/spt_preview.py export/Oblivion.esm/trees/treeenglishoakforestsu.spt
    python tools/lod/spt_preview.py export/Oblivion.esm/trees --max 12 --out temp/spt_preview
    python tools/lod/spt_preview.py <spt> --views 0,90 --size 900 --icon TreeEnglishOakLeavesSU.dds

The leaf texture and seed come from the first TREE record naming the .spt, unless --icon or --seed is given.
"""
import argparse
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from asset_convert.nif.flipbook import decode_dds
from asset_convert.sources import source_files
from asset_convert.speedtree.spt_converter import load_tree_manifest, match_tex_stem, tex_index
from asset_convert.speedtree.spt_geometry import TreeGeometry, build_tree
from asset_convert.speedtree.spt_leaves import COMPOSITE
from asset_convert.speedtree.spt_parser import SptTree, parse_spt

BACKGROUND = (30, 34, 40, 255)
#: Color of bark, and of leaves, whose texture is not found.
PLAIN_BARK, PLAIN_LEAF = (110, 90, 70), (60, 110, 45, 150)
_LIGHT = np.array([0.4, -0.8, 0.45]) / np.linalg.norm([0.4, -0.8, 0.45])


# ---------------------------------------------------------------------------
# Textures
# ---------------------------------------------------------------------------

def read_image(path: Path) -> Image.Image | None:
    """A DDS as an RGBA image, or None when there is none."""
    if not source_files.exists(path):
        return None
    width, height, pixels = decode_dds(path)
    return Image.frombytes('RGBA', (width, height), bytes(pixels), 'raw', 'BGRA')


def find_image(names, textures: Path, index: dict) -> Image.Image | None:
    """The first of the texture `names` that ships, found as the converter finds it."""
    for name in names:
        stem = match_tex_stem(name, index)
        if stem is not None:
            return read_image(textures / index[stem] / f'{stem}.dds')
    return None


def mean_color(image: Image.Image | None) -> tuple:
    """The average opaque color of a texture."""
    if image is None:
        return PLAIN_BARK
    pixels = np.asarray(image.resize((8, 8))).astype(float)
    alpha = pixels[..., 3:4] / 255.0
    return tuple(int(v) for v in (pixels[..., :3] * alpha).sum(axis=(0, 1)) / max(alpha.sum(), 1e-3))


# ---------------------------------------------------------------------------
# Drawing
# ---------------------------------------------------------------------------

class View:
    """One camera angle: maps world points to pixels and depth."""

    def __init__(self, geo: TreeGeometry, degrees: float, size: int):
        """Frame all of `geo`, seen from `degrees` around it."""
        points = np.concatenate([geo.bark_verts] + [g['verts'] for g in geo.leaf_groups])
        low, high = points.min(axis=0), points.max(axis=0)
        self.center, self.size = (low + high) / 2, size
        self.span = float((high - low).max()) * 1.06
        turn = math.radians(degrees)
        self.right = np.array([math.cos(turn), -math.sin(turn), 0.0])
        self.away = np.array([math.sin(turn), math.cos(turn), 0.0])

    def project(self, points: np.ndarray) -> tuple:
        """(pixel positions, depths) of world points."""
        offsets = points - self.center
        flat = np.stack([offsets @ self.right, -offsets[:, 2]], axis=1)
        return (flat / self.span + 0.5) * self.size, offsets @ self.away


def bark_items(geo: TreeGeometry, view: View, color: tuple) -> list:
    """(depth, corners, fill) of each bark triangle, lit from one side."""
    flat, depth = view.project(geo.bark_verts)
    axes = np.stack([view.right, view.away, [0.0, 0.0, 1.0]])
    shades = 0.45 + 0.55 * np.clip(geo.bark_normals @ (_LIGHT @ axes), 0.0, None)
    return [(float(depth[t].mean()), flat[t], tuple(int(c * shades[t[0]]) for c in color) + (255,))
            for t in geo.bark_tris]


def leaf_items(group: dict, view: View, image: Image.Image | None) -> list:
    """(depth, corners, texture and its coordinates) of each leaf quad, or a plain fill without a texture."""
    flat, depth = view.project(group['verts'])
    return [(float(depth[q:q + 4].mean()), flat[q:q + 4], (image, group['uvs'][q:q + 4]) if image else PLAIN_LEAF)
            for q in range(0, len(flat), 4)]


def paste_quad(canvas: Image.Image, corners: np.ndarray, image: Image.Image, uvs: np.ndarray) -> None:
    """Draw the textured parallelogram `corners` onto `canvas`."""
    x0, y0 = np.floor(corners.min(axis=0)).astype(int)
    x1, y1 = np.ceil(corners.max(axis=0)).astype(int)
    if min(x1 - x0, y1 - y0) < 2 or abs(np.linalg.det(corners[1:3] - corners[0])) < 1.0:
        return
    to_uv = np.linalg.lstsq(np.hstack([corners - (x0, y0), np.ones((4, 1))]), uvs * image.size, rcond=None)[0]
    sprite = image.transform((x1 - x0, y1 - y0), Image.AFFINE, tuple(to_uv.T.ravel()), resample=Image.BILINEAR)
    mask = Image.new('L', sprite.size, 0)
    ImageDraw.Draw(mask).polygon([tuple(p) for p in corners - (x0, y0)], fill=255)
    canvas.paste(Image.alpha_composite(canvas.crop((x0, y0, x1, y1)), sprite), (x0, y0), mask)


def draw_view(geo: TreeGeometry, view: View, bark: tuple, images: list) -> Image.Image:
    """The tree seen from one angle, farthest parts first, with a line at ground level."""
    canvas = Image.new('RGBA', (view.size, view.size), BACKGROUND)
    draw = ImageDraw.Draw(canvas)
    items = bark_items(geo, view, bark)
    for group, image in zip(geo.leaf_groups, images):
        items += leaf_items(group, view, image)
    for _depth, corners, look in sorted(items, key=lambda item: -item[0]):
        if isinstance(look[0], Image.Image):
            paste_quad(canvas, corners, *look)
        else:
            draw.polygon([tuple(p) for p in corners], fill=look)
    ground = view.project(np.zeros((1, 3)))[0][0, 1]
    draw.line([(0, ground), (view.size, ground)], fill=(90, 90, 90, 255))
    return canvas


def render_tree(tree: SptTree, geo: TreeGeometry, icon: str, textures: Path, views: list, size: int) -> Image.Image:
    """One panel per view, then Oblivion's billboard when it ships one."""
    index = tex_index(textures)
    shared = [icon, tree.composite_map, *(m.texture for m in tree.leaf_maps[:1])]
    images = [find_image(shared if g['texture'] == COMPOSITE else [g['texture'], *shared], textures, index)
              for g in geo.leaf_groups]
    bark = mean_color(find_image([tree.bark_texture], textures, index))
    panels = [(f'{degrees:g} deg', draw_view(geo, View(geo, degrees, size), bark, images)) for degrees in views]
    billboard = read_image(textures / 'billboards' / f'{Path(tree.path).stem.lower()}.dds')
    if billboard is not None:
        panel = Image.new('RGBA', (size, size), BACKGROUND)
        panel.alpha_composite(billboard.resize((size, size)))
        panels.append(('Oblivion billboard', panel))
    out = Image.new('RGBA', (size * len(panels), size))
    draw = ImageDraw.Draw(out)
    for i, (label, panel) in enumerate(panels):
        out.paste(panel, (i * size, 0))
        draw.text((i * size + 6, 5), label, fill=(235, 235, 235, 255))
    return out


def main() -> None:
    """Render every .spt named on the command line."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('paths', nargs='+')
    ap.add_argument('--out', default='temp/spt_preview')
    ap.add_argument('--size', type=int, default=700)
    ap.add_argument('--views', default='0', help='camera angles in degrees, e.g. 0,90')
    ap.add_argument('--max', type=int, help='render at most this many trees')
    ap.add_argument('--seed', type=int)
    ap.add_argument('--icon', default='', help='composite leaf texture')
    ap.add_argument('--textures', default='export/Oblivion.esm/textures/trees')
    ap.add_argument('--export-dir', default='export/Oblivion.esm', help='folder with TREE.txt')
    args = ap.parse_args()
    files = [f for p in map(Path, args.paths) for f in (
        [p / rel for rel in source_files.relative_paths(p, '.spt')] if source_files.is_dir(p) else [p])]
    manifest = load_tree_manifest(Path(args.export_dir))
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for path in files[:args.max]:
        _, icon, seed = manifest.get(path.stem.lower(), [('', '', None)])[0]
        tree = parse_spt(path)
        geo = build_tree(tree, seed if args.seed is None else args.seed)
        image = render_tree(tree, geo, args.icon or icon, Path(args.textures),
                            [float(v) for v in args.views.split(',')], args.size)
        image.convert('RGB').save(out / f'{path.stem}.png')
        print(f'{path.stem}: height={geo.bark_verts[:, 2].max():.0f} bark_tris={len(geo.bark_tris)} '
              f"leaves={sum(len(g['tris']) for g in geo.leaf_groups) // 4} -> {out / path.stem}.png")


if __name__ == '__main__':
    main()
