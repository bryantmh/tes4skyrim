"""The biped flags a wearable is converted by, read the same way by the importer and the mesh converter.

See: docs/commentary/asset_convert_armor.md#clothing-in-the-shield-slot
"""

#: TES4 BMDT bits 7 and 13: Left Ring and Shield.
_LEFT_RING, _SHIELD = 1 << 7, 1 << 13


def worn_flags(rec: dict) -> int:
    """A wearable's BMDT biped flags; a CLOT in the shield slot is worn as a left ring instead."""
    flags = int(rec.get('BMDT.BipedFlags') or 0)
    if rec.get('Signature') == 'CLOT' and flags & _SHIELD:
        return flags & ~_SHIELD | _LEFT_RING
    return flags
