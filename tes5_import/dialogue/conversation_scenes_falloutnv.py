"""FO3/FNV NPC-to-NPC conversation packages played as Skyrim scenes.

A Fallout Dialogue package (Conversation, aimed at a reference, with a topic)
walked its actor to the target and ran a conversation: the topic's line, then
each line's Choice topic, the speakers alternating per NextSpeaker. Its linear
chain is walked here from the source and played by a scene on the package's
quest: phase 0 walks the speaker to the target, one phase per line after. Each
line is a shared copy (voice and result fragment intact) in a scene topic.

See: docs/commentary/tes5_import_dialogue.md#fallout-conversation-scenes
"""

import re
import struct
from collections import Counter
from dataclasses import dataclass, field

from ..base.conditions import CTDA_OR, FUNC_GET_IS_ID, FUNC_GET_IS_REFERENCE, required_speaker_ids
from ..base.tes5_reader import subrecords
from ..base.text_reader import PLAYER_REF_FID, get_formid, get_int, get_str, remap_formid
from ..base.writer import pack_formid_subrecord, pack_group, pack_subrecord
from ..packages.conversations_falloutnv import (CONVERSATION_CAST, CONVERSATION_COUNT, CONVERSATION_DONE,
                                                CONVERSATION_SCENE, CONVERSATION_SPEAKER, HOLD_HERE, LINE_SCENES,
                                                SCENE_VMAD)
from ..packages.converter import SPEED_WALK, Inputs, build_pkdt, sit_inputs
from ..packages.templates import HOLD_POSITION, TRAVEL
from ..packages.types_falloutnv import FNV_DIALOGUE, dialogue_topic, trigger_place
from script_convert.conversation_sequence import equality_gate
from .arrest import info_records, shared_copy
from .conversation_floor_falloutnv import FloorMarkers
from .converter import SCENE_TOPIC, convert_DIAL
from .force_greets import template_package
from .scenes import FACE_TARGET, dialogue_action, pack_scene, package_action, player_near, released, target_near
from .talking_lists_falloutnv import scan_pairs

#: Vanilla's Shared Info topic shape: category Misc, subtype 84, SNAM IDAT.
_SHARED_INFO = (7, 84, b'IDAT')

#: The package's actor, and the reference it talks to.
SPEAKER, TARGET = 0, 1

#: INFO DATA.NextSpeaker: the same speaker says the next line.
_NEXT_SELF = 1

#: A chain this long is a loop the walk cannot close.
_MAX_STEPS = 24

#: PKDT interrupt flags of vanilla's scene stand packages (FreeformKarthwastenAAtarStandScenePackage).
_ALL_INTERRUPTS = 0xFFFF

#: PLDT type Near Reference: the package's place is a placed reference.
_NEAR_REFERENCE = 0

#: Activate distance when PTDT.Count is unset: the GECK's iActivatePickLength.
_DEFAULT_REACH = 150

#: TES5 IsInList, the talking-as gate beside a GetIsID.
_FUNC_IS_IN_LIST = 372

#: CTDA run-on value for the target, whom a line is said to.
_RUN_ON_TARGET = 1


# ---------------------------------------------------------------------------
# Record helpers
# ---------------------------------------------------------------------------

#: A `setstage <quest> <stage>` in a result script.
_SETSTAGE = re.compile(r'\bsetstage\s+"?([A-Za-z_]\w*)"?\s+(\d+)', re.IGNORECASE)


def stages_set(rec: dict, quest_fid_by_edid: dict) -> frozenset:
    """{(quest FormID, stage)} the `setstage` lines of an INFO's result scripts set."""
    scripts = '\n'.join(rec.get(k) or '' for k in ('ResultScript', 'ResultScriptEnd'))
    return frozenset((quest_fid_by_edid[m.group(1).lower()], int(m.group(2)))
                     for m in _SETSTAGE.finditer(scripts) if m.group(1).lower() in (quest_fid_by_edid or {}))


def topic_record(src: dict, fid: int, edid: str, quest: int, shape: tuple, infos: list, branch: int = 0) -> bytes:
    """One DIAL of `shape` (category, subtype, SNAM) and its group of packed INFO records."""
    count = sum(1 for chunk in infos for _rec in info_records(chunk))
    dial = convert_DIAL(src, info_count=count, dlbr_fid=branch, quest_fid=quest, category=shape[0],
                        subtype=shape[1], snam=shape[2], edid_override=edid, formid_override=fid)
    children = b''.join(infos)
    return dial + (pack_group(7, struct.pack('<I', fid), children) if children else b'')


# ---------------------------------------------------------------------------
# The plan
# ---------------------------------------------------------------------------

@dataclass
class Conversation:
    """One package's conversation: who, where, and its lines step by step."""

    pack: str
    edid: str
    quest: int
    speaker: int
    target: int
    reach: int
    scene: int
    talking: set = field(default_factory=set)
    steps: list = field(default_factory=list)
    place: int = 0
    seat: bool = False
    actor_target: bool = False
    trigger: tuple = None
    floor: tuple = None


#: Written PACK FormID -> its planned conversation.
_CONVERSATIONS: dict = {}

#: Written INFO FormID -> its converted INFO record, for the INFOs the scenes copy.
_CAPTURED: dict = {}

#: Written INFO FormIDs some planned scene copies.
_LINES: set = set()

#: The package plan whose aliases cast the scenes.
_PLAN: list = []


# ---------------------------------------------------------------------------
# Planning, before packages convert
# ---------------------------------------------------------------------------

def _candidate(rec: dict) -> bool:
    """A Conversation Dialogue package aimed at a reference other than the player, with its own topic."""
    target = get_formid(rec, 'PTDT.Target')
    return (get_int(rec, 'PKDT.Type', -1) == FNV_DIALOGUE and rec.get('PKDD.Type') == 'Conversation'
            and get_int(rec, 'PTDT.Type', -1) == 0 and target not in (0, PLAYER_REF_FID)
            and bool(dialogue_topic(rec)))


def _links(rec: dict, key: str) -> list:
    """The written FormIDs of `key[0]`, `key[1]`, ... on a record."""
    out, i = [], 0
    while f'{key}[{i}]' in rec:
        out.append(get_formid(rec, f'{key}[{i}]'))
        i += 1
    return out


def _index(by_type: dict) -> dict:
    """What the walk reads: placed bases, talking-as actors per TACT base, topics and their lines."""
    tacts = {get_str(r, 'EditorID').lower(): get_formid(r, 'FormID') for r in by_type.get('TACT', [])}
    talking = {}
    for tact, actor_hex in scan_pairs(by_type):
        talking.setdefault(tacts.get(tact), set()).add(remap_formid(int(actor_hex, 16)))
    lines = {}
    for rec in by_type.get('INFO', []):
        lines.setdefault(get_formid(rec, 'ParentDIAL'), []).append(rec)
    return {'base': {get_formid(r, 'FormID'): get_formid(r, 'NAME')
                     for s in ('REFR', 'ACHR', 'ACRE') for r in by_type.get(s, [])},
            'talking': talking, 'lines': lines,
            'actors': {get_formid(r, 'FormID') for s in ('ACHR', 'ACRE') for r in by_type.get(s, [])},
            'dials': {get_formid(d, 'FormID'): d for d in by_type.get('DIAL', [])},
            'seats': {get_formid(r, 'FormID') for r in by_type.get('FURN', [])}}


def _speaks(info: dict, ids: set) -> bool:
    """Whether one of `ids` may say the line by its speaker GetIsID chains."""
    required = required_speaker_ids(info)
    return required is None or bool({remap_formid(r) for r in required} & ids)


def _follows(info: dict, prev: int) -> bool:
    """Whether the line may come after topic `prev` (None: the opening line)."""
    links = _links(info, 'LinkFrom')
    return prev in links if links else True


def _gates(info: dict) -> list:
    """(quest, variable, value) of each of the line's `GetQuestVariable == n` tests, in order."""
    out, i = [], 0
    while f'Condition[{i}].Raw' in info:
        gate = equality_gate(info[f'Condition[{i}].Raw'])
        if gate:
            out.append(gate)
        i += 1
    return out


def _counter_key(lines: list):
    """(quest, variable) the lines count on: the first gated one whose value differs between lines, else the first.

    See: docs/commentary/tes5_import_dialogue.md#counted-loops
    """
    values = {}
    for line in lines:
        for gate in _gates(line):
            values.setdefault(gate[:2], set()).add(gate[2])
    varying = [key for key, seen in values.items() if len(seen) > 1]
    return (varying or list(values) or [None])[0]


def _counter(info: dict, key):
    """The line's (quest, variable, value) test on counter `key`, else None."""
    return next((g for g in _gates(info) if g[:2] == key), None)


def _on_count(lines: list, count, again: bool) -> tuple:
    """(counter, the lines it selects) for a topic that links to itself: each repeat steps the counter by one.

    `count` is (quest, variable, value) or None. The first step of a counted
    topic starts at its lowest gated value.
    """
    key = _counter_key(lines)
    if key is None:
        return count, lines
    if count is None or count[:2] != key:
        value = min(g[2] for g in (_counter(i, key) for i in lines) if g)
    else:
        value = count[2] + (1 if again else 0)
    picked = [i for i in lines if (_counter(i, key) or key + (value,))[2] == value]
    return key + (value,), picked


def _walk(index: dict, start: int, roles: tuple, counted: bool = False) -> list:
    """[(DIAL rec, role, [INFO recs], previous DIAL FormID, counter key part)] of the chain from `start`; [] if it branches or loops.

    A step keeps the lines linked from the previous topic when it has any, else every line its speaker
    may say. `counted`: a topic that links to itself steps a quest-variable counter; a counted step with
    no next topic restarts the topic from the speaker, as the still-current package does.
    See: docs/commentary/tes5_import_dialogue.md#counted-loops
    See: docs/commentary/tes5_import_dialogue.md#conversation-runner
    """
    steps, topic, role, prev, count, restart = [], start, SPEAKER, None, None, False
    while topic in index['dials'] and len(steps) < _MAX_STEPS:
        lines = [i for i in index['lines'].get(topic, []) if _speaks(i, roles[role]) and _follows(i, prev)]
        if counted and any(topic in _links(i, 'Choice') for i in lines):
            count, lines = _on_count(lines, count, topic == prev)
            lines = [i for i in lines if _counter(i, count and count[:2])] if restart else lines
        lines = [i for i in lines if prev in _links(i, 'LinkFrom')] or lines
        if not lines:
            break
        steps.append((index['dials'][topic], role, lines, prev or 0, f'|{count[2]}' if count else ''))
        nexts = list(dict.fromkeys(c for i in lines for c in _links(i, 'Choice')))
        if len(nexts) > 1:
            return []
        restart = bool(count) and not nexts
        if restart:
            nexts, role = [topic], SPEAKER
        elif not all(get_int(i, 'DATA.NextSpeaker') == _NEXT_SELF for i in lines):
            role = TARGET - role
        prev, topic = topic, (nexts[0] if nexts else 0)
    return steps if len(steps) < _MAX_STEPS else []


def _cast(rec: dict, pack_fid: int, plan):
    """(quest, speaker ref) of a quest package with one runner whose target gets an alias; else None.

    The package's own `GetIsReference` test picks the runner among a base's placements.
    See: docs/commentary/tes5_import_dialogue.md#conversation-runner
    """
    quest = plan.owner_quest.get(pack_fid)
    named = {remap_formid(r) for r in required_speaker_ids(rec, func=FUNC_GET_IS_REFERENCE) or ()}
    runners = [ref for ref, packs in plan.quest_packages.get(quest, {}).items()
               if pack_fid in packs and (not named or ref in named)]
    needed = plan.needed_aliases.get(quest, set())
    if quest is None or len(runners) != 1 or not {runners[0], get_formid(rec, 'PTDT.Target')} <= needed:
        return None
    return quest, runners[0]


def _plan_one(rec: dict, index: dict, plan, writer):
    """The Conversation a candidate package plays, else why not: 'no cast' or 'no chain'.

    A package's own scripts run from its scene (`fragments_falloutnv.stash_scene_vmad`).
    """
    cast = _cast(rec, get_formid(rec, 'FormID'), plan)
    if cast is None:
        return 'no cast'
    quest, speaker = cast
    target = get_formid(rec, 'PTDT.Target')
    talking = index['talking'].get(index['base'].get(target), set())
    roles = ({index['base'].get(speaker, 0)}, {index['base'].get(target, 0)} | talking)
    steps = _walk(index, dialogue_topic(rec), roles) or _walk(index, dialogue_topic(rec), roles, counted=True)
    if not steps:
        return 'no chain'
    place = get_formid(rec, 'PLDT.Location') if get_int(rec, 'PLDT.Type', -1) == _NEAR_REFERENCE else 0
    return Conversation(rec['FormID'].upper(), get_str(rec, 'EditorID'), quest, speaker, target,
                        get_int(rec, 'PTDT.Count', 0) or _DEFAULT_REACH,
                        writer.derive_formid('CONV_SCENE', rec['FormID'].upper()), talking, steps,
                        place, index['base'].get(place) in index['seats'], target in index['actors'],
                        trigger_place(rec))


def plan_conversations(by_type: dict, writer, plan) -> dict:
    """Plan a scene for each candidate conversation package, filling CONVERSATION_SCENE; {outcome: count}.

    Runs after the package plan and before packages convert.
    See: docs/commentary/tes5_import_dialogue.md#fallout-conversation-scenes
    """
    for table in (_CONVERSATIONS, _CAPTURED, _LINES, CONVERSATION_SCENE, LINE_SCENES, CONVERSATION_DONE,
                  CONVERSATION_CAST, CONVERSATION_COUNT, SCENE_VMAD, CONVERSATION_SPEAKER):
        table.clear()
    _PLAN[:] = [plan]
    index, outcomes, floors = _index(by_type), Counter(), FloorMarkers(by_type, writer)
    quests = {get_str(q, 'EditorID').lower(): get_formid(q, 'FormID') for q in by_type.get('QUST', [])}
    for rec in filter(_candidate, by_type.get('PACK', [])):
        conv = _plan_one(rec, index, plan, writer)
        outcomes[conv if isinstance(conv, str) else 'planned'] += 1
        if not isinstance(conv, str):
            if not (conv.place or conv.actor_target):
                conv.floor = floors.mint(conv.pack, conv.edid, conv.target, conv.reach)
            _record(get_formid(rec, 'FormID'), conv, quests)
            cast = tuple((plan.alias_of(conv.quest, ref), ref) for ref in (conv.speaker, conv.target))
            if all(alias is not None for alias, _ref in cast):
                CONVERSATION_CAST[get_formid(rec, 'FormID')] = cast
    return dict(outcomes)


def _record(pack_fid: int, conv, quests: dict) -> None:
    """File a planned conversation: its scene, its lines, the stages its last stage-setting step sets, its counter's end."""
    _CONVERSATIONS[pack_fid] = conv
    CONVERSATION_SCENE[pack_fid] = conv.scene
    CONVERSATION_SPEAKER[pack_fid] = conv.speaker
    for _d, _r, lines, _p, _c in conv.steps:
        for line in lines:
            _LINES.add(get_formid(line, 'FormID'))
            LINE_SCENES.setdefault(get_formid(line, 'FormID'), set()).add(conv.scene)
        stages = set().union(*(stages_set(line, quests) for line in lines))
        if stages:
            CONVERSATION_DONE[pack_fid] = frozenset(stages)
    last = conv.steps[-1]
    key = _counter_key([line for step in conv.steps for line in step[2]])
    gate = last[4] and next(filter(None, (_counter(line, key) for line in last[2])), None)
    if gate:
        CONVERSATION_COUNT[pack_fid] = gate[:2] + (gate[2] + 1,)


def capture_line(info_fid: int, packed: bytes) -> None:
    """Keep a converted INFO some conversation scene copies."""
    if info_fid in _LINES:
        _CAPTURED[info_fid] = packed


# ---------------------------------------------------------------------------
# Building, after the dialogue
# ---------------------------------------------------------------------------

def _listener_test(ctda: bytes) -> bool:
    """A GetIsID or talking-as IsInList run on whom the line is said to."""
    func, = struct.unpack_from('<H', ctda, 8)
    run_on, = struct.unpack_from('<I', ctda, 20)
    return run_on == _RUN_ON_TARGET and func in (FUNC_GET_IS_ID, _FUNC_IS_IN_LIST)


def _without_listener(body: bytes) -> list:
    """`body`'s subrecords less every OR group of listener tests alone: a scene line is said to no one."""
    out, group = [], []
    for tag, data in subrecords(body):
        if tag != b'CTDA':
            (group if group else out).append((tag, data))
            continue
        group.append((tag, data))
        if not data[0] & CTDA_OR:
            out += [] if all(_listener_test(d) for t, d in group if t == b'CTDA') else group
            group = []
    return out + group


def _line_body(line: dict, body: bytes, conv: Conversation, role: int) -> bytes:
    """The line's INFO body for the scene; a talking activator's line names the actor it speaks as."""
    subs = [(t, d) for t, d in _without_listener(body) if not (t == b'ANAM' and conv.talking and role == TARGET)]
    voices = {remap_formid(r) for r in required_speaker_ids(line) or ()} & conv.talking
    packed = b''.join(pack_subrecord(t.decode('ascii'), d) for t, d in subs)
    return packed + (pack_formid_subrecord('ANAM', min(voices)) if role == TARGET and voices else b'')


def _copies(writer, conv: Conversation, role: int, lines: list, step: str, said: set) -> list:
    """Shared copies of a step's captured lines, keyed on the package and the source INFO.

    A line an earlier step already copied (`said`) is keyed on its `step` too, so no id is written twice.
    """
    out = []
    for line in lines:
        key = f'{conv.pack}|{line["FormID"].upper()}'
        key += f'|{step}' if key in said else ''
        said.add(key)
        for fid, flags, body in info_records(_CAPTURED.get(get_formid(line, 'FormID'), b'')):
            copy = writer.derive_formid('CONV_LINE', key)
            out.append(shared_copy(_line_body(line, body, conv, role), fid, copy, flags))
    return out


def _stand_package(writer, conv: Conversation) -> int:
    """Add the scene's speaker package and return its FormID: sit at or go to the package's place, else walk to the target.

    See: docs/commentary/tes5_import_dialogue.md#conversation-place
    See: docs/commentary/tes5_import_dialogue.md#conversation-floor-marker
    """
    fid = writer.derive_formid('CONV_STAND_PACK', conv.pack)
    if conv.seat:
        inputs = sit_inputs(conv.place)
    else:
        inputs = Inputs(TRAVEL)
        inputs.set('location', (0, conv.place, 0) if conv.place else (0, *(conv.floor or (conv.target, conv.reach))))
    writer.add_record('PACK', template_package(f'{conv.edid}Stand', fid, conv.quest, inputs,
                                               build_pkdt(0, SPEED_WALK, _ALL_INTERRUPTS)))
    return fid


def _listen_package(writer, conv: Conversation) -> int:
    """Add the scene's listener package, HoldPosition where it stands, and return its FormID.

    See: docs/commentary/tes5_import_dialogue.md#conversation-listener-holds
    """
    fid = writer.derive_formid('CONV_LISTEN_PACK', conv.pack)
    inputs = Inputs(HOLD_POSITION)
    inputs.set('location', HOLD_HERE)
    writer.add_record('PACK', template_package(f'{conv.edid}Listen', fid, conv.quest, inputs,
                                               build_pkdt(0, SPEED_WALK, _ALL_INTERRUPTS)))
    return fid


def _build(writer, conv: Conversation) -> bytes:
    """Add one conversation's SCEN, stand and listen PACKs; return its scene topics (DIAL bytes), b'' without a cast.

    The stand package holds the speaker through every line, the listen package an actor target from the first
    line; both end in a closing phase that releases them.
    See: docs/commentary/tes5_import_dialogue.md#conversation-scene-ends-after-its-last-line
    """
    plan = _PLAN[0]
    cast = (plan.alias_of(conv.quest, conv.speaker), plan.alias_of(conv.quest, conv.target))
    if None in cast:
        print(f'  Conversation scene {conv.edid}: no alias for its speaker or target, not built')
        return b''
    stand = _stand_package(writer, conv)
    last = len(conv.steps)
    actions = [package_action(1, cast[SPEAKER], 0, 0, stand), package_action(2, cast[SPEAKER], 1, last + 1, stand)]
    if conv.actor_target:
        actions.append(package_action(3, cast[TARGET], 1, last + 1, _listen_package(writer, conv)))
    content, said = b'', set()
    for n, (dial, role, lines, prev, counted) in enumerate(conv.steps, 1):
        step = f'{prev:08X}|{dial["FormID"].upper()}|{role}{counted}'
        topic = writer.derive_formid('CONV_TOPIC', f'{conv.pack}|{step}')
        content += topic_record(dial, topic, f'{conv.edid}_{n}', conv.quest, SCENE_TOPIC,
                                _copies(writer, conv, role, lines, step, said))
        actions.append(dialogue_action(len(actions) + 1, cast[role], n, topic, cast[TARGET - role], FACE_TARGET))
    waits = {0: target_near(cast[SPEAKER], conv.target, conv.reach)} if conv.place or conv.trigger else {}
    if conv.trigger:
        waits[0] += player_near(*conv.trigger)
    waits[last + 1] = released(cast[SPEAKER], conv.target)
    writer.add_record('SCEN', pack_scene(conv.scene, f'{conv.edid}Scene', conv.quest, list(cast), last + 2, actions,
                                         waits, SCENE_VMAD.get(conv.scene, b'')))
    return content


def copied_by_scene(infos: list) -> bool:
    """Whether a planned scene says a shared copy of any of `infos`."""
    return any(get_formid(r, 'FormID') in LINE_SCENES for r in infos)


def held_live_topic(writer, key) -> int:
    """The live DIAL FormID a held bark group (`scene_held`) is said from."""
    return writer.derive_formid('SCENE_HELD_DIAL', key)


def _said_copies(writer, infos: list, children: bytes) -> list:
    """Shared copies of the packed `children` that come from `infos`, for the topic a held group is said from."""
    source = {get_formid(r, 'FormID'): r['FormID'] for r in infos}
    return [shared_copy(body, fid, writer.derive_formid('SCENE_HELD_INFO', source[fid]), flags)
            for fid, flags, body in info_records(children) if fid in source]


def conversation_held(writer, src: dict, topic: tuple, owner_qfid: int, shape: tuple, branch: int, infos: list,
                      children: bytes):
    """A player topic's bytes when a scene copies one of its lines, else None.

    The originals sit in a Shared Info topic under the topic's EditorID (their
    voice paths are unchanged); the topic keeps its FormID and branch, renamed
    `<EditorID>_Said`, and is said from shared copies.
    See: docs/commentary/tes5_import_dialogue.md#scene-originals-are-shared-info
    """
    if not copied_by_scene(infos):
        return None
    dial_fid, edid = topic
    held = writer.derive_formid('SCENE_HELD_CONV_DIAL', dial_fid)
    return (topic_record(src, held, edid, owner_qfid, _SHARED_INFO, [children])
            + topic_record(src, dial_fid, f'{edid}_Said', owner_qfid, shape, _said_copies(writer, infos, children),
                           branch))


def scene_held(writer, key, g, topic: tuple, children: bytes):
    """(topics' bytes, live DIAL FormID) holding the group's originals in IDAT, or None when no scene copies a line.

    A scene's shared copy plays only from an original held where vanilla keeps
    all 727 of its scene originals, a Shared Info topic; the group's lines are
    then said from copies in a live topic of its own shape.
    See: docs/commentary/tes5_import_dialogue.md#fallout-conversation-scenes
    """
    if not copied_by_scene(g['infos']):
        return None
    owner_qfid, subtype = key
    dial_fid, edid = topic
    live = held_live_topic(writer, key)
    return (topic_record(g['src'], dial_fid, edid, owner_qfid, _SHARED_INFO, [children])
            + topic_record(g['src'], live, f'{edid}_Said', owner_qfid, (g['cat'], subtype, g['snam']),
                           _said_copies(writer, g['infos'], children))), live


def build_conversation_scenes(writer) -> bytes:
    """The planned conversations' scene topics; SCEN and PACK go to `writer`.

    See: docs/commentary/tes5_import_dialogue.md#fallout-conversation-scenes
    """
    return b''.join(_build(writer, conv) for conv in _CONVERSATIONS.values())
