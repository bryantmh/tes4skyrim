"""FO3/FNV equipment: weapon animation types and biped slots.

Skyrim's only ranged animations are Bow and Crossbow, so every firearm becomes
a Crossbow: it aims flat and fires a projectile, where a bow is drawn and arced.
ETYP, BIDS, BAMT, INAM, NAM9 and NAM8 all key off the anim type, so that one
substitution carries the whole record.

FO3/FNV biped flags are a 20-bit field that shares only bits 0-2 with
Oblivion's 16-bit one, so the slot table is selected by source game.

See: docs/commentary/tes4_export_falloutnv.md#weapons-guns-become-crossbows
See: docs/commentary/tes4_export_falloutnv.md#fnv-biped-slots
"""

import json
import os
import struct

from asset_convert.havok.gun_vocabulary_falloutnv import (ANIM_TYPE_CLASS,
                                                          ATTACK_ACTIONS,
                                                          ATTACK_ANIMS,
                                                          GUN_CLASSES,
                                                          HAND_TO_HAND_TYPE,
                                                          HOLSTER_NODE,
                                                          RELOAD_LETTERS,
                                                          THROWN_TYPES)

from ..actors.stat_factions import FALLOUT_SKILL_AVS
from ..base.equivalents import WEAPON_ANIM_CROSSBOW, WEAPON_ANIM_HAND_TO_HAND
from ..base.master_export import records_of
from .bodypart_falloutnv import SIDECAR_DIR, source_file
from .projectile_falloutnv import fuse_seconds, gun_ammo, is_junk_gun, is_lobber, mine_block
from .scope_falloutnv import scope_model
from .sound import get_soun_identity, sndr_editor_id
from .common import (get_float, get_formid, get_int, get_str, pack_obnd, pack_record, pack_string_subrecord,
                     pack_subrecord, prefix_path)
from .weapon_mod_falloutnv import mod_rows
from .world_falloutnv import is_fallout_source

#: Skyrim.esm fArmorScalingFactor: the percent of a hit each armor point takes off (capped at fMaxArmorRating 80).
SKYRIM_PERCENT_PER_POINT = 0.12

def is_gun(rec: dict) -> bool:
    """Whether the WEAP is a FO3/FNV firearm: its authored anim type has a gun class (FalloutRuntime routes it).

    See: docs/commentary/tes4_export_falloutnv.md#weapons-guns-become-crossbows
    """
    return get_int(rec, 'DNAM.FalloutAnimType', -1) in ANIM_TYPE_CLASS


#: DNAM Flags1 bits Skyrim's DNAM Flags keeps: ignores resistance, can't drop, embedded, non-playable.
_KEPT_WEAPON_FLAGS = 0x01 | 0x08 | 0x20 | 0x80


def weapon_flags(rec: dict) -> int:
    """The FO3/FNV DNAM Flags1 bits that mean the same in Skyrim's DNAM Flags.

    See: docs/commentary/tes4_export_falloutnv.md#embedded-weapons
    """
    return get_int(rec, 'DNAM.Flags1') & _KEPT_WEAPON_FLAGS


#: DNAM Flags1 bits of a gun no player holds: embedded in an actor, non-playable.
_NOT_HELD = 0x20 | 0x80

#: DNAM Flags 2 bits an NPC goes by, the same in both games: player only, NPCs use ammo, range fixed, not in combat.
_KEPT_FLAGS2 = 0x01 | 0x02 | 0x20 | 0x40


def gun_flags2(rec: dict) -> int:
    """The DNAM Flags 2 bits of a gun or thrown weapon that mean the same in Skyrim; 0 for anything else."""
    return get_int(rec, 'DNAM.Flags2') & _KEPT_FLAGS2 if is_gun(rec) else 0


def embedded_node_subs(rec: dict) -> bytes:
    """NNAM, the actor node an embedded weapon is and fires from, or nothing."""
    node = rec.get('NNAM')
    return pack_string_subrecord('NNAM', node) if node else b''


def refine_anim_type(rec: dict, anim_type: int) -> int:
    """Crossbow for a FO3/FNV firearm, HandToHand for its hand-to-hand weapon, else the given type unchanged.

    See: docs/commentary/tes4_export_falloutnv.md#the-animation-mapping
    """
    if is_gun(rec):
        return WEAPON_ANIM_CROSSBOW
    if get_int(rec, 'DNAM.FalloutAnimType', -1) == HAND_TO_HAND_TYPE:
        return WEAPON_ANIM_HAND_TO_HAND
    return anim_type


def gun_speed(rec: dict, speed: float) -> float:
    """A gun's speed: its shots per second when automatic (the graph scales
    the loop clip by its duration), else its AnimAttackMult.
    See: docs/commentary/asset_convert_falloutnv.md#automatic-fire-rate
    """
    if not is_gun(rec):
        return speed
    if get_int(rec, 'DNAM.Flags1', 0) & 0x02:
        rate = (get_float(rec, 'DNAM.ShotsPerSec', 0.0)
                or get_float(rec, 'DNAM.FireRate', 0.0))
        if rate > 0:
            return rate
    mult = get_float(rec, 'DNAM.AnimAttackMult', 0.0)
    return mult if mult > 0 else speed


#: TES5 AMMO DATA flag: the ammo is an arrow, never loadable by a crossbow.
_AMMO_NON_BOLT = 0x04


def ammo_flags(tes4_flags: int) -> int:
    """TES5 AMMO flags: a bolt for a FO3/FNV round, an arrow for TES4."""
    bolt = tes4_flags & 0x01
    return bolt if is_fallout_source() else bolt | _AMMO_NON_BOLT


def dry_fire_sound(rec: dict) -> str:
    """The SNDR EditorID of the gun's TNAM (Sound - Gun - No Ammo), '' if none.
    See: docs/commentary/tes_runtime_guns.md#dry-fire
    """
    soun = get_formid(rec, 'TNAM')
    if not soun:
        return ''
    edid, _ = get_soun_identity(soun)
    return sndr_editor_id(edid, soun)


def is_thrown(rec: dict) -> bool:
    """Whether the WEAP is a grenade, mine or thrown weapon: each attack spends one of it."""
    return get_int(rec, 'DNAM.FalloutAnimType', -1) in THROWN_TYPES


#: TES5 AMMO DATA flag Non-Playable: a throw's round never shows in the inventory.
_AMMO_NON_PLAYABLE = 0x02


def thrown_ammo_id(rec: dict, writer) -> int:
    """The FormID of the hidden round a thrown weapon launches, derived from the weapon's own."""
    return writer.derive_formid('THROWN_AMMO', get_formid(rec, 'FormID'))


def add_hidden_round(rec: dict, writer, projectile: int) -> None:
    """Add the hidden, damageless AMMO carrying `projectile` that FalloutRuntime throws.

    See: docs/commentary/tes_runtime_guns.md#thrown
    """
    subs = pack_string_subrecord('EDID', f"TES4_{get_str(rec, 'EditorID')}_Thrown") + pack_obnd()
    subs += pack_subrecord('DATA', struct.pack('<IIfIf', projectile, _AMMO_NON_PLAYABLE, 0.0, 0, 0.0))
    writer.add_record('AMMO', pack_record('AMMO', thrown_ammo_id(rec, writer), 0, subs))


def add_thrown_ammo(rec: dict, writer) -> None:
    """Add the hidden round, with the gun's own projectile, of a FO3/FNV thrown weapon or a gun that throws junk."""
    if writer is not None and fires_hidden_round(rec):
        add_hidden_round(rec, writer, get_formid(rec, 'DNAM.Projectile'))


def fires_hidden_round(rec: dict) -> bool:
    """Whether the WEAP's round is a hidden one of its own: it throws itself, or junk."""
    return is_thrown(rec) or (is_gun(rec) and is_junk_gun(rec))


def _ammo_entries(rec: dict, plugin: str, writer) -> list:
    """The sidecar's ammo list: the gun's rounds, or its own hidden round."""
    ammo = [thrown_ammo_id(rec, writer)] if fires_hidden_round(rec) and writer else gun_ammo(rec)
    return [{'id': f'{a & 0xFFFFFF:06X}', 'file': source_file(a, plugin)} for a in ammo]


#: DNAM Flags1 bit "Don't Use 1st Person IS Animations".
_NO_FIRST_AIM = 0x40

#: DNAM Flags2 bits "No Jam After Reload" and "Don't Use 3rd Person IS Animations".
_NO_JAM_AFTER_RELOAD, _NO_THIRD_AIM = 0x04, 0x100


def gun_profile(rec: dict, plugin: str = '', writer=None) -> dict:
    """A gun WEAP's graph variables, ammo, projectile, dry-fire sound and holster node, or None.

    Indices follow gun_graph_falloutnv: class into GUN_CLASSES, reload into
    RELOAD_LETTERS, attack into ATTACK_ACTIONS (-1 = the class default). A
    thrown weapon or a `hopper` gun (it throws junk) has no magazine and fires its
    own hidden round; `flight` marks a lobber's (a Havok body); `fuse` is its timer.
    See: docs/commentary/tes_runtime_guns.md#ammo-restriction
    See: docs/commentary/asset_convert_falloutnv.md#holster-draw
    """
    cls = ANIM_TYPE_CLASS.get(get_int(rec, 'DNAM.FalloutAnimType', -1))
    if not cls:
        return None
    reload = get_int(rec, 'DNAM.ReloadAnim', 0)
    attack = ATTACK_ANIMS.get(get_int(rec, 'DNAM.AttackAnim', 255))
    thrown, junk = is_thrown(rec), is_junk_gun(rec)
    proj = get_formid(rec, 'DNAM.Projectile')
    return {'class': GUN_CLASSES.index(cls),
            'holster': HOLSTER_NODE[cls],
            'reload': reload if 0 <= reload < len(RELOAD_LETTERS) else 0,
            'attack': (ATTACK_ACTIONS.index(attack)
                       if attack in ATTACK_ACTIONS else -1),
            'clip_size': 0 if thrown or junk else get_int(rec, 'DATA.ClipSize', 0),
            'auto': 1 if get_int(rec, 'DNAM.Flags1', 0) & 0x02 else 0,
            'thrown': int(thrown),
            'hopper': int(junk),
            'pairs': int(not get_int(rec, 'DNAM.Flags1') & _NOT_HELD),
            'flight': int(is_lobber(proj)),
            'fuse': fuse_seconds(proj),
            'no_reload_jam': int(bool(get_int(rec, 'DNAM.Flags2') & _NO_JAM_AFTER_RELOAD)),
            'aims_third': int(not get_int(rec, 'DNAM.Flags2') & _NO_THIRD_AIM),
            'aims_first': int(not get_int(rec, 'DNAM.Flags1') & _NO_FIRST_AIM),
            'ammo_use': get_int(rec, 'DNAM.AmmoUse', 1),
            'sight_usage': get_float(rec, 'DNAM.SightUsage', 0.0),
            'range': [get_float(rec, f'DNAM.{end}Range', 0.0) for end in ('Min', 'Max')],
            'fire_delay': [get_float(rec, f'DNAM.FireDelay{end}', 0.0) for end in ('Min', 'Max')],
            'casing': prefix_path(get_str(rec, 'MOD2')),
            'dry_sound': dry_fire_sound(rec),
            'sight_fov': get_float(rec, 'DNAM.SightFOV', 0.0) or DEFAULT_SIGHT_FOV,
            'min_spread': get_float(rec, 'DNAM.MinSpread', 0.0),
            'spread': get_float(rec, 'DNAM.Spread', 0.0),
            'skill': FALLOUT_SKILL_AVS.get(get_int(rec, 'DNAM.Skill', -1), '').lower(),
            'projectile': ({'id': f'{proj & 0xFFFFFF:06X}', 'file': source_file(proj, plugin)}
                           if proj and not thrown else None),
            'ammo': _ammo_entries(rec, plugin, writer)}


#: Iron-sight FOV (degrees) for a DNAM Sight FOV of 0. See: docs/commentary/tes_runtime_guns.md#zoom
DEFAULT_SIGHT_FOV = 65.0


def write_gun_sidecar(records: list, plugin_out_dir: str,
                      plugin_name: str, writer=None, scopes=None) -> str:
    """Write every gun WEAP's profile for FalloutRuntime; the path ('' if none).

    Keyed by the plugin-local FormID with its owning file, resolved through
    the engine's load order at DataLoaded; `mines` carries the mine trigger's data,
    `scope` the scope picture `scopes` ({Scope Model: movie}) drew for the gun, `mods` which kit makes which gun.
    """
    guns = {}
    for rec in records:
        prof = gun_profile(rec, plugin_name, writer)
        if prof is None:
            continue
        fid = get_formid(rec, 'FormID')
        prof['file'] = source_file(fid, plugin_name)
        prof['scope'] = (scopes or {}).get(scope_model(rec), '')
        guns[f'{fid & 0xFFFFFF:06X}'] = prof
    if not guns:
        return ''
    return write_runtime_sidecar(plugin_out_dir, plugin_name, 'guns', {
        'guns': guns, 'mines': mine_block(lambda fid: source_file(fid, plugin_name)),
        'mods': mod_rows(records, lambda fid: {'id': f'{fid & 0xFFFFFF:06X}', 'file': source_file(fid, plugin_name)})})


def write_runtime_sidecar(plugin_out_dir: str, plugin_name: str, kind: str, body: dict) -> str:
    """Write `<plugin>.<kind>.json` (version 1, its source plugin, then `body`) for FalloutRuntime; the path."""
    doc = {'version': 1, 'source': os.path.basename(plugin_name), **body}
    stem = os.path.splitext(os.path.basename(plugin_name))[0]
    out_dir = os.path.join(plugin_out_dir, SIDECAR_DIR)
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f'{stem}.{kind}.json')
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(doc, f, indent=1)
    return path


#: FO3/FNV BMDT biped bit of the Pip-Boy.
_PIPBOY_BIT = 1 << 6


def write_armor_sidecar(records: list, plugin_out_dir: str, plugin_name: str, unclaimed) -> str:
    """Write the ARMOs FalloutRuntime handles: Pip-Boys and outfits drawing addons on slots they do not claim.

    `unclaimed(rec)` is the BOD2 mask of an ARMO's addon slots it leaves unclaimed. The path ('' if none).
    See: docs/commentary/asset_convert_falloutnv.md#pipboy-sleeves
    See: docs/commentary/tes4_export_falloutnv.md#biped-addons
    """
    def entry(rec, **extra):
        fid = get_formid(rec, 'FormID')
        return {'id': f'{fid & 0xFFFFFF:06X}', 'file': source_file(fid, plugin_name), **extra}

    pipboys = [entry(r) for r in records if get_int(r, 'BMDT.BipedFlags') & _PIPBOY_BIT]
    addons = [entry(r, slots=mask) for r, mask in ((r, unclaimed(r)) for r in records) if mask]
    if not pipboys and not addons:
        return ''
    return write_runtime_sidecar(plugin_out_dir, plugin_name, 'armor', {'pipboys': pipboys, 'addon_slots': addons})


#: FO3/FNV biped bit -> Skyrim BOD2 bit; Weapon(5) has no slot and is dropped.
FNV_BIPED_SLOT_MAP = {
    0: 0,    # Head -> 30-Head
    1: 1,    # Hair -> 31-Hair
    2: 2,    # Upper Body -> 32-Body
    3: 3,    # Left Hand -> 33-Hands
    4: 29,   # Right Hand -> 59-Right hand
    6: 4,    # PipBoy -> 34-Forearms
    7: 16,   # Backpack -> 46-Unnamed
    8: 5,    # Necklace -> 35-Amulet
    9: 12,   # Headband -> 42-Circlet
    10: 1,   # Hat -> 31-Hair
    11: 12,  # Eye Glasses -> 42-Circlet
    12: 13,  # Nose Ring -> 43-Ears
    13: 13,  # Earrings -> 43-Ears
    14: 14,  # Mask -> 44-Unnamed: masks, glasses and open helmets show the face
    15: 5,   # Choker -> 35-Amulet
    16: 13,  # Mouth Object -> 43-Ears
    17: 17,  # Body AddOn 1 -> 47-Unnamed
    18: 18,  # Body AddOn 2 -> 48-Unnamed
    19: 24,  # Body AddOn 3 -> 54-Unnamed (49 is the lower body, 60 the right forearm)
}


#: FO3/FNV Upper Body is the whole body: it also claims 37-Feet and 49-LowerBody; Hands claims no right hand.
_FNV_BODY_EXTRA = {2: [7, 19], 3: []}


def biped_slot_tables(oblivion_map: dict, oblivion_extra: dict) -> tuple:
    """(slot map, conflict extras) for the source game.

    See: docs/commentary/tes4_export_falloutnv.md#fnv-biped-slots
    """
    if not is_fallout_source():
        return oblivion_map, oblivion_extra
    return FNV_BIPED_SLOT_MAP, {**oblivion_extra, **_FNV_BODY_EXTRA}


#: FO3/FNV ARMA coverage: a hand piece ends at the wrist, since the forearm is the Pip-Boy's slot.
_FNV_COVERAGE_EXTRA = {3: [], 29: []}


def arma_coverage_table(oblivion_coverage: dict) -> dict:
    """The ARMA body-coverage extras for the source game.

    See: docs/commentary/asset_convert_falloutnv.md#pipboy-sleeves
    """
    return {**oblivion_coverage, **_FNV_COVERAGE_EXTRA} if is_fallout_source() else oblivion_coverage


def armor_rating(rec: dict) -> int:
    """The Skyrim ARMO DNAM (rating x 100) that takes the same share off a hit as this armor's DR.

    See: docs/commentary/tes4_export_falloutnv.md#armor-dr
    """
    return round(get_int(rec, 'DNAM.DR') / SKYRIM_PERCENT_PER_POINT)


#: FLST FormID -> its LNAM FormIDs, and ARMA FormID -> record, in the export's FormID space; filled per run.
_FORM_LISTS: dict = {}
_ADDON_RECORDS: dict = {}

#: Output FormIDs of the BIPL armatures already written this run.
_WRITTEN_ADDONS: set = set()


def _raw_fid(value) -> int:
    """An exported FormID string as an int, 0 when absent or malformed."""
    try:
        return int(value, 16)
    except (TypeError, ValueError):
        return 0


def _index_addon_record(rec: dict, fid: int) -> None:
    """File one FLST or ARMA under `fid`; a master's list names its own records in its own space, re-keyed here."""
    own = _raw_fid(rec.get('FormID')) >> 24

    def here(raw: int) -> int:
        return (fid & 0xFF000000) | (raw & 0xFFFFFF) if raw >> 24 == own else raw

    if rec.get('Signature') == 'ARMA':
        _ADDON_RECORDS[fid] = rec
    else:
        _FORM_LISTS[fid] = [here(_raw_fid(v)) for k, v in rec.items() if k.startswith('LNAM[')]


def register_biped_addons(by_type: dict, master_export) -> None:
    """Index the FLST and ARMA records of the plugin and its masters for `biped_addons`.

    See: docs/commentary/tes4_export_falloutnv.md#biped-addons
    """
    _FORM_LISTS.clear()
    _ADDON_RECORDS.clear()
    _WRITTEN_ADDONS.clear()
    for key, rec in records_of(master_export, 'FLST', 'ARMA'):
        _index_addon_record(rec, int(key, 16))
    for sig in ('FLST', 'ARMA'):
        for rec in by_type.get(sig, []):
            _index_addon_record(rec, _raw_fid(rec.get('FormID')))


def biped_addons(rec: dict) -> list:
    """(source FormID, ARMA record) of each addon the ARMO's BIPL list names, in list order."""
    ids = _FORM_LISTS.get(_raw_fid(rec.get('BIPL')), [])
    return [(fid, _ADDON_RECORDS[fid]) for fid in ids if fid in _ADDON_RECORDS]


def first_addon_write(fid: int) -> bool:
    """True the first time this run a BIPL armature's output FormID is asked for."""
    if fid in _WRITTEN_ADDONS:
        return False
    _WRITTEN_ADDONS.add(fid)
    return True
