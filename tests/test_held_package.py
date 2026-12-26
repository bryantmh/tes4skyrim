"""A script's evp ends a Must Complete or Continue If PC Near package (docs/commentary/tes5_import_package.md)."""
import struct
from types import SimpleNamespace

from script_convert.held_package import end_holds
from tes5_import.base.owned_records import WELL_KNOWN_PROPERTIES
from tes5_import.base.tes5_reader import subrecords
from tes5_import.base.writer import pack_record, pack_subrecord
from tes5_import.packages.held_list import held_list, write_held_list


def _conv(fallout: bool = False):
    """A converter whose script sits on Melvin (a 0x200 package); Reman lists none."""
    xref = SimpleNamespace(holding_packs={'A1'}, actor_packages={'MELVIN': ['A0', 'A1'], 'REMAN': ['A0']},
                           script_owner_actors=lambda _edid: ['MELVIN'], actor_formid=str.upper)
    return SimpleNamespace(xref=xref, fallout_source=fallout, sc=SimpleNamespace(edid='S', property_refs={}))


def test_only_an_actor_that_can_be_held_picks_again():
    """Self and a cast reference are both followed, and the list is declared on the script."""
    conv = _conv()
    lines = ['  Self.EvaluatePackage()', '  (Reman as Actor).EvaluatePackage()', '    (Melvin as Actor).EvaluatePackage()']
    assert end_holds(conv, lines) == [
        '  TES4Polyfill.PickAgain(Self, TES4HeldPackages)', lines[1],
        '    TES4Polyfill.PickAgain(Melvin as Actor, TES4HeldPackages)']
    assert conv.sc.property_refs == {'TES4HeldPackages': 'FormList'}


def test_a_fallout_evp_keeps_the_hold():
    """FalloutNV.exe's command does not clear the current package."""
    lines = ['  Self.EvaluatePackage()']
    assert end_holds(_conv(fallout=True), lines) == lines


class _Writer:
    """The writer calls the list makes."""

    def __init__(self, packs: list):
        self.packs, self.added = packs, []

    def derive_formid(self, _site, _key):
        """A fixed id."""
        return 0x01000900

    def records_of(self, _sig):
        """The written packages."""
        return self.packs

    def add_record(self, _sig, blob):
        """Keep the record."""
        self.added.append(blob)


def test_the_list_holds_every_written_package_with_the_flag(monkeypatch):
    """Copies are found by the written flag, so the list needs no names."""
    packs = [pack_record('PACK', fid, 0, pack_subrecord('PKDT', struct.pack('<III', flags, 0x12, 0)))
             for fid, flags in ((0x01000001, 0x204), (0x01000002, 0x2), (0x01000003, 0x200))]
    writer = _Writer(packs)
    monkeypatch.setitem(WELL_KNOWN_PROPERTIES, 'TES4HeldPackages',
                        held_list(writer, {'PACK': [{'PKDT.Flags': '4'}]}, None)['TES4HeldPackages'])
    write_held_list(writer, None)
    members = [struct.unpack('<I', data)[0] for sig, data in subrecords(writer.added[0][24:]) if sig == b"LNAM"]
    assert members == [0x01000001, 0x01000003]
