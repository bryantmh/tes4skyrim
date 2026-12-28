"""Build the gremlin Jaganvir makes of Cyrus: his head, teeth, body and crimson vest on the bones
of his own skeleton, and his arms as he sees them himself."""
import argparse
from functools import partial
import os
from pathlib import Path
import sys

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent)]

from asset_convert.character.worn import arm_shares, nearest_shares, worn_nif
from asset_convert.nif.shape_export import build_shape, corner_payload, lighting
from gremlin import body, hands, head
from overhaul_build import OUTPUT
from remodel import BLENDER
from statue import WORK, Drawn, Statue, bake_form, baked_textures
from tes4_export.redguard_gremlin import body_nif, skeleton

MESH, FIRST = (f"meshes/redguard/redguard/gremlin/{name}.nif" for name in ("body", "1stperson"))
FOLDER = Path("textures/redguard/worn")
HEAD = (head.skull, head.ears, head.eyes, head.nose, head.mouth)
BODY = (body.torso, body.arms, body.legs, body.feet)
#: The boxes round his eyes and mouth, and round his hands, which get more triangles and more of the page.
FACE = (((-15, 2, 146), (15, 28, 180)),)
HANDS = (((14, 0, 90), (26, 14, 108)), ((-26, 0, 90), (-14, 14, 108)))
ARMS = (hands.arm, hands.palm, hands.fingers)
GRIPS = (((22, -2, 52), (36, 18, 74)), ((-36, -2, 52), (-22, 18, 74)))
PAINTED = partial(Statue, tones=None, paint="painted", mirrored=True)
STATUES = {
    "gremlin_head": PAINTED((*HEAD, head.folded), painter=head.paint, base=HEAD, coarse=2.4, fine=FACE, triangles=11000, glossiness=45, specular=.6, size=8.0, detail=1.0),
    "gremlin_teeth": PAINTED((head.teeth,), painter=head.teeth_paint, coarse=1.4, triangles=2600, texture=512, glossiness=80, specular=1.0, size=14.0, detail=1.2),
    "gremlin_body": PAINTED((*BODY, body.skin), painter=body.paint, base=BODY, coarse=2.4, fine=HANDS, triangles=13000, glossiness=35, specular=.4, size=5.0, detail=1.0),
    "gremlin_vest": PAINTED((body.vest,), painter=body.vest_paint, coarse=1.6, triangles=5000, texture=1024, glossiness=12, specular=.08, size=8.0, detail=1.2),
    "gremlin_hands": PAINTED((*ARMS, hands.skin), painter=hands.paint, base=ARMS, coarse=2.2, fine=GRIPS, triangles=16000, glossiness=40, specular=.45, size=12.0, detail=1.0),
}
#: What each part is sculpted within: low and high corners, with the ground at 0.
ROOMS = {"gremlin_head": ((-46, -30, 120), (46, 32, 212)), "gremlin_teeth": ((-14, 2, 144), (14, 24, 164)),
         "gremlin_body": ((-56, -34, -3), (56, 48, 142)), "gremlin_vest": ((-30, -26, 88), (30, 24, 137)), "gremlin_hands": ((-38, -13, 50), (38, 20, 114))}
SPINE = ("NPC Pelvis [Pelv]", "NPC Spine [Spn0]", "NPC Spine1 [Spn1]", "NPC Spine2 [Spn2]", "NPC Neck [Neck]", "NPC Head [Head]")
#: How thick he is round each bone of his trunk, and of a limb: a point goes to the bone it is nearest in thicknesses.
THICK = {"Pelvis": 20.0, "Spine": 20.0, "Spine1": 18.0, "Spine2": 12.0, "Neck": 6.0, "Head": 14.0,
         "UpperArm": 3.0, "Forearm": 2.4, "Hand": 3.0, "Thigh": 9.0, "Calf": 4.0, "Foot": 6.0, "Toe0": 7.0}
CROWN, TIPS, TOES = (0, -4, 188), (21.5, 7, 96), (40, 22, 2)


def segments(bones):
    """{bone: (start, end, thickness)} of him as his skeleton stands."""
    spots = {name: bone.place for name, bone in skeleton().items()}
    out = {name: (spots[name], spots[after]) for name, after in zip(SPINE, SPINE[1:])} | {SPINE[-1]: (spots[SPINE[-1]], CROWN)}
    for side, way in (("R", 1), ("L", -1)):
        arm, leg = ([f"NPC {side} {part} [{side}{short}]" for part, short in limb] for limb in LIMBS)
        for chain, end in ((arm, TIPS), (leg, TOES)):
            stops = [*(spots[name] for name in chain), np.array(end) * (way, 1, 1)]
            out |= {name: ends for name, *ends in zip(chain, stops, stops[1:])}
    return {name: (*ends, THICK[name.split(" [")[0].split()[-1]]) for name, ends in out.items() if name.split(" [")[0].split()[-1] in bones}


LIMBS = ((("UpperArm", "Uar"), ("Forearm", "Lar"), ("Hand", "Hnd")), (("Thigh", "Thg"), ("Calf", "Clf"), ("Foot", "ft "), ("Toe0", "Toe")))


def body_shares(points):
    """His skin on every bone below the head, each side's limbs on that side alone."""
    shares = nearest_shares(points, segments(set(THICK) - {"Head"}), 6.0)
    for name in shares:
        if name[4] in "LR" and name[5] == " ":
            shares[name] = shares[name] * ((points[:, 0] > 0) == (name[4] == "R"))
    return whole(shares)


def vest_shares(points):
    """The vest on the trunk's bones, so that it never follows an arm."""
    return whole(nearest_shares(points, segments({"Spine", "Spine1", "Spine2"}), 6.0))


def head_shares(points):
    """The head on its bone, passing to the neck's below the jaw."""
    held = np.clip((points[:, 2] - 134) / 9, 0, 1) if len(points) else np.zeros(0)
    held = np.where(np.linalg.norm(points[:, :2] + (0, 3.6), axis=1) > 10, 1.0, held)
    return {SPINE[-1]: held, SPINE[-2]: 1 - held}


def whole(shares):
    """`shares` made to add up to 1 at every point."""
    total = sum(shares.values())
    return {name: share / total for name, share in shares.items()}


SHARES = {"gremlin_head": head_shares, "gremlin_teeth": lambda points: {SPINE[-1]: np.ones(len(points))}, "gremlin_body": body_shares, "gremlin_vest": vest_shares,
          "gremlin_hands": arm_shares}


def finished(name, folder):
    """({texture path: bytes}, (shape, its shares)) of one baked part."""
    statue = STATUES[name]
    corners = np.load(folder / "mesh.npz")["corners"].copy()
    corners[:, :3] /= statue.size
    payload = corner_payload(corners)
    print(f"{name}: {len(payload['tris']):,} triangles, {len(payload['verts']):,} vertices", flush=True)
    files = {rel: raw for rel, raw in baked_textures(FOLDER, name, folder).items() if not rel.stem.endswith("_m")}
    shape = build_shape(name, payload, lighting(FOLDER, name, False, statue.glossiness, statue.specular))
    return files, (shape, SHARES[name](np.array(payload["verts"])[:, :3]))


def main():
    """Build the parts asked for and put the whole gremlin together."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parts", nargs="*", choices=list(STATUES), default=list(STATUES), help="Only sculpt these again")
    parser.add_argument("--blender", default=BLENDER, type=Path, help="Blender executable")
    parser.add_argument("--output", default=OUTPUT, type=Path, help="Loose mod directory")
    args = parser.parse_args()
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    for name in args.parts:
        bake_form(name, Drawn(STATUES[name]), np.array(ROOMS[name], float) * STATUES[name].size, args.blender)
    files, parts = {}, {}
    for name in STATUES:
        pages, parts[name] = finished(name, WORK / name)
        files |= pages
    seen, _ = parts.pop("gremlin_hands")
    files |= {MESH: body_nif(parts.values()), FIRST: worn_nif([(seen, arm_shares)])}
    for rel, raw in files.items():
        target = args.output / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)


if __name__ == "__main__":
    main()
