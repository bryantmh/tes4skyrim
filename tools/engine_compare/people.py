"""Who can speak in each game, and where: people, factions, races, voices, places and lines, read from both sides.

See: docs/plans/converter_confidence.md#situations
"""
import re
import struct
from collections import defaultdict, namedtuple
from functools import cached_property
from pathlib import Path

from asset_convert.sources import source_files
from tes5_import.base.tes5_reader import walk
from tes5_import.base.text_reader import parse_export_file
from tes5_import.dialogue.ambient.lines import always_runs, stopped_quests
from tools.engine_compare.conditions import converted_tests, source_tests
from tools.engine_compare.games import game_of

Person = namedtuple('Person', 'fid race job female factions voice cells')
Cell = namedtuple('Cell', 'fid edid interior keywords')
Line = namedtuple('Line', 'fid topic quest tests inherited once')

#: The quest-dialogue topics by EditorID: whether the speaker is in a conversation with the player.
CHANNELS = {'GREETING': 1, 'HELLO': 0}

#: A script line that makes someone speak: the speaker's name, the command, its arguments.
_SPEECH = re.compile(r'(?:(\w+)\s*\.\s*)?\b(say|sayto|startconversation)\b[ ,]+([^;\n]*)', re.I)

#: The kinds of base object that carry a script.
SCRIPTED = ('NPC_', 'CREA', 'ACTI', 'CONT', 'DOOR', 'MISC', 'WEAP', 'ARMO', 'CLOT', 'BOOK', 'LIGH', 'FURN', 'KEYM', 'FLOR',
             'TACT', 'TERM')

#: The topic types said in a conversation or by a script; the engine fires the others on whoever the event is about.
_SPOKEN = {'0', '1'}

#: The type of a Fallout note that plays a topic.
_RECORDING = '3'

#: Fallout's radio topics, which the radio plays rather than anyone saying them.
RADIO = '7'

#: Fallout's template flags for traits or factions taken from another record: such a person is not tried.
_BORROWED = 1 | 4

#: GetScriptVariable in both source games.
_GET_SCRIPT_VARIABLE = 53

#: Oblivion's TIF_SAYONCE.
_SAY_ONCE = 4

#: The record types the converted side is read for.
_CONVERTED = frozenset({b'NPC_', b'CELL', b'LCTN', b'INFO', b'DIAL', b'QUST', b'GLOB', b'FACT', b'KYWD', b'VTYP', b'TACT',
                        b'FLST'})


def number(record: dict, key: str) -> int:
    """A FormID field of an export record, or 0."""
    return int(record.get(key) or '0', 16)


def listed(record: dict, name: str, tail: str = '') -> list:
    """The values of a numbered field, in order."""
    out = []
    while (value := record.get(f'{name}[{len(out)}]{tail}')) is not None:
        out.append(value)
    return out


class Source:
    """The original plugin, read from its export."""

    def __init__(self, folder: Path):
        """Read the plugin exported to `folder`."""
        self.folder, self.game = folder, game_of(folder)
        self.names = {}
        for kind in self.game.named:
            self.records(kind)
        self.quests = {number(r, 'FormID'): r for r in self.records('QUST')}
        self.topics = {number(r, 'FormID'): r for r in self.records('DIAL')}
        self.lines = {}
        for r in self.records('INFO'):
            quest = number(r, 'QSTI.Quest')
            gate = source_tests(self.quests.get(quest, {}), self.game)
            if gate and not self.game.joined:
                gate[-1] = gate[-1]._replace(flags=gate[-1].flags & ~1)
            self.lines[number(r, 'FormID')] = Line(number(r, 'FormID'), number(r, 'ParentDIAL'), quest,
                                                   gate + source_tests(r, self.game), len(gate),
                                                   int(r.get('DATA.Flags', '0')) & _SAY_ONCE)

    def records(self, kind: str) -> list:
        """Every record of one type; their EditorIDs are remembered."""
        rows = parse_export_file(str(self.folder / f'{kind}.txt'))
        self.names.update((r['EditorID'].lower(), number(r, 'FormID')) for r in rows if r.get('EditorID'))
        return rows

    @cached_property
    def always_running(self) -> set:
        """The quests that start with the game and that no script stops."""
        stopped = stopped_quests({kind: self.records(kind) for kind in ('SCPT', 'QUST', 'INFO')})
        return {fid for fid, quest in self.quests.items() if always_runs(quest, stopped)}

    @cached_property
    def cells(self) -> dict:
        """{FormID: Cell} of the named cells."""
        return {number(r, 'FormID'): Cell(number(r, 'FormID'), r['EditorID'].lower(), int(r.get('DATA.Flags', '0')) & 1, ())
                for r in self.records('CELL') if r.get('EditorID')}

    @cached_property
    def placed(self) -> dict:
        """{reference FormID: (base FormID, cell FormID)} of the placed people and creatures."""
        return {number(r, 'FormID'): (number(r, 'NAME'), number(r, 'ParentCELL'))
                for kind in ('ACHR', 'ACRE') for r in self.records(kind)}

    @cached_property
    def lists(self) -> dict:
        """{FormID: its members} of Fallout's form lists."""
        return {number(r, 'FormID'): {int(v, 16) for k, v in r.items() if k.startswith('LNAM')} for r in self.records('FLST')}

    @cached_property
    def playable(self) -> set:
        """The playable races."""
        return {number(r, 'FormID') for r in self.records('RACE') if int(r.get('DATA.Flags', '0')) & 1}

    @cached_property
    def people(self) -> dict:
        """{FormID: Person} of everyone placed in the world."""
        cells = defaultdict(list)
        for base, cell in self.placed.values():
            cells[base].append(cell)
        out = {}
        for r in self.records('NPC_') + self.records('CREA'):
            fid = number(r, 'FormID')
            if fid in cells and not int(r.get('ACBS.TemplateFlags', '0')) & _BORROWED:
                ranks = listed(r, 'Faction', '.Rank')
                factions = {int(f, 16): int(rank) for f, rank in zip(listed(r, 'Faction', '.FormID'), ranks)}
                out[fid] = Person(fid, number(r, 'RNAM.Race'), number(r, 'CNAM.Class'),
                                  int(r.get('ACBS.Flags', '0')) & 1, factions, number(r, 'VTCK.Voice'), sorted(cells[fid]))
        out |= {number(r, 'FormID'): Person(number(r, 'FormID'), 0, 0, 0, {}, number(r, 'VNAM'), ())
                for r in self.records('TACT')}
        return out

    def bases_of(self, refs: set) -> dict:
        """{reference FormID: base FormID} of the named references, found without parsing every placed object."""
        path = self.folder / 'REFR.txt'
        wanted = '|'.join(f'{ref:08X}' for ref in sorted(refs))
        if not wanted or not path.exists():
            return {}
        found = re.finditer(rf'^FormID=({wanted})$(?:.*?)^NAME=(\w+)'.encode(), path.read_bytes().replace(bytes([13]), b''),
                            re.M | re.S)
        return {int(m[1], 16): int(m[2], 16) for m in found}

    @cached_property
    def creatures(self) -> frozenset:
        """The creatures among the people."""
        return frozenset(number(r, 'FormID') for r in self.records('CREA'))

    @cached_property
    def objects(self) -> frozenset:
        """Fallout's talking activators, which only say what names them."""
        return frozenset(number(r, 'FormID') for r in self.records('TACT'))

    @cached_property
    def recorded(self) -> dict:
        """{line FormID: the voices, as (race folder, m or f), it was recorded in}."""
        folder = f'sound/voice/{self.folder.name.lower()}'
        out = defaultdict(set)
        for path in source_files.own_files(str(self.folder), (folder,))[folder]:
            parts = path.replace(chr(92), '/').split('/')
            line = re.search(r'_([0-9a-f]{8})_[0-9]+[.](?:mp3|ogg|wav)$', parts[-1])
            if line:
                out[int(line[1], 16) & 0xFFFFFF].add(tuple(parts[:-1]))
        return out

    def voice_of(self, person) -> tuple:
        """The voice folder the game plays for a person: Fallout's voice type, Oblivion's race and sex."""
        if person.voice:
            return (self.voice_types.get(person.voice, ''),)
        return self.voices.get((person.race, person.female), ())

    @cached_property
    def voice_types(self) -> dict:
        """{FormID: voice folder} of Fallout's voice types."""
        return {number(r, 'FormID'): r.get('EditorID', '').lower() for r in self.records('VTYP')}

    @cached_property
    def voices(self) -> dict:
        """{(race FormID, female): the voice folder Oblivion plays}."""
        races = {number(r, 'FormID'): r for r in self.records('RACE')}
        out = {}
        for fid, r in races.items():
            for female, field in enumerate(('VNAM.MaleVoice', 'VNAM.FemaleVoice')):
                own = races.get(number(r, field) or fid, r)
                out[fid, female] = own.get('FULL', '').lower(), 'mf'[female]
        return out

    @cached_property
    def sounding(self) -> dict:
        """{voice folder: the people Oblivion plays it for}."""
        out = defaultdict(set)
        for fid, person in self.people.items():
            out[self.voice_of(person)].add(fid)
        return out

    @cached_property
    def spoken_by(self) -> dict:
        """{topic FormID: {(the person scripts make say it or None if unnamed, whether through a stand-in object)}}."""
        out = defaultdict(set)
        owners = {(number(r, 'SCRI'), number(r, 'FormID')) for kind in ('NPC_', 'CREA') for r in self.records(kind)}
        bodies = [(r.get('SCTX', ''), number(r, 'FormID')) for r in self.records('SCPT')]
        bodies += [(value, 0) for rows in (self.quests.values(), self.records('INFO')) for r in rows
                   for key, value in r.items() if key.endswith('ResultScript')]
        for body, script in bodies:
            text = body.replace('\r', '\n').replace('\n', '\n').replace('\t', ' ')
            for who, command, rest in _SPEECH.findall(text):
                words = re.findall(r'\w+', rest)[command.lower() != 'say':]
                topic = self.names.get(words[0].lower()) if words else None
                if topic in self.topics and self.topics[topic].get('DATA.Type') in _SPOKEN:
                    stand_in = words[2] if command.lower() == 'say' and len(words) > 2 else ''
                    person = self.names.get(stand_in.lower(), self.placed.get(self.names.get(who.lower()), (None,))[0])
                    out[topic].add((person if person in self.people else None, bool(stand_in) and (script, person) not in owners))
        for note in self.records('NOTE'):
            if note.get('DATA.Type') == _RECORDING and number(note, 'TNAM') in self.topics:
                out[number(note, 'TNAM')].add((number(note, 'SNAM') or None, True))
        return out

    @cached_property
    def variables(self) -> dict:
        """{(quest or placed reference FormID, variable index): the variable's name}, lowercased."""
        scripts = {number(r, 'FormID'): {int(i): name.lower() for i, name in
                                         zip(listed(r, 'Variable', '.Index'), listed(r, 'Variable', '.Name'))}
                   for r in self.records('SCPT')}
        bases = {number(r, 'FormID'): scripts.get(number(r, 'SCRI'), {})
                 for kind in SCRIPTED for r in self.records(kind)}
        owners = {fid: scripts.get(number(r, 'SCRI'), {}) for fid, r in self.quests.items()}
        owners |= {ref: bases.get(base, {}) for ref, (base, _cell) in self.placed.items()}
        asked = {t.p0 for line in self.lines.values() for t in line.tests
                 if t.func == _GET_SCRIPT_VARIABLE} - owners.keys()
        owners |= {ref: bases.get(base, {}) for ref, base in self.bases_of(asked).items()}
        return {(owner, index): name for owner, names in owners.items() for index, name in names.items()}

    @cached_property
    def led_from(self) -> dict:
        """{topic FormID: every test of the lines that offer or reveal it}."""
        out = defaultdict(list)
        for r in self.records('INFO'):
            for topic in listed(r, 'Choice') + listed(r, 'AddTopic'):
                out[int(topic, 16)] += self.lines[number(r, 'FormID')].tests
        return out


class Converted:
    """The converted plugin, read from its file; its own FormIDs are kept whole."""

    def __init__(self, path: Path, wanted: dict):
        """Read the plugin; of the INFOs only those `wanted` holds are kept."""
        self.edids, self.people, self.lines, self.owners = {}, {}, {}, {}
        self.topic_quest = {}
        self.voices, self._places, self._keywords, self._names, self._wanted = {}, {}, {}, {}, wanted
        readers = {b'INFO': self._line, b'NPC_': self._someone, b'CELL': self._cell, b'LCTN': self._place,
                   b'FLST': self._list, b'DIAL': self._topic, b'TACT': self._object}
        for r, stack in walk(path.read_bytes(), bodies=_CONVERTED):
            if r.sig in _CONVERTED:
                self.edids[r.form_id] = r.string(b'EDID')
                readers.get(r.sig, lambda *_: None)(r, stack)
        self.cells = {fid: Cell(fid, edid, inside, self._keywords.get(place, frozenset()))
                      for fid, (edid, inside, place) in self._places.items()}

    def _line(self, record, stack) -> None:
        """Keep a wanted INFO's conditions and its topic."""
        fid = record.form_id - (1 << 24)
        if fid in self._wanted:
            self.lines[fid] = converted_tests(record.body, self._names)
            self.owners[fid] = stack.groups[-1].label_fid

    def _topic(self, record, _stack) -> None:
        """Keep the quest that owns a topic."""
        self.topic_quest[record.form_id] = _form(record, b'QNAM')

    def _someone(self, record, _stack) -> None:
        """Keep an NPC_."""
        factions = {_u32(data): struct.unpack_from('<b', data, 4)[0] for sig, data in record.subs() if sig == b'SNAM'}
        self.people[record.form_id] = Person(record.form_id, _form(record, b'RNAM'), _form(record, b'CNAM'),
                                             _form(record, b'ACBS') & 1, factions, _form(record, b'VTCK'), ())

    def _object(self, record, _stack) -> None:
        """Keep a talking activator, a person with nothing but a voice."""
        self.people[record.form_id] = Person(record.form_id, 0, 0, 0, {}, _form(record, b'VNAM'), ())

    def _cell(self, record, _stack) -> None:
        """Keep a cell's name, whether it is indoors, and its Location."""
        inside = (record.sub(b'DATA') or bytes(1))[0] & 1
        self._places[record.form_id] = record.string(b'EDID').lower(), inside, _form(record, b'XLCN')

    def _place(self, record, _stack) -> None:
        """Keep a Location's keywords."""
        data = record.sub(b'KWDA') or b''
        self._keywords[record.form_id] = frozenset(struct.unpack(f'<{len(data) // 4}I', data))

    def _list(self, record, _stack) -> None:
        """Keep a FormList's members."""
        self.voices[record.form_id] = {_u32(data) for sig, data in record.subs() if sig == b'LNAM'}


def _u32(data) -> int:
    """The first number of a subrecord, or 0."""
    return struct.unpack_from('<I', data)[0] if data and len(data) >= 4 else 0


def _form(record, sig: bytes) -> int:
    """A FormID subrecord, or 0."""
    return _u32(record.sub(sig))
