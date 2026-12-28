"""Subrecords an override adds come out in the order its converter writes them.

See: docs/commentary/tes5_import_override.md#new-subrecords-keep-their-order
"""

from tes5_import.overrides import builder

_PATROL = [b'XPRD', b'XPPA', b'INAM', b'PDTO']


def test_added_patrol_data_keeps_its_order(monkeypatch):
    """A reference that gains patrol data gets XPRD, which makes it in the engine, first."""
    plain = {b'NAME': [b'n'], b'DATA': [b'd']}
    patrol = {b'NAME': [b'n'], **{sig: [b''] for sig in _PATROL}, b'DATA': [b'd']}
    monkeypatch.setattr(builder, '_converted_subrecords', lambda rec: patrol if rec.get('patrols') else plain)
    changed = builder.generic_substitutions({'patrols': '1'}, {})
    assert list(changed) == _PATROL
    written = builder._apply_generic([(b'NAME', b'n'), (b'DATA', b'd')], changed, set())
    assert [sig for sig, _ in written] == [b'NAME', b'DATA', *_PATROL]


def test_a_dropped_subrecord_is_still_reported(monkeypatch):
    """What only the master has is substituted by nothing."""
    monkeypatch.setattr(builder, '_converted_subrecords', lambda rec: dict.fromkeys(rec, [b'x']))
    assert builder.generic_substitutions({b'NAME': 1}, {b'NAME': 1, b'XPRD': 1}) == {b'XPRD': []}
