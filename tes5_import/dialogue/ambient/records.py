"""Pack the ambient conversations: quests, scenes, scene topics, shared lines, Story Manager.

Every line is written once, text and voice, into an IDAT topic of the start-game
quest `TES4ACShared`; a scene topic holds only Shared Info references to it
plus the line's own conditions, as vanilla's WISharedInfos does.  A quest is
started by the ADIA (Actor Dialogue) Story Manager event, its two aliases
filled from the event's actors, and ends with its scene.

See: docs/commentary/tes5_import_ambient_conversations.md#records
"""

import struct
from collections import Counter
from itertools import product

from ...base.conditions import build_ctda
from ...base.writer import (pack_formid_subrecord, pack_float_subrecord, pack_group,
                            pack_record, pack_string_subrecord, pack_subrecord,
                            pack_uint16_subrecord, pack_uint32_subrecord)
from ..converter import convert_DIAL, info_responses, voice_file_prefix
from .logic import RUN_ALIAS, RUN_EVENT, RUN_SUBJECT, pack_clauses
from .scene import voice_group

#: The quest that holds every shared line.
HOLDER_EDID = 'TES4ACShared'

#: The holder's QUST DNAM: Start Game Enabled | Starts Enabled, priority 40.
_HOLDER_DNAM = struct.pack('<HBBII', 0x0011, 40, 0, 0, 0)

#: A conversation quest's DNAM: no flags, priority 30 (the vanilla ADIA majority).
_QUEST_DNAM = struct.pack('<HBBII', 0, 30, 0, 0, 0)

#: Story Manager event: Actor Dialogue; its two actors R1 (initiator) and R2.
EVENT_ADIA = b'ADIA'
EVENT_ACTOR = (0x3152, 0x3252)

#: Alias flags: Allow Reserved, as vanilla ADIA aliases carry.
_ALIAS_FLAGS = 0x200

#: Skyrim's iAISocialDistanceToTriggerEvent: a conversation scene waits until its two actors are this close.
_TALK_REACH = 200.0

#: GetDistance to the alias in parameter 1, less than (vanilla WIDragonKilled's operator byte).
_GET_DISTANCE, _LESS_OF_ALIAS = 1, 0x82

#: Scene flags: Begin on Quest Start | Stop Quest on End | 0x4, the vanilla ADIA majority.
_SCENE_FLAGS = 0x07

#: Scene actor behaviour flags the verified build uses.
_ACTOR_FLAGS = 0x2A

#: Topic shapes: (category, subtype, SNAM) of a scene topic and of a shared-line topic.
_SCENE_TOPIC = (2, 14, b'SCEN')
_SHARED_TOPIC = (7, 84, b'IDAT')

#: TES4 INFO flags kept on a line: Random, Say Once, Info Refusal, Random End.
_KEPT_FLAGS = 0x36

#: Skyrim.esm: the ADIA event node, and the last vanilla child under it.
ADIA_EVENT_NODE = 0x00015FCE
VANILLA_LAST_CHILD = 0x001092DE

#: The rest of a Story Manager child quest before it may run again: a day, stored as hours times 24.
_RERUN = 24.0 * 24


def _place_info(other: int):
    """Run-on fields of a line's own condition: speaker is the subject."""
    def place(atom):
        """(run_on, reference, param3)."""
        if atom.role == 'other':
            return RUN_ALIAS, 0, other
        return RUN_SUBJECT, 0, -1
    return place


def _place_phase(speaker: int):
    """Run-on fields of a phase condition: each actor through its alias."""
    def place(atom):
        """(run_on, reference, param3)."""
        if atom.role == 'self':
            return RUN_ALIAS, 0, speaker
        if atom.role == 'other':
            return RUN_ALIAS, 0, 1 - speaker
        return RUN_SUBJECT, 0, -1
    return place


def place_event(speaker: int):
    """Run-on fields of a Story Manager condition: each actor from the event data."""
    def place(atom):
        """(run_on, reference, param3)."""
        if atom.role == 'self':
            return RUN_EVENT, 0, EVENT_ACTOR[speaker]
        if atom.role == 'other':
            return RUN_EVENT, 0, EVENT_ACTOR[1 - speaker]
        return RUN_SUBJECT, 0, -1
    return place


def _with_scene(clauses, scene: int) -> list:
    """Clauses with every IsSceneActionComplete pointed at `scene`."""
    out = []
    for clause in clauses:
        out.append(frozenset(
            a._replace(ctda=a.ctda[:12] + struct.pack('<I', scene) + a.ctda[16:], role='world')
            if a.role == 'scene' else a for a in clause))
    return out


class Packer:
    """Write one plugin's ambient conversation records into `writer`."""

    def __init__(self, writer, compiler, graph):
        """Bind the writer, the compiler (line conditions) and the line graph."""
        self.writer = writer
        self.compiler = compiler
        self.graph = graph
        self.holder = writer.derive_formid('AMBIENT_QUST', HOLDER_EDID)
        self._shared_topics = {}
        self._shared_lines = {}
        self._conditions = {}
        self.voice_copies = {}

    def shared_line(self, line) -> int:
        """The FormID of a line's shared copy, writing it on first use."""
        if line.fid in self._shared_lines:
            return self._shared_lines[line.fid]
        topic_edid = 'TES4ACH' + (self.graph.topic_edid.get(line.topic) or f'{line.topic:X}')
        topic = self._shared_topics.setdefault(line.topic, {
            'fid': self.writer.derive_formid('AMBIENT_HOLDER_DIAL', topic_edid),
            'edid': topic_edid, 'infos': []})
        fid = self.writer.derive_formid('AMBIENT_HOLDER_INFO', f'{line.fid:08X}')
        subs = pack_string_subrecord('EDID', f'{topic_edid}_{line.fid & 0xFFFFFF:08X}')
        subs += pack_subrecord('ENAM', struct.pack('<HH', 0, 0))
        subs += pack_subrecord('CNAM', b'\x00')
        subs += info_responses(line.rec)
        voices = self.compiler.w.voices.get(line.fid & 0xFFFFFF, frozenset())
        subs += pack_clauses([voice_group(voices)], _place_info(0))
        topic['infos'].append(pack_record('INFO', fid, 0, subs))
        self._shared_lines[line.fid] = fid
        self.voice_copies[line.fid & 0xFFFFFF] = (
            voice_file_prefix(HOLDER_EDID, topic_edid), fid & 0xFFFFFF)
        return fid

    def write_shared(self) -> int:
        """Write the holder quest and its shared-line topics; returns the quest FormID."""
        subs = (pack_string_subrecord('EDID', HOLDER_EDID)
                + pack_string_subrecord('FULL', 'TES4 Ambient Conversation Lines')
                + pack_subrecord('DNAM', _HOLDER_DNAM) + pack_subrecord('NEXT', b'')
                + pack_uint32_subrecord('ANAM', 0))
        self.writer.add_record('QUST', pack_record('QUST', self.holder, 0, subs))
        for _src, topic in sorted(self._shared_topics.items()):
            self._write_topic(topic['fid'], topic['edid'], '', self.holder,
                              _SHARED_TOPIC, topic['infos'])
        return self.holder

    def _write_topic(self, fid: int, edid: str, full: str, quest: int, shape: tuple,
                     infos: list) -> None:
        """One DIAL with its INFO children."""
        category, subtype, snam = shape
        dial = convert_DIAL({'EditorID': edid, 'FULL': full}, info_count=len(infos),
                            dlbr_fid=0, quest_fid=quest, category=category,
                            subtype=subtype, snam=snam, edid_override=edid,
                            formid_override=fid)
        self.writer.add_raw_group('DIAL', dial + pack_group(7, struct.pack('<I', fid),
                                                            b''.join(infos)))

    def conversation(self, conv, walk, phases: list, opening) -> int:
        """Write one conversation's quest, scene and scene topics; returns the quest FormID."""
        quest = self.writer.derive_formid('AMBIENT_QUST', conv.key)
        scene = self.writer.derive_formid('AMBIENT_SCEN', conv.key)
        lines = {ln.fid: ln for node in walk.nodes for o in node.options for p in o.parts for ln in p.lines}
        topics = self._scene_topics(conv, quest, phases, lines)
        self.writer.add_record('QUST', self._quest(conv, quest, opening.clauses))
        self.writer.add_record('SCEN', _scene(conv.edid, scene, quest, phases, topics))
        return quest

    def _scene_topics(self, conv, quest: int, phases: list, lines: dict) -> dict:
        """{phase topic key: DIAL FormID}: one topic per speaker, lines and conditions, whatever else the states hold.

        See: docs/commentary/tes5_import_ambient_conversations.md#one-topic-for-equal-conditions
        """
        out, made, idents = {}, {}, set()
        for phase in phases:
            speaker, state, fids = phase.topic
            state = dict(state)
            reads = speaker, tuple(self.compiler.w.translator.state_read(lines[f], state) for f in fids)
            if reads not in made:
                ident = f'{conv.key}|{speaker}|{",".join(f"{f:08X}" for f in fids)}'
                if ident in idents:
                    ident += f'|{reads[1]}'
                idents.add(ident)
                made[reads] = self.writer.derive_formid('AMBIENT_DIAL', ident)
                self._write_topic(made[reads], f'{conv.edid}_{len(out)}',
                                  self.graph.topic_edid.get(lines[fids[0]].topic, ''), quest, _SCENE_TOPIC,
                                  [self._reference(ident, lines[f], state, speaker) for f in fids])
            out[phase.topic] = made[reads]
        return out

    def _reference(self, ident: str, line, state: dict, speaker: int) -> bytes:
        """A Shared Info reference INFO carrying the line's conditions."""
        fid = self.writer.derive_formid('AMBIENT_INFO', f'{ident}|{line.fid:08X}')
        subs = pack_subrecord('ENAM', struct.pack('<HH', line.flags & _KEPT_FLAGS, 0))
        subs += pack_subrecord('CNAM', b'\x00')
        subs += pack_formid_subrecord('DNAM', self.shared_line(line))
        key = self.compiler.w.translator.state_read(line, state), speaker
        if key not in self._conditions:
            self._conditions[key] = pack_clauses(self.compiler.groups(line, state), _place_info(1 - speaker))
        return pack_record('INFO', fid, 0, subs + self._conditions[key])

    @staticmethod
    def _quest(conv, quest: int, event: list) -> bytes:
        """The QUST: ADIA-started, event conditions, two event-filled aliases."""
        subs = (pack_string_subrecord('EDID', conv.edid)
                + pack_string_subrecord('FULL', conv.name)
                + pack_subrecord('DNAM', _QUEST_DNAM) + pack_subrecord('ENAM', EVENT_ADIA)
                + pack_subrecord('NEXT', b''))
        for speaker, clause in event:
            subs += pack_clauses([clause], place_event(speaker))
        subs += pack_uint32_subrecord('ANAM', 2)
        for alias, name in enumerate(('Starter', 'Partner')):
            subs += (pack_uint32_subrecord('ALST', alias) + pack_string_subrecord('ALID', name)
                     + pack_uint32_subrecord('FNAM', _ALIAS_FLAGS)
                     + pack_subrecord('ALFE', EVENT_ADIA)
                     + pack_uint32_subrecord('ALFD', EVENT_ACTOR[alias])
                     + (_within_reach(0) if alias else b'')
                     + pack_uint32_subrecord('VTCK', 0) + pack_subrecord('ALED', b''))
        return pack_record('QUST', quest, 0, subs)


def _within_reach(alias: int) -> bytes:
    """An alias condition: its actor stands within a conversation's reach of `alias`.

    See: docs/commentary/tes5_import_ambient_conversations.md#a-pair-on-a-stair
    """
    return pack_subrecord('CTDA', build_ctda(_GET_DISTANCE, alias, comp_value=_TALK_REACH,
                                             operator=_LESS_OF_ALIAS))


def _scene(edid: str, fid: int, quest: int, phases: list, topics: dict) -> bytes:
    """The SCEN: one phase and one dialogue action per compiled phase."""
    subs = pack_string_subrecord('EDID', edid) + pack_uint32_subrecord('FNAM', _SCENE_FLAGS)
    for i, phase in enumerate(phases):
        subs += (pack_subrecord('HNAM', b'') + pack_string_subrecord('NAM0', f'Phase{i}')
                 + pack_clauses(_with_scene(phase.clauses, fid), _place_phase(phase.speaker))
                 + pack_subrecord('NEXT', b'') + pack_subrecord('NEXT', b'')
                 + pack_uint32_subrecord('WNAM', 200) + pack_subrecord('HNAM', b''))
    for alias in (0, 1):
        subs += (pack_uint32_subrecord('ALID', alias) + pack_uint32_subrecord('LNAM', 0)
                 + pack_uint32_subrecord('DNAM', _ACTOR_FLAGS))
    for i, phase in enumerate(phases):
        subs += (pack_uint16_subrecord('ANAM', 0) + pack_string_subrecord('NAM0', f'Line{i}')
                 + pack_uint32_subrecord('ALID', phase.speaker)
                 + pack_uint32_subrecord('INAM', i + 1) + pack_uint32_subrecord('FNAM', 0)
                 + pack_uint32_subrecord('SNAM', i) + pack_uint32_subrecord('ENAM', i)
                 + pack_formid_subrecord('DATA', topics[phase.topic])
                 + pack_subrecord('HTID', struct.pack('<i', -1))
                 + pack_float_subrecord('DMAX', 10.0) + pack_float_subrecord('DMIN', 1.0)
                 + pack_uint32_subrecord('DEMO', 0) + pack_uint32_subrecord('DEVA', 0)
                 + pack_subrecord('ANAM', b''))
    subs += (pack_subrecord('NEXT', b'') + pack_formid_subrecord('PNAM', quest)
             + pack_uint32_subrecord('INAM', len(phases)))
    return pack_record('SCEN', fid, 0, subs)


def story_manager(writer, edid: str, previous: int, sections: list, voices: frozenset) -> None:
    """The branch under the ADIA event and its random sections, in order.

    `sections` are (EditorID, [(quest FormID, splits)], [(speaker, clause)]);
    `previous` is the sibling the branch follows.  Both actors must speak a
    converted voice.
    """
    gate = [(0, voice_group(voices)), (1, voice_group(voices))]
    branch = _node(writer, 'SMBN', (edid, edid), ADIA_EVENT_NODE, previous, gate, 0)
    sibling = 0
    for name, quests, clauses in sections:
        sibling = _node(writer, 'SMBN', (name, name), branch, sibling, clauses, 1)
        _section(writer, name, sibling, quests)


def _section(writer, name: str, parent: int, quests: list) -> None:
    """A section's nodes: one of the quests that check themselves, one per gate of each split.

    Quests with several splits share a branch, so their many nodes weigh as one.
    See: docs/commentary/tes5_import_ambient_conversations.md#opening-check
    """
    shared = Counter(gates for _q, splits in quests for gates in splits)
    alone, nested = {}, {}
    for quest, splits in quests:
        outer, *inner = sorted(splits, key=lambda gates: -shared[gates]) or ((),)
        table = nested.setdefault(outer, {}) if inner else alone
        table.setdefault(tuple(inner) or outer, []).append(quest)
    last = 0
    if nested:
        last = deep = _node(writer, 'SMBN', (f'{name}Split', f'{name}Split'), parent, 0, [], 1)
        branch = 0
        for n, (outer, table) in enumerate(nested.items()):
            for k, gate in enumerate(outer):
                ident = f'{name}&{gate.key}'
                branch = _node(writer, 'SMBN', (ident, f'{name}Split{n}_{k}'), deep, branch, gate.clauses, 1)
                _quest_nodes(writer, (ident, f'{name}Split{n}_{k}'), branch, 0, table)
    _quest_nodes(writer, (name, name), parent, last, {(g,) if g else (): q for g, q in alone.items()})


def _quest_nodes(writer, name: tuple, parent: int, previous: int, table: dict) -> None:
    """One random quest node per combination of one gate from each of a key's splits; `table` is {splits: quests}."""
    count = 0
    for splits, members in table.items():
        for gates in product(*splits):
            ident = name[0] + '&quests' + ''.join(f'&{g.key}' for g in gates)
            previous = _node(writer, 'SMQN', (ident, f'{name[1]}Quests{count}'), parent, previous,
                             [c for g in gates for c in g.clauses], 1, members)
            count += 1


def _node(writer, sig: str, name: tuple, parent: int, previous: int, clauses: list, flags: int,
          quests: 'list | None' = None) -> int:
    """Write one Story Manager node named (identity, EditorID); returns its FormID."""
    fid = writer.derive_formid('AMBIENT_SM', name[0])
    subs = (pack_string_subrecord('EDID', name[1]) + pack_formid_subrecord('PNAM', parent)
            + pack_formid_subrecord('SNAM', previous) + _conditions(clauses)
            + pack_uint32_subrecord('DNAM', flags) + pack_uint32_subrecord('XNAM', 0))
    if quests is not None:
        subs += pack_uint32_subrecord('QNAM', len(quests))
        for quest in quests:
            subs += pack_formid_subrecord('NNAM', quest) + pack_float_subrecord('RNAM', _RERUN)
    writer.add_record(sig, pack_record(sig, fid, 0, subs))
    return fid


def _conditions(clauses: list) -> bytes:
    """CITC count then the event-data CTDAs of [(speaker, clause)]."""
    body = b''.join(pack_clauses([c], place_event(s)) for s, c in clauses)
    return pack_uint32_subrecord('CITC', sum(len(c) for _s, c in clauses)) + body
