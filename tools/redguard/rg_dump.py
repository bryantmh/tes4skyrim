#!/usr/bin/env python3
"""Inspect Redguard's data through the exporter's readers: counts, scenes, pictures.

`--source` is the installed game's folder, the install disc's .cue/.bin, or DATA1.CAB.

    python tools/redguard/rg_dump.py --source <src> stats
    python tools/redguard/rg_dump.py --source <src> scene TAVERN
    python tools/redguard/rg_dump.py --source <src> map ISLAND --out island.png
    python tools/redguard/rg_dump.py --source <src> model TAVERN TAVBAR01 --out bar.png
    python tools/redguard/rg_dump.py --source <src> view TAVERN --eye -30300 -30700 120 --yaw 0 --out v.png

See: docs/commentary/tes4_export_redguard.md#dump-tool
"""

import argparse
import math
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import numpy as np
from PIL import Image, ImageDraw

from tes4_export.redguard_formats import ROB_EXTERNAL, WLD_SIZE, load_rob, load_texture_bank
from tes4_export.redguard_ground import WATER_TILES
from tes4_export.redguard_library import RedguardLibrary
from tes4_export.redguard_media import open_redguard
from tes4_export.redguard_model import load_model
from tes4_export.redguard_world import TERRAIN_BANK
from tes4_export.redguard_scene import skyrim_matrix, to_skyrim_dir, to_skyrim_point, transform

#: Object kinds of MPOB records, as TamrielMerge read them.
OBJECT_KINDS = {1: 'actor/prop', 2: 'sound', 3: 'effect', 4: 'torch/lamp', 6: 'local light'}


def stats(lib: RedguardLibrary):
    """Print how much of the game each reader parses."""
    files = lib.files
    names = files.names()
    banks = [n for n in names if n.startswith('3dart/texture.')]
    print('banks', sum(1 for n in banks if load_texture_bank(files.read(n))), '/', len(banks))
    loose = [n for n in names if n.startswith('3dart/') and n.endswith(('.3d', '.3dc'))]
    print('loose models', sum(1 for n in loose if load_model(files.read(n))), '/', len(loose))
    embedded = good = 0
    for name in (n for n in names if n.startswith('3dart/') and n.endswith('.rob')):
        data = files.read(name)
        for seg in load_rob(data):
            if seg.kind != ROB_EXTERNAL:
                embedded += 1
                good += load_model(data, seg.offset) is not None
    print('rob models', good, '/', embedded)
    scenes = sorted({m.scene for m in lib.world_ini.maps.values()})
    print('maps', len(lib.world_ini.maps), 'scenes', len(scenes))
    totals, unresolved = Counter(), 0
    for sc in scenes:
        s = lib.scene(sc)
        totals.update(statics=len(s.statics), objects=len(s.objects), markers=len(s.markers),
                      lights=len(s.lights), ropes=len(s.ropes), flats=len(s.flats))
        unresolved += sum(1 for p in s.statics + s.objects if p.model and lib.model(sc, p.model.split('.')[0]) is None)
    print(dict(totals), 'unresolved models', unresolved)


def scene_report(lib: RedguardLibrary, name: str):
    """Print one scene's contents: counts by kind, its most placed models, its maps."""
    s = lib.scene(name)
    maps = sorted(m.map_id for m in lib.world_ini.maps.values() if m.scene == name.upper())
    print(f'{name.upper()}: maps {maps}, palette {lib.scene_palette(name)}')
    print(f'  statics {len(s.statics)}, objects {len(s.objects)}, markers {len(s.markers)}, '
          f'lights {len(s.lights)}, ropes {len(s.ropes)}, flats {len(s.flats)}')
    kinds = Counter(OBJECT_KINDS.get(o.kind, f'kind {o.kind}') for o in s.objects)
    print('  objects by kind:', dict(kinds))
    scripted = sorted({o.script for o in s.objects if o.script})
    print(f'  scripts ({len(scripted)}):', ' '.join(scripted[:40]), '...' if len(scripted) > 40 else '')
    models = Counter(p.model.split('.')[0].upper() for p in s.statics + s.objects if p.model)
    print('  most placed models:', ', '.join(f'{m} x{n}' for m, n in models.most_common(15)))


def _average(colors: list, pixels: bytes) -> tuple:
    """The average (r, g, b) of an image's visible pixels through a palette."""
    index = np.frombuffer(pixels, np.uint8)
    seen = np.asarray(colors, np.int64)[index[index != 0]]
    return tuple(int(v) for v in seen.sum(0) // max(1, len(seen))) if len(seen) else (0, 0, 0)


def draw_map(lib: RedguardLibrary, name: str, out: str, scale: int = 3):
    """Write a PNG of a world: tile colors shaded by height, statics white, objects red, north up."""
    world = lib.world(name)
    if world is None:
        raise SystemExit(f'{name}: no maps/{name}.WLD')
    colors = lib.palette(lib.scene_palette(name))
    tiles = {i: _average(colors, img.pixels) for i, img in lib.bank(TERRAIN_BANK).items()}
    img = Image.new('RGB', (WLD_SIZE * scale, WLD_SIZE * scale))
    draw = ImageDraw.Draw(img)
    for z in range(WLD_SIZE):
        for x in range(WLD_SIZE):
            tile = world.texture[z * WLD_SIZE + x] & 0x3F
            base = (30, 60, 140) if tile in WATER_TILES else tiles.get(tile, (128, 0, 128))
            shade = 0.55 + 0.45 * min(1.0, world.height_at(x, z) / 2000)
            draw.rectangle([x * scale, z * scale, x * scale + scale - 1, z * scale + scale - 1],
                           fill=tuple(int(c * shade) for c in base))
    scene = lib.scene(name)
    marks = [(p, (255, 255, 255)) for p in scene.statics] + [(o, (255, 40, 40)) for o in scene.objects]
    for placed, color in marks:
        px, py = placed.position[0] / 256 * scale, (WLD_SIZE - placed.position[2] / 256) * scale
        draw.rectangle([px - 1, py - 1, px + 1, py + 1], fill=color)
    img.save(out)
    print(f'wrote {out}: {len(scene.statics)} statics, {len(scene.objects)} objects')


def _face_color(lib: RedguardLibrary, colors: list, face) -> tuple:
    """A face's flat color: its palette color, or its image's average through the palette."""
    if face.solid:
        return colors[face.color & 0xFF]
    img = lib.bank(face.bank).get(face.image)
    return (255, 0, 255) if img is None else _average(colors, img.pixels)


def _view(points: list, axes: tuple, size: int, pad: int) -> list:
    """Project Skyrim-space points onto two axes, scaled into a size x size square."""
    us, vs = [p[axes[0]] for p in points], [p[axes[1]] for p in points]
    span = max(max(us) - min(us), max(vs) - min(vs), 1e-6)
    k = (size - 2 * pad) / span
    return [(pad + (u - min(us)) * k, size - pad - (v - min(vs)) * k) for u, v in zip(us, vs)]


def draw_model(lib: RedguardLibrary, scene: str, name: str, out: str, size: int = 512):
    """Write a PNG of a model from the side, the front and above (Skyrim axes), flat-shaded."""
    model = lib.model(scene, name)
    if model is None:
        raise SystemExit(f'{scene}/{name}: no model')
    palette = lib.scene_palette(scene)
    colors = lib.palette(palette)
    pts = [to_skyrim_dir(v) for v in model.vertices]
    img = Image.new('RGB', (size * 3, size), (40, 40, 48))
    draw = ImageDraw.Draw(img)
    for panel, (axes, depth) in enumerate((((0, 2), 1), ((1, 2), 0), ((0, 1), 2))):
        flat = _view(pts, axes, size, 16)
        faces = [f for f in model.faces if len(f.vertices) >= 3]
        faces.sort(key=lambda f: -sum(pts[i][depth] for i in f.vertices) / len(f.vertices))
        for face in faces:
            poly = [(flat[i][0] + panel * size, flat[i][1]) for i in face.vertices]
            draw.polygon(poly, fill=_face_color(lib, colors, face), outline=(0, 0, 0))
    img.save(out)
    print(f'wrote {out}: {model.version}, {len(model.vertices)} vertices, {len(model.faces)} faces, '
          f'{len(model.frames)} extra frames, palette {palette}')


def _camera(yaw: float, pitch: float) -> tuple:
    """Right, up and forward unit vectors for a Skyrim heading (0 = north, clockwise) and pitch (up), in degrees."""
    y, p = math.radians(yaw), math.radians(pitch)
    forward = (math.sin(y) * math.cos(p), math.cos(y) * math.cos(p), math.sin(p))
    right = (math.cos(y), -math.sin(y), 0.0)
    up = (-math.sin(y) * math.sin(p), -math.cos(y) * math.sin(p), math.cos(p))
    return right, up, forward


def _scene_faces(lib: RedguardLibrary, scene: str) -> list:
    """(world points, color) of every face of every model the scene places, in Skyrim space."""
    colors = lib.palette(lib.scene_palette(scene))
    data, faces = lib.scene(scene), []
    for item in data.statics + data.objects:
        model = item.model.split('.')[0] and lib.model(scene, item.model.split('.')[0])
        if not model:
            continue
        m, origin = skyrim_matrix(item.rotation), to_skyrim_point(item.position)
        pts = [tuple(a + b for a, b in zip(transform(to_skyrim_dir(v), m), origin)) for v in model.vertices]
        faces.extend(([pts[i] for i in f.vertices], _face_color(lib, colors, f))
                     for f in model.faces if len(f.vertices) >= 3)
    return faces


def _shade(points: list, color: tuple, forward: tuple) -> tuple:
    """A face's color dimmed by how obliquely it faces the camera, so surfaces stay apart."""
    a, b, c = points[0], points[1], points[2]
    u, v = [b[k] - a[k] for k in range(3)], [c[k] - a[k] for k in range(3)]
    n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
    length = math.sqrt(sum(x * x for x in n)) or 1.0
    k = 0.45 + 0.55 * abs(sum(n[i] * forward[i] for i in range(3))) / length
    return tuple(int(ch * k) for ch in color)


#: Nearest depth the view draws; faces crossing it are clipped there.
NEAR = 4.0


def _clip_near(cam: list) -> list:
    """A camera-space polygon (x, y, depth) cut to depth >= NEAR."""
    out = []
    for a, b in zip(cam, cam[1:] + cam[:1]):
        if a[2] >= NEAR:
            out.append(a)
        if (a[2] >= NEAR) != (b[2] >= NEAR):
            s = (NEAR - a[2]) / (b[2] - a[2])
            out.append(tuple(a[k] + s * (b[k] - a[k]) for k in range(3)))
    return out


def _raster(img, zbuf, tri: list, color: tuple):
    """Fill one screen triangle ((x, y, depth) corners) where it is nearer than the z-buffer."""
    h, w = zbuf.shape
    xs, ys = [p[0] for p in tri], [p[1] for p in tri]
    x0, x1 = max(int(min(xs)), 0), min(int(max(xs)) + 1, w)
    y0, y1 = max(int(min(ys)), 0), min(int(max(ys)) + 1, h)
    if x0 >= x1 or y0 >= y1:
        return
    gx, gy = np.meshgrid(np.arange(x0, x1) + 0.5, np.arange(y0, y1) + 0.5)
    (ax, ay, az), (bx, by, bz), (cx, cy, cz) = tri
    area = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)
    if abs(area) < 1e-9:
        return
    wb = ((gx - ax) * (cy - ay) - (gy - ay) * (cx - ax)) / area
    wc = ((bx - ax) * (gy - ay) - (by - ay) * (gx - ax)) / area
    wa = 1 - wb - wc
    inv = wa / az + wb / bz + wc / cz
    inside = (wa >= 0) & (wb >= 0) & (wc >= 0) & (inv > zbuf[y0:y1, x0:x1])
    zbuf[y0:y1, x0:x1][inside] = inv[inside]
    img[y0:y1, x0:x1][inside] = color


def draw_view(lib: RedguardLibrary, scene: str, eye: tuple, yaw: float, pitch: float, out: str,
              size: tuple = (1280, 720), hfov: float = 75.0):
    """Write a PNG of a whole scene seen from `eye` (Skyrim space), flat-shaded, z-buffered."""
    right, up, forward = _camera(yaw, pitch)
    focal = size[0] / 2 / math.tan(math.radians(hfov) / 2)
    img = np.zeros((size[1], size[0], 3), np.uint8)
    zbuf = np.zeros((size[1], size[0]))
    for points, color in _scene_faces(lib, scene):
        rel = [[p[k] - eye[k] for k in range(3)] for p in points]
        cam = _clip_near([tuple(sum(d[k] * axis[k] for k in range(3)) for axis in (right, up, forward)) for d in rel])
        screen = [(size[0] / 2 + focal * x / z, size[1] / 2 - focal * y / z, z) for x, y, z in cam]
        shade = _shade(points, color, forward)
        for i in range(1, len(screen) - 1):
            _raster(img, zbuf, [screen[0], screen[i], screen[i + 1]], shade)
    Image.fromarray(img).save(out)
    print(f'wrote {out}')

def main():
    """Parse arguments and run one command."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--source', required=True, help='install folder, install disc .cue/.bin, or DATA1.CAB')
    sub = parser.add_subparsers(dest='cmd', required=True)
    sub.add_parser('stats')
    sub.add_parser('scene').add_argument('name')
    map_cmd = sub.add_parser('map')
    map_cmd.add_argument('name')
    map_cmd.add_argument('--out', required=True)
    model_cmd = sub.add_parser('model')
    model_cmd.add_argument('scene')
    model_cmd.add_argument('name')
    model_cmd.add_argument('--out', required=True)
    view_cmd = sub.add_parser('view')
    view_cmd.add_argument('scene')
    view_cmd.add_argument('--eye', type=float, nargs=3, required=True, help='Skyrim-space camera position')
    view_cmd.add_argument('--yaw', type=float, default=0.0, help='heading in degrees, 0 = north, clockwise')
    view_cmd.add_argument('--pitch', type=float, default=0.0, help='degrees up')
    view_cmd.add_argument('--out', required=True)
    args = parser.parse_args()
    lib = RedguardLibrary(open_redguard(args.source))
    if args.cmd == 'stats':
        stats(lib)
    elif args.cmd == 'scene':
        scene_report(lib, args.name)
    elif args.cmd == 'map':
        draw_map(lib, args.name, args.out)
    elif args.cmd == 'model':
        draw_model(lib, args.scene, args.name, args.out)
    else:
        draw_view(lib, args.scene, tuple(args.eye), args.yaw, args.pitch, args.out)


if __name__ == '__main__':
    main()
