"""Morrowind magic effect -> TES5 archetype and actor value.

TES3's 143 engine-fixed effects are keyed by index, not by the four-character
code the Oblivion tables use, so the mapping lives here rather than in
`magic.EFFECT_ARCHETYPES`.  Nothing in this module is reachable from the
Oblivion path: `magic.convert_MGEF` consults it only for a record carrying
`MorrowindEffectIndex`.

Most land on a native Skyrim archetype.  The rest carry NATIVE_NONE: the
teleports, SwiftSwim, Levitate, SlowFall and Sanctuary are script-less Script effects
MorrowindRuntime acts on, reading their magnitude from the active-effect list,
and the others convert as an inert Value Modifier until the runtime carries
them.  No effect parks its state on a vanilla actor value.

See: docs/commentary/tes5_import_magic.md#morrowind-effects
See: docs/commentary/tes5_import_magic.md#runtime-effects-read-the-active-effect-list
"""

import struct

from ..base.conditions import FUNC_GET_FACTION_RANK, FUNC_IS_ACTOR, build_ctda
from ..base.owned_records import (FACTION_HIDDEN, FALL_DAMAGE_ENTRY, adopt_or_write,
                                  hidden_perk, multiply_entry, owner_row)
from ..base.text_reader import get_int
from ..base.writer import pack_record, pack_string_subrecord, pack_subrecord
from .magic import (AV_ABSORB_CHANCE, AV_AGGRESSION, AV_CONFIDENCE, A_ABSORB, A_BOUND_WEAPON, A_CALM,
                    A_CURE_DISEASE, A_CURE_PARALYSIS,
                    A_CURE_POISON, A_DEMORALIZE, A_DETECT_LIFE, A_DISPEL,
                    A_FRENZY, A_LIGHT, A_LOCK, A_OPEN, A_PARALYSIS,
                    A_PEAK_VALUE_MODIFIER, A_RALLY, A_SCRIPT, A_SOUL_TRAP,
                    A_SUMMON_CREATURE, A_TELEKINESIS, A_TURN_UNDEAD,
                    A_VALUE_MODIFIER, AV_CARRY_WEIGHT,
                    AV_DAMAGE_RESIST,
                    AV_DETECT_LIFE_RANGE, AV_HEALTH,
                    AV_INVISIBILITY, AV_JUMPING_BONUS, AV_MAGICKA, AV_MAGICKA_RATE_MULT,
                    AV_MELEE_DAMAGE, AV_NIGHT_EYE, AV_NONE, AV_PARALYSIS,
                    AV_POISON_RESIST, AV_RESIST_DISEASE, AV_RESIST_FIRE,
                    AV_RESIST_FROST, AV_RESIST_MAGIC, AV_RESIST_SHOCK,
                    AV_STAMINA, AV_WATER_BREATHING,
                    AV_WATER_WALKING, DERIVE_AV)
from .magic_shield import SHIELD_RESISTS

#: Actor values Skyrim has but the Oblivion tables never needed.
AV_BLINDNESS = 84
AV_MOVEMENT_NOISE = 92

#: An effect Skyrim has no mechanism for; inert until the runtime carries it.
NATIVE_NONE = 'runtime'

#: TES3 MEDT flag -> the TES4 DATA.Flags bit meaning the same thing (AppliedOnce 0x1000 = Recover 0x2).
MW_FLAG_TO_TES4 = (
    (0x00004, 0x00000080),    # NoDuration
    (0x00008, 0x00000100),    # NoMagnitude
    (0x00010, 0x00000005),    # Harmful -> Hostile | Detrimental
    (0x00020, 0x00000400),    # ContinuousVfx -> FX Persist
    (0x00040, 0x00000010),    # CastSelf
    (0x00080, 0x00000020),    # CastTouch
    (0x00100, 0x00000040),    # CastTarget
    (0x00200, 0x00000800),    # AllowSpellmaking
    (0x00400, 0x00001000),    # AllowEnchanting
    (0x00001, 0x00080000),    # TargetSkill -> UseSkill
    (0x00002, 0x00100000),    # TargetAttribute -> UseAttribute
    (0x01000, 0x00000002),
)

#: TES3 effect index -> (TES5 archetype, actor value | DERIVE_AV | NATIVE_NONE).
MW_EFFECT_ARCHETYPES = {
    0: (A_PEAK_VALUE_MODIFIER, AV_WATER_BREATHING),
    2: (A_PEAK_VALUE_MODIFIER, AV_WATER_WALKING),
    3: (A_PEAK_VALUE_MODIFIER, AV_DAMAGE_RESIST),      # Shield
    **{index: (A_PEAK_VALUE_MODIFIER, value) for index, value in SHIELD_RESISTS.items()},
    7: (A_PEAK_VALUE_MODIFIER, AV_CARRY_WEIGHT),       # Burden
    8: (A_PEAK_VALUE_MODIFIER, AV_CARRY_WEIGHT),       # Feather
    9: (A_PEAK_VALUE_MODIFIER, AV_JUMPING_BONUS),
    12: (A_LOCK, AV_NONE),
    13: (A_OPEN, AV_NONE),
    14: (A_VALUE_MODIFIER, AV_HEALTH),            # FireDamage
    15: (A_VALUE_MODIFIER, AV_HEALTH),            # ShockDamage
    16: (A_VALUE_MODIFIER, AV_HEALTH),            # FrostDamage
    17: (A_PEAK_VALUE_MODIFIER, DERIVE_AV),       # DrainAttribute
    18: (A_PEAK_VALUE_MODIFIER, AV_HEALTH),
    19: (A_PEAK_VALUE_MODIFIER, AV_MAGICKA),
    20: (A_PEAK_VALUE_MODIFIER, AV_STAMINA),
    21: (A_PEAK_VALUE_MODIFIER, DERIVE_AV),       # DrainSkill
    22: (A_VALUE_MODIFIER, DERIVE_AV),            # DamageAttribute
    23: (A_VALUE_MODIFIER, AV_HEALTH),
    24: (A_VALUE_MODIFIER, AV_MAGICKA),
    25: (A_VALUE_MODIFIER, AV_STAMINA),
    26: (A_VALUE_MODIFIER, DERIVE_AV),            # DamageSkill
    27: (A_VALUE_MODIFIER, AV_HEALTH),            # Poison
    28: (A_PEAK_VALUE_MODIFIER, AV_RESIST_FIRE),
    29: (A_PEAK_VALUE_MODIFIER, AV_RESIST_FROST),
    30: (A_PEAK_VALUE_MODIFIER, AV_RESIST_SHOCK),
    31: (A_PEAK_VALUE_MODIFIER, AV_RESIST_MAGIC),
    32: (A_PEAK_VALUE_MODIFIER, AV_RESIST_DISEASE),
    33: (A_PEAK_VALUE_MODIFIER, AV_RESIST_DISEASE),
    34: (A_PEAK_VALUE_MODIFIER, AV_RESIST_DISEASE),
    35: (A_PEAK_VALUE_MODIFIER, AV_POISON_RESIST),
    36: (A_PEAK_VALUE_MODIFIER, AV_DAMAGE_RESIST),
    39: (A_PEAK_VALUE_MODIFIER, AV_INVISIBILITY),
    40: (A_PEAK_VALUE_MODIFIER, AV_INVISIBILITY),  # Chameleon
    41: (A_LIGHT, AV_NONE),
    43: (A_PEAK_VALUE_MODIFIER, AV_NIGHT_EYE),
    44: (A_CALM, AV_AGGRESSION),                        # Charm
    45: (A_PARALYSIS, AV_PARALYSIS),
    46: (A_PEAK_VALUE_MODIFIER, AV_MAGICKA),      # Silence
    47: (A_PEAK_VALUE_MODIFIER, AV_BLINDNESS),
    48: (A_PEAK_VALUE_MODIFIER, AV_MOVEMENT_NOISE),  # Sound
    49: (A_CALM, AV_AGGRESSION),
    50: (A_CALM, AV_AGGRESSION),
    51: (A_FRENZY, AV_AGGRESSION),
    52: (A_FRENZY, AV_AGGRESSION),
    53: (A_DEMORALIZE, AV_CONFIDENCE),
    54: (A_DEMORALIZE, AV_CONFIDENCE),
    55: (A_RALLY, AV_CONFIDENCE),
    56: (A_RALLY, AV_CONFIDENCE),
    57: (A_DISPEL, AV_NONE),
    58: (A_SOUL_TRAP, AV_NONE),
    59: (A_TELEKINESIS, AV_NONE),
    64: (A_DETECT_LIFE, AV_DETECT_LIFE_RANGE),
    67: (A_PEAK_VALUE_MODIFIER, AV_ABSORB_CHANCE),
    68: (A_PEAK_VALUE_MODIFIER, AV_RESIST_MAGIC),
    69: (A_CURE_DISEASE, AV_NONE),
    70: (A_CURE_DISEASE, AV_NONE),
    71: (A_CURE_DISEASE, AV_NONE),
    72: (A_CURE_POISON, AV_NONE),
    73: (A_CURE_PARALYSIS, AV_NONE),
    74: (A_VALUE_MODIFIER, DERIVE_AV),            # RestoreAttribute
    75: (A_VALUE_MODIFIER, AV_HEALTH),
    76: (A_VALUE_MODIFIER, AV_MAGICKA),
    77: (A_VALUE_MODIFIER, AV_STAMINA),
    78: (A_VALUE_MODIFIER, DERIVE_AV),            # RestoreSkill
    79: (A_PEAK_VALUE_MODIFIER, DERIVE_AV),       # FortifyAttribute
    80: (A_PEAK_VALUE_MODIFIER, AV_HEALTH),
    81: (A_PEAK_VALUE_MODIFIER, AV_MAGICKA),
    82: (A_PEAK_VALUE_MODIFIER, AV_STAMINA),
    83: (A_PEAK_VALUE_MODIFIER, DERIVE_AV),       # FortifySkill
    84: (A_PEAK_VALUE_MODIFIER, AV_MAGICKA),      # FortifyMagickaMultiplier
    85: (A_ABSORB, DERIVE_AV),                    # AbsorbAttribute
    86: (A_ABSORB, AV_HEALTH),
    87: (A_ABSORB, AV_MAGICKA),
    88: (A_ABSORB, AV_STAMINA),
    89: (A_ABSORB, DERIVE_AV),                    # AbsorbSkill
    90: (A_PEAK_VALUE_MODIFIER, AV_RESIST_FIRE),
    91: (A_PEAK_VALUE_MODIFIER, AV_RESIST_FROST),
    92: (A_PEAK_VALUE_MODIFIER, AV_RESIST_SHOCK),
    93: (A_PEAK_VALUE_MODIFIER, AV_RESIST_MAGIC),
    94: (A_PEAK_VALUE_MODIFIER, AV_RESIST_DISEASE),
    95: (A_PEAK_VALUE_MODIFIER, AV_RESIST_DISEASE),
    96: (A_PEAK_VALUE_MODIFIER, AV_RESIST_DISEASE),
    97: (A_PEAK_VALUE_MODIFIER, AV_POISON_RESIST),
    98: (A_PEAK_VALUE_MODIFIER, AV_DAMAGE_RESIST),
    99: (A_SCRIPT, AV_NONE),
    100: (A_DISPEL, AV_NONE),                     # RemoveCurse
    101: (A_TURN_UNDEAD, AV_CONFIDENCE),
    117: (A_PEAK_VALUE_MODIFIER, AV_MELEE_DAMAGE),
    118: (A_SCRIPT, AV_NONE),           # CommandCreatures
    119: (A_SCRIPT, AV_NONE),           # CommandHumanoids
    132: (A_SCRIPT, AV_NONE),      # Corpus
    133: (A_SCRIPT, AV_NONE),      # Vampirism
    135: (A_VALUE_MODIFIER, AV_HEALTH),           # SunDamage
    136: (A_PEAK_VALUE_MODIFIER, AV_MAGICKA_RATE_MULT),  # StuntedMagicka
}

#: Summon indices, whose Assoc. Item is the creature the engine conjures.
MW_SUMMONS = tuple(range(102, 117)) + (134, 137, 138, 139, 140, 141, 142)

#: Bound weapon indices; Skyrim equips the WEAP named as the Assoc. Item.
MW_BOUND_WEAPONS = tuple(range(120, 126))

#: Bound armor indices; Skyrim has none, so these need the scripted stand-in.
MW_BOUND_ARMOR = tuple(range(127, 132))

#: Mark, Recall, Divine and Almsivi Intervention: script-less Script effects MorrowindRuntime acts on.
MW_TELEPORTS = (60, 61, 62, 63)

#: SwiftSwim, Levitate, SlowFall, Sanctuary: script-less Script effects whose magnitude MorrowindRuntime reads.
MW_SWIFT_SWIM, MW_LEVITATE, MW_SLOW_FALL, MW_SANCTUARY = 1, 10, 11, 42

#: Cure Common/Blight/Corprus Disease, Remove Curse: Skyrim's cure takes every disease; the runtime purges by class.
MW_CURES = (69, 70, 71, 100)

#: Disintegrate Weapon and Armor and ExtraSpell, which act on what the target has on; Detect Enchantment and Key.
MW_WEAR_EFFECTS, MW_DETECTS = (37, 38, 126), (65, 66)

#: Every NATIVE_NONE effect MorrowindRuntime carries: add one via morrowind_runtime.md#adding-a-runtime-effect.
MW_RUNTIME_EFFECTS = frozenset(MW_TELEPORTS + MW_CURES + MW_WEAR_EFFECTS + MW_DETECTS
                               + (MW_SWIFT_SWIM, MW_LEVITATE, MW_SLOW_FALL, MW_SANCTUARY))

#: The runtime-carried effects read off the active-effect list: Skyrim never lists one of 0 seconds.
MW_LASTING_EFFECTS = MW_RUNTIME_EFFECTS - frozenset(MW_TELEPORTS + MW_CURES)

#: Jump: kept on JumpingBonus, and listed for MorrowindRuntime, which raises the jump height by it.
MW_JUMP = 9

#: Runtime effects an export may name: EFID -> (runtime index, name, menu text); TESJumpHeight's magnitude is a percent.
RUNTIME_EFFECTS = {'TESJumpHeight': (1000, 'Leaping', 'Jump <mag>% as high'),
                   'TESSlowFall': (MW_SLOW_FALL, 'Slowfalling', 'Fall slowly and land unhurt')}

#: Drain and Fortify Skill on Acrobatics (TES3 skill 20, TES4 actor value 26): listed for the jump height too.
MW_ACROBATICS_EFFECTS = (21, 83)
MW_ACROBATICS, TES4_ACROBATICS = 20, 26

#: Drain, Damage, Restore, Fortify, Absorb Attribute: script effects MorrowindRuntime sums per attribute.
MW_ATTRIBUTE_EFFECTS = frozenset((17, 22, 74, 79, 85))

#: TES3 attribute indices 0..7, Oblivion's eight.
_MW_ATTRIBUTES = range(8)

#: TES4's attribute effect codes -> the TES3 effect MorrowindRuntime runs them as (same per-second rules).
TES4_ATTRIBUTE_EFFECTS = {'DRAT': 17, 'DGAT': 22, 'REAT': 74, 'FOAT': 79, 'ABAT': 85}

MW_EFFECT_ARCHETYPES.update(
    {index: (A_SCRIPT, NATIVE_NONE) for index in MW_RUNTIME_EFFECTS})
MW_EFFECT_ARCHETYPES.update(
    {index: (A_SUMMON_CREATURE, AV_NONE) for index in MW_SUMMONS})
MW_EFFECT_ARCHETYPES.update(
    {index: (A_BOUND_WEAPON, AV_NONE)
     for index in MW_BOUND_WEAPONS + MW_BOUND_ARMOR})

#: Limits an attribute effect to actors. See: docs/commentary/tes5_import_magic.md#attribute-effects-skip-scenery
ACTORS_ONLY = pack_subrecord('CTDA', build_ctda(FUNC_IS_ACTOR))

#: CTDA function GetRandomPercent.
FUNC_GET_RANDOM_PERCENT = 77

#: CTDA comparison bits: less-than.
_OP_LT = 0x80

#: PERK entry point 36 Mod Incoming Damage, function 3 Multiply Value, 3 condition tabs (vanilla DeftMovement).
_INCOMING_DAMAGE = bytes((36, 3, 3))

#: A Sanctuary this strong or stronger dodges every hit (OpenMW caps it at 100).
SANCTUARY_CAP = 100

#: The conversion-owned FACT whose rank MorrowindRuntime keeps at an actor's summed Sanctuary.
SANCTUARY_FACTION = 'MWSanctuaryFaction'

def _dodge_entry(faction: int, chance: int) -> bytes:
    """Zeroes a weapon hit `chance`% of the time on an owner ranked `chance` in `faction`.

    One entry per rank, the only way a random roll can follow a magnitude:
    each tests its own rank, then rolls.
    See: docs/commentary/tes5_import_magic.md#runtime-effects-read-the-active-effect-list
    """
    conditions = pack_subrecord('CTDA', build_ctda(
        FUNC_GET_FACTION_RANK, param1=faction, comp_value=float(chance)))
    if chance < SANCTUARY_CAP:
        conditions += pack_subrecord('CTDA', build_ctda(
            FUNC_GET_RANDOM_PERCENT, comp_value=float(chance), operator=_OP_LT))
    return multiply_entry(_INCOMING_DAMAGE, conditions)


def sanctuary_entries(faction: int) -> bytes:
    """Every Sanctuary rank from 1 to the cap, each rolling its own chance."""
    return b''.join(_dodge_entry(faction, chance) for chance in range(1, SANCTUARY_CAP + 1))


#: TES3 index -> (EditorID, entries given the Sanctuary faction) of the PERK its MGEF applies while it lasts.
MW_EFFECT_PERKS = {
    MW_SLOW_FALL: ('MWSlowFallPerk', lambda _faction: FALL_DAMAGE_ENTRY),
    MW_SANCTUARY: ('MWSanctuaryPerk', sanctuary_entries),
}

#: TES3 index -> the PERK FormID the plugin being converted applies for it.
_effect_perks: dict = {}

#: The output FormID of the Sanctuary faction the plugin being converted uses, once registered.
_sanctuary_faction: list = []


def _faction_record(fid: int) -> bytes:
    """The hidden, rankless FACT only MorrowindRuntime puts actors in."""
    subs = pack_string_subrecord('EDID', SANCTUARY_FACTION)
    subs += pack_subrecord('DATA', struct.pack('<I', FACTION_HIDDEN))
    return pack_record('FACT', fid, 0, subs)


def register_effect_perks(writer, master_index=None) -> int:
    """Adopt each effect perk and the Sanctuary faction a master has, else write them; returns how many were written."""
    _effect_perks.clear()
    faction, written = adopt_or_write(writer, master_index, 'FACT', SANCTUARY_FACTION,
                                       _faction_record)
    _sanctuary_faction[:] = [faction]
    for index, (edid, entries) in sorted(MW_EFFECT_PERKS.items()):
        fid, wrote = adopt_or_write(
            writer, master_index, 'PERK', edid,
            lambda new, edid=edid, entries=entries: hidden_perk(new, edid, entries(faction)))
        written += wrote
        _effect_perks[index] = fid
    return written


def effect_form_rows(plugin: str, masters: list) -> list:
    """`sanctuary=plugin|FormID` naming the Sanctuary faction, for MorrowindRuntime."""
    if not _sanctuary_faction:
        return []
    return [owner_row('sanctuary', _sanctuary_faction[0], plugin, masters)]


def mw_effect_perk(index: int) -> int:
    """The PERK FormID this TES3 effect applies, or 0."""
    return _effect_perks.get(index, 0)


def is_morrowind_effect(rec: dict) -> bool:
    """Whether this MGEF record came from a Morrowind export."""
    return bool(rec.get('MorrowindEffectIndex'))


def mw_archetype(index: int) -> int:
    """TES5 archetype for one TES3 effect index (Value Modifier if unknown)."""
    if index in MW_ATTRIBUTE_EFFECTS:
        return A_SCRIPT
    entry = MW_EFFECT_ARCHETYPES.get(index)
    return entry[0] if entry else A_VALUE_MODIFIER


def mw_attribute_variant(index: int, effect_av: int) -> bool:
    """Whether an effect is a runtime attribute effect: one MGEF per attribute.

    See: docs/commentary/morrowind_runtime.md#attribute-effects
    """
    return index in MW_ATTRIBUTE_EFFECTS and effect_av in _MW_ATTRIBUTES


def runtime_attribute_index(index: int, code: str, effect_av: int) -> int:
    """The runtime's TES3 attribute effect for a MW `index` or TES4 `code`, else -1.

    See: docs/commentary/morrowind_runtime.md#tes4-attribute-magic
    """
    if index >= 0:
        return index if mw_attribute_variant(index, effect_av) else -1
    return TES4_ATTRIBUTE_EFFECTS.get(code, -1) if effect_av in _MW_ATTRIBUTES else -1


def mw_actor_value(index: int, effect_av: int) -> int:
    """TES5 actor value for one effect instance.

    `effect_av` is the per-effect ActorValue the export wrote, already in the
    TES4 index space, so the shared attribute and skill tables apply.  An
    effect the runtime will own has no actor value of its own.
    """
    from .magic import ATTRIBUTE_TO_AV, SKILL_TO_AV

    entry = MW_EFFECT_ARCHETYPES.get(index)
    if entry is None or index in MW_ATTRIBUTE_EFFECTS:
        return AV_NONE
    value = entry[1]
    if value == NATIVE_NONE:
        return AV_NONE
    if value != DERIVE_AV:
        return value
    if effect_av is None or effect_av < 0:
        return AV_NONE
    if effect_av >= 12:
        return SKILL_TO_AV.get(effect_av, AV_NONE)
    return ATTRIBUTE_TO_AV.get(effect_av, AV_NONE)


def mw_converts(index: int, effect_av: int) -> bool:
    """Whether one effect instance lands on a working effect: a Skyrim archetype
    with an actor value where it needs one, or one MorrowindRuntime acts on."""
    entry = MW_EFFECT_ARCHETYPES.get(index)
    if entry is None:
        return False
    if entry[1] == NATIVE_NONE:
        return index in MW_RUNTIME_EFFECTS
    if index in MW_ATTRIBUTE_EFFECTS:
        return mw_attribute_variant(index, effect_av)
    return entry[1] != DERIVE_AV or mw_actor_value(index, effect_av) != AV_NONE


def mw_needs_runtime(index: int) -> bool:
    """Whether this effect has no Skyrim mechanism and awaits the runtime."""
    entry = MW_EFFECT_ARCHETYPES.get(index)
    return index in MW_ATTRIBUTE_EFFECTS or (bool(entry) and entry[1] == NATIVE_NONE)


def mw_duration(rec: dict, i: int, cast: int) -> int:
    """Effect slot `i`'s seconds: at least 1, as Morrowind gives it, for a cast (`cast` not 0) the runtime watches."""
    seconds = get_int(rec, f'Effect[{i}].Duration')
    index = get_int(rec, f'Effect[{i}].MorrowindIndex', -1)
    return max(seconds, 1) if cast and index in MW_LASTING_EFFECTS else seconds


def mw_tes4_flags(mw_flags: int) -> int:
    """TES3 MEDT flags rewritten into the TES4 DATA.Flags layout.

    Every downstream reader speaks TES4 bits, so a Morrowind effect is
    translated once here rather than teaching each of them a second
    vocabulary.  The layouts diverge from the range bits onward: without
    this, TES3 CastTarget (0x100) reads as TES4 NoMagnitude and every
    effect converts as Self.
    """
    out = 0
    for mw_bit, tes4_bit in MW_FLAG_TO_TES4:
        if mw_flags & mw_bit:
            out |= tes4_bit
    return out
