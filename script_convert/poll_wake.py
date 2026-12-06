"""A variable an event writes wakes the poll of the one placed reference whose GameMode reads it.

TES4 ran every GameMode block each frame, so a state another script held for a
moment was seen; a converted poll passes on a timer and can miss it.
See: docs/commentary/script_convert.md#watched-writes-wake-the-reader
"""
import re

from script_convert.constants import papyrus_script_name, safe_property_name
from script_convert.evp_window import owner_script
from tes5_import.base.text_reader import unescape_value

#: A TES4 GameMode block, header to `end`.
_GAMEMODE = re.compile(r'^\s*begin\s+gamemode\b(.*?)^\s*end\b', re.I | re.M | re.S)
#: `Owner.variable` in TES4 source.
_REMOTE = re.compile(r'\b([A-Za-z_]\w*)\.([A-Za-z_]\w*)\b')
#: A Papyrus Event or Function header; group 1 is the name.
_HEAD = re.compile(r'^\s*(?:\w+\s+)?(?:Event|Function)\s+(\w+)', re.I)
#: A plain Papyrus write to a variable of the script.
_WRITE = re.compile(r'^(?P<pad>\s*)(?P<var>\w+) = ')


def _gamemode_reads(source: str) -> set:
    """`(owner, variable)` names, lowercase, that the GameMode blocks of a TES4 script read."""
    reads = set()
    for block in _GAMEMODE.findall(source):
        code = '\n'.join(line.split(';', 1)[0] for line in block.splitlines())
        reads.update((a.lower(), b.lower()) for a, b in _REMOTE.findall(code))
    return reads


def _carriers(xref) -> dict:
    """Script FormID -> EditorID of the one named placed reference that runs it; scripts with more are left out."""
    holders = {}
    for fid, scri in xref.record_scri.items():
        holders.setdefault(scri.upper(), []).append(fid)
    out = {}
    for scri, bases in holders.items():
        refs = [ref for base in bases for ref in xref.placed_refs(base)]
        if len(refs) == 1 and xref.formid_to_edid.get(refs[0]):
            out[scri] = xref.formid_to_edid[refs[0]]
    return out


def watched_reads(scripts: list, xref) -> dict:
    """(owner script EditorID, variable), lowercase -> {(carrier EditorID, reader Papyrus script)}.

    A reader counts when one named placed reference runs it and its GameMode
    reads the variable through a reference or quest whose script declares it.
    """
    carriers = _carriers(xref)
    out = {}
    for rec in scripts:
        carrier = carriers.get(rec.get('FormID', '').upper())
        if not carrier:
            continue
        reader = papyrus_script_name(rec.get('EditorID', ''))
        for owner, var in _gamemode_reads(unescape_value(rec.get('SCTX', ''))):
            script = xref.script_formid_to_edid.get(
                owner_script(xref, xref.edid_to_formid.get(owner, '')), '').lower()
            if var in xref.script_all_vars.get(script, {}):
                out.setdefault((script, var), set()).add((carrier, reader))
    return out


def is_reader(conv) -> bool:
    """Whether another script's events wake this script's poll."""
    name = papyrus_script_name(conv.sc.edid)
    return any(name == reader for readers in conv.xref.watched_reads.values() for _, reader in readers)


def wake_parts(conv) -> tuple:
    """(pass start, pass end, script-level) lines a woken reader's poll adds; empty for any other script.

    A wake that lands while a pass runs makes that pass, once done, start the
    next at once: the running pass may have read the variable before it changed.
    """
    if not is_reader(conv):
        return [], [], []
    again = ['  If TES4_WakeAgain', '    TES4_WakeAgain = False', '    RegisterForSingleUpdate(0.0)', '  EndIf']
    wake = ['Bool TES4_WakeAgain = False', '', 'Function TES4_Wake()', '  If TES4_PassAt > 0.0',
            '    TES4_WakeAgain = True', '  Else', '    RegisterForSingleUpdate(0.0)', '  EndIf', 'EndFunction', '']
    return ['  TES4_WakeAgain = False'], again, wake


def wake_readers(lines: list, conv, extends: str) -> list:
    """`lines` with each event write of a watched variable followed by a wake of each poll that reads it.

    Writes inside the script's own poll (OnUpdate) are left alone, and so is a
    reader the script's own source never names: only a named reference gets bound.
    """
    own = conv.sc.edid.lower()
    watched = conv.xref.watched_reads
    out, in_poll = [], False
    for line in lines:
        head = _HEAD.match(line)
        if head:
            in_poll = head.group(1).lower() == 'onupdate'
        out.append(line)
        write = None if in_poll else _WRITE.match(line)
        for carrier, reader in sorted(watched.get((own, write.group('var').lower()), ()) if write else ()):
            if safe_property_name(carrier) in conv.sc.property_refs:
                prop = conv._convert_ref(carrier, extends)
                out.append(f"{write.group('pad')}({prop} as {reader}).TES4_Wake()")
    return out
