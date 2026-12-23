"""Oblivion QUST -> Skyrim QUST conversion.

Everything the quest record needs and the dialogue pass does not: script
property collection (SCRO refs, declared names, well-known refs), stage
fragments and journal detection, objective texts, quest priorities, DNAM
flags, and the quest-state CTDAs the dialogue pass gates barks on.

The dependency runs one way -- dialogue reads `compute_quest_priorities`,
`quest_state_ctdas`, `has_quest_state_condition` and
`bark_choice_gate_bytes` from here; nothing here imports dialogue.

See: docs/commentary/tes5_import_quest.md#quest-conversion
"""

import itertools
import re
import struct

from script_convert.constants import STAGE_PACKAGE_ALIAS_SCRIPT
from script_convert.pipeline import build_vmad_quest_fragments
from ..base.constants import ENGINE_GLOBAL_FORMIDS
from ..base.conditions import (CTDA_OR, CTDA_RUN_ON_TARGET,
                                convert_ctda,
                                convert_ctda_list_with_strings,
                                convert_script_var_ctda)
from .converter import bind_script_properties
from .objective_text import short_objective
from ..packages.continue_in_combat_falloutnv import ecor_subrecord
from ..packages.hosts import host_record
from .quest_falloutnv import authored_objectives, has_authored_objectives
from ..base.text_reader import get_formid_index_offset, remap_formid
from ..base.vanilla_quests import engine_quest_edid
from ..record_types.world_falloutnv import is_fallout_source
from ..record_types.common import (
    get_formid,
    get_int,
    get_str,
    pack_formid_subrecord,
    pack_record,
    pack_string_subrecord,
    pack_subrecord,
    pack_uint8_subrecord,
    pack_uint32_subrecord,
)

#: QUST alias flags: it may stay empty; what fills it is a quest object.
ALIAS_OPTIONAL, ALIAS_QUEST_OBJECT = 0x02, 0x04
_PLAYER_FORMID = 0x14
_PLAYER_BASE_FID = 0x07


def _collect_scro_properties(rec: dict, fid_to_edid: dict, prefix: str = '') -> dict:
    """Extract SCRO FormID refs from a record (optionally a stage-log prefix)
    into VMAD property name -> remapped FormID."""
    from script_convert.constants import safe_property_name
    props = {}
    seen = set()
    i = 0
    while True:
        key = f'{prefix}SCRO[{i}]'
        fid_str = rec.get(key)
        if fid_str is None:
            break
        i += 1
        try:
            raw_fid = int(fid_str, 16)
        except (ValueError, TypeError):
            continue
        if raw_fid in (0, _PLAYER_BASE_FID, _PLAYER_FORMID):
            continue
        edid = fid_to_edid.get(raw_fid)
        if not edid:
            continue
        safe = safe_property_name(edid)
        if safe.lower() in seen:
            continue
        seen.add(safe.lower())
        if edid.lower() in ENGINE_GLOBAL_FORMIDS:
            props[safe] = ENGINE_GLOBAL_FORMIDS[edid.lower()]
            continue
        remapped = get_formid(rec, key)
        if remapped:
            props[safe] = remapped
    return props


def _collect_all_scro_properties(rec: dict, fid_to_edid: dict) -> dict:
    """Collect SCRO properties from record level and every stage log entry."""
    props = _collect_scro_properties(rec, fid_to_edid)
    stage_count = get_int(rec, 'StageCount')
    for i in range(stage_count):
        log_count = get_int(rec, f'Stage[{i}].LogCount')
        for j in range(log_count):
            for name, fid in _collect_scro_properties(
                    rec, fid_to_edid, prefix=f'Stage[{i}].Log[{j}].').items():
                props.setdefault(name, fid)
    return props


def _quest_well_known_refs(rec: dict, xref=None) -> dict:
    """{name: Papyrus type} of every property this quest's QF_ script
    declares. Best-effort: a converter failure yields {}.

    See: docs/commentary/tes5_import_quest.md#declared-properties-not-the-whole-registry
    """
    scripts = []
    record_script = get_str(rec, 'ResultScript')
    if record_script:
        scripts.append(record_script)
    for i in range(get_int(rec, 'StageCount')):
        log_count = get_int(rec, f'Stage[{i}].LogCount')
        if log_count:
            for j in range(log_count):
                src = get_str(rec, f'Stage[{i}].Log[{j}].ResultScript')
                if src.strip():
                    scripts.append(src)
        else:
            src = get_str(rec, f'Stage[{i}].ResultScript')
            if src.strip():
                scripts.append(src)
    if not scripts or xref is None:
        return {}

    from script_convert.converter import ScriptConverter
    conv = ScriptConverter(xref)
    for src in scripts:
        try:
            conv.convert_fragment(src, 'Quest')
        except Exception:
            continue
    return dict(conv._property_refs)


def _resolve_declared_properties(declared, well_known_props: dict = None) -> dict:
    """FormID bindings for the engine-hardcoded and synthesized names a QF_
    fragment declares. Names resolving to nothing are omitted, never
    bound to zero.

    See: docs/commentary/tes5_import_quest.md#declared-properties-not-the-whole-registry
    """
    out = {}
    for name in (declared or ()):
        low = name.lower()
        if low in ('player', 'playerref'):
            _dtype = (declared.get(name)
                      if isinstance(declared, dict) else None)
            out[name] = (_PLAYER_BASE_FID if _dtype == 'ActorBase'
                         else _PLAYER_FORMID)
        elif low in ENGINE_GLOBAL_FORMIDS:
            out[name] = ENGINE_GLOBAL_FORMIDS[low]
        elif well_known_props and name in well_known_props:
            out[name] = well_known_props[name]
    return out


def quest_stage_fragments(rec: dict) -> list:
    """List (stage_index, log_index) tuples that need a Papyrus fragment.

    A fragment is emitted for any stage log entry that has journal text or a
    result script — the PSC generator emits Fragment_Stage_NNNN_Item_N for each,
    and the VMAD fragment list must match exactly or the function never fires.
    """
    frags = []
    stage_count = get_int(rec, 'StageCount')
    for i in range(stage_count):
        stage_idx = get_int(rec, f'Stage[{i}].Index')
        log_count = get_int(rec, f'Stage[{i}].LogCount')
        if log_count > 0:
            for j in range(log_count):
                if (get_str(rec, f'Stage[{i}].Log[{j}].Text') or
                        get_str(rec, f'Stage[{i}].Log[{j}].ResultScript').strip()):
                    frags.append((stage_idx, j))
        elif (get_str(rec, f'Stage[{i}].Text') or
              get_str(rec, f'Stage[{i}].ResultScript').strip()):
            frags.append((stage_idx, 0))
    return frags


def stage_log_texts(rec: dict, i: int) -> list:
    """Stage `i`'s log texts in record order; all '' for an FO3/FNV source.

    See: docs/commentary/tes5_import_quest.md#fallout-stage-log-text
    """
    texts = [get_str(rec, f'Stage[{i}].Log[{j}].Text')
             for j in range(get_int(rec, f'Stage[{i}].LogCount'))]
    return [''] * len(texts) if is_fallout_source() else texts


def _quest_has_journal(rec: dict) -> bool:
    """True if any stage carries journal log text (the quest is a real,
    player-visible quest rather than a dialogue/control quest)."""
    for i in range(get_int(rec, 'StageCount')):
        if any(stage_log_texts(rec, i)) or get_str(rec, f'Stage[{i}].LogEntry'):
            return True
    return False


""" TES4 CTDA function indices used when resolving quest-target stage gates. """
_FUNC_GET_STAGE = 58
_FUNC_GET_STAGE_DONE = 59

_CTDA_OPS = {
    0x00: lambda a, b: a == b,
    0x20: lambda a, b: a != b,
    0x40: lambda a, b: a > b,
    0x60: lambda a, b: a >= b,
    0x80: lambda a, b: a < b,
    0xA0: lambda a, b: a <= b,
}


def _stage_gate_value(raw: bytes, stage_idx: int, quest_fid: 'int | None'):
    """True/False for a GetStage/GetStageDone on this quest at `stage_idx`, else None.

    `quest_fid` None treats every GetStage as this quest's.
    """
    func, param1, param2 = (struct.unpack_from('<H', raw, 8)[0],
                            *struct.unpack_from('<II', raw, 12))
    if func not in (_FUNC_GET_STAGE, _FUNC_GET_STAGE_DONE) or (
            quest_fid is not None and param1 != quest_fid):
        return None
    op = _CTDA_OPS.get(raw[0] & 0xE0)
    if op is None:
        return True
    value = (float(stage_idx) if func == _FUNC_GET_STAGE
             else float(stage_idx >= param2))
    return bool(op(value, struct.unpack_from('<f', raw, 4)[0]))


def _or_chained(raws: list) -> list:
    """`raws` as one OR group: OR flag on every entry but the last."""
    return [(bytes([r[0] | CTDA_OR]) if k < len(raws) - 1
             else bytes([r[0] & ~CTDA_OR])) + r[1:]
            for k, r in enumerate(raws)]


def target_runtime_conditions(raw_hexes: list, stage_idx: int,
                              quest_fid: 'int | None' = None) -> 'list | None':
    """The TES4 conditions this target still needs at runtime, or None if dead here.

    The quest's own stage gates are settled against `stage_idx`: an OR group
    one of them satisfies disappears, and a group left with nothing to test
    kills the target. Every other condition survives as raw 24-byte CTDAs.

    See: docs/commentary/tes5_import_quest.md#resolving-target-markers-per-stage
    """
    groups, current = [], []
    for raw_hex in raw_hexes:
        try:
            raw = bytes.fromhex(raw_hex)
        except ValueError:
            continue
        if len(raw) < 20:
            continue
        current.append((raw, _stage_gate_value(raw, stage_idx, quest_fid)))
        if not raw[0] & CTDA_OR:
            groups.append(current)
            current = []
    if current:
        groups.append(current)
    residue = []
    for group in groups:
        if any(value for _raw, value in group):
            continue
        runtime = [raw for raw, value in group if value is None]
        if not runtime:
            return None
        residue += _or_chained(runtime)
    return residue


def target_live_at_stage(raw_hexes: list, stage_idx: int) -> bool:
    """Could Oblivion have shown this target's marker at `stage_idx`?"""
    return target_runtime_conditions(raw_hexes, stage_idx) is not None


_QUEST_STATE_FUNCS = frozenset({56, 58, 59, 99})

_PLAYER_PROGRESS_FUNCS = frozenset({71, 73})

_VAR_STATE_FUNCS = frozenset({53, 79})

#: Conditions on WHERE THE SPEAKER IS (GetInCell): a greeting given only there offers its choices only there.
_SPEAKER_PLACE_FUNCS = frozenset({67})


def _inherited(func: int, on_target: bool, place: bool) -> bool:
    """Whether a revealer's condition on `func` joins the gate its choice inherits."""
    if func in _QUEST_STATE_FUNCS:
        return True
    if on_target:
        return func in _PLAYER_PROGRESS_FUNCS
    return place and func in _SPEAKER_PLACE_FUNCS


def _timed_only(pairs: list) -> list:
    """`pairs` with its last OR flag cleared, or [] when no condition is a timing one."""
    if not any(struct.unpack_from('<H', ctda, 8)[0] not in _SPEAKER_PLACE_FUNCS for ctda, _ in pairs):
        return []
    last, cis2 = pairs[-1]
    return pairs[:-1] + [(bytes([last[0] & ~CTDA_OR]) + last[1:], cis2)]


def has_quest_state_condition(rec: dict) -> bool:
    """True if `rec` has any quest-TIMING condition of its own (GetStage etc.)."""
    i = 0
    while True:
        raw_hex = rec.get(f'Condition[{i}].Raw')
        if raw_hex is None:
            return False
        i += 1
        if not raw_hex:
            continue
        try:
            raw = bytes.fromhex(raw_hex)
        except ValueError:
            continue
        if len(raw) >= 10 and struct.unpack_from('<H', raw, 8)[0] in \
                _QUEST_STATE_FUNCS:
            return True


def quest_state_ctdas(rec: dict, offset: int, script_vars: dict = None, place: bool = False) -> list:
    """Converted [(32-byte CTDA, cis2-or-None)] for just the TIMING
    conditions on `rec` -- the gates a promoted choice target must
    inherit. [] when the revealer has none. `place` adds where the speaker is.

    See: docs/commentary/tes5_import_quest.md#timing-ctdas-a-promoted-target-inherits
    """
    out = []
    i = 0
    while True:
        raw_hex = rec.get(f'Condition[{i}].Raw')
        if raw_hex is None:
            break
        i += 1
        if not raw_hex:
            continue
        try:
            raw = bytes.fromhex(raw_hex)
        except ValueError:
            continue
        if len(raw) < 10:
            continue
        func = struct.unpack_from('<H', raw, 8)[0]
        if func in _VAR_STATE_FUNCS:
            pair = convert_script_var_ctda(raw, script_vars or {}, offset)
            if pair is not None:
                out.append(pair)
            continue
        if not _inherited(func, bool(raw[0] & CTDA_RUN_ON_TARGET), place):
            continue
        try:
            ctda = convert_ctda(raw, offset)
        except (ValueError, struct.error):
            continue
        if ctda is not None:
            out.append((ctda, None))
    return _timed_only(out) if out else out


def _pack_gate_pair(pair) -> bytes:
    """One inherited (CTDA, cis2) gate condition as packed subrecords."""
    ctda, cis2 = pair
    out = pack_subrecord('CTDA', ctda)
    if cis2:
        out += pack_string_subrecord('CIS2', cis2)
    return out


def _any_reveal_path_is_ungated(revealer_gates: list) -> bool:
    """True when some revealer carries no conditions, so the bark is ungated."""
    return any(len(g) == 0 for g in revealer_gates)


def _or_chain(pairs: list) -> bytes:
    """`pairs` packed as one OR group: the OR flag on all but the last."""
    return b''.join(_pack_gate_pair((bytes([c[0] | CTDA_OR if i < len(pairs) - 1 else c[0] & ~CTDA_OR]) + c[1:], cis2))
                    for i, (c, cis2) in enumerate(pairs))


def _shared_and_rest(revealer_gates: list) -> tuple:
    """(conditions every revealer has, [each revealer's other conditions])."""
    shared = [p for p in revealer_gates[0] if all(p in g for g in revealer_gates[1:])]
    return shared, [[p for p in g if p not in shared] for g in revealer_gates]


#: Most OR groups a revealer gate may expand into; past it the first revealer's group stands.
MAX_GATE_CLAUSES = 16


def _or_groups(rests: list) -> list:
    """The OR groups whose AND equals "any revealer's rest holds" (one pick per rest, absorbed)."""
    groups = []
    for pick in itertools.product(*rests):
        group = tuple(dict.fromkeys(pick))
        if not any(set(g) <= set(group) for g in groups):
            groups = [g for g in groups if not set(group) <= set(g)] + [group]
        if len(groups) > MAX_GATE_CLAUSES:
            return None
    return groups


def bark_choice_gate_bytes(revealer_gates: list) -> bytes:
    """Packed CTDA bytes gating a bark on its revealers: any revealer's AND group may hold.

    Written as the shared conditions, then one OR group per pick across the revealers' other
    conditions (the exact product form). A revealer with nothing else needs only the shared ones.

    See: docs/commentary/tes5_import_quest.md#conditions-a-choice-target-inherits
    """
    if not revealer_gates or _any_reveal_path_is_ungated(revealer_gates):
        return b''
    first = b''.join(_pack_gate_pair(p) for p in revealer_gates[0])
    if len(revealer_gates) == 1 or any(c[0] & CTDA_OR for g in revealer_gates for c, _ in g):
        return first
    shared, rests = _shared_and_rest(revealer_gates)
    out = b''.join(_pack_gate_pair(p) for p in shared)
    if not all(rests):
        return out
    groups = _or_groups(rests)
    return first if groups is None else out + b''.join(_or_chain(g) for g in groups)


_QUEST_PRIORITY_OVERRIDE: dict = {}

#: DNAM.Priority is a U8 but the engine band is 0-100; it also arbitrates AI packages.
QUEST_PRIORITY_MAX = 100

#: QUST DNAM flag bits carried over from TES4 DATA.Flags.
QUST_START_GAME_ENABLED = 0x01
QUST_ALLOW_REPEATED_STAGES = 0x08
QUST_STARTS_ENABLED = 0x10
#: Ceiling for stage-less container quests; staged ones keep their authored priority.
ZERO_STAGE_TOP = 49


def compute_quest_priorities(by_type: dict) -> dict:
    """FormID -> effective dialogue-arbitration priority (0-100) for every
    QUST. Staged quests keep their authored TES4 priority; stage-less
    conversation containers above the ceiling are order-preservingly
    compressed beneath it.

    See: docs/commentary/tes5_import_quest.md#quest-priority-arbitration
    """
    quest_priority = {get_formid(r, 'FormID'): get_int(r, 'DATA.Priority')
                      for r in by_type.get('QUST', [])
                      if get_formid(r, 'FormID')}
    staged_quest_fids = {get_formid(r, 'FormID') for r in by_type.get('QUST', [])
                        if get_formid(r, 'FormID') and get_int(r, 'StageCount')}
    zero_stage_fids = [f for f in quest_priority if f not in staged_quest_fids]
    if staged_quest_fids and zero_stage_fids:
        over = sorted((f for f in zero_stage_fids
                       if quest_priority[f] > ZERO_STAGE_TOP),
                      key=lambda f: (quest_priority[f], f))
        if over:
            distinct = sorted({quest_priority[f] for f in over})
            base = max(0, ZERO_STAGE_TOP - len(distinct) + 1)
            slot = {v: min(ZERO_STAGE_TOP, base + i)
                    for i, v in enumerate(distinct)}
            for f in over:
                quest_priority[f] = slot[quest_priority[f]]
    for fid, p in quest_priority.items():
        quest_priority[fid] = max(0, min(QUEST_PRIORITY_MAX, p))
    _QUEST_PRIORITY_OVERRIDE.clear()
    _QUEST_PRIORITY_OVERRIDE.update(quest_priority)
    return quest_priority


def _quest_dnam(rec: dict) -> bytes:
    """QUST DNAM: flags, effective priority, and the journal quest type.

    See: docs/commentary/tes5_import_quest.md#quest-priority-arbitration
    """
    tes4_flags = get_int(rec, 'DATA.Flags')
    fid = get_formid(rec, 'FormID')
    priority = _QUEST_PRIORITY_OVERRIDE.get(fid, get_int(rec, 'DATA.Priority'))
    priority = max(0, min(QUEST_PRIORITY_MAX, priority))
    flags = tes4_flags & (QUST_START_GAME_ENABLED | QUST_ALLOW_REPEATED_STAGES)
    if flags & QUST_START_GAME_ENABLED:
        flags |= QUST_STARTS_ENABLED
    qtype = 8 if (_quest_has_journal(rec)
                  or has_authored_objectives(rec)) else 0
    return struct.pack('<HBBII', flags, priority, 0, 0, qtype)


_GAMEPAD_TEXT_RE = re.compile(
    r'left stick|right stick|d-pad|dpad|right trigger|left trigger'
    r'|\bpress [ABXY]\b|\bbumper\b|holding [ABXY]\b|pull the (right|left)',
    re.IGNORECASE)
_PC_TEXT_RE = re.compile(
    r'\bmouse\b|\bshift\b|\bspacebar\b|\bTAB\b|\bctrl\b|\bclick\b'
    r'|number key|&sUActn', re.IGNORECASE)


_CONTROL_TOKENS = {
    'sUActnForward':   'press W',
    'sUActnBack':      'press S',
    'sUActnSldleft':   'press A',
    'sUActnSldright':  'press D',
    'sUActnRun':       'hold Shift',
    'sUActnActivate':  'press E',
    'sUActnMenumode':  'press Tab',
    'sUActnRdyitem':   'press R',
    'sUActnUse':       'click the left mouse button',
    'sUActnBlock':     'click the right mouse button',
    'sUActnCast':      'click the right mouse button',
    'sUActnCrouch':    'press Ctrl',
    'sUActnJump':      'press Space',
}
_CONTROL_TOKEN_RE = re.compile(r'&(\w+);')


def _expand_control_tokens(text: str) -> str:
    """Replace Oblivion `&sUActnX;` control tokens with Skyrim PC key names."""
    if not text or '&' not in text:
        return text
    return _CONTROL_TOKEN_RE.sub(
        lambda m: _CONTROL_TOKENS.get(m.group(1), m.group(0)), text)


def pc_stage_texts(texts: list) -> list:
    """Drop console-only journal variants and expand PC control tokens.

    `texts` is the stage's log entries in record order (None/'' preserved so
    callers keep their QSDT pairing). Returns a list of the same length with
    gamepad-only entries blanked to None and `&sUActnX;` tokens resolved to
    Skyrim's default PC key names in whatever survives.
    """
    real = [(i, t) for i, t in enumerate(texts) if t]
    if len(real) >= 2:
        pad = [i for i, t in real
               if _GAMEPAD_TEXT_RE.search(t) and not _PC_TEXT_RE.search(t)]
        pc = [i for i, t in real if _PC_TEXT_RE.search(t)]
        if pad and pc:
            texts = [None if i in pad else t for i, t in enumerate(texts)]
    return [_expand_control_tokens(t) if t else t for t in texts]


def quest_objective_texts(rec: dict, script_vars: dict = None) -> list:
    """Objective (stage_index, short text) pairs, in written order.

    Must stay identical to what convert_QUST emits -- the override
    builder rebuilds this same run for a translation plugin.

    See: docs/commentary/tes5_import_quest.md#stage-journal-text
    """
    out = []
    seen_stages = set()
    for i in range(get_int(rec, 'StageCount')):
        stage_idx = get_int(rec, f'Stage[{i}].Index')
        if stage_idx in seen_stages:
            continue
        txt = stage_objective_text(rec, i, script_vars)
        if not txt:
            continue
        seen_stages.add(stage_idx)
        out.append(short_objective(txt))
    return out


#: Script variables the plugin assigns; None until set_assigned_var_names().
_ASSIGNED_VAR_NAMES = None


def set_assigned_var_names(names) -> None:
    """Install the plugin's assigned-variable names for objective gating."""
    global _ASSIGNED_VAR_NAMES
    _ASSIGNED_VAR_NAMES = frozenset(names) if names is not None else None


def stage_objective_text(rec: dict, i: int, script_vars: dict = None) -> str:
    """The journal line stage `i` shows the player, or '' if it shows none.

    An entry whose conditions cannot pass is not the stage's objective: a
    quest's developer-only entries are gated on a script variable it never
    sets, so they would otherwise become HUD objectives.

    See: docs/commentary/tes5_import_quest.md#stage-log-entry-conditions
    """
    log_count = get_int(rec, f'Stage[{i}].LogCount')
    if log_count <= 0:
        return get_str(rec, f'Stage[{i}].LogEntry')
    texts = pc_stage_texts(stage_log_texts(rec, i))
    for j, text in enumerate(texts):
        if text and not _gate_cannot_pass(rec, i, j, script_vars or {}):
            return text
    return ''


def _gate_cannot_pass(rec: dict, i: int, j: int, script_vars: dict) -> bool:
    """True when entry (i, j) tests a script variable nothing ever sets.

    Such a variable holds its 0 default forever, so a `== nonzero` test on one
    can never pass -- that is how Oblivion hides a developer entry. The journal
    line itself is gated by the CTDA we now write; this stops the entry ALSO
    minting a HUD objective, which carries no condition of its own.

    See: docs/commentary/tes5_import_quest.md#stage-log-entry-conditions
    """
    k = 0
    while True:
        raw_hex = rec.get(f'Stage[{i}].Log[{j}].Condition[{k}].Raw')
        if raw_hex is None:
            return False
        k += 1
        try:
            raw = bytes.fromhex(raw_hex)
        except ValueError:
            return False
        if len(raw) < 20 or struct.unpack_from('<H', raw, 8)[0] not in \
                _VAR_STATE_FUNCS:
            continue
        param1 = struct.unpack_from('<I', raw, 12)[0] & 0x00FFFFFF
        param2 = struct.unpack_from('<I', raw, 16)[0]
        if _ASSIGNED_VAR_NAMES is None:
            return False
        name = script_vars.get(param1, {}).get(param2)
        if name and name.lower() in _ASSIGNED_VAR_NAMES:
            continue
        if (raw[0] & 0xE0) == 0x00 and struct.unpack_from('<f', raw, 4)[0]:
            return True
    return False


def _quest_vmad_properties(rec, edid, fid_to_edid, well_known_props,
                           unlock_plan, unlock_globals, xref) -> dict:
    """VMAD property name -> FormID for a quest's QF_ fragment script.

    See: docs/commentary/tes5_import_quest.md#vmad-property-binding
    """
    prop_vals = (_collect_all_scro_properties(rec, fid_to_edid)
                 if fid_to_edid else {})
    declared = _quest_well_known_refs(rec, xref)
    for name, fid in _resolve_declared_properties(
            declared, well_known_props).items():
        if name.lower() in ('player', 'playerref'):
            _drop_case_variants(prop_vals, name)
            prop_vals[name] = fid
        elif name.lower() in ENGINE_GLOBAL_FORMIDS:
            prop_vals.setdefault(name, fid)
        else:
            prop_vals[name] = fid
    if xref is not None:
        _bind_placed_references(prop_vals, declared, xref)
        _bind_unnamed(prop_vals, declared, xref, well_known_props)
    if unlock_plan and unlock_globals:
        ql = edid.lower()
        for (qkey, _stage), gnames in unlock_plan['stage_reveals'].items():
            if qkey != ql:
                continue
            for n in gnames:
                if n in unlock_globals:
                    prop_vals[n] = unlock_globals[n]
    return prop_vals


def _bind_unnamed(prop_vals: dict, declared: dict, xref, well_known_props) -> None:
    """Bind each declared property no SCRO named (a `pme` effect's shader) by its EditorID, as INFO scripts do.

    See: docs/commentary/tes5_import_quest.md#vmad-property-binding
    """
    have = {k.lower() for k in prop_vals}
    missing = {n: t for n, t in declared.items() if n.lower() not in have}
    prop_vals.update(bind_script_properties(missing, xref, well_known_props))


def _drop_case_variants(prop_vals: dict, name: str) -> None:
    """Remove other-cased spellings of *name* so the canonical one binds."""
    for k in [k for k in prop_vals
              if k.lower() == name.lower() and k != name]:
        del prop_vals[k]


def _bind_placed_references(prop_vals: dict, declared: dict, xref) -> None:
    """Rebind reference-typed properties from an actor BASE to its placed ref.

    See: docs/commentary/tes5_import_quest.md#vmad-property-binding
    """
    from script_convert.constants import wants_placed_reference
    offset = get_formid_index_offset()
    for name, ptype in declared.items():
        if not wants_placed_reference(ptype):
            continue
        if name.lower() in ('player', 'playerref'):
            continue
        raw_hex = xref.edid_to_formid.get(name.lower(), '')
        if not raw_hex or xref.record_type.get(raw_hex, '') not in (
                'NPC_', 'CREA', 'ACTI', 'LIGH'):
            continue
        ref_hex = xref.unique_placed_ref(raw_hex)
        if not ref_hex:
            continue
        try:
            fid = remap_formid(int(ref_hex, 16), offset)
        except ValueError:
            continue
        _drop_case_variants(prop_vals, name)
        prop_vals[name] = fid


def _stage_log_entry(rec: dict, i: int, j: int, text: str,
                     script_vars: dict) -> bytes:
    """QSDT [CTDA/CIS2] [CNAM] for ONE stage log entry.

    The entry's own conditions decide whether its text displays.

    See: docs/commentary/tes5_import_quest.md#stage-log-entry-conditions
    """
    subs = pack_uint8_subrecord(
        'QSDT', get_int(rec, f'Stage[{i}].Log[{j}].Flags') & 0x03)
    for ctda, cis2 in convert_ctda_list_with_strings(
            rec, script_vars, prefix=f'Stage[{i}].Log[{j}].'):
        subs += pack_subrecord('CTDA', ctda)
        if cis2:
            subs += pack_string_subrecord('CIS2', cis2)
    if text:
        subs += pack_string_subrecord('CNAM', text)
    return subs


def _quest_stages(rec: dict, stage_count: int,
                  script_vars: dict = None) -> bytes:
    """INDX plus a log-entry run for every stage, journal text included.

    See: docs/commentary/tes5_import_quest.md#stage-log-entry-conditions
    """
    subs = b''
    for i in range(stage_count):
        subs += pack_subrecord('INDX', struct.pack(
            '<HBB', get_int(rec, f'Stage[{i}].Index'), 0, 0))
        log_count = get_int(rec, f'Stage[{i}].LogCount')
        if log_count > 0:
            stage_texts = pc_stage_texts(stage_log_texts(rec, i))
            for j in range(log_count):
                subs += _stage_log_entry(rec, i, j, stage_texts[j],
                                         script_vars or {})
        else:
            complete = get_int(rec, f'Stage[{i}].CompleteQuest')
            subs += pack_uint8_subrecord('QSDT', 0x01 if complete else 0)
            txt = get_str(rec, f'Stage[{i}].LogEntry')
            if txt:
                subs += pack_string_subrecord('CNAM', txt)
    return subs


def quest_targets(rec: dict) -> tuple:
    """(alias_by_fid, [(alias_id, tes4_flags, [raw ctda hex])]) from QSTA."""
    alias_by_fid, targets, t = {}, [], 0
    while f'Target[{t}].FormID' in rec:
        tfid = get_formid(rec, f'Target[{t}].FormID')
        if tfid:
            alias_id = alias_by_fid.setdefault(tfid, len(alias_by_fid))
            raws, k = [], 0
            while rec.get(f'Target[{t}].Condition[{k}].Raw') is not None:
                raws.append(rec[f'Target[{t}].Condition[{k}].Raw'])
                k += 1
            targets.append((alias_id, get_int(rec, f'Target[{t}].Flags') & 0x01,
                            raws))
        t += 1
    return alias_by_fid, targets


def _on_player(ctda: bytes) -> bytes:
    """A subject-run CTDA retargeted onto PlayerRef."""
    if struct.unpack_from('<I', ctda, 20)[0]:
        return ctda
    return ctda[:20] + struct.pack('<II', 2, _PLAYER_FORMID) + ctda[28:]


def _target_ctdas(residue: list, script_vars: dict) -> bytes:
    """CTDA [CIS2] run for one objective target's runtime conditions."""
    cond = {f'Condition[{k}].Raw': raw.hex() for k, raw in enumerate(residue)}
    subs = b''
    for ctda, cis2 in convert_ctda_list_with_strings(cond, script_vars):
        subs += pack_subrecord('CTDA', _on_player(ctda))
        if cis2:
            subs += pack_string_subrecord('CIS2', cis2)
    return subs


def _objective_targets(targets: list, stage_idx: int, quest_fid: int,
                       script_vars: dict) -> bytes:
    """QSTA [CTDA...] for every target live at `stage_idx`, once per distinct gate."""
    subs = b''
    seen, always = set(), set()
    for alias_id, tflags, raws in targets:
        residue = target_runtime_conditions(raws, stage_idx, quest_fid)
        key = (alias_id, tuple(residue or ()))
        if residue is None or alias_id in always or key in seen:
            continue
        seen.add(key)
        if not residue:
            always.add(alias_id)
        subs += pack_subrecord('QSTA', struct.pack('<iB3x', alias_id, tflags))
        subs += _target_ctdas(residue, script_vars)
    return subs


def quest_objectives(rec: dict, targets: list, script_vars: dict = None) -> bytes:
    """One QOBJ per journal-bearing stage, carrying the targets live there.

    See: docs/commentary/tes5_import_quest.md#quest-targets-become-per-objective-aliases
    """
    subs = b''
    seen_stages = set()
    quest_fid = int(rec.get('FormID') or '0', 16)
    for i in range(get_int(rec, 'StageCount')):
        stage_idx = get_int(rec, f'Stage[{i}].Index')
        if stage_idx in seen_stages:
            continue
        txt = stage_objective_text(rec, i, script_vars)
        if not txt:
            continue
        seen_stages.add(stage_idx)
        subs += pack_subrecord('QOBJ', struct.pack('<H', stage_idx))
        subs += pack_uint32_subrecord('FNAM', 0)
        subs += pack_string_subrecord('NNAM', short_objective(txt))
        subs += _objective_targets(targets, stage_idx, quest_fid,
                                   script_vars or {})
    return subs


def _quest_alias_packages(pack_plan, qfid: int, alias_by_fid: dict) -> dict:
    """alias_id -> [PACK FormID]; PACK reads back these same indices.

    See: docs/commentary/tes5_import_quest.md#package-aliases
    """
    alias_packages = {}
    if pack_plan is None:
        return alias_packages
    for ref_fid, alias_id in pack_plan.assign_aliases(qfid, alias_by_fid):
        pkgs = pack_plan.packages_for_alias(qfid, ref_fid)
        if pkgs:
            alias_packages[alias_id] = pkgs
    for ref_fid, alias_id in alias_by_fid.items():
        pkgs = pack_plan.packages_for_alias(qfid, ref_fid)
        if pkgs and alias_id not in alias_packages:
            alias_packages[alias_id] = pkgs
    return alias_packages


def quest_aliases(alias_by_fid: dict, alias_packages: dict,
                   fid_to_edid: dict, qfid: int = 0) -> bytes:
    """Forced-reference aliases: ALST ALID FNAM ALFR [ECOR] [ALPC...] VTCK ALED.

    `qfid` keys an alias's combat override list (continue_in_combat_falloutnv).
    See: docs/commentary/tes5_import_quest.md#forced-reference-alias-layout
    """
    subs = b''
    for tfid, alias_id in sorted(alias_by_fid.items(), key=lambda kv: kv[1]):
        subs += pack_uint32_subrecord('ALST', alias_id)
        subs += pack_string_subrecord('ALID', _alias_name(tfid, alias_id,
                                                          fid_to_edid))
        subs += pack_uint32_subrecord('FNAM', 0x00000292)
        subs += pack_formid_subrecord('ALFR', tfid)
        subs += ecor_subrecord((qfid, tfid), alias_packages.get(alias_id, ()))
        for pfid in alias_packages.get(alias_id, ()):
            subs += pack_formid_subrecord('ALPC', pfid)
        subs += pack_formid_subrecord('VTCK', 0)
        subs += pack_subrecord('ALED', b'')
    return subs


def package_host(pack_plan, fid_to_edid: dict) -> bytes:
    """The QUST hosting every actor's package alias.

    See: docs/commentary/tes5_import_package.md#package-hosts
    """
    host_fid = pack_plan.hosts.host
    alias_by_fid = {}
    alias_packages = _quest_alias_packages(pack_plan, host_fid, alias_by_fid)
    sources = {alias_id: sorted({pack_plan.source_quest[p] for p in pkgs if p in pack_plan.source_quest})
               for alias_id, pkgs in alias_packages.items()}
    return host_record(host_fid, sources, len(alias_by_fid),
                       quest_aliases(alias_by_fid, alias_packages, fid_to_edid, host_fid))


def convert_QUST(rec: dict, fid_to_edid: dict = None,
                 well_known_props: dict = None,
                 unlock_plan: dict = None,
                 unlock_globals: dict = None,
                 pack_plan=None, xref=None,
                 script_vars: dict = None) -> bytes:
    """QUST -> Quest conversion (the original quest, not the synthetic one).

    Order: EDID [VMAD] FULL DNAM NEXT [stages] [objectives] ANAM [aliases].
    unlock_plan/unlock_globals bind the AddTopic unlock GLOB properties for
    stage result scripts that reveal topics; script_vars names the quest
    variables authored objective targets are gated on. Objectives convert
    first, so authored targets take their alias ids before packages do.

    See: docs/commentary/tes5_import_quest.md#quest-conversion
    """
    edid = get_str(rec, 'EditorID')
    qfid = get_formid(rec, 'FormID')
    alias_by_fid, targets = quest_targets(rec)
    objectives = (authored_objectives(rec, alias_by_fid, script_vars or {},
                                      get_formid_index_offset())
                  if has_authored_objectives(rec)
                  else quest_objectives(rec, targets, script_vars))
    alias_packages = _quest_alias_packages(pack_plan, qfid, alias_by_fid)

    subs = pack_string_subrecord('EDID', engine_quest_edid(edid)) if edid else b''
    subs += _quest_vmad(rec, edid, alias_packages, (fid_to_edid, well_known_props, unlock_plan,
                                                    unlock_globals, xref))
    full = get_str(rec, 'FULL')
    if full:
        subs += pack_string_subrecord('FULL', full)
    subs += pack_subrecord('DNAM', _quest_dnam(rec))
    subs += pack_subrecord('NEXT', b'')
    subs += _quest_stages(rec, get_int(rec, 'StageCount'), script_vars)
    subs += objectives
    kept = get_str(rec, 'KeptItemAlias')
    subs += pack_uint32_subrecord('ANAM', len(alias_by_fid) + bool(kept))
    subs += quest_aliases(alias_by_fid, alias_packages, fid_to_edid, qfid)
    subs += _kept_item_alias(kept, len(alias_by_fid)) if kept else b''
    return pack_record('QUST', qfid, get_int(rec, 'RecordFlags'), subs)


def _kept_item_alias(name: str, alias_id: int) -> bytes:
    """An empty alias a script fills with an item: a quest object, which can't be dropped or sold."""
    return (pack_uint32_subrecord('ALST', alias_id) + pack_string_subrecord('ALID', name)
            + pack_uint32_subrecord('FNAM', ALIAS_OPTIONAL | ALIAS_QUEST_OBJECT)
            + pack_formid_subrecord('VTCK', 0) + pack_subrecord('ALED', b''))


def _quest_vmad(rec: dict, edid: str, alias_packages: dict, prop_args: tuple) -> bytes:
    """The VMAD subrecord: stage fragments, attached quest script, package-alias scripts; b'' if none.

    `prop_args` is `_quest_vmad_properties`'s (fid_to_edid, well_known_props,
    unlock_plan, unlock_globals, xref). Imports object_scripts here: it reaches
    this module through overrides.builder.
    See: docs/commentary/script_convert.md#setstage-re-evaluates-alias-packages
    """
    from ..base.object_scripts import authored_vmad, get_quest_script
    authored = authored_vmad(rec, quest=True)
    if authored:
        return authored
    qfid = get_formid(rec, 'FormID')
    stage_frags = quest_stage_fragments(rec)
    attached = get_quest_script(qfid)
    if not ((stage_frags or attached or alias_packages) and edid):
        return b''
    prop_vals = _quest_vmad_properties(rec, edid, *prop_args)
    alias_scripts = [(alias_id, [(STAGE_PACKAGE_ALIAS_SCRIPT, {})]) for alias_id in sorted(alias_packages)]
    return pack_subrecord('VMAD', build_vmad_quest_fragments(
        edid, stage_frags, property_values=prop_vals or None, attached_script=attached,
        alias_scripts=alias_scripts, quest_fid=qfid))


def _alias_name(ref_fid: int, alias_id: int, fid_to_edid: dict) -> str:
    """Stable, readable alias name.

    Papyrus property bindings and ALPC links resolve by index, but a name that
    tracks the reference makes the output legible in the CK/SSEEdit.  The player
    alias is named 'Player' because that is what every vanilla quest calls it.
    """
    if ref_fid == 0x00000014:
        return 'Player'
    edid = (fid_to_edid or {}).get(ref_fid, '')
    if edid:
        return edid[:32]
    return f'TES4Target{alias_id:02d}'
