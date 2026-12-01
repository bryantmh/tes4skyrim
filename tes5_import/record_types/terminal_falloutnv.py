"""FO3/FNV terminals: FalloutRuntime's terminal screen, its sidecar, and the item scripts bound on the ACTI.

A TERM converts as an ACTI (its model and name). FalloutRuntime draws the
terminal (tes_runtime_terminals.md); this module writes what it shows into
`<plugin>.terminals.json`. Each item's converted conditions ride on a button
of a message page (script_convert.terminal_plan), which the DLL evaluates on
the terminal reference. The terminal's TM_ script, appended to any object
script the ACTI already carries, runs the item scripts; this module binds its
lock, password note and the records its item scripts name. It runs last in
the import, patching the written ACTIs, so the messages' hashed FormIDs never
displace another generated record's.

See: docs/commentary/tes_runtime_terminals.md#sidecar
See: docs/commentary/script_convert.md#terminals
"""

import json
import os
import struct

from script_convert.terminal_plan import (BACK, EXIT, MORE, item_count, item_text, menu_pages, page_edid,
                                          plan_items, reachable_menus, result_edid, sub_menu, sub_menus)
from ..actors.stat_factions import skill_faction_edid
from ..base.conditions import convert_ctda_list_with_strings
from ..base.owned_records import WELL_KNOWN_PROPERTIES
from ..base.text_reader import get_formid, get_int, remap_formid
from ..base.writer import pack_record, pack_string_subrecord, pack_subrecord
from .bodypart_falloutnv import SIDECAR_DIR, source_file
from .terminal_hacking_falloutnv import hacking_block, terminal_sounds, word_length

#: Message box text past this many characters crashes the game (CK wiki, Message); longer text is cut.
MAX_TEXT = 1000

#: MESG DNAM flag Message Box: shown as a dialog that waits for a button.
_MESSAGE_BOX = 1

#: TERM DNAM flag Unlocked.
_UNLOCKED = 0x02

#: NOTE DATA type Voice, whose TNAM names a topic, not text.
_VOICE_NOTE = 3

#: The terminal's game settings and their defaults, copied from Fallout3.exe (tes_runtime_terminals.md).
TERMINAL_SETTINGS = {
    'sComputersHeader1': 'ROBCO INDUSTRIES UNIFIED OPERATING SYSTEM',
    'sComputersHeader2': 'COPYRIGHT 2075-2077 ROBCO INDUSTRIES',
    **{f'sTerminalServerText{n}': f'-Server {n}-' for n in range(1, 10)},
    'sTerminalServerText10': '-Server 10-.',
    'sComputersBack': 'Back',
    'iComputersDisplayRateMenus': 150,
    'iComputersDisplayRateNotes': 150,
    'iComputersResultDisplayTimeout': 5,
}

#: Bytes of a record header, and of a subrecord header before its data.
_RECORD_HEADER, _SUB_HEADER = 24, 6


def _text(value: str) -> str:
    """Message text cut to what a message box can show."""
    return value if len(value) <= MAX_TEXT else value[:MAX_TEXT - 3] + '...'


def _button(label: str, conditions: list = ()) -> bytes:
    """One menu button: its text, then the conditions that show it."""
    subs = pack_string_subrecord('ITXT', label)
    for ctda, cis2 in conditions:
        subs += pack_subrecord('CTDA', ctda)
        if cis2:
            subs += pack_string_subrecord('CIS2', cis2)
    return subs


def _message(writer, edid: str, text: str, buttons: bytes = b'') -> int:
    """Write a message-box MESG keyed by its EditorID; returns its FormID."""
    fid = writer.derive_formid('TERMINAL_MESG', edid)
    subs = pack_string_subrecord('EDID', edid) + pack_string_subrecord('DESC', _text(text))
    subs += pack_subrecord('INAM', struct.pack('<I', 0)) + pack_subrecord('DNAM', struct.pack('<I', _MESSAGE_BOX))
    writer.add_record('MESG', pack_record('MESG', fid, 0, subs + buttons))
    return fid


def _write_pages(writer, rec: dict, script_vars: dict, opened: bool) -> dict:
    """Write one TERM's pages and result messages; {EditorID: FormID}. An `opened` TERM is another's sub-menu."""
    made, text = {}, rec.get('DESC') or rec.get('FULL') or ''
    for n, page in enumerate(menu_pages(rec)):
        buttons = b''.join(_button(item_text(rec, i), convert_ctda_list_with_strings(
            rec, script_vars, prefix=f'Item[{i}].')) for i in page.items)
        buttons += _button(MORE) if page.more else b''
        buttons += _button(EXIT if not opened and n == 0 else BACK)
        made[page_edid(rec, page)] = _message(writer, page_edid(rec, page), text, buttons)
    for i in range(item_count(rec)):
        if rec.get(f'Item[{i}].Result'):
            made[result_edid(rec, i)] = _message(writer, result_edid(rec, i), rec[f'Item[{i}].Result'])
    return made


def _subrecords(blob: bytes) -> list:
    """[(signature, data)] of a packed, uncompressed record."""
    out, pos = [], _RECORD_HEADER
    while pos + _SUB_HEADER <= len(blob):
        size = struct.unpack_from('<H', blob, pos + 4)[0]
        out.append((blob[pos:pos + 4].decode('latin-1'), blob[pos + _SUB_HEADER:pos + _SUB_HEADER + size]))
        pos += _SUB_HEADER + size
    return out


def with_script(blob: bytes, script: tuple) -> bytes:
    """A packed record with (name, object props, value props) appended to its VMAD, which follows EDID.

    script_convert.pipeline is imported here: it imports the importer's
    dialogue package, a cycle at load.
    """
    from script_convert.pipeline import append_vmad_object_script
    subs = _subrecords(blob)
    old = next((d for sig, d in subs if sig == 'VMAD'), b'')
    vmad = pack_subrecord('VMAD', append_vmad_object_script(old, *script))
    rest = [pack_subrecord(sig, d) for sig, d in subs if sig != 'VMAD']
    at = 1 if subs and subs[0][0] == 'EDID' else 0
    body = b''.join(rest[:at]) + vmad + b''.join(rest[at:])
    return blob[:4] + struct.pack('<I', len(body)) + blob[8:_RECORD_HEADER] + body


def _script(root: dict, menus: list, xref) -> tuple:
    """(name, object props, value props) of the root terminal's TM_ script.

    script_convert.terminal_scripts and the dialogue converter are imported
    here, not at module scope: script_convert imports the importer's dialogue
    package, a cycle at load.
    """
    from script_convert.terminal_scripts import terminal_property_refs, terminal_script_name
    from ..dialogue.converter import bind_script_properties
    props = bind_script_properties(terminal_property_refs(menus, xref), xref, WELL_KNOWN_PROPERTIES)
    if root.get('PNAM'):
        props['TES4Password'] = remap_formid(int(root['PNAM'], 16))
    if WELL_KNOWN_PROPERTIES.get(skill_faction_edid('Science')):
        props['TES4Science'] = WELL_KNOWN_PROPERTIES[skill_faction_edid('Science')]
    values = {'TES4Difficulty': ('int', get_int(root, 'DNAM.Difficulty')),
              'TES4Locked': ('bool', not get_int(root, 'DNAM.Flags') & _UNLOCKED)}
    return terminal_script_name(root['FormID']), props, values


def _form(fid: int, plugin: str) -> dict:
    """A converted FormID as the sidecar names it: plugin-local id and file."""
    return {'id': f'{fid & 0xFFFFFF:06X}', 'file': source_file(fid, plugin)}


def _note_text(notes: dict, fid: str) -> str:
    """The text a note shows on the screen; '' for none (a Voice note's TNAM is a topic)."""
    rec = notes.get((fid or '').upper())
    return rec.get('TNAM', '') if rec and get_int(rec, 'DATA.Type') != _VOICE_NOTE else ''


def _menu_entry(rec: dict, index: dict, numbers: dict, messages: dict, notes: dict, plugin: str) -> dict:
    """One menu as the screen shows it: welcome text, server and each item with the button deciding it."""
    items = []
    for page in menu_pages(rec):
        mesg = messages[page_edid(rec, page)]
        for b, i in enumerate(page.items):
            script = (rec.get(f'Item[{i}].Script') or '').strip()
            items.append({'text': item_text(rec, i), 'result': rec.get(f'Item[{i}].Result') or '',
                          'flags': get_int(rec, f'Item[{i}].Flags'),
                          'sub': index.get(sub_menu(rec, i), -1),
                          'note': _note_text(notes, rec.get(f'Item[{i}].Note')),
                          'script': numbers[(rec['FormID'].upper(), i)] if script else -1,
                          'page': _form(mesg, plugin), 'button': b})
    return {'text': rec.get('DESC') or '', 'server': get_int(rec, 'DNAM.Server'), 'items': items}


def terminal_entry(menus: list, messages: dict, notes: dict, plugin: str) -> dict:
    """A root terminal and every menu it reaches, sub-menus named by their index."""
    index = {rec['FormID'].upper(): n for n, rec in enumerate(menus)}
    numbers = {(rec['FormID'].upper(), i): k for k, (rec, i) in enumerate(plan_items(menus))}
    return {'menus': [_menu_entry(rec, index, numbers, messages, notes, plugin) for rec in menus]}


def _settings(by_type: dict) -> dict:
    """The terminal's game settings: the exe's defaults, overridden by the plugin's GMSTs."""
    own = {r.get('EditorID'): r.get('DATA.Value') for r in by_type.get('GMST', ())}
    pick = {name: own.get(name, value) for name, value in TERMINAL_SETTINGS.items()}
    return {'headers': [pick['sComputersHeader1'], pick['sComputersHeader2']],
            'servers': [pick[f'sTerminalServerText{n}'] for n in range(1, 11)],
            'back': pick['sComputersBack'], 'rate': int(pick['iComputersDisplayRateMenus']),
            'note_rate': int(pick['iComputersDisplayRateNotes']),
            'result_timeout': int(pick['iComputersResultDisplayTimeout'])}


def write_terminal_sidecar(terminals: dict, by_type: dict, output_path: str, export_dir: str = '',
                           master_index=None) -> str:
    """Write `<plugin>.terminals.json` beside the guns sidecar; its path ('' with no terminal)."""
    if not terminals:
        return ''
    plugin = os.path.basename(output_path)
    sounds = {role: _form(fid, plugin) for role, fid in terminal_sounds(by_type, master_index).items()}
    doc = {'version': 1, 'source': plugin, **_settings(by_type), 'hacking': hacking_block(by_type, export_dir),
           'sounds': sounds, 'terminals': terminals}
    out_dir = os.path.join(os.path.dirname(output_path), SIDECAR_DIR)
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f'{os.path.splitext(plugin)[0]}.terminals.json')
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(doc, f, indent=1, ensure_ascii=False)
    return path


def build_terminals(by_type: dict, writer, xref, script_vars: dict, output_path: str,
                    export_dir: str = '', master_index=None) -> int:
    """Write every terminal's pages and sidecar and append each menu terminal's script to its ACTI; the count."""
    terms = {r['FormID'].upper(): r for r in by_type.get('TERM', ())}
    notes = {r['FormID'].upper(): r for r in by_type.get('NOTE', ())}
    roots, opened = [r for r in terms.values() if item_count(r)], sub_menus(terms.values())
    messages = {}
    for fid, rec in terms.items():
        messages.update(_write_pages(writer, rec, script_vars, fid in opened))
    plugin, scripts, screens = os.path.basename(output_path), {}, {}
    for root in roots:
        menus, fid = reachable_menus(root, terms), get_formid(root, 'FormID')
        scripts[fid] = _script(root, menus, xref)
        form = _form(fid, plugin)
        screens[form['id']] = {'file': form['file'], 'hack_length': word_length(root),
                               **terminal_entry(menus, messages, notes, plugin)}
    write_terminal_sidecar(screens, by_type, output_path, export_dir, master_index)

    def patch(blob: bytes) -> bytes:
        """The ACTI with its terminal's script appended, or unchanged."""
        script = scripts.get(struct.unpack_from('<I', blob, 12)[0])
        return with_script(blob, script) if script else blob
    return writer.patch_records('ACTI', patch)
