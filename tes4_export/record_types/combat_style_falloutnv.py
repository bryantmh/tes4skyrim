"""FO3/FNV CSTY fields: Oblivion's CSTD and CSAD at Fallout's offsets, and CSSD, how a style uses guns and cover.

See: docs/commentary/tes5_import_actors.md#fallout-combat-styles
"""

from ..tes4_reader import Record, get_subrecord
from .actors import CSAD_FIELDS, CSTD_FIELDS, emit_fields

#: Oblivion's CSTD up to its flags, which Fallout widens to 16 bits with other meanings; then what Fallout moved.
_CSTD_FIELDS = tuple(field for field in CSTD_FIELDS if field[0] < 80) + (
    (80, 'H', 'BehaviorFlags'), (84, 'B', 'AcrobaticDodgeChance'),
    (85, 'B', 'RushingAttackChance'), (88, 'f', 'RushingAttackDistanceMult'))
#: CSSD.
_CSSD_FIELDS = (
    (0, 'f', 'CoverSearchRadius'), (4, 'f', 'TakeCoverChance'), (8, 'f', 'WaitTimerMin'), (12, 'f', 'WaitTimerMax'),
    (16, 'f', 'WaitToFireTimerMin'), (20, 'f', 'WaitToFireTimerMax'), (24, 'f', 'FireTimerMin'),
    (28, 'f', 'FireTimerMax'), (32, 'f', 'RangeMultMin'), (40, 'I', 'WeaponRestrictions'), (44, 'f', 'RangeMultMax'),
    (48, 'f', 'MaxTargetingFOV'), (52, 'f', 'CombatRadius'), (56, 'f', 'SemiAutoDelayMultMin'),
    (60, 'f', 'SemiAutoDelayMultMax'))


def emit_combat_style_deltas(lines: list, rec: Record):
    """Every CSTD, CSAD and CSSD field the record holds."""
    for sig, fields in (("CSTD", _CSTD_FIELDS), ("CSAD", CSAD_FIELDS), ("CSSD", _CSSD_FIELDS)):
        sub = get_subrecord(rec, sig)
        if sub:
            emit_fields(lines, sig, sub.data, fields)
