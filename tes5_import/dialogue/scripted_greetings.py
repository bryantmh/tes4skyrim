"""A script's `Say Greeting` / `SayTo <target> Greeting`: which greeting topic it says, and the gate its lines pass.

TES4 and Fallout speak the speaker's best GREETING line from any quest. Converted, GREETING is split into one
topic per quest, so the call says the topic of the quest that owns the speaker's lines (its GetIsID lines): the
calling script's own quest when it owns some, else the highest-priority one. Those lines' "only when talked to"
gate also passes while the TES4ScriptedGreeting global is 1, which the converted call holds for the moment the
line is picked.
See: docs/commentary/tes5_import_dialogue.md#scripted-greetings
"""

import re
import struct

from ..base.conditions import FUNC_GET_GLOBAL_VALUE, FUNC_IS_IN_DIALOGUE_WITH_PLAYER, build_ctda, read_getisid_fids
from ..base.owned_records import emit_global
from ..base.text_reader import get_int, get_str, remap_formid
from ..record_types.common import pack_subrecord
from .converter import in_dialogue_gate

#: The global a scripted greeting holds at 1 while its line is picked.
SCRIPTED_GREETING_GLOBAL = 'TES4ScriptedGreeting'

#: The Topic property a scripted greeting says: the named quest's GREETING topic, bound after Phase 5.
GREETING_PROPERTY = 'TES4Greeting_{}'

#: Placeholder FormID (the quest's own, remapped) -> quest; a TES4Greeting_<Quest> property holds it until Phase 5.
_PLACEHOLDERS: dict = {}

#: `[<receiver>.]Say Greeting` or `SayTo <target> Greeting` in script source.
_SAY_GREETING_RE = re.compile(r'(?:\b(\w+)\s*\.\s*)?\b(?:sayto\s+\w+|say)\s+greeting\b', re.I)


def say_greeting_receivers(source: str) -> set:
    """Lowercased receivers of every `Say Greeting` in `source` ('' = the script's own object)."""
    return {(m.group(1) or '').lower() for line in source.splitlines()
            for m in _SAY_GREETING_RE.finditer(line.split(';', 1)[0])}


class GreetingIndex:
    """The GREETING topic's speaker-named lines by quest, the quests' priorities, and the scripted speakers."""

    def __init__(self, by_type: dict):
        """Index `by_type` (DIAL, INFO, QUST); every id is a SOURCE FormID."""
        greeting = next((_source_id(d, 'FormID') for d in by_type.get('DIAL', ())
                         if get_str(d, 'EditorID').upper() == 'GREETING'), 0)
        #: Speaker FormID (GetIsID == 1) -> {quest FormID: lines}.
        self.lines = {}
        for info in by_type.get('INFO', ()):
            if greeting and _source_id(info, 'ParentDIAL') == greeting:
                quest = _source_id(info, 'QSTI.Quest')
                for speaker in read_getisid_fids(info, offset=0) - {0}:
                    owners = self.lines.setdefault(speaker, {})
                    owners[quest] = owners.get(quest, 0) + 1
        #: Quest FormID -> (priority, EditorID).
        self.quests = {_source_id(q, 'FormID'): (get_int(q, 'DATA.Priority', 0), get_str(q, 'EditorID'))
                       for q in by_type.get('QUST', ())}
        #: Source FormIDs of the speakers a script says GREETING through (plan_scripted_greetings).
        self.speakers = set()
        #: Source FormIDs of the talking activators: they never bark a hello.
        self.activators = {_source_id(t, 'FormID') for t in by_type.get('TACT', ())}

    def quest_for(self, speaker: int, own_quests=()) -> str:
        """EditorID of the quest whose greeting `speaker` says: one of `own_quests` owning lines, else the top one."""
        owners = self.lines.get(speaker, {})
        mine = [q for q in own_quests if q in owners]
        ranked = mine or sorted(owners, key=lambda q: (-self.quests.get(q, (0, ''))[0], q))
        return self.quests.get(ranked[0], (0, ''))[1] if ranked else ''


def _source_id(rec: dict, key: str) -> int:
    """A FormID field as exported, never shifted into the output's load order (both stages index the same ids)."""
    try:
        return int((rec.get(key) or '0')[:8], 16)
    except ValueError:
        return 0


def scripted_speakers(by_type: dict, base_of) -> set:
    """Source FormIDs of every speaker a script says GREETING through; `base_of(script, receiver)` names one."""
    found = set()
    for scpt in by_type.get('SCPT', ()):
        for receiver in say_greeting_receivers(get_str(scpt, 'SCTX')):
            found |= base_of(scpt, receiver)
    return found


def says_scripted_greeting(info: dict, speakers: set, offset: int) -> bool:
    """Whether a GREETING line names a speaker a script says GREETING through."""
    return bool(speakers) and bool(read_getisid_fids(info, offset=offset) & speakers)


def plan_scripted_greetings(writer, by_type: dict, xref, master_index=None) -> dict:
    """The TES4ScriptedGreeting global and each speaker quest's TES4Greeting_<Quest> placeholder; {EditorID: FormID}.

    Fills `xref.greetings.speakers`. A master's global is adopted.
    """
    index = xref.greetings
    index.speakers = scripted_speakers(by_type, lambda scpt, receiver: _receiver_bases(xref, scpt, receiver))
    if not index.speakers:
        return {}
    glob = master_index.find_by_edid(b'GLOB', SCRIPTED_GREETING_GLOBAL) if master_index is not None else 0
    out = {SCRIPTED_GREETING_GLOBAL: glob or emit_global(writer, SCRIPTED_GREETING_GLOBAL, 's')}
    for quest in {q for speaker in index.speakers for q in index.lines.get(speaker, ())}:
        edid = index.quests.get(quest, (0, ''))[1]
        if edid:
            placeholder = remap_formid(quest)
            _PLACEHOLDERS[placeholder] = edid
            out[GREETING_PROPERTY.format(edid)] = placeholder
    return out


def _receiver_bases(xref, scpt: dict, receiver: str) -> set:
    """Source FormIDs `receiver` speaks through in `scpt`: the named reference's base, else the script's records."""
    if receiver:
        fid = xref.edid_to_formid.get(receiver, '')
        return {int(xref.record_base.get(fid, '') or fid, 16)} if fid else set()
    return {int(fid, 16) for fid in xref.script_owner_actors(get_str(scpt, 'EditorID'))}


def greeting_gate(info: dict, ctx, talked: float) -> bytes:
    """The talked-to gate of a GREETING (1) or HELLO (0) line, widened or dropped where the speaker needs it.

    A line only talking activators say has none: they never bark, and the engine picks an activator's greeting
    before it counts as in dialogue. A line a script says also passes while TES4ScriptedGreeting is 1.
    See: docs/commentary/tes5_import_dialogue.md#scripted-greetings
    """
    index = getattr(ctx.get('xref'), 'greetings', None)
    if talked != 1.0 or index is None:
        return in_dialogue_gate(talked)
    speakers = read_getisid_fids(info, offset=0)
    if speakers and speakers <= index.activators:
        return b''
    glob = (ctx.get('well_known_props') or {}).get(SCRIPTED_GREETING_GLOBAL, 0)
    if not glob or not speakers & index.speakers:
        return in_dialogue_gate(talked)
    return (pack_subrecord('CTDA', build_ctda(FUNC_IS_IN_DIALOGUE_WITH_PLAYER, comp_value=1.0, is_or=True))
            + pack_subrecord('CTDA', build_ctda(FUNC_GET_GLOBAL_VALUE, glob, comp_value=1.0)))


def patch_scripted_greetings(writer, topic_by_quest: dict) -> tuple:
    """Rebind every TES4Greeting_<Quest> property in the written records, CELL/WRLD groups included, to its topic.

    In place and size-preserving. Returns (patched, quests with no GREETING topic to bind to).
    """
    patched = 0
    for records in writer._top_groups.values():
        for i, blob in enumerate(records):
            if b'TES4Greeting_' in blob:
                records[i], n = _rebind(blob, topic_by_quest)
                patched += n
    return patched, sum(1 for quest in _PLACEHOLDERS if quest not in topic_by_quest)


def _rebind(blob: bytes, topic_by_quest: dict) -> tuple:
    """`blob` with each TES4Greeting_<Quest> Object property's placeholder replaced by its topic; (blob, count)."""
    count = 0
    for placeholder, edid in _PLACEHOLDERS.items():
        name = GREETING_PROPERTY.format(edid).encode('ascii')
        head = struct.pack('<H', len(name)) + name
        old = struct.pack('<HhI', 0, -1, placeholder)
        topic = topic_by_quest.get(placeholder)
        at = blob.find(head)
        while topic and at >= 0:
            value = at + len(head) + 2
            if blob[value:value + 8] == old:
                blob = blob[:value] + struct.pack('<HhI', 0, -1, topic) + blob[value + 8:]
                count += 1
            at = blob.find(head, at + 1)
    return blob, count
