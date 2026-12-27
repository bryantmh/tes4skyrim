"""The More Perks trees as Skyrim's own perk menu shows them: LegacyRuntime.esp's perks, and the framework's files.

Custom Skills Framework (Parapets, MIT) opens StatsMenu on trees described by JSON files. Each file here is one set
of installed games; LegacyRuntime keeps the level globals at its skills and raises the `show` global of the set that
fits.

See: docs/plans/more_perks.md#menu
"""

import json
import struct
from pathlib import Path

from asset_convert.sources import source_registry
from tes5_import.actors.perk_stars import STARS, Star, rank_text
from tes5_import.base.conditions import build_ctda
from tes5_import.base.writer import (pack_formid_subrecord, pack_obnd, pack_record, pack_string_subrecord,
                                     pack_subrecord)
from tools.generators.gen_perk_domes import dome_files, dome_path
from tools.generators.gen_perk_tiles import cell_rows
from tools.release.make_game_select_esp import build_glob

#: The plugin these live in, as the framework and the runtime name a form of it.
PLUGIN = 'LegacyRuntime.esp'

#: Where the runtime reads its table, and where the framework looks for a menu, in the mod.
TREE_TABLE = 'SKSE/Plugins/LegacyRuntime/legacy_perks.txt'
MENU_DIR = 'SKSE/Plugins/CustomSkills'

#: Skill -> (its name on the tree, what it covers), in the order the menu turns through them.
SKILLS = {
    'Unarmored': ('Unarmored', 'The art of avoiding or reducing injury during combat by evading, deflecting or '
                               'absorbing blows while wearing no armor.'),
    'Guns': ('Guns', 'The use of conventional firearms, from pistols and rifles to miniguns and missile launchers.'),
    'EnergyWeapons': ('Energy Weapons', 'The use of lasers, plasma weapons and everything else that runs on cells.'),
    'Explosives': ('Explosives', 'The use of grenades, mines and other explosives, and the disarming of them.'),
    'Science': ('Science', 'The hacking of terminals, and the making and recycling of ammunition and chemicals.'),
    'Medicine': ('Medicine', 'How much good Stimpaks and other medicine do you.'),
}
_FALLOUT = tuple(skill for skill in SKILLS if skill != 'Unarmored')

#: Menu -> (its skills, whether the stars only New Vegas has are on it); the runtime picks by the games loaded.
MENUS = {'LegacyMorrowind': (('Unarmored',), False),
         'LegacyFallout3': (_FALLOUT, False), 'LegacyNewVegas': (_FALLOUT, True),
         'LegacyMorrowindFallout3': (tuple(SKILLS), False), 'LegacyMorrowindNewVegas': (tuple(SKILLS), True)}

#: The stars a game has from a DLC: star -> (whether that game is New Vegas, the DLC's plugin).
DLC_STARS = {'NVDLC01AndStayBack': (True, 'DeadMoney.esm'), 'NukaChemist': (False, 'BrokenSteel.esm'),
             'DLC03RadAbsorption': (False, 'BrokenSteel.esm')}

#: The weapon list both Fallout games have; a star of any other is New Vegas's.
_SHARED_LIST = 'Fire'

FID_SHOW, FID_LEVEL, FID_RATIO, FID_ABILITY, FID_PERK = 0x01000B00, 0x01000B08, 0x01000B10, 0x01000B18, 0x01000B20

#: Skyrim.esm: the keywords of worn armor.
_ARMOR_HEAVY, _ARMOR_LIGHT = 0x0006BBD2, 0x0006BBD3
#: Skyrim.esm: the effects of Wind Walker (+50 StaminaRateMult), Reflect Blows, Fortify Health and Resist Poison.
_STAMINA_RATE_EFFECT, _REFLECT_EFFECT, _HEALTH_EFFECT, _POISON_EFFECT = 0x00105F21, 0x00108A41, 0x000A1A3F, 0x000AA024
_EITHER_HAND = 0x00013F44

#: Condition functions, operators, and the actor value Health.
_GET_GLOBAL, _RANDOM_PERCENT, _HAS_PERK, _GET_AV_PERCENT, _WORN_HAS_KEYWORD = 74, 77, 448, 640, 682
_LESS, _AT_LEAST, _HEALTH = 0x80, 0x60, 24

#: PRKE DATA of each entry point used: entry point, function (3 = multiply value), condition tabs.
_INCOMING_STAGGER, _FALLING_DAMAGE, _INCOMING_DAMAGE = b'\x21\x03\x02', b'\x3a\x03\x01', b'\x24\x03\x03'

#: Units of the framework's tree per pixel of the drawing, and the drawing's center and floor.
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

#: (star key, effect, magnitude, conditions) of each ability; Skyrim's own first two need a full set of armor.
_ABILITIES = (('WindWalker', _STAMINA_RATE_EFFECT, 50.0, _NO_ARMOR),
              ('KickBack', _REFLECT_EFFECT, 100.0, _ONE_IN_TEN + _NO_ARMOR),
              ('LifeGiver', _HEALTH_EFFECT, 30.0, b''), ('Cyborg', _POISON_EFFECT, 10.0, b''))


def _multiply(entry: bytes, value: float, conditions: bytes) -> bytes:
    """An entry multiplying `entry` by `value` where the perk's owner meets `conditions`."""
    return (pack_subrecord('PRKE', bytes((2, 0, 0))) + pack_subrecord('DATA', entry)
            + pack_subrecord('PRKC', b'\0') + conditions + pack_subrecord('EPFT', b'\1')
            + pack_subrecord('EPFD', struct.pack('<f', value)) + pack_subrecord('PRKF', b''))


def _grant(index: int) -> bytes:
    """An entry that gives ability `index`."""
    return (pack_subrecord('PRKE', bytes((1, 0, 0))) + pack_formid_subrecord('DATA', FID_ABILITY + index)
            + pack_subrecord('PRKF', b''))


#: Star key -> its entries here; the runtime or a Fallout plugin's own perk does the rest.
_ENTRIES = {'SureFooting': _multiply(_INCOMING_STAGGER, 0.5, _NO_ARMOR),
            'LightLanding': _multiply(_FALLING_DAMAGE, 0.5, _NO_ARMOR),
            'Untouchable': _multiply(_INCOMING_DAMAGE, 0.0, _ONE_IN_TEN + _NO_ARMOR),
            'NerdRage': _multiply(_INCOMING_DAMAGE, 0.5,
                                  _condition(_GET_AV_PERCENT, param1=_HEALTH, comp_value=0.2, operator=_LESS)),
            **{ability[0]: _grant(i) for i, ability in enumerate(_ABILITIES)}}


def _perk_ids() -> dict:
    """{star key: its ranks' FormIDs}, in STARS' order from FID_PERK."""
    ids, fid = {}, FID_PERK
    for star in STARS:
        ids[star.key] = tuple(range(fid, fid + len(star.skills)))
        fid += len(star.skills)
    return ids


PERK_IDS = _perk_ids()


def last_perk() -> int:
    """The highest FormID used here."""
    return max(max(ids) for ids in PERK_IDS.values())


def _level_global(skill: str) -> int:
    """The global holding the player's level of `skill`."""
    return FID_LEVEL + list(SKILLS).index(skill)


def _needs(star: Star, rank: int) -> bytes:
    """The conditions to buy a rank: the skill, then the rank before it or any star that opens this one."""
    ids = PERK_IDS[star.key]
    subs = _condition(_GET_GLOBAL, param1=_level_global(star.skill), comp_value=float(star.skills[rank]),
                      operator=_AT_LEAST)
    opens = [ids[rank - 1]] if rank else [PERK_IDS[key][0] for key in star.after.split(',') if key]
    return subs + b''.join(_condition(_HAS_PERK, param1=fid, is_or=i + 1 < len(opens)) for i, fid in enumerate(opens))


def _perk(star: Star, rank: int) -> bytes:
    """The PERK of one rank, named next to the rank after it."""
    ids = PERK_IDS[star.key]
    subs = pack_string_subrecord('EDID', f'LegacyRuntime_{star.key}{star.skills[rank]:02d}')
    subs += pack_string_subrecord('FULL', star.name)
    subs += pack_string_subrecord('DESC', rank_text(star, rank)) + _needs(star, rank)
    subs += pack_subrecord('DATA', bytes((0, 0, len(star.skills) - rank, 1, 0)))
    if rank + 1 < len(ids):
        subs += pack_formid_subrecord('NNAM', ids[rank + 1])
    return pack_record('PERK', ids[rank], 0, subs + _ENTRIES.get(star.key, b''))


def _ability(index: int) -> bytes:
    """One constant ability."""
    key, effect, magnitude, conditions = _ABILITIES[index]
    subs = pack_string_subrecord('EDID', f'LegacyRuntime_{key}Ability') + pack_obnd()
    subs += pack_formid_subrecord('ETYP', _EITHER_HAND) + pack_string_subrecord('DESC', '')
    subs += pack_subrecord('SPIT', struct.pack('<IIIfII12x', 0, 0, 4, 0.0, 0, 0))
    subs += pack_formid_subrecord('EFID', effect) + pack_subrecord('EFIT', struct.pack('<fII', magnitude, 0, 0))
    return pack_record('SPEL', FID_ABILITY + index, 0, subs + conditions)


def _globals() -> list:
    """(FormID, name) of each global: a menu's `show`, and a skill's level and progress."""
    return ([(FID_SHOW + i, f'Show{menu}') for i, menu in enumerate(MENUS)]
            + [(first + i, f'{kind}{skill}') for first, kind in ((FID_LEVEL, 'Level'), (FID_RATIO, 'Progress'))
               for i, skill in enumerate(SKILLS)])


def perk_records() -> dict:
    """{record type: bytes} for LegacyRuntime.esp."""
    return {'GLOB': b''.join(build_glob(fid, f'LegacyRuntime_{name}') for fid, name in _globals()),
            'PERK': b''.join(_perk(star, rank) for star in STARS for rank in range(len(star.skills))),
            'SPEL': b''.join(_ability(i) for i in range(len(_ABILITIES)))}


# ---------------------------------------------------------------------------
#  The runtime's table and the framework's files
# ---------------------------------------------------------------------------

def _form(fid: int) -> str:
    """A form as the framework and the runtime name it."""
    return f'{PLUGIN}|{fid & 0xFFFFFF:06X}'


def runtime_rows() -> list:
    """`show.<menu>`, `level.<skill>`, `progress.<skill>` and `bought.<star>.<rank>` rows, each a form."""
    rows = [f'show.{menu.lower()}={_form(FID_SHOW + i)}' for i, menu in enumerate(MENUS)]
    for i, skill in enumerate(SKILLS):
        rows += [f'level.{skill.lower()}={_form(FID_LEVEL + i)}', f'progress.{skill.lower()}={_form(FID_RATIO + i)}']
    return rows + [f'bought.{star.key.lower()}.{rank}={_form(fid)}'
                   for star in STARS for rank, fid in enumerate(PERK_IDS[star.key])]


def missing_dlc(export_root: str) -> frozenset:
    """The plugins of `DLC_STARS` no registered install has."""
    dirs = [Path(row['path']) for row in source_registry.directories(str(export_root))]
    return frozenset(plugin for _game, plugin in DLC_STARS.values() if not any((d / plugin).is_file() for d in dirs))


def _shown(star: Star, new_vegas: bool, missing: frozenset) -> bool:
    """Whether a game's tree has `star`: its weapons are the game's, and the DLC it comes from is installed."""
    of_dlc, plugin = DLC_STARS.get(star.key, (None, ''))
    return (new_vegas or star.game in ('', _SHARED_LIST)) and not (of_dlc == new_vegas and plugin in missing)


def _tree(skill: str, new_vegas: bool, missing: frozenset) -> list:
    """The framework's nodes of one tree: each star's place, its first perk, and the stars it opens."""
    stars = [star for star in STARS if star.skill == skill and _shown(star, new_vegas, missing)]
    return [{'id': star.key, 'perk': _form(PERK_IDS[star.key][0]),
             'x': round((TREE_CENTER - star.at[0]) * TREE_SCALE, 3), 'y': round((TREE_FLOOR - star.at[1]) * TREE_SCALE, 3),
             'links': [other.key for other in stars if star.key in other.after.split(',')]}
            for star in stars]


def menu_file(index: int, missing: frozenset = frozenset()) -> dict:
    """One menu's file; the camera takes the dome's point after its trees' as its right."""
    name = list(MENUS)[index]
    skills, new_vegas = MENUS[name]
    return {'version': 1, 'showMenu': _form(FID_SHOW + index),
            'skydome': {'model': dome_path(name), 'cameraRightPoint': max(2, len(skills))},
            'skills': [{'id': f'Legacy{skill}', 'name': SKILLS[skill][0], 'description': SKILLS[skill][1],
                        'level': _form(_level_global(skill)),
                        'ratio': _form(_level_global(skill) - FID_LEVEL + FID_RATIO),
                        'nodes': _tree(skill, new_vegas, missing)} for skill in skills]}


def config_files(export_root: str) -> list:
    """The runtime's table, one framework file per menu, and the domes, as `[(path in the mod, bytes)]`."""
    missing = missing_dlc(export_root)
    trees = {name: [[node['id'] for node in _tree(skill, new_vegas, missing)] for skill in skills]
             for name, (skills, new_vegas) in MENUS.items()}
    return ([(TREE_TABLE, ('\n'.join(runtime_rows() + cell_rows(trees)) + '\n').encode('utf-8'))]
            + [(f'{MENU_DIR}/{name}.json', json.dumps(menu_file(i, missing), indent=1).encode('utf-8'))
               for i, name in enumerate(MENUS)]
            + dome_files({name: skills for name, (skills, _new_vegas) in MENUS.items()}, export_root))
