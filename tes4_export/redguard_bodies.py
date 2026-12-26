"""The bodies Redguard's stand-ins wear, made at the Meshes step from the player's own Skyrim: the bull and Vile's horns.

The bull is Skyrim's highland cow with a short coat, no udder and a bull's short horns. The horns Clavicus Vile wears
are drawn here and hang on the head bone of the child he stands on.
See: docs/commentary/assets_redguard_visual_overhaul.md#creatures
"""
from functools import partial
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from asset_convert.character.prn_skin import upgrade_skin_instances
from asset_convert.nif.render_shapes import (diffuse_of, lighting_of, nif_bytes, points_of, set_points, shapes_of,
                                             triangles_of, uv_of)
from asset_convert.nif.rigged import Rig, between, hang
from asset_convert.nif.sse_nif import NifFormat, read_nif
from asset_convert.sources.skyrim_assets import get_asset_bytes
from asset_convert.texture.image_transcode import encode_dds

from .redguard_skeleton import skeleton_clothes
from .redguard_swaps import dds, picture, tinted

COW, COW_BODY = 'meshes/actors/cow/character assets/highlandcow.nif', 'highlandcow'
CHILD = 'meshes/actors/character/character assets/childhead.nif'
MESHES, TEXTURES = 'meshes/redguard/bodies', 'textures/redguard/bodies'
#: Mean colors of the bull's coat and horns, and how much of its own hue the coat keeps.
COAT, HORN, KEEP_HUE = (72, 60, 46), (138, 112, 84), .35
#: The cow's horns in its bind pose begin this far out and this high; they are pieces of the mesh by themselves.
HORN_LOW = 88.0
#: A cow's horn from root to tip, and a bull's: (out, forward, up).
COW_LINE = np.array([(5, 74, 94), (15, 74, 93), (25, 75, 94), (33, 76, 99), (38, 78, 106), (41, 79, 112)], float)
BULL_LINE = np.array([(5, 74, 94), (13, 75, 95), (19, 78, 98), (21, 82, 104), (20, 85, 111), (17, 86, 118)], float)
#: The bone the udder hangs on, and the belly it is drawn up to.
UDDER, BELLY = 'PelvisSackBone01', 41.0
#: The child's head bone, and where it stands in the head's bind pose.
HEAD, HEAD_AT = 'NPC Head [Head]', (0.0, -1.5475, 120.3436)
#: Vile's horn from root to tip (out, forward, up), and its thickness along it.
VILE_LINE = np.array([(3.6, 4.6, 130.5), (4.6, 6.0, 134.0), (5.4, 6.6, 138.0), (5.5, 7.6, 141.5), (5.1, 9.4, 144.5)])
VILE_WIDTH = np.array([1.55, 1.35, 1.02, .66, .1])
#: The body part of a horn's skin: the circlet slot, as its record says (redguard_actors.json `slots`).
CIRCLET = 42
#: Points around and along a drawn horn, and the grooves along it.
AROUND, ALONG, GROOVES = 12, 28, 9


def write_bodies(converted: Path) -> list:
    """Write the bodies into the converted game's folder; the paths written."""
    files = {}
    for name, made in (('bull', bull), ('vilehorns', horns), ('skeleton', partial(skeleton_clothes, textures=TEXTURES))):
        files[f'{MESHES}/{name}.nif'] = made(files)
    for rel, data in files.items():
        target = Path(converted) / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    print(f"  Bodies made from Skyrim's: {len(files)} files")
    return sorted(files)


def curve(line, count):
    """`count` points along the smooth line through `line`, evenly spaced by its own points."""
    at = np.linspace(0, len(line) - 1, count)
    fit = np.polynomial.polynomial.polyfit(np.arange(len(line)), line, 4)
    return np.polynomial.polynomial.polyval(at, fit).T.reshape(count, -1)


def bent(points, old, new):
    """`points` around the line `old` carried to the line `new`, each keeping its place around it."""
    old, new = curve(old, 60), curve(new, 60)
    ways = [np.gradient(line, axis=0) for line in (old, new)]
    ways = [way / np.linalg.norm(way, axis=1, keepdims=True) for way in ways]
    out = np.empty_like(points)
    for i, point in enumerate(points):
        k = int(np.argmin(((old - point) ** 2).sum(1)))
        w, axis = (turn := between(ways[0][k], ways[1][k]))[0], turn[1:]
        off = point - old[k]
        out[i] = new[k] + off + 2 * np.cross(axis, np.cross(axis, off) + w * off)
    return out


def bull(files: dict) -> bytes:
    """Skyrim's cow as Redguard's bull: horns, belly and coat changed, its bones and weights untouched."""
    data = read_nif(get_asset_bytes(COW))
    body = next(s for root in data.roots for s in root.children
                if isinstance(s, NifFormat.NiTriShape) and s.name.decode('latin1').lower() == COW_BODY)
    for root in data.roots:
        root.set_children([c for c in root.children if c is body or not isinstance(c, NifFormat.NiTriShape)])
    own = body.skin_instance.data.skin_transform
    turn, shift = np.array(own.rotation.as_list()) * own.scale, np.array(own.translation.as_list())
    points = (points_of(body) - shift) @ np.linalg.inv(turn)
    horn = pieces_above(points, triangles_of(body), HORN_LOW)
    side = np.where(points[:, :1] < 0, -1.0, 1.0) * (1, 0, 0) + (0, 1, 1)
    points[horn] = bent(points[horn] * side[horn], COW_LINE, BULL_LINE) * side[horn]
    udder = held_by(body, UDDER)
    points[udder, 2] = BELLY + .12 * (points[udder, 2] - BELLY)
    set_points(body, points @ turn + shift)
    image = picture(get_asset_bytes(diffuse_of(body)))
    coat = tinted(image, COAT, KEEP_HUE)
    pale = tinted(image, HORN, KEEP_HUE)
    mask = np.asarray(painted(uv_of(body), triangles_of(body)[horn[triangles_of(body)].all(1)], image.shape))[..., None]
    files[f'{TEXTURES}/bull.dds'] = dds(np.where(mask, pale, coat))
    lighting_of(body).texture_set.textures[0] = f'{TEXTURES}/bull.dds'.replace('/', '\\').encode()
    return nif_bytes(data)


def held_by(shape, bone):
    """Which points of a skinned `shape` hang mostly on `bone`."""
    skin = shape.skin_instance
    at = [node.name.decode('latin1') for node in skin.bones].index(bone)
    held = np.zeros(shape.data.num_vertices, bool)
    held[[w.index for w in skin.data.bone_list[at].vertex_weights if w.weight > .5]] = True
    return held


def pieces_above(points, faces, low):
    """Which points belong to a separate piece of the mesh lying wholly above `low`."""
    _, same = np.unique(points.round(2), axis=0, return_inverse=True)
    lowest = np.full(same.max() + 1, np.inf)
    np.minimum.at(lowest, same.ravel(), points[:, 2])
    corners = same.ravel()[faces]
    while True:
        least = lowest[corners].min(1)
        before = lowest.copy()
        np.minimum.at(lowest, corners.ravel(), np.repeat(least, 3))
        if (before == lowest).all():
            return lowest[same.ravel()] > low


def painted(uv, faces, shape):
    """The part of a texture of `shape` that `faces` are drawn with, a few texels wider."""
    high, wide = shape[:2]
    mask = Image.new('1', (wide, high))
    pen = ImageDraw.Draw(mask)
    for corners in np.mod(uv, 1.0)[faces] * (wide, high):
        pen.polygon([tuple(c) for c in corners], fill=1, outline=1, width=3)
    return mask


def horns(files: dict) -> bytes:
    """Clavicus Vile's two horns on the child's head bone."""
    data = read_nif(get_asset_bytes(CHILD))
    root = data.roots[0]
    head = shapes_of(data)[0]
    head.name = b'VileHorns'
    points, uv, faces = horn_tube()
    both = np.vstack([points, points * (-1, 1, 1)])
    fill_shape(head, both, np.vstack([uv, uv]), np.vstack([faces, faces[:, ::-1] + len(points)]))
    files[f'{TEXTURES}/vilehorns.dds'], files[f'{TEXTURES}/vilehorns_n.dds'] = horn_pages()
    textures = lighting_of(head).texture_set.textures
    for slot, texture in enumerate(textures):
        page = {0: 'vilehorns', 1: 'vilehorns_n'}.get(slot)
        textures[slot] = f'{TEXTURES}/{page}.dds'.replace('/', '\\').encode() if page else b''
    lighting_of(head).skyrim_shader_type = 0
    lighting_of(head).shader_flags_1.slsf_1_facegen_detail_map = 0
    rig = Rig({HEAD: HEAD_AT}, {HEAD: ''}, partial(all_on_one), {}, np.zeros(1))
    hang(root, [head], rig)
    upgrade_skin_instances(data)
    for part in head.skin_instance.partitions:
        part.body_part = CIRCLET
    return nif_bytes(data)


def all_on_one(points):
    """Every point held by the only bone."""
    return np.ones((len(points), 1))


def horn_tube():
    """(points, uv, faces) of one horn: a tapering tube along VILE_LINE with ringed swellings."""
    line = curve(VILE_LINE, ALONG)
    share = np.linspace(0, 1, ALONG)
    width = np.interp(share, np.linspace(0, 1, len(VILE_WIDTH)), VILE_WIDTH)
    width *= 1 + .07 * np.sin(2 * np.pi * GROOVES * share) * (1 - share)
    way = np.gradient(line, axis=0)
    way /= np.linalg.norm(way, axis=1, keepdims=True)
    out = np.cross(way, (0.0, 1.0, 0.0))
    out /= np.linalg.norm(out, axis=1, keepdims=True)
    up = np.cross(out, way)
    turn = np.linspace(0, 2 * np.pi, AROUND + 1)
    points = line[:, None] + width[:, None, None] * (np.cos(turn)[None, :, None] * out[:, None]
                                                     + np.sin(turn)[None, :, None] * up[:, None])
    uv = np.stack(np.meshgrid(turn / (2 * np.pi), share), -1)
    a = (np.arange(ALONG - 1)[:, None] * (AROUND + 1) + np.arange(AROUND)).ravel()
    b, c = a + 1, a + AROUND + 1
    return points.reshape(-1, 3), uv.reshape(-1, 2), np.vstack([np.column_stack([a, c, b]), np.column_stack([b, c, c + 1])])


def fill_shape(shape, points, uv, faces) -> None:
    """Give `shape` new points, texture coordinates and faces, its normals worked out from them."""
    data = shape.data
    data.num_vertices, data.num_triangles, data.num_triangle_points = len(points), len(faces), 3 * len(faces)
    for field in (data.vertices, data.normals, data.triangles, data.uv_sets, data.vertex_colors):
        field.update_size()
    normal = np.zeros_like(points)
    corners = points[faces]
    for k in range(3):
        np.add.at(normal, faces[:, k], np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]))
    normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-9)
    for fields, values in ((data.vertices, points), (data.normals, normal)):
        for entry, (x, y, z) in zip(fields, values.tolist()):
            entry.x, entry.y, entry.z = x, y, z
    for entry, (u, v) in zip(data.uv_sets[0], uv.tolist()):
        entry.u, entry.v = u, v
    for entry, (a, b, c) in zip(data.triangles, faces.tolist()):
        entry.v_1, entry.v_2, entry.v_3 = a, b, c
    data.update_center_radius()
    shape.update_tangent_space(as_extra=False)


def horn_pages():
    """(color, normal) DDS bytes of dark ringed horn, paler toward the tip."""
    high, wide = 512, 128
    rng = np.random.default_rng(7)
    along, around = np.mgrid[0:high, 0:wide] / np.array([high, wide])[:, None, None]
    streak = np.repeat(rng.normal(size=(1, wide)), high, 0) * .06 + rng.normal(size=(high, wide)) * .03
    ring = .5 + .5 * np.sin(2 * np.pi * (GROOVES * 2 * along + .15 * np.sin(2 * np.pi * around)))
    light = (.55 + .35 * ring * (1 - along) + .45 * along + streak)[..., None]
    color = np.dstack([light * np.array((78.0, 72.0, 68.0)), np.full((high, wide), 255.0)])
    slope = np.gradient(ring * (1 - along), axis=0) * 14 + np.gradient(streak, axis=0)
    flat = np.dstack([np.gradient(streak, axis=1) * -3, -slope, np.ones((high, wide))])
    flat /= np.linalg.norm(flat, axis=2, keepdims=True)
    bump = np.dstack([flat * 127.5 + 127.5, 60 + 50 * ring])
    return tuple(encode_dds(Image.fromarray(np.clip(page, 0, 255).astype(np.uint8), 'RGBA')) for page in (color, bump))
