"""FO3/FNV terminals: exported item by item, and planned as message pages the importer and scripts share.

See: docs/commentary/script_convert.md#terminals
See: docs/commentary/tes_runtime_terminals.md#sidecar
"""
import os
import struct

from script_convert.terminal_plan import MAX_BUTTONS, menu_pages, page_edid, plan_items, reachable_menus, sub_menus
from tes4_export.record_types.falloutnv import export_deltas, export_NOTE, export_TALKING_ACTIVATOR, export_TERMINAL
from tes4_export.tes4_reader import Record, Subrecord
from tes5_import.base.text_reader import set_formid_index_offset
from tes5_import.record_types.npc_markers_morrowind import linked_ref_subrecord
from tes5_import.record_types import terminal_hacking_falloutnv
from tes5_import.record_types.bodypart_falloutnv import form_row
from tes5_import.record_types.terminal_falloutnv import terminal_entry
from tes5_import.record_types.world_falloutnv import (activate_parent_subrecords, register_terminal_locks,
                                                      terminal_lock_level)


def _overseer():
    """export_TERMINAL over a trimmed CG04 Overseer's terminal: a note item, then a scripted one with conditions."""
    subs = [('EDID', b'CG04OverseersTerminal\0'), ('DESC', b'Welcome, Overseer.\0'),
            ('PNAM', struct.pack('<I', 0x29859)), ('DNAM', b'\x00\x00\x05\x00'),
            ('ITXT', b'View External Contact Report\0'), ('RNAM', b'\0\0\0\0'), ('ANAM', b'\x01'),
            ('INAM', struct.pack('<I', 0xC2F1B)), ('SCHR', bytes(20)),
            ('ITXT', b"Open Overseer's Tunnel\0"), ('RNAM', b'Opening...\0'), ('ANAM', b'\x00'),
            ('SCHR', bytes(20)), ('SCTX', b'setstage CG04 120'), ('SCRO', struct.pack('<I', 0x57AE8)),
            ('SCRO', struct.pack('<I', 0x8AA2F)), ('CTDA', bytes(28)), ('CTDA', b'\x01' + bytes(27))]
    return export_TERMINAL(Record('TERM', 0, 0, 0x29853, [Subrecord(t, d) for t, d in subs]))


def test_each_menu_item_exports_its_fields_in_order():
    """Items split on ITXT; each keeps its note, script, numbered SCROs and conditions."""
    lines = _overseer()
    for line in ('DESC=Welcome, Overseer.', 'PNAM=00029859', 'DNAM.Difficulty=0', 'DNAM.Flags=0', 'ItemCount=2',
                 'Item[0].Text=View External Contact Report', 'Item[0].Flags=1', 'Item[0].Note=000C2F1B',
                 'Item[1].Result=Opening...', 'Item[1].Script=setstage CG04 120', 'Item[1].SCRO[1]=0008AA2F',
                 'Item[1].Condition[1].Raw=01' + '00' * 27):
        assert line in lines, line
    assert not any(line.startswith('Item[0].Script') for line in lines)


def test_a_talking_activator_exports_its_voice_type():
    """A TACT keeps its VNAM, the voice an intercom speaks with."""
    subs = [('EDID', b'CG02DinerIntercom\0'), ('VNAM', struct.pack('<I', 0x13ADC))]
    lines = export_TALKING_ACTIVATOR(Record('TACT', 0, 0, 0x31D47, [Subrecord(t, d) for t, d in subs]))
    assert 'VNAM=00013ADC' in lines


def _term(fid, count, subs=()):
    """A TERM record dict with `count` items; `subs` maps an item to the TERM it opens."""
    rec = {'FormID': fid, 'EditorID': f'T{fid}', 'ItemCount': str(count)}
    rec.update({f'Item[{i}].SubMenu': target for i, target in dict(subs).items()})
    return rec


def test_a_long_menu_pages_by_eight_with_more():
    """Nine items fit one page; seventeen take pages of eight, eight, one."""
    assert [p.items for p in menu_pages(_term('A', MAX_BUTTONS - 1))] == [tuple(range(9))]
    pages = menu_pages(_term('A', 17))
    assert [len(p.items) for p in pages] == [8, 8, 1] and [p.more for p in pages] == [True, True, False]


def test_sub_menus_are_reached_once_and_numbered_after_the_root():
    """A sub-menu that links back to its parent is listed once; items number across menus."""
    root, sub = _term('0000000A', 2, {1: '0000000B'}), _term('0000000B', 1, {0: '0000000A'})
    menus = reachable_menus(root, {'0000000A': root, '0000000B': sub})
    assert menus == [root, sub]
    assert [(m['FormID'], i) for m, i in plan_items(menus)] == [('0000000A', 0), ('0000000A', 1), ('0000000B', 0)]
    assert sub_menus([root, sub]) == {'0000000A', '0000000B'}


def test_activate_parents_and_linked_ref_round_trip_from_export_to_skyrim():
    """CG04's secret door keeps its switch as activate parent, delay and all, and a linked ref its XLKR."""
    subs = [('XLKR', struct.pack('<I', 0x29858)), ('XAPD', b'\x00'), ('XAPR', struct.pack('<If', 0x57AE9, 0.5))]
    lines = export_deltas(Record('REFR', 0, 0, 0x521A3, [Subrecord(t, d) for t, d in subs]))
    assert lines == ['XLKR.LinkedRef=00029858', 'XAPD.ParentActivateOnly=0', 'XAPR[0].Ref=00057AE9',
                     'XAPR[0].Delay=0.5']
    rec = dict(line.split('=', 1) for line in lines)
    set_formid_index_offset(1)
    try:
        parents, linked = activate_parent_subrecords(rec), linked_ref_subrecord(rec)
    finally:
        set_formid_index_offset(0)
    assert parents == b'XAPD\x01\x00\x00' + b'XAPR\x08\x00' + struct.pack('<If', 0x01057AE9, 0.5)
    assert linked == b'XLKR\x08\x00' + struct.pack('<II', 0, 0x01029858)


def test_a_note_exports_its_type_text_and_speaker():
    """A text NOTE keeps its TNAM as text; a Voice NOTE's TNAM is its topic and SNAM its speaker."""
    text = export_NOTE(Record('NOTE', 0, 0, 0xC2F1B, [Subrecord('EDID', b'MS16OverseersTerminalEnclave\0'),
                                                       Subrecord('DATA', b'\x01'), Subrecord('TNAM', b'The Vault\0')]))
    assert 'DATA.Type=1' in text and 'TNAM=The Vault' in text
    voice = export_NOTE(Record('NOTE', 0, 0, 0x52394, [Subrecord('EDID', b'SuitHolo\0'), Subrecord('DATA', b'\x03'),
                                                        Subrecord('TNAM', struct.pack('<I', 0x52390)),
                                                        Subrecord('SNAM', struct.pack('<I', 0x824AB))]))
    assert 'TNAM=00052390' in voice and 'SNAM=000824AB' in voice


def test_the_screen_sidecar_names_each_items_page_button_sub_menu_note_and_script():
    """Each item carries the message page and button its conditions ride on, and what the screen does with it."""
    root = _term('0000000A', 3, {1: '0000000B'})
    root.update({'DESC': 'Welcome, Overseer.', 'DNAM.Server': '5', 'Item[0].Text': 'View Report',
                 'Item[0].Note': '000C2F1B', 'Item[0].Flags': '1', 'Item[1].Text': 'Dossiers',
                 'Item[2].Text': 'Open Tunnel', 'Item[2].Result': 'Opening...', 'Item[2].Script': 'setstage CG04 120'})
    sub = _term('0000000B', 1)
    menus = reachable_menus(root, {'0000000A': root, '0000000B': sub})
    messages = {page_edid(m, p): 0x01800000 + n for n, m in enumerate(menus) for p in menu_pages(m)}
    notes = {'000C2F1B': {'DATA.Type': '1', 'TNAM': 'The Vault received contact.'}}
    entry = terminal_entry(menus, messages, notes, lambda fid: form_row(fid, 'Fallout3.esm', ['Skyrim.esm']))
    first = entry['menus'][0]
    assert first['text'] == 'Welcome, Overseer.' and first['server'] == 5
    report, dossiers, tunnel = first['items']
    assert report['note'] == 'The Vault received contact.' and report['script'] == -1
    assert dossiers['sub'] == 1 and tunnel['script'] == 2 and tunnel['result'] == 'Opening...'
    assert [i['button'] for i in first['items']] == [0, 1, 2]
    assert tunnel['page'] == {'id': '800000', 'file': 'Fallout3.esm'}


def test_a_locked_menu_terminal_locks_its_placements_at_skyrims_level_for_its_difficulty():
    """Average locks at Skyrim's 50 and password-only at Requires Key; unlocked or menu-less terminals stay bare."""
    average, password = _term('0000000A', 1), _term('0000000B', 1)
    average['DNAM.Difficulty'], password['DNAM.Difficulty'] = '2', '5'
    unlocked, bare = _term('0000000C', 1), _term('0000000D', 0)
    unlocked['DNAM.Flags'] = '2'
    assert register_terminal_locks([average, password, unlocked, bare]) == 2
    assert [terminal_lock_level(f) for f in ('0000000a', '0000000B', '0000000C', '0000000D', '')] == [50, 255, -1, -1, -1]


class _Masters:
    """A master index holding one SOUN by EditorID."""

    def find_by_edid(self, signature: bytes, edid: str) -> int:
        """The master's UIHackingPassBad SOUN, else none."""
        return 0x14F2D if (signature, edid) == (b'SOUN', 'UIHackingPassBad') else 0


def test_terminal_sounds(monkeypatch):
    """Each terminal sound is its SOUN's SNDR: this plugin's own, else the master's through its SDSC."""
    monkeypatch.setattr(terminal_hacking_falloutnv, 'get_sndr_for_soun', {0x14F2E: 0x2F0585}.get)
    monkeypatch.setattr(terminal_hacking_falloutnv, 'master_sound_descriptor',
                        lambda index, fid: 0x572625 if fid == 0x14F2D else 0)
    by_type = {'SOUN': [{'FormID': '00014F2E', 'EditorID': 'UIHackingFanHumLP'}]}
    assert terminal_hacking_falloutnv.terminal_sounds(by_type, _Masters()) == {'hum': 0x2F0585, 'bad': 0x572625}
    assert terminal_hacking_falloutnv.terminal_sounds(by_type, None) == {'hum': 0x2F0585}


def test_the_hacking_words_come_from_the_games_archives(monkeypatch):
    """The dictionary is no longer unpacked under the export; with no word every locked terminal opened unhacked."""
    held = {}
    monkeypatch.setattr(terminal_hacking_falloutnv.source_files, 'exists', lambda path: path in held)
    monkeypatch.setattr(terminal_hacking_falloutnv.source_files, 'read_bytes', held.__getitem__)
    assert terminal_hacking_falloutnv.dictionary_words('export/X.esm') == []
    held[os.path.join('export/X.esm', terminal_hacking_falloutnv.DICTIONARY)] = b"vault ABOUT it's\r\nabout"
    assert terminal_hacking_falloutnv.dictionary_words('export/X.esm') == ['ABOUT', 'VAULT']
