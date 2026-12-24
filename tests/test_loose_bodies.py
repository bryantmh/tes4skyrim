"""A loose piece that starts disabled falls once enabled (tes5_import/record_types/loose_bodies.py)."""

from tes5_import.record_types import loose_bodies


def _placements(monkeypatch, flags, sig='ACTI', disabled=0x800):
    """(indexed count, VMAD bytes) of one placement whose mesh has physics `flags`."""
    monkeypatch.setattr(loose_bodies, 'get_mesh_physics_flags', lambda key: flags)
    ref = {'FormID': '00000B02', 'NAME': '00000a01', 'RecordFlags': str(0x400 | disabled)}
    base = {'FormID': '00000A01', 'Model.MODL': 'Nehrim' + chr(92) + 'BellHavok.nif'}
    count = loose_bodies.index_loose_bodies({sig: [base], 'REFR': [ref]})
    return count, loose_bodies.loose_body_vmad(ref)


def test_a_disabled_loose_piece_falls(monkeypatch):
    """An initially disabled activator or static with a simulated body carries the falling script."""
    for sig in ('ACTI', 'STAT'):
        count, vmad = _placements(monkeypatch, 1, sig)
        assert count == 1 and loose_bodies.FALL_SCRIPT.encode() in vmad


def test_others_are_left_alone(monkeypatch):
    """A held or static body, an enabled placement and an item get no script."""
    assert _placements(monkeypatch, 2) == (0, b'')
    assert _placements(monkeypatch, 1, disabled=0) == (0, b'')
    assert _placements(monkeypatch, 1, sig='MISC') == (0, b'')
