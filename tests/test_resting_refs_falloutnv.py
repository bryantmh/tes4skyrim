"""A Fallout reference ships Don't Havok Settle, as neither game settles its loose items.

See: docs/commentary/tes5_import_world.md#fallout-dont-havok-settle
"""

from tes5_import.record_types import world_falloutnv, world_morrowind


def test_fallout_refs_rest_as_placed(monkeypatch):
    """The flag joins the reference's own flags for FO3/FNV, and Oblivion's keep theirs."""
    monkeypatch.setattr(world_falloutnv, '_IS_FALLOUT_SOURCE', [True])
    assert world_morrowind.resting_refr_flags(0x400) == 0x400 | world_morrowind.REFR_DONT_HAVOK_SETTLE
    monkeypatch.setattr(world_falloutnv, '_IS_FALLOUT_SOURCE', [])
    assert world_morrowind.resting_refr_flags(0x400) == 0x400
