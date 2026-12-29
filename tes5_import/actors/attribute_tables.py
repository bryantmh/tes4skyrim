"""A TES4 source's character-sheet tables, in the Morrowind sidecar's formats.

MorrowindRuntime's sheet reads every folder under `SKSE/Plugins/MorrowindRuntime/`.
A TES4 plugin stages there what the sheet needs from it, keyed as the Morrowind
tables are so one reader serves every game: SKIL rows under the namesake TES3
skill, RACE rows under the Skyrim races a player of the race wears, NPC_ and
CREA rows under the EditorID, and the player attribute globals it owns.

See: docs/commentary/morrowind_runtime.md#tes4-tables
"""

import os

from script_convert.message_menus import (CHARGEN_BIRTHSIGN_GLOBAL, CHARGEN_CLASS_GLOBAL,
                                          table_field)
from tes4_export.record_types.morrowind import MW_SKILL_TO_TES4
from tes4_export.record_types.morrowind_quiz import QUIZ_SIG

from core.chargen_source import own_sign_lines
from core.plugin_masters import is_tes3_export
from ..base.equivalents import RACE_MAP, SKYRIM_VAMPIRE_RACES
from ..base.owned_records import (CHARGEN_REQUEST_GLOBAL, DIALOGUE_OPEN_GLOBAL, PLAYER_ATTRIBUTE_GLOBALS,
                                  TALKED_TO_PC_FACTION, TES4_ATTRIBUTE_NAMES, WELL_KNOWN_PROPERTIES, owner_row)
from ..base.race_lookup import tes4_race_edid
from ..base.text_reader import get_float, get_formid, get_int, get_str, parse_export_file
from ..dialogue.morrowind_sidecar import (ACTORS_TABLE, GMST_TABLE, PERSUADE_INDEX, RACES_TABLE, SIDECAR_DIR,
                                          SKILLS_TABLE, plugin_stem)
from ..dialogue.morrowind_teleport import EFFECT_FORMS_TABLE, TELEPORTS_TABLE, copy_rows
from ..record_types.crime import bounty_rows
from ..record_types.projectile_falloutnv import blast_damage
from .custom_skill_items import (custom_skill_item_rows, heal_rows, limb_rows, reset_skill_effects,
                                 withdrawal_rows)
from .disposition import disposition_rows
from .karma_falloutnv import karma_rows
from .misc_stats import stat_lines
from .reputation_falloutnv import reputation_rows
from ..dialogue.radio_moved_falloutnv import moved_rows
from ..dialogue.radio_range_falloutnv import radio_rows
from .special_falloutnv import START_ATTRIBUTE, custom_governing_rows, skill_rows
from .perks_falloutnv import perk_rows
from .stat_factions import FALLOUT_SKILL_AVS, faction_rows

#: Player attribute globals `strength=Plugin.esm|FormID`, then stat factions `faction.<TES4 av>=...`.
ATTRIBUTES_TABLE = 'attributes_formid.txt'

#: The class and birthsign menus' rows and globals, by menu index.
CHARGEN_TABLE = 'chargen.txt'

#: The Statistics tab's standing globals, misc stats and their labels.
STATS_TABLE = 'stats.txt'

#: Morrowind.esm's persuasion settings and window text, `name=type,value` (#persuasion-in-skyrims-dialogue).
PERSUASION_GMSTS = (
    'fFatigueBase=f,1.25', 'fFatigueMult=f,0.5', 'fPersonalityMod=f,5.0', 'fLuckMod=f,10.0',
    'fReputationMod=f,1.0', 'fLevelMod=f,5.0', 'fBribe10Mod=f,35.0', 'fBribe100Mod=f,75.0',
    'fBribe1000Mod=f,150.0', 'fPerDieRollMult=f,0.30000001192092896', 'fPerTempMult=f,1.0',
    'iPerMinChance=i,5', 'iPerMinChange=i,10',
    'sPersuasionMenuTitle=s,Persuasion', 'sAdmire=s,Admire', 'sIntimidate=s,Intimidate', 'sTaunt=s,Taunt',
    'sBribe 10 Gold=s,Bribe 10 Gold', 'sBribe 100 Gold=s,Bribe 100 Gold', 'sBribe 1000 Gold=s,Bribe 1000 Gold',
    'sAdmireSuccess=s,Admire Success', 'sAdmireFail=s,Admire Fail',
    'sIntimidateSuccess=s,Intimidate Success', 'sIntimidateFail=s,Intimidate Fail',
    'sTauntSuccess=s,Taunt Success', 'sTauntFail=s,Taunt Fail',
    'sBribeSuccess=s,Bribe Success', 'sBribeFail=s,Bribe Fail', 'sGold=s,Gold', 'sCancel=s,Cancel',
)

#: TES4 skill index (actor value - 12) -> its namesake TES3 skill index.
TES4_SKILL_TO_MW = {0: 1, 1: 8, 2: 5, 3: 0, 4: 4, 5: 26, 6: 3, 7: 16, 8: 11, 9: 13,
                    10: 10, 11: 12, 12: 14, 13: 15, 14: 20, 15: 21, 16: 23, 17: 24,
                    18: 18, 19: 19, 20: 25}

#: The 21 skills in TES4 index order, as NPC_ DATA names them.
SKILL_NAMES = ('Armorer', 'Athletics', 'Blade', 'Block', 'Blunt', 'HandToHand',
               'HeavyArmor', 'Alchemy', 'Alteration', 'Conjuration', 'Destruction',
               'Illusion', 'Mysticism', 'Restoration', 'Acrobatics', 'LightArmor',
               'Marksman', 'Mercantile', 'Security', 'Sneak', 'Speechcraft')

#: CREA DATA's skill per specialization (Combat, Magic, Stealth).
_CREATURE_SKILLS = ('CombatSkill', 'MagicSkill', 'StealthSkill')

#: TES4 skills' first actor value; RACE DATA.Flags Playable; ACBS.Flags Female.
_FIRST_SKILL_AV, _PLAYABLE, _FEMALE = 12, 0x1, 0x1

#: TES3 indices of the NPC_ row's own Speechcraft and Mercantile columns.
_MW_SPEECHCRAFT, _MW_MERCANTILE = 25, 24


def skill_lines(skills: list) -> tuple:
    """(`{TES4 index: specialization}`, SKIL.txt rows `m=attribute|specialization|use1,use2`)."""
    specs, lines = {}, []
    for rec in skills:
        tes4 = get_int(rec, 'DATA.Action', -1) - _FIRST_SKILL_AV
        if tes4 not in TES4_SKILL_TO_MW:
            continue
        specs[tes4] = get_int(rec, 'DATA.Specialization')
        uses = ','.join(f"{get_float(rec, f'DATA.UseValue{n}'):g}" for n in (1, 2))
        lines.append(f"{TES4_SKILL_TO_MW[tes4]}={get_int(rec, 'DATA.Attribute')}|"
                     f"{specs[tes4]}|{uses}")
    return specs, sorted(lines, key=lambda line: int(line.split('=')[0]))


def _attributes(rec: dict, prefix: str) -> str:
    """The eight attributes under `prefix`, comma-joined in TES3 order."""
    return ','.join(str(get_int(rec, f'{prefix}{name}')) for name in TES4_ATTRIBUTE_NAMES)


def race_lines(races: list) -> list:
    """RACE.txt rows `FORMID=race|8 male|8 female` for each playable race, under its
    Skyrim race and that race's vampire; a race Oblivion knows wins over a stand-in."""
    rows = {}
    for rec in sorted(races, key=lambda r: tes4_race_edid(int(r['FormID'], 16)) is None):
        edid = tes4_race_edid(int(rec['FormID'], 16))
        race = RACE_MAP.get(edid) if get_int(rec, 'DATA.Flags') & _PLAYABLE else None
        if race not in SKYRIM_VAMPIRE_RACES:
            continue
        value = (f"{get_str(rec, 'EditorID')}|{_attributes(rec, 'ATTR.Male.')}|"
                 f"{_attributes(rec, 'ATTR.Female.')}")
        for form in (race, SKYRIM_VAMPIRE_RACES[race]):
            rows.setdefault(form, f'{form:08X}={value}')
    return [rows[form] for form in sorted(rows)]


def _mw_skills(value_of) -> list:
    """The 27 TES3 skill slots, each its TES4 fold's value; Enchant 0."""
    return [value_of(MW_SKILL_TO_TES4[m]) if MW_SKILL_TO_TES4[m] < len(SKILL_NAMES) else 0
            for m in range(len(MW_SKILL_TO_TES4))]


def _actor_line(rec: dict, skills: list) -> str:
    """One NPC_.txt row: identity, level, attributes and skills; the AI and
    faction columns TES4 authors differently stay 0."""
    attributes = _attributes(rec, 'DATA.')
    race = tes4_race_edid(int(get_str(rec, 'RNAM.Race', '0') or '0', 16), '')
    female = get_int(rec, 'ACBS.Flags') & _FEMALE
    fields = (race, '', '', 0, 50, 1 if female else 0, get_str(rec, 'FULL'),
              get_int(rec, 'ACBS.Level'), 0, get_int(rec, 'DATA.Personality'),
              get_int(rec, 'DATA.Luck'), skills[_MW_SPEECHCRAFT], skills[_MW_MERCANTILE],
              0, 0, 0, 0, 0, 0, attributes, ','.join(str(v) for v in skills))
    return f"{get_str(rec, 'EditorID')}=" + '|'.join(str(f).replace('|', ' ') for f in fields)


def actor_lines(npcs: list, creatures: list, specs: dict) -> list:
    """NPC_.txt rows for every NPC_ and CREA with an EditorID. A creature's skill is
    its Combat, Magic or Stealth skill by the skill's specialization, as OpenMW reads one."""
    lines = []
    for rec in npcs:
        if get_str(rec, 'EditorID'):
            lines.append(_actor_line(rec, _mw_skills(
                lambda t, r=rec: get_int(r, f'DATA.{SKILL_NAMES[t]}'))))
    for rec in creatures:
        if get_str(rec, 'EditorID'):
            lines.append(_actor_line(rec, _mw_skills(
                lambda t, r=rec: get_int(r, f'DATA.{_CREATURE_SKILLS[specs.get(t, 0)]}'))))
    return lines


def persuade_lines(npcs: list) -> list:
    """`FormID=EditorID` for each NPC_ the runtime persuades in Skyrim's dialogue: its NPC_.txt row's key."""
    return [f"{get_str(rec, 'FormID')}={get_str(rec, 'EditorID')}" for rec in npcs if get_str(rec, 'EditorID')]


def global_lines(plugin: str, masters: list) -> list:
    """attributes_formid.txt rows for the attribute globals this plugin itself holds."""
    rows = []
    names = [name.lower() for name in TES4_ATTRIBUTE_NAMES] + ['dialogueopen']
    for name, edid in zip(names, list(PLAYER_ATTRIBUTE_GLOBALS) + [DIALOGUE_OPEN_GLOBAL]):
        fid = WELL_KNOWN_PROPERTIES.get(edid, 0)
        if fid and fid >> 24 == len(masters):
            rows.append(f'{name}={plugin}|{fid:08X}')
    return rows + talked_rows(plugin, masters)


def talked_rows(plugin: str, masters: list) -> list:
    """The `talkedtopc` row for the talked-to-player faction this plugin itself holds."""
    fid = WELL_KNOWN_PROPERTIES.get(TALKED_TO_PC_FACTION, 0)
    return [f'talkedtopc={plugin}|{fid:08X}'] if fid and fid >> 24 == len(masters) else []


def chargen_lines(plan: dict, plugin: str, masters: list) -> list:
    """chargen.txt rows: the request and choice globals, then the plugin's own
    `class.<i>=name` and `sign.<i>=name` in its menu order. The menus' rows are
    the shared table's (core.chargen_source)."""
    lines = []
    for row, edid in (('form.request', CHARGEN_REQUEST_GLOBAL),
                      ('form.class', CHARGEN_CLASS_GLOBAL),
                      ('form.birthsign', CHARGEN_BIRTHSIGN_GLOBAL)):
        fid = WELL_KNOWN_PROPERTIES.get(edid, 0)
        if fid:
            lines.append(owner_row(row, fid, plugin, masters))
    for kind, key in (('class', 'class'), ('sign', 'birthsign')):
        lines += [f"{kind}.{i}={table_field(row['name'])}"
                  for i, row in enumerate(plan.get(key, {}).get('rows', ()))]
    return lines


def write_stats_table(by_type: dict, writer, output_path: str, export_dir: str) -> int:
    """Stage the Statistics tab's rows: a TES4 plugin's standing, stats, page and
    labels (misc_stats), and every plugin's own realms' bounties; 1 if written.

    See: docs/commentary/morrowind_runtime.md#statistics-tab
    """
    plugin = os.path.basename(output_path)
    out_dir = os.path.join(os.path.dirname(output_path), SIDECAR_DIR, plugin_stem(plugin))
    lines = bounty_rows(plugin, writer.masters)
    if not is_tes3_export(export_dir):
        lines += stat_lines(by_type, plugin, writer.masters)
    if lines:
        os.makedirs(out_dir, exist_ok=True)
    return _write(os.path.join(out_dir, STATS_TABLE), lines)


def quiz_lines(export_dir: str) -> list:
    """chargen.txt's `quiz.<i>=question|one|two|three|sound` rows, from the export's MWQZ dump.

    See: docs/commentary/morrowind_runtime.md#class-choice
    """
    path = os.path.join(export_dir, f'{QUIZ_SIG}.txt')
    recs = sorted(parse_export_file(path) if os.path.isfile(path) else [], key=lambda r: get_int(r, 'Number'))
    fields = ('Question', 'AnswerOne', 'AnswerTwo', 'AnswerThree')
    return [f'quiz.{i}=' + '|'.join([table_field(rec.get(key, '')) for key in fields]
                                    + [table_field(rec.get('Sound', '').replace('/', chr(92)).lower())])
            for i, rec in enumerate(recs)]


def write_chargen_table(plan: dict, writer, output_path: str, export_dir: str) -> int:
    """Stage the chargen menus' table for MorrowindRuntime, with the export's class quiz; 1 if written.

    See: docs/commentary/morrowind_runtime.md#chargen-menus
    """
    plugin = os.path.basename(output_path)
    out_dir = os.path.join(os.path.dirname(output_path), SIDECAR_DIR, plugin_stem(plugin))
    lines = chargen_lines(plan, plugin, writer.masters) + own_sign_lines(export_dir, plugin) if plan else []
    lines += quiz_lines(export_dir)
    if lines:
        os.makedirs(out_dir, exist_ok=True)
    return _write(os.path.join(out_dir, CHARGEN_TABLE), lines)


def _write(path: str, lines: list) -> int:
    """Write a table, or delete a stale one when there is nothing to write; 1 if written."""
    if not lines:
        if os.path.isfile(path):
            os.remove(path)
        return 0
    with open(path, 'w', encoding='utf-8') as handle:
        handle.write('\n'.join(lines) + '\n')
    return 1


def weapon_skill_rows(weapons: list, plugin: str, masters: list) -> list:
    """`weapon.<skill>=Plugin|FormID` for each WEAP whose authored skill is a custom skill,
    plus `|<damage>` when its projectile explodes (what one blast trains).
    See: docs/commentary/tes_runtime_custom_skills.md#explosives-experience
    """
    rows = []
    for rec in weapons:
        skill = FALLOUT_SKILL_AVS.get(get_int(rec, 'DNAM.Skill', -1))
        if skill:
            row = owner_row(f'weapon.{skill.lower()}', get_formid(rec, 'FormID'), plugin, masters)
            blast = blast_damage(get_formid(rec, 'DNAM.Projectile'))
            rows.append(f'{row}|{blast:g}' if blast > 0 else row)
    return rows


#: Each custom skill's own AVIF, by FO3/FNV actor value: AVIF FormID is 0x490 + actor value.
_SKILL_AVIF_AV = {'Science': 40, 'Explosives': 35, 'Guns': 41, 'EnergyWeapons': 34, 'Medicine': 37}
#: Skills that merge several Fallout skills keep the runtime's own name, not one source AVIF's FULL.
_MERGED_SKILLS = frozenset({'Guns'})
_AVIF_FORMID_BASE = 0x490


def skill_text_rows(avifs: list) -> list:
    """`name.<skill>=FULL` (not for a merged skill) and `desc.<skill>=DESC` from each custom skill's AVIF."""
    by_fid = {get_formid(rec, 'FormID') & 0xFFFFFF: rec for rec in avifs}
    rows = []
    for skill, av in _SKILL_AVIF_AV.items():
        rec = by_fid.get(_AVIF_FORMID_BASE + av)
        if not rec:
            continue
        if skill not in _MERGED_SKILLS:
            rows.append(f'name.{skill.lower()}={table_field(get_str(rec, "FULL"))}')
        rows.append(f'desc.{skill.lower()}={table_field(get_str(rec, "DESC"))}')
    return rows


def write_skill_table(by_type: dict, writer, output_path: str, fallout: bool, master_export=None,
                      export_dir: str = '') -> int:
    """Stage a plugin's custom skill rows for MorrowindRuntime: a FO3/FNV
    plugin's stat factions, attribute globals, training weapons, names, karma and
    start tables, and any plugin's skill books and skill effects; files written.

    See: docs/commentary/tes_runtime_custom_skills.md#design
    See: docs/commentary/tes_runtime_karma.md#design
    """
    plugin = os.path.basename(output_path)
    out_dir = os.path.join(os.path.dirname(output_path), SIDECAR_DIR, plugin_stem(plugin))
    lines = (faction_rows(plugin, writer.masters)
             + weapon_skill_rows(by_type.get('WEAP', []), plugin, writer.masters)
             + heal_rows(by_type.get('ALCH', []), plugin, writer.masters)
             + limb_rows(by_type.get('ALCH', []), plugin, writer.masters)
             + withdrawal_rows(plugin, writer.masters) + perk_rows(plugin, writer.masters)
             + skill_text_rows(by_type.get('AVIF', []))
             + karma_rows(by_type, master_export, plugin, writer.masters, table_field)
             + reputation_rows(plugin, writer.masters, table_field)
             + radio_rows(by_type, plugin, writer, table_field, master_export) + moved_rows(by_type, plugin, writer, export_dir)
             + global_lines(plugin, writer.masters) + custom_governing_rows() if fallout else [])
    lines += custom_skill_item_rows(by_type.get('BOOK', []), plugin, writer.masters)
    reset_skill_effects()
    tables = {ATTRIBUTES_TABLE: lines, **(_fallout_start_tables(plugin, writer.masters) if fallout else {})}
    if any(tables.values()):
        os.makedirs(out_dir, exist_ok=True)
    return sum(_write(os.path.join(out_dir, table), rows) for table, rows in tables.items())


def _fallout_start_tables(plugin: str, masters: list) -> dict:
    """A FO3/FNV plugin's SKIL rows, its player's start (every attribute at the
    shared start), its SPECIAL effects and its attribute-screen request row, by table.
    See: docs/plans/character_sheet.md#special
    """
    start = {'EditorID': 'Player', **{f'DATA.{name}': START_ATTRIBUTE for name in TES4_ATTRIBUTE_NAMES}}
    request = WELL_KNOWN_PROPERTIES.get(CHARGEN_REQUEST_GLOBAL, 0)
    return {SKILLS_TABLE: skill_rows(),
            TELEPORTS_TABLE: copy_rows(plugin, len(masters)),
            ACTORS_TABLE: [_actor_line(start, [0] * len(MW_SKILL_TO_TES4))],
            CHARGEN_TABLE: [owner_row('form.request', request, plugin, masters)] if request else []}


def write_attribute_tables(by_type: dict, writer, output_path: str, persuasion: bool = True) -> int:
    """Stage this TES4 plugin's own SKIL, RACE, NPC_/CREA, global, attribute-effect
    and statistics tables, and the persuasion tables when its game persuades; files written."""
    plugin = os.path.basename(output_path)
    out_dir = os.path.join(os.path.dirname(output_path), SIDECAR_DIR, plugin_stem(plugin))
    specs, skills = skill_lines(by_type.get('SKIL', []))
    tables = {SKILLS_TABLE: skills, RACES_TABLE: race_lines(by_type.get('RACE', [])),
              ACTORS_TABLE: actor_lines(by_type.get('NPC_', []), by_type.get('CREA', []), specs),
              ATTRIBUTES_TABLE: (global_lines(plugin, writer.masters)
                                 + faction_rows(plugin, writer.masters)),
              TELEPORTS_TABLE: copy_rows(plugin, len(writer.masters)),
              EFFECT_FORMS_TABLE: disposition_rows(plugin, writer.masters),
              PERSUADE_INDEX: persuade_lines(by_type.get('NPC_', [])) if persuasion else [],
              GMST_TABLE: list(PERSUASION_GMSTS) if persuasion else []}
    if not any(tables.values()) and not os.path.isdir(out_dir):
        return 0
    os.makedirs(out_dir, exist_ok=True)
    written = sum(_write(os.path.join(out_dir, table), lines) for table, lines in tables.items())
    print(f'  Attribute tables: {len(skills)} skills, {len(tables[RACES_TABLE])} race rows, '
          f'{len(tables[ACTORS_TABLE])} actors, {len(tables[ATTRIBUTES_TABLE])} globals, '
          f'{len(tables[TELEPORTS_TABLE])} attribute effects')
    return written
