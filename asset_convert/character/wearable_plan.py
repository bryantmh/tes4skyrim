"""Which wearable NIF variants the converted plugin actually references.

A converted wearable can exist on disk in three forms:

    armor/iron/m/cuirass.nif      the plain converted mesh
    armor/iron/m/cuirass_0.nif    weight-0 variant
    armor/iron/m/cuirass_1.nif    weight-1 variant (body-morphed)

but the plugin never references all three for the same mesh, so writing all
three always wastes space:

  * ARMA sets the weight slider ONLY for the gear `uses_weight_slider` names
    (body, hands, feet; FO3/FNV body, hands, Pip-Boy), as `_build_arma` does.  With the slider on it
    references <name>_1.nif and the engine derives its partner _0 — the plain
    <name>.nif is dead.  With the slider off it references the plain
    <name>.nif — both _0 and _1 are dead.
  * ARMO's ground (dropped-item) model is the WorldModel when there is one and
    otherwise falls back to the biped path, which keeps the plain <name>.nif
    alive for the ~76 shields and odds and ends that ship no _gnd mesh.

This module derives that same set of decisions straight from the export, so the
converter writes exactly the files the plugin asks for.  The rules here MUST
track equipment.convert_ARMO / _build_arma — if the slider condition or the
ground-model fallback changes there, change it here too.
"""

import os
from collections import Counter
from functools import reduce
from operator import and_, or_
from pathlib import Path

from asset_convert.character.morrowind_coverage import (SkinFill, covered_partitions, head_slots,
                                                        hidden_skin, part_slots, sided_slot)
from asset_convert.character.skyrim_overrides import SBP_35_AMULET, SBP_36_RING
from asset_convert.character.wearable_plan_falloutnv import (biped_bit_body_parts, cap_bodies, uses_weight_slider,
                                                             with_childrens)
from asset_convert.character.worn_flags import worn_flags
from tes5_import.record_types.world_falloutnv import is_fallout_export_dir
from asset_convert.havok.gun_vocabulary_falloutnv import ANIM_TYPE_CLASS, HAND_TO_HAND_TYPE, HOLSTER_NODE


def _worn_models(rec: dict) -> list:
    """The normalized worn model paths a wearable record names."""
    return [norm_model_path(model) for key in ('Male.BipedModel.MODL', 'Female.BipedModel.MODL')
            if (model := rec.get(key, '').strip())]


def _wearables(export_dir):
    """Every ARMO and CLOT record of the export, and every FO3/FNV ARMA (a listed addon's models).

    See: docs/commentary/tes4_export_falloutnv.md#biped-addons
    """
    for name in ('ARMO.txt', 'CLOT.txt', 'ARMA.txt'):
        yield from iter_records(Path(export_dir) / name)


def build_skin_fill(export_dir) -> dict:
    """Morrowind worn mesh path -> its SkinFill (partitions its ARMA hides, parts it covers).

    The hidden partitions are every section of the skin files the ARMA hides:
    the ARMO's own body slots (a one-sided piece's own slot) plus the
    partitions its parts overlap, as `equipment._arma_bod2` writes them.
    See: docs/commentary/asset_convert_armor.md#morrowind-skin-fill
    """
    out = {}
    for rec in _wearables(export_dir):
        slots = part_slots(rec)
        if not slots:
            continue
        sided = sided_slot(rec)
        flags = worn_flags(rec)
        own = {sided} if sided else set(body_parts_for_flags(flags)) | head_slots(flags)
        hidden = hidden_skin(covered_partitions(slots) | frozenset(own))
        for model in _worn_models(rec) if hidden else ():
            out[model] = SkinFill(hidden, frozenset(slots))
    return out


def build_sided_slots(export_dir) -> dict:
    """Morrowind worn mesh path -> the Skyrim slot of the one-sided piece wearing it.

    See: docs/commentary/asset_convert_armor.md#body-slot-layout
    """
    out = {}
    for rec in _wearables(export_dir):
        slot = sided_slot(rec)
        for model in _worn_models(rec) if slot else ():
            out[model] = slot
    return out

# Variant flags
BASE = 1        # <name>.nif
W0 = 2          # <name>_0.nif
W1 = 4          # <name>_1.nif
WORN = 8        # named as an ARMA worn (biped) model by some ARMO/CLOT record
FEMALE = 16
MALE = 32
#: Named as an AMMO model: hangs on the QUIVER node when its NIF carries no Prn.
QUIVER = 64
#: Worn by children alone: fitted flat, its own skin kept.
CHILD = 128

#: Morrowind WPDT type -> Prn (Oblivion's vocabulary). See: docs/commentary/asset_convert_armor.md#morrowind-weapons
MORROWIND_WEAPON_PRN = {0: 'WeaponDagger', 1: 'WeaponSword', 2: 'BackWeapon',
                        3: 'WeaponMace', 4: 'BackWeapon', 5: 'BackWeapon',
                        6: 'BackWeapon', 7: 'WeaponAxe', 8: 'BackWeapon',
                        9: 'BackWeapon', 10: 'BackWeapon', 11: 'Weapon'}
#: The Prn of a thrown weapon: held on the hand's weapon bone in Morrowind's own frame.
HELD_PRN = MORROWIND_WEAPON_PRN[11]
#: The bone every FO3/FNV weapon model hangs on; a model that authors no Prn takes it.
FALLOUT_WEAPON_PRN = HELD_PRN
#: The WPDT type of a thrown weapon, whose Prn never displaces another weapon's on a shared model.
_THROWN_KIND = '11'

#: Skyrim slots of worn gear; helmets ride the hair slot.
_SBP_131_HAIR = 131
_SBP_32_BODY = 32
_SBP_49_LOWER_BODY = 49
_SBP_33_HANDS = 33
_SBP_37_FEET = 37

#: BMDT bit (head, hair, upper, lower, hand, foot, right ring, left ring, amulet: xEdit wbBipedFlags) -> slot, in rank.
_BIPED_BIT_BODY_PART = [(0, _SBP_131_HAIR), (1, _SBP_131_HAIR), (2, _SBP_32_BODY), (3, _SBP_49_LOWER_BODY),
                        (4, _SBP_33_HANDS), (5, _SBP_37_FEET), (6, SBP_36_RING), (7, SBP_36_RING), (8, SBP_35_AMULET)]


def body_part_for_flags(biped_flags: int):
    """Skyrim body part implied by a record's BMDT biped flags, or None.

    Head/Hair win when set: a helmet that also claims UpperBody is still
    headgear.  None means the flags say nothing useful and the caller should
    fall back to inspecting the mesh.
    """
    for bit, bp in biped_bit_body_parts(_BIPED_BIT_BODY_PART):
        if biped_flags & (1 << bit):
            return bp
    return None


def norm_model_path(path: str) -> str:
    """Normalize an export model path to a lowercase mesh-relative key.

    The export escapes backslashes, so a model path arrives as
    'armor\\\\fur\\\\m\\\\gauntlets.nif' — collapse the doubling, or every key
    ends up with '//' separators and never matches a real relative path.
    """
    p = path.strip().lower().replace('\\\\', '\\').replace('\\', '/')
    while '//' in p:
        p = p.replace('//', '/')
    return p.lstrip('/')


def iter_records(txt: Path):
    if not txt.is_file():
        return
    body = txt.read_text(encoding='utf-8', errors='replace')
    for chunk in body.split('---RECORD_BEGIN---')[1:]:
        rec = {}
        for line in chunk.split('---RECORD_END---')[0].splitlines():
            line = line.strip()
            if not line or line.startswith('#') or '=' not in line:
                continue
            k, v = line.split('=', 1)
            rec[k] = v
        if rec:
            yield rec


def _shared_claim(counts: Counter) -> int:
    """The bits every claim holds, else the commonest claim, equally common ones OR-ed."""
    top = max(counts.values())
    return reduce(and_, counts) or reduce(or_, (bits for bits, n in counts.items() if n == top))


def build_biped_flags(export_dir) -> dict:
    """Map mesh-relative NIF path -> the BMDT biped flags of the record wearing it.

    The authored answer to 'what slot is this?', which the converter previously
    guessed from the filename stem.  A mesh several records wear takes the bits
    every one of them claims, else the commonest claim.
    See: docs/commentary/asset_convert_armor.md#worn-jewelry
    """
    export_dir = Path(export_dir)
    claims: dict = {}
    for rec in _wearables(export_dir):
        bf = worn_flags(rec)
        if not bf:
            continue
        for k in _worn_models(rec):
            claims.setdefault(k, Counter())[bf] += 1
    return {k: _shared_claim(counts) for k, counts in claims.items()}


#: Biped-flag sub-map key; norm_model_path never emits it, so it cannot collide with a mesh entry.
BIPED_FLAGS_KEY = '*biped_flags*'

#: Weapon Prn sub-map key; norm_model_path can never emit it either.
WEAPON_PRN_KEY = '*weapon_prn*'

#: Fist-weapon sub-map key: a FO3/FNV hand-to-hand weapon's mesh -> True.
FIST_WEAPON_KEY = '*fist_weapon*'

#: Skin-fill sub-map key: a Morrowind worn mesh -> the body partitions its ARMA hides.
SKIN_FILL_KEY = '*skin_fill*'

#: Sided-slot sub-map key: a Morrowind one-sided piece's worn mesh -> its Skyrim slot.
SIDED_SLOT_KEY = '*sided_slot*'

#: Source-head key: {female: the head mesh the plugin's races author, or None for the shipped fit's own}.
SOURCE_HEAD_KEY = '*source_head*'

#: Sub-maps a base's plan merges into instead of replacing.
_NESTED_KEYS = (BIPED_FLAGS_KEY, WEAPON_PRN_KEY, FIST_WEAPON_KEY, SKIN_FILL_KEY, SIDED_SLOT_KEY)


def biped_flags_for(plan: dict, src_path, meshes_root) -> int:
    """BMDT biped flags for a source NIF, or 0 when no record wears it.

    Accepts the plan dict returned by build_plan (the flag map rides along
    under BIPED_FLAGS_KEY) or a bare flag map.
    """
    if not plan:
        return 0
    flags = plan.get(BIPED_FLAGS_KEY)
    if not isinstance(flags, dict):
        flags = plan
    try:
        rel = os.path.relpath(str(src_path), str(meshes_root))
    except (ValueError, TypeError):
        return 0
    val = flags.get(norm_model_path(rel), 0)
    return val if isinstance(val, int) else 0


def body_parts_for_flags(biped_flags: int) -> list:
    """EVERY Skyrim body part a record's BMDT flags claim.

    body_part_for_flags returns the single most head-ward one; this returns the
    whole set, which is what a mesh holding several shapes needs to be resolved
    against (see skin_retarget._body_part_from_skin_bones).
    """
    out = []
    for bit, bp in biped_bit_body_parts(_BIPED_BIT_BODY_PART):
        if biped_flags & (1 << bit) and bp not in out:
            out.append(bp)
    return out


def build_fist_weapons(export_dir) -> dict:
    """Mesh-relative NIF path -> True when every WEAP using it has the FO3/FNV hand-to-hand anim type.

    See: docs/commentary/asset_convert_falloutnv.md#fist-weapons
    """
    fist = {}
    for rec in iter_records(Path(export_dir) / 'WEAP.txt'):
        model = rec.get('Model.MODL', '').strip()
        if model:
            key = norm_model_path(model)
            is_fist = rec.get('DNAM.FalloutAnimType', '').strip() == str(HAND_TO_HAND_TYPE)
            fist[key] = fist.get(key, True) and is_fist
    return {k: True for k, v in fist.items() if v}


def _fallout_prn(rec: dict) -> str:
    """A FO3/FNV WEAP's Prn: its gun class's holster node, else `Weapon`."""
    kind = rec.get('DNAM.FalloutAnimType', '').strip()
    return HOLSTER_NODE.get(ANIM_TYPE_CLASS.get(int(kind)) if kind.isdigit() else None, FALLOUT_WEAPON_PRN)


def fallout_weapon_prns(export_dir) -> dict:
    """Mesh-relative NIF path -> the Prn of each FO3/FNV WEAP's world and first-person model.

    See: docs/commentary/asset_convert_falloutnv.md#weapon-prn
    """
    export_dir = Path(export_dir)
    weapons = [r for r in iter_records(export_dir / 'WEAP.txt') if 'DNAM.FalloutAnimType' in r]
    if not weapons:
        return {}
    statics = {r.get('FormID'): r.get('Model.MODL', '') for r in iter_records(export_dir / 'STAT.txt')}
    return {norm_model_path(m): _fallout_prn(r) for r in weapons
            for m in (r.get('Model.MODL', ''), statics.get(r.get('WNAM', ''), '')) if m.strip()}


def build_weapon_prns(export_dir) -> dict:
    """Mesh-relative NIF path -> the Prn a Morrowind or FO3/FNV weapon record gives it.

    A 4.0.0.2 weapon carries no Prn; the WPDT type is the authored answer, and
    a staff is the one keyword Oblivion's own refinement keeps. A probe
    (MISC) is held as a dagger. A model a
    thrown weapon shares with another weapon keeps the other's sheath.
    See: docs/commentary/asset_convert_armor.md#morrowind-weapons
    """
    out = fallout_weapon_prns(export_dir)
    for rec in iter_records(Path(export_dir) / 'WEAP.txt'):
        model = rec.get('Model.MODL', '').strip()
        kind = rec.get('MorrowindWeaponType', '').strip()
        if not model or not kind.isdigit():
            continue
        prn = MORROWIND_WEAPON_PRN.get(int(kind))
        if prn and 'staff' in os.path.basename(norm_model_path(model)):
            prn = 'WeaponStaff'
        if prn and not (kind == _THROWN_KIND and norm_model_path(model) in out):
            out[norm_model_path(model)] = prn
    for rec in iter_records(Path(export_dir) / 'MISC.txt'):
        if rec.get('MorrowindTool') == 'PROB' and rec.get('Model.MODL', '').strip():
            out.setdefault(norm_model_path(rec['Model.MODL']), MORROWIND_WEAPON_PRN[0])
    return out


def _want_ammo(export_dir: Path, want):
    """Flag every AMMO record's model as a QUIVER attachment."""
    for rec in iter_records(export_dir / 'AMMO.txt'):
        want(rec.get('Model.MODL', ''), QUIVER | BASE)


def _inherit(plan: dict, inherited: dict) -> None:
    """Lay a base's plan under `plan`; the nested maps merge instead of replacing."""
    for k, v in inherited.items():
        if k in _NESTED_KEYS:
            plan.setdefault(k, {}).update(v)
        else:
            plan[k] = v


def merge_sibling(plan: dict, sibling: dict) -> None:
    """Add a plan sharing `plan`'s mesh tree: variant bits OR, nested maps merge."""
    for k, v in sibling.items():
        if k in _NESTED_KEYS:
            plan.setdefault(k, {}).update(v)
        else:
            plan[k] = plan.get(k, 0) | v


def _want_wearable(rec: dict, want, childs: bool = False) -> None:
    """Ask `want` for one wearable record's meshes.

    Worn models get `_0`/`_1` when the slider applies, else the plain mesh, always with WORN and
    the gender, or CHILD for a child's (`childs`); the ground model is the plain mesh, falling back across genders to the worn one
    exactly as `convert_ARMO` picks it.
    """
    male_biped = rec.get('Male.BipedModel.MODL', '').strip()
    female_biped = rec.get('Female.BipedModel.MODL', '').strip()
    male_world = rec.get('Male.WorldModel.MODL', '').strip()
    female_world = rec.get('Female.WorldModel.MODL', '').strip()
    worn_flags = WORN | ((W0 | W1) if uses_weight_slider(rec) else BASE)
    male, female = (CHILD, CHILD) if childs else (MALE, FEMALE)
    want(male_biped, worn_flags | male)
    want(female_biped or male_biped, worn_flags | female)
    want(male_world or male_biped or female_world or female_biped, BASE)
    want(female_world, BASE)


def _want_cap_bodies(export_dir: Path, want) -> None:
    """A FO3/FNV source's playable race bodies, converted as worn so the runtime can borrow their gore caps.

    See: docs/commentary/asset_convert_falloutnv.md#borrowed-gore-caps
    """
    if is_fallout_export_dir(export_dir):
        male, female = cap_bodies(iter_records(export_dir / 'RACE.txt'))
        want(male, WORN | BASE | MALE)
        want(female, WORN | BASE | FEMALE)


def build_plan(export_dir, _seen=None) -> dict:
    """Map mesh-relative NIF path -> bitmask of the variants the plugin uses.

    *export_dir* is the per-plugin export directory (e.g. export/Oblivion.esm).
    Paths absent from the result are referenced by no ARMO/CLOT record.

    The BASE's records count too.  An asset-only mod -- a retexture stack, or
    an ordered merge -- has no ARMO/CLOT of its own, so on its own evidence no
    mesh is ever worn and no weight variants are written.  The armour then
    falls back to the base conversion's `_0`/`_1` pair, which was decided
    without any of the mod's textures, and every improvement to those meshes is
    silently unused.  Worn gear is exactly what benefits most from a specular
    map, so this is not a corner case.

    The base's plan is laid down FIRST and the tree's own records are merged on
    top, so a mod that does ship ARMO/CLOT still wins for the meshes it names.
    """
    export_dir = Path(export_dir)
    plan: dict = {}

    from asset_convert.sources import base_plugins
    # `_seen` closes a base CYCLE.  A chain is user-authored (`--base` at
    # one end, `_HEADER.txt` masters at the other), so nothing stops it
    # looping; comparing against export_dir alone catches only A->A, and
    # A->B->A recursed until the interpreter died.
    _seen = set(_seen or ())
    _seen.add(Path(export_dir).resolve())
    for base in base_plugins.export_dirs(export_dir):
        if Path(base).resolve() in _seen:
            continue
        _inherit(plan, build_plan(base, _seen))

    def want(path: str, flags: int):
        if path:
            key = norm_model_path(path)
            plan[key] = plan.get(key, 0) | flags

    for rec, childs in with_childrens(_wearables(export_dir)):
        _want_wearable(rec, want, childs)

    _want_ammo(export_dir, want)
    _want_cap_bodies(export_dir, want)
    # Carry the authored slot data alongside, so callers that need to know what
    # a mesh IS (not just which variants to write) do not re-parse the export.
    # Merged, not assigned: an inherited base's flags are already in here
    # (see the base_plugins loop above) and this tree's own must win
    # per entry rather than replacing the map wholesale.
    plan.setdefault(BIPED_FLAGS_KEY, {}).update(build_biped_flags(export_dir))
    plan.setdefault(WEAPON_PRN_KEY, {}).update(build_weapon_prns(export_dir))
    plan.setdefault(FIST_WEAPON_KEY, {}).update(build_fist_weapons(export_dir))
    plan.setdefault(SKIN_FILL_KEY, {}).update(build_skin_fill(export_dir))
    plan.setdefault(SIDED_SLOT_KEY, {}).update(build_sided_slots(export_dir))
    return plan


def variants_for(plan: dict, src_path, meshes_root) -> int:
    """Variant bitmask for a source NIF, or BASE if the plugin never names it.

    Meshes no ARMO/CLOT references (loose test assets, unused BSA content) keep
    their plain conversion and gain no weight variants.
    """
    try:
        rel = os.path.relpath(str(src_path), str(meshes_root))
    except ValueError:
        return BASE
    return plan.get(norm_model_path(rel), BASE)


_LATCH = [0, None, None, None, {}, False]


def latch_variants(plan: dict, src_path, meshes_root):
    """Latch the plugin's variants, weapon Prn, skin fill, sided slot and source heads for the NIF to convert."""
    _LATCH[0] = variants_for(plan, src_path, meshes_root) if plan else 0
    _LATCH[1] = weapon_prn_for(plan, src_path, meshes_root) if plan else None
    _LATCH[2] = _sub_map_entry(plan, SKIN_FILL_KEY, src_path, meshes_root, None)
    _LATCH[3] = _sub_map_entry(plan, SIDED_SLOT_KEY, src_path, meshes_root, None)
    _LATCH[4] = (plan or {}).get(SOURCE_HEAD_KEY, {})
    _LATCH[5] = _sub_map_entry(plan, FIST_WEAPON_KEY, src_path, meshes_root, False)


def _sub_map_entry(plan, key: str, src_path, meshes_root, default):
    """`src_path`'s entry in the plan's `key` sub-map, or `default`."""
    try:
        rel = os.path.relpath(str(src_path), str(meshes_root))
    except (ValueError, TypeError):
        return default
    return (plan or {}).get(key, {}).get(norm_model_path(rel), default)


def mesh_skin_fill() -> SkinFill:
    """Body partitions to fill with skin in the NIF being converted."""
    return _LATCH[2]


def mesh_source_head(female: bool):
    """The head mesh the gear being converted was authored on, or None for the shipped fit's own head."""
    return _LATCH[4].get(female)


def mesh_sided_slot():
    """The Skyrim slot of the one-sided Morrowind piece being converted, or None."""
    return _LATCH[3]


def weapon_prn_for(plan: dict, src_path, meshes_root):
    """The Prn a weapon record gives this NIF, or None."""
    try:
        rel = os.path.relpath(str(src_path), str(meshes_root))
    except ValueError:
        return None
    return plan.get(WEAPON_PRN_KEY, {}).get(norm_model_path(rel))


def mesh_weapon_prn():
    """The Prn the plugin's WEAP record gives the NIF being converted, or None."""
    return _LATCH[1]


def mesh_is_fist_weapon() -> bool:
    """True if the NIF being converted is a FO3/FNV hand-to-hand weapon's model."""
    return bool(_LATCH[5])


def mesh_is_female(src_path) -> bool:
    """Fitted to the female body: a Female.BipedModel, else Oblivion's f/ folder."""
    v = _LATCH[0]
    female = bool(v & FEMALE) and not v & MALE
    return female or '/f/' in str(src_path).replace(chr(92), '/').lower()


def mesh_is_childs() -> bool:
    """True if only children wear the NIF being converted."""
    return bool(_LATCH[0] & CHILD) and not _LATCH[0] & (MALE | FEMALE)


def mesh_is_ammo() -> bool:
    """True if some AMMO record names the NIF being converted as its model.
    See: docs/commentary/asset_convert_falloutnv.md#ammo-prn
    """
    return bool(_LATCH[0] & QUIVER)


def is_worn(plan: dict, src_path, meshes_root) -> bool:
    """True if some ARMO/CLOT record wears this NIF on the body.

    The converter used to answer this by looking for 'armor' or 'clothes' in the
    source path.  That holds for vanilla Oblivion, which files every wearable
    under meshes\\armor or meshes\\clothes, but it is a guess about a naming
    convention rather than a fact about the plugin — Nehrim ships 88 worn meshes
    under its own folders (eyren/, spinat/, nehrim/, skeletonk/, ...) and every
    one of them was converted as a world object: BSFadeNode root instead of
    NiNode, plain NiSkinInstance instead of BSDismemberSkinInstance, and no
    retarget onto the Skyrim skeleton, so the engine draws nothing where the
    body should be.  The plugin's own biped model references are the authored
    answer, so ask them.
    """
    if not plan:
        return False
    try:
        rel = os.path.relpath(str(src_path), str(meshes_root))
    except (ValueError, TypeError):
        return False
    return bool(plan.get(norm_model_path(rel), 0) & WORN)
