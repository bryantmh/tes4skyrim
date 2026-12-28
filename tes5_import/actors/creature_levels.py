"""A creature's health, magicka, stamina and unarmed damage at its level.

A fixed-level creature's DATA.Health is its whole pool. One that levels with
the player authors its stats PER LEVEL: the base record carries the least of
them and a constant ability adds the rest as the player rises.

See: docs/commentary/tes5_import_actors.md#creature-levels
"""

import math
import struct

from ..base.conditions import player_level_ctda
from ..base.text_reader import get_int
from ..base.writer import (pack_formid_subrecord, pack_obnd, pack_record, pack_string_subrecord,
                           pack_subrecord)
from ..overrides.adoption import generated_formid
from ..record_types.world_falloutnv import is_fallout_source
from .attack_score import PC_LEVEL_OFFSET

#: GMST fNPCHealthLevelBonus (Skyrim.esm): the health an auto-calc actor gains per level above 1.
TES5_HEALTH_LEVEL_BONUS = 5
#: Health per level iAVDhmsLevelUp (10) adds through each creature class's weights: Predator 3/0/3, Bandit Wizard 2/3/0.
_PREDATOR_HEALTH, _CASTER_HEALTH = 5, 4
#: The HealthOffset of a corpse prop, whose authored pool is 0.
_DEAD = -32768
#: The most health the engine can sum for an auto-calc actor: it adds in 16 bits and reads the total back signed.
_MOST_CALCULATED = 32767
#: ACBS.Level for "the player's level x 1.0", the only multiplier a TES4 level offset can become.
_PLAYER_LEVEL = 1000
#: The player levels an ability follows; a creature stops growing at the last.
_PLAYER_LEVELS = range(1, 101)
#: Skyrim.esm AbFortifyHealth, AbFortifyMagickaHighElf, AbFortifyStamina, AbFortifyUnarmedDamage: PeakValueModifiers.
_FORTIFY = (0x000A1A3F, 0x000CDA4B, 0x00091F77, 0x000424E2)
#: Skyrim.esm EitherHand EQUP, as on every vanilla creature ability.
_ETYP_EITHER_HAND = 0x00013F44
#: SPIT spell type Ability; cast type Constant and delivery Self (0) go with it.
_SPELL_TYPE_ABILITY = 4
#: TES4/FO3/FNV fCreatureCalcDamage, the attack damage gained per level (1.0 in every game).
_DAMAGE_PER_LEVEL = 1

#: CLAS DATA before the health/magicka/stamina weights: Skyrim.esm EncClassAnimalPredator, EncClassBanditWizard.
_CLASS_DATA = tuple(map(bytes.fromhex, ('0000FCFF0000020002030000000000030000000000000000CDCCCC3D00000000',
                                        '0000FCFF0000010000000000010000020000020003000200CDCCCC3D00000000')))

#: {ability key or class EditorID: FormID} written for this plugin.
_MADE = {}


# ---------------------------------------------------------------------------
#   Shared
# ---------------------------------------------------------------------------


def reset() -> None:
    """Forget every level ability and class; runs once per plugin, before creatures convert."""
    _MADE.clear()


def levels_with_player(rec: dict) -> bool:
    """Whether a CREA's level, and so every stat it authors, follows the player."""
    return bool(get_int(rec, 'ACBS.Flags') & PC_LEVEL_OFFSET)


# ---------------------------------------------------------------------------
#   Fixed level
# ---------------------------------------------------------------------------


def outsize_pool(rec: dict) -> int:
    """A fixed-level CREA's health when no auto-calc actor can have that much, else 0.

    See: docs/commentary/tes5_import_actors.md#outsize-health
    """
    health = get_int(rec, 'DATA.Health', 50)
    return health if health > _MOST_CALCULATED and not levels_with_player(rec) else 0


def _fixed_level(rec: dict, surplus: int, per_level: int) -> int:
    """ACBS.Level, lowered only when no int16 offset can cancel its health term."""
    return max(1, min(get_int(rec, 'ACBS.Level', 1), 65535, (surplus + 32768) // per_level + 1))


def health_and_level(rec: dict, start: float, caster: bool) -> tuple:
    """(ACBS.HealthOffset, ACBS.Level) putting a CREA of a race starting at `start` on its source health.

    A fixed-level creature's class (`caster` or predator) and the engine's
    level bonus are solved out; an `outsize_pool` has neither. One that levels with the player gets the least
    health it can have at any level; `level_ability` adds the rest.
    See: docs/commentary/tes5_import_actors.md#creature-levels
    """
    health = get_int(rec, 'DATA.Health', 50)
    if levels_with_player(rec):
        return int(_least_health(rec) - start) if health > 0 else _DEAD, _multiplier(rec)
    surplus = int(health - start)
    if outsize_pool(rec):
        return min(surplus, 32767), max(1, min(get_int(rec, 'ACBS.Level', 1), 65535))
    per_level = TES5_HEALTH_LEVEL_BONUS + (_CASTER_HEALTH if caster else _PREDATOR_HEALTH)
    level = _fixed_level(rec, surplus, per_level)
    if health <= 0:
        return _DEAD, level
    return max(-32768, surplus - (level - 1) * per_level), level


def base_magicka(rec: dict) -> int:
    """ACBS.MagickaOffset: the source SpellPoints, at player level 1 for a creature that levels with the player."""
    points = get_int(rec, 'ACBS.SpellPoints', 0)
    return min(points * source_level(rec, 1) if levels_with_player(rec) else points, 32767)


# ---------------------------------------------------------------------------
#   Levels with the player
# ---------------------------------------------------------------------------


def _multiplier(rec: dict) -> int:
    """ACBS.Level of a PC-levelled CREA: FO3/FNV already author Skyrim's thousandths of the player's level."""
    return get_int(rec, 'ACBS.Level') if is_fallout_source() else _PLAYER_LEVEL


def source_level(rec: dict, player: int) -> int:
    """The level the source game gives a PC-levelled CREA beside a player of level `player`.

    ACBS.Level is an offset from the player's in TES4 and thousandths of it in
    FO3/FNV; CalcMin and CalcMax bound the result, 0 meaning no bound.
    """
    authored = get_int(rec, 'ACBS.Level')
    level = player * authored // 1000 if is_fallout_source() else player + authored
    low, high = get_int(rec, 'ACBS.CalcMin'), get_int(rec, 'ACBS.CalcMax')
    if high > 0:
        level = min(level, high)
    return max(1, low, level)


def _spans(levels: list) -> list:
    """The runs of consecutive numbers in ascending `levels`, as [(first, last)]."""
    spans = []
    for level in levels:
        if spans and spans[-1][1] == level - 1:
            spans[-1] = (spans[-1][0], level)
        else:
            spans.append((level, level))
    return spans


def _level_gates(levels: list) -> bytes:
    """CTDAs passing exactly while the player's level is one of ascending `levels` (the top one: or above)."""
    spans = _spans(levels)
    gates = [] if spans[0][0] == 1 else [player_level_ctda(spans[0][0])]
    for (_first, last), (start, _last) in zip(spans, spans[1:]):
        gates += [player_level_ctda(last + 1, below=True, is_or=True), player_level_ctda(start)]
    if spans[-1][1] < _PLAYER_LEVELS[-1]:
        gates.append(player_level_ctda(spans[-1][1] + 1, below=True))
    return b''.join(pack_subrecord('CTDA', gate) for gate in gates)


def engine_health(rec: dict, player: int) -> int:
    """The health Skyrim adds by itself to a PC-levelled CREA at its TES5 level, which its bounds hold."""
    player = player * _multiplier(rec) // 1000
    low, high = get_int(rec, 'ACBS.CalcMin', 1), get_int(rec, 'ACBS.CalcMax', 100)
    return (max(1, low, min(player, high) if high > 0 else player) - 1) * TES5_HEALTH_LEVEL_BONUS


def _own_health(rec: dict, player: int) -> int:
    """A PC-levelled CREA's source health beside a player of level `player`, less what Skyrim adds."""
    return get_int(rec, 'DATA.Health', 50) * source_level(rec, player) - engine_health(rec, player)


def _health_changes(rec: dict) -> list:
    """[(player level, health)] a PC-levelled CREA gains, or loses when negative, on reaching each level."""
    own = [_own_health(rec, player) for player in _PLAYER_LEVELS]
    return [(player, after - before) for player, before, after in zip(_PLAYER_LEVELS[1:], own, own[1:]) if after != before]


def _least_health(rec: dict) -> int:
    """The health a PC-levelled CREA's record carries: player level 1's, less every loss to come, at least 1."""
    return max(1, _own_health(rec, 1) + sum(change for _player, change in _health_changes(rec) if change < 0))


def _health_steps(rec: dict) -> list:
    """[(health, CTDAs)], each switching once: were one step to replace another, a wounded creature would die."""
    return [(abs(change), pack_subrecord('CTDA', player_level_ctda(player, below=change < 0)))
            for player, change in _health_changes(rec)]


def _steps(grants: list) -> list:
    """[(magnitude, CTDAs)] whose passing ones sum to `grants`, one amount per player level from 1.

    Binary steps of the amounts' common divisor. The sum can dip for a moment
    on a level-up, so health never uses them.
    """
    unit = math.gcd(*grants) or 1
    steps = [(unit << bit, [player for player, grant in zip(_PLAYER_LEVELS, grants) if grant // unit >> bit & 1])
             for bit in range((max(grants) // unit).bit_length() - 1, -1, -1)]
    return [(magnitude, _level_gates(players)) for magnitude, players in steps if players]


def _effects(rec: dict) -> list:
    """[(MGEF, magnitude, CTDAs)] giving a PC-levelled CREA everything its record cannot."""
    first = source_level(rec, 1)
    levels = [source_level(rec, player) - first for player in _PLAYER_LEVELS]
    grants = [[get_int(rec, 'ACBS.SpellPoints') * gained for gained in levels],
              [get_int(rec, 'ACBS.Fatigue') * gained for gained in levels],
              [_DAMAGE_PER_LEVEL * gained for gained in levels]]
    steps = [_health_steps(rec), [(_DAMAGE_PER_LEVEL * first, b'')], *map(_steps, grants)]
    mgefs = (_FORTIFY[0], _FORTIFY[-1], *_FORTIFY[1:])
    return [(mgef, magnitude, gates) for mgef, run in zip(mgefs, steps) for magnitude, gates in run]


def _ability_subs(edid: str, effects: list) -> bytes:
    """A constant self Ability of (MGEF, magnitude, CTDAs) effects."""
    subs = pack_string_subrecord('EDID', edid) + pack_obnd()
    subs += pack_formid_subrecord('ETYP', _ETYP_EITHER_HAND)
    subs += pack_subrecord('SPIT', struct.pack('<IIIfII12x', 0, 0, _SPELL_TYPE_ABILITY, 0.0, 0, 0))
    for mgef, magnitude, gates in effects:
        subs += pack_formid_subrecord('EFID', mgef)
        subs += pack_subrecord('EFIT', struct.pack('<fII', magnitude, 0, 0)) + gates
    return subs


def level_ability(rec: dict, writer) -> int:
    """The ability that grows a CREA with the player, shared by all that author the same stats; 0 for any other.

    See: docs/commentary/tes5_import_actors.md#creature-levels
    """
    if writer is None or not levels_with_player(rec) or get_int(rec, 'DATA.Health', 50) <= 0:
        return 0
    key = tuple(get_int(rec, field) for field in (
        'DATA.Health', 'ACBS.SpellPoints', 'ACBS.Fatigue', 'ACBS.Level', 'ACBS.CalcMin', 'ACBS.CalcMax'))
    if key not in _MADE:
        edid = 'TES4CreatureLevel_' + '_'.join(str(part).replace('-', 'm') for part in key)
        _MADE[key] = generated_formid(writer, 'SPEL', edid, 'CREA_LEVEL', key)
        writer.add_record('SPEL', pack_record('SPEL', _MADE[key], 0, _ability_subs(edid, _effects(rec))))
    return _MADE[key]


def level_class(caster: bool, writer) -> int:
    """The CLAS of a PC-levelled creature: the vanilla creature class without its health, magicka and stamina shares."""
    edid = 'TES4LevelledCaster' if caster else 'TES4LevelledPredator'
    if edid not in _MADE:
        _MADE[edid] = generated_formid(writer, 'CLAS', edid, 'CREA_LEVEL', edid)
        writer.add_record('CLAS', pack_record('CLAS', _MADE[edid], 0, (
            pack_string_subrecord('EDID', edid) + pack_string_subrecord('FULL', '') + pack_string_subrecord('DESC', '')
            + pack_subrecord('DATA', _CLASS_DATA[caster] + bytes(4)))))
    return _MADE[edid]
