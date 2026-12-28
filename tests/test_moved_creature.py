"""A creature without packages that a script moves stays where it is put."""

from tes5_import.packages.moved_at_end import MOVED_CREATURE, mark_moved_creatures


def _marked(script: str, **creature) -> bool:
    """Whether a horse placed as `Pferd03c` is tagged beside `script`."""
    horse = {'FormID': '001E7F19', **creature}
    mark_moved_creatures({'SCPT': [{'SCTX': script}], 'CREA': [horse],
                          'ACRE': [{'FormID': '001E7F5A', 'EditorID': 'Pferd03c', 'NAME': '001E7F19'}]})
    return MOVED_CREATURE in horse


def test_only_a_moved_creature_without_packages_is_tagged():
    """MQ18 moves the horses to the gate; one with packages of its own keeps them."""
    move = 'begin GameMode\r\n\tPferd03c.MoveTo MQ19Pferd03Marker\r\nend'
    assert _marked(move)
    assert not _marked('begin GameMode\r\n\tPferd03c.Disable\r\nend')
    assert not _marked(move, **{'AIPackageCount': '1', 'AIPackage[0]': '00012345'})
