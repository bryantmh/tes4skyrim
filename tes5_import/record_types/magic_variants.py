"""MGEF variants: one registry of emitted magic effects, and the clones items need.

Skyrim keeps on the MGEF four things Oblivion keeps on each item's effect
entry -- the actor value, the script, the path a bound item takes, and the
casting type plus delivery -- so one TES4 effect code becomes a base record
and a family of variants.  Every emitted record is registered here as parts,
so a variant can itself be cloned: a script effect on an ability is the
script variant, then its Constant clone.
"""

import struct
import threading

from ..base.owned_records import MGEF_FAMILY_KEYWORDS
from ..base.text_reader import get_float, get_formid, get_int, get_str
from ..base.writer import (pack_formid_subrecord, pack_record,
                           pack_string_subrecord, pack_subrecord)
from ..generated.vanilla_mgef_data import VANILLA_MGEF_DATA
from ..overrides.adoption import generated_formid
from .magic import (
    A_BOUND_WEAPON, A_LOCK, A_OPEN, A_PEAK_VALUE_MODIFIER, A_SCRIPT, A_SUMMON_CREATURE, AV_NONE, AV_SPEED_MULT, F_HIDE_IN_UI,
    F_HOSTILE, F_RECOVER, MENU_ART_GENERIC, O_ARCHETYPE, O_ASSOC_ITEM,
    O_CASTING_TYPE, O_COUNTER_COUNT, O_EXPLOSION, O_FLAGS, O_HIT_EFFECT_ART, O_HIT_SHADER,
    build_data, code_to_fid, effect_keywords,
    fit_delivery, get_archetype, is_derived, known_sigs, menu_display_object,
    mgef_parts, mgef_tail, morrowind_index, resolve_actor_value, source_record)
from .common import pack_keywords
from .magic_art import explosion, master_signature, projectile, sound_set, touch_projectile
from .magic_morrowind import ACTORS_ONLY, RUNTIME_EFFECTS, runtime_attribute_index

#: {output MGEF FormID: (EditorID, subrecords before DATA, DATA, subrecords after)} of every emitted MGEF.
_parts: dict = {}
#: {(FormID site, key): output FormID} of every clone already written.
_clones: dict = {}
#: {(TES4 code, TES4 actor value): output FormID} of the per-actor-value variants.
_av_variants: dict = {}
#: {(TES4 SCPT FormID, TES4 range): output FormID} of the script-effect variants.
_seff_variants: dict = {}
#: {output MGEF FormID: export MGEF record} for every variant, so a clone knows its model.
_recs: dict = {}
_lock = threading.RLock()

#: EFID of a race's own pace: percent points on SpeedMult for as long as its ability is held.
PACE_EFFECT = 'TESPace'
#: TES4 effect range -> TES5 delivery (0 Self, 2 Aimed, 3 Target Actor); Contact works only from a weapon.
RANGE_DELIVERY = {'Self': 0, 'Touch': 3, 'Target': 2}
DELIVERY_CONTACT = 1
DELIVERY_AIMED = 2
#: `Effect[i].` key of an actor's touch copy: how far that effect reaches (touch_reach.at_touch_reach).
REACH_KEY = 'Reach'
#: Owner casting type -> the casting type its effects carry; a Scroll (3) casts Fire and Forget effects.
MGEF_CAST_FOR_OWNER = {0: 0, 1: 1, 2: 2, 3: 1}
_CAST_NAMES = ('Constant', 'FF', 'Conc')
_DELIVERY_NAMES = ('Self', 'Contact', 'Aimed', 'TargetActor', 'TargetLocation')
_REACH_NAME = 'AimedTouch'
#: Oblivion.exe's fMagicDefaultTouchDistance, which no plugin overrides; Fallout's engine keeps the setting.
TES4_TOUCH = 256.0
#: Morrowind's fCombatDistance, measured there between the two actors' bodies, plus a person's half width for each.
TES3_TOUCH = 128.0 + 2 * 28.48


# ---------------------------------------------------------------------------
# Registry and clones
# ---------------------------------------------------------------------------

def reset() -> None:
    """Forget every variant; runs once per plugin, before any is built."""
    with _lock:
        for table in (_parts, _clones, _av_variants, _seff_variants, _recs):
            table.clear()


def known_effects() -> dict:
    """{MGEF FormID: EditorID} of each effect this conversion emitted or read."""
    with _lock:
        return {fid: parts[0] for fid, parts in _parts.items()}


def _parts_of(fid: int):
    """The parts of an MGEF a clone can start from, built on first use.

    A base record of this plugin, a variant already emitted, or a vanilla
    effect the fallback tables name (its DATA only, from vanilla_mgef_data).
    """
    got = _parts.get(fid)
    if got is None:
        rec = source_record(fid)
        if rec is not None:
            got = _parts[fid] = mgef_parts(rec)
        elif fid in VANILLA_MGEF_DATA:
            edid, data_hex = VANILLA_MGEF_DATA[fid]
            got = _parts[fid] = (edid, b'', bytes.fromhex(data_hex), b'')
    return got


def _source_rec(fid: int):
    """The export MGEF record an emitted MGEF was built from, or None."""
    return _recs.get(fid) or source_record(fid)


def _emit(writer, fid: int, edid: str, head: bytes, data: bytes,
          tail: bytes = b'', rec: dict = None, family: int = 0) -> None:
    """Write one variant MGEF of source ``rec`` and register it for later clones.

    It carries the family keyword of ``family``, the MGEF it was copied from.
    """
    kw = MGEF_FAMILY_KEYWORDS.get(family)
    if kw:
        MGEF_FAMILY_KEYWORDS[fid] = kw
    subs = pack_string_subrecord('EDID', edid) + head + (
        effect_keywords(rec, kw) if rec is not None else pack_keywords([kw]))
    subs += pack_subrecord('DATA', data) + tail
    writer.add_record('MGEF', pack_record('MGEF', fid, 0, subs))
    _parts[fid] = (edid, head, data, tail)
    if rec is not None:
        _recs[fid] = rec


def clone(src_fid: int, site: str, key, edid: str, patch, writer,
          head: bytes = None, conditions: bytes = b'') -> int:
    """FormID of a clone of ``src_fid`` whose DATA ``patch`` rewrote, written on first use.

    The clone keeps the source's other subrecords (VMAD, FULL, DNAM) unless
    ``head`` replaces the ones before DATA, adds the CTDAs ``conditions`` last,
    and carries no ESCE.  Returns 0 when there is no source to clone (see _parts_of).
    """
    if writer is None:
        return 0
    with _lock:
        cached = _clones.get((site, key))
        if cached:
            return cached
        src = _parts_of(src_fid)
        if src is None:
            return 0
        _, src_head, src_data, tail = src
        data = bytearray(src_data)
        struct.pack_into('<H', data, O_COUNTER_COUNT, 0)
        patch(data)
        fid = generated_formid(writer, 'MGEF', edid, site, key)
        _emit(writer, fid, edid, src_head if head is None else head, bytes(data),
              tail + conditions, _source_rec(src_fid), src_fid)
        _clones[(site, key)] = fid
        return fid


def written_once(site: str, key, writer, build) -> int:
    """The FormID ``site`` derives for ``key``; ``build(fid)`` writes it on first use."""
    with _lock:
        fid = _clones.get((site, key))
        if not fid:
            fid = _clones[(site, key)] = writer.derive_formid(site, key)
            build(fid)
        return fid


# ---------------------------------------------------------------------------
# Casting type and delivery follow the owner
# ---------------------------------------------------------------------------

def touch_distance(rec: dict, i: int) -> float:
    """The touch distance of the game effect slot ``i`` was authored for."""
    return TES3_TOUCH if get_str(rec, f'Effect[{i}].MorrowindIndex') else TES4_TOUCH


def _works_a_lock(rec: dict, i: int) -> bool:
    """Whether effect slot ``i`` opens or locks what it touches."""
    code = get_str(rec, f'Effect[{i}].EFID')
    return (get_str(rec, f'Effect[{i}].Type') == 'Touch'
            and get_archetype(code, source_record(code_to_fid.get(code))) in (A_OPEN, A_LOCK))


def slot_reach(rec: dict, i: int) -> float:
    """How far effect slot ``i`` flies as a touch missile, 0 for any other effect.

    An actor's touch copy says it; a touch spell that works a lock has it too, as Skyrim's touch finds only actors.
    See: docs/commentary/tes5_import_magic.md#open-and-lock
    """
    if get_str(rec, f'Effect[{i}].Type') != 'Touch':
        return 0.0
    if any(_works_a_lock(rec, j) for j in range(get_int(rec, 'EffectCount'))):
        return touch_distance(rec, i)
    return get_float(rec, f'Effect[{i}].{REACH_KEY}')


def slot_delivery(rec: dict, i: int) -> int:
    """Effect slot ``i``'s delivery: Aimed at a touch copy's reach, else its own TES4 range's."""
    return DELIVERY_AIMED if slot_reach(rec, i) else RANGE_DELIVERY.get(get_str(rec, f'Effect[{i}].Type'), 0)


def is_hostile(fid: int) -> bool:
    """Whether an emitted or vanilla-table MGEF carries the Hostile flag."""
    parts = _parts_of(fid)
    return bool(parts and struct.unpack_from('<I', parts[2], O_FLAGS)[0] & F_HOSTILE)


def owner_delivery(rec: dict) -> int:
    """An item's delivery: Aimed, else Target Actor, else Self."""
    ranges = {slot_delivery(rec, i) for i in range(get_int(rec, 'EffectCount'))}
    return DELIVERY_AIMED if DELIVERY_AIMED in ranges else max(ranges, default=0)


def menu_object(first_effect: int) -> int:
    """A spell's MDOB: the vanilla menu art its first effect's MGEF calls for."""
    parts = _parts_of(first_effect)
    return menu_display_object(parts[2]) if parts else MENU_ART_GENERIC


def delivery_variant(fid: int, cast: int, delivery: int, writer,
                     area: bool = False, reach: float = 0.0) -> int:
    """``fid`` itself when it already matches its slot, else a matching clone.

    A slot needs its owner's casting type and delivery (vanilla matches them
    on 2138 of 2146 slots; an ability whose effects are Fire and Forget
    applies them once and lets them expire), and an effect with an area that
    lands on others needs its burst, which no other use of it may play.
    ``reach`` flies the unseen touch projectile that far instead of a bolt.
    """
    src = _parts_of(fid)
    if src is None:
        return fid
    rec = _source_rec(fid)
    own_art = delivery in (2, 4) and rec is not None
    burst = explosion(rec) if area and delivery and rec is not None else 0
    if (not reach and struct.unpack_from('<II', src[2], O_CASTING_TYPE) == (cast, delivery)
            and struct.unpack_from('<I', src[2], O_EXPLOSION)[0] == burst):
        return fid

    def patch(data):
        """Set the pair, the art that pair needs and the burst; a stand-in, which has no name, is hidden."""
        bolt = touch_projectile(reach) if reach else projectile(rec) if own_art else 0
        fit_delivery(data, cast, delivery, bolt)
        struct.pack_into('<I', data, O_EXPLOSION, burst)
        if rec is None:
            struct.pack_into('<I', data, O_FLAGS, struct.unpack_from('<I', data, O_FLAGS)[0] | F_HIDE_IN_UI)

    edid = _delivery_editor_id(src[0], _CAST_NAMES[cast],
                               _REACH_NAME if reach else _DELIVERY_NAMES[delivery], 'Area' if burst else '')
    key = (fid, cast, delivery, burst) + ((reach,) if reach else ())
    return clone(fid, 'MGEF_DELIVERY', key, edid, patch, writer) or fid


def _delivery_editor_id(edid: str, cast: str, delivery: str, area: str) -> str:
    """The EditorID of one delivery clone of the MGEF named `edid`."""
    return f'TES4{edid.removeprefix("TES4")}{cast}{delivery}{area}'


def delivery_editor_ids(edid: str) -> list:
    """`edid` and every EditorID `delivery_variant` may give a clone of it."""
    return [edid] + [_delivery_editor_id(edid, cast, delivery, area)
                     for cast in _CAST_NAMES for delivery in (*_DELIVERY_NAMES, _REACH_NAME)
                     for area in ('', 'Area')]


def copy_editor_ids(edid: str) -> list:
    """Every EditorID a delivery or ability clone of the MGEF named `edid` may carry."""
    names = delivery_editor_ids(edid)
    return names[1:] + [f'TES4{name.removeprefix("TES4")}Ability{shader}'
                        for name in names for shader in ('', 'Shader')]


#: TES4 codes Oblivion still draws on an Ability (Oblivion.exe 0x41b950): shields, Reflect Damage, Resist Normal Weapons.
ABILITY_SHOWN_CODES = frozenset({'FISH', 'FRSH', 'LISH', 'SHLD', 'REDG', 'RSNW'})
#: An Ability effect at or above this magnitude draws nothing in Oblivion.
ABILITY_SHOWN_MAX_MAGNITUDE = 100


def ability_variant(fid: int, code: str, magnitude: int, writer) -> int:
    """``fid`` without the hit visuals Oblivion never draws on an Ability.

    Oblivion keeps only the hit shader, and only for ABILITY_SHOWN_CODES under
    magnitude 100; Skyrim draws a Constant effect's hit shader and hit art for
    as long as it lasts.  Returns ``fid`` itself when it carries nothing to drop,
    or summons, which shows its creature through the hit art.
    See: docs/commentary/tes5_import_magic.md#ability-hit-visuals
    """
    src = _parts_of(fid)
    if src is None or struct.unpack_from('<I', src[2], O_ARCHETYPE)[0] == A_SUMMON_CREATURE:
        return fid
    keep_shader = code in ABILITY_SHOWN_CODES and magnitude < ABILITY_SHOWN_MAX_MAGNITUDE
    dropped = (O_HIT_EFFECT_ART,) if keep_shader else (O_HIT_EFFECT_ART, O_HIT_SHADER)
    if not any(struct.unpack_from('<I', src[2], off)[0] for off in dropped):
        return fid

    def patch(data):
        """Clear the hit visuals Oblivion does not draw."""
        for off in dropped:
            struct.pack_into('<I', data, off, 0)

    edid = f'TES4{src[0].removeprefix("TES4")}Ability{"Shader" if keep_shader else ""}'
    return clone(fid, 'MGEF_ABILITY', (fid, keep_shader), edid, patch, writer) or fid


# ---------------------------------------------------------------------------
# Per-actor-value variants
# ---------------------------------------------------------------------------

ATTRIBUTE_NAMES = {
    0: 'Strength', 1: 'Intelligence', 2: 'Willpower', 3: 'Agility',
    4: 'Speed', 5: 'Endurance', 6: 'Personality', 7: 'Luck',
}
SKILL_NAMES = {
    12: 'Armorer', 13: 'Athletics', 14: 'Blade', 15: 'Block', 16: 'Blunt',
    17: 'HandToHand', 18: 'HeavyArmor', 19: 'Alchemy', 20: 'Alteration',
    21: 'Conjuration', 22: 'Destruction', 23: 'Illusion', 24: 'Mysticism',
    25: 'Restoration', 26: 'Acrobatics', 27: 'LightArmor', 28: 'Marksman',
    29: 'Mercantile', 30: 'Security', 31: 'Sneak', 32: 'Speechcraft',
}


def _wanted_av_pairs(by_code: dict, effect_records: list, spellmaking=()) -> list:
    """Every (code, TES4 actor value) an item or `spellmaking` uses, sorted so FormIDs stay reproducible."""
    wanted = {pair for pair in spellmaking if pair[0] in by_code}
    for rec in effect_records:
        for i in range(get_int(rec, 'EffectCount')):
            code = get_str(rec, f'Effect[{i}].EFID')
            if code in by_code:
                wanted.add((code, get_int(rec, f'Effect[{i}].ActorValue', -1)))
    return sorted(wanted)


def build_av_variants(mgef_records: list, effect_records: list, writer, spellmaking=()) -> int:
    """Emit one MGEF per (actor-value-derived code, actor value) the plugin uses.

    Oblivion names the attribute or skill on each item's effect entry and
    Skyrim on the MGEF, so one DGAT becomes Damage Strength, Damage
    Endurance, and so on; ``spellmaking`` adds the pairs a custom spell can
    use.  Returns the number written.
    """
    _av_variants.clear()
    if writer is None:
        return 0
    by_code = {get_str(r, 'EditorID'): r for r in mgef_records
               if get_str(r, 'EditorID') and is_derived(get_str(r, 'EditorID'), r)}
    written = 0
    for code, av in _wanted_av_pairs(by_code, effect_records, spellmaking):
        src = by_code[code]
        tes5_av = resolve_actor_value(code, av, src)
        name = ATTRIBUTE_NAMES.get(av) or SKILL_NAMES.get(av)
        runtime = runtime_attribute_index(morrowind_index(src), code, av) >= 0
        if (tes5_av == AV_NONE and not runtime) or not name:
            continue
        edid = av_variant_editor_id(code, av)
        fid = generated_formid(writer, 'MGEF', edid, 'MGEF_AV', (code, av))
        full = get_str(src, 'FULL')
        head = pack_string_subrecord('FULL', variant_name(full, name)) if full else b''
        archetype, tes5_av = (A_SCRIPT, AV_NONE) if runtime else (get_archetype(code, src), tes5_av)
        data = build_data(src, code, archetype, tes5_av, 0)
        head += pack_formid_subrecord('MDOB', menu_display_object(data))
        _emit(writer, fid, edid, head, data, mgef_tail(src) + (ACTORS_ONLY if runtime else b''), src,
              code_to_fid.get(code, 0))
        _av_variants[(code, av)] = fid
        written += 1
    return written


def av_variant_editor_id(code: str, effect_av: int) -> str:
    """`code`'s variant EditorID for one TES4 attribute or skill: TES4DGATStrength."""
    return f'TES4{code}{ATTRIBUTE_NAMES.get(effect_av) or SKILL_NAMES.get(effect_av)}'


def variant_name(base_full: str, stat_name: str) -> str:
    """"Damage Attribute" + "Strength" -> "Damage Strength"."""
    for tail in (' Attribute', ' Skill'):
        if base_full.endswith(tail):
            return f'{base_full[:-len(tail)]} {stat_name}'
    return f'{base_full} ({stat_name})'


def effect_name(rec: dict, i: int) -> str:
    """What effect slot ``i`` is called, with its attribute or skill; '' for an effect without a name.

    See: docs/commentary/tes5_import_magic.md#enchantment-names
    """
    code, stat = get_str(rec, f'Effect[{i}].EFID'), get_int(rec, f'Effect[{i}].ActorValue', -1)
    effect = source_record(code_to_fid.get(code)) or {}
    name, stat = get_str(effect, 'FULL'), ATTRIBUTE_NAMES.get(stat) or SKILL_NAMES.get(stat)
    return variant_name(name, stat) if name and stat and is_derived(code, effect) else name


def get_mgef_formid(code: str, effect_av: int = -1) -> int:
    """One effect's per-actor-value variant, else its base MGEF."""
    return _av_variants.get((code, effect_av)) or code_to_fid.get(code, 0)


# ---------------------------------------------------------------------------
# Script-effect variants
# ---------------------------------------------------------------------------

def build_seff_variants(mgef_records: list, effect_records: list, writer,
                        fid_to_edid: dict = None) -> int:
    """Emit one Script-archetype MGEF per distinct (TES4 script, range); returns the count.

    TES4 names a script effect's script on each item's effect entry, Skyrim on
    the MGEF, so each distinct script needs its own record.
    """
    from ..base.object_scripts import get_magic_effect_vmad

    _seff_variants.clear()
    seff = next((r for r in mgef_records if get_str(r, 'EditorID') == 'SEFF'), None)
    if writer is None or seff is None:
        return 0
    wanted = sorted({(get_str(rec, f'ScriptEffect[{i}].FormID'),
                      get_str(rec, f'Effect[{i}].Type'))
                     for rec in effect_records
                     for i in range(get_int(rec, 'EffectCount'))
                     if get_str(rec, f'Effect[{i}].EFID') == 'SEFF'
                     and get_str(rec, f'ScriptEffect[{i}].FormID')})
    fid_to_edid = fid_to_edid or {}
    full = get_str(seff, 'FULL')
    written = 0
    for scpt, etype in wanted:
        vmad = get_magic_effect_vmad(scpt)
        if not vmad:
            continue
        data = bytearray(build_data(seff, 'SEFF', A_SCRIPT, AV_NONE, 0))
        fit_delivery(data, 1, RANGE_DELIVERY.get(etype, 0))
        edid = f'TES4SEFF{fid_to_edid.get(scpt, scpt)}{etype or "Self"}'
        fid = generated_formid(writer, 'MGEF', edid, 'MGEF_SEFF', (scpt, etype))
        head = vmad + (pack_string_subrecord('FULL', full) if full else b'')
        head += pack_formid_subrecord('MDOB', menu_display_object(data))
        _emit(writer, fid, edid, head, bytes(data),
              sound_set(seff), seff, code_to_fid.get('SEFF', 0))
        _seff_variants[(scpt, etype)] = fid
        written += 1
    return written


def get_seff_variant(scpt_fid: str, effect_type: str) -> int:
    """FormID of the Script MGEF carrying one effect's script (0 if none)."""
    return _seff_variants.get((scpt_fid, effect_type), 0)


# ---------------------------------------------------------------------------
# Scripted bound items
# ---------------------------------------------------------------------------

BOUND_ITEM_SCRIPT = 'TES4_BoundItemEffect'

#: TES4 spell types the engine applies rather than casts: 3 Lesser Power, 4 Ability.
UNCASTABLE_SPELL_TYPES = frozenset({3, 4})

#: WEAP DNAM Flags of every vanilla bound weapon: Can't Drop and Non-Playable.
_BOUND_WEAPON_FLAGS = 0x08 | 0x80
#: WEAP DNAM Flags2 Bound Weapon, by which the engine takes the weapon back when its effect ends.
_BOUND_WEAPON_FLAGS2 = 0x2000

#: {FormID: WEAP export record} of the weapons this plugin's effects, or its masters', conjure on a cast.
_conjured_weapons: dict = {}


def index_conjured_weapons(mgef_records: list, effect_records: list, weapons: dict) -> int:
    """Record the weapon, out of `weapons` ({FormID: record}), of each bound effect something casts; returns the count.

    A weapon only an ability holds out is a real one, which its script takes back.
    See: docs/commentary/tes5_import_magic.md#bound-items
    """
    cast = {get_str(rec, f'Effect[{i}].EFID') for rec in effect_records
            if rec.get('Signature') != 'SPEL' or get_int(rec, 'SPIT.Type') not in UNCASTABLE_SPELL_TYPES
            for i in range(get_int(rec, 'EffectCount'))}
    _conjured_weapons.clear()
    for rec in mgef_records:
        code, item = get_str(rec, 'EditorID'), get_formid(rec, 'DATA.AssocItem')
        if code in cast and known_sigs.get(item) == 'WEAP' and get_archetype(code, rec) == A_BOUND_WEAPON:
            _conjured_weapons[item] = weapons.get(item, {})
    return len(_conjured_weapons)


def bound_weapon_flags(weapon_fid: int) -> tuple:
    """The DNAM (Flags, Flags2) a conjured weapon carries; zeros for any other."""
    return (_BOUND_WEAPON_FLAGS, _BOUND_WEAPON_FLAGS2) if weapon_fid in _conjured_weapons else (0, 0)


def conjured_weapon(weapon_fid: int) -> dict:
    """The export record of a weapon a cast conjures; empty for any other."""
    return _conjured_weapons.get(weapon_fid) or {}


def bound_item_assoc(mgef_fid: int) -> int:
    """Output WEAP/ARMO an emitted bound-item MGEF equips (0 if not one)."""
    src = _parts_of(mgef_fid)
    if src is None or struct.unpack_from('<I', src[2], O_ARCHETYPE)[0] != A_BOUND_WEAPON:
        return 0
    return struct.unpack_from('<I', src[2], O_ASSOC_ITEM)[0]


def bound_assoc_is_armor(mgef_fid: int) -> bool:
    """True when a bound effect equips armor, which archetype 17 cannot."""
    assoc = bound_item_assoc(mgef_fid)
    return (master_signature(assoc) or known_sigs.get(assoc)) in ('ARMO', 'CLOT')


def bound_script_variant(mgef_fid: int, assoc_item: int, writer, held: int = 0) -> int:
    """FormID of the Script clone of a bound effect carrying TES4_BoundItemEffect (0 if impossible).

    It hands out `held`, or else the effect's own `assoc_item`.

    Skyrim has no bound armor and archetype 17 fires only on a cast, so bound
    armor, and any bound item on an ability or lesser power, runs as a script.
    See: docs/commentary/tes5_import_magic.md#bound-items
    """
    from script_convert.pipeline import build_vmad_object_script

    src = _parts_of(mgef_fid)
    if not mgef_fid or not assoc_item or src is None:
        return 0

    def patch(data):
        """Script archetype, no Assoc. Item, Fire and Forget on Self."""
        struct.pack_into('<I', data, O_ARCHETYPE, A_SCRIPT)
        struct.pack_into('<I', data, O_ASSOC_ITEM, 0)
        fit_delivery(data, 1, 0)

    vmad = pack_subrecord('VMAD', build_vmad_object_script(
        BOUND_ITEM_SCRIPT, {'BoundItem': held or assoc_item}))
    return clone(mgef_fid, 'MGEF_BOUND', (mgef_fid, assoc_item),
                 f'TES4{src[0]}Scripted', patch, writer, head=vmad + src[1])


# ---------------------------------------------------------------------------
# Effects the export scripted itself
# ---------------------------------------------------------------------------

def authored_effect(rec: dict, index: int, writer, cast: int = 1) -> int:
    """A Script-archetype MGEF (fire and forget, self) for effect `index` of `rec` when the export gave it its own
    Papyrus script (`Effect[i].Papyrus.*`, an ActiveMagicEffect), or it is one of RUNTIME_EFFECTS, which has none
    and is one record for each casting type `cast`, or a race's pace; 0 otherwise.

    See: docs/commentary/script_convert.md#export-papyrus
    """
    from ..base.object_scripts import authored_vmad

    if writer is not None and get_str(rec, f'Effect[{index}].EFID') == PACE_EFFECT:
        return _pace_effect(writer)
    vmad = authored_vmad(rec, prefix=f'Effect[{index}].')
    effect = get_str(rec, f'Effect[{index}].EFID')
    if writer is None or not (vmad or effect in RUNTIME_EFFECTS):
        return 0
    if effect in RUNTIME_EFFECTS:
        return _runtime_effect(writer, effect, cast)
    return script_effect(writer, f'{get_str(rec, "EditorID")}Effect{index}', (get_str(rec, 'FormID'), index), vmad,
                         get_str(rec, 'FULL'))


def script_effect(writer, edid: str, key, vmad: bytes, full: str, delivery: int = 0, family: int = 0) -> int:
    """A fire and forget Script-archetype MGEF of the converter's own, written on first use: its script `vmad`, its name
    and the family keyword `family` it carries."""
    fid = generated_formid(writer, 'MGEF', edid, 'MGEF_AUTHORED', key)
    with _lock:
        if fid not in _parts:
            data = bytearray(build_data({}, '', A_SCRIPT, AV_NONE, 0))
            fit_delivery(data, 1, delivery)
            head = vmad + (pack_string_subrecord('FULL', full) if full else b'')
            head += pack_formid_subrecord('MDOB', menu_display_object(data))
            if family:
                MGEF_FAMILY_KEYWORDS[fid] = family
            _emit(writer, fid, edid, head, bytes(data), rec={}, family=fid)
    return fid


def _runtime_effect(writer, effect: str, cast: int) -> int:
    """One of RUNTIME_EFFECTS for owners of casting type `cast`: Constant (worn), else Fire and Forget (drunk)."""
    worn, (_, name, text) = cast == 0, RUNTIME_EFFECTS[effect]
    edid = _delivery_editor_id(effect, _CAST_NAMES[0], _DELIVERY_NAMES[0], '') if worn else effect
    fid = generated_formid(writer, 'MGEF', edid, 'MGEF_AUTHORED', edid)
    with _lock:
        if fid not in _parts:
            data = bytearray(build_data({}, '', A_SCRIPT, AV_NONE, 0))
            fit_delivery(data, int(not worn), 0)
            head = pack_string_subrecord('FULL', name) + pack_formid_subrecord('MDOB', menu_display_object(data))
            text += '.' if worn else ' for <dur> seconds.'
            _emit(writer, fid, edid, head, bytes(data), pack_string_subrecord('DNAM', text), rec={})
    return fid


def _pace_effect(writer) -> int:
    """The constant effect behind PACE_EFFECT, out of sight and undone when its ability is taken away."""
    fid = generated_formid(writer, 'MGEF', PACE_EFFECT, 'MGEF_AUTHORED', PACE_EFFECT)
    with _lock:
        if fid not in _parts:
            data = bytearray(build_data({}, '', A_PEAK_VALUE_MODIFIER, AV_SPEED_MULT, 0))
            struct.pack_into('<I', data, O_FLAGS, F_RECOVER | F_HIDE_IN_UI)
            fit_delivery(data, 0, 0)
            head = pack_string_subrecord('FULL', 'Pace') + pack_formid_subrecord('MDOB', menu_display_object(data))
            _emit(writer, fid, PACE_EFFECT, head, bytes(data), rec={})
    return fid
