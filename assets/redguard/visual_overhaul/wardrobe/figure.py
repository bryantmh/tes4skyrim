"""The person the clothes are cut on: Skyrim's own bodies as a field to sculpt over, and as the source of every fit.

Bodies come from the player's game, at both ends of the weight slider, with the ground at 0 (`worn.resting`).
See: docs/commentary/assets_redguard_visual_overhaul.md#wardrobe
"""
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from scipy.ndimage import gaussian_filter, map_coordinates
from scipy.spatial import ConvexHull, cKDTree

from asset_convert.character.body_slots import skin_weights
from asset_convert.character.worn import BODIES, resting
from asset_convert.nif.render_shapes import points_of, shapes_of, triangles_of
from asset_convert.nif.sse_nif import read_nif
from asset_convert.sources.skyrim_assets import get_asset_bytes
from cage_sculpt import along, load_cage, save_fields, smoothstep
from overhaul_build import ROOT

WORK = ROOT / "temp/redguard_remodels/wardrobe"
#: The files of a person by sex (all of a child is in one); every one but the heads and his comes in both weights.
FILES = {False: ("malebody", "malehands", "malefeet", "malehead"), True: ("femalebody", "femalehands", "femalefeet", "femalehead"), "child": ("childfeet",)}
#: The third "sex": Skyrim's children, who have one weight.
CHILD = "child"
#: Whose body the garment being drawn is cut on, set by its first stroke.
CUT = {"female": False, "rise": 0.0}
#: How far back Skyrim's body files stand from the bones' own places.
SET_BACK = np.array((0, 1.5475, 0))
#: The limbs their cross-sections are taken about: (bone, the bone after it), %s for the side.
LIMBS = (("NPC %s UpperArm [%sUar]", "NPC %s Forearm [%sLar]"), ("NPC %s Forearm [%sLar]", "NPC %s Hand [%sHnd]"),
         ("NPC %s Thigh [%sThg]", "NPC %s Calf [%sClf]"), ("NPC %s Calf [%sClf]", "NPC %s Foot [%sft ]"))
#: The line up the middle of the trunk that its cross-sections are taken about.
TRUNK = ((0, 1.0, 60), (0, 0, 75), (0, -.5, 90), (0, -2.5, 104), (0, -3.0, 114), (0, 0, 126))


#: The middle that girths are measured from (its y), in how many directions, and up to what height.
MIDDLE, TURNS, TALL = -.6, 72, 126
#: How much narrower cloth may get per unit down where a waist draws in: it hangs from the chest rather than cling.
CLING = -.22
#: How much higher a woman's waistbands sit than a man's, over the rows that is made up in.
HIGHER, WAISTED = 3.0, (68, 78)
#: How far about a place that the skin would show through the cloth is lifted with it.
SPREAD = 4.0
#: How far about it the parts of jewelry move together.
SOLID = 2.5


@dataclass(frozen=True)
class Body:
    """One body: points, triangles, outward normals per point, and the shares of its `bones` per point."""

    points: np.ndarray
    tris: np.ndarray
    normals: np.ndarray
    shares: np.ndarray
    bones: tuple


def body_shapes(female, weight, clad=False):
    """Every skin shape of the person, underwear left out unless `clad`."""
    for name in FILES[female]:
        stem = name if name.endswith("head") or female == CHILD else f"{name}_{weight}"
        for shape in shapes_of(read_nif(get_asset_bytes(f"{BODIES}{stem}.nif"))):
            if clad or b"Underwear_" not in shape.name:
                yield shape


@lru_cache(None)
def body(female=False, weight=0):
    """The whole person as one Body, in Skyrim's underwear: there is no skin under that."""
    bones, points, tris, shares, start = tuple(sorted(resting(female is True))), [], [], [], 0
    for shape in body_shapes(female, weight, True):
        own = skin_weights(shape)
        held = np.zeros((len(own), len(bones)))
        for column, bone in enumerate(shape.skin_instance.bones):
            held[:, bones.index(bone.name.decode("latin1"))] += own[:, column]
        points.append(np.asarray(points_of(shape), float) + SET_BACK)
        tris.append(np.asarray(triangles_of(shape)) + start)
        shares.append(held)
        start += len(own)
    points, tris = np.vstack(points), np.vstack(tris)
    normals, corners = np.zeros_like(points), points[tris]
    for k in range(3):
        np.add.at(normals, tris[:, k], np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]))
    return Body(points, tris, normals / np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-9), np.vstack(shares), bones)


def field(female=False):
    """The person's skin as a distance field, sampled once and kept in the work folder."""
    folder = WORK / ("female_clad" if female else "male_clad")
    if not (folder / "cage.json").exists():
        person = body(female)
        corners = person.points[person.tris]
        sound = np.linalg.norm(np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]), axis=1) > 1e-6
        save_fields(corners[sound], {"all": np.ones(int(sound.sum()), bool)}, folder, 1.0, sigmas=(.4, 1.2, 2.4, 4.0), pad=16.0)
    return load_cage(str(folder))


def cut_on(female, rise=0.0):
    """Cut all drawn from here on in this process on a woman's or a man's body, its waistband `rise` higher."""
    CUT.update(female=female, rise=rise)


def risen(points, rise=None):
    """Where places of a garment as drawn are on the body it is cut on: men's trousers sit higher on a woman."""
    rise = CUT["rise"] if rise is None else rise
    return points + np.outer(rise * smoothstep(*WAISTED, points[:, 2]), (0, 0, 1)) if rise else points


def whose(female=None):
    """Whether a woman's body is meant: the one the garment is cut on, unless told."""
    return CUT["female"] if female is None else female


def beside(points, female=None, softness=.4):
    """How far each point lies outside the person's skin, the skin's own detail rounded by `softness`."""
    return field(whose(female)).distance(risen(points), np.broadcast_to(np.asarray(softness, float), len(points)))


def pulled(points, person, values, ease, count=16):
    """`values` of the skin points of `person` nearest to `points`, blended over about `ease` units."""
    _, near = cKDTree(person.points).query(points, k=count)
    gap = np.linalg.norm(person.points[near] - points[:, None], axis=2)
    pull = np.exp(-((gap - gap.min(1, keepdims=True)) / ease) ** 2)
    return (values[near] * pull[..., None]).sum(1) / pull.sum(1)[:, None]


def skin_shares(points, female=False, weight=0):
    """{bone: share} for cloth at `points`, from the skin under it."""
    person = body(female, weight)
    shares = pulled(points, person, person.shares, .8)
    return {bone: shares[:, k] for k, bone in enumerate(person.bones) if shares[:, k].max() > .02}


def middle_of(person, female):
    """The nearest place on its limb's or the trunk's middle line for every point of a body."""
    points, trunk, spots = person.points, np.array(TRUNK, float), resting(female is True)
    out = np.column_stack([np.interp(points[:, 2], trunk[:, 2], trunk[:, k]) for k in range(2)] + [points[:, 2]])
    for side in "LR":
        for bone, after in LIMBS:
            start, end = (spots[name.replace("%s", side)][0] for name in (bone, after))
            word = bone.split(" ")[2]
            held = person.shares[:, [k for k, name in enumerate(person.bones) if f" {side} {word}" in name.replace("Upperarm", "UpperArm")]].sum(1) > .5
            t = (points - start) @ (end - start) / ((end - start) @ (end - start))
            out[held] = (start + t[:, None] * (end - start))[held]
    return out


@lru_cache(4)
def crossed(female, to_female):
    """The move of every thin skin point of one person onto another's body, straight out from the middle lines both share."""
    one, two = body(female), body(to_female)
    middle, other = middle_of(one, female), middle_of(two, to_female)
    size, far = (np.maximum(np.linalg.norm(body_.points - line, axis=1), 1e-6) for body_, line in ((one, middle), (two, other)))
    way, unit = (one.points - middle) / size[:, None], (two.points - other) / far[:, None]
    gap, near = cKDTree(np.column_stack([other, 14 * unit])).query(np.column_stack([middle, 14 * way]), k=6)
    pull = np.exp(-(gap / 2.2) ** 2) + 1e-9
    move = way * ((far[near] * pull).sum(1) / pull.sum(1) - size)[:, None]
    _, around = cKDTree(one.points).query(one.points, k=24)
    for _ in range(3):
        move = move[around].mean(1)
    return move


def taped(spots, rows, count):
    """(row, direction) table of how far a tape drawn tight round the `spots`, places about a middle, lies from it at each whole row."""
    turns = np.arange(TURNS) * 2 * np.pi / TURNS
    ways, out = np.column_stack([np.cos(turns), np.sin(turns)]), np.zeros((count, TURNS))
    for row in range(count):
        near = np.argsort(np.abs(rows - row))
        planes = ConvexHull(spots[near[:max(30, (np.abs(rows - row) < .9).sum())]]).equations
        out[row] = (-planes[:, 2] / np.maximum(ways @ planes[:, :2].T, 1e-6)).min(1).clip(0)
    return gaussian_filter(out, (1.0, 1.0), mode=("nearest", "wrap"))


@lru_cache(None)
def flank(female=False):
    """How far out to the side the trunk's own skin reaches at each whole unit of height."""
    person = body(female)
    arms = person.shares[:, [k for k, bone in enumerate(person.bones) if any(word in bone.lower() for word in ("arm", "hand", "finger"))]].sum(1)
    side, z = np.abs(person.points[arms < .5][:, 0]), person.points[arms < .5][:, 2]
    return gaussian_filter(np.array([side[np.abs(z - high) < 1.5].max(initial=0) for high in range(TALL)]), 1.0)


@lru_cache(None)
def girth(female=False, weight=0):
    """(height, direction) table of how far a tape drawn tight round the trunk and the legs lies from the middle, by whole units."""
    person = body(female, weight)
    arms = person.shares[:, [k for k, bone in enumerate(person.bones) if any(word in bone.lower() for word in ("arm", "hand", "finger"))]].sum(1)
    corners = person.points[person.tris[(arms[person.tris] < .5).all(1)]]
    shares = np.array([(a, b, 4 - a - b) for a in range(5) for b in range(5 - a)]) / 4
    spots = np.einsum("pk,tkd->ptd", shares, corners).reshape(-1, 3) - (0, MIDDLE, 0)
    return taped(spots[:, :2], spots[:, 2], TALL)


@lru_cache(None)
def draped(female=False, weight=0, top=104, spread=CLING):
    """The `girth` of cloth that hangs from the height `top`: below it never less than what is above, `spread` wider per unit down."""
    out = girth(female, weight).copy()
    for high in range(top - 1, -1, -1):
        out[high] = np.maximum(out[high], out[high + 1] + spread)
    return gaussian_filter(out, (1.5, 1.0), mode=("nearest", "wrap"))


@lru_cache(None)
def lain(female, weight, layer, legs):
    """The girth table a garment of a `layer` at the waist is fitted by.

    Trousers cling, skirts hang from the waist, tucked shirts hang from the chest and are gathered in at the waist, and all
    else hangs from the chest.
    """
    if layer == "bottom":
        return girth(female, weight) if legs else draped(female, weight, 80, CLING)
    share = smoothstep(80, 92, np.arange(TALL))[:, None] if layer == "tucked" else 1
    return girth(female, weight) * (1 - share) + draped(female, weight) * share


def girth_at(table, points):
    """(a `table`'s girth toward every point at its height, how far the point is from the middle)."""
    x, y, z = (risen(points) - (0, MIDDLE, 0)).T
    turn = np.mod(np.arctan2(y, x) * TURNS / (2 * np.pi), TURNS)
    return map_coordinates(np.column_stack([table, table[:, 0]]), (np.clip(z, 0, TALL - 1), turn), order=1), np.hypot(x, y)


def fitted(points, female, to_female, to_weight, legs=False, layer=None, solid=False):
    """Cloth sculpted over the thin body of one person, moved to lie as far off another; it has `legs` or hangs, `lain` by its `layer`.

    What is `solid`, like the links of a chain, moves in pieces and is not bent.
    """
    if (female, 0) == (to_female, to_weight):
        return points
    points, back = np.unique(points.round(4), axis=0, return_inverse=True)
    if solid:
        return (points + evened(points, pulled(points, body(female), body(to_female, to_weight).points - body(female).points, 1.6)))[back.ravel()]
    if layer == "bottom" and female != to_female:
        points = points + np.outer(HIGHER * (1 if to_female else -1) * smoothstep(*WAISTED, points[:, 2]), (0, 0, 1))
    thin, other = body(to_female), body(to_female, to_weight)
    limbs = points + pulled(points, body(female), crossed(female, to_female), 1.6) if female != to_female else points
    if to_weight:
        limbs = limbs + pulled(limbs, thin, other.points - thin.points, 1.6)
    shod = smoothstep(13, 8, points[:, 2])[:, None]
    limbs = limbs * (1 - shod) + on_foot(points, body(female), other) * shod
    (old, far), (new, _) = (girth_at(lain(*who, layer, legs), points) for who in ((female, 0), (to_female, to_weight)))
    way = (points - (0, MIDDLE, 0)) * (1, 1, 0) / np.maximum(far, 1e-6)[:, None]
    held = 1 if legs else smoothstep(58, 70, points[:, 2])
    grown = ((limbs - points) * way).sum(1) * held + (new - old) * (1 - held) if female == to_female else new - old
    trunk = points + way * np.maximum((new - old) * np.minimum(far / old, 1), grown)[:, None]
    share = on_trunk(points, legs)[:, None] * (female != to_female or layer not in ("tucked", "bottom"))
    share = share * smoothstep(92, 82, points[:, 2])[:, None] if female == to_female else share
    moved = limbs * (1 - share) + trunk * share
    for _ in range(2 if female != to_female else 0):
        moved = cleared(moved, points, body(female), other)
    level = on_trunk(points, legs) * smoothstep(62, 71, points[:, 2]) * smoothstep(100, 90, points[:, 2])
    level = np.maximum(level, smoothstep(5, 2.5, points[:, 2]))
    moved[:, 2] = points[:, 2] * level + moved[:, 2] * (1 - level)
    return moved[back.ravel()]


def evened(points, moves):
    """The `moves` of points, each the mean of those within SOLID of it."""
    near = cKDTree(points).query_ball_point(points, SOLID)
    return np.array([moves[at].mean(0) for at in near])


def on_foot(points, one, two):
    """`points` about the feet of the body `one`, stretched evenly to the length and the width of those of `two`."""
    ends = []
    for person in (one, two):
        foot = person.points[(person.points[:, 2] < 5) & (person.points[:, 0] > 0)]
        ends.append((foot.min(0)[:2], foot.max(0)[:2]))
    (low, high), (to_low, to_high) = ends
    side = np.column_stack([np.abs(points[:, 0]), points[:, 1]])
    out = to_low + (side - low) * (to_high - to_low) / (high - low)
    return np.column_stack([out[:, 0] * np.where(points[:, 0] < 0, -1, 1), out[:, 1], points[:, 2]])


def on_trunk(points, legs):
    """1 where cloth lies about the trunk or hangs from it, 0 on the arms and the shoulders, and below the hips on `legs`."""
    side, z = np.abs(points[:, 0]), points[:, 2]
    line = np.array([resting(False)[f"NPC R {bone}"][0] for bone in ("UpperArm [RUar]", "Forearm [RLar]", "Hand [RHnd]")])
    place, gap = along(np.column_stack([side, points[:, 1:]]), line)
    out = 13 + 6 * smoothstep(90, 72, z)
    on_arm = smoothstep(out, out + 3, side) * (gap < 9) if ((place > 14) & (gap < 8) & (side > 17)).any() else 0
    return (1 - on_arm) * smoothstep(106, 98, z) * (smoothstep(58, 68, z) if legs else 1)


def surface(person):
    """(places, ways out) all over a body's skin, not only at its points."""
    shares = np.array([(a, b, 3 - a - b) for a in range(4) for b in range(4 - a)]) / 3
    spots, ways = (np.einsum("pk,tkd->ptd", shares, of[person.tris]).reshape(-1, 3) for of in (person.points, person.normals))
    _, once = np.unique(spots.round(1), axis=0, return_index=True)
    return spots[once], ways[once] / np.maximum(np.linalg.norm(ways[once], axis=1, keepdims=True), 1e-6)


def cleared(points, before, old, new):
    """`points` moved out of the skin of the body `new`: what lay farther off `old` `before` stays the outer layer; loose cloth is let be."""
    heights = []
    for spots, person in ((before, old), (points, new)):
        skin, ways = surface(person)
        far, near = cKDTree(skin).query(spots)
        heights.append(((spots - skin[near]) * ways[near]).sum(1))
    push = ways[near] * (np.maximum(np.minimum(heights[0], .3 + .5 * heights[0]) - heights[1], 0) * (heights[1] > -4) * smoothstep(3.5, 2.0, far))[:, None]
    gap, around = cKDTree(points).query(points, k=min(48, len(points)), distance_upper_bound=SPREAD)
    pull, around = np.where(np.isfinite(gap), 1 - gap / SPREAD, 0), np.minimum(around, len(points) - 1)
    size = np.linalg.norm(push, axis=1)
    push = push[np.take_along_axis(around, (size[around] * (pull > .3)).argmax(1)[:, None], 1)[:, 0]]
    for _ in range(3):
        push = (push[around] * pull[..., None]).sum(1) / np.maximum(pull.sum(1), 1e-6)[:, None]
    return points + push
