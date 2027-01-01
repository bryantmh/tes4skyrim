"""
Which topics a SCRIPT speaks, and how their RunOn=Target tests convert.

Skyrim's `Say` has no dialogue target, so a topic driven by `Say`, `SayTo` or
`StartConversation` needs its target conditions retargeted or dropped, has to
survive the NPC-to-NPC drop, and must stay off the player's menu.

See: docs/commentary/tes5_import_dialogue.md#script-driven-type-1-topics
"""

import re
from collections import defaultdict

from script_convert.constants import FORCE_GREET_QUEST

from ..base.text_reader import GENERATED_PREFIX, info_result_script
from ..packages.scripts_falloutnv import package_texts
from ..record_types.common import get_formid, get_str
from .say_morrowind import say_topic_fids

#: The player reference, which a `player` target token names.
_PLAYER_FORMID = 0x14

#: The script tokens that name the player as a call's target.
PLAYER_TOKENS = ('player', 'playerref')

#: Most actors one force-greet topic or flee destination serves at once (one alias each).
_MAX_POOL_SLOTS = 8

#: Say-driven topics: raw24 DIAL fid -> ('ref', fid), ('drop', None) or ('target', None) for RunOn=Target.
SAY_TOPIC_DISPOSITIONS: dict = {}

#: Disposition of a script-spoken topic the engine also fires: only identity RunOn=Target tests drop.
ENGINE_TARGET = ('target', None)

#: Disposition of a topic only FO3/FNV Dialogue packages speak: its Say package names the target, tests stay.
PACKAGE_TARGET = ('keep', None)

#: build_force_greet_slots' answer for the plugin being imported.
FORCE_GREET_SLOTS: dict = {}

_SAYTO_RE = re.compile(r'\bsayto[\s,]+(\w+)[\s,]+(\w+)', re.IGNORECASE)
_SAY_RE = re.compile(r'\bsay[\s,]+(\w+)', re.IGNORECASE)
#: `StartConversation <target> [<topic>]`: group 1 the target token, group 2 the topic.
STARTCONV_RE = re.compile(r'\bstartconversation[\s,]+(\w+)(?:[\s,]+(\w+))?',
                          re.IGNORECASE)

#: A statement calling ForceFlee/Flee, with up to two arguments (cell, reference).
_FLEE_RE = re.compile(r'^\s*(?:"?\w+"?\s*\.\s*)?(?:forceflee|flee)\b'
                      r'[\s,]*("?\w+"?)?(?:[\s,]+("?\w+"?))?\s*$', re.IGNORECASE)


def build_say_topic_dispositions(by_type: dict,
                                 engine_fired: frozenset = frozenset()) -> dict:
    """raw24 DIAL fid -> ('ref', fid), ('drop', None), ENGINE_TARGET or PACKAGE_TARGET per spoken topic.

    Script call sites naming ONE target retarget RunOn=Target tests onto it;
    mixed or no targets drop them. An engine bark (`engine_fired`) no script
    aims at the player alone drops only identity tests. A topic only Dialogue packages speak keeps them.
    See: docs/commentary/tes5_import_dialogue.md#engine-fired-say-topics
    See: docs/commentary/tes5_import_dialogue.md#package-spoken-topics-keep-their-target
    """
    targets = _index_say_targets(by_type)
    votes = _scan_say_votes(collect_script_texts(by_type, dialogue=False), *targets)
    out = dict.fromkeys(say_topic_fids(by_type), ('drop', None))
    for dfid, tgts in votes.items():
        real = {t for t in tgts if t is not None}
        out[dfid] = ('ref', next(iter(real))) if len(real) == 1 else ('drop', None)
    for dfid in engine_fired & out.keys():
        if out[dfid] != ('ref', _PLAYER_FORMID):
            out[dfid] = ENGINE_TARGET
    for dfid in _scan_say_votes(package_texts(by_type, sections=False), *targets):
        out.setdefault(dfid, PACKAGE_TARGET)
    return out


def collect_script_texts(by_type: dict, dialogue: bool = True) -> list:
    """Every script body that can hold a call site: SCPT sources, INFO result scripts, FO3/FNV package
    sections and (with `dialogue`) Dialogue topics, terminal items, and each QUST stage log's result script."""
    texts = [get_str(r, 'SCTX') or '' for r in by_type.get('SCPT', [])]
    texts += package_texts(by_type, dialogue=dialogue)
    texts += [v for r in by_type.get('TERM', []) for k, v in r.items() if k.startswith('Item[') and k.endswith('.Script')]
    for r in by_type.get('INFO', []):
        texts.append(info_result_script(r))
    for r in by_type.get('QUST', []):
        i = 0
        while f'Stage[{i}].Index' in r:
            j = 0
            while (t := r.get(f'Stage[{i}].Log[{j}].ResultScript')) is not None:
                texts.append(t)
                j += 1
            i += 1
    return texts


def _index_say_targets(by_type: dict) -> tuple:
    """(lowercased DIAL EditorID -> raw24 fid, token -> target ref fid).

    The second resolves a call site's target token: 'player'/'playerref' to the
    player ref, any ACHR/ACRE/REFR EditorID to that ref's FormID, and anything
    else to None (unresolvable).
    """
    dial_by_edid = {get_str(d, 'EditorID', '').lower():
                    get_formid(d, 'FormID') & 0xFFFFFF
                    for d in by_type.get('DIAL', [])
                    if get_str(d, 'EditorID')}
    ref_by_edid = {}
    for sig in ('ACHR', 'ACRE', 'REFR'):
        for r in by_type.get(sig, []):
            e = get_str(r, 'EditorID')
            if e:
                ref_by_edid[e.lower()] = get_formid(r, 'FormID')
    return dial_by_edid, ref_by_edid


def _scan_say_votes(texts: list, dial_by_edid: dict,
                    ref_by_edid: dict) -> dict:
    """raw24 DIAL fid -> the set of targets its call sites name (None = none).

    SayTo/StartConversation vote their target ref; plain Say votes None because
    it has no target at all. SayTo matches are stripped before the Say scan so
    one call site is never counted as both.
    """
    def target_fid(token: str):
        """The ref FormID a target token names, or None when unresolvable."""
        t = token.lower()
        if t in PLAYER_TOKENS:
            return _PLAYER_FORMID
        return ref_by_edid.get(t)

    votes = defaultdict(set)
    for line in script_lines(texts):
        low = line.lower()
        if 'say' in low or 'startconversation' in low:
            _scan_say_line(line, votes, dial_by_edid, target_fid)
    return votes


def script_lines(texts: list):
    """Every script line of `texts` with its `;` comment stripped."""
    for text in texts:
        for raw in (text or '').replace('\\r\\n', '\n').splitlines():
            yield raw.split(';', 1)[0]


def alias_pools(counts: dict) -> dict:
    """{key: (first alias id, slot count)}: keys sorted, ids contiguous, at most _MAX_POOL_SLOTS each."""
    slots, first = {}, 0
    for key in sorted(counts):
        n = min(counts[key], _MAX_POOL_SLOTS)
        slots[key] = (first, n)
        first += n
    return slots


def build_force_greet_slots(by_type: dict) -> dict:
    """Force-greet pool per `StartConversation Player [<topic>]` topic, and a greeting slot per export quest whose
    script names the pool (`Generated:TES4ForceGreets`).

    Returns {lowercased topic token, '' when none: (first alias id, slot
    count)}, so the importer's alias quest and every converted call site
    agree from the same export.
    """
    counts = defaultdict(int)
    named = GENERATED_PREFIX + FORCE_GREET_QUEST
    greeters = sum(1 for rec in by_type.get('QUST', []) if named in rec.values())
    if greeters:
        counts[''] += greeters
    for line in script_lines(collect_script_texts(by_type)):
        for m in STARTCONV_RE.finditer(line):
            if m.group(1).lower() in PLAYER_TOKENS:
                counts[(m.group(2) or '').lower()] += 1
    return alias_pools(counts)


def flee_key(args: list) -> str:
    """`cell|ref`, lowercased and unquoted, from a ForceFlee call's argument sources."""
    toks = [(a or '').strip(' \t,"').lower() for a in list(args)[:2]]
    toks += [''] * (2 - len(toks))
    return '|'.join(toks)


def build_force_flee_slots(by_type: dict) -> dict:
    """ForceFlee pool per destination: {flee_key: (first alias id, slot count)}."""
    counts = defaultdict(int)
    for line in script_lines(collect_script_texts(by_type)):
        m = _FLEE_RE.match(line)
        if m:
            counts[flee_key(m.groups())] += 1
    return alias_pools(counts)


def _scan_say_line(line: str, votes: dict, dial_by_edid: dict,
                   target_fid) -> None:
    """Add one script line's SayTo / StartConversation / Say votes to `votes`; a name may stand in quotes."""
    line = line.replace('"', '')
    for m in _SAYTO_RE.finditer(line):
        d = dial_by_edid.get(m.group(2).lower())
        if d is not None:
            votes[d].add(target_fid(m.group(1)))
    for m in STARTCONV_RE.finditer(line):
        if m.group(2):
            d = dial_by_edid.get(m.group(2).lower())
            if d is not None:
                votes[d].add(target_fid(m.group(1)))
    stripped = _SAYTO_RE.sub(' ', line)
    for m in _SAY_RE.finditer(stripped):
        d = dial_by_edid.get(m.group(1).lower())
        if d is not None:
            votes[d].add(None)
