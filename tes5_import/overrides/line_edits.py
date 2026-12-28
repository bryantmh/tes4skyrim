"""A plugin's edits of a master's dialogue line or package: conditions, flags and choices, put into the converted record.

The converted record holds more than the authored one: gates on its quest, its voice and its topic. So an edit is applied as
a difference: what the author took out goes, what the author put in is added, the rest stays.

See: docs/commentary/tes5_import_override.md#edited-lines-conditions
"""

import struct

from ..base.cell_family import or_groups
from ..base.conditions import (FUNC_GET_IN_FACTION, FUNC_GET_IS_ID, FUNC_GET_IS_VOICE_TYPE, has_audience_condition,
                               order_condition_groups)
from ..base.text_reader import get_int
from ..base.writer import RECORD_HEADER_SIZE, pack_subrecord
from ..dialogue.converter import ENAM_COMPATIBLE_MASK, choice_fids, line_condition_pairs, unspoken_topic
from ..packages.converter import authored_condition_pairs
from .builder import join_subrecords, split_subrecords

#: The export keys applied here, by record type.
EDIT_KEYS = {'INFO': frozenset({'Condition[]', 'DATA.Flags', 'Choice[]'}), 'PACK': frozenset({'Condition[]'})}

#: The conditions a converted line may carry on who says it, which its authored conditions replace.
_SPEAKER_TESTS = {FUNC_GET_IS_ID, FUNC_GET_IS_VOICE_TYPE, FUNC_GET_IN_FACTION}

#: The subrecords that follow a record's conditions, by record type.
_AFTER_CONDITIONS = {'INFO': {b'RNAM', b'ANAM', b'ONAM'}, 'PACK': {b'IDLF', b'CNAM', b'QNAM', b'PKCU'}}

#: The subrecord a package's inputs and procedure tree begin with, whose conditions are the tree's.
_TREE_START = b'PKCU'


def _speaker_tests(group: tuple) -> bool:
    """Whether every condition of an OR group tests who speaks."""
    return all(struct.unpack_from('<H', ctda, 8)[0] in _SPEAKER_TESTS for ctda, _extra in group)


def _groups(pairs: list) -> list:
    """The OR groups of (CTDA, trailing subrecords) pairs, comparable."""
    return [tuple(group) for group in or_groups(pairs)]


def edited_conditions(held: list, authored: list, before: list, renames: bool) -> list:
    """The condition pairs of a converted line: `held`, less the groups of `before` that `authored` lacks, plus those
    `authored` adds. With `renames` a new speaker test also takes out the gates the master's conversion had put on who
    speaks."""
    old, new = _groups(before), _groups(authored)
    added = [group for group in new if group not in old]
    removed = [group for group in old if group not in new]
    speakers = renames and any(_speaker_tests(group) for group in added + removed)
    kept = [group for group in _groups(held)
            if group not in removed and not (speakers and group not in old and _speaker_tests(group))]
    return order_condition_groups([pair for group in kept + [g for g in added if g not in kept] for pair in group])


def _held_conditions(subs: list, sig_name: str) -> tuple:
    """(the record's condition pairs, the other subrecords, where the conditions belong among those)."""
    pairs, rest, at = [], [], None
    tree = next((i for i, (sig, _p) in enumerate(subs) if sig == _TREE_START), len(subs))
    for sig, payload in subs[:tree]:
        if sig == b'CTDA':
            at = len(rest) if at is None else at
            pairs.append((payload, b''))
        elif sig in (b'CIS1', b'CIS2') and pairs:
            pairs[-1] = (pairs[-1][0], pairs[-1][1] + pack_subrecord(sig.decode('ascii'), payload))
        else:
            rest.append((sig, payload))
    rest += subs[tree:]
    if at is None:
        at = next((i for i, (sig, _p) in enumerate(rest) if sig in _AFTER_CONDITIONS[sig_name]), len(rest))
    return pairs, rest, at


def _with_choices(subs: list, rec: dict, master_rec: dict) -> list:
    """The line's choice links with the author's added and dropped; as they are when they lead on by themselves."""
    held = [struct.unpack('<I', p)[0] for sig, p in subs if sig == b'TCLT']
    before = choice_fids(master_rec)
    if not set(held) <= set(before):
        return subs
    dropped = set(before) - set(held)
    links = [(b'TCLT', struct.pack('<I', fid)) for fid in choice_fids(rec)
             if fid and fid not in dropped and not unspoken_topic(fid)]
    at = next(i for i, (sig, _p) in enumerate(subs) if sig == b'CNAM') + 1
    rest = [sub for sub in subs if sub[0] != b'TCLT']
    return rest[:at] + links + rest[at:]


def _with_flags(subs: list, rec: dict, master_rec: dict) -> list:
    """The line's flags with those the author switched switched too."""
    switched = (get_int(rec, 'DATA.Flags') ^ get_int(master_rec, 'DATA.Flags')) & ENAM_COMPATIBLE_MASK
    return [(sig, struct.pack('<H', struct.unpack_from('<H', p)[0] ^ switched) + p[2:] if sig == b'ENAM' else p)
            for sig, p in subs]


def _with_conditions(subs: list, sig_name: str, before: list, authored: list, renames: bool) -> list:
    """The record's subrecords with its conditions edited as from `before` to `authored`."""
    held, rest, at = _held_conditions(subs, sig_name)
    pairs = edited_conditions(held, authored, before, renames)
    packed = b''.join(pack_subrecord('CTDA', ctda) + extra for ctda, extra in pairs)
    return rest[:at] + split_subrecords(bytes(RECORD_HEADER_SIZE) + packed) + rest[at:]


def with_edits(record: bytes, rec: dict, master_rec: dict, changes, script_vars: dict, gates=((), ())) -> bytes:
    """A converted INFO or PACK `record` with the `changes` among EDIT_KEYS from `master_rec` to `rec` applied; `gates`:
    the condition pairs the line's quest put on it before the edit, and after."""
    subs = split_subrecords(record)
    if rec['Signature'] == 'PACK':
        subs = _with_conditions(subs, 'PACK', authored_condition_pairs(master_rec, script_vars),
                                authored_condition_pairs(rec, script_vars), False)
        return join_subrecords(record[:RECORD_HEADER_SIZE], subs)
    if 'DATA.Flags' in changes:
        subs = _with_flags(subs, rec, master_rec)
    if 'Choice[]' in changes:
        subs = _with_choices(subs, rec, master_rec)
    if 'Condition[]' in changes:
        renames = has_audience_condition(rec) or any(_speaker_tests(group) for group in _groups(gates[1]))
        subs = _with_conditions(subs, 'INFO', [*gates[0], *line_condition_pairs(master_rec, script_vars)],
                                [*gates[1], *line_condition_pairs(rec, script_vars)], renames)
    return join_subrecords(record[:RECORD_HEADER_SIZE], subs)
