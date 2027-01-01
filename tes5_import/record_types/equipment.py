"""Equipment converters: WEAP, ARMO, CLOT, AMMO, BOOK, ENCH, SPEL, ALCH, INGR, SGST, APPA."""

import struct

from ..base.constants import ENCH_CAST_TYPE_MAP, ENCH_TYPE_MAP, WEAPON_TYPE_MAP, ARMA_BODY_COVERAGE_EXTRA
from ..base.equivalents import (
    ARMA_ADDITIONAL_RACES,
    ARMA_ADDITIONAL_RACES_NONBEAST,
    ARMA_BEAST_RACES,
    CLOTHING_FOOTSTEP_SET,
    DEFAULT_ARROW_PROJECTILE,
    HEAVY_ARMOR_FOOTSTEP_SET,
    LIGHT_ARMOR_FOOTSTEP_SET,
    MGEF_AV_CODE_TO_SKYRIM,
    MGEF_CODE_TO_SKYRIM,
    SHIELD_EQUIP_TYPE,
    SPELL_EQUIP_EITHER_HAND,
    SPELL_TYPE_EQUIP_TYPE,
    TES4_SKILL_TO_TES5_INDEX,
    WEAPON_ANIM_BAMT,
    WEAPON_ANIM_BIDS,
    WEAPON_ANIM_EQUP,
    WEAPON_ANIM_FLAGS,
    WEAPON_ANIM_INAM,
    WEAPON_ANIM_MULT,
    WEAPON_ANIM_NAM8,
    WEAPON_ANIM_NAM9,
    WEAPON_ANIM_VNAM,
    weapon_skill_stagger,
)
from .addiction_falloutnv import chem_hold, is_withdrawal, withdrawal_effects
from .arrow_flight import projectile_model
from .magic_command import level_cap
from .magic_values import slot_magnitude
from .magic_morrowind import mw_duration
from .magic_falloutnv import effect_duration, magnitude_scale
from .self_half import to_caster
from .magic_variants import (DELIVERY_AIMED, DELIVERY_CONTACT, MGEF_CAST_FOR_OWNER,
                             UNCASTABLE_SPELL_TYPES, ability_variant, authored_effect,
                             bound_assoc_is_armor,
                             bound_item_assoc, bound_script_variant, bound_weapon_flags,
                             conjured_weapon, delivery_variant, effect_name, get_mgef_formid,
                             get_seff_variant, menu_object, owner_delivery,
                             slot_delivery, slot_reach, written_once)
from .book_text import fix_book_html, plain_text
from .split_summon import summon_and_strike
from .touch_reach import at_touch_reach
from ..actors.custom_skill_items import FALLOUT_SKILL_AV_BASE, book_custom_skill, note_skill_effect
from ..actors.disease_contact import contact_effect
from ..actors.perks_falloutnv import food_doses, weapon_perk_keywords
from ..base.conditions import convert_ctda_list
from ..base.conditions_falloutnv import hardcore_only
from ..base.conditions_falloutnv import FALLOUT_AV_TO_TES5
from ..actors.vampirism_morrowind import vampire_disease_effects
from .texture_swaps_falloutnv import pack_swaps
from .world_falloutnv import is_fallout_source
from .item_ui_keywords import item_keywords
from .weapon_anim_falloutnv import anim_keywords
from .equipment_falloutnv import (add_thrown_ammo, ammo_flags, arma_coverage_table, armor_rating, biped_addons,
                                  embedded_node_subs, first_addon_write, gun_flags2, gun_speed, weapon_flags)
from asset_convert.character.wearable_plan_falloutnv import uses_weight_slider
from asset_convert.character.worn_flags import worn_flags
from .race_falloutnv import WEARER_RACES
from .equipment_falloutnv import refine_anim_type as refine_fallout_anim_type
from .thrown_morrowind import add_thrown_round, arrow_projectile
from .thrown_morrowind import refine_anim_type as refine_thrown_anim_type
from .projectile_falloutnv import (ammo_projectile, gun_sheathe_sounds,
                                   gun_sound_subs)
from ..base.text_reader import export_formid, skyrim_form
from .common import (
    VENDOR_KYWD,
    common_header_subs,
    _convert_biped_flags,
    form_list,
    mesh_path,
    prefix_path,
    get_float,
    get_formid,
    get_int,
    get_str,
    pack_float_subrecord,
    pack_formid_subrecord,
    pack_keywords,
    pack_obnd,
    pack_record,
    pack_string_subrecord,
    pack_subrecord,
)


from asset_convert.character.first_person import first_person_path
from asset_convert.character.morrowind_coverage import (BODY_PARTITIONS,
                                                        coverage_bits,
                                                        part_slots, sided_slot)
from asset_convert.ui.book_inam import (find_source_mesh, inv_basename,
                                        inv_basename_map, reads_as_book)

#: Biped slot of BOD2 bit 0.
_FIRST_SLOT = 30
#: Vanilla note reading rig (Clutter\Books\Note01\Note02.nif), the INAM of 77 vanilla notes.
HIGH_POLY_NOTE02 = 0x0001541B
#: Vanilla bound-book reading rig (BookSkyrim01.nif).
HIGH_POLY_SKYRIM_BOOK = 0x000E894C


# ---------------------------------------------------------------------------
# Book inventory art
# ---------------------------------------------------------------------------

def _book_inventory_art(writer, model: str) -> int:
    """INAM FormID (never 0: BookMenu null-derefs) for a BOOK with world model `model`.

    A bound book: its generated rig (asset_convert/ui/book_inam.py), one STAT
    per model keyed on the authored model path, named by the asset side's
    collision-aware basename.  A note, parchment or scroll: vanilla
    HighPolyNote02's clean paper.  A model no asset tree ships, or none: the
    vanilla book.  A writer without `book_roots` takes every model to be a
    book.  Cached per writer.
    """
    if writer is None or not model:
        return HIGH_POLY_SKYRIM_BOOK
    cache = getattr(writer, '_book_inam_fids', None)
    if cache is None:
        cache = writer._book_inam_fids = {}
    key = model.lower()
    if key not in cache:
        cache[key] = _resolve_book_inventory_art(writer, model)
    return cache[key]


def _resolve_book_inventory_art(writer, model: str) -> int:
    """Uncached body of _book_inventory_art."""
    roots = getattr(writer, 'book_roots', None)
    if roots is not None:
        src = find_source_mesh(roots, model)
        if src is None:
            return HIGH_POLY_SKYRIM_BOOK
        if not reads_as_book(src):
            return HIGH_POLY_NOTE02
    bmap = getattr(writer, '_book_inam_names', None)
    if bmap is None:
        models = sorted(getattr(writer, 'book_models', None) or [], key=str.lower)
        bmap = writer._book_inam_names = inv_basename_map(models)
    base = bmap.get(model) or inv_basename(model)
    fid = writer.derive_formid('BOOK_INVART', model.lower())
    writer.add_record('STAT', _build_model_stat(
        'InvArt_' + base, prefix_path('clutter\\books\\inv\\' + base + '.nif'), fid))
    return fid


# ---------------------------------------------------------------------------
# Shared record helpers
# ---------------------------------------------------------------------------

def _own_slots(rec: dict) -> int:
    """A wearable's own BOD2 slots: those its export names, a one-sided Morrowind piece's own, else the converted flags.

    See: docs/commentary/asset_convert_armor.md#body-slot-layout
    """
    named = get_str(rec, 'Skyrim.BipedSlots')
    if named:
        return sum(1 << (int(slot) - _FIRST_SLOT) for slot in named.split(','))
    sided = sided_slot(rec)
    if sided:
        return 1 << (sided - _FIRST_SLOT)
    return _convert_biped_flags(worn_flags(rec))


#: BOD2 bit of slot 33, the left hand: the Pip-Boy glove's, so an outfit's own left gauntlet never claims it.
_LEFT_HAND = 1 << 3


def addon_slots(rec: dict) -> int:
    """Every slot the FO3/FNV `BIPL` addons of an ARMO wear."""
    slots = 0
    for _, addon in biped_addons(rec):
        slots |= _own_slots(addon)
    return slots


def unclaimed_addon_slots(rec: dict) -> int:
    """The slots an ARMO's `BIPL` addons wear that the ARMO itself does not claim (FalloutRuntime draws them)."""
    return addon_slots(rec) & ~armo_slots(rec)


#: BOD2 bits of the left and the right forearm.
_FOREARM_BITS = (4, 30)


def armo_slots(rec: dict) -> int:
    """The ARMO's BOD2 slots: its own and its `BIPL` addons', less the left hand, which FalloutRuntime draws.

    See: docs/commentary/tes4_export_falloutnv.md#biped-addons
    """
    return _own_slots(rec) | (addon_slots(rec) & ~_LEFT_HAND)


#: The Ears slot's BOD2 bit, and the test of this run's head gear against the ears.
_EARS, _EAR_COVER = 13, []


def load_ear_cover(cover) -> None:
    """Take the run's `ear_cover.EarCover`."""
    _EAR_COVER[:] = [cover]


def _hides_ears(rec: dict, beast_race) -> bool:
    """Whether the wearable's mesh covers the ears; so taken without a run's test or a mesh.

    One that names its own slots names the Ears among them when it hides them.
    See: docs/commentary/asset_convert_armor.md#ears-slot
    """
    named = get_str(rec, 'Skyrim.BipedSlots')
    if named:
        return str(_EARS + _FIRST_SLOT) in named.split(',')
    model = get_str(rec, 'Male.BipedModel.MODL') or get_str(rec, 'Female.BipedModel.MODL')
    return not _EAR_COVER or not model or _EAR_COVER[0].hides(model, beast_race)


def _arma_bod2(rec: dict, tes5_biped: int, armor_type: int, beast_race=None) -> int:
    """The ARMA's BOD2: the ARMO's slots plus the body regions its mesh covers.

    A Morrowind wearable states its body coverage in its part list; every
    other record takes `ARMA_BODY_COVERAGE_EXTRA`, less forearms for clothing
    and calves for shoes. Head extras apply to both. `Skyrim.CoverSlots` names more slots its mesh has skin or cloth for.
    See: docs/commentary/asset_convert_armor.md#morrowind-skin-fill
    """
    slots = part_slots(rec)
    arma_biped = tes5_biped | coverage_bits(slots)
    is_clothing = (armor_type == 2)
    is_boot = ('boot' in (get_str(rec, 'Male.BipedModel.MODL', '')
                          or get_str(rec, 'Female.BipedModel.MODL', '')).lower())
    for bit, extras in arma_coverage_table(ARMA_BODY_COVERAGE_EXTRA).items():
        if not arma_biped & (1 << bit):
            continue
        for extra_bit in extras:
            if slots and extra_bit + _FIRST_SLOT in BODY_PARTITIONS:
                continue
            if extra_bit == _EARS and not slots and not _hides_ears(rec, beast_race):
                continue
            if is_clothing and extra_bit in _FOREARM_BITS:
                continue
            if extra_bit == 8 and bit == 7 and not is_boot and is_clothing:
                continue
            arma_biped |= (1 << extra_bit)
    return arma_biped | sum(1 << (int(slot) - _FIRST_SLOT) for slot in get_str(rec, 'Skyrim.CoverSlots').split(',') if slot)


def _resolve_mgef(code: str, actor_value: int = -1, script_fid: str = '',
                  effect_type: str = '') -> int:
    """Map one TES4 effect instance to the MGEF FormID it should reference.

    Since the MGEF converter landed, the plugin emits its OWN magic effect for
    every TES4 code, so that is the first and normal answer.  Three lookups,
    most specific first:

    1. A **script-effect variant** — SEFF names its script per effect, and
       Skyrim keeps the script on the MGEF, so each distinct script has its own
       record (see magic.build_seff_variants).
    2. A **per-actor-value variant** — DGAT/FOSK/... are parameterised by the
       effect's own ActorValue, which Skyrim moved into the MGEF.
    3. The plugin's plain MGEF for the code.

    The vanilla-alias tables remain only as a fallback for a plugin whose MGEF
    records were not exported (an override plugin that redefines no effects),
    where there is no record of ours to point at.
    """
    if code == 'SEFF' and script_fid:
        fid = get_seff_variant(script_fid, effect_type)
        if fid:
            return fid

    fid = get_mgef_formid(code, actor_value)
    if fid:
        return fid

    per_av = MGEF_AV_CODE_TO_SKYRIM.get(code)
    if per_av is not None:
        vanilla = per_av.get(actor_value)
        if vanilla:
            return vanilla
    return MGEF_CODE_TO_SKYRIM.get(code, 0)


def _bound_script_for(mgef_fid: int, writer, uncastable: bool) -> int:
    """Scripted stand-in for a bound-item MGEF, or 0 to keep the native path.

    Two independent reasons a bound effect cannot use Skyrim's own archetype 17:

    * **The item is armor.**  Skyrim has no bound armor at all — every one of
      the seven vanilla archetype-17 effects names a WEAP, none an ARMO — so a
      converted bound cuirass/greaves/helmet is inert under the native path
      regardless of how it is delivered.  Oblivion's whole BA**/Mythic Dawn
      family lands here.
    * **The spell never casts.**  An Ability or Lesser Power is applied
      passively, and BoundItemEffect only fires on a cast, so even a bound
      WEAPON dies when delivered that way.

    A bound weapon on a normal castable spell keeps the engine's own
    implementation, which is better than any script.

    The item the script conjures is the source MGEF's own Assoc. Item, already
    resolved to an output WEAP/ARMO by the MGEF pass — reusing it means the
    script and the native archetype always agree on what gets equipped.
    """
    assoc = bound_item_assoc(mgef_fid)
    if not assoc:
        return 0
    if not uncastable and not bound_assoc_is_armor(mgef_fid):
        return 0
    return bound_script_variant(mgef_fid, assoc, writer, _held_weapon(assoc, writer))


def _held_weapon(weapon_fid: int, writer) -> int:
    """The weapon an ability holds out in place of `weapon_fid`: a copy without the Bound Weapon flag when a cast
    conjures that one too, since the engine deletes a flagged weapon no cast holds; else itself.

    See: docs/commentary/tes5_import_magic.md#held-weapon
    """
    rec = conjured_weapon(weapon_fid)
    if not rec or writer is None:
        return weapon_fid
    return written_once('HELD_WEAPON', weapon_fid, writer, lambda fid: writer.add_record('WEAP', convert_WEAP(
        {**rec, 'FormID': export_formid(fid), 'EditorID': f"{get_str(rec, 'EditorID')}Held"}, writer)))


# TES4 ENCH records by raw FormID (uppercase hex), for the enchanted-book →
# scroll conversion: Skyrim's SCRL carries its effects DIRECTLY, so a book
# whose ENAM names an enchantment needs that enchantment's effect list copied
# onto it.  Registered by import_main before the record pass; includes the
# masters' enchantments, since a dependent plugin's scrolls usually name one.
_ENCH_BY_FID: dict = {}


def set_ench_index(ench_records) -> None:
    """Index TES4 ENCH records by raw FormID for enchanted-book conversion."""
    _ENCH_BY_FID.clear()
    for rec in ench_records:
        fid = (rec.get('FormID') or '').upper()
        if fid:
            _ENCH_BY_FID[fid] = rec


# Harmless zero-magnitude filler effects used when a record would otherwise
# have no (or too few) effects. A null EFID hard-crashes the inventory menu,
# so we must always reference a real MGEF.
_FILLER_EFFECTS = (0x0003EB15, 0x0003EB17, 0x0003EB16, 0x0003EAF3)  # AlchRestore{Health,Magicka,Stamina}, AlchFortifyHealth


#: Effect owner rule for potions, poisons and ingredients: Fire and Forget on Self, 803 of 803 vanilla slots.
OWNER_CONSUMED = (1, 0)
#: TES5 spell type -> (casting type, delivery): abilities Constant on Self, diseases Constant on Contact.
SPELL_TYPE_CAST = {4: (0, 0), 1: (0, DELIVERY_CONTACT)}
#: TES4 ENCH type -> the delivery its effects are fixed to: a weapon strikes (Contact), apparel is worn (Self).
ENCH_FIXED_DELIVERY = {2: DELIVERY_CONTACT, 3: 0}
#: The spell type both games number 1.
SPELL_TYPE_DISEASE = 1
#: The spell type both games number 4.
SPELL_TYPE_ABILITY = 4
#: Power and Lesser Power: Voice-slotted for the player, cast from a hand by an actor's AI.
HAND_CAST_POWER_TYPES = frozenset({2, 3})
#: The type an actor's copy is cast as: the AI never casts a Lesser Power, so it becomes a Spell.
AI_CAST_TYPE = {3: 0}
#: TES4 SPIT flag Manual Spell Cost: the cost field is used as is.
TES4_MANUAL_COST = 0x01
#: TES5 SPIT charge time of a one-shot hand spell, as vanilla's; at 0 the magic menu calls its cost "per sec".
HAND_CHARGE_TIME = 0.5
#: The least area a strike may have, in feet: Skyrim misses even the one struck under 6.
STRIKE_AREA = 8
#: TES4 ENCH types that pay per use from a charge pool: a staff, a weapon.
_CHARGED_ENCHANTMENTS = frozenset({1, 2})
#: A subrecord's type and size precede its data: 6 bytes.
_SUBRECORD_HEADER = 6
#: (TES4 SPIT flag, TES5 SPIT flag) pairs with one meaning in both games (xEdit SPIT definitions).
SPELL_FLAG_MAP = ((0x01, 0x000001), (0x04, 0x020000), (0x10, 0x080000),
                  (0x20, 0x100000), (0x40, 0x200000))


#: TES5 BOOK DATA flag Teaches Skill.
BOOK_TEACHES_SKILL = 0x01


def _book_teaches(rec: dict) -> int:
    """The Skyrim actor value a BOOK teaches, -1 for none (a custom skill's book teaches through the runtime).

    See: docs/commentary/tes_runtime_custom_skills.md#books-and-effects
    """
    teaches = get_int(rec, 'DATA.Teaches', -1)
    if teaches < 0 or book_custom_skill(rec):
        return -1
    if is_fallout_source():
        return FALLOUT_AV_TO_TES5.get(FALLOUT_SKILL_AV_BASE + teaches, -1)
    return TES4_SKILL_TO_TES5_INDEX.get(teaches, -1)


def slot_mgef(rec: dict, i: int, code: str, writer, spell_type: int,
               owner: tuple) -> int:
    """The MGEF effect slot ``i`` references, 0 when its code has none.

    ``owner`` is (the casting type the owner's effects carry, its fixed
    delivery or None for each effect's own TES4 range); the effect is
    re-pointed at a clone carrying that pair.  ``spell_type`` is the owning
    TES5 spell type, -1 for any other owner.  An Oblivion Ability's effect
    drops the hit visuals Oblivion never drew (magic_variants.ability_variant).
    """
    effect_av = get_int(rec, f'Effect[{i}].ActorValue', -1)
    base_fid = _resolve_mgef(code, effect_av, get_str(rec, f'ScriptEffect[{i}].FormID'),
                             get_str(rec, f'Effect[{i}].Type'))
    if not base_fid:
        return 0
    mgef_fid = _bound_script_for(base_fid, writer,
                                 spell_type in UNCASTABLE_SPELL_TYPES) or base_fid
    delivery = owner[1]
    if delivery is None:
        delivery = slot_delivery(rec, i)
    mgef_fid = delivery_variant(mgef_fid, owner[0], delivery, writer,
                                area=slot_area(rec, i, delivery) > 0,
                                reach=slot_reach(rec, i) if delivery == DELIVERY_AIMED else 0)
    note_skill_effect(mgef_fid, base_fid, effect_av)
    if (spell_type != SPELL_TYPE_ABILITY or is_fallout_source()
            or get_str(rec, f'Effect[{i}].MorrowindIndex')):
        return mgef_fid
    return ability_variant(mgef_fid, code, get_int(rec, f'Effect[{i}].Magnitude'), writer)


def slot_area(rec: dict, i: int, fixed_delivery) -> int:
    """Effect slot ``i``'s area: 0 on the caster, and wide enough on a strike to hold the one struck.

    See: docs/commentary/tes5_import_magic.md#self-area
    See: docs/commentary/tes5_import_magic.md#strike-area
    """
    delivery = slot_delivery(rec, i) if fixed_delivery is None else fixed_delivery
    area = get_int(rec, f'Effect[{i}].Area') if delivery else 0
    if delivery != DELIVERY_CONTACT or area == 0:
        return area
    return max(area, STRIKE_AREA) if area > 1 else 0


def _pack_effects(rec: dict, count_key: str = 'EffectCount', pad_to: int = 0,
                  delivery: int = 0, writer=None, spell_type: int = -1,
                  owner: tuple = OWNER_CONSUMED, self_only: bool = False,
                  disease: str = '') -> bytes:
    """EFID/EFIT/CTDAs for every effect on a record that has a TES5 MGEF.

    A null EFID crashes the menu, so an empty list (or one short of
    ``pad_to``) takes zero-magnitude fillers.  Every slot is fitted to
    ``owner`` and ``spell_type`` (see slot_mgef); a filler takes
    ``delivery`` when the owner fixes none, no hit visuals on an
    Ability.  ``self_only`` keeps only Self-range effects.  The effects of
    the disease named ``disease`` carry its contraction (contact_effect).
    See: docs/commentary/tes5_import_magic.md#aimed-ench-null-projectile
    """
    if not self_only:
        rec = to_caster(rec, owner, writer, lambda half, edid: _spell_subrecords(half, edid, writer))
    effects = []
    for i in range(get_int(rec, count_key)):
        if pad_to and len(effects) >= pad_to:
            break
        if (self_only and get_str(rec, f'Effect[{i}].Type') not in ('', 'Self')) or hardcore_only(rec, f'Effect[{i}].'):
            continue
        code = get_str(rec, f'Effect[{i}].EFID')
        mgef_fid = skyrim_form(code) or authored_effect(rec, i, writer, owner[0]) or (slot_mgef(rec, i, code, writer, spell_type, owner) if code else 0)
        if mgef_fid and disease:
            mgef_fid = contact_effect(mgef_fid, disease, len(effects),
                                      effects[0][0] if effects else 0, writer)
        for share, holder in food_doses(rec, code) if mgef_fid else ():
            effects.append((mgef_fid, slot_magnitude(rec, i) * magnitude_scale(code) * share,
                            slot_area(rec, i, owner[1]),
                            effect_duration(code, mw_duration(rec, i, owner[0]), owner[0]),
                            b''.join(pack_subrecord('CTDA', ctda)
                                     for ctda in [*holder, *convert_ctda_list(rec, prefix=f'Effect[{i}].')])
                            + level_cap(rec, i)))

    used = {fid for fid, *_ in effects}
    fillers = iter(fid for fid in _FILLER_EFFECTS if fid not in used)
    filler_delivery = delivery if owner[1] is None else owner[1]
    while len(effects) < max(pad_to, 1):
        filler = delivery_variant(next(fillers, _FILLER_EFFECTS[0]), owner[0],
                                  filler_delivery, writer)
        if spell_type == SPELL_TYPE_ABILITY:
            filler = ability_variant(filler, '', 0, writer)
        effects.append((filler, 0.0, 0, 0, b''))

    subs = b''
    for mgef_fid, mag, area, dur, conditions in effects:
        subs += pack_formid_subrecord('EFID', mgef_fid)
        subs += pack_subrecord('EFIT', struct.pack('<fII', mag, area, dur))
        subs += conditions
    return subs



def _build_model_stat(edid: str, model_path: str, stat_fid: int) -> bytes:
    """Build a minimal STAT record wrapping a mesh (WEAP WNAM / BOOK INAM target).

    TES5 STAT order: EDID OBND MODL DNAM
    """
    subs = b''
    subs += pack_string_subrecord('EDID', edid)
    subs += pack_obnd()
    subs += pack_string_subrecord('MODL', model_path)
    # DNAM: MaxAngle(float) + Directional Material(FormID, null)
    subs += pack_subrecord('DNAM', struct.pack('<fI', 0.0, 0))
    return pack_record('STAT', stat_fid, 0, subs)


def _build_weapon_1stperson_stat(edid: str, model_path: str, stat_fid: int) -> bytes:
    """Build a STAT record for a weapon's 1st-person model (WNAM target).

    We reuse the world model path since Oblivion has no separate 1st-person meshes.
    """
    return _build_model_stat('1stPerson_' + edid, model_path, stat_fid)


# ---------------------------------------------------------------------------
# Weapon converters
# ---------------------------------------------------------------------------

def weapon_anim_type(rec: dict) -> int:
    """The TES5 AnimationType this weapon should carry, which is also the race VNAM bit that lets an actor use it.

    Skyrim's behaviour graph drives equip/draw from the animation type, and it
    must agree with the NIF's Prn node or the weapon is invisible when drawn:
    Mace looks at WeaponMace, WarAxe at WeaponAxe, Dagger at WeaponDagger. The
    mesh-name tests here mirror _remap_prn() in asset_convert/nif/nif_converter.py.

    See: docs/commentary/tes4_export_falloutnv.md#weapons-guns-become-crossbows
    """
    if 'Skyrim.AnimType' in rec:
        return get_int(rec, 'Skyrim.AnimType')
    tes4_type = get_int(rec, 'DATA.Type')
    anim_type = WEAPON_TYPE_MAP.get(tes4_type, 1)
    path = get_str(rec, 'Model.MODL').lower().replace('\\', '/')
    if tes4_type == 2 and anim_type == 4:
        if 'waraxe' in path or '/axe' in path or '_axe' in path:
            anim_type = 3
    elif tes4_type == 0 and anim_type == 1:
        if 'dagger' in path.rsplit('/', 1)[-1]:
            anim_type = 2
    return refine_thrown_anim_type(rec, refine_fallout_anim_type(rec, anim_type))


def _weapon_model_and_sounds(rec: dict, writer, anim_type: int,
                             model: str) -> bytes:
    """WNAM and the sound links, in TES5 order, before DATA.

    WNAM is the record's own 1st-person STAT (FO3/FNV) or a companion STAT
    holding the world model (Oblivion has no 1st-person weapon meshes).
    SNAM..UNAM are a FO3/FNV gun's shoot/dry-fire/idle sounds; NAM9/NAM8
    (draw/sheathe) prefer the record's own, else the per-type vanilla ones.
    See: docs/commentary/tes4_export_falloutnv.md#projectiles
    """
    subs = b''
    wnam_fid = get_formid(rec, 'WNAM')
    if not wnam_fid and model and writer is not None:
        edid = get_str(rec, 'EditorID', '')
        wnam_fid = writer.derive_formid('WEAP_STAT', get_formid(rec, 'FormID'))
        writer.add_record('STAT', _build_weapon_1stperson_stat(
            edid, prefix_path(model), wnam_fid))
    if wnam_fid:
        subs += pack_formid_subrecord('WNAM', wnam_fid)
    draw, sheathe = 0, 0
    if writer is not None:
        subs += gun_sound_subs(rec)
        draw, sheathe = gun_sheathe_sounds(rec)
    subs += pack_formid_subrecord(
        'NAM9', draw or WEAPON_ANIM_NAM9.get(anim_type, 0x0003C72E))
    subs += pack_formid_subrecord(
        'NAM8', sheathe or WEAPON_ANIM_NAM8.get(anim_type, 0x0003C72F))
    return subs


def enchantment_charge(rec: dict) -> int:
    """An enchanted weapon's charge pool: its own ANAM, or its enchantment's charge for a Morrowind weapon.

    See: docs/commentary/tes5_import_magic.md#enchantment-charge-eamt
    """
    morrowind = _ENCH_BY_FID.get(get_str(rec, 'ENAM').upper()) if get_str(rec, 'MorrowindWeaponType') else None
    return min(get_int(morrowind, 'ENIT.Charge') if morrowind else get_int(rec, 'ANAM'), 0xFFFF)


def _enchantment_subs(rec: dict) -> bytes:
    """EITM and its EAMT charge pool, or nothing when the weapon is plain.

    TES4 authors the pool as ANAM beside ENAM and TES5 as EAMT beside EITM.
    Without EAMT a converted staff has a zero charge pool and every cast fails.
    See: docs/commentary/tes5_import_magic.md#enchantment-charge-eamt
    """
    enam = get_formid(rec, 'ENAM')
    if not enam:
        return b''
    return (pack_formid_subrecord('EITM', enam)
            + pack_subrecord('EAMT', struct.pack('<H', enchantment_charge(rec))))


def _weapon_dnam(rec: dict, anim_type: int, speed: float, reach: float) -> bytes:
    """The WEAP's 100-byte DNAM: anim type, speeds, reach, flags, projectile count, skill, stagger."""
    dnam = bytearray(100)
    bound, bound2 = bound_weapon_flags(get_formid(rec, 'FormID'))
    struct.pack_into('<B', dnam, 0, anim_type)
    struct.pack_into('<f', dnam, 4, gun_speed(rec, WEAPON_ANIM_MULT.get(anim_type, 1.0)))
    struct.pack_into('<f', dnam, 8, reach if reach > 0.0 else 1.0)
    struct.pack_into('<I', dnam, 12, WEAPON_ANIM_FLAGS.get(anim_type, 0) | weapon_flags(rec) | bound)
    struct.pack_into('<B', dnam, 26, max(1, get_int(rec, 'DNAM.ProjectileCount', 1)))
    struct.pack_into('<I', dnam, 40, get_int(rec, 'Skyrim.WeaponFlags2') | gun_flags2(rec) | bound2)
    struct.pack_into('<f', dnam, 44, speed)
    skill, stagger = weapon_skill_stagger(anim_type)
    struct.pack_into('<i', dnam, 76, skill)
    struct.pack_into('<f', dnam, 96, stagger)
    return bytes(dnam)


def _critical(rec: dict) -> bytes:
    """CRDT (24 bytes, form version 44): a FO3/FNV weapon's criticals, else zeros."""
    return struct.pack('<H2xfB7xI4x', get_int(rec, 'CRDT.Damage'), get_float(rec, 'CRDT.Mult'),
                       get_int(rec, 'CRDT.OnDeath'), get_formid(rec, 'CRDT.Effect'))


def convert_WEAP(rec: dict, writer=None) -> bytes:
    """Convert WEAP; a thrown weapon also adds its hidden round (add_thrown_ammo, add_thrown_round).

    TES5 order: EDID OBND FULL MODL EITM EAMT ETYP BIDS BAMT INAM WNAM SNAM XNAM
    NAM7 TNAM UNAM NAM9 NAM8 DATA DNAM CRDT VNAM. ETYP (the EQUP: which hand),
    BIDS (block bash impact set), BAMT (block material), INAM and VNAM (violence)
    follow the anim type.
    """
    subs = common_header_subs(rec, obnd_sig='WEAP')
    model = get_str(rec, 'Model.MODL')
    if model:
        subs += pack_string_subrecord('MODL', prefix_path(model))
    subs += _enchantment_subs(rec)
    tes4_type = get_int(rec, 'DATA.Type')
    anim_type = weapon_anim_type(rec)
    subs += pack_formid_subrecord('ETYP', WEAPON_ANIM_EQUP.get(anim_type, 0x00013F42))
    subs += pack_formid_subrecord('BIDS', WEAPON_ANIM_BIDS.get(anim_type, 0x000183FF))
    subs += pack_formid_subrecord('BAMT', WEAPON_ANIM_BAMT.get(anim_type, 0x000774C2))
    vendor = get_str(rec, 'Skyrim.VendorKeyword') or ('Staff' if tes4_type == 4 else 'Weapon')
    subs += pack_keywords([VENDOR_KYWD[vendor]] + item_keywords(rec) + weapon_perk_keywords(rec)
                          + anim_keywords(rec))
    subs += embedded_node_subs(rec)
    subs += pack_formid_subrecord(
        'INAM', get_formid(rec, 'INAM')
        or WEAPON_ANIM_INAM.get(anim_type, 0x00013CAC))
    subs += _weapon_model_and_sounds(rec, writer, anim_type, model)
    speed = gun_speed(rec, get_float(rec, 'DATA.Speed', 1.0))
    subs += pack_subrecord('DATA', struct.pack('<IfH', get_int(rec, 'DATA.Value'), get_float(rec, 'DATA.Weight'),
                                               get_int(rec, 'DATA.Damage')))
    subs += pack_subrecord('DNAM', _weapon_dnam(rec, anim_type, speed, get_float(rec, 'DATA.Reach', 1.0)))
    subs += pack_subrecord('CRDT', _critical(rec))
    subs += pack_subrecord('VNAM', struct.pack(
        '<I', get_int(rec, 'Skyrim.SoundLevel', WEAPON_ANIM_VNAM.get(anim_type, 1))))
    add_thrown_ammo(rec, writer)
    add_thrown_round(rec, writer)
    return pack_record('WEAP', get_formid(rec, 'FormID'), get_int(rec, 'RecordFlags'), subs)


def _armo_armor_type(rec: dict, is_clothing: bool) -> int:
    """TES5 ArmorType enum (0=Light, 1=Heavy, 2=Clothing) for an ARMO/CLOT."""
    if is_clothing:
        return 2
    gen_flags = get_int(rec, 'BMDT.GeneralFlags')
    # TES4 bit 7 (0x80) = Heavy Armor (from wbDefinitionsTES4.pas)
    return 1 if gen_flags & 0x80 else 0


def build_armo_bod2(rec: dict, is_clothing: bool) -> bytes:
    """TES5 BOD2 payload (8 bytes) from a TES4 ARMO/CLOT record.

    Shared by convert_ARMO and the override path (override_builder), so an
    authored biped/armor-type change patches the exact bytes conversion writes.
    (The ARMA companion's BOD2 stays the master's — companions are never
    re-minted by an override.)
    """
    return struct.pack('<II', armo_slots(rec), _armo_armor_type(rec, is_clothing))


def convert_ARMO(rec: dict, is_clothing: bool = False, writer=None) -> bytes:
    """Convert ARMO or CLOT → ARMO.

    TES5 order: EDID OBND FULL EITM MOD2 ICON MOD4 ICO2 BOD2
    DEST YNAM ZNAM BMCT ETYP BIDS BAMT RNAM KSIZ KWDA DESC MODL[] DATA DNAM TNAM

    When writer is provided, generates a companion ARMA record and references it.
    An export's `Skyrim.GroundModel` and `Skyrim.Armature` name Skyrim's own mesh and ARMA instead.
    """
    subs = common_header_subs(rec, obnd_sig='ARMO')

    # EITM — Object Effect (enchantment) — NOT ENAM
    enam = get_formid(rec, 'ENAM')
    if enam:
        subs += pack_formid_subrecord('EITM', enam)

    # MOD2 — Male world model (ground/dropped item mesh)
    # TES5 ground models use a separate GND mesh; fall back to biped model
    # A wearable may be authored for ONE gender only — the male fields are then
    # empty and every "the model" lookup below has to fall back to the female
    # one, or the record ends up with no mesh at all.  Nehrim ships 5 such
    # items (IrlandaRobe, the Silverlight set); they equipped and drew nothing.
    male_model = get_str(rec, 'Male.BipedModel.MODL')
    female_model = get_str(rec, 'Female.BipedModel.MODL')
    male_world = get_str(rec, 'Male.WorldModel.MODL')
    skyrim_ground = get_str(rec, 'Skyrim.GroundModel')
    ground_model = (male_world or male_model
                    or get_str(rec, 'Female.WorldModel.MODL') or female_model)
    if skyrim_ground or ground_model:
        subs += pack_string_subrecord('MOD2', skyrim_ground or prefix_path(ground_model))

    # MOD4 — Female world model (if different)
    female_world = get_str(rec, 'Female.WorldModel.MODL')
    if female_world:
        subs += pack_string_subrecord('MOD4', prefix_path(female_world))

    tes4_biped = worn_flags(rec)
    tes5_biped = armo_slots(rec)
    armor_type = _armo_armor_type(rec, is_clothing)
    subs += pack_subrecord('BOD2', struct.pack('<II', tes5_biped, armor_type))

    # ETYP — Equip type for shields (required for equip-to-left-hand)
    is_shield = bool(tes4_biped & (1 << 13))
    if is_shield:
        subs += pack_formid_subrecord('ETYP', SHIELD_EQUIP_TYPE)

    # RNAM — Race (DefaultRace)
    subs += pack_formid_subrecord('RNAM', 0x00000019)

    # KSIZ/KWDA — vendor keyword: rings (TES4 bits 6/7) and amulets (bit 8)
    # are jewelry; otherwise clothing vs armor by armor type.
    if tes4_biped & 0x01C0:
        vendor_kwd = 'Jewelry'
    else:
        vendor_kwd = 'Clothing' if is_clothing else 'Armor'
    subs += pack_keywords([VENDOR_KYWD[vendor_kwd]] + form_list(rec, 'Skyrim.Keywords') + item_keywords(rec))

    if writer is not None and (male_model or female_model):
        subs += _armo_armatures(rec, writer, tes5_biped, armor_type, is_shield)
    skyrim_armature = get_formid(rec, 'Skyrim.Armature')
    if skyrim_armature:
        subs += pack_formid_subrecord('MODL', skyrim_armature)

    subs += pack_subrecord('DATA', struct.pack('<If', get_int(rec, 'DATA.Value'), get_float(rec, 'DATA.Weight')))
    subs += pack_subrecord('DNAM', struct.pack('<i', _armor_dnam(rec, is_clothing)))

    return pack_record('ARMO', get_formid(rec, 'FormID'), get_int(rec, 'RecordFlags'), subs)


def _armor_dnam(rec: dict, is_clothing: bool) -> int:
    """TES5 ARMO DNAM, the armor rating x 100: TES4's own, FO3/FNV's DR rescaled, 0 for clothing."""
    if is_clothing:
        return 0
    return armor_rating(rec) if is_fallout_source() else get_int(rec, 'DATA.ArmorRating')


def _beast_arma_races(rec: dict) -> tuple:
    """The beast races this record needs its own armature for.

    HEAD GEAR ONLY, and decided by the record's AUTHORED BMDT flags -- never by
    the filename.  TES4 biped bit 0 (Head) and bit 1 (Hair) are the slots a
    helmet or hood is authored into; a mesh in either rides Skyrim's head bone
    and is fitted to the skull, which is exactly the geometry that breaks on a
    beast race.  Body gear is fitted to the BODY and is race-independent, so it
    keeps its single all-races armature.

    A record must claim ONLY head slots.  A multi-slot suit (Knight of Order:
    head + torso + legs + hands + feet in one NIF, flags 0x3D) is fitted by
    where its vertex MASS sits, which is the body -- asset_convert resolves it
    to a body piece and writes no per-race mesh for it, so emitting a beast
    ARMA here would point the engine at a file that does not exist and the
    wearer would render invisible.  Measured on Oblivion.esm: 14 of 484 beast
    ARMAs pointed at a missing mesh before this gate, all of them that suit.

    Returns () when the record is not head-only gear, which leaves the ARMA
    output byte-identical to what it was before beast variants existed.
    """
    tes4_biped = get_int(rec, 'BMDT.BipedFlags')
    HEAD_BITS = 0b11                    # bit 0 Head, bit 1 Hair
    BODY_BITS = 0b111100                # bits 2-5 UpperBody/LowerBody/Hand/Foot
    if not tes4_biped & HEAD_BITS:
        return ()
    if tes4_biped & BODY_BITS:
        return ()
    return tuple(ARMA_BEAST_RACES)


#: BOD2 bits of slots 32 and 49, the body and lower body.
_BODY_SLOTS = (1 << 2) | (1 << 19)

#: TES4 biped bit of the foot slot.
_TES4_FOOT = 1 << 5

#: ARMA DNAM priority of body and lower-body armor. See: docs/commentary/asset_convert_armor.md#biped-slot-conversion
_BODY_PRIORITY = 5

#: ARMA DNAM priority of every other armor addon (vanilla gauntlets, boots, helmets).
_ITEM_PRIORITY = 10

#: BOD2 bits of slots 33 (hands) and 34 (forearms), which every glove's armature also covers.
_HANDS, _FOREARMS = 1 << 3, 1 << 4

#: Armor type (0 light, 1 heavy, 2 clothing) -> the footstep set its boots use.
_FOOTSTEP_SETS = {0: LIGHT_ARMOR_FOOTSTEP_SET, 1: HEAVY_ARMOR_FOOTSTEP_SET, 2: CLOTHING_FOOTSTEP_SET}


def arma_priority(tes5_biped: int) -> int:
    """Draw priority: body 5, other items 10, a piece worn on the forearms alone 11.

    See: docs/commentary/asset_convert_armor.md#biped-slot-conversion
    """
    if tes5_biped & _BODY_SLOTS:
        return _BODY_PRIORITY
    return _ITEM_PRIORITY + (tes5_biped & (_HANDS | _FOREARMS) == _FOREARMS)


def _arma_dnam(use_slider: bool, priority: int) -> bytes:
    """ARMA DNAM: both priorities, both weight sliders (2 = enabled), zero padding and sound."""
    slider = 2 if use_slider else 0
    return pack_subrecord('DNAM', struct.pack('<BBBBHBBf', priority, priority, slider, slider,
                                              0, 0, 0, 0.0))


def _arma_models(rec: dict, beast_race, use_slider: bool) -> bytes:
    """MOD2-MOD5: the worn meshes, then their first-person copies, female falling back to male.

    A beast armature wears the per-race mesh fitted to its skull; weight-morphed
    gear names its `_1` variant. Every race shares the human first-person copy.
    See: docs/commentary/asset_convert_armor.md#first-person-meshes
    """
    def _weighted(path: str, beast) -> str:
        p = prefix_path(path)
        if not p.lower().endswith('.nif'):
            return p
        if beast:
            return p[:-4] + ARMA_BEAST_RACES[beast][2] + '.nif'
        return p[:-4] + '_1.nif' if use_slider else p

    male_model = get_str(rec, 'Male.BipedModel.MODL')
    female_model = get_str(rec, 'Female.BipedModel.MODL') or male_model
    female = 'Female.BipedModel' if get_str(rec, 'Female.BipedModel.MODL') else 'Male.BipedModel'
    models = (('MOD2', male_model, beast_race, 'Male.BipedModel'), ('MOD3', female_model, beast_race, female),
              ('MOD4', male_model, None, 'Male.BipedModel'), ('MOD5', female_model, None, female))
    subs = b''
    for sig, path, beast, key in models:
        if path:
            worn = _weighted(path, beast)
            worn = first_person_path(worn) if sig in ('MOD4', 'MOD5') else worn
            subs += pack_string_subrecord(sig, worn) + pack_swaps(rec, key, f'MO{sig[3]}S', worn)
    return subs


def _arma_races(beast_race, exclude_beast_races: bool) -> bytes:
    """MODL[]: the additional races that can wear the armature; in Fallout children and elders wear anything."""
    if beast_race:
        race_list = ARMA_BEAST_RACES[beast_race][1]
    elif exclude_beast_races:
        race_list = ARMA_ADDITIONAL_RACES_NONBEAST
    else:
        race_list = ARMA_ADDITIONAL_RACES
    if is_fallout_source() and not beast_race:
        race_list = [*race_list, *WEARER_RACES]
    return b''.join(pack_formid_subrecord('MODL', race_fid) for race_fid in race_list)


def _armo_armatures(rec: dict, writer, tes5_biped: int, armor_type: int, is_shield: bool) -> bytes:
    """MODL[]: write the ARMO's armatures and name them; either gender's mesh is enough for one.

    Head gear gets one more per beast race, keyed (source FormID, race) so the human id never
    moves; a FO3/FNV `BIPL` list adds its addons.
    See: docs/commentary/asset_convert_armor.md#arma-race-lists
    """
    src_fid = get_formid(rec, 'FormID')
    tes5_biped &= _own_slots(rec)
    beast = _beast_arma_races(rec)
    fids = [writer.derive_formid('ARMA', src_fid)]
    writer.add_record('ARMA', _build_arma(rec, fids[0], tes5_biped, armor_type, is_shield=is_shield,
                                          exclude_beast_races=bool(beast)))
    for race in beast:
        fids.append(writer.derive_formid('ARMA', (src_fid, race)))
        writer.add_record('ARMA', _build_arma(rec, fids[-1], tes5_biped, armor_type, is_shield=is_shield,
                                              beast_race=race))
    fids += _addon_armas(rec, writer, armor_type)
    return b''.join(pack_formid_subrecord('MODL', fid) for fid in fids)


def _addon_armas(rec: dict, writer, armor_type: int) -> list:
    """FormIDs of the armatures a FO3/FNV `BIPL` list adds, each written once per run.

    See: docs/commentary/tes4_export_falloutnv.md#biped-addons
    """
    owner_flags = get_int(rec, 'BMDT.BipedFlags')
    fids = []
    for src_fid, addon in biped_addons(rec):
        fid = writer.derive_formid('ARMA_BIPL', (src_fid, owner_flags))
        if first_addon_write(fid):
            writer.add_record('ARMA', _build_arma(addon, fid, _own_slots(addon), armor_type,
                                                  owner=owner_flags))
        fids.append(fid)
    return fids


def _build_arma(rec: dict, arma_fid: int, tes5_biped: int, armor_type: int,
                is_shield: bool = False, beast_race=None,
                exclude_beast_races: bool = False, owner=None) -> bytes:
    """An ARMO's companion ARMA: EDID BOD2 RNAM DNAM MOD2-MOD5 MODL[] [SNDD].

    `beast_race` builds that race's armature (RNAM, vampire variant, skull-fitted meshes);
    `exclude_beast_races` drops the beast races from the default one's list, as vanilla does.
    `owner` (the owner ARMO's biped flags) marks a `BIPL` addon, named after its owner.
    Weight-slider gear is morphed; boots get a footstep set.
    """
    edid = get_str(rec, 'EditorID', '')
    suffix = '_' + beast_race.capitalize() + 'AA' if beast_race else '_AA'
    if owner is not None:
        suffix = f'_{owner:X}' + suffix
    bod2 = _arma_bod2(rec, tes5_biped, armor_type, beast_race)
    subs = pack_string_subrecord('EDID', edid + suffix)
    subs += pack_subrecord('BOD2', struct.pack('<II', bod2, armor_type))
    subs += pack_formid_subrecord(
        'RNAM', ARMA_BEAST_RACES[beast_race][0] if beast_race else 0x00000019)
    tes4_biped = get_int(rec, 'BMDT.BipedFlags')
    use_slider = uses_weight_slider(rec)
    priority = arma_priority(tes5_biped)
    subs += _arma_dnam(use_slider, priority)
    subs += _arma_models(rec, beast_race, use_slider)
    subs += _arma_races(beast_race, exclude_beast_races)
    if tes4_biped & _TES4_FOOT:
        subs += pack_formid_subrecord('SNDD', _FOOTSTEP_SETS.get(armor_type, CLOTHING_FOOTSTEP_SET))
    return pack_record('ARMA', arma_fid, 0, subs)


def convert_CLOT(rec: dict, writer=None) -> bytes:
    """CLOT → ARMO with armor type = Clothing."""
    return convert_ARMO(rec, is_clothing=True, writer=writer)


def convert_AMMO(rec: dict, writer=None) -> bytes:
    """Convert AMMO; its vendor keyword is Arrow, which weapon vendors' lists include."""
    subs = common_header_subs(rec, obnd_sig='AMMO')
    model = get_str(rec, 'Model.MODL')
    if model:
        subs += pack_string_subrecord('MODL', prefix_path(model))

    damage = get_int(rec, 'DATA.Damage')
    value = get_int(rec, 'DATA.Value')
    flags = get_int(rec, 'DATA.Flags')
    weight = get_float(rec, 'DATA.Weight')
    speed = get_float(rec, 'DATA.Speed', 1.0)

    proj_fid = ammo_projectile(rec) or DEFAULT_ARROW_PROJECTILE
    if proj_fid == DEFAULT_ARROW_PROJECTILE and writer is not None:
        edid = get_str(rec, 'EditorID', '')
        proj_fid = writer.derive_formid('PROJ', get_formid(rec, 'FormID'))
        proj_model = projectile_model(rec) if model else prefix_path('Weapons\\Iron\\Arrow.NIF')
        proj_bytes = arrow_projectile(edid, proj_model, speed, proj_fid, name=get_str(rec, 'FULL'))
        writer.add_record('PROJ', proj_bytes)

    # YNAM/ZNAM — pickup/putdown sounds (as vanilla arrows: ITMGenericWeaponUp/Down)
    subs += pack_formid_subrecord('YNAM', 0x0003E7B7)
    subs += pack_formid_subrecord('ZNAM', 0x0003E877)

    subs += pack_keywords([VENDOR_KYWD['Arrow']] + item_keywords(rec))

    data = struct.pack('<IIfIf', proj_fid, ammo_flags(flags), float(damage),
                       value, weight)
    subs += pack_subrecord('DATA', data)
    subs += pack_string_subrecord('ONAM', '')  # Short name

    return pack_record('AMMO', get_formid(rec, 'FormID'), get_int(rec, 'RecordFlags'), subs)


def convert_BOOK(rec: dict, writer=None, vmad: bytes = b'') -> bytes:
    """BOOK (EDID VMAD OBND FULL MODL DESC DATA INAM CNAM), or SCRL when the book carries an enchantment.

    `vmad` (packed script data) replaces the bound TES4 object script.

    A TES4 book with an ENAM is a scroll (reading it casts the enchantment);
    Skyrim's BOOK has no object effect, so such a book is written as SCRL,
    which carries the effects (503 in Oblivion, Nehrim and Morrowind_ob). The
    caller files the record by the signature these bytes carry.
    """
    ench = _ENCH_BY_FID.get((rec.get('ENAM') or '').upper())
    if ench is not None:
        subs = _build_scrl(rec, ench, get_int(ench, 'ENIT.Cost'), writer)
        return pack_record('SCRL', get_formid(rec, 'FormID'),
                           get_int(rec, 'RecordFlags'), subs)

    subs = common_header_subs(rec, obnd_sig='BOOK', vmad=vmad)
    model = get_str(rec, 'Model.MODL')
    if model:
        subs += pack_string_subrecord('MODL', prefix_path(model))
    desc = get_str(rec, 'DESC')
    if desc:
        desc = fix_book_html(desc)
        subs += pack_string_subrecord('DESC', desc)

    # TES5 BOOK DATA (16 bytes): Flags(U8) Type(U8) pad(2) Teaches(S32) Value(U32) Weight(float)
    flags = get_int(rec, 'DATA.Flags')
    value = get_int(rec, 'DATA.Value')
    weight = get_float(rec, 'DATA.Weight')

    teaches_tes5 = _book_teaches(rec)
    tes5_flags = BOOK_TEACHES_SKILL if teaches_tes5 >= 0 else 0
    if flags & 0x02:  # Can't be taken
        tes5_flags |= 0x02

    subs += pack_keywords([VENDOR_KYWD['Scroll' if flags & 0x01 else 'Book']] + item_keywords(rec))

    # Type: always 0 (Book/Tome).  The CK lists 255 = Note/Scroll, but vanilla
    # Skyrim.esm uses 0 for every one of its 821 BOOKs including all notes, so
    # 255 is an engine-untested value; scroll-flagged TES4 books get 0 too.
    book_type = 0
    data = struct.pack('<BBHiIf', tes5_flags, book_type, 0, teaches_tes5, value, weight)
    subs += pack_subrecord('DATA', data)

    subs += pack_formid_subrecord('INAM', _book_inventory_art(writer, model))

    # CNAM — Description (string, empty like vanilla non-descriptive books).
    subs += pack_string_subrecord('CNAM', '')

    return pack_record('BOOK', get_formid(rec, 'FormID'), get_int(rec, 'RecordFlags'), subs)


def convert_ENCH(rec: dict, writer=None) -> bytes:
    """ENCH, its ENIT restructured for TES5; one that spends a charge keeps its authored cost (No Auto-Calc).

    See: docs/commentary/tes5_import_magic.md#enchantment-charge-eamt
    """
    subs = b''
    edid = get_str(rec, 'EditorID')
    if edid:
        subs += pack_string_subrecord('EDID', edid)
    subs += pack_obnd()
    full = get_str(rec, 'FULL') or effect_name(rec, 0)
    if full:
        subs += pack_string_subrecord('FULL', full)

    # ENIT (36 bytes in TES5)
    tes4_type = get_int(rec, 'ENIT.Type')
    charge = get_int(rec, 'ENIT.Charge', 100)
    cost = get_int(rec, 'ENIT.Cost')

    tes5_type = ENCH_TYPE_MAP.get(tes4_type, 6)
    cast_type = ENCH_CAST_TYPE_MAP.get(tes4_type, 2)
    fixed = ENCH_FIXED_DELIVERY.get(tes4_type, 0 if cast_type == 0 else None)
    target_type = owner_delivery(rec) if fixed is None else fixed

    tes5_flags = int(cost > 0 and tes4_type in _CHARGED_ENCHANTMENTS)

    enit = bytearray(36)
    struct.pack_into('<I', enit, 0, cost)          # Enchantment cost
    struct.pack_into('<I', enit, 4, tes5_flags)    # Flags
    struct.pack_into('<I', enit, 8, cast_type)     # Cast Type
    struct.pack_into('<I', enit, 12, charge)       # Charge Amount
    struct.pack_into('<I', enit, 16, target_type)  # Target Type
    struct.pack_into('<I', enit, 20, tes5_type)    # Enchantment Type
    struct.pack_into('<f', enit, 24, 0.0)          # Charge Time
    # BaseEnchantment FormID at 28 = 0
    # WornRestrictions at 32 = 0
    subs += pack_subrecord('ENIT', bytes(enit))

    subs += _pack_effects(rec, delivery=target_type, writer=writer,
                          owner=(MGEF_CAST_FOR_OWNER.get(cast_type, 1), fixed),
                          self_only=cast_type == 0)

    return pack_record('ENCH', get_formid(rec, 'FormID'), get_int(rec, 'RecordFlags'), subs)


def convert_SPEL(rec: dict, writer=None) -> bytes:
    """SPEL — Spell, under its own FormID and EditorID."""
    return pack_record('SPEL', get_formid(rec, 'FormID'), get_int(rec, 'RecordFlags'),
                       _spell_subrecords(rec, get_str(rec, 'EditorID'), writer))


def attack_spell(fid: int, rec: dict, writer) -> int:
    """A creature's ATKD Attack Spell: a Contact copy of spell ``rec``, else ``fid``.

    See: docs/commentary/tes5_import_magic.md#creature-attack-spells
    """
    edid = get_str(rec, 'EditorID') if rec else ''
    if writer is None or not edid:
        return fid
    return written_once('SPEL_ATTACK', edid, writer, lambda new: writer.add_record(
        'SPEL', pack_record('SPEL', new, 0, _spell_subrecords(
            _ai_cast(rec), f'{edid}Attack', writer, DELIVERY_CONTACT, SPELL_EQUIP_EITHER_HAND))))


def hand_spell(fid: int, rec: dict, writer) -> int:
    """The spell an actor's list names for ``rec``, else ``fid``: the EitherHand copy of a Power, of a Lesser
    Power, or of a hostile touch spell, which it casts at the source's touch distance.

    See: docs/commentary/tes5_import_magic.md#actor-powers-in-hand
    See: docs/commentary/tes5_import_magic.md#actor-touch-reach
    """
    edid = get_str(rec, 'EditorID') if rec else ''
    if writer is None or not edid:
        return fid
    cast = at_touch_reach(rec)
    if cast is rec and get_int(rec, 'SPIT.Type') not in HAND_CAST_POWER_TYPES:
        return fid
    return written_once('SPEL_HAND', edid, writer, lambda new: writer.add_record(
        'SPEL', pack_record('SPEL', new, 0, _spell_subrecords(
            _ai_cast(cast), f'{edid}Hand', writer, equip=SPELL_EQUIP_EITHER_HAND))))


def actor_spells(fid: int, rec: dict, writer) -> list:
    """The spells an actor's list names for ``rec``: its hand spell, or a summon-and-attack spell's two halves.

    See: docs/commentary/tes5_import_magic.md#summon-and-strike
    """
    halves = summon_and_strike(rec) if rec and writer is not None else ()
    if not halves:
        return [hand_spell(fid, rec, writer)]
    return [written_once('SPEL_HALF', half['EditorID'], writer, lambda new, half=half: writer.add_record(
        'SPEL', pack_record('SPEL', new, 0, _spell_subrecords(
            _ai_cast(at_touch_reach(half)), half['EditorID'], writer, equip=SPELL_EQUIP_EITHER_HAND))))
        for half in halves]


def _ai_cast(rec: dict) -> dict:
    """``rec`` as an actor's AI casts it: a Power free (manual cost 0), a Lesser Power also a Spell.

    See: docs/commentary/tes5_import_magic.md#actor-powers-in-hand
    """
    tes4_type = get_int(rec, 'SPIT.Type')
    if tes4_type not in HAND_CAST_POWER_TYPES:
        return rec
    return dict(rec, **{'SPIT.Type': str(AI_CAST_TYPE.get(tes4_type, tes4_type)), 'SPIT.Cost': '0',
                        'SPIT.Flags': str(get_int(rec, 'SPIT.Flags') | TES4_MANUAL_COST)})


def _spell_subrecords(rec: dict, edid: str, writer, delivery: int = None,
                      equip: int = 0) -> bytes:
    """A SPEL's subrecords, SPIT restructured for TES5.

    TES5 order: EDID OBND FULL KWDA MDOB ETYP DESC SPIT EFID/EFIT*.  The
    spell types 0-4 mean the same in both games.  ETYP is mandatory: a spell
    without one never appears in the magic menu (827/827 vanilla carry it).  MDOB is the
    vanilla menu art the first effect calls for, on every type but Disease.
    ``delivery`` fixes a castable spell's delivery, else its effects pick it;
    ``equip`` fixes ETYP, else the type picks it.
    See: docs/commentary/tes5_import_magic.md#menu-display-object
    """
    subs = pack_string_subrecord('EDID', edid) if edid else b''
    subs += pack_obnd()
    full = get_str(rec, 'FULL')
    if full:
        subs += pack_string_subrecord('FULL', full)

    tes4_flags = get_int(rec, 'SPIT.Flags')
    tes4_type = get_int(rec, 'SPIT.Type')
    tes5_type = SPELL_TYPE_ABILITY if is_withdrawal(rec) else tes4_type if tes4_type <= 4 else 0
    cast_type, target_type = SPELL_TYPE_CAST.get(tes5_type, (1, None))
    if target_type is None:
        target_type = owner_delivery(rec) if delivery is None else delivery
    effects = vampire_disease_effects(rec) or _pack_effects(
        rec, delivery=target_type, writer=writer, spell_type=tes5_type,
        owner=(cast_type, target_type if cast_type == 0 else delivery),
        disease=get_str(rec, 'EditorID') if tes5_type == SPELL_TYPE_DISEASE else '')

    if tes5_type != SPELL_TYPE_DISEASE:
        first_effect = struct.unpack_from('<I', effects, _SUBRECORD_HEADER)[0]
        subs += pack_formid_subrecord('MDOB', menu_object(first_effect))
    subs += pack_formid_subrecord(
        'ETYP', equip or SPELL_TYPE_EQUIP_TYPE.get(tes5_type, SPELL_EQUIP_EITHER_HAND))

    tes5_flags = 0
    for tes4_bit, tes5_bit in SPELL_FLAG_MAP:
        if tes4_flags & tes4_bit:
            tes5_flags |= tes5_bit
    charge_time = HAND_CHARGE_TIME if tes5_type == 0 and cast_type == 1 else 0.0
    subs += pack_subrecord('SPIT', struct.pack(
        '<IIIfII12x', get_int(rec, 'SPIT.Cost'), tes5_flags, tes5_type, charge_time,
        cast_type, target_type))
    return subs + withdrawal_effects(rec, effects)


def convert_ALCH(rec: dict, writer=None) -> bytes:
    subs = common_header_subs(rec, obnd_sig='ALCH')

    tes4_flags = get_int(rec, 'ENIT.Flags')
    full = get_str(rec, 'FULL', '').lower()
    is_poison = 'poison' in full
    is_food = bool(tes4_flags & 0x02)

    # KSIZ/KWDA — vendor keyword (after FULL per vanilla ALCH order)
    kwd = 'Poison' if is_poison else ('Food' if is_food else 'Potion')
    subs += pack_keywords([VENDOR_KYWD[kwd]] + item_keywords(rec))

    model = get_str(rec, 'Model.MODL')
    if model:
        subs += pack_string_subrecord('MODL', prefix_path(model))

    weight = get_float(rec, 'DATA.Weight')
    subs += pack_float_subrecord('DATA', weight)

    value = get_int(rec, 'ENIT.Value')
    tes5_flags = 0
    if tes4_flags & 0x01:  # No auto-calc → Manual Calc
        tes5_flags |= 0x01
    if is_poison:
        tes5_flags |= 0x20000  # Poison (bit 17)
    elif is_food:
        tes5_flags |= 0x02
    subs += pack_subrecord('ENIT', struct.pack('<II12x', value, tes5_flags))

    subs += _pack_effects(rec, writer=writer) + chem_hold(rec)

    return pack_record('ALCH', get_formid(rec, 'FormID'), get_int(rec, 'RecordFlags'), subs)


def convert_INGR(rec: dict, writer=None) -> bytes:
    subs = common_header_subs(rec, obnd_sig='INGR')

    # KSIZ/KWDA — vendor keyword (TES4 food is sold by ingredient vendors)
    subs += pack_keywords([VENDOR_KYWD['Ingredient']])

    model = mesh_path(rec)
    if model:
        subs += pack_string_subrecord('MODL', model)

    value = get_int(rec, 'DATA.Value')
    weight = get_float(rec, 'DATA.Weight')
    subs += pack_subrecord('DATA', struct.pack('<If', value, weight))

    # ENIT — TES5 INGR: IngredientValue(s32) + Flags(u32), 8 bytes
    # (unlike ALCH's 20). TES4 flag bits 0x01 no-autocalc / 0x02 food match.
    enit_flags = get_int(rec, 'ENIT.Flags') & 0x03
    subs += pack_subrecord('ENIT', struct.pack('<iI', value, enit_flags))

    subs += _pack_effects(rec, pad_to=4, writer=writer)

    return pack_record('INGR', get_formid(rec, 'FormID'), get_int(rec, 'RecordFlags'), subs)


def _build_scrl(rec: dict, effect_src: dict, cost: int = 0,
                writer=None) -> bytes:
    """Pack a TES5 SCRL (Scroll).

    TES5 SCRL order: EDID OBND FULL KSIZ KWDA MDOB ETYP DESC MODL DATA SPIT
    EFID/EFIT (xEdit wbRecord(SCRL); verified against Skyrim.esm's
    MGR21ScrollMagicka).

    ``rec`` supplies the item (name, model, value, weight); ``effect_src`` the
    magic payload.  They are the SAME record for a sigil stone but differ for
    an enchanted book, whose effects live on the ENCH its ENAM names: SCRL
    carries its effects directly, and one without any is a dead item.
    """
    subs = common_header_subs(rec, obnd_sig='SCRL')

    # KSIZ/KWDA — vendor keyword
    subs += pack_keywords([VENDOR_KYWD['Scroll']])

    # MDOB (vanilla scroll world model) + ETYP (Either Hand) — vanilla scrolls
    # all carry both; without ETYP the scroll cannot be equipped/cast.
    subs += pack_formid_subrecord('MDOB', 0x00076E8F)
    subs += pack_formid_subrecord('ETYP', 0x00013F44)

    subs += pack_string_subrecord('DESC', plain_text(get_str(rec, 'DESC', '')))

    model = get_str(rec, 'Model.MODL')
    if model:
        subs += pack_string_subrecord('MODL', prefix_path(model))

    value = get_int(rec, 'DATA.Value')
    weight = get_float(rec, 'DATA.Weight')
    subs += pack_subrecord('DATA', struct.pack('<If', value, weight))

    target_type = owner_delivery(effect_src)
    spit = struct.pack('<IIIfIIff4x', cost, 0, 0, 0.0, 3, target_type, 0.0, 0.0)
    subs += pack_subrecord('SPIT', spit)
    subs += _pack_effects(effect_src, delivery=target_type, writer=writer,
                          owner=(1, None))
    return subs


def convert_SGST(rec: dict, writer=None) -> bytes:
    """Sigil Stone → SCRL (Scroll, closest equivalent).

    A sigil stone's effects were what it enchanted with in TES4; as a scroll
    they become its cast payload.
    """
    subs = _build_scrl(rec, rec, writer=writer)

    return pack_record('SCRL', get_formid(rec, 'FormID'), get_int(rec, 'RecordFlags'), subs)


def convert_APPA(rec: dict) -> bytes:
    """Apparatus → MISC (no apparatus in TES5)."""
    subs = common_header_subs(rec, obnd_sig='MISC')
    model = get_str(rec, 'Model.MODL')
    if model:
        subs += pack_string_subrecord('MODL', prefix_path(model))
    subs += pack_keywords([VENDOR_KYWD['Clutter']])
    value = get_int(rec, 'DATA.Value')
    weight = get_float(rec, 'DATA.Weight')
    subs += pack_subrecord('DATA', struct.pack('<If', value, weight))
    return pack_record('MISC', get_formid(rec, 'FormID'), get_int(rec, 'RecordFlags'), subs)


# ---------------------------------------------------------------------------
# Actor converters
# ---------------------------------------------------------------------------
