"""A TES4 source's character-sheet tables, in the Morrowind sidecar's formats.

See: docs/commentary/morrowind_runtime.md#tes4-tables
"""

import struct

from core import birthsign_text, chargen_source
from script_convert import chargen_plan, message_menus
from tes4_export.record_types.morrowind import MW_SKILL_TO_TES4
from tes5_import.actors import attribute_tables as tables
from tes5_import.actors import custom_skill_items, karma_falloutnv, misc_stats, special_falloutnv, stat_factions
from tes5_import.base import conditions, owned_records
from tes5_import.record_types import crime, equipment, projectile_falloutnv, world_falloutnv
from tes5_import.base.text_reader import set_formid_index_offset


def _race(fid: str, playable: int, male: int, female: int) -> dict:
    """A RACE export record with every attribute at `male` / `female`."""
    rec = {'FormID': fid, 'EditorID': f'Race{fid}', 'DATA.Flags': str(playable)}
    for name in owned_records.TES4_ATTRIBUTE_NAMES:
        rec[f'ATTR.Male.{name}'] = str(male)
        rec[f'ATTR.Female.{name}'] = str(female)
    return rec


def test_namesakes_agree_with_the_morrowind_fold():
    """Each TES4 skill's namesake folds back into that same TES4 skill."""
    assert len(tables.TES4_SKILL_TO_MW) == 21
    assert len(set(tables.TES4_SKILL_TO_MW.values())) == 21
    for tes4, mw in tables.TES4_SKILL_TO_MW.items():
        assert MW_SKILL_TO_TES4[mw] == tes4


def test_skill_row_is_keyed_by_the_namesake():
    """Oblivion's Blade (actor value 14) is Long Blade's row, 5."""
    blade = {'DATA.Action': '14', 'DATA.Attribute': '0', 'DATA.Specialization': '0',
             'DATA.UseValue1': '1.5', 'DATA.UseValue2': '0.0'}
    specs, lines = tables.skill_lines([blade])
    assert lines == ['5=0|0|1.5,0'] and specs == {2: 0}


def test_playable_race_lands_on_its_skyrim_race_and_vampire():
    """Dark Elf keys DarkElfRace and its vampire; Dremora is skipped."""
    lines = tables.race_lines([_race('000191C1', 1, 40, 30), _race('00038010', 0, 50, 50)])
    assert lines == ['00013742=Race000191C1|40,40,40,40,40,40,40,40|30,30,30,30,30,30,30,30',
                     '0008883D=Race000191C1|40,40,40,40,40,40,40,40|30,30,30,30,30,30,30,30']


def test_player_row_carries_its_authored_attributes():
    """Oblivion's Player record is the start the race moves."""
    player = {'EditorID': 'Player', 'FULL': 'Bendu Olo', 'RNAM.Race': '00000907',
              'ACBS.Flags': '0', 'ACBS.Level': '1', 'DATA.Strength': '50',
              'DATA.Luck': '50', 'DATA.Personality': '50', 'DATA.Speechcraft': '5'}
    line, = tables.actor_lines([player], [], {})
    key, value = line.split('=', 1)
    fields = value.split('|')
    assert key == 'Player' and fields[0] == 'Imperial' and fields[6] == 'Bendu Olo'
    assert fields[19] == '50,0,0,0,0,0,50,50'
    assert fields[20].split(',')[25] == '5'


def test_only_the_plugins_own_globals_are_listed(monkeypatch):
    """A global adopted from a master is the master's sidecar's row."""
    monkeypatch.setitem(owned_records.WELL_KNOWN_PROPERTIES, 'TES4PlayerStrength', 0x01000A01)
    monkeypatch.setitem(owned_records.WELL_KNOWN_PROPERTIES, 'TES4PlayerLuck', 0x00000A08)
    assert tables.global_lines('Mod.esp', ['Oblivion.esm']) == ['strength=Mod.esp|01000A01']


class _Writer:
    """Just enough PluginWriter for `_emit_global`."""

    def __init__(self):
        self.added = []

    def derive_formid(self, sig: str, edid: str) -> int:
        """A stand-in id per EditorID."""
        return 0x01000000 + len(self.added)

    def add_record(self, sig: str, data: bytes) -> None:
        """Keep what was written."""
        self.added.append(data)


def test_missing_globals_are_created_in_a_dependent(monkeypatch):
    """A master built before the attribute globals existed leaves them to the plugin."""
    monkeypatch.setattr(owned_records, 'WELL_KNOWN_PROPERTIES', {'TES4Fame': 1, 'TES4Infamy': 2,
                                                                 'TES4GoldFenced': 3,
                                                                 'TES4ControlsDisabled': 4})
    writer = _Writer()
    assert owned_records.create_missing_globals(writer) == 9
    assert all(edid in owned_records.WELL_KNOWN_PROPERTIES
               for edid in owned_records.PLAYER_ATTRIBUTE_GLOBALS)


class _Masters:
    """A master index holding only Strength's faction."""

    def find_by_edid(self, sig: bytes, edid: str) -> int:
        """Strength's faction is the master's."""
        return 0x00000F01 if (sig, edid) == (b'FACT', 'TES4AttributeStrength') else 0


def test_stat_factions_adopt_a_masters_and_rank_actors():
    """Eleven factions, a master's adopted; an NPC joins all at its values, capped at 127."""
    writer = _Writer()
    made = stat_factions.create_stat_factions(writer, _Masters(), wanted=True)
    assert len(made) == 11 and made['TES4AttributeStrength'] == 0x00000F01
    assert len(writer.added) == 10
    npc = {'DATA.Strength': '255', 'DATA.Luck': '40', 'DATA.Athletics': '35'}
    ranks = dict(stat_factions.stat_memberships(npc))
    assert ranks[0x00000F01] == 127 and ranks[made['TES4AttributeLuck']] == 40
    assert ranks[made['TES4SkillAthletics']] == 35
    assert len(stat_factions.stat_memberships(npc, creature=True)) == 8
    assert stat_factions.faction_rows('Mod.esp', ['Oblivion.esm'])[0] == (
        'faction.0=Oblivion.esm|00000F01')
    stat_factions.create_stat_factions(writer, None, wanted=False)
    assert stat_factions.stat_memberships(npc) == []


def test_birthsign_pictures_key_by_sign():
    """Morrowind's shortened file names and Oblivion's long ones key the same sign."""
    assert message_menus.birthsign_key('birthsigns\\tx_birth_apprent.dds') == 'apprentice'
    assert message_menus.birthsign_key('Menus\\BirthSign\\Birthsign_The Lady.dds') == 'lady'


def test_chargen_rows_follow_the_menu_order():
    """A class's rows are its later record's data; a sign lists its spells by name."""
    signs = [{'FormID': '00000A01', 'FULL': 'The Lady', 'ICON': 'birthsign_the lady.dds',
              'DESC': 'Charge', 'Spell[0]': '00000B01'}]
    classes = [{'FormID': '00000C01', 'FULL': 'Mage', 'DATA.Flags': '1',
                'DATA.Specialization': '1', 'DATA.PrimaryAttribute1': '1',
                'DATA.PrimaryAttribute2': '2'},
               {'FormID': '01000C02', 'FULL': 'Mage', 'DATA.Flags': '1',
                'DATA.Specialization': '1', 'DATA.PrimaryAttribute1': '2',
                'DATA.PrimaryAttribute2': '7'},
               {'FormID': '00000C03', 'FULL': 'Agent', 'DATA.Flags': '1'}]
    spells = [{'FormID': '00000B01', 'EditorID': 'LadyFavor', 'FULL': "Lady's Favor"}]
    plan = message_menus.build_chargen_menus(signs, classes, spells)
    assert [row['name'] for row in plan['class']['rows']] == ['Agent', 'Mage']
    assert plan['class']['rows'][1]['attributes'] == (2, 7)
    assert plan['class']['fid_to_index'] == {0xC01: 1, 0xC02: 1, 0xC03: 0}
    assert plan['birthsign']['rows'][0]['spells'] == ["Lady's Favor"]
    assert plan['birthsign']['actions'] == [['LadyFavor']]


def test_a_later_sign_of_the_same_name_wins():
    """Morroblivion's patch: Morrowind's Lady takes Oblivion's slot, not a second one."""
    signs = [{'FormID': '00000A01', 'FULL': 'The Lady', 'DESC': 'Oblivion'},
             {'FormID': '00000A02', 'FULL': 'The Lord', 'DESC': 'Oblivion'},
             {'FormID': '02000A03', 'FULL': 'The Lady', 'DESC': 'Morrowind'}]
    plan = message_menus.build_chargen_menus(signs, [], [])['birthsign']
    assert [(row['name'], row['desc']) for row in plan['rows']] == [
        ('The Lady', 'Morrowind'), ('The Lord', 'Oblivion')]
    assert plan['fid_to_index'] == {0xA01: 0, 0xA02: 1, 0xA03: 0}


def test_chargen_table_names_its_globals(monkeypatch):
    """A plugin's chargen.txt: its globals, then only its own names by menu index."""
    monkeypatch.setitem(owned_records.WELL_KNOWN_PROPERTIES, 'TES4ChargenRequest', 0x01000D01)
    monkeypatch.setitem(owned_records.WELL_KNOWN_PROPERTIES, 'TES4ChargenClassChoice', 0x00000D02)
    plan = {'class': {'rows': [{'name': 'Mage|x', 'spec': 1, 'attributes': (1, 2),
                                'desc': 'Line\nTwo|x'}]}}
    lines = tables.chargen_lines(plan, 'Mod.esp', ['Oblivion.esm'])
    assert 'form.request=Mod.esp|01000D01' in lines
    assert 'form.class=Oblivion.esm|00000D02' in lines
    assert 'class.0=Mage/x' in lines


def _sign_export(folder, edid: str) -> str:
    """A TES4 export of one sign `edid` that grants one power."""
    folder.mkdir()
    records = {'BSGN': ['FormID=00000A01', f'EditorID={edid}', 'FULL=Der Krieger', 'Spell[0]=00000B01'],
               'SPEL': ['FormID=00000B01', 'EditorID=Rage', 'FULL=Raserei', 'SPIT.Type=2']}
    (folder / '_HEADER.txt').write_text('', encoding='utf-8')
    for sig, fields in records.items():
        lines = ['---RECORD_BEGIN---', f'Signature={sig}', *fields, '---RECORD_END---', '']
        (folder / f'{sig}.txt').write_text('\n'.join(lines), encoding='utf-8')
    return str(folder)


def test_a_game_with_signs_of_its_own_carries_their_rows(tmp_path):
    """Signs of neither set (Nehrim's) are whole rows of the plugin's table, powers by name; the sets' are not."""
    own = chargen_source.own_sign_lines(_sign_export(tmp_path / 'Own.esm', 'BirthKrieger'), 'Own.esm')
    assert len(own) == 1
    assert own[0].startswith('own_sign.0=Own.esm@00000A01|Der Krieger||')
    assert '|Raserei|Own.esm@00000B01|' in own[0] and own[0].endswith('s~~Raserei')
    assert not chargen_source.own_sign_lines(_sign_export(tmp_path / 'Set.esm', 'BirthSignWarrior'), 'Set.esm')


def test_shared_rows_name_each_spell_by_its_owner():
    """The shared table's rows: a class whole, a TES4 sign's spell as Owner@FormID
    read off the sign's own masters, a TES3 sign's by its TES3 id."""
    spells = [{'FormID': '00000B01', 'EditorID': 'LadyFavor', 'FULL': "Lady's Favor"},
              {'FormID': '00000B02', 'EditorID': 'Grace', 'FULL': 'Grace'}]
    signs = [{'FormID': '01000A01', 'FULL': 'The Lady', 'ICON': 'birthsign_the lady.dds',
              'DESC': 'Charge', 'Spell[0]': '00000B01', 'Spell[1]': '01000B02',
              '_plugin': 'Mod.esp', '_masters': ['Master.esm']},
             {'FormID': '00000A02', 'FULL': 'The Lord', 'Spell[0]': '00000B01',
              'SpellId[0]': 'lords mail', '_plugin': 'Morrowind.esm', '_masters': []}]
    classes = [{'FormID': '00000C01', 'FULL': 'Mage', 'DATA.Flags': '1', 'DESC': 'Line|x',
                'DATA.Specialization': '1', 'DATA.PrimaryAttribute1': '1',
                'DATA.PrimaryAttribute2': '2'}]
    plan = message_menus.build_chargen_menus(signs, classes, spells)
    assert message_menus.class_line(0, plan['class']['rows'][0]) == 'class.0=Mage|1|1,2|Line/x'
    lady, lord = (message_menus.sign_line(i, row)
                  for i, row in enumerate(plan['birthsign']['rows']))
    assert lady == ("sign.0=The Lady|lady|Charge|Lady's Favor;Grace|"
                    'Master.esm@00000B01;Mod.esp@00000B02|')
    assert lord.endswith('|lords mail|')


def test_chargen_records_merge_the_masters(tmp_path):
    """A master's classes join the plugin's; its own copy of a record overrides."""
    master, plugin = tmp_path / 'Master.esm', tmp_path / 'Mod.esp'
    for folder, header, body in ((master, '', 'FormID=00000C01\nFULL=Old\nDATA.Flags=1\n'),
                                 (plugin, 'Master[0]=Master.esm\n',
                                  'FormID=00000C01\nFULL=New\nDATA.Flags=1\n')):
        folder.mkdir()
        (folder / '_HEADER.txt').write_text(header)
        (folder / 'CLAS.txt').write_text('---RECORD_BEGIN---\nSignature=CLAS\n' + body
                                         + '---RECORD_END---\n')
    records = chargen_plan.chargen_records(str(plugin))
    assert [rec['FULL'] for rec in records['CLAS']] == ['New']
    assert [rec['FULL'] for rec in records['own:CLAS']] == ['New']


def _export(root, name: str, files: dict) -> None:
    """One exported plugin folder holding `files` as {type: record body}."""
    folder = root / name
    folder.mkdir()
    (folder / '_HEADER.txt').write_text('')
    for sig, body in files.items():
        (folder / f'{sig}.txt').write_text(f'---RECORD_BEGIN---\nSignature={sig}\n{body}'
                                           '---RECORD_END---\n')


_FULL_CLASS = ('FormID=00000C01\nFULL=%s\nDATA.Flags=1\n'
               'DATA.PrimaryAttribute1=3\nDATA.PrimaryAttribute2=4\n')


def test_the_signs_are_oblivions_unless_morrowinds_are_picked(tmp_path):
    """Unset, and for any other game an older config names, the set is Oblivion's; both have 21 classes and 13 signs."""
    assert [chargen_source.chosen_set(v) for v in (None, 'Nehrim.esm', 'Morrowind.esm', 'morrowind')] \
        == ['oblivion', 'oblivion', 'morrowind', 'morrowind']
    for name in chargen_source.SETS:
        lines = chargen_source.shared_lines(tmp_path, name)[1]
        assert [sum(line.startswith(kind) for line in lines) for kind in ('class.', 'sign.')] == [21, 13]


def test_an_exported_game_supplies_its_own_words(tmp_path):
    """A set's own export is read when its table is complete; another game's never is."""
    _export(tmp_path, 'Other.esm', {'BSGN': 'FormID=00000A01\nFULL=Krieger\n', 'CLAS': _FULL_CLASS % 'Paladin'})
    assert len(chargen_source.shared_lines(tmp_path, 'Other.esm')[1]) == 34
    _export(tmp_path, 'Oblivion.esm', {'BSGN': 'FormID=00000A01\nFULL=Die Frau\n', 'CLAS': _FULL_CLASS % 'Schurke'})
    chargen_source.shared_plan.cache_clear()
    chargen_source.shared_lines.cache_clear()
    assert [line.split('|')[0] for line in chargen_source.shared_lines(tmp_path)[1]] == ['class.0=Schurke', 'sign.0=Die Frau']


def test_the_two_sets_signs_stand_side_by_side():
    """Every sign has its effects in both sets; the Lady's are Oblivion's 10 and Morrowind's 25 points."""
    signs = dict(chargen_source.sign_comparison())
    assert len(signs) == 13 and all(sets['oblivion'] and sets['morrowind'] for sets in signs.values())
    assert '10 pts' in signs['The Lady']['oblivion'] and '25 pts' in signs['The Lady']['morrowind']


def test_a_sign_reads_as_openmw_writes_it():
    """Abilities first with no duration or range; a power's effect has both; an
    attribute effect names the attribute; each effect carries its icon.

    See: docs/commentary/morrowind_runtime.md#chargen-menus
    """
    mgefs = {'FOAT': {'FULL': 'Fortify Attribute', 'DATA.Flags': str(0x100000),
                      'ICON': 'Magic\\fortify.dds'},
             'REHE': {'FULL': 'Restore Health', 'DATA.Flags': '0', 'ICON': ''}}
    ability = {'FULL': 'Lady', 'SPIT.Type': '4', 'EffectCount': '1', 'Effect[0].EFID': 'FOAT',
               'Effect[0].Magnitude': '10', 'Effect[0].ActorValue': '6', 'Effect[0].Type': 'Self'}
    power = {'FULL': 'Blood', 'SPIT.Type': '2', 'EffectCount': '1', 'Effect[0].EFID': 'REHE',
             'Effect[0].Magnitude': '6', 'Effect[0].Duration': '15', 'Effect[0].Type': 'Self'}
    spells = [birthsign_text.tes4_spell(s, mgefs) for s in (power, ability)]
    assert birthsign_text.sign_lines(spells, birthsign_text.WORDS) == [
        ('h', '', 'Abilities:'), ('s', '', 'Lady'),
        ('e', 'textures\\menus\\icons\\Magic\\fortify.dds', 'Fortify Personality 10 pts'),
        ('h', '', 'Powers'), ('s', '', 'Blood'),
        ('e', '', 'Restore Health 6 pts for 15 secs on Self')]


def test_a_morrowind_effect_takes_openmw_units():
    """A range, a percentage and Fortify Maximum Magicka's multiple of INT."""
    words = birthsign_text.WORDS
    base = {'name': 'X', 'duration': 0, 'area': 0, 'range': 0, 'applied_once': False,
            'no_duration': False}
    span = dict(base, low=1, high=10, display=birthsign_text.POINTS)
    assert birthsign_text.effect_text(span, words, True) == 'X 1 to 10 pts'
    weak = dict(base, low=100, high=100, display=birthsign_text.PERCENT)
    assert birthsign_text.effect_text(weak, words, True) == 'X 100%'
    times = dict(base, low=15, high=15, display=birthsign_text.TIMES_INT)
    assert birthsign_text.effect_text(times, words, True) == 'X 1.5x INT'
    assert birthsign_text.mw_effect_name(79, -1, 6, {}) == 'Fortify Personality'


def test_stat_rows_name_the_written_stats(monkeypatch):
    """A written misc stat is a row under its setting and default; the labels ride along."""
    monkeypatch.setitem(owned_records.WELL_KNOWN_PROPERTIES, 'TES4MiscStat22', 0x00000E16)
    by_type = {'SCPT': [{'SCTX': 'ModPCMiscStat 22 EPdiff\nset x to GetPCMiscStat 3'}],
               'GMST': [{'EditorID': 'sMiscDaysAsAVampire', 'DATA.Value': 'EP: '}]}
    assert misc_stats.misc_stat_calls(by_type) == ({3, 22}, {22})
    rows = misc_stats.stat_lines(by_type, 'Nehrim.esm', [])
    assert 'misc.22=sMiscDaysAsAVampire|Days As A Vampire|Nehrim.esm|00000E16' in rows
    assert 'label.sMiscDaysAsAVampire=EP' in rows
    assert not misc_stats.is_script_kept(14), 'Horses Owned is Skyrim\'s own stat'
    assert misc_stats.is_script_kept(19), 'Artifacts Found has no Skyrim stat'


def test_only_a_written_stat_is_listed_and_a_long_label_is_shortened(monkeypatch):
    """Closing a gate writes Gates Shut, as Oblivion.exe's own command did; a stat
    nothing writes (Picks Broken) is not listed; Nehrim's long label is short."""
    for index in (9, 13):
        monkeypatch.setitem(owned_records.WELL_KNOWN_PROPERTIES, f'TES4MiscStat{index:02d}',
                            0x01000E00 + index)
    by_type = {'SCPT': [{'SCTX': 'CloseCurrentOblivionGate 1\nset x to GetPCMiscStat 9'}],
               'GMST': [{'EditorID': 'sMiscDaysAsAVampire',
                         'DATA.Value': 'Overall amount of experience points'}]}
    rows = misc_stats.stat_lines(by_type, 'Oblivion.esm', ['Skyrim.esm'])
    assert [r for r in rows if r.startswith('misc.')] == [
        'misc.13=sMiscOblivionGatesShut|Oblivion Gates Shut|Oblivion.esm|01000E0D']
    assert 'label.sMiscDaysAsAVampire=Total XP' in rows


def test_the_page_rows_mirror_the_bank_and_its_interest(monkeypatch):
    """The bank variable's mirror and the interest's stage rule are page rows."""
    monkeypatch.setitem(owned_records.WELL_KNOWN_PROPERTIES,
                        'TES4PageStat_ErothinBankQuest_PlayerKontostand', 0x01000F01)
    monkeypatch.setattr(misc_stats, 'remap_formid', lambda fid: fid + 0x01000000)
    by_type = {'QUST': [{'FormID': '00000101', 'EditorID': 'MQ14'},
                        {'FormID': '00000102', 'EditorID': 'MQ19'}],
               'SCPT': [{'SCTX': 'Set ErothinBankQuest.PlayerKontostand to 5'}]}
    assert misc_stats.page_writes(by_type) == [misc_stats.PAGE_VARIABLES[0]]
    rows = misc_stats.stat_lines(by_type, 'Nehrim.esm', ['Skyrim.esm'])
    assert 'page.0=Bank balance|Nehrim.esm|01000F01' in rows
    assert ('page.1=Bank interest (percent)|Nehrim.esm@01000101,20,2;'
            'Nehrim.esm@01000102,70,1|3') in rows


def test_bounty_rows_list_the_owned_realms_main_first(monkeypatch):
    """Each realm the plugin owns is a bounty row under its name, main first."""
    monkeypatch.setattr(crime, '_OWN_REALMS', [(0x01000A01, 'Cyrodiil'), (0x01000A02, 'Isles|x')])
    assert crime.bounty_rows('Oblivion.esm', ['Skyrim.esm']) == [
        'bounty.0=Cyrodiil|Oblivion.esm|01000A01', 'bounty.1=Isles/x|Oblivion.esm|01000A02']


def _ctda(func: int, av: int, run_on_target: bool) -> bytes:
    """A TES4 CTDA: `func(av) >= 50`, on the subject or the target."""
    return struct.pack('<B3xfHH4xII', 0x60 | (2 if run_on_target else 0), 50.0, func, 0, av, 0)


def test_npc_attribute_condition_reads_its_stat_faction():
    """An NPC-subject GetActorValue Strength is GetFactionRank on its faction."""
    stat_factions.create_stat_factions(_Writer(), None, wanted=True)
    faction = stat_factions.stat_faction(0)
    out = conditions.convert_ctda(_ctda(14, 0, False), offset=0)
    func, param1 = struct.unpack_from('<H2xI', out, 8)
    assert (func, param1) == (conditions.FUNC_GET_FACTION_RANK, faction)
    stat_factions.create_stat_factions(_Writer(), None, wanted=False)


def _fallout_ctda(func: int, av: int, run_on: int) -> bytes:
    """A FO3/FNV CTDA: `func(av) >= 50`, run on the subject (0) or the target (1)."""
    return struct.pack('<B3xfHHIIII', 0x60, 50.0, func, 0, av, 0, run_on, 0)


def test_fallout_special_ranks_its_attributes():
    """A FO3/FNV actor joins the attribute factions at its SPECIAL × 10; Charisma is Personality, Perception cut.

    See: docs/plans/character_sheet.md#special
    """
    made = stat_factions.create_stat_factions(_Writer(), None, wanted=False, fallout=True)
    assert 'TES4AttributeWillpower' in made and 'TES4SkillAthletics' not in made
    npc = {'DATA.Strength': '6', 'DATA.Perception': '9', 'DATA.Charisma': '3', 'DATA.Agility': '7'}
    ranks = dict(stat_factions.stat_memberships(npc, creature=True))
    assert ranks[made['TES4AttributeStrength']] == 60 and ranks[made['TES4AttributePersonality']] == 30
    assert ranks[made['TES4AttributeAgility']] == 70 and made['TES4AttributeWillpower'] not in ranks
    stat_factions.create_stat_factions(_Writer(), None, wanted=False)


def test_fallout_special_condition_reads_the_attribute(monkeypatch):
    """GetActorValue Charisma >= 50 tests Personality against 500: the player's global, an NPC's rank."""
    made = stat_factions.create_stat_factions(_Writer(), None, wanted=False, fallout=True)
    monkeypatch.setitem(owned_records.WELL_KNOWN_PROPERTIES, 'TES4PlayerPersonality', 0x0A01)
    for run_on, func, form in ((1, conditions.FUNC_GET_GLOBAL_VALUE, 0x0A01),
                               (0, conditions.FUNC_GET_FACTION_RANK, made['TES4AttributePersonality'])):
        out = conditions.convert_ctda(_fallout_ctda(14, 8, run_on), offset=0)
        comp, func_out, param1 = struct.unpack_from('<4xfH2xI', out)
        assert (comp, func_out, param1) == (500.0, func, form)
    stat_factions.create_stat_factions(_Writer(), None, wanted=False)


def test_fallout_special_against_a_constant_global_inlines_it_times_ten():
    """FO3's speech checks compare against Constant globals (SpeechSpecialHigh 7): at a real build's
    load-order offset the condition tests 70; against a global scripts may change it drops."""
    made = stat_factions.create_stat_factions(_Writer(), None, wanted=False, fallout=True)
    set_formid_index_offset(1)
    special_falloutnv.index_constant_globals({'GLOB': [
        {'FormID': '0004F4CD', 'RecordFlags': '64', 'FLTV.Value': '7.0'},
        {'FormID': '0004F4CE', 'RecordFlags': '0', 'FLTV.Value': '7.0'}]}, None)
    try:
        for fid, expected in ((0x4F4CD, 70.0), (0x4F4CE, None)):
            raw = struct.pack('<B3xIHHIIII', 0x64, fid, 14, 0, 8, 0, 0, 0)
            out = conditions.convert_ctda(raw, offset=1)
            if expected is None:
                assert out is None
                continue
            flags, comp, param1 = out[0], struct.unpack_from('<f', out, 4)[0], struct.unpack_from('<I', out, 12)[0]
            assert (flags & 0x04, comp, param1) == (0, expected, made['TES4AttributePersonality'])
    finally:
        set_formid_index_offset(0)
        special_falloutnv.index_constant_globals({}, None)
        stat_factions.create_stat_factions(_Writer(), None, wanted=False)


def test_fallout_source_gets_the_request_global_without_menus():
    """A FO3/FNV plugin has no class or birthsign menu, but its attribute screen asks through the request global."""
    made = owned_records.create_chargen_menu_records(_Writer(), {}, request=True)
    assert list(made) == [owned_records.CHARGEN_REQUEST_GLOBAL]
    assert owned_records.create_chargen_menu_records(_Writer(), {}) == {}


def test_fallout_skill_rows_carry_fallouts_governing_attributes():
    """Fallout's governing SPECIAL (the exe's table) under the Skyrim skills its skills fold into."""
    rows = dict(row.split('=') for row in special_falloutnv.skill_rows())
    assert rows['5'] == '0|-1|0,0' and rows['23'] == '3|-1|0,0' and rows['25'] == '6|-1|0,0'
    assert rows['18'] == '3|-1|0,0', 'Lockpick: Perception, cut to Agility'
    assert special_falloutnv.custom_governing_rows() == [
        'govern.energyweapons=3', 'govern.explosives=3', 'govern.guns=3', 'govern.medicine=1', 'govern.science=1']


def test_fallout_custom_skills_rank_every_npc():
    """A FO3/FNV source makes a faction per custom skill; Guns is the higher of Guns and Big Guns.

    See: docs/commentary/tes_runtime_custom_skills.md#design
    """
    made = stat_factions.create_stat_factions(_Writer(), None, wanted=False, fallout=True)
    assert sorted(edid for edid in made if edid.startswith('TES4Skill')) == [
        'TES4SkillEnergyWeapons', 'TES4SkillExplosives', 'TES4SkillGuns', 'TES4SkillMedicine', 'TES4SkillScience']
    npc = {'DNAM.Skill.Science': '40', 'DNAM.Skill.Explosives': '12', 'DNAM.Skill.Guns': '30',
           'DNAM.Skill.EnergyWeapons': '55', 'DNAM.Skill.BigGuns': '200'}
    ranks = dict(stat_factions.stat_memberships(npc))
    assert ranks[made['TES4SkillScience']] == 40 and ranks[made['TES4SkillExplosives']] == 12
    assert ranks[made['TES4SkillGuns']] == 127 and ranks[made['TES4SkillEnergyWeapons']] == 55
    rows = stat_factions.faction_rows('FalloutNV.esm', [])
    assert any(row.startswith('skill.science=FalloutNV.esm|') for row in rows)
    assert stat_factions.fallout_skill_faction(34) == made['TES4SkillEnergyWeapons']
    stat_factions.create_stat_factions(_Writer(), None, wanted=False)


def test_fallout_weapons_and_skill_text_rows():
    """A gun-skill weapon trains Guns, an exploding one carries its master-owned blast's damage;
    an AVIF names its skill, except merged Guns (description only)."""
    weapons = [{'FormID': '00000A01', 'DNAM.Skill': '41'}, {'FormID': '00000A02', 'DNAM.Skill': '38'},
               {'FormID': '00000A03', 'DNAM.Skill': '35', 'DNAM.Projectile': '00000B01'},
               {'FormID': '00000A04', 'DNAM.Skill': '35', 'DNAM.Projectile': '00000B02'}]
    master = {'1': {'Signature': 'PROJ', 'FormID': '00000B01', 'DATA.Explosion': '00000C01'},
              '2': {'Signature': 'EXPL', 'FormID': '00000C01', 'DATA.Damage': '125.0'}}
    projectile_falloutnv.index_gun_projectiles({'PROJ': [{'FormID': '00000B02', 'DATA.Explosion': '00000000'}]},
                                               master)
    assert tables.weapon_skill_rows(weapons, 'FalloutNV.esm', []) == [
        'weapon.guns=FalloutNV.esm|00000A01', 'weapon.explosives=FalloutNV.esm|00000A03|125',
        'weapon.explosives=FalloutNV.esm|00000A04']
    projectile_falloutnv.index_gun_projectiles({})
    avif = [{'FormID': '000004B8', 'FULL': 'Science', 'DESC': 'Hacking | more'},
            {'FormID': '000004B9', 'FULL': 'Small Guns', 'DESC': 'Pistols'}]
    assert tables.skill_text_rows(avif) == ['name.science=Science', 'desc.science=Hacking / more',
                                            'desc.guns=Pistols']


def test_fallout_custom_skill_condition_reads_its_faction():
    """FO3/FNV GetActorValue Science is GetFactionRank on its faction, on the target (the player) too."""
    stat_factions.create_stat_factions(_Writer(), None, wanted=False, fallout=True)
    faction = stat_factions.fallout_skill_faction(40)
    for run_on in (0, 1):
        out = conditions.convert_ctda(_fallout_ctda(14, 40, run_on), offset=0)
        func, param1 = struct.unpack_from('<H2xI', out, 8)
        assert (func, param1) == (conditions.FUNC_GET_FACTION_RANK, faction)
    stat_factions.create_stat_factions(_Writer(), None, wanted=False)


def test_fallout_skill_books(monkeypatch):
    """A FO3/FNV book teaches its Skyrim skill, or is a runtime row for a custom skill (Science index 8)."""
    monkeypatch.setattr(world_falloutnv, '_IS_FALLOUT_SOURCE', [True])
    science = {'FormID': '00000B01', 'DATA.Teaches': '8'}
    repair = {'FormID': '00000B02', 'DATA.Teaches': '7'}
    assert custom_skill_items.book_custom_skill(science) == 'Science'
    assert equipment._book_teaches(science) == -1
    assert equipment._book_teaches(repair) == 10
    assert custom_skill_items.custom_skill_item_rows([science, repair], 'Fallout3.esm', []) == [
        'book.science=Fallout3.esm|00000B01']


def test_morrowind_unarmored_book():
    """A Morrowind book of Unarmored (TES3 skill 17) teaches through the runtime, not Light Armor."""
    book = {'FormID': '00000C01', 'DATA.Teaches': '15', 'DATA.Skill': '17'}
    assert custom_skill_items.book_custom_skill(book) == 'Unarmored'
    assert equipment._book_teaches(book) == -1
    assert equipment._book_teaches({'DATA.Teaches': '15', 'DATA.Skill': '21'}) == 12


def test_fallout_skill_effect_rows(monkeypatch):
    """A Fallout effect on Science is a fortify row, a Detrimental one a damage row; other values none."""
    monkeypatch.setattr(world_falloutnv, '_IS_FALLOUT_SOURCE', [True])
    sources = {0x100: {'DATA.Flags': '18'}, 0x200: {'DATA.Flags': '117'}}
    monkeypatch.setattr(custom_skill_items, 'source_record', sources.get)
    custom_skill_items.reset_skill_effects()
    custom_skill_items.note_skill_effect(0x101, 0x100, 40)
    custom_skill_items.note_skill_effect(0x201, 0x200, 41)
    custom_skill_items.note_skill_effect(0x301, 0x100, 42)
    assert custom_skill_items.custom_skill_item_rows([], 'FalloutNV.esm', []) == [
        'fortify.science=FalloutNV.esm|00000101', 'damage.guns=FalloutNV.esm|00000201']
    custom_skill_items.reset_skill_effects()


def test_fallout_effect_keeps_its_conditions(monkeypatch):
    """Each FO3/FNV effect is followed by its own CTDAs, so a magazine applies one of its four gated variants."""
    monkeypatch.setattr(equipment, 'slot_mgef', lambda rec, i, code, *args: 0x1031D71)
    gated = '200000000000803FC10100009EF01000000000000000000000000000'
    rec = {'EffectCount': '2', 'Effect[0].EFID': 'IncreaseSkillScience', 'Effect[0].Magnitude': '10',
           'Effect[0].ConditionCount': '1', 'Effect[0].Condition[0].Raw': gated,
           'Effect[1].EFID': 'IncreaseSkillScience', 'Effect[1].Magnitude': '20'}
    subs = equipment._pack_effects(rec)
    assert subs.count(b'EFID') == 2 and subs.count(b'CTDA') == 1
    assert subs.index(b'CTDA') < subs.rindex(b'EFID')


def test_fallout_limb_condition_reads_skyrims_own():
    """A limb condition gate keeps its test: dropped, the concussion's Perception penalty never ended."""
    crippled = bytes.fromhex('A0000000000000000E00000019000000000000000000000000000000')
    out = conditions.convert_ctda(crippled, 0)
    assert out[0] == 0xA0 and struct.unpack_from('<fHHI', out, 4) == (0.0, 14, 0, 46)
    brain = crippled[:12] + struct.pack('<I', 31) + crippled[16:]
    assert struct.unpack_from('<I', conditions.convert_ctda(brain, 0), 12) == (52,)


#: A FO3 export's karma pieces: the KarmaEvil global, a notice GMST and the Karma AVIF.
_KARMA_EXPORT = {'GLOB': [{'FormID': '00041E80', 'EditorID': 'KarmaEvil', 'FLTV.Value': '-250.0'}],
                 'GMST': [{'EditorID': 'sKarmaMinorGained', 'DATA.Value': "You've gained Karma!"}],
                 'AVIF': [{'FormID': '00000457', 'EditorID': 'AVKarma', 'FULL': 'Karma'}]}


def test_fallout_karma_records_ranks_and_rows():
    """A FO3/FNV source makes the karma global and faction; an actor's karma is a 0..100 rank.

    See: docs/commentary/tes_runtime_karma.md#design
    """
    made = karma_falloutnv.create_karma_records(_Writer(), None, _KARMA_EXPORT, None, fallout=True)
    assert sorted(made) == ['TES4Karma', 'TES4KarmaRank']
    ranks = dict(stat_factions.stat_memberships({'ACBS.Karma': '-500.0'}, creature=True))
    assert ranks[made['TES4KarmaRank']] == 25
    assert karma_falloutnv.karma_rank(900.0) == 95 and karma_falloutnv.karma_rank(0.0) == 50
    rows = karma_falloutnv.karma_rows(_KARMA_EXPORT, None, 'Fallout3.esm', [], message_menus.table_field)
    assert f"karma.global=Fallout3.esm|{made['TES4Karma']:08X}" in rows
    assert 'karma.ikarmamin=-1000' in rows and 'karma.ikarmachangethreshold=250' in rows
    assert "karma.skarmaminorgained=You've gained Karma!" in rows and 'karma.name=Karma' in rows
    assert karma_falloutnv.create_karma_records(_Writer(), None, {}, None, fallout=False) == {}
    assert karma_falloutnv.karma_rows({}, None, 'Oblivion.esm', [], message_menus.table_field) == []


def _karma_ctda(value: float, run_on: int, reference: int = 0, on_global: bool = False) -> bytes:
    """A FO3/FNV CTDA `GetActorValue Karma >= value`; `on_global` makes `value` a GLOB FormID."""
    comp = struct.pack('<I', int(value)) if on_global else struct.pack('<f', value)
    return (struct.pack('<B3x', 0x64 if on_global else 0x60) + comp
            + struct.pack('<HHIIII', 14, 0, 23, 0, run_on, reference))


def test_fallout_karma_conditions_read_the_global_or_the_rank():
    """The player's karma (target, or PlayerRef by reference) reads TES4Karma with its comparand;
    the speaker's reads TES4KarmaRank against the comparand on the rank's scale, a global's too.

    See: docs/commentary/tes_runtime_karma.md#conditions
    """
    made = karma_falloutnv.create_karma_records(_Writer(), None, _KARMA_EXPORT, None, fallout=True)
    for raw in (_karma_ctda(250.0, 1), _karma_ctda(250.0, 2, 0x14)):
        out = conditions.convert_ctda(raw, offset=0)
        func, param1, run_on = struct.unpack_from('<H2xI4xI', out, 8)
        assert (func, param1, run_on) == (conditions.FUNC_GET_GLOBAL_VALUE, made['TES4Karma'], 0)
        assert struct.unpack_from('<f', out, 4)[0] == 250.0
    for raw, rank in ((_karma_ctda(250.0, 0), 62.5), (_karma_ctda(0x41E80, 0, on_global=True), 37.5)):
        out = conditions.convert_ctda(raw, offset=0)
        assert struct.unpack_from('<H2xI', out, 8) == (conditions.FUNC_GET_FACTION_RANK, made['TES4KarmaRank'])
        assert struct.unpack_from('<f', out, 4)[0] == rank and not out[0] & conditions.CTDA_USE_GLOBAL
    karma_falloutnv.create_karma_records(_Writer(), None, {}, None, fallout=False)


def test_talked_rows_name_only_the_plugins_own_faction(monkeypatch):
    """`talkedtopc` names the faction a plugin holds; a plugin adopting its master's writes none."""
    monkeypatch.setitem(owned_records.WELL_KNOWN_PROPERTIES, 'TES4TalkedToPC', 0x00000C01)
    assert tables.talked_rows('Oblivion.esm', []) == ['talkedtopc=Oblivion.esm|00000C01']
    assert tables.talked_rows('Knights.esp', ['Oblivion.esm']) == []
