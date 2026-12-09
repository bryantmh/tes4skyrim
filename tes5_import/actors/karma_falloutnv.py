"""FO3/FNV Karma: the player's in a global, every other actor's as a hidden faction rank.

Skyrim has no Karma actor value. The player's karma is the global `TES4Karma`:
converted conditions read it with GetGlobalValue and converted scripts change it,
and MorrowindRuntime clamps each change, shows Fallout's notice, plays its sound,
keeps every loaded game's copy equal and lists it on the character sheet. An NPC's
or creature's authored karma is its rank in the hidden faction `TES4KarmaRank`,
scaled so -1000 .. 1000 fits a rank's signed byte.

See: docs/commentary/tes_runtime_karma.md#design
"""

import struct

from ..base.owned_records import adopt_or_write, global_record, hidden_faction, owner_row
from ..base.text_reader import get_float, get_formid, get_int, get_str
from ..packages.aliases import master_records
from ..record_types.sound import get_sndr_for_soun
from .combat_style import game_settings

#: FO3/FNV actor value Karma.
KARMA_AV = 23

#: The Karma actor value's AVIF, whose FULL names the sheet row.
KARMA_AVIF = 'AVKarma'

#: The player's karma, a float global.
KARMA_GLOBAL = 'TES4Karma'

#: Every other actor's karma, as (karma - KARMA_FLOOR) / KARMA_STEP.
KARMA_FACTION = 'TES4KarmaRank'

#: The karma rank 0 holds.
KARMA_FLOOR = -1000.0

#: Karma per rank: -1000 .. 1000 in ranks 0 .. 100; every authored FO3/FNV karma is a multiple of it.
KARMA_STEP = 20.0

#: Fallout3.exe's karma settings, which a plugin's GMST overrides. See: docs/commentary/tes_runtime_karma.md#settings
ENGINE_SETTINGS = {
    'fDefaultKarma': 0.0, 'iKarmaMin': -1000.0, 'iKarmaMax': 1000.0, 'iKarmaChangeThreshold': 250.0,
    'fAlignEvilMaxKarma': -250.0, 'fAlignGoodMinKarma': 250.0,
    'fAlignVeryEvilMaxKarma': -750.0, 'fAlignVeryGoodMinKarma': 750.0,
}

#: The notices RewardKarma shows; each game's own plugin carries the text.
NOTICE_SETTINGS = ('sKarmaMinorGained', 'sKarmaMajorGained', 'sKarmaMinorLost', 'sKarmaMajorLost')

#: The sounds RewardKarma plays, by EditorID (PlayerCharacter::RewardKarma, FNV 0x0094fd30).
SOUNDS = {'up': 'UIKarmaUp', 'down': 'UIKarmaDown'}

#: This run's records ('global', 'faction') and {output GLOB FormID: authored value} ('values').
_state: dict = {}


def karma_rank(karma: float) -> int:
    """An actor's authored karma as its TES4KarmaRank rank, 0 .. 100."""
    return max(0, min(100, round((karma - KARMA_FLOOR) / KARMA_STEP)))


def global_values(by_type: dict, master_export: dict, flags: int = 0) -> dict:
    """{output GLOB FormID: value} for the masters' and own globals with every record flag in `flags`."""
    recs = [rec for _, rec in master_records(master_export, 'GLOB')] + list(by_type.get('GLOB', ()))
    return {get_formid(rec, 'FormID'): get_float(rec, 'FLTV.Value') for rec in recs
            if get_int(rec, 'RecordFlags') & flags == flags}


def create_karma_records(writer, master_index, by_type: dict, master_export: dict, fallout: bool) -> dict:
    """{EditorID: FormID} of the karma global and faction, a master's adopted; {} for any other source."""
    _state.clear()
    if not fallout:
        return {}
    start = game_settings(by_type, master_export, ENGINE_SETTINGS)[0]['fDefaultKarma']
    gfid, _ = adopt_or_write(writer, master_index, 'GLOB', KARMA_GLOBAL,
                             lambda fid: global_record(fid, KARMA_GLOBAL, 'f', start))
    ffid, _ = adopt_or_write(writer, master_index, 'FACT', KARMA_FACTION,
                             lambda fid: hidden_faction(fid, KARMA_FACTION))
    _state.update(global_fid=gfid, faction=ffid, values=global_values(by_type, master_export))
    return {KARMA_GLOBAL: gfid, KARMA_FACTION: ffid}


def karma_global() -> int:
    """The player's karma global this run, or 0."""
    return _state.get('global_fid', 0)


def karma_memberships(rec: dict) -> list:
    """[(TES4KarmaRank, rank)] for a FO3/FNV NPC_ or creature's ACBS karma; [] for any other source."""
    faction = _state.get('faction', 0)
    return [(faction, karma_rank(get_float(rec, 'ACBS.Karma')))] if faction else []


def rank_comparand(comp_raw: int, use_global: bool) -> 'float | None':
    """A karma condition's comparand on the TES4KarmaRank scale; None for a global no export holds."""
    value = (_state.get('values', {}).get(comp_raw) if use_global
             else struct.unpack('<f', struct.pack('<I', comp_raw))[0])
    return None if value is None else (value - KARMA_FLOOR) / KARMA_STEP


def karma_faction() -> int:
    """The actors' karma faction this run, or 0."""
    return _state.get('faction', 0)


def _texts(by_type: dict, master_export: dict) -> dict:
    """{notice setting or 'name': text}: the masters' GMSTs and Karma AVIF name, then this plugin's own."""
    recs = [rec for _, rec in master_records(master_export, 'GMST', 'AVIF')]
    recs += list(by_type.get('GMST', ())) + list(by_type.get('AVIF', ()))
    out = {}
    for rec in recs:
        edid = get_str(rec, 'EditorID')
        if edid in NOTICE_SETTINGS:
            out[edid] = get_str(rec, 'DATA.Value')
        elif edid == KARMA_AVIF and get_str(rec, 'FULL'):
            out['name'] = get_str(rec, 'FULL')
    return out


def _sound_rows(by_type: dict, plugin: str, masters: list) -> list:
    """`karma.sound.<up|down>=Owner|SNDR` for the sounds this plugin's export carries."""
    by_edid = {get_str(rec, 'EditorID'): get_formid(rec, 'FormID') for rec in by_type.get('SOUN', ())}
    rows = []
    for key, edid in SOUNDS.items():
        sndr = get_sndr_for_soun(by_edid.get(edid, 0)) if edid in by_edid else 0
        if sndr:
            rows.append(owner_row(f'karma.sound.{key}', sndr, plugin, masters))
    return rows


def karma_rows(by_type: dict, master_export: dict, plugin: str, masters: list, field) -> list:
    """MorrowindRuntime's karma rows: the global, the faction, the settings in effect, the
    notice texts (`field` escapes one) and the sounds; [] when this run made no karma records."""
    if not _state:
        return []
    settings = game_settings(by_type, master_export, ENGINE_SETTINGS)[0]
    return ([owner_row('karma.global', _state['global_fid'], plugin, masters),
             owner_row('karma.faction', _state['faction'], plugin, masters)]
            + [f'karma.{name.lower()}={value:g}' for name, value in settings.items()]
            + [f'karma.{name.lower()}={field(text)}' for name, text in _texts(by_type, master_export).items()]
            + _sound_rows(by_type, plugin, masters))
