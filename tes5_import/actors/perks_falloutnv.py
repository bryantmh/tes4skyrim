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
from .karma_falloutnv import karma_faction, karma_rank
from .perk_goods_falloutnv import create_goods, named_forms
from .perk_stars import ANY_WEAPON, FALLOUT_3, INSECT, NEW_VEGAS, ROBOT, STARS, Star, rank_text
from .radiation_falloutnv import moves_rad_level
from .stat_factions import FALLOUT_SKILL_AVS

#: PRKE DATA of each entry point used: entry point, function (1 set, 2 add, 3 multiply), condition tabs.
_CRIT_CHANCE, _CRIT_DAMAGE, _SNEAK_ATTACK = b'\x01\x02\x03', b'\x02\x03\x03', b'\x12\x03\x03'
_ATTACK_DAMAGE, _LIST_ON_DEATH, _ACTIVATE_CHOICE = b'\x23\x03\x03', b'\x09\x08\x02', b'\x0e\x09\x02'

#: Condition tabs: the perk's owner, then what the entry point names second and third.
_OWNER, _WEAPON, _TARGET, _THE_DEAD, _ACTIVATED = 0, 1, 2, 1, 1

#: Condition functions and operators.
_GET_DETECTED, _GET_DEAD, _GET_IS_ID, _GET_FACTION_RANK, _GET_UNCONSCIOUS = 45, 46, 72, 73, 242
_IS_SNEAKING, _IS_ESSENTIAL, _HAS_PERK, _HAS_KEYWORD = 286, 354, 448, 560
_LESS, _AT_LEAST = 0x80, 0x60
#: Skyrim.esm's keyword ActorTypeNPC, and ActorTypeUndead and ActorTypeDwarven.
_KW_ACTOR_TYPE_NPC, _LIFELESS = 0x00013794, (0x00013796, 0x0001397A)

#: The karma from which Fallout calls someone good, and below whose opposite evil.
_GOOD_KARMA = 250.0

#: Fallout's own base chance is a point per point of Luck; the sheet's Luck moves CritChance from its middle, 5.
_BASE_CRITICAL = 5.0

#: FO3/FNV creature types Mutated Insect and Robot -> their keywords' groups.
_CREATURE_GROUPS = {2: INSECT, 6: ROBOT}

#: The perk that gives a weapon its critical hits, held by the player from the start.
BASE_PERK = 'TES4PerkCriticals'

#: Weapon group -> the EditorID of the game's own perk list naming its weapons.
_SHOTGUN = 'Shotgun'
_LISTS = {'Laser': 'LaserCommanderWeaponsList', _SHOTGUN: 'ShotgunSurgeonWeaponsList', 'Cowboy': 'PerkCowboyWeapons',
          'Fire': 'PerkPyromaniacWeapons', FALLOUT_3: 'FFDCHitSquadList',
          'Professional': 'TheProfessionalWeaponsList', 'Grunt': 'NVDLC02PerkGruntWeapons'}

#: New Vegas's own weapons on Honest Hearts's list for Grunt, which New Vegas itself does not have.
_GRUNT = frozenset({
    'WeapNVLightMachineGun', 'WeapNVMarksmanCarbine', 'WeapNVMarksmanCarbineUnique', 'WeapNVKnifeCombatUnique',
    'WeapKnifeCombat', 'WeapNVGrenadeLauncher', 'WeapNVGrenadeRifle', 'WeapNVGrenadeRifleUnique',
    'WeapNVGrenadeFragHoly', 'WeapGrenadeFrag', 'WeapNVAssaultCarbine', 'WeapNVServiceRifle',
    'WeapNV9mmSubmachineGun', 'WeapNV9mmSubmachineGunUnique', 'WeapNV9mmPistol', 'WeapNV9mmPistolUnique'})

#: The effects no weapon has a part in.
_GENERAL = ('stage', 'insect', 'evil', 'good', 'living', 'robots', 'shutdown')

#: The perk that halves the rads of what is eaten or drunk, its share, and ALCH's Food Item flag.
_LEAD_BELLY, _LEAD_BELLY_SHARE, _FOOD = 'LeadBelly', 0.5, 0x02

#: Robotics Expert's choice on a robot, the script in LegacyRuntime that carries it out, and the player.
_DEACTIVATE, _DEACTIVATE_SCRIPT, _PLAYER = 'Deactivate', 'LegacyRobotShutdown', 0x00000014


#: This run's {weapon: its keywords}, {creature: its type's keyword}, the perks, and the runtime's rows.
_weapon_keywords: dict = {}
_creatures: dict = {}
_perks: set = set()
_rows: list = []
#: {EditorID: FormID} of the masters' source perks and this plugin's.
_named: dict = {}


def _groups(rec: dict, lists: dict) -> list:
    """The weapon groups a WEAP is in: any weapon, its skill, and the game's own perk lists."""
    skill, fid = FALLOUT_SKILL_AVS.get(get_int(rec, 'DNAM.Skill', -1)), get_formid(rec, 'FormID')
    return ([ANY_WEAPON] + ([skill] if skill else [])
            + [group for group, members in lists.items() if fid in members])


def _form_lists(by_type: dict, master_export) -> dict:
    """{weapon group: (FLST FormID, its members)} for each perk list a master or this plugin has, and Grunt's."""
    named = {get_str(rec, 'EditorID'): (fid, rec) for fid, rec in master_records(master_export, 'FLST')}
    named.update({get_str(rec, 'EditorID'): (get_formid(rec, 'FormID'), rec) for rec in by_type.get('FLST', ())})
    lists = {group: (named[edid][0], {get_formid(named[edid][1], key) for key in named[edid][1] if key.startswith('LNAM[')})
             for group, edid in _LISTS.items() if edid in named}
    if NEW_VEGAS in lists:
        lists.setdefault('Grunt', (0, {get_formid(rec, 'FormID') for rec in by_type.get('WEAP', ())
                                       if get_str(rec, 'EditorID') in _GRUNT}))
    return lists


def _keyword(writer, master_index, group: str) -> int:
    """The keyword of a weapon group, a master's adopted."""
    edid = f'TES4Perk{group}'
    return adopt_or_write(writer, master_index, 'KYWD', edid,
                          lambda fid: pack_record('KYWD', fid, 0, pack_string_subrecord('EDID', edid)))[0]


def _entry(point: bytes, value, tabs: dict) -> bytes:
    """One perk entry giving `value`, a number or a leveled list's FormID, where every condition of `tabs`
    ({tab: [CTDA]}) holds."""
    subs = pack_subrecord('PRKE', bytes((2, 0, 0))) + pack_subrecord('DATA', point)
    for tab, ctdas in sorted(tabs.items()):
        subs += pack_subrecord('PRKC', bytes((tab,))) + b''.join(pack_subrecord('CTDA', c) for c in ctdas)
    form = isinstance(value, int)
    return (subs + pack_subrecord('EPFT', b'\3' if form else b'\1')
            + pack_subrecord('EPFD', struct.pack('<I' if form else '<f', value)) + pack_subrecord('PRKF', b''))


def _the_dead(kind: str, robot: int) -> list:
    """The conditions on whose corpse gets a perk's list: an `evil` or `good` person, `robots`, or anything `living`."""
    if kind == 'robots':
        return [build_ctda(_HAS_KEYWORD, param1=robot)]
    if kind == 'living':
        return [build_ctda(_HAS_KEYWORD, param1=keyword, comp_value=0.0) for keyword in (robot, *_LIFELESS)]
    bounds = {'evil': ((_AT_LEAST, 0.0), (_LESS, float(karma_rank(-_GOOD_KARMA) + 1))),
              'good': ((_AT_LEAST, float(karma_rank(_GOOD_KARMA))),)}[kind]
    return [build_ctda(_HAS_KEYWORD, param1=_KW_ACTOR_TYPE_NPC)] + [
        build_ctda(_GET_FACTION_RANK, param1=karma_faction(), comp_value=rank, operator=how) for how, rank in bounds]


def _shutdown(robot: int, spared: list) -> bytes:
    """The choice to deactivate a robot, for a sneaking player no robot but one of `spared` detects."""
    target = [build_ctda(function, comp_value=0.0) for function in (_GET_DEAD, _IS_ESSENTIAL, _GET_UNCONSCIOUS)]
    target += [build_ctda(_HAS_KEYWORD, param1=robot), build_ctda(_GET_DETECTED, param1=_PLAYER, comp_value=0.0)]
    target += [build_ctda(_GET_IS_ID, param1=actor, comp_value=0.0) for actor in spared]
    subs = pack_subrecord('PRKE', bytes((2, 0, 0))) + pack_subrecord('DATA', _ACTIVATE_CHOICE)
    for tab, ctdas in ((_OWNER, [build_ctda(_IS_SNEAKING)]), (_ACTIVATED, target)):
        subs += pack_subrecord('PRKC', bytes((tab,))) + b''.join(pack_subrecord('CTDA', c) for c in ctdas)
    return (subs + pack_subrecord('EPFT', b'\4') + pack_string_subrecord('EPF2', _DEACTIVATE)
            + pack_subrecord('EPF3', bytes(4)) + pack_subrecord('PRKF', b''))


def _general_effect(kind: str, form: int, value: float, forms: dict) -> bytes:
    """An effect no weapon has a part in: a quest stage, a list for the dead, a robot's shutdown, damage to insects."""
    if kind == 'shutdown':
        return _shutdown(forms[ROBOT], forms['spared'])
    if kind == 'stage':
        return (pack_subrecord('PRKE', bytes(3)) + pack_subrecord('DATA', struct.pack('<IHH', form, value, 0))
                + pack_subrecord('PRKF', b''))
    if kind == 'insect':
        return _entry(_ATTACK_DAMAGE, value, {_TARGET: [build_ctda(_HAS_KEYWORD, param1=forms[INSECT])]})
    return _entry(_LIST_ON_DEATH, form, {_THE_DEAD: _the_dead(kind, forms[ROBOT])})


def _effect(kind: str, value: float, keyword: int, forms: dict, newer: list) -> bytes:
    """The entry of one effect; `newer` holds the condition that the next rank is not held yet."""
    weapon = [build_ctda(_HAS_KEYWORD, param1=keyword)]
    owner = {_OWNER: newer} if newer else {}
    against = {'robot': ROBOT, 'critrobot': ROBOT, 'human': 'human'}.get(kind)
    target = {_TARGET: [build_ctda(_HAS_KEYWORD, param1=forms.get(against, _KW_ACTOR_TYPE_NPC))]} if against else {}
    point = {'crit': _CRIT_CHANCE, 'critrobot': _CRIT_CHANCE, 'critdamage': _CRIT_DAMAGE,
             'sneak': _SNEAK_ATTACK}.get(kind, _ATTACK_DAMAGE)
    return _entry(point, value, {**owner, _WEAPON: weapon, **target})


def _perk_record(fid: int, edid: str, name: str, text: str, following: int, entries: bytes, script: str = '') -> bytes:
    """One PERK: playable with a name, hidden without one; `script` holds the fragment its choice runs.

    The fragment's builder is imported here: script_convert.pipeline imports this package.
    """
    from script_convert.pipeline import build_vmad_perk_fragment
    subs = pack_string_subrecord('EDID', edid)
    subs += pack_subrecord('VMAD', build_vmad_perk_fragment(script)) if script else b''
    subs += pack_string_subrecord('FULL', name) if name else b''
    subs += pack_string_subrecord('DESC', text) + pack_subrecord('DATA', bytes((0, 0, 1, int(bool(name)), int(not name))))
    subs += pack_formid_subrecord('NNAM', following) if following else b''
    return pack_record('PERK', fid, 0, subs + entries)


def _rank_ids(writer, star: Star, source: dict) -> list:
    """Each rank's FormID: the game's own perk for the first, derived ones for the rest."""
    first = source.get(star.key) or writer.derive_formid('PERK', f'TES4Perk{star.key}')
    return [first] + [writer.derive_formid('PERK', f'TES4Perk{star.key}{rank}') for rank in range(1, len(star.skills))]


def _rank_entries(star: Star, rank: int, newer: list, forms: dict) -> bytes:
    """The entries of one rank."""
    out = b''
    for kind, group, values in star.effects:
        if kind in _GENERAL:
            out += _general_effect(kind, forms.get(group, 0), values[rank], forms)
        else:
            out += _effect(kind, values[rank], forms[group], forms, newer)
    return out


def _write_star(writer, star: Star, source: dict, forms: dict) -> list:
    """Write a star's perks; its (row name, FormID, whose) for the runtime. `forms` is empty where a master's perk
    of the star already does what it does."""
    ids = _rank_ids(writer, star, source)
    script = _DEACTIVATE_SCRIPT if forms and any(kind == 'shutdown' for kind, *_ in star.effects) else ''
    for rank, fid in enumerate(ids):
        following = ids[rank + 1] if rank + 1 < len(ids) else 0
        newer = [build_ctda(_HAS_PERK, param1=following, comp_value=0.0)] if following else []
        edid = star.key if rank == 0 and star.key in source else f'TES4Perk{star.key}{rank or ""}'
        writer.add_record('PERK', _perk_record(fid, edid, star.name, rank_text(star, rank), following,
                                               _rank_entries(star, rank, newer, forms) if forms else b'', script))
    _perks.update(ids)
    row, woman = f'perk.{star.key.lower()}', source.get(star.woman[0])
    if not woman:
        return [(f'{row}.{rank}', fid, '') for rank, fid in enumerate(ids)]
    writer.add_record('PERK', _perk_record(woman, *star.woman, rank_text(star, 0), 0, b''))
    _perks.add(woman)
    return [(f'{row}.0', ids[0], 'male'), (f'{row}.0', woman, 'female')]


def _tag(by_type: dict, keywords: dict, lists: dict) -> None:
    """Note the keywords of this plugin's weapons, robots and insects."""
    members = {group: found[1] for group, found in lists.items()}
    for rec in by_type.get('WEAP', ()):
        _weapon_keywords[get_formid(rec, 'FormID')] = [keywords[group] for group in _groups(rec, members)]
    for rec in by_type.get('CREA', ()):
        group = _CREATURE_GROUPS.get(get_int(rec, 'DATA.CreatureType', -1))
        if group:
            _creatures[get_formid(rec, 'FormID')] = keywords[group]


def _write_missing(writer, master_index, by_type: dict, named: set, forms: dict) -> None:
    """The perks of a plugin whose masters have the trees: those of a star no master's game has."""
    source = {get_str(rec, 'EditorID'): get_formid(rec, 'FormID') for rec in by_type.get('PERK', ())}
    for star in STARS:
        if star.key in source and star.key not in named:
            made = master_index and master_index.find_by_edid(b'PERK', f'TES4Perk{star.key}')
            _rows.extend(_write_star(writer, star, source, {} if made else forms))


def _write_all(writer, by_type: dict, base: int, goods: dict, forms: dict, lists: dict) -> None:
    """The perks and rows of the first plugin of a game."""
    source = {get_str(rec, 'EditorID'): get_formid(rec, 'FormID') for rec in by_type.get('PERK', ())}
    _rows.append(('perkbase', base, ''))
    _rows.extend((f'perkform.{name}', fid, '') for name, fid in goods.items())
    _rows.extend(('perkform.shotgun', fid, '') for fid in sorted(lists.get(_SHOTGUN, (0, ()))[1]))
    for star in STARS:
        if (star.effects or star.key in source) and (not star.game or star.game in lists):
            _rows.extend(_write_star(writer, star, source, forms))


def _spared(by_type: dict, master_export) -> list:
    """The robots Robotics Expert never deactivates, by its own record."""
    records = [rec for _fid, rec in master_records(master_export, 'PERK')] + list(by_type.get('PERK', ()))
    perk = next((rec for rec in records if get_str(rec, 'EditorID') == 'RoboticsExpert'), {})
    return [get_formid(perk, key) for key in perk if key.startswith('Spared[')]


def create_perks(writer, master_index, by_type: dict, master_export, wanted: bool) -> None:
    """Write a FO3/FNV plugin's perks, the keywords of its weapons and creatures, and keep the runtime's rows; a
    plugin whose master has the trees adds only the perks no master has."""
    for noted in (_weapon_keywords, _creatures, _perks, _rows, _named):
        noted.clear()
    if not wanted:
        return
    lists = _form_lists(by_type, master_export)
    groups = {ANY_WEAPON, ROBOT, INSECT, *FALLOUT_SKILL_AVS.values(), *lists}
    keywords = {group: _keyword(writer, master_index, group) for group in sorted(groups)}
    _tag(by_type, keywords, lists)
    keys = {key for star in STARS for key in (star.key, star.woman[0]) if key}
    masters = {get_str(rec, 'EditorID'): fid for fid, rec in master_records(master_export, 'PERK')}
    _perks.update(fid for edid, fid in masters.items() if edid in keys)
    _named.update(named_forms(by_type, master_export, ('PERK',)))
    base, own = adopt_or_write(
        writer, master_index, 'PERK', BASE_PERK,
        lambda fid: _perk_record(fid, BASE_PERK, '', '', 0,
                                 _effect('crit', _BASE_CRITICAL, keywords[ANY_WEAPON], {}, [])))
    goods = create_goods(writer, master_index, by_type, master_export,
                         {NEW_VEGAS, FALLOUT_3} & set(lists)) if own else {}
    forms = {**named_forms(by_type, master_export, ('QUST', 'LVLI')), **keywords,
             'spared': _spared(by_type, master_export)}
    if own:
        _write_all(writer, by_type, base, goods, forms, lists)
    else:
        _write_missing(writer, master_index, by_type, set(masters), forms)


def is_converted_perk(fid: int) -> bool:
    """Whether FO3/FNV perk `fid` (its output FormID) is one of the trees', so the player can hold it."""
    return fid in _perks


def food_doses(rec: dict, code: str) -> tuple:
    """(share, [CTDA]) of each entry an effect becomes: the rads of a food or drink are halved for who has Lead Belly.

    See: docs/commentary/tes_runtime_radiation.md#lead-belly
    """
    belly = _named.get(_LEAD_BELLY)
    if not belly or not moves_rad_level(code) or not get_int(rec, 'ENIT.Flags') & _FOOD:
        return ((1.0, []),)
    return tuple((share, [build_ctda(_HAS_PERK, param1=belly, comp_value=held)])
                 for share, held in ((1.0, 0.0), (_LEAD_BELLY_SHARE, 1.0)))


def weapon_perk_keywords(rec: dict) -> list:
    """The perk keywords of a WEAP; empty outside FO3/FNV."""
    return _weapon_keywords.get(get_formid(rec, 'FormID'), [])


def creature_perk_keyword(rec: dict) -> int:
    """The keyword of a CREA its game types a robot or a mutated insect, else 0."""
    return _creatures.get(get_formid(rec, 'FormID'), 0)


def perk_rows(plugin: str, masters: list) -> list:
    """This run's rows for LegacyRuntime; a sex after a form names whose perk it is."""
    return [owner_row(name, fid, plugin, masters) + (f'|{whose}' if whose else '') for name, fid, whose in _rows]
