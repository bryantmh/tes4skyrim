"""Which dialogue lines of a Fallout plugin need a script of their own: new lines and those whose script it edits.

See: docs/commentary/tes5_import_override.md#edited-stages-and-lines
"""

import os

from core.plugin_masters import master_dir, master_index_map, masters_from_export_header
from tes5_import.base.text_reader import parse_export_file


def line_scripts(rec: dict) -> tuple:
    """An exported INFO's scripts, as its line begins and as it ends."""
    return (rec.get('ResultScript') or '').strip(), (rec.get('ResultScriptEnd') or '').strip()


def _master_scripts(export_dir: str, header: list, wanted: set) -> dict:
    """{FormID: (begin, end) scripts} of the masters' versions of the lines `wanted`, a later master's winning."""
    out = {}
    for slot, name in enumerate(header):
        folder = master_dir(export_dir, name)
        index = {there: here for there, here in master_index_map(folder, slot, header).items() if here is not None}
        if not any(int(fid[:2], 16) in index.values() for fid in wanted):
            continue
        for rec in parse_export_file(os.path.join(folder, 'INFO.txt')):
            here = index.get(int(rec['FormID'][:2], 16))
            fid = '' if here is None else f"{here:02X}{rec['FormID'][2:].upper()}"
            if fid in wanted:
                out[fid] = line_scripts(rec)
    return out


def edited_lines(export_dir: str, infos: list, fallout: bool) -> list:
    """`infos` without a Fallout plugin's overrides that leave their line's scripts as the master has them.

    The master's own script runs those; a second one of the same name would lack what the master's plan gave it.
    """
    header = masters_from_export_header(export_dir)
    wanted = {rec['FormID'].upper() for rec in infos if int(rec['FormID'][:2], 16) < len(header)}
    if not fallout or not wanted:
        return infos
    held = _master_scripts(export_dir, header, wanted)
    return [rec for rec in infos if held.get(rec['FormID'].upper()) != line_scripts(rec)]
