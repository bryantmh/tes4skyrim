"""TES4 attributes and kept skills in converted scripts.

The player's attributes live in the TES4Player<Attribute> globals that
MorrowindRuntime keeps. Every other actor's attributes and kept skills are its
rank in a stat faction (`tes5_import.actors.stat_factions`). `TES4_Attributes`
decides at run time, since a reference variable can hold the player.

See: docs/commentary/morrowind_runtime.md#npc-attributes
"""

from script_convert.command_rows import ACTOR_VALUE_READ_FUNCTIONS
from tes5_import.actors.karma_falloutnv import KARMA_FACTION, KARMA_FLOOR, KARMA_GLOBAL, KARMA_STEP
from tes5_import.actors.radiation_falloutnv import RADS_GLOBAL, RESIST_GLOBAL
from tes5_import.actors.special_falloutnv import SPECIAL_NAMES, SPECIAL_SCALE
from tes5_import.actors.stat_factions import (FALLOUT_SKILL_AVS, KEPT_SKILLS, STAT_FACTIONS,
                                              skill_faction_edid)
from tes5_import.base.owned_records import PLAYER_ATTRIBUTE_GLOBALS, TES4_ATTRIBUTE_NAMES
from tes5_import.dialogue.say_topics import PLAYER_TOKENS

#: TES4 attribute (lowercase) -> the global MorrowindRuntime keeps the player's in.
_PLAYER_ATTRIBUTE_GLOBALS = {name.lower(): edid for name, edid
                             in zip(TES4_ATTRIBUTE_NAMES, PLAYER_ATTRIBUTE_GLOBALS)}

#: TES4 attribute or kept skill (lowercase) -> its stat faction's EditorID.
_STAT_FACTIONS = {name.lower(): STAT_FACTIONS[av] for av, name
                  in (*enumerate(TES4_ATTRIBUTE_NAMES), *KEPT_SKILLS.items())}

#: The kept skills, lowercase.
KEPT_SKILL_NAMES = frozenset(name.lower() for name in KEPT_SKILLS.values())

#: FO3/FNV actor-value name (lowercase) -> the custom skill it reads.
CUSTOM_SKILL_NAMES = {'bigguns': FALLOUT_SKILL_AVS[33], 'energyweapons': FALLOUT_SKILL_AVS[34],
                      'explosives': FALLOUT_SKILL_AVS[35], 'science': FALLOUT_SKILL_AVS[40],
                      'medicine': FALLOUT_SKILL_AVS[37],
                      'guns': FALLOUT_SKILL_AVS[41], 'smallguns': FALLOUT_SKILL_AVS[41]}


def actor_subject(ref: str, extends: str) -> str:
    """The subject as an Actor expression: `ref`, `Self`, or `(Self as Actor)`."""
    if ref != 'Self' or extends == 'Actor':
        return ref
    return '(Self as Actor)'


def _stat_expr(call, modding: bool, kind: str, args: list, scale: int = 1) -> 'str | None':
    """`TES4_Attributes.<Read|Write|Modify><kind>(args[, value])`, or None for a write with no value;
    with `scale`, a read is the stat over it rounded down and a written value is times it."""
    if call.name in ACTOR_VALUE_READ_FUNCTIONS:
        read = f'TES4_Attributes.Read{kind}({", ".join(args)})'
        return read if scale == 1 else f'Math.Floor({read} / {scale}.0)'
    if len(call) < 2:
        return None
    verb = 'Modify' if modding else 'Write'
    value = call.arg(1) if scale == 1 else f'({call.arg(1)}) * {scale}'
    return f'TES4_Attributes.{verb}{kind}({", ".join(args)}, {value})'


def _subject_and_faction(ctx, call, raw: str) -> list:
    """[subject, stat faction property] for another actor's stat."""
    faction = _STAT_FACTIONS[raw.lower()]
    ctx.sc.property_refs[faction] = 'Faction'
    ref = ctx._resolve_self_ref(call.ref, call.extends, actor_func=True)
    return [actor_subject(ref, call.extends), faction]


def push_force(ctx, target: str, force: str) -> str:
    """TES4 PushActorAway's `force` on `target` (an Actor expression) as Skyrim's.

    See: docs/commentary/script_convert.md#a-push-is-a-knockback-speed
    """
    faction, edid = _STAT_FACTIONS['agility'], _PLAYER_ATTRIBUTE_GLOBALS['agility']
    ctx.sc.property_refs.update({faction: 'Faction', edid: 'GlobalVariable'})
    return f'TES4_Attributes.PushForce({target}, {force}, {faction}, {edid})'


def attribute_call(ctx, call, raw: str, modding: bool, scale: int = 1) -> 'str | None':
    """A TES4 attribute read or write: the player's global, any other actor's stat
    faction rank, on a scale `scale` times coarser; None for a name that is no TES4 attribute.

    See: docs/commentary/script_convert.md#player-attributes
    """
    edid = _PLAYER_ATTRIBUTE_GLOBALS.get(raw.lower())
    if not edid:
        return None
    ctx.sc.property_refs[edid] = 'GlobalVariable'
    if (call.ref or '').lower() in PLAYER_TOKENS:
        return _stat_expr(call, modding, '', [edid], scale)
    return _stat_expr(call, modding, 'Actor', _subject_and_faction(ctx, call, raw) + [edid], scale)


def special_call(ctx, call, raw: str, modding: bool) -> 'str | None':
    """A FO3/FNV script's SPECIAL as its attribute, on Fallout's 1-10 scale; else None.
    See: docs/plans/character_sheet.md#special
    """
    name = SPECIAL_NAMES.get(raw.lower()) if ctx.fallout_source else None
    return attribute_call(ctx, call, name, modding, SPECIAL_SCALE) if name else None


def custom_skill_call(ctx, call, raw: str, modding: bool, player_only: bool) -> 'str | None':
    """A FO3/FNV custom skill (Guns, Science, Medicine...) as any actor's stat
    faction rank, the player's included; None for any other name.

    See: docs/commentary/tes_runtime_custom_skills.md#design
    """
    skill = CUSTOM_SKILL_NAMES.get(raw.lower())
    if not skill:
        return None
    faction = skill_faction_edid(skill)
    ctx.sc.property_refs[faction] = 'Faction'
    subject = ('Game.GetPlayer()' if player_only else
               actor_subject(ctx._resolve_self_ref(call.ref, call.extends, actor_func=True), call.extends))
    return _stat_expr(call, modding, 'CustomSkill', [subject, faction])


def karma_call(ctx, call, raw: str, modding: bool, player_only: bool) -> 'str | None':
    """FO3/FNV Karma: the player's TES4Karma global, any other actor's TES4KarmaRank
    rank scaled back to karma; None for any other name or a write with no value.

    See: docs/commentary/tes_runtime_karma.md#scripts
    """
    if raw.lower() != 'karma':
        return None
    read = call.name in ACTOR_VALUE_READ_FUNCTIONS
    if not read and len(call) < 2:
        return None
    if player_only or (call.ref or '').lower() in PLAYER_TOKENS:
        ctx.sc.property_refs[KARMA_GLOBAL] = 'GlobalVariable'
        if read:
            return f'{KARMA_GLOBAL}.GetValue()'
        return f'{KARMA_GLOBAL}.{"Mod" if modding else "SetValue"}({call.arg(1)})'
    ctx.sc.property_refs[KARMA_FACTION] = 'Faction'
    subject = actor_subject(ctx._resolve_self_ref(call.ref, call.extends, actor_func=True), call.extends)
    if read:
        return f'(TES4_Attributes.ReadCustomSkill({subject}, {KARMA_FACTION}) * {KARMA_STEP} - {-KARMA_FLOOR})'
    value = (f'({call.arg(1)}) / {KARMA_STEP}' if modding
             else f'(({call.arg(1)}) + {-KARMA_FLOOR}) / {KARMA_STEP}')
    return f'TES4_Attributes.{"Modify" if modding else "Write"}CustomSkill({subject}, {KARMA_FACTION}, {value})'


#: FO3/FNV radiation actor value (lowercase) -> the player's global holding it.
_RADIATION_GLOBALS = {'radiationrads': RADS_GLOBAL, 'radresist': RESIST_GLOBAL}

#: Papyrus actor-value write -> the sign it moves Rad Level by; Rad Resistance moves the other way on Restore/Damage.
_RADIATION_SIGNS = {'RestoreActorValue': -1, 'DamageActorValue': 1, 'ModActorValue': 1}


def radiation_call(ctx, call, raw: str, papyrus: str) -> 'str | None':
    """FO3/FNV Rad Level or Rad Resistance of the player (or the script's own subject) as its global;
    None for another actor's, any other name, or a write with no value.

    See: docs/commentary/tes_runtime_radiation.md#scripts-and-conditions
    """
    edid = _RADIATION_GLOBALS.get(raw.lower())
    ref = (call.ref or '').lower()
    if not edid or (ref and ref not in PLAYER_TOKENS):
        return None
    ctx.sc.property_refs[edid] = 'GlobalVariable'
    if call.name in ACTOR_VALUE_READ_FUNCTIONS:
        return f'{edid}.GetValue()'
    if len(call) < 2:
        return None
    sign = _RADIATION_SIGNS.get(papyrus)
    if sign is None:
        return f'{edid}.SetValue({call.arg(1)})'
    if edid == RESIST_GLOBAL and papyrus != 'ModActorValue':
        sign = -sign
    return f'{edid}.Mod({"-" if sign < 0 else ""}({call.arg(1)}))'


def kept_skill_call(ctx, call, raw: str, modding: bool, player_av: str) -> 'str | None':
    """Another actor's kept skill through its stat faction; None for the player,
    whose kept skills still read `player_av`, or for any other skill."""
    if raw.lower() not in KEPT_SKILL_NAMES or (call.ref or '').lower() in PLAYER_TOKENS:
        return None
    return _stat_expr(call, modding, 'Skill',
                      _subject_and_faction(ctx, call, raw) + [f'"{player_av}"'])
