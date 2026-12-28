"""The conversation graph of a TES4 export: every INFO as a `Line`, grouped by topic.

A line carries what Oblivion's NPC-to-NPC walk reads from it: its topic and
owning quest, the quest priority that orders it inside the topic, its flags,
next speaker, Link To and Link From topics, its raw conditions with the owning
quest's own conditions in front, and the pairing variables its result script
sets.  A line whose result script does anything else is not `clean`.

See: docs/commentary/tes5_import_ambient_conversations.md#the-conversation-graph
"""

import re
import struct
from collections import defaultdict, namedtuple

from ...base.text_reader import get_int, get_str, info_result_script

#: TES4 INFO DATA.Flags bits the walk reads.
FLAG_GOODBYE = 0x01
FLAG_RANDOM = 0x02
FLAG_RANDOM_END = 0x20

#: TES4 INFO DATA.NextSpeaker values.
NEXT_TARGET, NEXT_SELF, NEXT_EITHER = 0, 1, 2

#: One `set <quest>.<var> to <n>` statement, the only result script a clean line may run.
_SET_RE = re.compile(r'^set\s+(\w+)\.(\w+)\s+to\s+(-?\d+)$', re.I)

#: TES4 GetQuestVariable, the reader of a pairing variable, and GetQuestRunning.
FUNC_GET_QUEST_VARIABLE = 79
FUNC_GET_QUEST_RUNNING = 56

#: QUST DATA.Flags: Start Game Enabled.
_START_ENABLED = 0x01

_STOP_RE = re.compile(r'\bstopquest[\s,]+(\w+)', re.I)

Line = namedtuple('Line', 'fid topic quest priority order flags next_speaker '
                          'link_to link_from conds sets clean rec')


def raw_fid(rec: dict, key: str) -> int:
    """A raw export FormID field as an int, 0 when absent or malformed."""
    try:
        return int(rec.get(key) or '0', 16)
    except ValueError:
        return 0


def indexed_fids(rec: dict, stem: str) -> tuple:
    """Every `<stem>[i]` FormID of a record, in index order."""
    out, i = [], 0
    while f'{stem}[{i}]' in rec:
        fid = raw_fid(rec, f'{stem}[{i}]')
        if fid:
            out.append(fid)
        i += 1
    return tuple(out)


def raw_conditions(rec: dict) -> tuple:
    """A record's raw 24-byte TES4 CTDAs, in order."""
    out, i = [], 0
    while True:
        raw_hex = rec.get(f'Condition[{i}].Raw')
        if raw_hex is None:
            return tuple(out)
        i += 1
        try:
            raw = bytes.fromhex(raw_hex or '')
        except ValueError:
            continue
        if len(raw) >= 20:
            out.append(raw + b'\x00' * (24 - len(raw)))


def ctda_fields(raw: bytes) -> tuple:
    """(type byte, comparison, function, param1, param2) of a raw TES4 CTDA."""
    return (raw[0], struct.unpack_from('<f', raw, 4)[0],
            struct.unpack_from('<H', raw, 8)[0],
            struct.unpack_from('<I', raw, 12)[0],
            struct.unpack_from('<I', raw, 16)[0])


def script_sets(script: str, quest_by_edid: dict) -> 'tuple | None':
    """The (quest low 24, var, value) hand-offs a result script sets, None if it does more."""
    sets = []
    for raw_line in script.replace('\r', '\n').split('\n'):
        text = raw_line.split(';', 1)[0].strip()
        if not text:
            continue
        m = _SET_RE.match(text)
        quest = quest_by_edid.get(m.group(1).lower()) if m else None
        if quest is None:
            return None
        sets.append((quest & 0xFFFFFF, m.group(2).lower(), int(m.group(3))))
    return tuple(sets)


def stopped_quests(records: dict) -> set:
    """Lowercased EditorIDs of the quests some script stops."""
    return {name.lower() for sig in ('SCPT', 'QUST', 'INFO') for rec in records.get(sig, [])
            for value in rec.values() if isinstance(value, str) and 'stopquest' in value.lower()
            for name in _STOP_RE.findall(value)}


def running_condition(quest: dict, stopped: set) -> tuple:
    """GetQuestRunning(quest) == 1 as a raw CTDA, for a quest that is not running from start to end.

    See: docs/commentary/tes5_import_ambient_conversations.md#running-quests
    """
    if get_int(quest, 'DATA.Flags') & _START_ENABLED and get_str(quest, 'EditorID').lower() not in stopped:
        return ()
    return (struct.pack('<B3xfHHIII', 0, 1.0, FUNC_GET_QUEST_RUNNING, 0, raw_fid(quest, 'FormID'), 0, 0),)


class Graph:
    """Every line of a plugin (its masters' first), by topic in Oblivion's pick order.

    `script_vars` is build_script_var_map's low-24 quest -> {index: name} table.
    `handoffs` are the variables a line sets and a line condition reads: the
    walk follows them structurally, and a line setting any other is not clean.
    """

    def __init__(self, records: dict, script_vars: dict):
        """Index DIAL, QUST and INFO records into topics of ordered lines."""
        self.script_vars = script_vars or {}
        self._reads = {}
        self.topic_edid = {raw_fid(d, 'FormID'): get_str(d, 'EditorID')
                           for d in records.get('DIAL', [])}
        self.topic_by_edid = {e.lower(): f for f, e in self.topic_edid.items() if e}
        quests = records.get('QUST', [])
        self.quest_edid = {raw_fid(q, 'FormID'): get_str(q, 'EditorID') for q in quests}
        self.quest_by_edid = {e.lower(): f for f, e in self.quest_edid.items() if e}
        self.priority = {raw_fid(q, 'FormID'): get_int(q, 'DATA.Priority') for q in quests}
        stopped = stopped_quests(records)
        quest_conds = {raw_fid(q, 'FormID'): running_condition(q, stopped) + raw_conditions(q) for q in quests}
        lines = [self._line(rec, order, quest_conds)
                 for order, rec in enumerate(records.get('INFO', []))]
        read = {var for ln in lines for var, _t, _c in self.reads(ln)}
        self.handoffs = {(q, v) for ln in lines for q, v, _n in ln.sets} & read
        self.lines = {}
        self.topics = defaultdict(list)
        for line in lines:
            line = line._replace(clean=line.clean and all(
                (q, v) in self.handoffs for q, v, _n in line.sets))
            self.lines[line.fid] = line
            self.topics[line.topic].append(line)
        for pool in self.topics.values():
            pool.sort(key=lambda ln: (-ln.priority, ln.order))

    def _line(self, rec: dict, order: int, quest_conds: dict) -> Line:
        """One export INFO as a Line."""
        quest = raw_fid(rec, 'QSTI.Quest')
        sets = script_sets(info_result_script(rec), self.quest_by_edid)
        return Line(raw_fid(rec, 'FormID'), raw_fid(rec, 'ParentDIAL'), quest,
                    self.priority.get(quest, 0), order, get_int(rec, 'DATA.Flags'),
                    get_int(rec, 'DATA.NextSpeaker'), indexed_fids(rec, 'Choice'),
                    indexed_fids(rec, 'LinkFrom'),
                    quest_conds.get(quest, ()) + raw_conditions(rec),
                    sets or (), sets is not None, rec)

    def topic(self, edid: str) -> int:
        """A topic's raw FormID by EditorID, 0 when the plugin has none."""
        return self.topic_by_edid.get(edid.lower(), 0)

    def var_name(self, quest: int, index: int) -> str:
        """The lowercased name of a quest script's variable, '' when unknown."""
        return (self.script_vars.get(quest & 0xFFFFFF, {}).get(index) or '').lower()

    def reads(self, line: Line) -> tuple:
        """(var, comparison type byte, value) of each GetQuestVariable the line tests."""
        found = self._reads.get(line.fid)
        if found is None:
            found = tuple(((p1 & 0xFFFFFF, self.var_name(p1, p2)), t, comp)
                          for t, comp, func, p1, p2 in map(ctda_fields, line.conds)
                          if func == FUNC_GET_QUEST_VARIABLE)
            self._reads[line.fid] = found
        return found
