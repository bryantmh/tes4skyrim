"""The More Perks trees as Skyrim's own perk menu shows them: LegacyRuntime.esp's perks, and the runtime's files.

LegacyRuntime opens StatsMenu on trees described by JSON files. Each file here is one set of installed games; the
runtime keeps the level globals at its skills and opens the set that fits.

See: docs/plans/more_perks.md#menu
"""

import json
import struct
from pathlib import Path

from asset_convert.sources import source_registry
from tes5_import.actors.perk_stars import ASKS, FALLOUT_3, NEW_VEGAS, STARS, Star, WASTELANDER, rank_text
from tes5_import.actors.special_falloutnv import SPECIAL_NAMES, SPECIAL_SCALE
from tes5_import.base.conditions import build_ctda
from tes5_import.base.writer import (pack_formid_subrecord, pack_obnd, pack_record, pack_string_subrecord,
                                     pack_subrecord)
from tools.generators.gen_perk_domes import dome_files, dome_path
from tools.generators.gen_perk_tiles import cell_rows
from tools.release.make_game_select_esp import build_glob

#: The plugin these live in, as the runtime names a form of it.
PLUGIN = 'LegacyRuntime.esp'

#: Where the runtime reads its table and its menus, in the mod.
TREE_TABLE = 'SKSE/Plugins/LegacyRuntime/legacy_perks.txt'
MENU_DIR = 'SKSE/Plugins/LegacyPerks'

#: Skill -> (its name on the tree, what it covers), in the order the menu turns through them.
SKILLS = {
    'Unarmored': ('Unarmored', 'The art of avoiding or reducing injury during combat by evading, deflecting or '
                               'absorbing blows while wearing no armor.'),
    'Guns': ('Guns', 'Guns determines your effectiveness with any weapon that uses conventional ammunition (.22 LR, '
                     ".357 Magnum, 5mm, 10mm, 5.56mm, .308, .45-70 Gov't etc.)."),
    'EnergyWeapons': ('Energy Weapons', 'The Energy Weapons skill determines your effectiveness with any weapon that '
                                        'uses Small Energy Cells, Micro Fusion Cells, EC Packs, or Flamer Fuel as '
                                        'ammunition.'),
    'Explosives': ('Explosives', 'The Explosives skill determines the ease of disarming any hostile mines and the '
                                 'effectiveness of any explosive weapon (all mines, all grenades, Missile Launcher, '
                                 'Fat Man, etc.).'),
    'Science': ('Science', 'The Science skill represents your combined scientific knowledge, and is primarily used '
                           'to hack restricted computer terminals. It can also be used to recycle Energy Weapon '
                           'ammunition at workbenches.'),
    'Medicine': ('Medicine', 'The Medicine skill is trained by using Stimpaks. Some perks and dialogue options '
                             'require it.'),
    WASTELANDER: ('Wastelander', 'Perks that require a character level instead of a skill.'),
}
_FALLOUT = tuple(skill for skill in SKILLS if skill != 'Unarmored')

#: Menu -> (its skills, the Fallout games whose stars are on it); the runtime picks by the games loaded.
MENUS = {'LegacyMorrowind': (('Unarmored',), ()),
         'LegacyFallout3': (_FALLOUT, (FALLOUT_3,)), 'LegacyNewVegas': (_FALLOUT, (NEW_VEGAS,)),
         'LegacyMorrowindFallout3': (tuple(SKILLS), (FALLOUT_3,)),
         'LegacyMorrowindNewVegas': (tuple(SKILLS), (NEW_VEGAS,)),
         'LegacyFallouts': (_FALLOUT, (FALLOUT_3, NEW_VEGAS)),
         'LegacyMorrowindFallouts': (tuple(SKILLS), (FALLOUT_3, NEW_VEGAS))}

#: The stars a game has from a DLC: star -> (that game, the DLC's plugin).
DLC_STARS = {'NVDLC01AndStayBack': (NEW_VEGAS, 'DeadMoney.esm'), 'NukaChemist': (FALLOUT_3, 'BrokenSteel.esm'),
             'DLC03RadAbsorption': (FALLOUT_3, 'BrokenSteel.esm'),
             'DLC03NuclearAnomaly': (FALLOUT_3, 'BrokenSteel.esm'),
             'NVDLC02HomeOnTheRange': (NEW_VEGAS, 'HonestHearts.esm'),
             'NVDLC03ThemsGoodEatingPerk': (NEW_VEGAS, 'OldWorldBlues.esm'),
             'NVDLC04ThoughtYouForDeadPerk': (NEW_VEGAS, 'LonesomeRoad.esm'),
             'NVDLC04JustLuckyImAlivePerk': (NEW_VEGAS, 'LonesomeRoad.esm'),
             'NVDLC04AintLikeThatNowPerk': (NEW_VEGAS, 'LonesomeRoad.esm'),
             'NVDLC01JunkRounds': (NEW_VEGAS, 'DeadMoney.esm'), 'NVDLC02Grunt': (NEW_VEGAS, 'HonestHearts.esm'),
             'NVDLC02EyeForEye': (NEW_VEGAS, 'HonestHearts.esm'),
             'NVDLC04CertifiedTechPerk': (NEW_VEGAS, 'LonesomeRoad.esm'),
             'NVDLC05MadBomber': (NEW_VEGAS, 'GunRunnersArsenal.esm')}

#: The stars that only unlock their DLC's own recipes: with that DLC not loaded the runtime leaves them out.
_RECIPES_ALONE = ('NVDLC01JunkRounds', 'NVDLC05MadBomber')

#: The weapon list both Fallout games have; a star of any other but Fallout 3's own is New Vegas's.
_SHARED_LIST = 'Fire'

FID_LEVEL, FID_RATIO, FID_ABILITY, FID_PERK = 0x01000B08, 0x01000B10, 0x01000B18, 0x01000B20
#: The globals of the player's karma, and of the karma Thought You Died was bought with.
FID_KARMA, FID_KARMA_KEPT = 0x01000B07, 0x01000B0F
#: The globals of the player's attributes that SPECIAL reads, from the first; the limbs' records start at 0xC00.
FID_ATTRIBUTE = 0x01000BF0
_ATTRIBUTES = tuple(dict.fromkeys(SPECIAL_NAMES.values()))
#: The player's own level: the menu names every condition on a tree's level as a skill, Wastelander's too.
FID_OWN_LEVEL = FID_ATTRIBUTE + len(_ATTRIBUTES)
#: How many of the limbs Eye for Eye counts are crippled.
FID_CRIPPLED = FID_OWN_LEVEL + 1

#: Skyrim.esm: the keywords of worn armor.
_ARMOR_HEAVY, _ARMOR_LIGHT = 0x0006BBD2, 0x0006BBD3
#: Skyrim.esm: the effects of Wind Walker (+50 StaminaRateMult), Reflect Blows, Fortify Health and Resist Poison.
_STAMINA_RATE_EFFECT, _REFLECT_EFFECT, _HEALTH_EFFECT, _POISON_EFFECT = 0x00105F21, 0x00108A41, 0x000A1A3F, 0x000AA024
#: Skyrim.esm: the effects of Extra Pockets (CarryWeight) and Dual Flurry (the speed of both hands' weapons).
_CARRY_EFFECT, _SPEED_EFFECT = 0x00096591, 0x00108A3E
_EITHER_HAND, _KW_ACTOR_TYPE_NPC = 0x00013F44, 0x00013794

#: Condition functions and operators.
_GET_SEX, _GET_GLOBAL, _RANDOM_PERCENT, _HAS_PERK, _HAS_KEYWORD = 70, 74, 77, 448, 560
_WORN_HAS_KEYWORD = 682
_LESS, _AT_LEAST, _AT_MOST = 0x80, 0x60, 0xA0
_MAN, _WOMAN = 0, 1

#: PRKE DATA of each entry point used: entry point, function (1 = set, 3 = multiply), condition tabs.
_INCOMING_STAGGER, _FALLING_DAMAGE, _INCOMING_DAMAGE = b'\x21\x03\x02', b'\x3a\x03\x01', b'\x24\x03\x03'
_ATTACK_DAMAGE, _CRIT_DAMAGE, _ENEMY_CRITICAL = b'\x23\x03\x03', b'\x02\x03\x03', b'\x11\x01\x03'

#: Units of the menu's tree per pixel of the drawing, and the drawing's center and floor.
TREE_SCALE, TREE_CENTER, TREE_FLOOR = 1 / 93.0, 320, 450


# ---------------------------------------------------------------------------
#  LegacyRuntime.esp's records
# ---------------------------------------------------------------------------

def _condition(function: int, **how) -> bytes:
    """One CTDA subrecord."""
    return pack_subrecord('CTDA', build_ctda(function, **how))


_NO_ARMOR = b''.join(_condition(_WORN_HAS_KEYWORD, param1=kind, comp_value=0.0)
                     for kind in (_ARMOR_LIGHT, _ARMOR_HEAVY))
_ONE_IN_TEN = _condition(_RANDOM_PERCENT, comp_value=10.0, operator=_LESS)

#: Ten more Health for each hundred of the karma kept, ten times at most.
_KARMA_HEALTH = tuple((_HEALTH_EFFECT, 10.0, _condition(_GET_GLOBAL, param1=FID_KARMA_KEPT, comp_value=100.0 * step,
                                                        operator=_AT_LEAST)) for step in range(1, 11))

#: (star key, its (effect, magnitude, conditions)...) of each ability; Skyrim's own first two need a full set of armor.
_ABILITIES = (('WindWalker', ((_STAMINA_RATE_EFFECT, 50.0, _NO_ARMOR),)),
              ('KickBack', ((_REFLECT_EFFECT, 100.0, _ONE_IN_TEN + _NO_ARMOR),)),
              ('LifeGiver', ((_HEALTH_EFFECT, 30.0, b''),)), ('Cyborg', ((_POISON_EFFECT, 10.0, b''),)),
              ('StrongBack', ((_CARRY_EFFECT, 50.0, b''),)), ('NVDLC04ThoughtYouForDeadPerk', _KARMA_HEALTH),
              ('NVDLC04AintLikeThatNowPerk', ((_STAMINA_RATE_EFFECT, 25.0, b''), (_SPEED_EFFECT, 1.2, b''))))


def _multiply(entry: bytes, value: float, conditions: bytes, target: bytes = b'') -> bytes:
    """An entry moving `entry` by `value` where the perk's owner meets `conditions` and who is hit `target`'s."""
    return (pack_subrecord('PRKE', bytes((2, 0, 0))) + pack_subrecord('DATA', entry)
            + pack_subrecord('PRKC', b'\0') + conditions
            + (pack_subrecord('PRKC', b'\2') + target if target else b'') + pack_subrecord('EPFT', b'\1')
            + pack_subrecord('EPFD', struct.pack('<f', value)) + pack_subrecord('PRKF', b''))


def _against(sex: int, other: int) -> bytes:
    """10% more damage by someone of `sex` against a person of the sex `other`."""
    return _multiply(_ATTACK_DAMAGE, 1.1, _condition(_GET_SEX, param1=sex),
                     _condition(_GET_SEX, param1=other) + _condition(_HAS_KEYWORD, param1=_KW_ACTOR_TYPE_NPC))


def _grant(index: int) -> bytes:
    """An entry that gives ability `index`."""
    return (pack_subrecord('PRKE', bytes((1, 0, 0))) + pack_formid_subrecord('DATA', FID_ABILITY + index)
            + pack_subrecord('PRKF', b''))


#: No enemy hits critically.
_NO_CRITICALS = _multiply(_ENEMY_CRITICAL, 0.0, b'')

#: Star key -> its entries here; an ability of its own is added to them, and the runtime or a game's perk does the rest.
_ENTRIES = {'SureFooting': _multiply(_INCOMING_STAGGER, 0.5, _NO_ARMOR),
            'LightLanding': _multiply(_FALLING_DAMAGE, 0.5, _NO_ARMOR),
            'Untouchable': _multiply(_INCOMING_DAMAGE, 0.0, _ONE_IN_TEN + _NO_ARMOR),
            'LadyKiller': _against(_MAN, _WOMAN) + _against(_WOMAN, _MAN),
            'ConfirmedBachelor': _against(_MAN, _MAN) + _against(_WOMAN, _WOMAN),
            'BloodyMess': _multiply(_ATTACK_DAMAGE, 1.05, b''),
            'Cyborg': _multiply(_INCOMING_DAMAGE, 0.9, b''),
            'NVDLC02EyeForEye': b''.join(
                _multiply(_ATTACK_DAMAGE, 1.1, _condition(_GET_GLOBAL, param1=FID_CRIPPLED, comp_value=float(limbs),
                                                          operator=_AT_LEAST)) for limbs in range(1, 6)),
            'NVDLC04ThoughtYouForDeadPerk': _multiply(_ATTACK_DAMAGE, 1.1, b'') + _NO_CRITICALS,
            'NVDLC04JustLuckyImAlivePerk': _multiply(_CRIT_DAMAGE, 1.5, b'') + _NO_CRITICALS,
            'NVDLC04AintLikeThatNowPerk': _NO_CRITICALS}
_GRANTS = {ability[0]: _grant(i) for i, ability in enumerate(_ABILITIES)}


#: Star -> how many FormIDs after its own once held ranks and perks no Fallout has; a save may still name them.
_RETIRED = {'GunNut': 2, 'RapidReload': 4, 'Finesse': 1, 'SetLasersForFunPerk': 3, 'RunNGun': 1}


def _perk_ids() -> dict:
    """{star key: its ranks' FormIDs}, in STARS' order from FID_PERK."""
    ids, fid = {}, FID_PERK
    for star in STARS:
        ids[star.key] = tuple(range(fid, fid + len(star.skills)))
        fid += len(star.skills) + _RETIRED.get(star.key, 0)
    return ids


PERK_IDS = _perk_ids()


def last_perk() -> int:
    """The highest FormID used here."""
    return max(max(ids) for ids in PERK_IDS.values())


def _level_global(skill: str) -> int:
    """The global holding the player's level of `skill`."""
    return FID_LEVEL + list(SKILLS).index(skill)


def attributes_asked(star: Star) -> dict:
    """{attribute: the least it must be} for a star: SPECIAL through the attributes Fallout reads, ten to a point."""
    asked = {}
    for stat, points in ASKS.get(star.key, (0, {}))[1].items():
        name = SPECIAL_NAMES[stat.lower()]
        asked[name] = max(asked.get(name, 0), points * SPECIAL_SCALE)
    return asked


def _asks_text(star: Star) -> str:
    """What a star asks for besides the skill the menu shows itself, as a sentence after its text."""
    level = ASKS.get(star.key, (0, {}))[0]
    parts = ([f'level {level}'] if level else []) + [f'{least} {name}' for name, least in attributes_asked(star).items()]
    return f" (Requires {', '.join(parts)}.)" if parts else ''


def _needs(star: Star, rank: int) -> bytes:
    """The conditions to buy a rank: the skill, the level, the attributes, the karma, then the rank before it.

    In Unarmored's tree, as in Skyrim's, a star also opens the next; no Fallout perk asks for another.
    See: docs/plans/more_perks.md#trees
    """
    ids = PERK_IDS[star.key]
    subs = _condition(_GET_GLOBAL, param1=_level_global(star.skill), comp_value=float(star.skills[rank]),
                      operator=_AT_LEAST)
    asked = [(FID_OWN_LEVEL, ASKS.get(star.key, (0, {}))[0])]
    asked += [(FID_ATTRIBUTE + _ATTRIBUTES.index(name), least) for name, least in attributes_asked(star).items()]
    subs += b''.join(_condition(_GET_GLOBAL, param1=form, comp_value=float(least), operator=_AT_LEAST)
                     for form, least in asked if least)
    for bound, how in zip(star.karma, (_AT_LEAST, _AT_MOST)):
        subs += _condition(_GET_GLOBAL, param1=FID_KARMA, comp_value=float(bound), operator=how) if bound else b''
    before = star.after.split(',') if star.skill == 'Unarmored' and star.after else []
    opens = [ids[rank - 1]] if rank else [PERK_IDS[key][0] for key in before]
    return subs + b''.join(_condition(_HAS_PERK, param1=fid, is_or=i + 1 < len(opens)) for i, fid in enumerate(opens))


def _perk(star: Star, rank: int) -> bytes:
    """The PERK of one rank, named next to the rank after it."""
    ids = PERK_IDS[star.key]
    subs = pack_string_subrecord('EDID', f'LegacyRuntime_{star.key}{star.skills[rank]:02d}')
    subs += pack_string_subrecord('FULL', star.name)
    subs += pack_string_subrecord('DESC', rank_text(star, rank) + _asks_text(star)) + _needs(star, rank)
    subs += pack_subrecord('DATA', bytes((0, 0, len(star.skills) - rank, 1, 0)))
    if rank + 1 < len(ids):
        subs += pack_formid_subrecord('NNAM', ids[rank + 1])
    return pack_record('PERK', ids[rank], 0, subs + _GRANTS.get(star.key, b'')
                       + _ENTRIES.get(star.key, b''))


def _ability(index: int) -> bytes:
    """One constant ability."""
    key, effects = _ABILITIES[index]
    subs = pack_string_subrecord('EDID', f'LegacyRuntime_{key}Ability') + pack_obnd()
    subs += pack_formid_subrecord('ETYP', _EITHER_HAND) + pack_string_subrecord('DESC', '')
    subs += pack_subrecord('SPIT', struct.pack('<IIIfII12x', 0, 0, 4, 0.0, 0, 0))
    for effect, magnitude, conditions in effects:
        subs += (pack_formid_subrecord('EFID', effect) + pack_subrecord('EFIT', struct.pack('<fII', magnitude, 0, 0))
                 + conditions)
    return pack_record('SPEL', FID_ABILITY + index, 0, subs)


def _globals() -> list:
    """(FormID, name) of each global: a skill's level and progress, the karmas and the attributes."""
    return ([(FID_KARMA, 'Karma'), (FID_KARMA_KEPT, 'KarmaKept')]
            + [(FID_ATTRIBUTE + i, name) for i, name in enumerate(_ATTRIBUTES)] + [(FID_OWN_LEVEL, 'OwnLevel'),
                                                                                     (FID_CRIPPLED, 'Crippled')]
            + [(first + i, f'{kind}{skill}') for first, kind in ((FID_LEVEL, 'Level'), (FID_RATIO, 'Progress'))
               for i, skill in enumerate(SKILLS)])


def perk_records() -> dict:
    """{record type: bytes} for LegacyRuntime.esp."""
    return {'GLOB': b''.join(build_glob(fid, f'LegacyRuntime_{name}') for fid, name in _globals()),
            'PERK': b''.join(_perk(star, rank) for star in STARS for rank in range(len(star.skills))),
            'SPEL': b''.join(_ability(i) for i in range(len(_ABILITIES)))}


# ---------------------------------------------------------------------------
#  The runtime's table and its menus
# ---------------------------------------------------------------------------

def _form(fid: int) -> str:
    """A form as the runtime names it."""
    return f'{PLUGIN}|{fid & 0xFFFFFF:06X}'


def runtime_rows() -> list:
    """`level.<skill>`, `progress.<skill>`, `bought.<star>.<rank>` and the karmas' rows, each a form."""
    rows = [f'ownlevel={_form(FID_OWN_LEVEL)}', f'karma={_form(FID_KARMA)}', f'karmakept={_form(FID_KARMA_KEPT)}',
            f'crippled={_form(FID_CRIPPLED)}']
    rows += [f'attribute.{name.lower()}={_form(FID_ATTRIBUTE + i)}' for i, name in enumerate(_ATTRIBUTES)]
    for i, skill in enumerate(SKILLS):
        rows += [f'level.{skill.lower()}={_form(FID_LEVEL + i)}', f'progress.{skill.lower()}={_form(FID_RATIO + i)}']
    return rows + [f'bought.{star.key.lower()}.{rank}={_form(fid)}'
                   for star in STARS for rank, fid in enumerate(PERK_IDS[star.key])]


def missing_dlc(export_root: str) -> frozenset:
    """The plugins of `DLC_STARS` no registered install has."""
    dirs = [Path(row['path']) for row in source_registry.directories(str(export_root))]
    return frozenset(plugin for _game, plugin in DLC_STARS.values() if not any((d / plugin).is_file() for d in dirs))


def _shown(star: Star, games: tuple, missing: frozenset) -> bool:
    """Whether the tree of `games` has `star`: one of them has it, from no DLC or from one that is installed."""
    of_dlc, plugin = DLC_STARS.get(star.key, (None, ''))
    every = star.game in ('', _SHARED_LIST)
    having = [game for game in games if every or game == (FALLOUT_3 if star.game == FALLOUT_3 else NEW_VEGAS)]
    return star.skill == 'Unarmored' or any(game != of_dlc or plugin not in missing for game in having)


def _tree(skill: str, games: tuple, missing: frozenset) -> list:
    """The nodes of one tree: each star's place, its first perk, the stars it opens, and whether it is recipes alone."""
    stars = [star for star in STARS if star.skill == skill and _shown(star, games, missing)]
    return [{'id': star.key, 'perk': _form(PERK_IDS[star.key][0]),
             'x': round((TREE_CENTER - star.at[0]) * TREE_SCALE, 3), 'y': round((TREE_FLOOR - star.at[1]) * TREE_SCALE, 3),
             'links': [other.key for other in stars if star.key in other.after.split(',')],
             **({'recipes': True} if star.key in _RECIPES_ALONE else {})}
            for star in stars]


def menu_file(index: int, missing: frozenset = frozenset()) -> dict:
    """One menu's file."""
    name = list(MENUS)[index]
    skills, games = MENUS[name]
    return {'skydome': {'model': dome_path(name)},
            'skills': [{'id': f'Legacy{skill}', 'name': SKILLS[skill][0], 'description': SKILLS[skill][1],
                        'level': _form(_level_global(skill)),
                        'ratio': _form(_level_global(skill) - FID_LEVEL + FID_RATIO),
                        'nodes': _tree(skill, games, missing)} for skill in skills]}


def config_files(export_root: str) -> list:
    """The runtime's table, one file per menu, and the domes, as `[(path in the mod, bytes)]`."""
    missing = missing_dlc(export_root)
    trees = {name: [[node['id'] for node in _tree(skill, games, missing)] for skill in skills]
             for name, (skills, games) in MENUS.items()}
    return ([(TREE_TABLE, ('\n'.join(runtime_rows() + cell_rows(trees)) + '\n').encode('utf-8'))]
            + [(f'{MENU_DIR}/{name}.json', json.dumps(menu_file(i, missing), indent=1).encode('utf-8'))
               for i, name in enumerate(MENUS)]
            + dome_files({name: skills for name, (skills, _games) in MENUS.items()}, export_root))
