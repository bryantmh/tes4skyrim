"""An override's generic convert-and-diff never rewrites a run family a run rebuilder owns.

See: docs/commentary/tes5_import_override.md#run-families
"""
import struct

from tes5_import.base.writer import pack_record, pack_subrecord
from tes5_import.overrides import builder

_ITEMS = [0x0103E4C8, 0x0103290B, 0x01097A11, 0x0104B91E, 0x0104B91A]


def _npc(items, factions):
    """An NPC_ record: SNAM factions, then COCT and one CNTO per item."""
    body = b''.join(pack_subrecord('SNAM', struct.pack('<IB3x', f, 0)) for f in factions)
    body += pack_subrecord('COCT', struct.pack('<I', len(items)))
    body += b''.join(pack_subrecord('CNTO', struct.pack('<Ii', f, 1)) for f in items)
    return pack_record('NPC_', 0x01034E7B, 0, body)


def _subs(record):
    """[(signature, payload)] of a packed record."""
    return builder.split_subrecords(record)


def test_generic_diff_keeps_the_masters_inventory_run(monkeypatch):
    """Rana: a faction edit reconverts standalone, where the item list differs only by the master's extras.

    The generic diff used to swap in 3 CNTO under the master's COCT 5, and the engine read 2 null entries.
    """
    master = _npc(_ITEMS, [0x0102FF29])
    standalone = {b'SNAM': [struct.pack('<IB3x', 0x01038EC, 0)],
                  b'CNTO': [struct.pack('<Ii', f, 1) for f in _ITEMS[:3]]}
    monkeypatch.setattr(builder, 'generic_substitutions', lambda plugin, master_rec: standalone)
    out, applied, unmapped = builder.apply_changes(master, {'Faction[]': True}, {'Signature': 'NPC_'}, {})
    subs = _subs(out)
    assert [p for s, p in subs if s == b'SNAM'] == standalone[b'SNAM']
    assert [p for s, p in subs if s == b'COCT'] == [struct.pack('<I', 5)]
    assert [struct.unpack_from('<I', p)[0] for s, p in subs if s == b'CNTO'] == _ITEMS
    assert applied == {'Faction[]'} and not unmapped
