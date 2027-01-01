"""Actor data shared by the NPC_ and CREA converters.

Both converters build the same TES5 actor shape from different TES4 records, so
everything either of them needs twice lives here: inventory and outfits, the
ACBS flag tables, AI data and faction reactions, the vendor/trainer service
subsystem, and voice-type resolution. FACT and CLAS are here because they are
the records those systems emit.

See: docs/commentary/tes5_import_actors.md
"""

import re
import struct

from ..base.class_copies import CLASS_COPIES
from ..base.item_entries import item_sub, worn
from ..base.master_export import records_of, values_of
from ..actors.confidence import confidence_tier
from ..actors.disposition import (disposition_memberships, fighting_aggression, hostile_memberships,
                                   load_calm_aggression, tes3_rule)
from ..actors.faction_truce import is_truce, load_truces
from ..base.constants import (DEFAULT_RACE, RACE_MAP, TES4_SKILL_TO_TES5,
                         TES5_SKILL_ORDER)
from ..base.equivalents import ATTRIBUTE_SKILL_MAP, VOICE_TYPE_MAP
from ..base.race_lookup import tes4_race_edid
from ..base.conditions import FUNC_GET_IN_FACTION, build_or_chain, needs_origin_gate
from ..base.text_reader import get_formid_index_offset
from core.plugin_masters import is_tes3_export
from .actors_falloutnv import aggro_radius, aidt_tiers, assistance
from .common import (
    get_float,
    get_formid,
    get_int,
    get_str,
    pack_formid_subrecord,
    pack_record,
    pack_string_subrecord,
    pack_subrecord,
    pack_uint32_subrecord,
)
from .race_falloutnv import STAND_IN, fallout_race
from .repair_service import create_repair_records
from .trainers_morrowind import morrowind_trainers
from .vendor_chests import mint_chest, own_placements, reset_vendor_chests
from .vendor_stock_morrowind import claim_stock, owned_stock, plvd_in_cell
from .world_falloutnv import is_fallout_export, is_fallout_source

# ---------------------------------------------------------------------------
#   Inventory and outfits
# ---------------------------------------------------------------------------


def read_items(rec: dict) -> list:
    """Actor's TES4 CNTO inventory as [(fid, count)], in export order; a worn entry adds its condition.

    TES4 merchant inventories use NEGATIVE counts for restocking stock;
    Skyrim restocks via respawn and treats count < 1 as adding nothing
    (a CK warning per entry), so counts are normalized to at least 1.
    """
    items = []
    for i in range(get_int(rec, 'ItemCount')):
        fid = get_formid(rec, f'Item[{i}].FormID')
        if fid:
            count = abs(get_int(rec, f'Item[{i}].Count', 1)) or 1
            items.append((fid, count, *worn(rec, f'Item[{i}]')))
    return items


def inventory_subs(carried: list, barter_gold: int) -> bytes:
    """COCT + CNTO for what an actor carries, a chest-less vendor's barter gold with it.

    See: docs/commentary/tes5_import_actors.md#vendor-factions
    """
    items = list(carried)
    if barter_gold > 0:
        items.append((GOLD001_FID, barter_gold))
    if not items:
        return b''
    return pack_uint32_subrecord('COCT', len(items)) + b''.join(item_sub(*item) for item in items)


#: NAM8 wbSoundLevelEnum Normal; vanilla writes it on 5116/5118 NPC_ records.
SOUND_LEVEL_NORMAL = 1

#: NAM5 is wbUnknown; every real Skyrim.esm NPC_ writes exactly these 2 bytes.
NAM5_UNKNOWN = b'\xff\x00'
def build_outfit(writer, edid: str, outfit_fids: list,
                  source_fid: int = 0) -> int:
    """Emit the OTFT companion record for an actor and return its FormID.

    INAM packs the item FormIDs as consecutive 4-byte LE uint32.
    """
    otft_fid = writer.derive_formid('OTFT', source_fid or edid)
    subs = pack_string_subrecord('EDID', edid)
    subs += pack_subrecord(
        'INAM', b''.join(struct.pack('<I', fid) for fid in outfit_fids))
    writer.add_record('OTFT', pack_record('OTFT', otft_fid, 0, subs))
    return otft_fid


#: TES4 CREA ACBS bits; NOT the TES4 NPC_ or TES5 bits, which collide by number.
T4C_BIPED           = 0x000001
T4C_ESSENTIAL       = 0x000002
T4C_RESPAWN         = 0x000008
T4C_SWIMS           = 0x000010
T4C_FLIES           = 0x000020
T4C_WALKS           = 0x000040
T4C_PC_LEVEL_OFFSET = 0x000080
T4C_NO_LOW_LEVEL    = 0x000200
T4C_NO_BLOOD_SPRAY  = 0x000800
T4C_NO_BLOOD_DECAL  = 0x001000

#: TES5 NPC_ ACBS flags (xEdit + UESP Skyrim Mod:Mod File Format/NPC).
T5_FEMALE        = 0x00000001
T5_ESSENTIAL     = 0x00000002
T5_RESPAWN       = 0x00000008
T5_AUTOCALC      = 0x00000010
T5_PC_LEVEL_MULT = 0x00000080
T5_PROTECTED     = 0x00000800
T5_SUMMONABLE    = 0x00004000
T5_DOESNT_BLEED  = 0x00010000
T5_SIMPLE_ACTOR  = 0x00100000

#: fid_low24 -> that faction's Relation disposition toward PlayerFaction.
_FACTION_PLAYER_DISP = {}

#: TES4 PlayerFaction; the same FormID in Oblivion.esm and Nehrim.esm.
_PLAYER_FACTION_FID = 0x0001DBCD


#: Lowercased EditorIDs of factions this plugin's scripts treat as crime factions.
TES4_CRIME_FACTIONS: set = set()

#: Get/SetPCFaction{Murder,Attack,Steal} and its first argument.
_CRIME_FN_RE = re.compile(
    r'\b(?:get|set)pcfaction(?:murder|attack|steal)\s+([A-Za-z0-9_]+)', re.I)


def _load_crime_factions(by_type: dict) -> None:
    """Collect faction EditorIDs used by the plugin's crime-flag script calls.

    SCTX arrives with \r\n still escaped; the regex only needs the function
    name and its first argument, so nothing has to be unescaped first.

    See: docs/commentary/tes5_import_actors.md#crime-factions-derived
    """
    TES4_CRIME_FACTIONS.clear()
    for sig in ('SCPT', 'INFO', 'QUST'):
        for rec in by_type.get(sig, []):
            for key, val in rec.items():
                if not isinstance(val, str) or 'pcfaction' not in val.lower():
                    continue
                for m in _CRIME_FN_RE.finditer(val):
                    TES4_CRIME_FACTIONS.add(m.group(1).lower())


def _load_evil_factions(by_type: dict, master_export: dict) -> None:
    """Index the raw FormIDs of every Evil FACT and every FO3/FNV Track Crime FACT, this plugin's and its masters'."""
    _EVIL_FACTIONS.clear()
    _TRACK_CRIME_FACTIONS.clear()
    rows = [(r.get('FormID', ''), r) for r in by_type.get('FACT', [])]
    rows += records_of(master_export, 'FACT')
    for key, rec in rows:
        if get_int(rec, 'DATA.Flags') & _FACT_EVIL:
            _EVIL_FACTIONS.add(int(key, 16))
        if get_int(rec, 'DATA.Flags2') & _FACT_TRACK_CRIME:
            _TRACK_CRIME_FACTIONS.add(int(key, 16))


def _faction_ids(rec: dict) -> list:
    """The raw FormIDs of the factions this actor belongs to."""
    return [int(rec.get(f'Faction[{i}].FormID') or '0', 16)
            for i in range(get_int(rec, 'FactionCount'))]


def in_evil_faction(rec: dict) -> bool:
    """Whether every faction this actor belongs to is Evil: no victim of a crime.

    See: docs/commentary/tes5_import_actors.md#evil-factions
    """
    factions = _faction_ids(rec)
    return bool(factions) and all(f in _EVIL_FACTIONS for f in factions)


def no_crime_victim(rec: dict) -> bool:
    """No bounty for crimes against it: Evil factions only, or FO3/FNV without Track Crime.

    See: docs/commentary/tes5_import_actors.md#fallout-track-crime
    """
    if in_evil_faction(rec):
        return True
    return is_fallout_source() and not any(f in _TRACK_CRIME_FACTIONS for f in _faction_ids(rec))


def load_faction_player_reactions(by_type: dict, master_export: dict = None) -> None:
    """Index each FACT's disposition modifier toward the player faction, the
    masters' first so this plugin's overrides win.

    Also indexes the prey and Evil factions and, via `_load_crime_factions`,
    the factions this plugin's scripts treat as crime factions, and the truces.

    See: docs/commentary/tes5_import_actors.md#faction-player-disposition
    """
    _FACTION_PLAYER_DISP.clear()
    _PREY_FACTIONS.clear()
    _load_crime_factions(by_type)
    _load_evil_factions(by_type, master_export)
    rows = [(int(key, 16), rec) for key, rec in records_of(master_export, 'FACT')]
    rows += [(get_formid(rec, 'FormID'), rec) for rec in by_type.get('FACT', [])]
    for fid, rec in rows:
        fid &= 0xFFFFFF
        _FACTION_PLAYER_DISP.pop(fid, None)
        edid = (get_str(rec, 'EditorID') or '').lower()
        if 'prey' in edid:
            _PREY_FACTIONS.add(fid)
        n = get_int(rec, 'RelationCount')
        for i in range(n):
            other = get_formid(rec, f'Relation[{i}].Faction') & 0xFFFFFF
            if other == (_PLAYER_FACTION_FID & 0xFFFFFF):
                _FACTION_PLAYER_DISP[fid] = get_int(
                    rec, f'Relation[{i}].Disposition')
                break
    actors = values_of(master_export, 'NPC_', 'CREA') + by_type.get('NPC_', []) + by_type.get('CREA', [])
    tes4 = not tes3_rule() and not is_fallout_source()
    load_calm_aggression(values_of(master_export, 'GMST') + by_type.get('GMST', []) if tes4 else None)
    load_truces([rec for _, rec in rows] if tes4 else [], actors, attacks_player_on_sight)


#: fid_low24 of every faction whose EditorID marks its members as prey.
_PREY_FACTIONS = set()

#: Raw FormIDs of TES4/FO3/FNV factions flagged Evil: crimes against members carry no bounty.
_EVIL_FACTIONS = set()

#: Raw FormIDs of FO3/FNV factions flagged Track Crime: only their members are crime victims.
_TRACK_CRIME_FACTIONS = set()

#: TES4/FO3/FNV FACT DATA.Flags Evil.
_FACT_EVIL = 0x02

#: FO3/FNV FACT DATA.Flags2 Track Crime (xEdit wbDefinitionsFO3 FACT DATA Flags 2).
_FACT_TRACK_CRIME = 0x01

#: Player's mid-range starting Personality across races/classes.
_PLAYER_PERSONALITY = 40

#: AIDT Mood: 0 Neutral. TES4 has no equivalent field.
_MOOD_NEUTRAL = 0

#: Attack margin (aggression-5)-disposition an actor needs to earn tier 2.
_ONSIGHT_MARGIN = 10

#: TES3 iFightDistanceBase and fFightDispMult, as Morrowind.esm and Arktwend author them.
_TES3_FIGHT_BASE, _TES3_FIGHT_DISP_MULT = 20, 0.2

#: OpenMW's disposition for a creature, and for an NPC_ whose export carries none.
_TES3_NEUTRAL_DISPOSITION = 50


def _tes3_fights_player(rec: dict) -> bool:
    """OpenMW's isAggressive toward a player beside it: Fight + biases >= 100.

    See: docs/commentary/tes5_import_actors.md#tes3-fight-targets-the-player
    """
    bias = (_TES3_FIGHT_BASE
            + (_TES3_NEUTRAL_DISPOSITION - player_disposition(rec)) * _TES3_FIGHT_DISP_MULT)
    return get_int(rec, 'AIDT.Aggression') + bias >= 100


def _is_prey(rec: dict) -> bool:
    """True when this actor belongs to a prey faction.

    Prey is the vanilla marker for "harmless": Oblivion's 43 Prey members are
    all horses, deer and sheep, and several carry aggression 100 — the same
    value as the nastiest predators — so aggression alone cannot exclude them.
    UESP Oblivion:Animals confirms deer "are not aggressive" despite that.
    """
    for i in range(get_int(rec, 'FactionCount')):
        if (get_formid(rec, f'Faction[{i}].FormID') & 0xFFFFFF) in _PREY_FACTIONS:
            return True
    return False


def player_disposition(rec: dict) -> int:
    """This actor's starting disposition toward the player: TES3's authored NPDT one.

    For TES4, Personality is the base; every faction the actor belongs to
    contributes its own reaction toward PlayerFaction.  TES4 sums the faction
    modifiers, so a creature in two hostile factions is more hostile than one in
    a single faction — matching the in-game behaviour the formula describes.
    """
    if tes3_rule():
        return get_int(rec, 'ACBS.Disposition', _TES3_NEUTRAL_DISPOSITION)
    pers = get_int(rec, 'DATA.Personality', 50)
    disp = pers
    for i in range(get_int(rec, 'FactionCount')):
        fid = get_formid(rec, f'Faction[{i}].FormID') & 0xFFFFFF
        disp += _FACTION_PLAYER_DISP.get(fid, 0)
    disp += (_PLAYER_PERSONALITY - pers) // 4
    return disp


def _tes3_guard(rec: dict) -> bool:
    """Whether this is a TES3 Guard-class NPC, which OpenMW sets on fighting creatures."""
    return tes3_rule() and get_str(rec, 'MorrowindClass').lower() == 'guard'


def disposition_ranks(rec: dict) -> list:
    """[(faction, rank)]: disposition, Aggression, TES3 enmity and guard duty.

    See: docs/commentary/tes5_import_actors.md#tes3-guards-attack-hostile-creatures
    """
    hostile = tes3_rule() and _tes3_fights_player(rec)
    return (disposition_memberships(player_disposition(rec), fighting_aggression(rec))
            + hostile_memberships(hostile, rec.get('Signature') == 'CREA', _tes3_guard(rec)))


def _aggression_tier(rec: dict, aggr: int) -> int:
    """TES4's 0-100 aggression scalar as a TES5 tier (wbAggressionEnum 0-3).

    Models TES4's per-target rule -- attack when disposition < aggression-5 --
    rather than bucketing aggression alone, so an actor hostile only via its
    faction graph lands on tier 1 and lets XNAM do the targeting.

    See: docs/commentary/tes5_import_actors.md#aggression-tiers
    """
    if aggr <= 5:
        return 0
    if tes3_rule():
        return 1
    if aggr >= 106:
        return 3
    disp = player_disposition(rec)
    if not _is_prey(rec) and (aggr - 5) - disp >= _ONSIGHT_MARGIN:
        return 2
    return 1


def attacks_player_on_sight(rec: dict) -> bool:
    """Whether this TES3/TES4 actor attacks the player on sight: no victim of a crime."""
    if tes3_rule():
        return _tes3_fights_player(rec)
    return (not is_fallout_source()
            and _aggression_tier(rec, fighting_aggression(rec)) >= 2)


def build_aidt(rec: dict) -> bytes:
    """Build TES5 AIDT subrecord (20 bytes).

    Layout: Aggression U8, Confidence U8, Energy U8, Morality U8, Mood U8,
    Assistance U8, AggroRadiusBehavior U8, unused U8, then Warn / Warn+Attack /
    Attack U32. Morality and Assistance derive from TES4 Responsibility.

    FO3/FNV stores Aggression, Confidence and Assistance in the TES5 enums
    already, so it bypasses the scalar mappings entirely, and keeps its aggro
    radius.

    See: docs/commentary/tes5_import_actors.md#aggression-tiers
    """
    energy = get_int(rec, 'AIDT.EnergyLevel', 50)
    resp = get_int(rec, 'AIDT.Responsibility')
    if is_fallout_source():
        tes5_aggr, tes5_conf = aidt_tiers(rec)
    else:
        tes5_aggr = _aggression_tier(rec, fighting_aggression(rec))
        tes5_conf = confidence_tier(rec)
    tes5_moral = 3 if resp >= 80 else (2 if resp >= 50 else (1 if resp >= 30 else 0))
    if is_fallout_source():
        tes5_assist = assistance(rec)
        behavior, radius = aggro_radius(rec)
    else:
        tes5_assist = 1 if resp >= 30 else 0
        behavior, radius = 0, 0

    return struct.pack('<BBBBBB BB III',
                       tes5_aggr, tes5_conf, energy,
                       tes5_moral, _MOOD_NEUTRAL, tes5_assist,
                       behavior, 0,
                       radius, radius, radius)
# ---------------------------------------------------------------------------
#   Vendor Faction System
# ---------------------------------------------------------------------------

#: Skyrim.esm Gold001 (index 0 in the output load order).
GOLD001_FID = 0x0000000F

#: TES4 AIDT.Services bit -> Skyrim VendorItem KYWDs; sync with VENDOR_KYWD.
_TES4_SERVICE_BIT_TO_SKYRIM_KEYWORDS = {
    0:  [0x0008F958, 0x000917E7],             # Weapons → VendorItemWeapon + Arrow
    1:  [0x0008F959],                         # Armor   → VendorItemArmor
    2:  [0x0008F95B, 0x0008F95A],             # Clothing → VendorItemClothing + Jewelry
    3:  [0x000937A2, 0x000A0E57],             # Books → VendorItemBook + Scroll
    4:  [0x0008CDEB, 0x000A0E56,
         0x0008CDEA],                         # Ingredients → Ingredient + FoodRaw + Food (TES4 food = ingredients)
    7:  [0x000914E9],                         # Lights → VendorItemClutter
    8:  [0x000914E9],                         # Apparatus → VendorItemClutter (no TES5 apparatus)
    10: [0x000914ED, 0x000914EA, 0x000914EC,
         0x000914EE, 0x000914E9],             # Misc → Gem + AnimalHide + OreIngot + Tool + Clutter
    11: [0x000937A5, 0x000A0E57,
         0x000937A4],                         # Spells → SpellTome + Scroll + Staff
    12: [0x000937A3, 0x000937A4],             # MagicItems → SoulGem + Staff
    13: [0x0008CDEC, 0x0008CDED,
         0x0008CDEA],                         # Potions → Potion + Poison + Food
}

#: VendorNoSale: keeps quest items out of the barter menu.
_KYWD_VENDOR_NO_SALE = 0x000FF9FB

#: FACT DATA 'Vendor'; vanilla vendor factions set this bit and nothing else.
_FACT_VENDOR = 0x4000

#: The one faction every merchant joins, so Barter needs a single GetInFaction.
_merchant_marker_faction_fid = 0

#: EditorID of the merchant marker FACT; a dependent adopts its master's by it.
_MERCHANT_MARKER_EDID = 'TES4MerchantFaction'

#: (remapped) actor FormID -> its own merchant FACT (VENC chest or In Cell stock).
_merchant_faction_by_npc: dict[int, int] = {}

#: "Belongs to this converted plugin" marker FACT.
_origin_faction_fid = 0

#: This plugin's own load-order index in TES4 FormID space.
_origin_tes4_index = 0

#: Whether THIS import created the support records (no master supplies them).
_support_root = False


#: The converted masters' origin FACTs, which a dependent's actors join.
_master_origin_fids: list = []

#: The origin FACTs a new generic line is gated on.
_gate_origin_fids: list = []

#: EditorID of the plugin-origin marker FACT, the same in every root master.
_ORIGIN_EDID = 'TES4PluginOriginFaction'


def get_origin_faction_fid() -> int:
    """This plugin's own plugin-origin marker FACT, or 0 before it is created."""
    return _origin_faction_fid


def origin_gate(info_rec: dict) -> bytes:
    """The packed GetInFaction(origin) gate a new INFO needs, else b''.

    See: docs/commentary/tes5_import_actors.md#origin-faction
    """
    if not _gate_origin_fids or not needs_origin_gate(info_rec, _origin_tes4_index):
        return b''
    return build_or_chain(FUNC_GET_IN_FACTION, _gate_origin_fids)


def is_support_root() -> bool:
    """Whether THIS import created the support records, as no master supplies them.

    See: docs/commentary/tes5_import_pipeline.md#phase-0-dependent-skips-support-records
    """
    return _support_root


def origin_memberships() -> list:
    """Every plugin-origin FACT this file's actors join: its own and its masters'.

    See: docs/commentary/tes5_import_actors.md#origin-faction
    """
    return [f for f in [_origin_faction_fid] + _master_origin_fids if f]


def create_origin_faction(writer, support_root: bool, by_type: dict) -> int:
    """Create this plugin's origin marker faction; `support_root` if no master supplies one.

    New generic lines gate on it, or on the listed masters' when `by_type`
    defines no actor of its own, since then nobody could join it.
    See: docs/commentary/tes5_import_actors.md#origin-faction
    """
    global _origin_faction_fid, _origin_tes4_index, _support_root
    _origin_faction_fid = writer.derive_formid('FACT', _ORIGIN_EDID)
    _origin_tes4_index = writer.own_index - get_formid_index_offset()
    _support_root = support_root
    own_actors = any(get_formid(rec, 'FormID') >> 24 == writer.own_index
                     for sig in ('NPC_', 'CREA') for rec in by_type.get(sig, ()))
    _gate_origin_fids[:] = ([_origin_faction_fid] if own_actors or not _master_origin_fids
                            else _master_origin_fids)
    subs = pack_string_subrecord('EDID', _ORIGIN_EDID)
    subs += pack_subrecord('DATA', struct.pack('<I', 0))
    writer.add_record('FACT', pack_record('FACT', _origin_faction_fid, 0, subs))
    return _origin_faction_fid


def reset_origin_faction(master_index=None, own_people: bool = False) -> None:
    """Clear origin-faction state, then adopt the FACTs of the masters the header lists.

    An inherited master sits below the header's first slot and is never joined; nor is any by `own_people`, the actors
    of another game than their masters'.
    See: docs/commentary/tes5_import_actors.md#origin-faction
    """
    global _origin_faction_fid, _origin_tes4_index, _support_root
    _origin_faction_fid = _origin_tes4_index = 0
    _support_root = False
    _gate_origin_fids.clear()
    found = (master_index.find_all_by_edid(b'FACT', _ORIGIN_EDID)
             if master_index is not None and not own_people else [])
    _master_origin_fids[:] = [f for f in found
                              if f >> 24 >= get_formid_index_offset()]


def _keywords_for_services(services: int) -> list[int]:
    """Return unique sorted Skyrim KYWD FormIDs for a TES4 services bitmask."""
    return sorted({k for bit, kwds in _TES4_SERVICE_BIT_TO_SKYRIM_KEYWORDS.items()
                   if services & (1 << bit) for k in kwds})


def _vendor_bits(services: int) -> int:
    """Services bitmask with the non-vendor (training/recharge/repair) bits cleared."""
    return services & ~((1 << 14) | (1 << 16) | (1 << 17))


def _build_merchant_chest_map(by_type: dict) -> dict[int, int]:
    """(remapped) base-actor FormID → (remapped) merchant-chest REFR FormID.

    In Oblivion a merchant's sale stock lives in a CONT placed in the world and
    linked to the NPC through the placed reference's XMRC (Merchant Container),
    not in the NPC's carried inventory. Skyrim expresses the same thing with a
    VENC on the vendor faction, so we resolve ACHR.NAME (base actor) → the chest
    REFR here and hand it to the faction builder.
    """
    chest_by_npc: dict[int, int] = {}
    for rec in by_type.get('ACHR', []):
        chest = get_formid(rec, 'XMRC.MerchantContainer')
        if not chest:
            continue
        base = get_formid(rec, 'NAME')
        if base:
            chest_by_npc.setdefault(base, chest)
    return chest_by_npc


def _vendor_flst_subs(svc_mask: int) -> bytes:
    """FLST subrecords for a service bitmask's VendorItem keyword filter.

    VendorNoSale is always appended, which prevents selling quest items.
    """
    kwds = _keywords_for_services(svc_mask) + [_KYWD_VENDOR_NO_SALE]
    subs = pack_string_subrecord('EDID', f'TES4VendorList_{svc_mask:06X}')
    for kw_fid in kwds:
        subs += pack_formid_subrecord('LNAM', kw_fid)
    return subs


#: VENV open 0-24h, radius 0: vanilla's anywhere-vendors (ServicesDBBabette).
_VENV_ALWAYS_OPEN = struct.pack('<HHI4x', 0, 24, 0)

#: A fence, in place of a service bitmask; the list of what a fence refuses (Skyrim.esm VendorItemsMisc).
_FENCE, _FENCE_REFUSES = -1, 0x0006CB48

#: VENV of Skyrim.esm's fences: any hour, buys stolen goods, and the list is what it refuses.
_VENV_FENCE = struct.pack('<HHI2B2x', 0, 24, 0, 1, 1)

#: PLVD type 12 Near Self; a vendor faction without PLVD is never selected.
_PLVD_NEAR_SELF = struct.pack('<iIi', 12, 0, 0)


def _write_vendor_faction(writer, edid: str, flst_fid: int, venc_fid: int = 0,
                          plvd: bytes = _PLVD_NEAR_SELF, venv: bytes = _VENV_ALWAYS_OPEN) -> int:
    """Create a vendor FACT and return its FormID.

    `edid` must be unique per faction and derived from authored data. Fields
    follow vanilla ServicesDBBabette (trades any hour; anywhere unless `plvd`
    names a location); subrecord order is VEND, VENC, VENV, PLVD.

    See: docs/commentary/tes5_import_actors.md#vendor-faction-needs-plvd
    """
    fact_fid = writer.derive_formid('VENDOR_FACT', edid)
    subs = pack_string_subrecord('EDID', edid)
    subs += pack_string_subrecord('FULL', 'Merchant')
    subs += pack_subrecord('DATA', struct.pack('<I', _FACT_VENDOR))
    subs += pack_subrecord('CRVA', b'\x01\x01' + b'\x00' * 18)
    subs += pack_formid_subrecord('VEND', flst_fid)
    if venc_fid:
        subs += pack_formid_subrecord('VENC', venc_fid)
    subs += pack_subrecord('VENV', venv)
    subs += pack_subrecord('PLVD', plvd)
    writer.add_record('FACT', pack_record('FACT', fact_fid, 0, subs))
    return fact_fid


def _adopted(master_index, signature: bytes, edid: str) -> int:
    """The masters' record with this EditorID; 0 with no index or no match."""
    return (0 if master_index is None
            else master_index.find_by_edid(signature, edid))


def create_vendor_factions(by_type: dict, writer, master_index=None,
                           stock: dict = None, own_index: int = None) -> None:
    """Phase 0c: Pre-scan NPC_/CREA for services and create vendor FACTs + FLSTs.

    Each merchant gets a faction of its own; merchants with the same services
    share one keyword FLST. With `master_index`, an FLST or the marker faction
    a master defines is adopted by EditorID. With `own_index`, a faction with
    no authored chest gets a minted one, so no two merchants share stock.

    See: docs/commentary/tes5_import_actors.md#vendor-factions
    """
    global _merchant_marker_faction_fid
    _merchant_faction_by_npc.clear()
    reset_vendor_chests()
    _merchant_marker_faction_fid = _adopted(master_index, b'FACT', _MERCHANT_MARKER_EDID)

    vendor_actors, unique_services = _collect_vendor_actors(by_type)
    if not unique_services:
        return

    n_merchants = _write_merchant_factions(
        writer, vendor_actors, _vendor_lists(writer, unique_services, master_index),
        _build_merchant_chest_map(by_type), stock or {},
        _chest_minter(writer, by_type, own_index))
    _merchant_marker_faction_fid = (_merchant_marker_faction_fid
                                    or _write_merchant_marker(writer))

    print(f"  Vendor factions: {n_merchants} merchants, merchant marker "
          f"{_merchant_marker_faction_fid:08X}")


def _collect_vendor_actors(by_type: dict) -> tuple:
    """(actor fid, vendor_bits) per vendor (_FENCE for a fence), and the set of distinct bitmasks.

    Training-only actors (bit 14 with no vendor bits) are handled by CLAS.
    """
    vendor_actors: list[tuple[int, int]] = []
    unique_services: set[int] = set()
    for sig in ('NPC_', 'CREA'):
        for rec in by_type.get(sig, []):
            bits = _FENCE if get_int(rec, 'Vendor.Fence') else _vendor_bits(get_int(rec, 'AIDT.Services'))
            if not bits:
                continue
            unique_services.add(bits)
            vendor_actors.append((get_formid(rec, 'FormID'), bits))
    return vendor_actors, unique_services


def _vendor_lists(writer, unique_services: set, master_index) -> dict:
    """One keyword FLST per service bitmask, adopted or emitted; both faction kinds share it."""
    flst_by_svc: dict[int, int] = {_FENCE: _FENCE_REFUSES}
    for svc_mask in sorted(unique_services - {_FENCE}):
        if not _keywords_for_services(svc_mask):
            continue
        flst_fid = _adopted(master_index, b'FLST', f'TES4VendorList_{svc_mask:06X}')
        if not flst_fid:
            flst_fid = writer.derive_formid('VENDOR_FLST', svc_mask)
            writer.add_record('FLST', pack_record('FLST', flst_fid, 0,
                                                  _vendor_flst_subs(svc_mask)))
        flst_by_svc[svc_mask] = flst_fid
    return flst_by_svc


def _chest_minter(writer, by_type: dict, own_index):
    """`chest(faction edid, actor)`: a minted chest under the actor's first own placement, or 0.

    See: docs/commentary/tes5_import_actors.md#vendor-chest
    """
    places = {} if own_index is None else own_placements(by_type, own_index)

    def chest(edid: str, actor_fid: int) -> int:
        """The faction's minted chest FormID, or 0 when the actor is not placed here."""
        placed = places.get(actor_fid)
        return mint_chest(writer, edid, placed, own_index) if placed else 0
    return chest


def _write_merchant_factions(writer, vendor_actors: list, flst_by_svc: dict,
                             chest_by_npc: dict, stock: dict, mint) -> int:
    """Emit each merchant's own vendor faction; return the count.

    Its VENC is the authored merchant chest, else a chest from `mint`. A
    Morrowind merchant owning stock gets PLVD In Cell (its placement cell) and
    the stock is re-owned to it; any other trades Near Self.

    See: docs/commentary/tes5_import_actors.md#vendor-chest
    """
    count = 0
    for actor_fid, bits in vendor_actors:
        flst_fid = flst_by_svc.get(bits)
        if not flst_fid:
            continue
        edid = f'TES4Merchant_{actor_fid & 0xFFFFFF:06X}'
        owned = stock.get(actor_fid)
        fact = _write_vendor_faction(
            writer, edid, flst_fid, chest_by_npc.get(actor_fid) or mint(edid, actor_fid),
            plvd=plvd_in_cell(owned[0]) if owned else _PLVD_NEAR_SELF,
            venv=_VENV_FENCE if bits == _FENCE else _VENV_ALWAYS_OPEN)
        if owned:
            claim_stock(owned[1], fact)
        _merchant_faction_by_npc[actor_fid] = fact
        count += 1
    return count


def _write_merchant_marker(writer) -> int:
    """Emit the membership-only FACT the Barter topic gates on; return its FormID.

    Deliberately NOT a vendor faction -- no Vendor flag, VEND or VENV -- so it
    can never compete with the real one the engine resolves for the menu.

    See: docs/commentary/tes5_import_actors.md#barter-gate-ctda-limit
    """
    fid = writer.derive_formid('FACT', _MERCHANT_MARKER_EDID)
    marker = pack_string_subrecord('EDID', _MERCHANT_MARKER_EDID)
    marker += pack_string_subrecord('FULL', 'Merchant')
    marker += pack_subrecord('DATA', struct.pack('<I', 0))
    marker += pack_subrecord('CRVA', b'\x01\x01' + b'\x00' * 18)
    writer.add_record('FACT', pack_record('FACT', fid, 0, marker))
    return fid


def get_vendor_faction_fids_for_actor(actor_fid: int) -> list[int]:
    """Vendor FACT FormIDs this actor should belong to (SNAM memberships).

    A merchant joins its own vendor faction (the engine takes the first that
    qualifies) and the marker faction the Barter topic gates on.

    See: docs/commentary/tes5_import_actors.md#vendor-faction-needs-plvd
    """
    fids = []
    own = _merchant_faction_by_npc.get(actor_fid)
    if own:
        fids.append(own)
    if fids and _merchant_marker_faction_fid:
        fids.append(_merchant_marker_faction_fid)
    return fids


def get_merchant_faction_fid() -> int:
    """The single FACT the Barter topic gates on: ours, a master's, or 0.

    See: docs/commentary/tes5_import_actors.md#barter-gate-ctda-limit
    """
    return _merchant_marker_faction_fid


# ---------------------------------------------------------------------------
#   Trainers
# ---------------------------------------------------------------------------

_trainer_faction_fid = 0

#: EditorID of the trainer marker FACT; a dependent adopts its master's by it.
_TRAINER_FACTION_EDID = 'TES4JobTrainerFaction'

#: remapped NPC fid -> its trainer CLAS clone fid.
_trainer_class_by_npc: dict[int, int] = {}


def _npc_trainer_params(rec: dict):
    """(teaches_tes5_index, max_level) for a trainer NPC, or None.

    A trainer offers the Training service (AIDT bit 14) with a level cap > 0
    and a skill that still exists in Skyrim (Athletics/Acrobatics don't).
    """
    svc = get_int(rec, 'AIDT.Services')
    if not (svc & (1 << 14)):
        return None
    max_train = get_int(rec, 'AIDT.MaxTraining')
    if max_train <= 0:
        return None
    teaches_name = TES4_SKILL_TO_TES5.get(get_int(rec, 'AIDT.Teaches') + 12)
    if not teaches_name or teaches_name not in TES5_SKILL_ORDER:
        return None
    return TES5_SKILL_ORDER.index(teaches_name), min(255, max_train)


def _write_trainer_faction(writer) -> int:
    """Emit the trainer marker FACT (flags 0, like vanilla JobTrainerFaction)."""
    fid = writer.derive_formid('FACT', _TRAINER_FACTION_EDID)
    f = pack_string_subrecord('EDID', _TRAINER_FACTION_EDID)
    f += pack_string_subrecord('FULL', 'Trainer')
    f += pack_subrecord('DATA', struct.pack('<I', 0))
    f += pack_subrecord('CRVA', b'\x01\x01' + b'\x00' * 18)
    writer.add_record('FACT', pack_record('FACT', fid, 0, f))
    return fid


def create_trainer_records(by_type: dict, writer, master_index=None,
                           master_classes=(), params_of=_npc_trainer_params) -> None:
    """Phase 0c2: trainer FACT + per-trainer CLAS clones for NPC_ trainers.

    One faction marks every trainer and the Training topic gates on it; with
    `master_index` a master's is adopted by EditorID. `params_of` names each
    NPC's (skill, cap). CLAS clones are deduped per (source class, skill, cap),
    the class found in this plugin or `master_classes`; an NPC with no
    resolvable class gets a minimal default.

    See: docs/commentary/tes5_import_actors.md#trainers
    """
    global _trainer_faction_fid
    _trainer_faction_fid = _adopted(master_index, b'FACT', _TRAINER_FACTION_EDID)
    _trainer_class_by_npc.clear()
    CLASS_COPIES.clear()

    clas_by_fid = {get_formid(r, 'FormID'): r
                   for r in [*master_classes, *by_type.get('CLAS', [])]
                   if get_formid(r, 'FormID')}

    trainers = []
    for rec in by_type.get('NPC_', []):
        params = params_of(rec)
        if not params:
            continue
        clas_rec = clas_by_fid.get(get_formid(rec, 'CNAM.Class'))
        trainers.append((get_formid(rec, 'FormID'), clas_rec, *params))

    if not trainers:
        return
    print(f"  Creating trainer records for {len(trainers)} trainer NPCs...")

    _trainer_faction_fid = _trainer_faction_fid or _write_trainer_faction(writer)

    clone_cache: dict[tuple, int] = {}
    for npc_fid, clas_rec, teaches_idx, max_level in trainers:
        src_fid = get_formid(clas_rec, 'FormID') if clas_rec else 0
        key = (src_fid, teaches_idx, max_level)
        clone_fid = clone_cache.get(key)
        if not clone_fid:
            clone_fid = writer.derive_formid('TRAINER_CLAS', key)
            edid = (f'TES4Trainer{TES5_SKILL_ORDER[teaches_idx]}'
                    f'{max_level}_{src_fid & 0xFFFFFF:06X}')
            writer.add_record('CLAS', convert_CLAS(
                clas_rec or {}, override_fid=clone_fid, override_edid=edid,
                override_teaches=teaches_idx, override_maxtrain=max_level))
            clone_cache[key] = clone_fid
            if src_fid:
                CLASS_COPIES.setdefault(src_fid, set()).add(clone_fid)
        _trainer_class_by_npc[npc_fid] = clone_fid


def _tes3_trainer_params(by_type: dict, tes3_tables):
    """`params_of` for a TES3 source: `morrowind_trainers` by EditorID."""
    wanted = {get_str(rec, 'EditorID').lower() for rec in by_type.get('NPC_', [])}
    trainers = morrowind_trainers(tes3_tables, wanted) if tes3_tables else {}
    return lambda rec: trainers.get(get_str(rec, 'EditorID').lower())


def create_service_records(by_type: dict, writer, ctx, export_dir: str,
                           tes3_tables=None, own_index: int = None) -> None:
    """Phase 0c: the vendor factions, then the trainer faction and CLAS clones.

    A plugin that creates its own support records makes all of them; a
    dependent adopts what its masters define by EditorID, creates the rest, and
    finds its trainers' classes in its masters' export. A Morrowind source's
    merchants also get the stock they own, and its trainers are read from
    `tes3_tables`, the chain `chain_tables` read.

    See: docs/commentary/tes5_import_actors.md#vendor-factions-in-a-dependent
    """
    master_export = getattr(ctx, 'master_export', None) or {}
    index = None if is_support_root() else getattr(ctx, 'master_index', None)
    classes = ([] if index is None else
               values_of(master_export, 'CLAS'))
    create_vendor_factions(by_type, writer, index,
                           owned_stock(by_type, master_export, export_dir), own_index)
    params_of = (_tes3_trainer_params(by_type, tes3_tables)
                 if is_tes3_export(export_dir) else _npc_trainer_params)
    create_trainer_records(by_type, writer, index, classes, params_of)
    if not is_tes3_export(export_dir) and not is_fallout_export(by_type):
        create_repair_records(by_type, writer, index)


def get_trainer_faction_fid() -> int:
    """The trainer marker FACT: ours, a master's, or 0."""
    return _trainer_faction_fid


def get_trainer_class_fid(npc_fid: int) -> int:
    """The trainer CLAS clone for a (remapped) NPC FormID, or 0."""
    return _trainer_class_by_npc.get(npc_fid, 0)
#: XNAM Group Combat Reaction (xEdit wbFactionRelations).
_XNAM_NEUTRAL, _XNAM_ENEMY, _XNAM_ALLY, _XNAM_FRIEND = 0, 1, 2, 3

#: TES4 FACT DATA bits (U8); TES5 numbers its own differently.
_T4F_HIDDEN_FROM_PLAYER, _T4F_SPECIAL_COMBAT = 0x01, 0x04

#: TES5 FACT DATA bits (U32).
_T5F_HIDDEN_FROM_NPC = 0x0001
_T5F_SPECIAL_COMBAT = 0x0002
_T5F_TRACK_CRIME = 0x0040
_T5F_CAN_BE_OWNER = 0x8000

#: (remapped) actor FormID -> VTYP, from build_npc_to_vtyp_map in Phase 0.
_npc_voice_map: dict = {}


def set_npc_voice_map(m: dict):
    """Register the NPC->VTYP map (called by import_main before conversion)."""
    global _npc_voice_map
    _npc_voice_map = m or {}


def npc_vtyp(actor_fid: int) -> int:
    """The dialogue pass's VNAM-resolved VTYP for this actor, or 0."""
    return _npc_voice_map.get(actor_fid, 0)


def _actor_race_edid(rec: dict) -> str:
    """Oblivion race EditorID for an actor, FNV and plugin-authored races included."""
    fid = get_formid(rec, 'RNAM.Race')
    return STAND_IN if fallout_race(fid) else tes4_race_edid(fid, 'Imperial')


def resolve_npc_race(rec: dict):
    """Resolve TES4 race FormID to (race_edid, output race FormID, gender_str); a Fallout race is its own."""
    race_edid = _actor_race_edid(rec)
    own = get_formid(rec, 'RNAM.Race')
    skyrim_race = own if fallout_race(own) else RACE_MAP.get(race_edid, DEFAULT_RACE)
    tes4_flags = get_int(rec, 'ACBS.Flags')
    gender = 'Female' if (tes4_flags & 1) else 'Male'
    return race_edid, skyrim_race, gender


def resolve_actor_voice(rec: dict, gender: str) -> int:
    """VTYP a converted actor gets: dialogue-pass voice first, then race/gender.

    Same chain as convert_NPC_/convert_CREA VTCK. Also used to fill the male/
    female VTCK slots on generated creature RACE records — vanilla creature
    races always fill both (DogRace: CrDogVoice x2), and a null slot makes the
    CK log "Could not find male/female voice type" per race.
    """
    race_edid = _actor_race_edid(rec)
    return (_npc_voice_map.get(get_formid(rec, 'FormID'))
            or VOICE_TYPE_MAP.get((race_edid, gender))
            or VOICE_TYPE_MAP.get(('Imperial', gender), 0))


def _relation_reaction(rec: dict, i: int, to_self: bool) -> int:
    """Relation `i`'s TES5 combat reaction: an export's own `Reaction`, else from its TES4 disposition."""
    if f'Relation[{i}].Reaction' in rec:
        return get_int(rec, f'Relation[{i}].Reaction')
    disp = get_int(rec, f'Relation[{i}].Disposition')
    if disp <= -50:
        return _XNAM_ENEMY
    if disp >= 50 or is_truce(get_formid(rec, 'FormID'), get_formid(rec, f'Relation[{i}].Faction')):
        return _XNAM_ALLY if to_self else _XNAM_FRIEND
    return _XNAM_NEUTRAL


def convert_FACT(rec: dict) -> bytes:
    """FACT -> FACT: relations as XNAM, flags remapped, CNAM as CRVA.

    Crime amounts follow the vanilla census of the 14 real Skyrim crime
    factions; a faction only gets them when the scripts test it.

    See: docs/commentary/tes5_import_actors.md#faction-relations
    See: docs/commentary/tes5_import_actors.md#crva-layout
    """
    subs = b''
    edid = get_str(rec, 'EditorID')
    if edid:
        subs += pack_string_subrecord('EDID', edid)
    full = get_str(rec, 'FULL')
    if full:
        subs += pack_string_subrecord('FULL', full)

    self_fid = get_formid(rec, 'FormID')
    rc = get_int(rec, 'RelationCount')
    for i in range(rc):
        fid = get_formid(rec, f'Relation[{i}].Faction')
        subs += pack_subrecord('XNAM', struct.pack('<IiI', fid, 0, _relation_reaction(rec, i, fid == self_fid)))

    tes4_flags = get_int(rec, 'DATA.Flags')
    tes5_flags = _T5F_CAN_BE_OWNER
    if tes4_flags & _T4F_HIDDEN_FROM_PLAYER:
        tes5_flags |= _T5F_HIDDEN_FROM_NPC
    if tes4_flags & _T4F_SPECIAL_COMBAT:
        tes5_flags |= _T5F_SPECIAL_COMBAT
    if (edid or '').lower() in TES4_CRIME_FACTIONS:
        tes5_flags |= _T5F_TRACK_CRIME
    subs += pack_subrecord('DATA', struct.pack('<I', tes5_flags))

    crime_gold = get_float(rec, 'CNAM.CrimeGold', 1.0)
    if tes5_flags & _T5F_TRACK_CRIME:
        crva = struct.pack('<BBHHHHHfHH', 1, 1, 1000, 40, 5, 25, 0,
                           crime_gold, 100, 0)
    else:
        crva = struct.pack('<BBHHHHHfHH', 1, 1, 0, 0, 0, 0, 0,
                           crime_gold, 0, 0)
    subs += pack_subrecord('CRVA', crva)

    return pack_record('FACT', get_formid(rec, 'FormID'), get_int(rec, 'RecordFlags'), subs)


# ---------------------------------------------------------------------------
#   Classes
# ---------------------------------------------------------------------------


#: TES4 skill actor values start at 12; DATA.Teaches is a 0-based index.
_TES4_SKILL_AV_BASE = 12

#: CLAS DATA flags and bleedout, both at their vanilla defaults.
_CLAS_FLAGS_DEFAULT = 0xFFFC0000
_CLAS_BLEEDOUT_DEFAULT = 0.1

#: TES4 CLAS DATA.Flags Guard; the engine's IsGuard reads TES5 DATA's last byte.
_T4C_GUARD = 0x02

#: TES4 class specialization -> the six TES5 skills it favours.
_SPEC_SKILLS = {
    0: ('OneHanded', 'TwoHanded', 'Block', 'Smithing', 'HeavyArmor', 'Marksman'),
    1: ('Alteration', 'Conjuration', 'Destruction', 'Illusion', 'Restoration',
        'Enchanting'),
    2: ('Sneak', 'LightArmor', 'Lockpicking', 'Pickpocket', 'Speechcraft',
        'Alchemy'),
}

#: TES4 attribute order, indexed by DATA.PrimaryAttribute1/2.
_TES4_ATTR_NAMES = ('Strength', 'Intelligence', 'Willpower', 'Agility',
                    'Speed', 'Endurance', 'Personality', 'Luck')


def _clas_skill_weights(rec: dict) -> bytes:
    """The 18 TES5 skill weights for a TES4 class, clamped to 0-255.

    Skyblivion's algorithm: specialization gives its six skills +2, each of the
    two primary attributes gives its associated skills +1 (Luck gives every
    skill +1), and each of the seven major skills gives its TES5 equivalent +3.
    """
    weights = {s: 0 for s in TES5_SKILL_ORDER}
    for skill in _SPEC_SKILLS.get(get_int(rec, 'DATA.Specialization'), ()):
        weights[skill] = weights.get(skill, 0) + 2

    for key in ('DATA.PrimaryAttribute1', 'DATA.PrimaryAttribute2'):
        idx = get_int(rec, key)
        if not 0 <= idx < len(_TES4_ATTR_NAMES):
            continue
        attr = _TES4_ATTR_NAMES[idx]
        favoured = (TES5_SKILL_ORDER if attr == 'Luck'
                    else ATTRIBUTE_SKILL_MAP.get(attr, []))
        for skill in favoured:
            weights[skill] = weights.get(skill, 0) + 1

    for i in range(7):
        tes5_name = TES4_SKILL_TO_TES5.get(get_int(rec, f'DATA.MajorSkill[{i}]'))
        if tes5_name:
            weights[tes5_name] = weights.get(tes5_name, 0) + 3

    return bytes(min(255, max(0, weights.get(s, 0))) for s in TES5_SKILL_ORDER)


def convert_CLAS(rec: dict, *, override_fid: int = 0, override_edid: str = '',
                 override_teaches: int = -1, override_maxtrain: int = -1) -> bytes:
    """CLAS — TES5 DATA is 36 bytes with Skyblivion skill-weight algorithm.

    Health/Magicka/Stamina weights are zero: auto-calc level-ups add nothing past
    the NPC's solved ACBS offsets. The override_* parameters clone a trainer's
    class with Teaches (a TES5_SKILL_ORDER index) and MaxTraining replaced.

    See: docs/commentary/tes5_import_actors.md#health-offset
    """
    subs = b''
    edid = override_edid or get_str(rec, 'EditorID')
    if edid:
        subs += pack_string_subrecord('EDID', edid)
    full = get_str(rec, 'FULL')
    if full:
        subs += pack_string_subrecord('FULL', full)
    desc = get_str(rec, 'DESC', '')
    subs += pack_string_subrecord('DESC', desc)

    skill_weights = _clas_skill_weights(rec)

    teaches_tes4 = get_int(rec, 'DATA.Teaches') + _TES4_SKILL_AV_BASE
    teaches_tes5_name = TES4_SKILL_TO_TES5.get(teaches_tes4)
    if teaches_tes5_name and teaches_tes5_name in TES5_SKILL_ORDER:
        teaches = TES5_SKILL_ORDER.index(teaches_tes5_name)
    else:
        teaches = 0

    max_train = get_int(rec, 'DATA.MaxTraining')
    if override_teaches >= 0:
        teaches = override_teaches
    if override_maxtrain >= 0:
        max_train = override_maxtrain
    max_train = min(255, max(0, max_train))

    data = struct.pack('<I', _CLAS_FLAGS_DEFAULT)
    data += struct.pack('<bB', teaches, max_train)
    data += skill_weights
    data += struct.pack('<f', _CLAS_BLEEDOUT_DEFAULT)
    data += struct.pack('<I', 0)
    data += struct.pack('<4B', 0, 0, 0,
                        int(bool(get_int(rec, 'DATA.Flags') & _T4C_GUARD)))
    subs += pack_subrecord('DATA', data)

    fid = override_fid or get_formid(rec, 'FormID')
    flags = 0 if override_fid else get_int(rec, 'RecordFlags')
    return pack_record('CLAS', fid, flags, subs)
