"""A quest's poll stands aside while a result of that quest hands a placed reference work the same poll can take back.

See: docs/commentary/script_convert.md#a-quest-poll-stands-aside-for-its-results
"""
import re

from script_convert.constants import papyrus_script_name, safe_property_name
from script_convert.evp_window import owner_script
from script_convert.poll_wake import gamemode_code

#: The function of a contesting quest script that waits out its running pass and holds off the next.
STAND_ASIDE = 'TES4_StandAside'
#: Real seconds the quest's poll stays away: the reference's own poll passes every 0.1.
_ASIDE_SECS = '1.0'
#: `set Owner.variable to` in TES4 source.
_REMOTE_SET = re.compile(r'\bset\s+(\w+)\.(\w+)\s+to\b', re.I)
#: A Papyrus write to a variable of the script a property runs.
_PROP_WRITE = re.compile(r'^(?P<pad>\s*)(?P<prop>\w+)\.(?P<var>\w+) = ')


def contested_writes(scripts: list, xref) -> dict:
    """(placed reference's property, variable), lowercase -> the quest scripts whose GameMode sets it.

    Only a variable that the reference's own GameMode names counts.
    """
    quests = {scri.upper() for fid, scri in xref.record_scri.items() if xref.record_type.get(fid) == 'QUST'}
    code = {rec.get('FormID', '').upper(): gamemode_code(rec) for rec in scripts}
    out = {}
    for quest in quests & set(code):
        for owner, var in _REMOTE_SET.findall(code[quest]):
            ref = xref.edid_to_formid.get(owner.lower(), '')
            own = code.get(owner_script(xref, ref), '') if ref in xref.record_base else ''
            if re.search(rf'\b{var}\b', own, re.I):
                out.setdefault((safe_property_name(owner).lower(), var.lower()), set()).add(
                    papyrus_script_name(xref.script_formid_to_edid[quest]))
    return out


def hand_over(lines: list, xref, quest_fid: str, quest: str) -> list:
    """A result script's `lines`, its quest's poll told to stand aside before the first contested write.

    `quest_fid` is the quest the result belongs to and `quest` the Papyrus expression that gives it.
    """
    edid = xref.script_formid_to_edid.get(xref.record_scri.get(quest_fid, '').upper(), '')
    script = papyrus_script_name(edid) if edid else ''
    for at, line in enumerate(lines):
        write = _PROP_WRITE.match(line)
        if write and script in xref.contested_writes.get((write['prop'].lower(), write['var'].lower()), ()):
            return [*lines[:at], f"{write['pad']}(({quest}) as {script}).{STAND_ASIDE}()", *lines[at:]]
    return lines


def _contests(conv) -> bool:
    """Whether this script is a quest's that sets a contested variable in its GameMode."""
    name = papyrus_script_name(conv.sc.edid)
    return bool(conv.xref) and any(name in scripts for scripts in conv.xref.contested_writes.values())


def aside_waits(conv) -> list:
    """The condition under which a contesting quest's poll skips its pass."""
    since = 'TES4_passNow - TES4_asideAt'
    return [f'(TES4_asideAt > 0.0 && {since} >= 0.0 && {since} < {_ASIDE_SECS})'] if _contests(conv) else []


def aside_function(conv) -> list:
    """The stand-aside function of a contesting quest script; it waits for a running pass 1 s at most."""
    if not _contests(conv):
        return []
    now = '  TES4_asideAt = Utility.GetCurrentRealTime()'
    return ['', 'Float TES4_asideAt = 0.0', '', f'Function {STAND_ASIDE}()', '  Int TES4_tries = 0', now,
            '  While TES4_PassAt > 0.0 && TES4_tries < 100', '    Utility.WaitMenuMode(0.01)', '    TES4_tries += 1',
            '  EndWhile', now, 'EndFunction']
