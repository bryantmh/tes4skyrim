"""Crime on Stros M'Kai as every converted game has it: guards who arrest, one bounty, a sentence in the city jail.

Redguard's own law (guards attack a drawn weapon, and everyone once Cyrus is out of the catacombs) is dropped: its tests
are answered before the scripts and dialogue are read. What Redguard lacks is written in the TES4 vocabulary the import's
crime pass reads: a guard class, prison markers, an evidence chest and the arrest talk.
See: docs/commentary/tes4_export_redguard.md#law
"""

import math
import shutil
from dataclasses import replace

from .record_types.common import escape_value
from .record_types.morrowind_bark_conditions import RUN_ON_PLAYER, ctda
from .redguard_additions import line_value
from .redguard_dialogue import START_GAME_ENABLED, voice_folder
from .redguard_doors import xtel_lines
from .redguard_guard_voices import crime_lines
from .redguard_soup import Flag, FnValue, IfStmt, Num
from .redguard_world import PERSISTENT

#: The guards of the town, the palace gate and the jail: they arrest. Redguard's other soldiers hunt Cyrus.
TOWN_GUARDS = frozenset(('GUARD01', 'GUARD02', 'GUARDJL1', 'GUARDTN1', 'GUARD11A', 'GUARD11B', 'GUARDS11', 'GUARDJL2'))
#: Flags of the old law: Cyrus is out of the catacombs (guards attack him), and he is the gremlin (they do not).
ESCAPED, GREMLIN = 1, 3
#: What the old law's flag tests answer, by script: nobody is wanted; the jail's guard and Dram let a prisoner be.
SETTLED = {**dict.fromkeys(TOWN_GUARDS, {ESCAPED: 0}), 'GUARDJL2': {GREMLIN: 1}}
SETTLED_IN = {('JAILINT', 'DRAM'): {ESCAPED: 1}}
#: Oblivion's guard class (its attributes and skills) and AI: every town guard there has these.
CLASS_LINES = ['EditorID=RGGuardClass', 'FULL=Guard', 'DATA.PrimaryAttribute1=0', 'DATA.PrimaryAttribute2=5',
               'DATA.Specialization=0', *(f'DATA.MajorSkill[{i}]={skill}' for i, skill in
                                          enumerate((31, 13, 14, 15, 16, 28, 18))),
               'DATA.Flags=2', 'DATA.Services=0', 'DATA.Teaches=0', 'DATA.MaxTraining=0']
GUARD_AI = {'AIDT.Aggression': 5, 'AIDT.Confidence': 100, 'AIDT.Responsibility': 100}
#: The engine's prison marker, Skyrim's fur bedroll, and Oblivion's lock level on the player's cell.
PRISON_MARKER, BEDROLL, CELL_LOCK = '00000004', 'Skyrim:036ED3', 30
#: The jail, its cell door's model, and in the cell: the prisoner's spot (facing the door), the bedroll, the chest outside.
JAIL, DOOR_MODEL = 'JAILINT', 'jaildor1'
PRISONER_AT, BED_AT, CHEST_AT = (-205.0, -768.0, -446.0), (-305.0, -768.0, -448.0), (-64.0, -868.0, -446.0)
#: The door's own copy of its model (the jail's other doors stay scenery and never swing).
DOOR_MESH = 'redguard\\jailcelldoor.nif'
#: The door's EditorID, and the scripted "It's locked." trigger within REACH of it that goes.
CELL_DOOR, LOCKED_SCRIPT, REACH = 'RGJailCellDoorRef', 'TMRgJAILINT_JAILDOOR', 120.0
#: TES4 condition functions, the greater-than operator and the run-on-target flag.
GET_CRIME_GOLD, GET_IS_CLASS, CAN_PAY, GREATER, ON_TARGET = 116, 68, 127, 0x40, 0x02
GOODBYE, RANDOM = 1, 2
#: The quest of the guards' talk; at the top priority, or Oblivion's own Crime quest answers for them.
CRIME_QUEST, PRIORITY = 'RGCrime', 100
#: The guards' class, which only they have: Cyrodiil's guards never say these lines.
GUARD_CLASS = 'clas:guard'
#: The arrest choices: topic, prompt, the key of the guard's answer, result script.
CHOICES = (
    ('RGServeSentence', 'I submit. Take me to jail.', 'jail',
     f'{CELL_DOOR}.SetOpenState 0\r\n{CELL_DOOR}.Lock {CELL_LOCK}\r\nPlayer.GoToJail'),
    ('RGResistArrest', "I'll not be taken.", 'resist', 'StartCombat Player'),
    ('RGPayFine', "I'll pay the fine.", 'fine', 'Player.PayFine'))
#: The guard's challenge to one who can pay the fine (1) and one who cannot (0).
CHALLENGES = ((1.0, 'arrest_fine'), (0.0, 'arrest_no_fine'))
#: The combat topics a guard calls out on (their EditorIDs are Oblivion's), and their DATA.Type.
CALLS, COMBAT_TOPIC = ('Steal', 'Assault', 'Murder', 'Trespass', 'Attack'), 2


def drop_old_law(library, scenes) -> None:
    """Answer the old law's tests in the guards' programs, so no guard attacks by them."""
    held = library.function_id('IsHoldingWeapon')
    for scene in scenes:
        for actor, program in library.scripts(scene)[0].items():
            flags = SETTLED_IN.get((scene, actor.upper()), SETTLED.get(actor.upper()))
            if flags:
                program.body = settled(program.body, flags, held)


def settled(body: list, flags: dict, held: int) -> list:
    """`body` with each test of a flag in `flags` answered, and of function `held` (a drawn weapon) answered no."""
    def value(v):
        """A side of a comparison, answered when the old law asked it."""
        if isinstance(v, Flag) and v.index in flags:
            return Num(flags[v.index])
        return Num(0) if isinstance(v, FnValue) and v.function == held else v

    return [replace(st, conditions=[(value(lhs), cmp, value(rhs), conj) for lhs, cmp, rhs, conj in st.conditions],
                    body=settled(st.body, flags, held)) if isinstance(st, IfStmt) else st for st in body]


def guard_lines(run) -> list:
    """A town guard's class and AI keys, the class made once."""
    if GUARD_CLASS not in run.derived:
        run.out['CLAS'].append((run.form_id(GUARD_CLASS), CLASS_LINES))
    return [f'CNAM.Class={run.form_id(GUARD_CLASS)}', *(f'{k}={v}' for k, v in GUARD_AI.items())]


def export_crime(run, dialogue, voices: dict) -> None:
    """The jail's cell and markers, and the guards' talk of crime, said by `voices` ({line key: .wav bytes})."""
    cell = run.form_id(f'cell:{JAIL}')
    placed = {fid: lines for fid, lines in run.out['REFR'] if line_value(lines, 'ParentCELL') == cell}
    door = _cell_door(run, placed)
    gone = _locked_triggers(placed, door)
    run.out['REFR'] = [(fid, lines) for fid, lines in run.out['REFR'] if fid not in gone]
    _place(run, 'jail:bed', BEDROLL, cell, BED_AT, 0.0)
    _place(run, 'jail:evidence', _evidence_chest(run), cell, CHEST_AT, 0.0, f'RecordFlags={PERSISTENT}')
    _prison_markers(run, cell, placed)
    talk = Talk(run, dialogue, voices)
    _arrest_talk(talk)
    _calls(talk)


def _place(run, key: str, base: str, cell: str, at: tuple, facing: float, *more) -> str:
    """A reference to `base` standing at a Skyrim position; its FormID."""
    fid = run.form_id(key)
    run.out['REFR'].append((fid, [f'NAME={base}', f'ParentCELL={cell}', *(f'Pos{a}={v}' for a, v in zip('XYZ', at)),
                                  'RotX=0.0', 'RotY=0.0', f'RotZ={facing}', *more]))
    return fid


def _at(lines: list) -> tuple:
    """A reference's position."""
    return tuple(float(line_value(lines, f'Pos{axis}')) for axis in 'XYZ')


def _cell_door(run, placed: dict) -> list:
    """Make the cell's door, the DOOR_MODEL nearest the prisoner, a locked DOOR; its reference's lines."""
    models = {fid: line_value(lines, 'Model.MODL') for fid, lines in run.out['STAT']}
    doors = [lines for lines in placed.values() if models.get(line_value(lines, 'NAME'), '').endswith(f'{DOOR_MODEL}.nif')]
    door = min(doors, key=lambda lines: math.dist(_at(lines), PRISONER_AT))
    static, base = line_value(door, 'NAME'), run.form_id('door:jail cell')
    copy = _mesh_file(run, escape_value(DOOR_MESH))
    copy.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(_mesh_file(run, models[static]), copy)
    run.out['DOOR'].append((base, ['EditorID=RGJailCellDoor', 'FULL=Cell Door', f'Model.MODL={escape_value(DOOR_MESH)}',
                                   'FNAM.Flags=0']))
    door[door.index(f'NAME={static}')] = f'NAME={base}'
    door += [f'EditorID={CELL_DOOR}', f'RecordFlags={PERSISTENT}', f'XLOC.Level={CELL_LOCK}']
    return door


def _mesh_file(run, model: str):
    """The generated file of a Model.MODL value."""
    return run.meshes.joinpath(*model.split('\\\\'))


def _locked_triggers(placed: dict, door: list) -> set:
    """The scripted "It's locked." markers standing at the door."""
    return {fid for fid, lines in placed.items() if line_value(lines, 'Papyrus.Script') == LOCKED_SCRIPT
            and math.dist(_at(lines), _at(door)) < REACH}


def _evidence_chest(run) -> str:
    """The chest a prisoner's things go in, of Redguard's own lidded chest; the import knows it by its EditorID."""
    lidded = next(model for _, lines in run.out['CONT'] if 'lidded' in (model := line_value(lines, 'Model.MODL')))
    fid = run.form_id('cont:evidence')
    run.out['CONT'].append((fid, ['EditorID=StolenGoods', 'FULL=Evidence Chest', f'Model.MODL={lidded}', 'ItemCount=0',
                                  'DATA.Flags=0', 'DATA.Weight=0.0']))
    return fid


def _prison_markers(run, cell: str, placed: dict) -> None:
    """Two prison markers leading to each other: where the jail's own door lets out, and in the cell."""
    way_out = next(lines for lines in placed.values() if line_value(lines, 'XTEL.Door'))
    outside = tuple(float(line_value(way_out, f'XTEL.Pos{axis}')) for axis in 'XYZ')
    street = next(line_value(lines, 'ParentCELL') for fid, lines in run.out['REFR']
                  if fid == line_value(way_out, 'XTEL.Door'))
    facing, to_door = float(line_value(way_out, 'XTEL.RotZ')), math.pi / 2
    keys = run.form_id('jail:outside'), run.form_id('jail:inside')
    persistent = f'RecordFlags={PERSISTENT}'
    _place(run, 'jail:outside', PRISON_MARKER, street, outside, facing, persistent,
           *xtel_lines(keys[1], PRISONER_AT, 0, to_door))
    _place(run, 'jail:inside', PRISON_MARKER, cell, PRISONER_AT, to_door, persistent,
           *xtel_lines(keys[0], outside, 0, facing))


class Talk:
    """The guards' lines of crime, written as responses in a quest of their own."""

    def __init__(self, run, dialogue, voices: dict):
        """Every line's text by key, the quest, its test of a town guard, and the folder the guards' voice files go in."""
        self.run, self.quest, self.voices = run, run.form_id(f'qust:{CRIME_QUEST}'), voices
        run.out['QUST'].append((self.quest, [f'EditorID={CRIME_QUEST}', 'FULL=Redguard Crime',
                                             f'DATA.Flags={START_GAME_ENABLED}', f'DATA.Priority={PRIORITY}']))
        self.guard = (ctda(GET_IS_CLASS, int(run.form_id(GUARD_CLASS), 16)), '')
        self.lines = {line['key']: line for line in crime_lines()}
        race, female = next((voice for script, voice in dialogue.people.voices.items() if script in TOWN_GUARDS))
        self.folder = voice_folder(run, race, female)

    def topic(self, edid: str, name: str, kind: int = 0) -> str:
        """A new topic's FormID."""
        fid = self.run.form_id(f'dial:{edid}')
        self.run.out['DIAL'].append((fid, [f'EditorID={edid}', 'QuestCount=1', f'Quest[0]={self.quest}',
                                           f'FULL={escape_value(name)}', f'DATA.Type={kind}', 'DATA.Flags=0']))
        return fid

    def say(self, key: str, info: str, topic: tuple, flags: int, conditions: list, more=()) -> None:
        """The response `info` (its FormID key) in `topic` (EditorID, FormID) saying line `key`: with its voice, else as
        a subtitle. `more` ends its keys."""
        fid, voice = self.run.form_id(info), self.voices.get(key)
        lines = [f'ParentDIAL={topic[1]}', 'DATA.DialogType=0', 'DATA.NextSpeaker=0', f'DATA.Flags={flags}',
                 f'QSTI.Quest={self.quest}', 'ResponseCount=1', 'Response[0].EmotionType=1',
                 'Response[0].EmotionValue=50', 'Response[0].ResponseNumber=1',
                 f'Response[0].ResponseText={escape_value(self.lines[key]["text"])}', 'Response[0].ActorNotes=',
                 *([] if voice else ['Response[0].Silent=1']), f'ConditionCount={len(conditions)}']
        for i, (raw, run_on) in enumerate(conditions):
            lines += [f'Condition[{i}].Raw={raw}'] + ([f'Condition[{i}].RunOn={run_on}'] if run_on else [])
        self.run.out['INFO'].append((fid, [*lines, *more]))
        if voice:
            self.folder.mkdir(parents=True, exist_ok=True)
            (self.folder / f'{CRIME_QUEST}_{topic[0]}_{fid}_1.wav').write_bytes(voice)


def _arrest_talk(talk: Talk) -> None:
    """The guard's challenge while a bounty stands, first among greetings, and its choices; no fine without the gold."""
    wanted = (ctda(GET_CRIME_GOLD, 0, 0.0, GREATER, 0, ON_TARGET), RUN_ON_PLAYER)
    topics = {}
    for edid, prompt, key, script in CHOICES:
        topics[edid] = talk.topic(edid, prompt)
        talk.say(key, f'info:{edid}', (edid, topics[edid]), GOODBYE, [talk.guard],
                 ['ChoiceCount=0', f'ResultScript={escape_value(script)}'])
    greeting = ('GREETING', talk.run.form_id('dial:GREETING'))
    for able, key in CHALLENGES:
        pays = (ctda(CAN_PAY, 0, able, 0, 0, ON_TARGET), RUN_ON_PLAYER)
        choices = [fid for edid, fid in topics.items() if able or edid != 'RGPayFine']
        talk.say(key, f'info:arrest:{int(able)}', greeting, 0, [talk.guard, wanted, pays],
                 [f'ChoiceCount={len(choices)}', *(f'Choice[{i}]={fid}' for i, fid in enumerate(choices))])


def _calls(talk: Talk) -> None:
    """What a guard calls out at a crime and in a fight, any of each topic's lines."""
    topics = {edid: talk.topic(edid, edid, COMBAT_TOPIC) for edid in CALLS}
    for key, line in talk.lines.items():
        if line['topic'] in topics:
            talk.say(key, f'info:call:{key}', (line['topic'], topics[line['topic']]), RANDOM, [talk.guard])
