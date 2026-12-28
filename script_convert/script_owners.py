"""Scripts the plugin's own records do not name: a reference's by a variable written on it, a function's by a list.

See: docs/commentary/script_convert.md#a-reference-whose-script-comes-later
"""

import os
import re

_NAME_RE = re.compile(r'^\s*(?:scn|scriptname)\s+(\w+)', re.I | re.M)
_LIST_ENTRY_RE = re.compile(r'^LNAM\[\d+\]=([0-9A-Fa-f]{8})\s*$', re.M)


def adopt_ref_scripts(xref, texts, writes) -> list:
    """Give each placed reference's scriptless base the one script that declares a variable written on it and names it.

    `writes` is `(owner, variable)` pairs of the scripts' text. Returns the (base, script) EditorIDs bound.
    """
    sources = {m.group(1).lower(): text.lower() for text in texts if (m := _NAME_RE.search(text))}
    bound = []
    for owner, var in sorted({(owner.lower(), var.lower()) for owner, var in writes}):
        ref = xref.edid_to_formid.get(owner, '')
        base = xref.record_base.get(ref, '')
        if not base or xref.record_scri.get(ref) or xref.record_scri.get(base):
            continue
        names = re.compile(r'\b(?:%s|%s)\b' % (re.escape(owner), re.escape(xref.formid_to_edid.get(base, owner).lower())))
        found = [edid for edid, declared in xref.script_all_vars.items()
                 if var in declared and names.search(sources.get(edid, ''))]
        if len(found) == 1 and found[0] in xref.edid_to_formid:
            xref.record_scri[base] = xref.edid_to_formid[found[0]]
            bound.append((xref.formid_to_edid.get(base, base), found[0]))
    return bound


def listed_function(export_dir: str, script_names: dict) -> str:
    """EditorID of the one script the plugin's form lists hold, which a `Call <variable>` reaches; '' for none or many."""
    path = os.path.join(export_dir, 'FLST.txt')
    if not os.path.isfile(path):
        return ''
    with open(path, encoding='utf-8', errors='replace') as lists:
        held = {script_names[fid] for fid in _LIST_ENTRY_RE.findall(lists.read()) if fid in script_names}
    return held.pop() if len(held) == 1 else ''
