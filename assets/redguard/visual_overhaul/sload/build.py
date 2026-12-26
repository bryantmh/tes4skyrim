"""Build N'Gasta the Sload: his flesh, his robe, and the shoulder pad with its skull, hung on bones of his own."""
import argparse
from functools import partial
import os
from pathlib import Path
import sys

import numpy as np
from PIL import Image

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent)]

from asset_convert.character.worn import listed
from asset_convert.nif.shape_export import build_shape, corner_payload, cut_out, lighting
from asset_convert.texture.image_transcode import encode_dds
from cage_sculpt import polyline_distance, smoothstep, spline
from overhaul_build import OUTPUT
from remodel import BLENDER, BRONZE as GOLD
from sload import body, head
from tes4_export.redguard_rig import ARMS, BASE, BONES, CHEST, HEAD as FACE_BONE, TAIL, skinned_nif
from statue import WORK, Drawn, Statue, bake_form, baked_textures

MESH, FOLDER = "meshes/actors/redguard/redguard/ngasta/ngasta.nif", Path("textures/redguard/worn")


def head_paint(points, material):
    """`head.paint` for points of the whole figure."""
    return head.paint(body.head_places(points), material)


def teeth_paint(points, material):
    """`head.teeth_paint` for points of the whole figure."""
    return head.teeth_paint(body.head_places(points), material)


#: What the figure is made within: low and high corners, with the ground at 0.
ROOM = np.array(((-52, -106, -3), (52, 66, 140)), float)
HEAD = (head.skull, head.eyes, head.mouth, head.ears, head.folded, head.skin, head.cap)
SKULL_ROOM = np.array(((-9, -18, -4), (9, 18, 10)), float)
#: The boxes round his mouth and each eye, which get more triangles and more of the page.
FACE = tuple((tuple(body.ORIGIN + body.HEAD * (np.array(low, float) - body.FROM)), tuple(body.ORIGIN + body.HEAD * (np.array(high, float) - body.FROM)))
             for low, high in (((-10, 42, 3), (10, 60, 25)), ((3, 42, 23), (15, 56, 32)), ((-15, 42, 23), (-3, 56, 32))))
#: The boxes round his hands.
FISTS = (((22, -4, 56), (36, 18, 88)), ((-36, -4, 56), (-22, 18, 88)))
PAINTED = partial(Statue, tones=None, paint="painted")
STATUES = {
    "ngasta_head": PAINTED(HEAD, painter=head_paint, base=(head.skull, head.eyes, head.mouth, head.ears, head.folded, head.cap), coarse=2.6, fine=FACE, mirrored=True, triangles=13000, glossiness=45, specular=.7, size=8.0, detail=1.0),
    "ngasta_teeth": PAINTED((head.teeth,), painter=teeth_paint, base=(head.teeth,), coarse=1.4, mirrored=True, triangles=3500, texture=1024, glossiness=80,
                            specular=1.0, size=14.0, detail=1.2),
    "ngasta_flesh": PAINTED((body.hands, body.tail), painter=body.flesh_paint, coarse=2.4, fine=FISTS, triangles=8000, glossiness=40, specular=.55, size=8.0, detail=1.2),
    "ngasta_robe": PAINTED((body.sleeves, body.gown), painter=body.gown_paint, coarse=2.2, triangles=8000, glossiness=15, specular=.10, size=5.0, detail=1.1),
    "ngasta_hide": PAINTED((body.shoulder,), painter=body.hide_paint, coarse=4.0, triangles=500, texture=512, glossiness=35, specular=.4, size=10.0, detail=1.0),
    "ngasta_skull": PAINTED((body.beast, body.weathered), painter=body.bone_paint, base=(body.beast,), mirrored=True, triangles=6000, texture=1024, glossiness=35,
                            specular=.4, size=16.0, detail=1.2),
    "ngasta_medallion": PAINTED((body.medallion,), painter=body.gold_paint, triangles=3500, texture=1024, glossiness=70, specular=1.4, size=10.0, detail=1.0, cube=GOLD),
}
#: The parts that mirror their surroundings.
SHINY = ("ngasta_medallion",)
#: The heights between which the gown passes from the still hem to the breathing chest.
WAIST = (58, 88)
#: The heights between which an arm passes to its hand.
WRIST = (79, 73)


def room(name):
    """The corners of what the part `name` is sculpted within; the skull lies about its own middle."""
    return SKULL_ROOM if name == "ngasta_skull" else ROOM


def flesh_shares(points):
    """The tail along its bones from the gown to its tip, each hand on its own."""
    tail = points[:, 1] < -12
    joints = [BONES[bone][1][1] for bone in TAIL]
    out = {bone: tail * np.interp(-points[:, 1], [-at for at in joints], np.eye(len(TAIL))[k]) for k, bone in enumerate(TAIL)}
    return out | {bone: ~tail * share for bone, share in arm_shares(points).items()}


def arm_shares(points):
    """Each arm on its bone, passing to the hand's at the wrist."""
    out = {}
    for side, (arm, hand) in ARMS.items():
        own = (points[:, 0] > 0) == (side == "R")
        held = smoothstep(*WRIST, points[:, 2])
        out |= {arm: own * (1 - held), hand: own * held}
    return out


def head_shares(points):
    """The whole head on its bone."""
    return {FACE_BONE: np.ones(len(points))}


def in_sleeve(points):
    """How far each point of the gown belongs to a sleeve and not to the body, 0 to 1."""
    x, y, z = points.T
    half = np.column_stack([np.abs(x), y, z])
    gap = polyline_distance(half, np.array(body.ARM, float), np.zeros(len(body.ARM)))
    shape = body.gown_shape(points)
    own = smoothstep(14.2, 9.0, gap) * smoothstep(.4, 4.4, shape)
    top = .55 * smoothstep(9, 15, half[:, 0]) * smoothstep(98, 108, z) * smoothstep(-20, -10, y) * smoothstep(12, 4, y)
    return np.maximum(own, top)


def robe_shares(points):
    """The gown still at the hem and with the chest above the waist; each sleeve on its own arm."""
    sleeve, high = in_sleeve(points), smoothstep(*WAIST, points[:, 2])
    out = {BASE: (1 - sleeve) * (1 - high), CHEST: (1 - sleeve) * high}
    return out | {arm: sleeve * ((points[:, 0] > 0) == (side == "R")) for side, (arm, _) in ARMS.items()}


def pad_shares(points):
    """The hide and its skull on the arm they lie on."""
    return {ARMS["R"][0]: np.ones(len(points))}


SHARES = {"ngasta_head": head_shares, "ngasta_teeth": head_shares, "ngasta_flesh": flesh_shares, "ngasta_robe": robe_shares, "ngasta_hide": pad_shares, "ngasta_skull": pad_shares, "ngasta_medallion": robe_shares}


def on_bones(weigh, points):
    """The shares `weigh` gives as an array with a column for each of his bones."""
    return listed(weigh(points), list(BONES))


def finished(name, folder):
    """({texture path: bytes}, shape) of one baked part."""
    statue = STATUES[name]
    corners = np.load(folder / "mesh.npz")["corners"].copy()
    corners[:, :3] /= statue.size
    if name == "ngasta_skull":
        corners[:, :3] = body.PAD + (corners[:, :3] + body.ON_PAD) @ body.PAD_WAYS
        corners[:, 3:6] = corners[:, 3:6] @ body.PAD_WAYS
    payload = corner_payload(corners)
    print(f"{name}: {len(payload['tris']):,} triangles, {len(payload['verts']):,} vertices", flush=True)
    metal = statue.cube if name in SHINY else None
    shader = lighting(FOLDER, name, False, statue.glossiness, statue.specular, metal, .8)
    files = {rel: raw for rel, raw in baked_textures(FOLDER, name, folder).items() if metal or not rel.stem.endswith("_m")}
    return files, build_shape(name, payload, shader)


def whisker_shape():
    """The barbels as thin tapering tubes, colored from a small page of their own."""
    corners = []
    for line, radii in head.whiskers():
        path = spline(np.column_stack([line, radii]), steps=4)
        spots, wide = body.ORIGIN + body.HEAD * (path[:, :3] - body.FROM), body.HEAD * path[:, 3]
        way = np.gradient(spots, axis=0)
        side = np.cross(way, (0, 1.0, 0))
        side /= np.linalg.norm(side, axis=1, keepdims=True)
        ahead = np.cross(side, way / np.linalg.norm(way, axis=1, keepdims=True))
        turn = np.linspace(0, 2 * np.pi, 7)
        out = np.cos(turn)[None, :, None] * side[:, None] + np.sin(turn)[None, :, None] * ahead[:, None]
        rows = np.concatenate([spots[:, None] + wide[:, None, None] * out, out,
                               np.stack(np.broadcast_arrays(turn / (2 * np.pi), np.linspace(0, 1, len(path))[:, None]), -1)], -1)
        a, b, c, d = rows[:-1, :-1], rows[:-1, 1:], rows[1:, 1:], rows[1:, :-1]
        corners.append(np.stack([a, c, b, a, d, c], 2).reshape(-1, 8))
    return build_shape("ngasta_whiskers", corner_payload(np.concatenate(corners)), lighting(FOLDER, "ngasta_whisker", False, 40, .4))


def fur_shape():
    """The strips of fur round the trophy, cut out along their hairs."""
    shape = build_shape("ngasta_fur", corner_payload(body.fur()), lighting(FOLDER, "ngasta_fur", True, 20, .25))
    cut_out(shape, 100)
    return shape


def fur_pages():
    """{texture path: DDS bytes} of the fur, its relief taken from its light and dark hairs."""
    page = body.fur_page()
    height = np.asarray(page.convert("L"), float)
    across, down = np.gradient(height, axis=1) / 40, np.gradient(height, axis=0) / 60
    flat = np.dstack([-across, down, np.ones_like(height)])
    flat = flat / np.linalg.norm(flat, axis=2, keepdims=True) * 127.5 + 127.5
    normal = np.dstack([flat, np.full_like(height, 60)]).astype(np.uint8)
    return {FOLDER / "ngasta_fur.dds": encode_dds(page), FOLDER / "ngasta_fur_n.dds": encode_dds(Image.fromarray(normal, "RGBA"))}


def whisker_pages():
    """{texture path: DDS bytes} of the barbels: dark, ringed, a little paler toward the root."""
    high, wide = 256, 32
    down = np.linspace(0, 1, high)[:, None]
    ring = .85 + .15 * np.sin(down * 240) + .06 * np.random.default_rng(2).normal(size=(high, wide))
    color = (np.array((88, 66, 60)) * down[..., None] + np.array((44, 34, 36)) * (1 - down[..., None])) * ring[..., None]
    flat = np.dstack([np.full((high, wide), 128.0), 128 + 40 * np.cos(down * 240) * np.ones(wide), np.full((high, wide), 250.0), np.full((high, wide), 70.0)])
    pages = {"": Image.fromarray(np.clip(color, 0, 255).astype(np.uint8)), "_n": Image.fromarray(flat.astype(np.uint8), "RGBA")}
    return {FOLDER / f"ngasta_whisker{end}.dds": encode_dds(page) for end, page in pages.items()}


def main():
    """Build the parts asked for and put the whole figure together."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parts", nargs="*", choices=list(STATUES), default=list(STATUES), help="Only sculpt these again")
    parser.add_argument("--blender", default=BLENDER, type=Path, help="Blender executable")
    parser.add_argument("--output", default=OUTPUT, type=Path, help="Loose mod directory")
    args = parser.parse_args()
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    for name in args.parts:
        bake_form(name, Drawn(STATUES[name]), room(name) * STATUES[name].size, args.blender)
    files, parts = whisker_pages() | fur_pages(), [(whisker_shape(), head_shares), (fur_shape(), pad_shares)]
    for name in STATUES:
        pages, shape = finished(name, WORK / name)
        files |= pages
        parts.append((shape, SHARES[name]))
    files[MESH] = skinned_nif([(shape, partial(on_bones, weigh)) for shape, weigh in parts])
    for rel, raw in files.items():
        target = args.output / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)


if __name__ == "__main__":
    main()
