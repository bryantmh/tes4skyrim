"""The body-slot patch's slot rules for races and items.

See: docs/commentary/asset_convert_armor.md#body-slot-layout
"""

from tools.creature.patch_body_slots import EXTRAS, extended

#: BOD2 of a vanilla playable race: slots 32, 33, 34, 36, 39 and 61.
_PLAYABLE_RACE = 0x8000025C


def test_races_draw_right_hand_and_pauldrons_in_first_person():
    """A race drawing hands in first person gains 59, the right forearm 60 and the pauldrons' 57/58, nothing else."""
    assert extended(_PLAYABLE_RACE, EXTRAS['RACE']) == _PLAYABLE_RACE | (1 << 27) | (1 << 28) | (1 << 29) | (1 << 30)


def test_items_never_gain_pauldron_slots():
    """Gloves gain 59 alone; a race with no hand slot gains nothing."""
    assert extended(1 << 3, EXTRAS['ARMO']) == (1 << 3) | (1 << 29)
    assert extended(1 << 2, EXTRAS['RACE']) == 1 << 2
