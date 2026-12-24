"""Greetings the actor's own script starts: an `evp` behind its check of the player's distance and the greeting's stage.

See: docs/commentary/tes5_import_package.md#a-greeting-waits-for-its-scripts-own-check
"""
import re
import struct

from ..base.conditions import papyrus_var_name
from ..base.obstacles import code_lines
from ..base.text_reader import get_formid, get_int, get_str

#: GetStage's CTDA function index, and the package types that greet: Find and Ambush.
_GET_STAGE, _GREETS = 58, (0, 9)

#: The player's reference, the only target of a greeting, and the GREETING topic.
_PLAYER, _GREETING = 0x14, 0xC8

#: A script `if` line and its body up to the next `endif`.
_IF_BLOCK = re.compile(r'^[ \t]*if\b([^\n]*)\n(.*?)^[ \t]*endif\b', re.I | re.M | re.S)
_NEAR = re.compile(r'\bplayer[ \t]*\.[ \t]*getdistance[ \t,]+\w+[ \t)]*<=?[ \t]*\d|\bgetdistance[ \t,]+player[ \t)]*<=?[ \t]*\d', re.I)
_STAGE = re.compile(r'\bgetstage[ \t,]+(\w+)[ \t)]*==[ \t]*(\d+)', re.I)
_EVP = re.compile(r'^[ \t]*(?:evp|evaluatepackage)\b', re.I | re.M)
_SET = re.compile(r'^[ \t]*set[ \t]+(\w+)[ \t]+to[ \t]+(-?\d+)[ \t]*$', re.I | re.M)


def _checks(text: str) -> dict:
    """{(quest EditorID, stage): (variable, value)} each near-the-player `evp` block of `text` leaves behind."""
    out = {}
    for test, body in _IF_BLOCK.findall('\n'.join(code_lines(text))):
        stage, mark = _STAGE.search(test), _SET.search(body)
        if stage and mark and _NEAR.search(test) and _EVP.search(body):
            out[stage[1].lower(), int(stage[2])] = (mark[1], int(mark[2]))
    return out


def _stage_gates(rec: dict) -> set:
    """{(raw quest FormID, stage)} of a package's `GetStage == N` conditions."""
    raws = (bytes.fromhex(get_str(rec, f'Condition[{i}].Raw')) for i in range(get_int(rec, 'ConditionCount', 0) or 0))
    return {(struct.unpack_from('<I', c, 12)[0], int(struct.unpack_from('<f', c, 4)[0]))
            for c in raws if c[0] >> 5 == 0 and struct.unpack_from('<H', c, 8)[0] == _GET_STAGE}


def greetings_after_a_check(by_type: dict) -> dict:
    """{package FormID: (the actor's reference, Papyrus variable, value)} for actors placed exactly once."""
    quests = {int(get_str(r, 'FormID'), 16): get_str(r, 'EditorID').lower() for r in by_type.get('QUST', [])}
    checks = {r.get('FormID'): _checks(get_str(r, 'SCTX') or '') for r in by_type.get('SCPT', [])}
    greets = {r.get('FormID'): r for r in by_type.get('PACK', []) if get_int(r, 'PKDT.Type', -1) in _GREETS
              and int(get_str(r, 'PTDT.Target') or '0', 16) == _PLAYER}
    placed = {}
    for ref in by_type.get('ACHR', []) + by_type.get('ACRE', []):
        placed.setdefault(ref.get('NAME'), []).append(get_formid(ref, 'FormID'))
    out = {}
    for actor in by_type.get('NPC_', []) + by_type.get('CREA', []):
        refs, own = placed.get(actor.get('FormID'), []), checks.get(actor.get('SCRI'))
        for i in range(get_int(actor, 'AIPackageCount', 0) or 0) if own and len(refs) == 1 else ():
            greet = greets.get(actor.get(f'AIPackage[{i}]'))
            for quest, stage in _stage_gates(greet) if greet else ():
                mark = own.get((quests.get(quest), stage))
                if mark:
                    out[get_formid(greet, 'FormID')] = (refs[0], papyrus_var_name(mark[0]), mark[1])
    return out


def _is_goodbye(info: dict) -> bool:
    """A line that ends the conversation (INFO DATA flag 1)."""
    return bool(get_int(info, 'DATA.Flags', 0) & 1)


def goodbye_greetings(by_type: dict) -> set:
    """FormIDs of the greeting packages gated on a stage whose own GREETING lines all end the conversation.

    See: docs/commentary/tes5_import_package.md#a-goodbye-greeting-is-given-once
    """
    ends, stays = set(), set()
    for info in by_type.get('INFO', []):
        if int(get_str(info, 'ParentDIAL') or '0', 16) == _GREETING:
            (ends if _is_goodbye(info) else stays).update(_stage_gates(info))
    return {get_formid(r, 'FormID') for r in by_type.get('PACK', []) if get_int(r, 'PKDT.Type', -1) in _GREETS
            and int(get_str(r, 'PTDT.Target') or '0', 16) == _PLAYER and _stage_gates(r) & (ends - stays)}
