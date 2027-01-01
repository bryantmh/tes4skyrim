"""Records the conversion OWNS: everything with no TES4 source record.

Globals and factions the converted Papyrus needs, the MESG menus a scripted
MessageBox becomes, the force-combat faction pair, the GetDestroyed formlist,
Oblivion's ambient-dialogue GMST pacing, and one VTYP per voiced race.

Split out of import_main.py: measured as its largest zero-coupling cluster —
these call nothing else in that file, and only import_plugin calls them.
"""

import struct
import textwrap
from functools import partial

from .master_export import values_of
from ..overrides.adoption import adopted_formid, generated_formid
from ..packages.ambush_near import AMBUSH_NEAR_EDID, ambush_root_record, follow_riding_root, set_ambush_template_fid
from ..packages.riders import (FOLLOW_RIDING_EDID, TRAVEL_ON_FOOT_EDID, TRAVEL_RIDING_EDID, set_rider_root,
                               travel_on_foot_root, travel_riding_root)
from ..packages.sit_at import SIT_AT_EDID, set_sit_at_template_fid, sit_at_root_record
from ..packages.stand_at import STAND_AT_EDID, set_stand_at_fid, stand_at_root_record
from ..packages.escort_when_near import (ESCORT_HOLD_EDID, ESCORT_WHEN_NEAR_EDID, LEAD_WHEN_NEAR_EDID,
                                         escort_root_record, lead_root_record, set_escort_hold_fid,
                                         set_escort_template_fid, set_lead_template_fid)
from ..packages.greet_once import (GREET_ONCE_EDID, GREET_THEN_WAIT_EDID, greet_once_root_record,
                                   greet_then_wait_root_record, set_greet_once_fid, set_greet_then_wait_fid)
from .constants import AMBIENT_GMST_OVERRIDES, ENGINE_GLOBAL_FORMIDS
from .equivalents import (CUSTOM_VTYP_EDIDS, SPELL_EQUIP_EITHER_HAND,
                          VTYP_EDID_BY_FID, set_voice_type)
from .text_reader import get_formid, get_str
from .writer import (
    PluginWriter,
    pack_obnd,
    pack_record,
    pack_string_subrecord,
    pack_subrecord,
    pack_uint32_subrecord,
)

#: EditorID -> FormID for VMAD name binding; a SINGLE shared instance.
WELL_KNOWN_PROPERTIES: dict[str, int] = {}

#: Output MGEF FormID -> the family KYWD it and every copy of it carry.
MGEF_FAMILY_KEYWORDS: dict[int, int] = {}

#: VTYP DNAM Female bit; Allow Default Dialogue (bit 0) stays clear so vanilla lines never reach converted NPCs.
_VTYP_FEMALE = 0x02


#: The eight attributes in TES3/TES4 order, as TES4 records and scripts name them.
TES4_ATTRIBUTE_NAMES = ('Strength', 'Intelligence', 'Willpower', 'Agility', 'Speed',
                        'Endurance', 'Personality', 'Luck')

#: The player's attributes, each a global MorrowindRuntime keeps current, in that order.
PLAYER_ATTRIBUTE_GLOBALS = tuple(f'TES4Player{name}' for name in TES4_ATTRIBUTE_NAMES)

#: What an attribute global holds until the runtime writes it: the old stub, so a gate falls open.
PLAYER_ATTRIBUTE_DEFAULT = 100.0

#: Whether a script holds the player in character generation (`SetInCharGen`), as `GetInCharGen` reads it.
IN_CHARGEN_GLOBAL = 'TES4InCharGen'

#: What a region's EditorID follows in the name of the global saying whether the player is in it.
IN_REGION = 'TES4InRegion'

#: Conversion-owned globals: (EditorID, FNAM type char 'f' float / 's' short, starting value).
_OWNED_GLOBALS = (
    ('TES4Fame', 'f', 0.0),
    ('TES4Infamy', 'f', 0.0),
    ('TES4GoldFenced', 'f', 0.0),
    ('TES4ControlsDisabled', 's', 0.0),
    (IN_CHARGEN_GLOBAL, 's', 0.0),
) + tuple((edid, 'f', PLAYER_ATTRIBUTE_DEFAULT) for edid in PLAYER_ATTRIBUTE_GLOBALS)

#: FACT DATA flag Hidden From PC.
FACTION_HIDDEN = 0x1


def clamp_rank(value: float) -> int:
    """`value` rounded into a faction rank's signed byte."""
    return max(-128, min(127, round(value)))


def hidden_faction(fid: int, edid: str, relations: bytes = b'') -> bytes:
    """A hidden, rankless FACT with these XNAM `relations`."""
    subs = pack_string_subrecord('EDID', edid) + relations
    subs += pack_subrecord('DATA', struct.pack('<I', FACTION_HIDDEN))
    return pack_record('FACT', fid, 0, subs)


def one_rank_faction(fid: int, edid: str, rank_name: str) -> bytes:
    """A hidden FACT with one rank (0), so a script or the runtime can add an actor to it."""
    subs = pack_string_subrecord('EDID', edid) + pack_subrecord('DATA', struct.pack('<I', FACTION_HIDDEN))
    subs += pack_uint32_subrecord('RNAM', 0) + pack_string_subrecord('MNAM', rank_name)
    subs += pack_string_subrecord('FNAM', rank_name)
    return pack_record('FACT', fid, 0, subs)


def adopted_or_derived(writer, master_index, sig: str, edid: str) -> tuple:
    """(FormID, own): a master's record of `edid`, else this plugin's derived id."""
    fid = master_index.find_by_edid(sig.encode(), edid) if master_index else 0
    return (fid, False) if fid else (writer.derive_formid(sig, edid), True)


def adopt_or_write(writer, master_index, sig: str, edid: str, build) -> tuple:
    """(FormID, written): a master's record of `edid`, else ``build(fid)`` written as this plugin's."""
    fid, own = adopted_or_derived(writer, master_index, sig, edid)
    if own:
        writer.add_record(sig, build(fid))
    return fid, own


def owner_row(name: str, fid: int, plugin: str, masters: list) -> str:
    """`name=Owner.esm|FormID`, the owner read off `fid`'s master slot."""
    slot = fid >> 24
    owner = masters[slot] if slot < len(masters) else plugin
    return f'{name}={owner}|{fid:08X}'


def global_record(fid: int, edid: str, type_char: str, value: float = 0.0) -> bytes:
    """One GLOB record: its EditorID, FNAM type char and starting value."""
    subs = pack_string_subrecord('EDID', edid)
    subs += pack_subrecord('FNAM', struct.pack('<B', ord(type_char)))
    subs += pack_subrecord('FLTV', struct.pack('<f', value))
    return pack_record('GLOB', fid, 0, subs)


def emit_global(writer: PluginWriter, edid: str, type_char: str, value: float = 0.0) -> int:
    """Write one GlobalVariable, register it by name, and return its FormID."""
    fid = writer.derive_formid('GLOB', edid)
    writer.add_record('GLOB', global_record(fid, edid, type_char, value))
    WELL_KNOWN_PROPERTIES[edid] = fid
    return fid


#: The riders' package roots, by EditorID.
_RIDER_ROOTS = {TRAVEL_ON_FOOT_EDID: travel_on_foot_root, TRAVEL_RIDING_EDID: travel_riding_root,
                FOLLOW_RIDING_EDID: follow_riding_root}


def _emit_template_root(writer: PluginWriter, edid: str, build, install) -> int:
    """Write one of the converter's package template roots and point its converted packages at it."""
    fid = writer.derive_formid('PACK_TEMPLATE', edid)
    writer.add_record('PACK', build(fid))
    install(fid)
    return fid


def create_tes4_special_records(writer: PluginWriter):
    """Create the globals converted Papyrus scripts need, bound by name, and the package template roots.

    See: docs/commentary/tes5_import_dialogue.md#the-conversion-owned-globals
    """
    made = {edid: emit_global(writer, edid, ch, value)
            for (edid, ch, value) in _OWNED_GLOBALS}
    hold = made[ESCORT_HOLD_EDID] = WELL_KNOWN_PROPERTIES[ESCORT_HOLD_EDID] = writer.derive_formid(
        'FACT', ESCORT_HOLD_EDID)
    writer.add_record('FACT', one_rank_faction(hold, ESCORT_HOLD_EDID, 'Held'))
    set_escort_hold_fid(hold)
    made[ESCORT_WHEN_NEAR_EDID] = _emit_template_root(writer, ESCORT_WHEN_NEAR_EDID,
                                                      escort_root_record,
                                                      set_escort_template_fid)
    made[LEAD_WHEN_NEAR_EDID] = _emit_template_root(writer, LEAD_WHEN_NEAR_EDID, lead_root_record,
                                                    set_lead_template_fid)
    made[AMBUSH_NEAR_EDID] = _emit_template_root(writer, AMBUSH_NEAR_EDID, ambush_root_record,
                                                 set_ambush_template_fid)
    made[GREET_ONCE_EDID] = _emit_template_root(writer, GREET_ONCE_EDID, greet_once_root_record,
                                                set_greet_once_fid)
    made[GREET_THEN_WAIT_EDID] = _emit_template_root(writer, GREET_THEN_WAIT_EDID, greet_then_wait_root_record,
                                                     set_greet_then_wait_fid)
    made[SIT_AT_EDID] = _emit_template_root(writer, SIT_AT_EDID, sit_at_root_record, set_sit_at_template_fid)
    made[STAND_AT_EDID] = _emit_template_root(writer, STAND_AT_EDID, stand_at_root_record, set_stand_at_fid)
    for edid, build in _RIDER_ROOTS.items():
        made[edid] = _emit_template_root(writer, edid, build, partial(set_rider_root, edid))
    print('  Created TES4 special records: '
          + ', '.join(f'{k}={v:08X}' for k, v in made.items()))


def create_missing_globals(writer: PluginWriter) -> int:
    """Each conversion-owned global no master supplied (one built before it existed); how many."""
    missing = [row for row in _OWNED_GLOBALS if row[0] not in WELL_KNOWN_PROPERTIES]
    for edid, ch, value in missing:
        emit_global(writer, edid, ch, value)
    if missing:
        print(f'  Created {len(missing)} global(s) the masters lack: '
              + ', '.join(row[0] for row in missing))
    return len(missing)


def create_message_menu_records(writer: PluginWriter, plan: dict) -> dict:
    """One MESG per button-MessageBox call site (message_menus.py plan).

    Returns {mesg_edid: formid} for WELL_KNOWN_PROPERTIES.  A site with text
    None is an authored FO3/FNV MESG, converted as a record of its own.

    See: docs/commentary/tes5_import_dialogue.md#synthesized-menus-factions-and-formlists
    """
    name_to_fid = {}
    for edid_low in sorted(plan):
        for name, text, buttons in plan[edid_low]:
            if text is None:
                continue
            fid = generated_formid(writer, 'MESG', name, 'SCRIPT_MESG', name)
            writer.add_record('MESG', message_record(fid, name, text, buttons))
            name_to_fid[name] = fid
    return name_to_fid


#: The global a converted chargen call asks MorrowindRuntime's menu through: each plugin its own.
CHARGEN_REQUEST_GLOBAL = 'TES4ChargenRequest'


#: A message box button's widest line, in characters; Skyrim sets buttons side by side (MorrowindRuntime's kAnswerLine).
BUTTON_LINE = 34


def message_record(fid: int, name: str, text: str, buttons: list) -> bytes:
    """One modal MESG: its text, then each button, a long one wrapped onto lines of BUTTON_LINE.

    See: docs/commentary/morrowind_runtime.md#class-choice
    """
    subs = pack_string_subrecord('EDID', name)
    subs += pack_string_subrecord('DESC', text)
    subs += pack_subrecord('INAM', struct.pack('<I', 0))
    subs += pack_subrecord('DNAM', struct.pack('<I', 1))
    for button in buttons:
        subs += pack_string_subrecord('ITXT', '\n'.join(textwrap.wrap(button, BUTTON_LINE)) or button)
    return pack_record('MESG', fid, 0, subs)


def _short_global(fid: int, edid: str) -> bytes:
    """A short GLOB at 0."""
    subs = pack_string_subrecord('EDID', edid)
    subs += pack_subrecord('FNAM', struct.pack('<B', ord('s')))
    subs += pack_subrecord('FLTV', struct.pack('<f', 0.0))
    return pack_record('GLOB', fid, 0, subs)


def create_chargen_menu_records(writer: PluginWriter, plan: dict, request: bool = False) -> dict:
    """MESG pages for the TES4 chargen menus (ShowBirthsignMenu/ShowClassMenu),
    their choice globals, and this plugin's own request global (also with
    `request`: a FO3/FNV attribute screen).

    The pages and choice globals take FIXED ids from a reserved window: they are
    a contiguous, order-significant block. A master's page or global keeps its
    FormID, and is not rewritten for a menu of only the masters' records.

    See: docs/commentary/tes5_import_dialogue.md#synthesized-menus-factions-and-formlists
    """
    name_to_fid = {}
    k = 0
    for key in sorted(plan):
        for name, title, buttons in plan[key]['pages']:
            adopted = adopted_formid(writer, 'MESG', name)
            name_to_fid[name] = adopted or writer.chargen_fid_base + k
            k += 1
            if not adopted or plan[key].get('own', True):
                writer.add_record('MESG', message_record(name_to_fid[name], name, title, buttons))

    assert k <= 0x40, f'chargen menu pages overflow the fixed-id window ({k})'
    for slot, key in ((0x40, 'birthsign'), (0x41, 'class')):
        menu = plan.get(key)
        if not menu:
            continue
        gname = menu['choice_global']
        adopted = adopted_formid(writer, 'GLOB', gname)
        name_to_fid[gname] = adopted or writer.chargen_fid_base + slot
        if not adopted or menu.get('own', True):
            writer.add_record('GLOB', _short_global(name_to_fid[gname], gname))
    if plan or request:
        fid = writer.derive_formid('GLOB', CHARGEN_REQUEST_GLOBAL)
        writer.add_record('GLOB', _short_global(fid, CHARGEN_REQUEST_GLOBAL))
        name_to_fid[CHARGEN_REQUEST_GLOBAL] = fid
    return name_to_fid


#: The global MorrowindRuntime holds at 1 while Skyrim's dialogue menu is up; force-greet packages wait on it.
DIALOGUE_OPEN_GLOBAL = 'TES4DialogueOpen'


def create_dialogue_open_global(writer: PluginWriter, master_index=None) -> dict:
    """The dialogue-menu global by name; a master's is adopted."""
    fid, _ = adopt_or_write(writer, master_index, 'GLOB', DIALOGUE_OPEN_GLOBAL,
                            lambda fid: _short_global(fid, DIALOGUE_OPEN_GLOBAL))
    return {DIALOGUE_OPEN_GLOBAL: fid}


#: The hidden faction LegacyRuntime adds a speaker to when a conversation with the player ends: TES4 GetTalkedToPC.
TALKED_TO_PC_FACTION = 'TES4TalkedToPC'

#: The marker faction of the actors TES4's IsActorEvil is true for.
EVIL_FACTION = 'TES4EvilFaction'

#: The list of the plugin's bounty realms, which converted scripts take as this property.
REALM_PROPERTY = 'TES4CrimeFactions'


def create_talked_to_pc_faction(writer: PluginWriter, master_index=None) -> dict:
    """The talked-to-player faction by name; a master's is adopted.

    See: docs/commentary/tes_runtime_dialogue.md#talked-to-the-player
    """
    fid, _ = adopt_or_write(writer, master_index, 'FACT', TALKED_TO_PC_FACTION,
                            lambda fid: one_rank_faction(fid, TALKED_TO_PC_FACTION, 'Talked'))
    return {TALKED_TO_PC_FACTION: fid}


def create_evil_faction(writer: PluginWriter, master_index=None) -> dict:
    """The evil actors' marker faction by name; a master's is adopted.

    See: docs/commentary/tes5_import_conditions.md#is-actor-evil
    """
    fid, _ = adopt_or_write(writer, master_index, 'FACT', EVIL_FACTION, lambda fid: hidden_faction(fid, EVIL_FACTION))
    return {EVIL_FACTION: fid}


#: The ForceCombat faction pair's EditorIDs: (attackers, victims).
_FORCE_COMBAT_EDIDS = ('TES4ForceCombatAttackers', 'TES4ForceCombatVictims')


def _adopted(master_index, sig: bytes, edids: tuple) -> dict:
    """{edid: FormID} when the masters define every one of `edids`, else {}."""
    found = {edid: master_index.find_by_edid(sig, edid) for edid in edids
             } if master_index is not None else {}
    return found if found and all(found.values()) else {}


def create_force_combat_factions(writer: PluginWriter, master_index=None) -> dict:
    """The conversion-owned enemy-faction pair TES4Polyfill.ForceCombat uses.

    ForceCombat puts the attacker in one and the victim in the other; the
    mutual XNAM Enemy reaction is what makes StartCombat stick. Fixed ids;
    a master's pair is adopted whole, since each names the other.

    See: docs/commentary/tes5_import_dialogue.md#synthesized-menus-factions-and-formlists
    """
    adopted = _adopted(master_index, b'FACT', _FORCE_COMBAT_EDIDS)
    if adopted:
        return adopted
    atk_fid = writer.chargen_fid_base + 0x42
    vic_fid = writer.chargen_fid_base + 0x43
    attackers, victims = _FORCE_COMBAT_EDIDS
    add_enemy_pair(writer, (atk_fid, attackers), (vic_fid, victims))
    return {attackers: atk_fid, victims: vic_fid}


def add_enemy_pair(writer: PluginWriter, first: tuple, second: tuple) -> None:
    """Write two hidden factions, (FormID, EditorID) each, whose only reaction is Enemy of the other."""
    for (fid, edid), (other, _) in ((first, second), (second, first)):
        subs = pack_string_subrecord('EDID', edid)
        subs += pack_subrecord('XNAM', struct.pack('<IiI', other, 0, 1))
        subs += pack_subrecord('DATA', struct.pack('<I', 0x1))
        writer.add_record('FACT', pack_record('FACT', fid, 0, subs))


def create_destroyed_formlist(writer: PluginWriter, master_index=None) -> dict:
    """The FormList backing TES4 GetDestroyed, which Skyrim has no reader for; a master's is adopted.

    See: docs/commentary/tes5_import_dialogue.md#synthesized-menus-factions-and-formlists
    """
    adopted = _adopted(master_index, b'FLST', ('TES4DestroyedRefs',))
    if adopted:
        return adopted
    fid = writer.chargen_fid_base + 0x44
    subs = pack_string_subrecord('EDID', 'TES4DestroyedRefs')
    writer.add_record('FLST', pack_record('FLST', fid, 0, subs))
    return {'TES4DestroyedRefs': fid}


#: derive_formid site and EditorID of the list of references a script has just activated by its own call.
_SCRIPTED_USE_SITE, SCRIPTED_USES = 'SCRIPTED_USE_FLST', 'TES4ScriptedUses'
#: derive_formid site and EditorID of the list of actors a script has restrained.
_RESTRAINED_SITE, RESTRAINED = 'RESTRAINED_FLST', 'TES4Restrained'


def create_runtime_formlists(writer: PluginWriter, master_index=None) -> dict:
    """The empty FormLists the polyfill fills at run time; a master's are adopted.

    TES4ScriptedUses: a scripted `Activate ref 1` marks its target. TES4Restrained:
    the actors a script restrained, held again after a MoveTo.
    See: docs/commentary/script_convert.md#a-scripted-activation-runs-the-door-script
    See: docs/commentary/script_convert.md#setrestrained-is-restrained
    """
    out = {}
    for site, edid in ((_SCRIPTED_USE_SITE, SCRIPTED_USES), (_RESTRAINED_SITE, RESTRAINED)):
        adopted = _adopted(master_index, b'FLST', (edid,))
        if adopted:
            out.update(adopted)
            continue
        fid = writer.derive_formid(site, edid)
        writer.add_record('FLST', pack_record('FLST', fid, 0, pack_string_subrecord('EDID', edid)))
        out[edid] = fid
    return out


#: Seconds one ResetFallDamageTimer protects for; a caller polling every tick keeps renewing it.
_FALL_WINDOW_SECONDS = 10

#: PERK entry point 58 Mod Falling Damage, function 3 Multiply Value, 1 condition tab (vanilla Cushioned).
_FALL_ENTRY_POINT = bytes((58, 3, 1))

#: MGEF DATA flags: Hide in UI only; No Magnitude would make a Value Modifier heal 1 HP/s per cast.
_MGEF_FALL_FLAGS = 0x8000

#: MGEF archetype 0 Value Modifier on actor value 24 Health, at magnitude 0 (vanilla NN01PerkEffect).
_MGEF_ARCHETYPE_VALUE_MOD, _AV_HEALTH = 0, 24

#: Casting type 0 Constant Effect, 1 Fire and Forget; delivery 0 Self.
_CONSTANT_EFFECT, _FIRE_AND_FORGET, _DELIVERY_SELF = 0, 1, 0

#: SPIT spell type 4 Ability (vanilla RaceKhajiitClaws).
_SPELL_TYPE_ABILITY = 4


def multiply_entry(entry_point: bytes, conditions=b'') -> bytes:
    """One rank-0 PERK entry multiplying its value by 0 while `conditions` hold.

    `conditions` is packed CTDAs on tab 0 (the owner), or {tab: CTDAs}.
    """
    tabs = conditions if isinstance(conditions, dict) else {0: conditions}
    subs = pack_subrecord('PRKE', bytes((2, 0, 0)))
    subs += pack_subrecord('DATA', entry_point)
    for tab, ctdas in sorted(tabs.items()):
        subs += pack_subrecord('PRKC', bytes((tab,))) + ctdas if ctdas else b''
    subs += pack_subrecord('EPFT', bytes((1,)))
    subs += pack_subrecord('EPFD', struct.pack('<f', 0.0))
    return subs + pack_subrecord('PRKF', b'')


#: The entry that zeroes all of the owner's falling damage.
FALL_DAMAGE_ENTRY = multiply_entry(_FALL_ENTRY_POINT)


def hidden_perk(fid: int, edid: str, entries: bytes) -> bytes:
    """Hidden, unplayable one-rank PERK carrying the packed `entries`."""
    subs = pack_string_subrecord('EDID', edid)
    subs += pack_string_subrecord('DESC', '')
    subs += pack_subrecord('DATA', bytes((0, 0, 1, 0, 1)))
    return pack_record('PERK', fid, 0, subs + entries)


def perk_effect(fid: int, edid: str, perk: int, ability: bool = False) -> bytes:
    """MGEF whose only job is PerkToApply, which the engine applies to the player only; Constant for an `ability`."""
    data = bytearray(152)
    struct.pack_into('<I', data, 0, _MGEF_FALL_FLAGS)
    struct.pack_into('<ii', data, 12, -1, -1)
    struct.pack_into('<Ii', data, 64, _MGEF_ARCHETYPE_VALUE_MOD, _AV_HEALTH)
    casting = _CONSTANT_EFFECT if ability else _FIRE_AND_FORGET
    struct.pack_into('<II', data, 80, casting, _DELIVERY_SELF)
    struct.pack_into('<i', data, 88, -1)
    struct.pack_into('<f', data, 104, 1.0)
    struct.pack_into('<I', data, 136, perk)
    subs = pack_string_subrecord('EDID', edid)
    subs += pack_subrecord('DATA', bytes(data))
    return pack_record('MGEF', fid, 0, subs)


#: MGEF flags of vanilla's constant self script holders (WereFXFeedBloodHolder): Hide in UI | FX Persist | No Duration.
_SCRIPT_HOLDER_FLAGS = 0x9200

#: MGEF archetype 1 Script, whose VMAD carries an ActiveMagicEffect.
_MGEF_ARCHETYPE_SCRIPT = 1


def script_effect(fid: int, edid: str, vmad: bytes) -> bytes:
    """Hidden constant self Script MGEF carrying the packed `vmad` (an ActiveMagicEffect)."""
    data = bytearray(152)
    struct.pack_into('<I', data, 0, _SCRIPT_HOLDER_FLAGS)
    struct.pack_into('<ii', data, 12, -1, -1)
    struct.pack_into('<Ii', data, 64, _MGEF_ARCHETYPE_SCRIPT, -1)
    struct.pack_into('<II', data, 80, _CONSTANT_EFFECT, _DELIVERY_SELF)
    struct.pack_into('<i', data, 88, -1)
    struct.pack_into('<f', data, 104, 1.0)
    subs = pack_string_subrecord('EDID', edid)
    subs += pack_subrecord('VMAD', vmad)
    subs += pack_subrecord('DATA', bytes(data))
    return pack_record('MGEF', fid, 0, subs)


def perk_spell(fid: int, edid: str, effect: int, ability: bool = False) -> bytes:
    """Self SPEL holding `effect`: an `ability` for good, else a fire-and-forget spell for the fall window."""
    kind, casting = ((_SPELL_TYPE_ABILITY, _CONSTANT_EFFECT) if ability
                     else (0, _FIRE_AND_FORGET))
    subs = pack_string_subrecord('EDID', edid)
    subs += pack_obnd()
    subs += pack_subrecord('ETYP', struct.pack('<I', SPELL_EQUIP_EITHER_HAND))
    subs += pack_subrecord('SPIT', struct.pack(
        '<IIIfII12x', 0, 0, kind, 0.0, casting, _DELIVERY_SELF))
    subs += pack_subrecord('EFID', struct.pack('<I', effect))
    duration = 0 if ability else _FALL_WINDOW_SECONDS
    subs += pack_subrecord('EFIT', struct.pack('<fII', 0.0, 0, duration))
    return pack_record('SPEL', fid, 0, subs)


def create_fall_damage_spell(writer: PluginWriter, master_index=None) -> dict:
    """`TES4NoFallDamage`, the spell converted ResetFallDamageTimer casts; a master's is adopted.

    Skyrim reaches falling damage only through perk entry point Mod Falling
    Damage, which a magic effect's PerkToApply gives the player (never an NPC).
    The name is imported here, not at module scope, to break the cycle
    owned_records -> script_convert (package __init__) -> tes5_import.dialogue
    -> base.conditions -> owned_records.
    See: docs/commentary/script_convert.md#fall-damage-is-a-perk
    """
    from script_convert.constants import FALL_DAMAGE_SPELL as name
    spel = (master_index.find_by_edid(b'SPEL', name)
            if master_index is not None else 0)
    if not spel:
        perk = writer.derive_formid('PERK', name + 'Perk')
        mgef = writer.derive_formid('MGEF', name + 'Effect')
        spel = writer.derive_formid('SPEL', name)
        writer.add_record('PERK', hidden_perk(perk, name + 'Perk', FALL_DAMAGE_ENTRY))
        writer.add_record('MGEF', perk_effect(mgef, name + 'Effect', perk))
        writer.add_record('SPEL', perk_spell(spel, name, mgef))
    return {name: spel}


#: The whole-day GameDaysPassed global and the start-game quest whose script keeps it current.
DAY_CLOCK_GLOBAL, DAY_CLOCK_QUEST, DAY_CLOCK_SCRIPT = (
    'TES4GameDaysPassed', 'TES4DayClock', 'TES4_DayClock')


def _source_counts_whole_days(by_type: dict, ctx) -> bool:
    """True when the source game declares GameDaysPassed Short (Oblivion), not Float (FO3/FNV)."""
    records = list(by_type.get('GLOB', []))
    records += values_of(getattr(ctx, 'master_export', None), 'GLOB')
    return any(get_str(r, 'EditorID', '').lower() == 'gamedayspassed'
               and get_str(r, 'FNAM.Type') == 's' for r in records)


def create_day_clock(writer: PluginWriter, by_type: dict, ctx=None) -> int:
    """The TES4GameDaysPassed global plus its TES4DayClock quest; a master's are adopted.

    Returns the global's FormID, 0 when the source's GameDaysPassed is already
    fractional. The TES4_DayClock script holds the global at the whole part of
    Skyrim's. The script-pipeline import is function-scoped to break the cycle
    owned_records -> script_convert (package __init__) -> tes5_import.dialogue
    -> base.conditions -> owned_records.
    See: docs/commentary/tes5_import_conditions.md#whole-days
    """
    from script_convert.pipeline import build_vmad_quest_fragments
    if not _source_counts_whole_days(by_type, ctx):
        return 0
    master_index = getattr(ctx, 'master_index', None)
    glob = (master_index.find_by_edid(b'GLOB', DAY_CLOCK_GLOBAL)
            if master_index is not None else 0)
    if glob:
        return glob
    glob = emit_global(writer, DAY_CLOCK_GLOBAL, 's')
    quest = writer.derive_formid('SYNTH_QUST', DAY_CLOCK_QUEST)
    props = {'GameDaysPassed': ENGINE_GLOBAL_FORMIDS['gamedayspassed'],
             DAY_CLOCK_GLOBAL: glob}
    subs = pack_string_subrecord('EDID', DAY_CLOCK_QUEST)
    subs += pack_subrecord('VMAD', build_vmad_quest_fragments(
        DAY_CLOCK_QUEST, [], None,
        attached_script=(DAY_CLOCK_SCRIPT, props), quest_fid=quest))
    subs += pack_string_subrecord('FULL', 'TES4 Day Clock')
    subs += pack_subrecord('DNAM', struct.pack('<HBBII', 0x0011, 0, 0, 0, 0))
    subs += pack_subrecord('NEXT', b'')
    subs += pack_subrecord('ANAM', struct.pack('<I', 0))
    writer.add_record('QUST', pack_record('QUST', quest, 0, subs))
    return glob


def create_ambient_gmst_overrides(writer: PluginWriter, by_type: dict):
    """Carry Oblivion's GLOBAL ambient-dialogue pacing across.

    The TES4 export's own value wins where the record exists; otherwise the
    Oblivion.exe engine default in AMBIENT_GMST_OVERRIDES is used.

    See: docs/commentary/tes5_import_dialogue.md#ambient-dialogue-pacing
    """
    authored = {}
    for rec in by_type.get('GMST', []):
        edid = get_str(rec, 'EditorID', '')
        if edid in AMBIENT_GMST_OVERRIDES:
            try:
                authored[edid] = float(get_str(rec, 'DATA.Value'))
            except (TypeError, ValueError):
                pass

    written = []
    for edid, (default, _is_float) in sorted(AMBIENT_GMST_OVERRIDES.items()):
        value = authored.get(edid, default)
        subs = pack_string_subrecord('EDID', edid)
        subs += pack_subrecord('DATA', struct.pack('<f', value))
        writer.add_record('GMST', pack_record(
            'GMST', writer.derive_formid('GMST', edid), 0, subs))
        written.append(f"{edid}={value:g}"
                       + ('' if edid in authored else ' (exe default)'))
    print(f"  Ambient dialogue pacing (GMST): {', '.join(written)}")


#: FO3/FNV voice folder name (lowercased VTYP EditorID) -> VTYP FormID.
FALLOUT_VTYP_BY_EDID: dict = {}

#: FO3/FNV source VTYP FormID, load-order remapped as get_formid reads it -> written VTYP FormID.
FALLOUT_VTYP_BY_SOURCE: dict = {}


def write_vtyp(writer, edid: str, female: bool) -> int:
    """Write one VTYP; its FormID."""
    fid = writer.derive_formid('VTYP', edid)
    subs = pack_string_subrecord('EDID', edid)
    subs += pack_subrecord('DNAM', struct.pack('<B', _VTYP_FEMALE if female else 0))
    writer.add_record('VTYP', pack_record('VTYP', fid, 0, subs))
    VTYP_EDID_BY_FID[fid] = edid
    return fid


def _emit_authored_vtyps(records: list, emit) -> None:
    """Write a FO3/FNV plugin's own VTYP records under their own EditorIDs.

    Gender comes from the EditorID prefix, which is how FNV names them
    (FemaleAdult01Default); anything else -- robots, creatures -- is male.
    """
    for rec in records:
        edid = (get_str(rec, 'EditorID') or '').strip()
        if not edid:
            continue
        gender = 'Female' if edid.lower().startswith('female') else 'Male'
        fid = emit(edid, gender)
        FALLOUT_VTYP_BY_EDID[edid.lower()] = fid
        FALLOUT_VTYP_BY_SOURCE[get_formid(rec, 'FormID')] = fid
    print(f"  Voice types: {len(FALLOUT_VTYP_BY_EDID)} authored VTYP records "
          f"kept under their own EditorIDs")


def _emit_race_vtyps(export_dir, emit, edid_to_fid: dict) -> None:
    """Write one VTYP per (plugin race display name, gender) and bind them.

    See: docs/commentary/tes5_import_dialogue.md#voice-types-are-created-from-scratch
    """
    try:
        from asset_convert.audio.voice_races import load_race_voices
        from asset_convert.audio.voice_races import vtyp_edid as _vtyp_edid
    except ImportError:
        return
    try:
        races = load_race_voices(export_dir)
    except OSError:
        return
    if not races:
        return
    for key in races.keys:
        for gender in ('Male', 'Female'):
            emit(_vtyp_edid(key, gender), gender)
    for race_edid, key in sorted(races.by_race_edid.items()):
        for gender in ('Male', 'Female'):
            set_voice_type(race_edid, gender,
                           edid_to_fid[_vtyp_edid(key, gender)])
    print(f"  Voice types: {len(edid_to_fid)} VTYP records "
          f"({len(races.keys)} plugin races by display name), "
          f"{len(races.by_race_edid)} race EditorIDs bound")


def create_vtyp_records(writer: PluginWriter, export_dir: str = None,
                        by_type: dict = None):
    """Create custom VTYP records for every race the output plugin can voice.

    Emits the fixed Oblivion set first so its FormIDs never move, then the
    plugin's own races. Updates VOICE_TYPE_MAP so NPC_ converters resolve them.
    A FO3/FNV plugin authors its voice types outright, so those are emitted
    under their own EditorIDs instead of being derived from race.

    See: docs/commentary/tes5_import_dialogue.md#voice-types-are-created-from-scratch
    See: docs/commentary/tes4_export_falloutnv.md#voice-files
    """
    edid_to_fid: dict = {}

    def _emit(vtyp_edid: str, gender: str) -> int:
        """Write one VTYP once, returning its FormID."""
        fid = edid_to_fid.get(vtyp_edid)
        if fid is not None:
            return fid
        edid_to_fid[vtyp_edid] = write_vtyp(writer, vtyp_edid, gender == 'Female')
        return edid_to_fid[vtyp_edid]

    for vtyp_edid, (race_edid, gender) in CUSTOM_VTYP_EDIDS.items():
        set_voice_type(race_edid, gender, _emit(vtyp_edid, gender))

    if by_type is not None and by_type.get('VTYP'):
        _emit_authored_vtyps(by_type['VTYP'], _emit)
        return

    if export_dir:
        _emit_race_vtyps(export_dir, _emit, edid_to_fid)
