"""Build the clothes: sculpt each garment, fit it to both sexes at both weights, and note the skin it leaves bare.

    python assets/redguard/visual_overhaul/wardrobe/build.py --only cyrus_top [--assemble] [--output <folder>]

See: docs/commentary/assets_redguard_visual_overhaul.md#wardrobe
"""
import argparse
import json
from dataclasses import dataclass, replace
from functools import lru_cache, partial
import os
from pathlib import Path
import sys

import numpy as np
from PIL import Image
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent)]

from asset_convert.character.worn import HEAD_HIGH, loose_nif, worn_nif
from asset_convert.character.worn_skin import skin_triangles
from asset_convert.nif.shape_export import build_shape, corner_payload, lighting
from asset_convert.sources import output_files
from asset_convert.texture.image_transcode import encode_dds
from overhaul_build import OUTPUT
from remodel import BLENDER
from statue import WORK, Drawn, Statue, bake_form, baked_textures
from wardrobe import cyrus, dram, guard, rags, robes, sailors, townsfolk, trinkets
from wardrobe.figure import CHILD, HIGHER, cut_on, fitted, risen, skin_shares
from wardrobe.folded import folded
from wardrobe.layers import layer_of
from wardrobe.tailor import parts_told

MESHES, TEXTURES = Path("meshes/redguard/worn"), Path("textures/redguard/worn")
#: Where the skin each garment leaves bare is told, for the Meshes step.
BARE = MESHES / "skin.json"
#: The rooms garments are made within: low and high corners, with the ground at 0.
TORSO, LEGS, FEET = (((-37, -20, 60), (37, 22, 124)), ((-22, -18, 22), (22, 20, 84)), ((-22, -18, -2), (22, 24, 40)))
HANDS, HEAD, LONG = (((-42, -14, 56), (42, 18, 100)), ((-15, -16, 104), (15, 16, 137)), ((-40, -22, 50), (40, 24, 124)))

#: Those garments are fitted to by letter: whose body, and its ends of the weight slider.
PEOPLE = {"m": (False, (0, 1)), "f": (True, (0, 1)), "c": (CHILD, (0,))}
#: How much of its color cloth keeps, and the darkening that brings it to the tones of Skyrim's own clothes.
DYE, DARK, DEEP = .74, .92, 1.38
#: Skyrim's reflections for steel.
STEEL = "textures" + chr(92) + "cubemaps" + chr(92) + "shinydull_e.dds"
#: The bone that hats and helmets are fixed to.
HEAD_BONE = "NPC Head [Head]"
#: How far the skin goes on under the edge of the cloth: close cloth, and loose.
TUCK, INWARD = 4.8, 14.0
#: Cloth farther than this from the skin can be looked into, and how near a limb's end counts as at it.
LOOSE, SEAM = 1.2, 2.5
#: Cloth this near a place on the skin covers it, even from a little below: the reduced mesh cuts corners.
TOUCHING = .9
#: Underwear is drawn when any of its triangles shows below CUPS, WIDE of any cloth and with no skin beneath it.
CUPS, WIDE = 101, 2.2
#: How far below the skin cloth may lie and still cover it: the game hides that skin, so the cloth is what shows.
SUNK = 1.0
#: The fewest triangles of skin an opening shows, and how much of the skin this near its middle is bare.
OPENING, OPEN, ABOUT = 40, .75, 3.0


@dataclass(frozen=True)
class Garment:
    """One item: its sculpts, the room it is made in, the biped slot it is drawn with, and the body parts it hides,
    whose bare places are part of its mesh.

    `female` is whom it is drawn for; it is cut anew on the body of each of the `people`, and one for children has no ground model.
    A `stiff` one is armor and not folded; a top that is `tucked` goes into what is worn below; what has a `shine` mirrors its surroundings;
    between the heights `bare` it covers none of the skin of its body parts.
    """

    statue: Statue
    room: tuple
    slot: int
    hides: tuple
    female: bool = False
    people: str = "mf"
    hangs: bool | None = None
    stiff: bool = False
    tucked: bool = False
    shine: bool = False
    bare: tuple = (999.0, 999.0)

    @property
    def rigid(self):
        """Whether it moves with the head alone: all that is worn on it, but not a mask that goes down the neck."""
        return self.slot in (31, 42) or self.slot == 44 and self.statue.painter is not dram.mask_paint

    def cut_for(self, sex):
        """The Statue of it cut on the body of a `sex`; what a head alone wears, and a child's clothes, are cut once."""
        female = sex == "f"
        if female == self.female or not self.twice:
            return self.statue
        rise = HIGHER * (1 if female else -1) * (self.slot == 49)
        strokes = (partial(parts_told, female=female, rise=rise), *self.statue.strokes[1:])
        return replace(self.statue, strokes=strokes)

    @property
    def twice(self):
        """Whether men and women have a sculpt each."""
        return self.people == "mf" and self.slot in (32, 33, 35, 37, 49)

    @property
    def legs(self):
        """Whether it goes round each leg by itself: trousers and boots do, unless told that it `hangs`."""
        return self.slot in (49, 37) if self.hangs is None else not self.hangs


#: More rooms: boots over the knee, trousers to the ankle, the neck, coats to the knee and robes to the ground.
HIGH, ANKLES, NECK = ((-22, -18, -2), (22, 24, 62)), ((-22, -18, 10), (22, 20, 84)), ((-19, -19, 88), (19, 19, 120))
GOWN, ROBE = ((-40, -24, 28), (40, 27, 128)), ((-40, -26, 2), (40, 28, 139))
#: The body parts each biped slot's garments hide: gloves the forearms too, boots the calves, shoes only the feet.
ARMS, WHOLE, BOOTED, SHOD = (34, 60), (32, 34, 60, 49, 38), (37, 38), (37,)
HIDES = {32: (32, *ARMS), 49: (49, 38), 33: ARMS, 37: BOOTED}
#: How cloth, rough leather and polished leather or metal shine.
WOOL, SUEDE, HIDE = {"glossiness": 18, "specular": .18}, {"glossiness": 25, "specular": .3}, {"glossiness": 50, "specular": .7}
#: The finer steps a glove is made in, for its fingers to stay apart.
FINGERS = {"detail": 1.0, "coarse": 1.6}


def cut(strokes, painter, female=False, **how):
    """The Statue of a garment made by `strokes`, cut on a woman's body or a man's."""
    strokes = (partial(parts_told, female=female), *strokes)
    return Statue(strokes, None, paint="painted", painter=painter, size=8.0, **{"detail": 1.35, "coarse": 2.0} | how)


def worn(module, strokes, paint, triangles, room, slot, hides=None, hangs=None, tucked=False, female=False, bare=(999.0, 999.0), **how):
    """The Garment of `strokes` and the entry `paint` of a module's PAINTS, hiding the body parts of its slot."""
    looks = {} if slot in (32, 49, 33) and triangles > 6000 else {"texture": 1024}
    statue = cut(getattr(module, strokes), module.PAINTS[paint], female, triangles=triangles, **looks | (HIDE if slot in (37, 35, 42) else WOOL) | how)
    return Garment(statue, room, slot, HIDES.get(slot, ()) if hides is None else hides, female=female, hangs=hangs, tucked=tucked, bare=bare)


worn_by_town, worn_by_rich, worn_by_poor = (partial(worn, module) for module in (townsfolk, robes, rags))


def trinket(strokes, paint, triangles, slot):
    """The Garment of a small thing, made in finer steps."""
    return worn(trinkets, strokes, paint, triangles, NECK if slot == 35 else HEAD, slot, detail=.8, coarse=1.5)


WARDROBE = {
    "cyrus_top": Garment(cut(cyrus.TOP, cyrus.top_paint, triangles=10500, glossiness=18, specular=.15), TORSO, 32, HIDES[32]),
    "cyrus_breeches": Garment(cut(cyrus.BOTTOM, cyrus.legs_paint, triangles=6000, glossiness=22, specular=.25), LEGS, 49, (49, 38)),
    "black_boots": Garment(cut(cyrus.BOOTS, cyrus.boots_paint, triangles=4000, texture=1024, glossiness=55, specular=.8), FEET, 37, BOOTED),
    "dram_top": Garment(cut(dram.TOP, dram.top_paint, triangles=11000, glossiness=25, specular=.3), LONG, 32, HIDES[32]),
    "dram_trousers": Garment(cut(dram.BOTTOM, dram.legs_paint, triangles=6500, glossiness=22, specular=.25), LEGS, 49, (49, 38)),
    "dram_gauntlets": Garment(cut(dram.GLOVES, dram.hide_paint, triangles=6000, glossiness=40, specular=.6, **FINGERS), HANDS, 33, ARMS),
    "dram_boots": Garment(cut(dram.BOOTS, dram.hide_paint, triangles=5000, glossiness=40, specular=.6), FEET, 37, BOOTED),
    "dram_mask": Garment(cut(dram.MASK, dram.mask_paint, triangles=2500, texture=1024, glossiness=18, specular=.15), HEAD, 44, ()),
    "guard_cuirass": Garment(cut(guard.CUIRASS, guard.armor_paint, triangles=14000, glossiness=60, specular=1.0), LONG, 32, HIDES[32], stiff=True, shine=True),
    "guard_breeches": Garment(cut(guard.BREECHES, guard.breeches_paint, triangles=4000, texture=1024, glossiness=18, specular=.15), LEGS, 49, (49, 38)),
    "guard_gauntlets": Garment(cut(guard.GLOVES, guard.armor_paint, triangles=6000, texture=1024, glossiness=40, specular=.6, **FINGERS), HANDS, 33, ARMS),
    "guard_boots": Garment(cut(guard.BOOTS, guard.armor_paint, triangles=6000, glossiness=45, specular=.7), FEET, 37, BOOTED),
    "guard_helmet": Garment(cut(guard.HELMET, guard.helmet_paint, triangles=4000, texture=1024, glossiness=70, specular=1.1), HEAD, 31, (), shine=True),
    "vandar_vest": Garment(cut(sailors.VEST, sailors.vest_paint, triangles=5000, **SUEDE), TORSO, 32, HIDES[32]),
    "vandar_trousers": Garment(cut(sailors.VANDAR_LEGS, sailors.vandar_paint, triangles=6000, **WOOL), LEGS, 49, (49, 38)),
    "island_jerkin": Garment(cut(sailors.ISLAND_JERKIN, sailors.jerkin_paint, triangles=9000, **SUEDE), LONG, 32, HIDES[32]),
    "island_trousers": Garment(cut(sailors.ISLAND_LEGS, sailors.island_paint, triangles=6000, **WOOL), LEGS, 49, (49, 38)),
    "coyle_shirt": Garment(cut(sailors.SINGLET, sailors.singlet_paint, triangles=4500, **WOOL), TORSO, 32, HIDES[32], tucked=True),
    "coyle_breeches": Garment(cut(sailors.COYLE_LEGS, sailors.coyle_paint, triangles=6000, **WOOL), LEGS, 49, (49, 38)),
    "basil_tunic": Garment(cut(sailors.TUNIC, sailors.tunic_paint, triangles=12000, **SUEDE), LONG, 32, HIDES[32]),
    "basil_trousers": Garment(cut(sailors.BASIL_LEGS, sailors.basil_paint, triangles=4000, texture=1024, **WOOL), LEGS, 49, (49, 38)),
    "thigh_boots": Garment(cut(sailors.THIGH_BOOTS, sailors.boots_paint, triangles=6000, **HIDE), HIGH, 37, BOOTED),
    "yaeli_blouse": worn_by_town("YAELI_TOP", "yaeli_top", 7500, TORSO, 32, tucked=True, female=True),
    "yaeli_trousers": worn_by_town("YAELI_LEGS", "yaeli_legs", 5000, LEGS, 49, female=True),
    "crimson_boots": worn_by_town("PLAIN_BOOTS", "crimson_boots", 4000, FEET, 37),
    "red_boots": worn_by_town("PLAIN_BOOTS", "red_boots", 4000, FEET, 37),
    "tan_boots": worn_by_town("PLAIN_BOOTS", "tan_boots", 4000, FEET, 37),
    "iszara_blouse": worn_by_town("ISZARA_TOP", "iszara_top", 7000, TORSO, 32, tucked=True, female=True),
    "iszara_trousers": worn_by_town("ISZARA_LEGS", "iszara_legs", 6000, LEGS, 49, female=True),
    "gray_boots": worn_by_town("GRAY_BOOTS", "gray_boots", 4000, FEET, 37),
    "falicia_top": worn_by_town("FALICIA_TOP", "falicia_top", 6500, TORSO, 32, tucked=True, female=True),
    "falicia_trousers": worn_by_town("FALICIA_LEGS", "falicia_legs", 4500, LEGS, 49, female=True),
    "apron_dress": worn_by_town("WOMAN_DRESS", "dress", 13000, GOWN, 32, WHOLE, female=True),
    "tobias_coat": worn_by_town("TOBIAS_COAT", "tobias_coat", 15000, GOWN, 32),
    "tobias_trousers": worn_by_town("TOBIAS_LEGS", "tobias_legs", 5000, LEGS, 49),
    "riding_boots": worn_by_town("RIDING_BOOTS", "riding_boots", 4500, FEET, 37),
    "olive_boots": worn_by_town("RIDING_BOOTS", "olive_boots", 4500, FEET, 37),
    "crendal_shirt": worn_by_town("CRENDAL_TOP", "crendal_top", 7500, TORSO, 32, tucked=True),
    "crendal_trousers": worn_by_town("CRENDAL_LEGS", "crendal_legs", 5000, LEGS, 49),
    "favis_jerkin": worn_by_town("FAVIS_TOP", "favis_top", 8000, TORSO, 32),
    "favis_trousers": worn_by_town("FAVIS_LEGS", "favis_legs", 5500, ANKLES, 49),
    "plain_shoes": worn_by_town("SHOES", "shoes", 2500, FEET, 37, SHOD, bare=(5.0, 999.0)),
    "head_cloth": worn_by_town("HEAD_CLOTH", "head_cloth", 2500, HEAD, 31),
    "turban": worn_by_town("TURBAN", "turban", 3500, HEAD, 31),
    "linen_breeches": worn_by_town("LOINCLOTH", "loincloth", 5000, LEGS, 49),
    "richton_coat": worn_by_rich("RICHTON_COAT", "richton_coat", 15000, GOWN, 32),
    "richton_hose": worn_by_rich("RICHTON_LEGS", "richton_legs", 4000, LEGS, 49),
    "white_gloves": worn_by_rich("WHITE_GLOVES", "white_gloves", 5000, HANDS, 33, **FINGERS),
    "saban_blouse": worn_by_rich("SABAN_TOP", "saban_top", 8500, TORSO, 32, tucked=True, female=True),
    "saban_skirt": worn_by_rich("SABAN_SKIRT", "saban_skirt", 5500, LEGS, 49, hangs=True, female=True),
    "jaganvir_robes": worn_by_rich("JAGANVIR_ROBES", "jaganvir", 15000, ROBE, 32, WHOLE),
    "pointed_slippers": worn_by_rich("SLIPPERS", "slippers", 3000, FEET, 37, SHOD, bare=(3.6, 999.0)),
    "jffer_robes": worn_by_rich("JFFER_ROBES", "jffer", 14000, ROBE, 32, WHOLE),
    "gerrick_robe": worn_by_rich("GERRICK_ROBE", "gerrick", 13000, ROBE, 32, WHOLE),
    "nidal_robe": worn_by_rich("NIDAL_ROBE", "nidal", 13000, ROBE, 32, WHOLE),
    "voa_robe": worn_by_rich("VOA_ROBE", "voa", 11000, ROBE, 32, WHOLE),
    "erasmo_coat": worn_by_rich("ERASMO_COAT", "erasmo", 11000, LONG, 32),
    "butcher_apron": worn_by_poor("APRON", "apron", 8500, LEGS, 49, hangs=True),
    "joto_trousers": worn_by_poor("JOTO_LEGS", "joto_legs", 5000, LEGS, 49, bare=(24.0, 43.0)),
    "prisoner_vest": worn_by_poor("PRISONER_TOP", "prisoner_top", 6000, TORSO, 32),
    "prisoner_trousers": worn_by_poor("PRISONER_LEGS", "prisoner_legs", 5500, LEGS, 49, bare=(24.0, 44.0)),
    "leg_irons": worn_by_poor("IRONS", "irons", 4000, FEET, 37, SHOD, bare=(0.0, 999.0)),
    "gold_chain": trinket("GOLD_CHAIN", "gold", 5000, 35),
    "shell_necklace": trinket("SHELLS", "shells", 2500, 35),
    "ring_amulet": trinket("RING_AMULET", "silver", 2500, 35),
    "voa_medallion": trinket("MEDALLION", "stone", 4500, 35),
    "office_chain": trinket("OFFICE", "gold", 4500, 35),
    "gold_bracelets": worn(trinkets, "BRACELETS", "gold", 4000, HANDS, 33, (33,), bare=(0.0, 999.0), detail=.8, coarse=1.5),
    "eyepatch": trinket("EYEPATCH", "patch", 1200, 44),
    "circlet": trinket("CIRCLET", "silver", 2500, 42),
    "vile_clothes": Garment(cut(rags.VILE_CLOTHES, rags.PAINTS["vile"], triangles=8000, **WOOL), GOWN, 32, (32,), people="c", hangs=False),
    "vile_boots": Garment(cut(cyrus.BOOTS, cyrus.boots_paint, triangles=4000, texture=1024, **HIDE), FEET, 37, BOOTED, people="c"),
}


@lru_cache(None)
def unbacked(sex, weight):
    """Which triangles of the underwear on a sex's body have no skin close beneath them."""
    shapes = {b"Body" in skin.shape.name: skin for name, _place, skin, _start in skin_triangles(sex, weight) if "body" in name}
    over = shapes[False].arrays["verts"]
    tree, tris = cKDTree(samples(shapes[True].arrays["verts"], shapes[True].tris)), shapes[False].tris
    middles, ways = over[tris].mean(1), outward(over, tris)[tris].mean(1)
    backed = np.zeros(len(tris), bool)
    for k, near in enumerate(tree.query_ball_point(middles, 1.9)):
        off = tree.data[near] - middles[k]
        below = off @ ways[k]
        backed[k] = (((off ** 2).sum(1) - below ** 2 < .25) & (below < .3)).any()
    return ~backed


def skin_between(sex, hides, low, high):
    """The numbers of all of a sex's skin triangles in the body parts `hides` that reach between two heights."""
    out = []
    for _name, _place, skin, start in skin_triangles(sex):
        high_up = skin.arrays["verts"][skin.tris][:, :, 2] + HEAD_HIGH
        between = (high_up.max(1) > low) & (high_up.min(1) < high)
        out += (np.flatnonzero(np.isin(skin.parts, hides) & between) + start).tolist()
    return out


def bare_skin(cloth, sex, hides, weight=0, open_below=True):
    """The numbers of a sex's skin triangles in the body parts `hides` that `cloth` (samples of its surface) does not cover.

    Skyrim's underwear is kept, whole, only where an opening shows places of it that have no skin beneath, and never
    under trousers, which are not `open_below`.
    """
    tree, out = cKDTree(cloth), []
    for _name, _place, skin, start in skin_triangles(sex, weight):
        points = skin.arrays["verts"] + (0, 0, HEAD_HIGH)
        ways, count = outward(points, skin.tris), len(points)
        points, ways = (np.vstack([at, at[skin.tris].mean(1)]) for at in (points, ways))
        covered, close, outer = np.zeros(len(points), bool), np.full(len(points), 9.0), np.full(len(points), 9.0)
        for k, near in enumerate(tree.query_ball_point(points, 5.0)):
            off = cloth[near] - points[k]
            above, gap = off @ ways[k], np.linalg.norm(off, axis=1)
            beside = np.sqrt(np.maximum(gap ** 2 - above ** 2, 0))
            if near:
                close[k], outer[k] = gap.min(), above[(beside < .4) & (above > -1.5)].max(initial=-9.0)
            covered[k] = bool(near) and ((gap < TOUCHING) | (above > -SUNK) & (beside < .6 + .25 * np.abs(above))).any()
        points, outer[outer < -8] = points[:count], 9.0
        sunk = outer < 0
        held = np.isin(skin.parts, hides) & ((sunk[skin.tris].sum(1) < 2) | (outer[skin.tris] == 9).any(1))
        wanted, loose = held & ~(covered[skin.tris].all(1) & covered[count:]), close[skin.tris].min(1) > LOOSE
        spots = np.flatnonzero(wanted)
        wanted[spots] = seen(cloth, points[skin.tris[spots]].mean(1), ways[skin.tris[spots]].mean(1))
        ends = held & (throat(points[skin.tris].mean(1)) | limb_ends(points, skin.tris) & (wanted | loose))
        shown = np.union1d(openings(points, skin.tris, np.flatnonzero(broad(points, skin.tris, wanted))), np.flatnonzero(ends))
        if b"Underwear" in skin.shape.name and b"Body" not in skin.shape.name:
            gap = wanted & open_below & unbacked(sex, weight) & (points[skin.tris].mean(1)[:, 2] < CUPS) & (close[skin.tris].min(1) > WIDE)
            out += (np.flatnonzero(held & gap.any()) + start).tolist()
            continue
        out += (tucked(points, skin.tris, shown, held & ~sunk[skin.tris].any(1), loose) + start).tolist()
    return out


def throat(middles):
    """Which places are on the neck, inside any collar: that skin always shows."""
    return (middles[:, 2] > 104) & (np.hypot(middles[:, 0], middles[:, 1] + 1.5) < 8)


def seen(cloth, spots, ways):
    """Which of the `spots` on the skin, facing `ways`, can be looked at from any side past the `cloth`, not only from right below."""
    _, few = np.unique((cloth / .6).astype(int), axis=0, return_index=True)
    cloth, out = cloth[few], np.zeros(len(spots), bool)
    across, up = np.meshgrid(np.radians(np.arange(15, 360, 30)), np.radians((-37.5, -12.5, 12.5, 37.5)), indexing="ij")
    looks = np.stack([np.cos(up) * np.cos(across), np.cos(up) * np.sin(across), np.sin(up)], -1)
    for k, near in enumerate(cKDTree(cloth).query_ball_point(spots, 30.0)):
        off = cloth[near] - spots[k]
        band = np.degrees(np.arctan2(off[:, 2], np.hypot(off[:, 0], off[:, 1]))) // 25 + 2
        turn, shut = np.degrees(np.arctan2(off[:, 1], off[:, 0])) % 360 // 30, np.zeros(across.shape, bool)
        flat = (band >= 0) & (band < 4)
        shut[turn[flat].astype(int) % 12, band[flat].astype(int)] = True
        out[k] = (~shut & (looks @ ways[k] > .25)).any()
    return out


def limb_ends(points, tris):
    """Which triangles are at a wrist or an ankle, where another mesh of the body begins."""
    _, same = np.unique(points.round(2), axis=0, return_inverse=True)
    corners = np.sort(same.ravel()[np.concatenate([tris[:, (0, 1)], tris[:, (1, 2)], tris[:, (2, 0)]])], axis=1)
    edges, count = np.unique(corners, axis=0, return_counts=True)
    open_at = np.isin(same.ravel(), edges[count == 1]) & ((points[:, 2] < 18) | (np.abs(points[:, 0]) > 22))
    return cKDTree(points[open_at]).query(points[tris].mean(1))[0] < SEAM if open_at.any() else np.zeros(len(tris), bool)


def broad(points, tris, wanted):
    """Those of the triangles marked `wanted` in or beside a place where nearly all are: strands of them are gaps in a fit."""
    middles = points[tris].mean(1)
    near = cKDTree(middles).query_ball_point(middles, ABOUT)
    core = wanted & np.array([wanted[at].mean() > OPEN for at in near])
    return wanted & np.array([core[at].any() for at in near])


def tucked(points, tris, shown, held, loose):
    """The triangles `shown` with those of `held` near them, for the skin to go on under the cloth's edge, farther where it is `loose`."""
    if not len(shown):
        return shown
    middles = points[tris].mean(1)
    return np.union1d(shown, np.flatnonzero(held & (cKDTree(middles[shown]).query(middles)[0] < np.where(loose, INWARD, TUCK))))


def openings(points, tris, wanted):
    """Those of the triangles `wanted` that lie together in a real opening: a spot of skin inside the cloth is a fold's doing."""
    _, same = np.unique(points.round(2), axis=0, return_inverse=True)
    corners = same.ravel()[tris[wanted]]
    links = coo_matrix((np.ones(2 * len(corners)), (np.repeat(corners[:, 0], 2), corners[:, 1:].ravel())), (same.max() + 1,) * 2)
    piece = connected_components(links, directed=False)[1][corners[:, 0]] if len(wanted) else np.zeros(0, int)
    return wanted[np.bincount(piece, minlength=1)[piece] >= OPENING]


def outward(points, tris):
    """The unit normal of every point of a mesh, the same for points at one place."""
    _, same = np.unique(points.round(2), axis=0, return_inverse=True)
    normals, corners = np.zeros((same.max() + 1, 3)), points[tris]
    for k in range(3):
        np.add.at(normals, same.ravel()[tris[:, k]], np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]))
    return (normals / np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-9))[same.ravel()]


def samples(points, tris):
    """Places all over a mesh, close enough to each other to cover it."""
    corners = points[tris]
    longest = np.linalg.norm(corners - np.roll(corners, 1, 1), axis=2).max(1)
    out = [points]
    for count in (2, 5, 10):
        a, b = np.meshgrid(np.arange(count + 1), np.arange(count + 1))
        inside = (a + b) <= count
        share = np.column_stack([a[inside], b[inside], count - a[inside] - b[inside]]) / count
        out.append(np.einsum("pk,tkd->tpd", share, corners[longest > .35 * count]).reshape(-1, 3))
    return np.concatenate(out)


def worn_down(image):
    """A garment's colors as old as Skyrim's own clothes: darker, deeper in the folds, and less bright in the dye."""
    color = np.asarray(image, np.float32) / 255
    gray = color @ np.array((.30, .59, .11), np.float32)
    kept = gray[..., None] + (color - gray[..., None]) * DYE
    return Image.fromarray((255 * DARK * np.clip(kept, 0, 1) ** DEEP).astype(np.uint8))


def mirrored(gloss):
    """How much metal of a `gloss` mirrors, 0 to 255: leather and cloth do not."""
    return max(0, min(255, 2 * (gloss - 125)))


def told(shares, _points):
    """The bones' `shares` of a mesh whose points are known already."""
    return shares


def sculpt_name(name, sex):
    """The name of the bake and the textures of a garment for a `sex`: a woman's own sculpt has its own."""
    return f"{name}_f" if sex == "f" and WARDROBE[name].twice else name


def sculpt_of(name, sex):
    """The corner rows of the last bake of a garment for a `sex`, in units, its waistband where it belongs."""
    garment = WARDROBE[name]
    corners = np.load(WORK / sculpt_name(name, sex) / "mesh.npz")["corners"].copy()
    corners[:, :3] /= garment.statue.size
    rise = garment.cut_for(sex).strokes[0].keywords.get("rise", 0.0)
    corners[:, :3] = risen(corners[:, :3], rise)
    return corners


def textures_of(name, sex):
    """{path: bytes} of the textures of a garment for a `sex`."""
    look = sculpt_name(name, sex)
    files = {rel: raw for rel, raw in baked_textures(TEXTURES, look, WORK / look, worn_down).items() if not rel.stem.endswith("_m")}
    if WARDROBE[name].shine:
        files[TEXTURES / f"{look}_m.dds"] = encode_dds(Image.open(WORK / look / "gloss.png").convert("L").resize((512, 512)).point(mirrored))
    return files


def shaded(name, sex, loose):
    """The shader of a garment for a `sex`, `loose` for the one on the ground."""
    garment = WARDROBE[name]
    return lighting(TEXTURES, sculpt_name(name, sex), loose, glossiness=garment.statue.glossiness, specular=garment.statue.specular,
                    cubemap=STEEL if garment.shine else None, reflection=.9)


def worn_files(name, sex):
    """({path: bytes}, bare skin) of a garment worn by one `sex`, from its own sculpt.

    The game blends the two ends of the weight slider point by point: both have the same points, triangles and shares.
    """
    garment, files, bare = WARDROBE[name], {}, set()
    female, weights = PEOPLE[sex]
    cut_for = female if garment.twice else garment.female
    cut_on(cut_for)
    payload = corner_payload(sculpt_of(name, sex))
    points, tris = np.asarray(payload["verts"], float), np.asarray(payload["tris"])
    lying = {weight: fitted(points[:, :3], cut_for, female, weight, garment.legs, layer_of(garment), garment.slot == 35) for weight in weights}
    shares = {HEAD_BONE: np.ones(len(points))} if garment.rigid else skin_shares(lying[0], female)
    for weight in weights:
        worn = np.column_stack([lying[weight], points[:, 3:]])
        shape = build_shape(name, {"verts": worn.tolist(), "tris": payload["tris"]}, shaded(name, sex, False))
        files[MESHES / f"{name}_{sex}_{weight}.nif"] = worn_nif([(shape, partial(told, shares))], garment.slot, female is True)
        bare.update(bare_skin(samples(worn[:, :3], tris), sex, garment.hides, weight, garment.slot != 49 or not garment.legs), skin_between(sex, garment.hides, *garment.bare))
    print(f"{name} {sex}: {len(tris):,} triangles, {len(points):,} vertices, bare skin {len(bare)}", flush=True)
    return files, sorted(bare)


def garment_files(name):
    """({path: bytes}, {sex: bare skin}) of one garment from its last bakes."""
    garment, files, bare = WARDROBE[name], {}, {}
    for sex in garment.people:
        worn, bare[sex] = worn_files(name, sex)
        files.update(worn | textures_of(name, sex))
    if garment.people != "c":
        home = "f" if garment.female else "m"
        payload = corner_payload(folded(sculpt_of(name, home), garment.slot, garment.stiff))
        files[MESHES / f"{name}_gnd.nif"] = loose_nif(build_shape(name, payload, shaded(name, home, True)))
    return files, bare


def bake_garment(name, blender, missing=False):
    """Sculpt and bake a garment, once for each body it is cut on, or only those `missing`."""
    garment = WARDROBE[name]
    for look, sex in {sculpt_name(name, sex): sex for sex in garment.people}.items():
        statue = garment.cut_for(sex)
        if missing and (WORK / look / "mesh.npz").is_file():
            continue
        bake_form(look, Drawn(statue), np.array(garment.room, float) * statue.size, blender)


def main():
    """Sculpt the garments asked for and write their meshes, textures and the list of bare skin."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", nargs="*", choices=list(WARDROBE), default=list(WARDROBE), help="Only these garments")
    parser.add_argument("--assemble", action="store_true", help="Put them together from their last bakes")
    parser.add_argument("--missing", action="store_true", help="Bake only the sculpts there are none of yet")
    parser.add_argument("--blender", default=BLENDER, type=Path, help="Blender executable")
    parser.add_argument("--output", default=OUTPUT, type=Path, help="Loose mod directory")
    args = parser.parse_args()
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    listed = args.output / BARE
    for name in args.only:
        if not args.assemble:
            bake_garment(name, args.blender, args.missing)
        files, bare = garment_files(name)
        for rel, raw in files.items():
            target = args.output / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
        skins = json.loads(output_files.read_bytes(listed)) if output_files.exists(listed) else {}
        listed.write_text(json.dumps(dict(sorted((skins | {name: bare}).items()))), "utf-8")


if __name__ == "__main__":
    main()
