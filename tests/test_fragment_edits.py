"""A plugin's edits of a master's quest stages and line scripts reach the override.

See: docs/commentary/tes5_import_override.md#edited-stages-and-lines
"""

import struct

from script_convert.edited_lines_falloutnv import edited_lines
from script_convert.pipeline import build_vmad_info_fragment, build_vmad_quest_fragments
from tes5_import.base.writer import (pack_formid_subrecord, pack_record, pack_string_subrecord, pack_subrecord,
                                     pack_uint32_subrecord)
from tes5_import.overrides.builder import split_subrecords
from tes5_import.overrides.formid_shift import VmadWalk
from tes5_import.overrides.fragment_edits import merged_quest, stage_shape, with_line_script

_QUEST = 0x02000100


def _quest(stages: list, aliases: list, scripted: list, target: int = None) -> bytes:
    """A quest with `stages`, `aliases` [(id, forced reference)], a package script on aliases `scripted`, and an
    objective aimed at alias `target`."""
    subs = pack_string_subrecord('EDID', 'CG00')
    subs += pack_subrecord('VMAD', build_vmad_quest_fragments(
        'CG00', [(stage, 0) for stage in stages], {'Dad': 0x02000200}, None,
        [(alias, [('TES4_StagePackageAlias', {})]) for alias in scripted], _QUEST))
    for stage in stages:
        subs += pack_subrecord('INDX', struct.pack('<HH', stage, 0)) + pack_subrecord('QSDT', b'\0')
    if target is not None:
        subs += pack_subrecord('QOBJ', b'\x0a\0') + pack_subrecord('QSTA', struct.pack('<iI', target, 0))
    subs += pack_uint32_subrecord('ANAM', len(aliases))
    for alias, ref in aliases:
        subs += pack_uint32_subrecord('ALST', alias) + pack_formid_subrecord('ALFR', ref) + pack_subrecord('ALED', b'')
    return pack_record('QUST', _QUEST, 0, subs)


def _payloads(record: bytes, sig: bytes) -> list:
    """Every payload of `sig` in `record`."""
    return [p for s, p in split_subrecords(record) if s == sig]


def test_an_empty_leftover_takes_the_plugins_stages():
    """A master's quest with nothing in it becomes the plugin's own, aliases and all."""
    own = _quest([0, 5], [(0, 0x14)], [0])
    assert split_subrecords(merged_quest(own, _quest([], [], []))) == split_subrecords(own)


def test_the_masters_aliases_keep_their_numbers():
    """The master's aliases stay first; the plugin's own one goes after them, its target and script with it."""
    own = _quest([0, 10, 147], [(0, 0xBB), (1, 0xCC)], [1], target=1)
    merged = merged_quest(own, _quest([0, 10], [(0, 0xAA), (1, 0xBB)], [0]))
    assert [struct.unpack_from('<H', p)[0] for p in _payloads(merged, b'INDX')] == [0, 10, 147]
    assert [struct.unpack('<I', p)[0] for p in _payloads(merged, b'ALFR')] == [0xAA, 0xBB, 0xCC]
    assert [struct.unpack('<I', p)[0] for p in _payloads(merged, b'ALST')] == [0, 1, 2]
    assert _payloads(merged, b'ANAM') == [struct.pack('<I', 3)]
    assert struct.unpack_from('<i', _payloads(merged, b'QSTA')[0])[0] == 2
    vmad, = _payloads(merged, b'VMAD')
    assert b'Fragment_Stage_0147_Item_0' in vmad
    assert [alias for alias, _start, _end in VmadWalk(vmad, True).alias_scripts] == [0, 2]


def test_the_stage_shape_sees_new_stages_and_new_scripts():
    """A changed script on a stage that had one is no change of shape: it runs by its name."""
    def rec(*scripts):
        """A quest with one log per script, 10 stages apart."""
        out = {'StageCount': str(len(scripts))}
        for i, text in enumerate(scripts):
            out.update({f'Stage[{i}].Index': str(i * 10), f'Stage[{i}].LogCount': '1',
                        f'Stage[{i}].Log[0].ResultScript': text})
        return out

    assert stage_shape(rec('a', 'b')) == stage_shape(rec('a', 'c'))
    assert stage_shape(rec('a', 'b')) != stage_shape(rec('a', ''))
    assert stage_shape(rec('a')) != stage_shape(rec('a', 'b'))


def test_a_lines_script_is_replaced_added_and_removed():
    """The fragments named are the plugin's; the rest of the line stays."""
    line = pack_subrecord('ENAM', b'\x05\0\0\0') + pack_string_subrecord('NAM1', 'Hello.')
    old, new = (pack_subrecord('VMAD', build_vmad_info_fragment(fid)) for fid in ('01000A01', '06000A01'))
    scripted, bare = pack_record('INFO', 0x02000A01, 0, old + line), pack_record('INFO', 0x02000A01, 0, line)
    wanted = pack_record('INFO', 0x02000A01, 0, new + line)
    assert with_line_script(scripted, new) == wanted
    assert with_line_script(bare, new) == wanted
    assert with_line_script(scripted, b'') == bare


def test_only_edited_lines_get_a_script(tmp_path):
    """A Fallout plugin's override with its master's script is left to the master; Oblivion's all stay."""
    base, mod = tmp_path / 'Base.esm', tmp_path / 'Mod.esp'
    for folder, header in ((base, ''), (mod, 'Master[0]=Base.esm\n')):
        folder.mkdir()
        (folder / '_HEADER.txt').write_text(header, encoding='utf-8')
    records = ''.join(f'---RECORD_BEGIN---\nSignature=INFO\nFormID=00000A0{n}\nResultScript={text}\n---RECORD_END---\n'
                      for n, text in ((1, 'same'), (2, 'old')))
    (base / 'INFO.txt').write_text(records, encoding='utf-8')
    infos = [{'FormID': '00000A01', 'ResultScript': 'same'}, {'FormID': '00000A02', 'ResultScript': 'new'},
             {'FormID': '01000A03', 'ResultScript': 'own'}]
    assert [r['FormID'] for r in edited_lines(str(mod), infos, True)] == ['00000A02', '01000A03']
    assert edited_lines(str(mod), infos, False) == infos
