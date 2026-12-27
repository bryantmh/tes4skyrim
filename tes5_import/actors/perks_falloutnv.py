"""The Fallout perks of the skills Skyrim lacks that a FO3/FNV plugin holds itself.

A perk keeps its source FormID where the game has it, so authored conditions on it (a stimpak's Fast Metabolism, a
magazine's Retention, a hand load's Hand Loader) work as written. A weapon perk tests a keyword put on the weapons of
the game's own perk list, so with both games loaded each game's perk moves its own weapons only. The player buys
LegacyRuntime.esp's perk of the same star, and LegacyRuntime gives these along with it.

See: docs/plans/more_perks.md#trees
"""

import struct

from ..base.conditions import build_ctda
from ..base.owned_records import adopt_or_write, owner_row
from ..base.text_reader import get_formid, get_int, get_str
from ..base.writer import pack_formid_subrecord, pack_record, pack_string_subrecord, pack_subrecord
from ..packages.aliases import master_records
from .perk_stars import ANY_WEAPON, ROBOT, STARS, Star, rank_text
from .stat_factions import FALLOUT_SKILL_AVS

#: PRKE DATA of each entry point used: entry point, function (1 set, 2 add, 3 multiply), condition tabs.
_CRIT_CHANCE, _CRIT_DAMAGE = b'\x01\x02\x03', b'\x02\x03\x03'
_ATTACK_DAMAGE, _INCOMING_DAMAGE, _TARGET_STAGGER = b'\x23\x03\x03', b'\x24\x03\x03', b'\x22\x01\x02'

#: Condition tabs: the perk's owner, then what the entry point names second and third.
_OWNER, _WEAPON, _TARGET, _ATTACKER_WEAPON = 0, 1, 2, 2

#: Condition functions and the operator "less than".
_RANDOM_PERCENT, _GET_EQUIPPED, _HAS_PERK, _HAS_KEYWORD, _LESS = 77, 182, 448, 560, 0x80
_KW_ACTOR_TYPE_NPC = 0x00013794

#: Fallout's own base chance is a point per point of Luck; the sheet's Luck moves CritChance from its middle, 5.
_BASE_CRITICAL = 5.0

#: FO3/FNV creature type Robot.
_CREATURE_ROBOT = 6

#: The perk that gives a weapon its critical hits, held by the player from the start.
BASE_PERK = 'TES4PerkCriticals'

#: Weapon group -> the EditorID of the game's own perk list naming its weapons.
_LISTS = {'Plasma': 'PlasmaSpazWeaponList', 'Laser': 'LaserCommanderWeaponsList',
          'Shotgun': 'ShotgunSurgeonWeaponsList', 'Cowboy': 'PerkCowboyWeapons', 'Fire': 'PerkPyromaniacWeapons'}

#: FO3/FNV actor value Big Guns, a weapon group of its own inside Guns.
_BIG_GUNS_AV = 33


#: This run's {weapon FormID: keyword FormIDs}, the robots' keyword, the perks by FormID, and the runtime's rows.
_weapon_keywords: dict = {}
_robots: dict = {}
_perks: set = set()
_rows: list = []


def _groups(rec: dict, lists: dict) -> list:
    """The weapon groups a WEAP is in: any weapon, its skill, big guns, and the game's own perk lists."""
    av, fid = get_int(rec, 'DNAM.Skill', -1), get_formid(rec, 'FormID')
    skill = FALLOUT_SKILL_AVS.get(av)
    return ([ANY_WEAPON] + ([skill] if skill else []) + (['BigGuns'] if av == _BIG_GUNS_AV else [])
            + [group for group, members in lists.items() if fid in members])


def _form_lists(by_type: dict, master_export) -> dict:
    """{weapon group: (FLST FormID, its members)} for each perk list a master or this plugin has."""
    named = {get_str(rec, 'EditorID'): (fid, rec) for fid, rec in master_records(master_export, 'FLST')}
    named.update({get_str(rec, 'EditorID'): (get_formid(rec, 'FormID'), rec) for rec in by_type.get('FLST', ())})
    return {group: (named[edid][0], {get_formid(named[edid][1], key) for key in named[edid][1] if key.startswith('LNAM[')})
            for group, edid in _LISTS.items() if edid in named}


def _keyword(writer, master_index, group: str) -> int:
    """The keyword of a weapon group, a master's adopted."""
    edid = f'TES4Perk{group}'
    return adopt_or_write(writer, master_index, 'KYWD', edid,
                          lambda fid: pack_record('KYWD', fid, 0, pack_string_subrecord('EDID', edid)))[0]


def _entry(point: bytes, value: float, tabs: dict) -> bytes:
    """One perk entry giving `value` where every condition of `tabs` ({tab: [CTDA]}) holds."""
    subs = pack_subrecord('PRKE', bytes((2, 0, 0))) + pack_subrecord('DATA', point)
    for tab, ctdas in sorted(tabs.items()):
        subs += pack_subrecord('PRKC', bytes((tab,))) + b''.join(pack_subrecord('CTDA', c) for c in ctdas)
    return (subs + pack_subrecord('EPFT', b'\1') + pack_subrecord('EPFD', struct.pack('<f', value))
            + pack_subrecord('PRKF', b''))


def _effect(kind: str, value: float, keyword: int, forms: dict, newer: list) -> bytes:
    """The entry of one effect; `newer` holds the condition that the next rank is not held yet."""
    weapon = [build_ctda(_HAS_KEYWORD, param1=keyword)]
    owner = {_OWNER: newer} if newer else {}
    if kind == 'crit':
        return _entry(_CRIT_CHANCE, value, {**owner, _WEAPON: weapon})
    if kind == 'critdamage':
        return _entry(_CRIT_DAMAGE, value, {**owner, _WEAPON: weapon})
    if kind == 'incoming':
        return _entry(_INCOMING_DAMAGE, value, {**owner, _ATTACKER_WEAPON: weapon})
    if kind == 'stagger':
        rolls = [build_ctda(_GET_EQUIPPED, param1=forms['list']),
                 build_ctda(_RANDOM_PERCENT, comp_value=10.0, operator=_LESS)]
        return _entry(_TARGET_STAGGER, value, {_OWNER: rolls})
    against = {'robot': forms['robot'], 'human': _KW_ACTOR_TYPE_NPC}.get(kind)
    target = {_TARGET: [build_ctda(_HAS_KEYWORD, param1=against)]} if against else {}
    return _entry(_ATTACK_DAMAGE, value, {**owner, _WEAPON: weapon, **target})


def _perk_record(fid: int, edid: str, name: str, text: str, following: int, entries: bytes) -> bytes:
    """One PERK: playable with a name, hidden without one."""
    subs = pack_string_subrecord('EDID', edid)
    subs += pack_string_subrecord('FULL', name) if name else b''
    subs += pack_string_subrecord('DESC', text) + pack_subrecord('DATA', bytes((0, 0, 1, int(bool(name)), int(not name))))
    subs += pack_formid_subrecord('NNAM', following) if following else b''
    return pack_record('PERK', fid, 0, subs + entries)


def _rank_ids(writer, star: Star, source: dict) -> list:
    """Each rank's FormID: the game's own perk for the first, derived ones for the rest."""
    first = source.get(star.key) or writer.derive_formid('PERK', f'TES4Perk{star.key}')
    return [first] + [writer.derive_formid('PERK', f'TES4Perk{star.key}{rank}') for rank in range(1, len(star.skills))]


def _write_star(writer, star: Star, source: dict, keywords: dict, lists: dict) -> list:
    """Write a star's perks; its (row name, FormID) for the runtime."""
    ids = _rank_ids(writer, star, source)
    for rank, fid in enumerate(ids):
        following = ids[rank + 1] if rank + 1 < len(ids) else 0
        newer = [build_ctda(_HAS_PERK, param1=following, comp_value=0.0)] if following else []
        entries = b''.join(
            _effect(kind, values[rank], keywords[group],
                    {'list': lists.get(group, (0,))[0], 'robot': keywords[ROBOT]}, newer)
            for kind, group, values in star.effects)
        edid = star.key if rank == 0 and star.key in source else f'TES4Perk{star.key}{rank or ""}'
        writer.add_record('PERK', _perk_record(fid, edid, star.name, rank_text(star, rank), following,
                                               entries))
    _perks.update(ids)
    return [(f'perk.{star.key.lower()}.{rank}', fid) for rank, fid in enumerate(ids)]


def _tag(by_type: dict, keywords: dict, lists: dict) -> None:
    """Note the keywords of this plugin's weapons and robots."""
    members = {group: found[1] for group, found in lists.items()}
    for rec in by_type.get('WEAP', ()):
        _weapon_keywords[get_formid(rec, 'FormID')] = [keywords[group] for group in _groups(rec, members)]
    _robots.update({get_formid(rec, 'FormID'): keywords[ROBOT] for rec in by_type.get('CREA', ())
                    if get_int(rec, 'DATA.CreatureType', -1) == _CREATURE_ROBOT})


def create_perks(writer, master_index, by_type: dict, master_export, wanted: bool) -> None:
    """Write a FO3/FNV plugin's perks, weapon and robot keywords, and keep the runtime's rows; a plugin whose master
    has them only tags its own weapons and robots."""
    for noted in (_weapon_keywords, _robots, _perks, _rows):
        noted.clear()
    if not wanted:
        return
    lists = _form_lists(by_type, master_export)
    groups = {ANY_WEAPON, ROBOT, 'BigGuns', *FALLOUT_SKILL_AVS.values(), *lists}
    keywords = {group: _keyword(writer, master_index, group) for group in sorted(groups)}
    _tag(by_type, keywords, lists)
    keys = {star.key for star in STARS}
    _perks.update(fid for fid, rec in master_records(master_export, 'PERK') if get_str(rec, 'EditorID') in keys)
    base, own = adopt_or_write(
        writer, master_index, 'PERK', BASE_PERK,
        lambda fid: _perk_record(fid, BASE_PERK, '', '', 0,
                                 _effect('crit', _BASE_CRITICAL, keywords[ANY_WEAPON], {}, [])))
    if not own:
        return
    source = {get_str(rec, 'EditorID'): get_formid(rec, 'FormID') for rec in by_type.get('PERK', ())}
    _rows.append(('perkbase', base))
    for star in STARS:
        if (star.effects or star.key in source) and (not star.game or star.game in lists):
            _rows.extend(_write_star(writer, star, source, keywords, lists))


def is_converted_perk(fid: int) -> bool:
    """Whether FO3/FNV perk `fid` (its output FormID) is one of the trees', so the player can hold it."""
    return fid in _perks


def weapon_perk_keywords(rec: dict) -> list:
    """The perk keywords of a WEAP; empty outside FO3/FNV."""
    return _weapon_keywords.get(get_formid(rec, 'FormID'), [])


def robot_keyword(rec: dict) -> int:
    """The robots' keyword for a CREA the game types a robot, else 0."""
    return _robots.get(get_formid(rec, 'FormID'), 0)


def perk_rows(plugin: str, masters: list) -> list:
    """This run's `perkbase=` and `perk.<star>.<rank>=` rows for LegacyRuntime."""
    return [owner_row(name, fid, plugin, masters) for name, fid in _rows]
