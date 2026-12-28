"""Command Creature and Command Humanoid: Skyrim's Animal Allegiance, with the source games' own rules.

Skyrim's Command Summoned archetype takes over conjured creatures only. The shout's script puts a living target in a
faction allied to the player and makes it fight for them until the effect ends.
See: docs/commentary/tes5_import_magic.md#command
"""

from ..actors.radiation_falloutnv import PLAYER_NPC
from ..base.conditions import FUNC_GET_IS_ID, FUNC_GET_PLAYER_TEAMMATE, FUNC_HAS_KEYWORD, build_ctda
from ..base.text_reader import get_int
from ..base.writer import pack_subrecord
from .magic_values import slot_effect

#: Whether each effect takes humanoids: by TES4 effect code, and by Morrowind effect index.
TAKES_HUMANOIDS = {'COCR': False, 'COHU': True, 118: False, 119: True}
#: Reanimate's TES4 code.
REANIMATE = 'REAN'
#: Skyrim.esm: VoiceAnimalAllegianceFaction and the keyword every humanoid race carries.
_ALLY_FACTION, _KW_ACTOR_TYPE_NPC = 0x0009E0C9, 0x00013794
#: CTDA function GetLevel, the comparison less-than-or-equal, and running a condition on the effect's caster.
_FUNC_GET_LEVEL, _AT_MOST, _ON_CASTER = 80, 0xA0, 1


def command_vmad(effect) -> bytes:
    """The VMAD of a Command effect (a TES4 code or a Morrowind index), b'' for any other."""
    from script_convert.pipeline import build_vmad_object_script
    if effect not in TAKES_HUMANOIDS:
        return b''
    return pack_subrecord('VMAD', build_vmad_object_script(
        'VoiceCharmFactionScript', {'CharmFaction': _ALLY_FACTION}, {'bMakePlayerTeammate': ('bool', True)}))


def command_conditions(effect) -> bytes:
    """Command: by the player, on a creature or on a humanoid, never the player or someone with them. Reanimate: a humanoid."""
    if effect == REANIMATE:
        return pack_subrecord('CTDA', build_ctda(FUNC_HAS_KEYWORD, param1=_KW_ACTOR_TYPE_NPC))
    if effect not in TAKES_HUMANOIDS:
        return b''
    rules = (build_ctda(FUNC_GET_IS_ID, param1=PLAYER_NPC, run_on=_ON_CASTER),
             build_ctda(FUNC_GET_IS_ID, param1=PLAYER_NPC, comp_value=0.0),
             build_ctda(FUNC_GET_PLAYER_TEAMMATE, comp_value=0.0),
             build_ctda(FUNC_HAS_KEYWORD, param1=_KW_ACTOR_TYPE_NPC, comp_value=float(TAKES_HUMANOIDS[effect])))
    return b''.join(pack_subrecord('CTDA', rule) for rule in rules)


def level_cap(rec: dict, i: int) -> bytes:
    """Effect slot ``i``'s own condition: Command takes a target of at most the effect's magnitude in level."""
    if slot_effect(rec, i) not in TAKES_HUMANOIDS:
        return b''
    return pack_subrecord('CTDA', build_ctda(_FUNC_GET_LEVEL, operator=_AT_MOST,
                                             comp_value=float(get_int(rec, f'Effect[{i}].Magnitude'))))
