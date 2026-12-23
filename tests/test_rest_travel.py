"""Rest travel: the actors listed for a move to their package location when the player sleeps or waits.

See: docs/commentary/tes5_import_package.md#a-traveler-arrives-while-the-player-rests
"""
from tes5_import.packages.rest_travel import traveling_refs


def _npc(fid: str, *packs: str) -> dict:
    """An NPC_ export record listing `packs`."""
    rec = {'FormID': fid, 'AIPackageCount': str(len(packs))}
    rec.update({f'AIPackage[{i}]': p for i, p in enumerate(packs)})
    return rec


def _ref(fid: str, base: str, flags: int) -> dict:
    """An ACHR export record of `base` with record flags `flags`."""
    return {'FormID': fid, 'NAME': base, 'RecordFlags': str(flags)}


def test_only_persistent_refs_of_a_base_listing_a_travel_are_listed():
    """A temporary ref, or a ref whose base has no Travel, is not moved; a persistent traveler is."""
    travel = 0x001A6F8E
    by_type = {
        'NPC_': [_npc('001A61FF', '00204CA8', '001A6F8E'), _npc('00000100', '00000D95')],
        'ACHR': [_ref('001A670D', '001A61FF', 0x400), _ref('001A670E', '001A61FF', 0),
                 _ref('00000200', '00000100', 0x400)],
    }
    assert traveling_refs(by_type, None, {travel}) == [0x001A670D]
