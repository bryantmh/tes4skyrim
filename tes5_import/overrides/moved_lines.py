"""Lines of a master that a plugin gives to another quest.

A source game asks a line's own quest whether it runs; Skyrim asks the quest of the topic that holds the line. So a moved
line is said from a shared copy in a topic of its new quest, and the master's own falls silent.

See: docs/commentary/tes5_import_override.md#lines-moved-to-another-quest
"""

import struct

from ..base.conditions import FUNC_GET_IS_ID, FUNC_GET_QUEST_RUNNING, build_ctda, is_speak_as_record
from ..base.tes5_reader import subrecords
from ..base.text_reader import SHARED_FROM, export_formid, get_formid, get_int
from ..base.writer import RECORD_HEADER_SIZE
from ..dialogue.converter import DIAL_TYPE_RADIO, classify_topic
from ..record_types.world_falloutnv import is_fallout_export
from .builder import join_subrecords, split_subrecords
from .nested import master_output_formid

#: The base object of Skyrim's player, which never speaks a line.
_PLAYER_BASE = 7

#: The first of a line's subrecords from its conditions on.
_FROM_CONDITIONS = (b'CTDA', b'RNAM', b'ANAM', b'ONAM')

#: GRUP type of a topic's children.
_TOPIC_CHILDREN = 7


def _quest(rec: dict) -> int:
    """The low id of a line's quest: a master's record numbers its plugins its own way."""
    return int(rec.get('QSTI.Quest') or '0', 16) & 0xFFFFFF


def _low(fid: str) -> int:
    """The low id of a FormID string."""
    return int(fid, 16) & 0xFFFFFF


def _owner(ctx, line: int) -> int:
    """The low id of the quest whose topic holds the master's converted `line`, 0 for none."""
    topic = next((struct.unpack('<I', label)[0] for kind, label in reversed(ctx.master_index.group_path(line))
                  if kind == _TOPIC_CHILDREN), 0)
    held = ctx.master_index.record(topic) if topic else b''
    quest = dict(subrecords(held[RECORD_HEADER_SIZE:])).get(b'QNAM', b'\0' * 4)
    return struct.unpack('<I', quest)[0] & 0xFFFFFF


def _moved(by_type: dict, ctx) -> list:
    """The plugin's edits that take a master's line out of the quest whose topic holds it."""
    found = []
    for rec in by_type.get('INFO', ()):
        master = ctx.master_record(rec)
        if not master or not _quest(rec) or _quest(rec) == _quest(master) or is_speak_as_record(rec):
            continue
        if _quest(master) == _owner(ctx, master_output_formid(rec['FormID'].upper(), ctx.master_manifest)):
            found.append(rec)
    return found


def _asks(ctda: bytes, func: int, param: int) -> bool:
    """Whether a condition asks `func` about the form with the low id `param`."""
    found, form = struct.unpack_from('<H', ctda, 8)[0], struct.unpack_from('<I', ctda, 12)[0]
    return found == func and form & 0xFFFFFF == param


class MovedLines:
    """The masters' lines (source FormIDs) a copy of this plugin's speaks instead."""

    def __init__(self, copied: set):
        """`copied`: what `split_moved_lines` gave a copy."""
        self.copied = copied

    def applied(self, record: bytes, rec: dict, master_rec: dict, authored: list) -> bytes:
        """The master's converted line under its new quest: silent when copied, else gated on the new quest running.

        `authored`: the (CTDA, trailing subrecords) pairs the line's own author wrote, which stay.
        """
        if _quest(rec) == _quest(master_rec):
            return record
        subs = split_subrecords(record)
        if rec['FormID'] in self.copied:
            never = (b'CTDA', build_ctda(FUNC_GET_IS_ID, param1=_PLAYER_BASE))
            at = next((i for i, (sig, _p) in enumerate(subs) if sig in _FROM_CONDITIONS), len(subs))
            return join_subrecords(record[:RECORD_HEADER_SIZE], subs[:at] + [never] + subs[at:])
        kept, old = {ctda for ctda, _extra in authored}, _quest(master_rec)
        gate = build_ctda(FUNC_GET_QUEST_RUNNING, param1=get_formid(rec, 'QSTI.Quest'))
        subs = [(sig, gate if sig == b'CTDA' and _asks(p, FUNC_GET_QUEST_RUNNING, old) and p not in kept else p)
                for sig, p in subs]
        return join_subrecords(record[:RECORD_HEADER_SIZE], subs)


def _topic_copy(writer, topic: dict, quest: str) -> dict:
    """A topic of `quest`'s own that is `topic` in every other way."""
    name = f"{topic.get('EditorID', '')}_{quest}"
    fid = export_formid(writer.derive_formid('MOVED_DIAL', (topic['FormID'], quest)))
    return {**topic, 'FormID': fid, 'EditorID': name, 'QuestCount': '1', 'Quest[0]': quest}


def _relink(rec: dict, copies: dict) -> None:
    """Lead `rec` to the topics' copies: its own quest's in their place, any other's beside them."""
    out = []
    for topic in (rec[f'Choice[{i}]'] for i in range(get_int(rec, 'ChoiceCount'))):
        own = copies.get((topic, rec.get('QSTI.Quest')))
        out += [own] if own else [topic, *(fid for (source, _quest_fid), fid in copies.items() if source == topic)]
    rec.update({f'Choice[{i}]': fid for i, fid in enumerate(out)}, ChoiceCount=str(len(out)))


def _planned_as_source(plan: dict, source: str, copy: str) -> None:
    """The copy of a topic is listed, gated or kept off the menu as the topic is."""
    old, new = _low(source), _low(copy)
    if old in plan['gated']:
        plan['gated'][new] = plan['gated'][old]
    for key in ('listed', 'unreachable'):
        if old in plan[key]:
            plan[key].add(new)


def _copied_line(rec: dict, topic: dict, copies: dict, by_type: dict, writer, unlock_plan: dict) -> dict:
    """`rec` as a line of its own, in the topic of its new quest, which is made when missing."""
    quest = rec['QSTI.Quest']
    fid = export_formid(writer.derive_formid('MOVED_INFO', rec['FormID']))
    line = {**rec, 'FormID': fid, SHARED_FROM: rec['FormID']}
    if classify_topic(topic.get('EditorID', ''), get_int(topic, 'DATA.Type'))[3]:
        return line
    if (topic['FormID'], quest) not in copies:
        new = _topic_copy(writer, topic, quest)
        copies[topic['FormID'], quest] = new['FormID']
        by_type['DIAL'].append(new)
        _planned_as_source(unlock_plan, topic['FormID'], new['FormID'])
    return {**line, 'ParentDIAL': copies[topic['FormID'], quest]}


def split_moved_lines(by_type: dict, ctx, writer, unlock_plan: dict) -> MovedLines:
    """Add a shared copy of each line a Fallout plugin moves to another quest. Runs after the unlock plan.

    A copy keeps the shared topic of a bark, which has one topic per quest, and gets a copy of any other.
    See: docs/commentary/tes5_import_override.md#lines-moved-to-another-quest
    """
    topics = {rec['FormID']: rec for rec in by_type.get('DIAL', ())}
    lines, copies = [], {}
    for rec in _moved(by_type, ctx) if ctx and is_fallout_export(by_type) else ():
        topic = topics.get(rec['ParentDIAL'])
        if topic is not None and get_int(topic, 'DATA.Type') != DIAL_TYPE_RADIO:
            lines.append(_copied_line(rec, topic, copies, by_type, writer, unlock_plan))
    if not lines:
        return MovedLines(set())
    by_type['INFO'].extend(lines)
    for rec in by_type['INFO'] if copies else ():
        _relink(rec, copies)
    print(f'  Lines moved to another quest: {len(lines)}, in {len(copies)} topics of their own; '
          f"{_links_left(by_type, ctx, copies)} master line(s) offer only the topic they left")
    return MovedLines({line[SHARED_FROM] for line in lines})


def _links_left(by_type: dict, ctx, copies: dict) -> int:
    """How many of the masters' lines this plugin leaves alone offer a topic that has a copy."""
    own, wanted = {rec['FormID'] for rec in by_type['INFO']}, {_low(topic) for topic, _quest_fid in copies}
    return sum(1 for fid, rec in ctx.master_export.of(('INFO',)) if fid not in own
               and any(_low(rec.get(f'Choice[{i}]', '0')) in wanted for i in range(get_int(rec, 'ChoiceCount'))))
