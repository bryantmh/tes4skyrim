"""
The Morrowind ShowBirthsignMenu / ShowClassMenu plan, from a plugin's and its
direct masters' BSGN, CLAS and SPEL exports.

Shared by the script stage, the importer, the runtime sidecar and the menu
preview, so it stays free of the heavier pipeline modules.
"""
import os
import re

from core.plugin_masters import master_dir, masters_from_export_header
from script_convert.message_menus import build_chargen_menus
from tes5_import.base.text_reader import parse_export_file


#: The record types a chargen plan reads.
_CHARGEN_TYPES = ('BSGN', 'CLAS', 'SPEL')


def _record_owner(rec: dict, masters: list, own: str) -> tuple:
    """(owning plugin, local FormID): the index byte names a master or `own`."""
    fid = int(rec.get('FormID') or '0', 16)
    slot = fid >> 24
    return (masters[slot] if slot < len(masters) else own).lower(), fid & 0xFFFFFF


def chargen_records(export_dir: str, plugin: str = '', types: tuple = _CHARGEN_TYPES) -> dict:
    """{type: [records]} for `types` (BSGN, CLAS and SPEL): each direct master's,
    then the plugin's own, one per record (a later copy overrides). The plugin's
    own are also under 'own:<type>'. Each record carries `_plugin`, the file it
    came from (`plugin` for the own ones), and `_masters`, that file's masters.

    See: docs/commentary/morrowind_runtime.md#chargen-menus
    """
    names = masters_from_export_header(export_dir)
    sources = [(name, master_dir(export_dir, name)) for name in names]
    sources = [(name, d) for name, d in sources if os.path.isdir(d)] + [('', export_dir)]
    merged = {sig: {} for sig in types}
    out = {}
    for own, folder in sources:
        masters = masters_from_export_header(folder)
        for sig in types:
            path = os.path.join(folder, f'{sig}.txt')
            records = parse_export_file(path) if os.path.isfile(path) else []
            for rec in records:
                rec.update({'_plugin': own or plugin, '_masters': masters})
                merged[sig][_record_owner(rec, masters, own)] = rec
            if not own:
                out[f'own:{sig}'] = records
    out.update({sig: list(recs.values()) for sig, recs in merged.items()})
    return out


#: The player's NPC_ record and the class it names, in an export's text.
_PLAYER_CLASS = re.compile(r'^FormID=00000007\n(?:(?!---RECORD_END).)*?CNAM\.Class=([0-9A-Fa-f]{8})',
                           re.S | re.M)


def player_start_class(export_dir: str, clas_records: list) -> str:
    """The lowercase EditorID of the class the player record (0x7) starts in, the
    plugin's own copy over its masters'; '' when none names one."""
    folders = [master_dir(export_dir, name) for name in masters_from_export_header(export_dir)]
    fid = 0
    for folder in folders + [export_dir]:
        path = os.path.join(folder, 'NPC_.txt')
        found = None
        if os.path.isfile(path):
            with open(path, encoding='utf-8', errors='replace') as handle:
                found = _PLAYER_CLASS.search(handle.read())
        fid = int(found.group(1), 16) & 0xFFFFFF if found else fid
    edids = {int(r.get('FormID') or '0', 16) & 0xFFFFFF: r.get('EditorID', '') for r in clas_records}
    return edids.get(fid, '').lower() if fid else ''


def chargen_menu_plan(export_dir: str, plugin: str = '') -> dict:
    """The ShowBirthsignMenu / ShowClassMenu plan, shared with the importer and
    the runtime sidecar: the plugin's and its masters' signs and classes. The
    class plan also names the class the player record starts in (`start`)."""
    records = chargen_records(export_dir, plugin)
    if not (records['BSGN'] or records['CLAS']):
        return {}
    menus = build_chargen_menus(records['BSGN'], records['CLAS'], records['SPEL'])
    for key, sig in (('birthsign', 'BSGN'), ('class', 'CLAS')):
        if key in menus:
            menus[key]['own'] = bool(records[f'own:{sig}'])
    if 'class' in menus:
        menus['class']['start'] = player_start_class(export_dir, records['CLAS'])
    if menus:
        print('    Chargen menus: ' + ', '.join(
            f"{k} ({len(v['actions'])} options, {len(v['pages'])} pages)"
            for k, v in sorted(menus.items())))
    return menus
