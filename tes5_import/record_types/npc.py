"""NPC_ conversion: the humanoid actor, its stats, race, voice and head parts.

Everything here is NPC-only; what CREA also needs lives in actor_common.

See: docs/commentary/tes5_import_actors.md
"""

import struct
from functools import partial

from asset_convert.character.hair_plan import (ENDS, mesh_name_family, output_model_path,
                                               output_tri_path, variant_edid,
                                               variant_tag)
from ..base.master_export import values_of
from ..actors import hair_variants
from ..actors.actor_spells import authored_spells, spell_list_subs
from ..actors.combat_style import actor_combat_style
from ..actors.confidence import flee_memberships, flee_spells
from ..actors.stat_factions import stat_memberships
from ..base.constants import TES5_SKILL_ORDER
from ..actors.creature_levels import TES5_HEALTH_LEVEL_BONUS
from ..actors.creature_races import get_creature_race, spell_record
from ..actors.creature_speakers import RIG
from ..actors.disease_contact import HUMANOID_ATTACKS, actor_diseases, attack_subs
from ..packages.continue_in_combat_falloutnv import ecor_subrecord
from ..actors import npc_face_morrowind as morrowind_faces
from ..actors.npc_face_mapper import build_face_tail_subs, build_pnam_subs
from ..actors.leveled_actors import template_npc
from ..actors.stand_in_wear import outfit_of
from ..actors.outfits import split_inventory
from ..actors.vampirism_morrowind import carrier_bloods
from ..packages.actor_wiring import (CSTY_DEFAULT, DPLT_NPC_LIST, authored_packages,
                                     default_package_list, npc_packages, stand_still_list)
from ..base.equivalents import map_hair_color
from ..base.owned_records import EVIL_FACTION, WELL_KNOWN_PROPERTIES
from ..base.race_factions import race_faction
from .actor_common import (NAM5_UNKNOWN, SOUND_LEVEL_NORMAL,
                           attacks_player_on_sight, disposition_ranks, in_evil_faction, no_crime_victim,
                           build_aidt, build_outfit, origin_memberships,
                           get_trainer_class_fid, get_trainer_faction_fid,
                           get_vendor_faction_fids_for_actor, inventory_subs, read_items,
                           resolve_actor_voice, resolve_npc_race)
from ..base.writer import pack_snam
from .common import (
    get_float,
    get_formid,
    get_int,
    get_str,
    pack_formid_subrecord,
    pack_obnd,
    pack_record,
    pack_string_subrecord,
    pack_subrecord,
    pack_uint8_subrecord,
    pack_uint32_subrecord,
    prefix_path,
)
from .crime import IS_GUARD_FACTION, crime_faction, is_guard_class
from .actors_falloutnv import npc_health
from .repair_service import repair_faction_of
from .spell_tomes import tome_items
from .npc_morrowind import TES5_RACE_BASE_HEALTH, is_morrowind_npc, tes3_pools

#: TES4 NPC_ ACBS bits that mean the same thing in TES5, Female and No Rumors (0x2000, read by GetNoRumors) included.
_NPC_COMPATIBLE_FLAGS = 0x6C9B

#: TES4 NPC_ ACBS bit 7, PC Level Offset.
_T4N_PC_LEVEL_OFFSET = 0x80

#: ACBS bit 4, Auto calc stats: the only NPCs the engine gives a per-level health bonus.
_AUTO_CALC_STATS = 0x10

#: Export key: the source game leaves this actor standing until a script moves it (Redguard has no AI packages).
STANDS_STILL = 'StandsStill'


# ---------------------------------------------------------------------------
#   Stats
# ---------------------------------------------------------------------------


#: TES4 NPC_ DATA skill -> the TES5 skills it feeds (the higher value wins). See: docs/plans/character_sheet.md#folding
_TES4_SKILL_TO_TES5 = {
    "Armorer": ("Smithing",), "Blade": ("OneHanded", "TwoHanded"), "Block": ("Block",),
    "Blunt": ("OneHanded", "TwoHanded"), "HandToHand": ("OneHanded",),
    "HeavyArmor": ("HeavyArmor",), "Alchemy": ("Alchemy",),
    "Alteration": ("Alteration",), "Conjuration": ("Conjuration",),
    "Destruction": ("Destruction",), "Illusion": ("Illusion",),
    "Mysticism": ("Alteration",), "Restoration": ("Restoration",),
    "LightArmor": ("LightArmor",), "Marksman": ("Marksman",),
    "Mercantile": ("Speechcraft",), "Security": ("Lockpicking",),
    "Sneak": ("Sneak", "Pickpocket"), "Speechcraft": ("Speechcraft",),
    "Enchant": ("Enchanting",),
}


def _pools(rec: dict) -> tuple:
    """(health, magicka, fatigue): authored, else a TES3 autocalc NPC's derived ones.

    See: docs/commentary/tes5_import_actors.md#morrowind-health-is-absolute
    """
    derived = tes3_pools(get_str(rec, 'EditorID'))
    health = npc_health(rec) if 'DATA.BaseHealth' in rec else get_int(rec, 'DATA.Health', derived.get('health', 50))
    return (health,
            get_int(rec, 'ACBS.SpellPoints', derived.get('magicka', 0)),
            get_int(rec, 'ACBS.Fatigue', derived.get('fatigue', 100)))


def npc_skills_dnam(rec: dict) -> bytes:
    """Build TES5 NPC_ DNAM subrecord (52 bytes, skills + stats)."""
    dnam = bytearray(52)
    skill_vals = {}
    for tes4_name, tes5_names in _TES4_SKILL_TO_TES5.items():
        val = get_int(rec, f'DATA.{tes4_name}')
        for tes5_name in tes5_names if val else ():
            skill_vals[tes5_name] = max(skill_vals.get(tes5_name, 0), val)
    for i, skill_name in enumerate(TES5_SKILL_ORDER):
        dnam[i] = min(skill_vals.get(skill_name, 15), 255)
    struct.pack_into('<3H', dnam, 36, *(max(0, min(pool, 65535)) for pool in _pools(rec)))
    return bytes(dnam)


def _health_and_level(tes4_health: int, tes4_level: int, tes5_flags: int) -> tuple:
    """Final health pool -> (ACBS.HealthOffset, ACBS.Level) for an NPC.

    Chosen so the engine's own calculation reproduces the source total exactly.
    Only an Auto-calc-stats actor gets a level term from the engine; a manual
    one is race base plus offset. An auto-calc pool past the int16 offset is
    spent through the Level term instead of being clamped. A PC-Level-Mult
    actor keeps only the race-base subtraction, since its level term tracks the
    player and is unknown at author time.

    See: docs/commentary/tes5_import_actors.md#health-offset
    """
    offset = tes4_health - TES5_RACE_BASE_HEALTH
    if tes5_flags & _T4N_PC_LEVEL_OFFSET:
        return max(-32768, min(offset, 32767)), 1000

    level = max(1, min(tes4_level, 65535))
    if not tes5_flags & _AUTO_CALC_STATS:
        return max(-32768, min(offset, 32767)), level
    offset -= (level - 1) * TES5_HEALTH_LEVEL_BONUS
    if offset > 32767:
        need = tes4_health - TES5_RACE_BASE_HEALTH - 32767
        level = max(level, min(65535, -(-need // TES5_HEALTH_LEVEL_BONUS) + 1))
        offset = tes4_health - TES5_RACE_BASE_HEALTH - (level - 1) * TES5_HEALTH_LEVEL_BONUS
    return max(-32768, min(offset, 32767)), level


def npc_acbs(rec: dict) -> bytes:
    """Build TES5 NPC_ ACBS payload (24 bytes) from a TES4 NPC_ record.

    Shared by convert_NPC_ and the override path (override_builder), so an
    authored ACBS/attribute change patches the exact bytes conversion writes.

    Layout per xEdit wbDefinitionsTES5. Magicka and Stamina offsets are deltas
    from the race base (SpellPoints, Fatigue).

    See: docs/commentary/tes5_import_actors.md#health-offset
    """
    tes4_flags = get_int(rec, 'ACBS.Flags')
    calc_min = get_int(rec, 'ACBS.CalcMin', 1)
    calc_max = get_int(rec, 'ACBS.CalcMax', 100)
    tes5_acbs_flags = tes4_flags & _NPC_COMPATIBLE_FLAGS
    health, magicka, fatigue = _pools(rec)
    health_offset, tes5_level = _health_and_level(
        health, get_int(rec, 'ACBS.Level', 1), tes5_acbs_flags)
    magicka_offset = max(-32768, min(magicka - TES5_RACE_BASE_HEALTH, 32767))
    stamina_offset = max(-32768, min(fatigue - TES5_RACE_BASE_HEALTH, 32767))
    return struct.pack('<IhhHHHHhHhH',
                       tes5_acbs_flags, magicka_offset, stamina_offset, tes5_level,
                       min(calc_min, 65535), min(calc_max, 65535),
                       100, 0, 0, health_offset, 0)


def _npc_snams(rec: dict, vendor_fids: list, trainer_clas_fid: int) -> bytes:
    """Every faction this NPC joins, in subrecord order.

    Its authored TES4 factions, then the vendor factions -- the shared
    per-service one that gates barter dialogue plus, for a chest-backed
    merchant, the dedicated one whose VENC stocks the menu -- then the trainer
    faction that gates the generated Training topic, then the plugin-origin
    marker, which keeps this file's unscoped dialogue off another converted
    plugin's actors, then the flee, race and stat factions, then crime.

    See: docs/commentary/tes5_import_actors.md#vendor-factions
    """
    subs = b''
    for i in range(get_int(rec, 'FactionCount')):
        subs += pack_snam(get_formid(rec, f'Faction[{i}].FormID'),
                           get_int(rec, f'Faction[{i}].Rank'))
    for vfid in vendor_fids:
        subs += pack_snam(vfid)
    if trainer_clas_fid and get_trainer_faction_fid():
        subs += pack_snam(get_trainer_faction_fid())
    if repair_faction_of(rec):
        subs += pack_snam(repair_faction_of(rec))
    for origin_fid in origin_memberships():
        subs += pack_snam(origin_fid)
    for flee_fid, rank in flee_memberships(rec):
        subs += pack_snam(flee_fid, rank)
    race_fact = race_faction(get_formid(rec, 'RNAM.Race'))
    if race_fact:
        subs += pack_snam(race_fact)
    if WELL_KNOWN_PROPERTIES.get(EVIL_FACTION) and in_evil_faction(rec):
        subs += pack_snam(WELL_KNOWN_PROPERTIES[EVIL_FACTION])
    for stat_fid, rank in stat_memberships(rec) + disposition_ranks(rec):
        subs += pack_snam(stat_fid, rank)
    return subs + _crime_snams(rec)


def _crime_faction_of(rec: dict) -> int:
    """The crime faction this NPC reports to; 0 for one that hunts the player or is no crime victim.

    See: docs/commentary/tes5_import_actors.md#evil-factions
    """
    if (attacks_player_on_sight(rec) or no_crime_victim(rec)) and \
            not is_guard_class(get_formid(rec, 'CNAM.Class')):
        return 0
    return crime_faction(get_formid(rec, 'FormID'))


def _crime_snams(rec: dict) -> bytes:
    """Membership in the NPC's crime faction, and IsGuardFaction for a guard."""
    subs = b''
    crime = _crime_faction_of(rec)
    if crime:
        subs += pack_snam(crime)
    if is_guard_class(get_formid(rec, 'CNAM.Class')):
        subs += pack_snam(IS_GUARD_FACTION)
    return subs


def _hair_color_fid(rec: dict, writer) -> int:
    """HCLF: a named color's own CLFM, a Morrowind hair texture's nearest vanilla color, else the authored HCLR's CLFM."""
    named = morrowind_faces.named_hair_color(rec)
    if named and writer is not None:
        return hair_color_formid(writer, *named)
    mw_rgb = morrowind_faces.hair_color(rec)
    if mw_rgb:
        return map_hair_color(*mw_rgb)
    rgb = (get_int(rec, 'HCLR.R', 100), get_int(rec, 'HCLR.G', 80),
           get_int(rec, 'HCLR.B', 60))
    return hair_color_formid(writer, *rgb) if writer is not None else map_hair_color(*rgb)


def _appearance_subs(rec: dict, race_edid: str, gender: str, writer,
                     skyrim_race: int) -> bytes:
    """Head parts, hair color, combat style and the four required NAM slots.

    ZNAM is the converted combat style; a source whose styles are not
    converted keeps the vanilla default for an authored one. NAM6/NAM7 are
    neutral 1.0 so the race's own scale applies, except a Morrowind NPC's
    weight, which takes its race's vanilla weight.

    See: docs/commentary/tes5_import_actors.md#required-nam-subrecords
    """
    female = gender == 'Female'
    subs = b'' if rec.get(RIG) else build_pnam_subs(rec, race_edid, gender, writer)
    if morrowind_faces.is_morrowind_face(rec):
        subs += morrowind_faces.head_part_subs(rec, skyrim_race, female)
    if not rec.get(RIG):
        subs += pack_formid_subrecord('HCLF', _hair_color_fid(rec, writer))

    style = actor_combat_style(rec) or (CSTY_DEFAULT if get_formid(rec, 'ZNAM.CombatStyle') else 0)
    if style:
        subs += pack_formid_subrecord('ZNAM', style)

    subs += pack_subrecord('NAM5', NAM5_UNKNOWN)
    subs += pack_subrecord('NAM6', struct.pack('<f', get_float(rec, 'Height', 1.0)))
    weight = (morrowind_faces.weight(rec, skyrim_race, female)
              if morrowind_faces.is_morrowind_face(rec) else None)
    subs += pack_subrecord('NAM7', struct.pack('<f', 1.0 if weight is None else weight))
    subs += pack_uint32_subrecord('NAM8', SOUND_LEVEL_NORMAL)
    return subs


def _identity_subs(rec: dict, skyrim_race: int, gender: str, carried: list,
                   vendor_fid: int, trainer_clas_fid: int, writer) -> bytes:
    """Death item through DNAM: the record's identity, stats and behaviour.

    A trainer NPC gets its synthesized CLAS clone; FULL follows CNAM in TES5
    subrecord order.

    See: docs/commentary/tes5_import_actors.md#package-order
    """
    subs = b''
    inam = get_formid(rec, 'INAM.DeathItem')
    if inam:
        subs += pack_formid_subrecord('INAM', inam)

    voice = resolve_actor_voice(rec, gender)
    if voice:
        subs += pack_formid_subrecord('VTCK', voice)

    subs += pack_formid_subrecord('RNAM', skyrim_race)
    subs += spell_list_subs(authored_spells(rec), flee_spells(rec), writer)
    subs += attack_subs(skyrim_race, HUMANOID_ATTACKS,
                        carrier_bloods(rec) + actor_diseases(rec, spell_record))
    subs += ecor_subrecord(get_formid(rec, 'FormID'), npc_packages(authored_packages(rec)))
    subs += inventory_subs(carried, get_int(rec, 'ACBS.BarterGold') if vendor_fid else 0)
    subs += pack_subrecord('AIDT', build_aidt(rec))

    for pfid in npc_packages(authored_packages(rec)):
        subs += pack_formid_subrecord('PKID', pfid)

    cnam = trainer_clas_fid or get_formid(rec, 'CNAM.Class')
    if cnam:
        subs += pack_formid_subrecord('CNAM', cnam)

    full = get_str(rec, 'FULL')
    if full:
        subs += pack_string_subrecord('FULL', full)

    subs += pack_subrecord('DATA', b'')
    subs += pack_subrecord('DNAM', npc_skills_dnam(rec))
    return subs


def _face_tail(rec: dict, race_edid: str, gender: str, skyrim_race: int) -> bytes:
    """FTST..TIAS, with a Morrowind NPC's measured sliders and head-texture skin."""
    if not morrowind_faces.is_morrowind_face(rec):
        return build_face_tail_subs(rec, race_edid, gender, skyrim_race)
    return build_face_tail_subs(
        rec, race_edid, gender, skyrim_race,
        morrowind_faces.face_morphs(rec, skyrim_race, gender == 'Female'),
        morrowind_faces.skin_color(rec))


def convert_NPC_(rec: dict, writer=None) -> bytes:
    """NPC_ → NPC_ with TES5 restructuring.

    Imports get_object_vmad in the body to break the cycle through
    object_scripts -> constants -> this module.

    See: docs/commentary/tes5_import_actors.md#required-nam-subrecords

    Correct TES5 subrecord order (from wbDefinitionsTES5.pas):
    EDID VMAD OBND ACBS SNAM[] INAM VTCK TPLT RNAM SPCT SPLO[]
    DEST WNAM ANAM ATKR ATKD/ATKE SPOR OCOR GWOR ECOR PRKZ PRKR[]
    COCT CNTO[] AIDT PKID[] KSIZ KWDA CNAM FULL SHRT DATA DNAM
    PNAM[] HCLF ZNAM GNAM NAM5 NAM6 NAM7 NAM8 DOFT SOFT ...
    """
    if rec.get('Template'):
        return template_npc(rec, writer)
    race_edid, skyrim_race, gender = resolve_npc_race(rec)
    if rec.get(RIG):
        skyrim_race = get_creature_race(get_formid(rec, RIG) & 0x00FFFFFF) or skyrim_race

    subs = b''
    edid = get_str(rec, 'EditorID')
    if edid:
        subs += pack_string_subrecord('EDID', edid)

    from ..base.object_scripts import get_object_vmad
    subs += get_object_vmad(get_formid(rec, 'FormID'))
    subs += pack_obnd(-12, -12, 0, 12, 12, 60)
    subs += pack_subrecord('ACBS', npc_acbs(rec))

    trainer_clas_fid = get_trainer_class_fid(get_formid(rec, 'FormID'))
    vendor_fids = get_vendor_faction_fids_for_actor(get_formid(rec, 'FormID'))
    subs += _npc_snams(rec, vendor_fids, trainer_clas_fid)
    vendor_fid = vendor_fids[0] if vendor_fids else 0

    outfit_fids, carried = split_inventory(read_items(rec))
    carried += tome_items(get_formid(rec, 'FormID'))
    subs += _identity_subs(rec, skyrim_race, gender, carried,
                           vendor_fid, trainer_clas_fid, writer)

    subs += _appearance_subs(rec, race_edid, gender, writer, skyrim_race)

    own_outfit = outfit_of(rec, writer)
    if own_outfit:
        subs += pack_formid_subrecord('DOFT', own_outfit)
    elif writer is not None and outfit_fids:
        subs += pack_formid_subrecord(
            'DOFT', build_outfit(writer, (edid or 'NPC') + '_Outfit',
                                  outfit_fids, get_formid(rec, 'FormID')))

    standing = stand_still_list() if is_morrowind_npc(rec) or get_int(rec, STANDS_STILL) else DPLT_NPC_LIST
    subs += pack_formid_subrecord('DPLT', default_package_list(authored_packages(rec), standing))
    crime = _crime_faction_of(rec)
    if crime:
        subs += pack_formid_subrecord('CRIF', crime)
    if not rec.get(RIG):
        subs += _face_tail(rec, race_edid, gender, skyrim_race)

    return pack_record('NPC_', get_formid(rec, 'FormID'), get_int(rec, 'RecordFlags'), subs)


# ---------------------------------------------------------------------------
#   Head parts
# ---------------------------------------------------------------------------


def convert_EYES(rec: dict) -> bytes:
    """EYES is not emitted; build_pnam_subs maps eyes onto vanilla HDPTs."""
    return b''


#: HDPT.PNAM 'Type' enum (xEdit wbDefinitionsTES5): 3 = Hair.
HDPT_TYPE_HAIR = 3
HDPT_TYPE_MISC = 0

#: HDPT.DATA bits: 0 Playable, 1 Male, 2 Female, 3 IsExtraPart, 4 UseSolidTint.
HDPT_FLAG_PLAYABLE = 0x01
HDPT_FLAG_MALE = 0x02
HDPT_FLAG_FEMALE = 0x04
HDPT_FLAG_EXTRA = 0x08

#: HDPT.NAM0 Part Type 1 (Tri); the engine ignores a races-tri on hair.
HDPT_PART_TRI = 1

#: RNAM Valid Races FLSTs (Skyrim.esm); see tes5_import_actors.md.
HDPT_RNAM_HUMANS = 0x000A8023
HDPT_RNAM_ELVES = 0x000A8024
HDPT_RNAM_ORC = 0x000A8032
HDPT_RNAM_ARGONIAN = 0x000A8039
HDPT_RNAM_KHAJIIT = 0x000A8036
HDPT_RNAM_REDGUARD = 0x000A803B
HDPT_RNAM_DREMORA = 0x000A8027
HDPT_RNAM_ALL_MINUS_BEAST = 0x000A803F
HDPT_RNAM_CHILDREN = 0x000A803C

#: EditorID token -> its RNAM list; specific elf races precede bare 'elf'.
_HDPT_RNAM_BY_EDID = (
    ('argonian', HDPT_RNAM_ARGONIAN),
    ('khajiit', HDPT_RNAM_KHAJIIT),
    ('orc', HDPT_RNAM_ORC),
    ('dremora', HDPT_RNAM_DREMORA),
    ('darkelf', HDPT_RNAM_ELVES),
    ('highelf', HDPT_RNAM_ELVES),
    ('woodelf', HDPT_RNAM_ELVES),
    ('elf', HDPT_RNAM_ELVES),
    ('redguard', HDPT_RNAM_REDGUARD),
)


def _hdpt_valid_races(edid: str) -> int:
    """The Valid Races FLST for a converted Oblivion hair.

    Race-specific hair goes on that race's list; anything Oblivion did not name
    for a race (Cropped, Ponytail, MediumLength, Blindfold, the styleNN set)
    is generic and goes on HeadPartsAllRacesMinusBeast, matching how Oblivion
    offered those styles to every non-beast race.

    See: docs/commentary/tes5_import_actors.md#hdpt-valid-races
    """
    low = (edid or '').lower()
    for token, flst in _HDPT_RNAM_BY_EDID:
        if token in low:
            return flst
    for token in _HUMAN_HAIR_TOKENS:
        if token in low:
            return HDPT_RNAM_HUMANS
    return HDPT_RNAM_ALL_MINUS_BEAST


#: Human-named styles Oblivion did not tag with a race token.
_HUMAN_HAIR_TOKENS = ('nord', 'imperial', 'breton')

#: Hair head family -> the Valid Races FLST its variants carry (see hair_plan).
FAMILY_RNAM = {'human': HDPT_RNAM_HUMANS, 'dremora': HDPT_RNAM_DREMORA,
               'elves': HDPT_RNAM_ELVES, 'orc': HDPT_RNAM_ORC,
               'khajiit': HDPT_RNAM_KHAJIIT, 'argonian': HDPT_RNAM_ARGONIAN,
               'child': HDPT_RNAM_CHILDREN}

#: CLFM.FNAM 'Playable' -- vanilla hair colors are all playable.
_CLFM_PLAYABLE = 1


def hair_color_formid(writer, r: int, g: int, b: int) -> int:
    """CLFM FormID for an authored Oblivion hair color, generating it once.

    Keyed on the authored RGB, so the same color always lands on the same id.
    One record per DISTINCT color, not per actor.

    See: docs/commentary/tes5_import_actors.md#hair-color
    """
    r = max(0, min(255, int(r)))
    g = max(0, min(255, int(g)))
    b = max(0, min(255, int(b)))
    key = (r, g, b)
    fid = writer.derive_formid('CLFM_HAIR', key)

    cache = getattr(writer, '_tes4_hair_colors', None)
    if cache is None:
        cache = set()
        writer._tes4_hair_colors = cache
    if key in cache:
        return fid
    cache.add(key)

    subs = pack_string_subrecord('EDID', 'TES4HairColor%02X%02X%02X' % key)
    subs += pack_string_subrecord('FULL', 'Hair %02X%02X%02X' % key)
    subs += pack_subrecord('CNAM', struct.pack('<4B', r, g, b, 0))
    subs += pack_subrecord('FNAM', struct.pack('<I', _CLFM_PLAYABLE))
    writer.add_record('CLFM', pack_record('CLFM', fid, 0, subs))
    return fid


def hair_variant_formid(writer, source_fid: int, bucket: int,
                        female: bool, base_female: bool,
                        group: str = '') -> int:
    """The HDPT FormID for one (hair, length step, gender, family) variant.

    The BASE variant -- step 0 of the hair's base gender in its home family
    (tag '') -- keeps the SOURCE FormID, so an NPC whose LNAM is 0 resolves
    straight through its HNAM.  Every other variant derives from authored
    data only: the masked source id, the step, the gender ('F') and the
    family tag (hair_plan.FAMILY_TAG).
    """
    if bucket <= 0 and female == base_female and not group:
        return source_fid
    key = (source_fid & 0x00FFFFFF, bucket)
    if female:
        key = key + ('F',)
    if group:
        key = key + (group,)
    return writer.derive_formid('HDPT_HAIR', key)


def convert_HAIR(rec: dict, *, writer=None) -> bytes:
    """HAIR -> HDPT (Type 3 / Hair): the base record, side-emitting every planned variant.

    See: docs/commentary/asset_convert_armor.md#hair-variants-follow-the-wearer
    """
    e = hair_variants.entry_for(rec)
    if writer is not None:
        emit_hair_variants(rec, e, writer)
    return _hair_hdpt(rec, e, e['base'], 0, writer)


def emit_hair_variants(rec: dict, e: dict, writer) -> int:
    """Add an HDPT for each planned variant of a hair but its base; returns how many."""
    fid = get_formid(rec, 'FormID')
    extra = sorted(v for v in e['variants'] if v != e['base'])
    for v in extra:
        vid = hair_variant_formid(writer, fid, v.bucket, v.female,
                                  e['base'].female, variant_tag(v, e))
        writer.add_record('HDPT', _hair_hdpt(rec, e, v, vid, writer))
    return len(extra)


def emit_master_hair_variants(writer, master_export) -> int:
    """Emit the HDPTs this plugin adds to its masters' hairs; returns how many."""
    recs = {get_formid(r, 'FormID') & 0x00FFFFFF: r
            for r in values_of(master_export, 'HAIR')}
    return sum(emit_hair_variants(recs[fid], e, writer)
               for fid, e in hair_variants.master_extras().items() if fid in recs)


def _hair_hdpt(rec: dict, e: dict, v, fid: int, writer=None) -> bytes:
    """Pack the HDPT of one planned hair variant (fid 0 keeps the source FormID).

    With a `writer`, also adds the extra part that draws the hair's see-through ends.
    See: docs/commentary/asset_convert_facegen.md#hair-layers
    """
    mesh = mesh_name_family(v, e)
    home = v.family == e['home']
    model = e['model']
    edid = variant_edid(e['edid'], v.bucket, v.female, None if home else v.family)
    build = partial(
        _build_hdpt, rec,
        model_override=(output_model_path(model, v.bucket, v.female, mesh)
                        if model else ''),
        tri_path=(output_tri_path(model, v.bucket, v.female, mesh)
                  if model and e['has_tri'] else ''),
        female=v.female,
        rnam_override=0 if home and not e['generic'] else FAMILY_RNAM[v.family])
    ends = 0
    if writer is not None and model:
        ends = writer.derive_formid('HDPT_HAIR_ENDS', (get_formid(rec, 'FormID') & 0x00FFFFFF, v.bucket,
                                                       'F' if v.female else 'M', variant_tag(v, e)))
        writer.add_record('HDPT', build(edid_override=edid + ENDS, fid_override=ends, extra=True))
    return build(edid_override=edid, fid_override=fid, ends=ends)


def _build_hdpt(rec: dict, *, model_override: str = '',
                tri_path: str = '', edid_override: str = '',
                fid_override: int = 0, female: bool = False,
                rnam_override: int = 0, ends: int = 0, extra: bool = False) -> bytes:
    """Pack one HDPT: a hair whose extra part is `ends`, or with `extra` such a part.

    `tri_path` names the emitted Skyrim .tri, the SkinnyMorph slot the engine
    reads for head parts. Each variant's mesh is fitted to ONE gender's head,
    so the record is single-gender by construction. PNAM is required -- the CK
    rejects the record without it -- and RNAM gives group variants their
    group's list while race-named hair keys off the SOURCE EditorID.

    See: docs/commentary/tes5_import_actors.md#hdpt-valid-races
    """
    subs = b''

    edid = edid_override or get_str(rec, 'EditorID')
    if edid:
        subs += pack_string_subrecord('EDID', edid)

    full = get_str(rec, 'FULL')
    if full:
        subs += pack_string_subrecord('FULL', full)

    model = model_override or get_str(rec, 'Model.MODL')
    if model:
        subs += pack_string_subrecord('MODL', prefix_path(model))
        subs += pack_subrecord('MODT', struct.pack('<III', 2, 0, 0))

    flags = HDPT_FLAG_PLAYABLE | (
        HDPT_FLAG_FEMALE if female else HDPT_FLAG_MALE) | HDPT_FLAG_EXTRA * extra
    subs += pack_uint8_subrecord('DATA', flags)

    subs += pack_uint32_subrecord('PNAM', HDPT_TYPE_MISC if extra else HDPT_TYPE_HAIR)
    if ends:
        subs += pack_formid_subrecord('HNAM', ends)

    if tri_path:
        subs += pack_uint32_subrecord('NAM0', HDPT_PART_TRI)
        subs += pack_string_subrecord('NAM1', prefix_path(tri_path))

    subs += pack_formid_subrecord(
        'RNAM', rnam_override or _hdpt_valid_races(get_str(rec, 'EditorID')))

    fid = fid_override or get_formid(rec, 'FormID')
    return pack_record('HDPT', fid, get_int(rec, 'RecordFlags'), subs)
