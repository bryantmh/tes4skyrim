"""FO3/FNV weapons carry the number their scripts tell them by.

See: docs/commentary/script_convert.md#weapon-anim-type
"""

from tes5_import.record_types import weapon_anim_falloutnv as anim


class _Writer:
    """Keeps the records written and hands out ids."""

    masters = ()

    def __init__(self):
        """Start with no records."""
        self.records = []

    def add_record(self, sig, data):
        """Keep one record."""
        self.records.append((sig, data))

    def derive_formid(self, *key):
        """A stable id per key."""
        return 0x01000000 + sum(map(ord, str(key)))


def _kinds(fallout: bool) -> tuple:
    """(records written, {anim type: its weapon's keywords})."""
    writer = _Writer()
    anim.create_anim_keywords(writer, None, fallout)
    try:
        return writer.records, {kind: anim.anim_keywords({'DNAM.FalloutAnimType': str(kind)}) for kind in range(-1, 14)}
    finally:
        anim.create_anim_keywords(writer, None, False)


def test_weapons_share_the_keyword_of_their_answer():
    """Both pistol types answer 4, a grenade and a spear 9, and an unknown type has none."""
    records, kinds = _kinds(True)
    assert len(records) == 11
    assert kinds[3] == kinds[4] and kinds[10] == kinds[13] and kinds[5] == kinds[7]
    assert len({tuple(found) for kind, found in kinds.items() if kind >= 0}) == 11 and kinds[-1] == []


def test_other_games_get_none():
    """Oblivion's weapons get no keyword and write no record."""
    records, kinds = _kinds(False)
    assert not records and not any(kinds.values())
