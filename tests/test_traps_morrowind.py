"""Morrowind's traps and probes: the sidecar's rows, and a probe held as a weapon."""

import struct

from asset_convert.character.wearable_plan import build_weapon_prns
from tes4_export.morrowind_patch import patch_probes
from tes5_import.dialogue.morrowind_placements import forget_folder_tables
from tes5_import.dialogue.morrowind_traps import probe_rows, trap_rows
from tes5_import.record_types.probe_morrowind import convert_misc_or_probe

PROBE = {'Signature': 'MISC', 'FormID': '0189CE66', 'EditorID': 'probe_a', 'FULL': 'Probe',
         'Model.MODL': 'm/probe.nif', 'MorrowindTool': 'PROB', 'DATA.Value': '10', 'DATA.Weight': '1.0',
         'MorrowindQuality': '0.5', 'MorrowindUses': '25'}
PICK = {**PROBE, 'FormID': '0189CE67', 'EditorID': 'pick_a', 'Model.MODL': 'm/pick.nif', 'MorrowindTool': 'LOCK'}


class Writer:
    """Collects the records a converter adds."""

    def __init__(self):
        self.added = []

    def add_record(self, sig, data):
        """Keep the record."""
        self.added.append((sig, data))

    def derive_formid(self, _site, _key):
        """A fixed FormID."""
        return 0x01ABC001


def _records(signature, *records):
    """Export text holding `records`."""
    lines = []
    for rec in records:
        lines += ['---RECORD_BEGIN---', f'Signature={signature}', *(f'{k}={v}' for k, v in rec.items()
                                                                    if k != 'Signature'), '---RECORD_END---']
    return '\n'.join(lines) + '\n'


def _plugin(root, name, masters, **files):
    """One plugin's export folder."""
    folder = root / name
    folder.mkdir(parents=True)
    (folder / '_HEADER.txt').write_text(''.join(f'Master[{i}]={m}\n' for i, m in enumerate(masters)),
                                        encoding='utf-8')
    for sig, text in files.items():
        (folder / f'{sig}.txt').write_text(text, encoding='utf-8')
    return folder


def test_a_trap_row_names_the_reference_its_spell_and_the_spells_cost(tmp_path):
    """The cost comes from a master's spell; a reference with no trap has no row; an override keeps its owner."""
    forget_folder_tables()
    root = tmp_path / 'export'
    _plugin(root, 'Morrowind.esm', [], SPEL=_records('SPEL', {'EditorID': 'Trap_Frost00', 'SPIT.Cost': '30'}))
    refs = _records('REFR', {'FormID': '01000001', 'NAME': '00000001', 'MorrowindTrap': 'trap_frost00'},
                    {'FormID': '01000002', 'NAME': '00000001'},
                    {'FormID': '00000ABC', 'NAME': '00000001', 'MorrowindTrap': 'trap_none'})
    folder = _plugin(root, 'TR.esm', ['Morrowind.esm'], REFR=refs)
    rows = trap_rows(str(folder), 'TR.esm')
    assert len(rows) == 2
    assert rows[0].lower().startswith('tr.esm|') and rows[0].endswith('=trap_frost00|30')
    assert rows[1].lower().startswith('morrowind.esm|') and rows[1].endswith('=trap_none|0')


def test_only_probes_get_a_probe_row(tmp_path):
    """Quality and uses are the record's own; another tool with uses is not a probe."""
    folder = _plugin(tmp_path / 'export', 'M.esm', [],
                     MISC=_records('MISC', {**PROBE, 'FormID': '0089CE66'}, PICK))
    rows = probe_rows(str(folder), 'M.esm')
    assert len(rows) == 1 and rows[0].startswith('probe_a=') and rows[0].endswith('|0.5|25')


def _subrecord(record, sig):
    """The first `sig` payload of a record's bytes, or None."""
    pos = 24
    while pos < len(record):
        size = struct.unpack_from('<H', record, pos + 4)[0]
        if record[pos:pos + 4] == sig:
            return record[pos + 6:pos + 6 + size]
        pos += 6 + size
    return None


def test_a_probe_is_a_harmless_dagger_and_other_tools_stay_clutter():
    """The probe is a WEAP of its MISC FormID, no damage, that no NPC fights with."""
    weap = convert_misc_or_probe(dict(PROBE), Writer())
    assert weap[:4] == b'WEAP'
    dnam = _subrecord(weap, b'DNAM')
    assert dnam[0] == 2
    assert struct.unpack_from('<I', dnam, 40)[0] & 0x1040 == 0x1040
    assert struct.unpack_from('<H', _subrecord(weap, b'DATA'), 8)[0] == 0
    assert convert_misc_or_probe(dict(PICK), Writer())[:4] == b'MISC'


def test_a_probes_model_hangs_as_a_dagger(tmp_path):
    """A probe's MISC model gets the dagger's Prn, a lockpick's none."""
    folder = _plugin(tmp_path, 'M.esm', [], MISC=_records('MISC', PROBE, PICK))
    assert build_weapon_prns(folder) == {'m/probe.nif': 'WeaponDagger'}


def test_the_patch_supplies_only_probes_over_morroblivions(tmp_path):
    """Ids compare without Morroblivion's separators; no patch export, no ids."""
    root = tmp_path / 'export'
    folder = _plugin(root, 'Morrowind_ob.esm', [])
    assert patch_probes(str(root)) == set()
    _plugin(root, 'Morrowind-Morroblivion-Compatibility.esp', [], MISC=_records('MISC', PROBE, PICK))
    assert patch_probes(str(root)) == {'probea'}
    assert folder.is_dir()
