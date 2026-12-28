"""
Which Skyrim slots a Morrowind wearable takes, the body sections it hides, and where its skin still shows.

Morrowind draws the actor's skin part in every body-part slot no equipped
item fills; Skyrim hides whole body partitions per ARMA slot and expects the
armor to carry any skin left showing inside them. The record's
`MorrowindPart[i].Slot` list is the authored coverage: the ARMA claims the
partitions those parts sit in, and the worn mesh carries Skyrim skin only
where Morrowind would draw the actor's own skin part -- a part the record
does not list, inside a hidden partition.

One-sided pieces (a left gauntlet, a right bracer, a pauldron) take their own
equip slot from their armor or clothing type. Pauldrons rest on the
shoulders and hide nothing.

See: docs/commentary/asset_convert_armor.md#morrowind-skin-fill
See: docs/commentary/asset_convert_armor.md#body-slot-layout
"""

from typing import NamedTuple

from asset_convert.character.skyrim_overrides import (SBP_30_HEAD, SBP_32_BODY, SBP_33_HANDS, SBP_34_FOREARMS,
                                                      SBP_37_FEET, SBP_38_CALVES,
                                                      SBP_49_LOWER_BODY, SBP_57_LEFT_PAULDRON,
                                                      SBP_58_RIGHT_PAULDRON, SBP_59_RIGHT_HAND, SBP_60_RIGHT_FOREARM)

#: INDX body-part slot -> the Skyrim body partitions its skin overlaps, measured on malebody_0.
PART_PARTITIONS = {2: (SBP_32_BODY,), 3: (SBP_32_BODY,), 4: (SBP_49_LOWER_BODY,),
                   5: (SBP_49_LOWER_BODY,), 6: (SBP_59_RIGHT_HAND,), 7: (SBP_33_HANDS,),
                   8: (SBP_60_RIGHT_FOREARM,), 9: (SBP_34_FOREARMS,),
                   11: (SBP_32_BODY, SBP_60_RIGHT_FOREARM), 12: (SBP_32_BODY, SBP_34_FOREARMS),
                   13: (SBP_32_BODY,), 14: (SBP_32_BODY,), 15: (SBP_37_FEET,),
                   16: (SBP_37_FEET,), 17: (SBP_38_CALVES,), 18: (SBP_38_CALVES,),
                   19: (), 20: (), 21: (SBP_49_LOWER_BODY,),
                   22: (SBP_49_LOWER_BODY,), 23: (SBP_32_BODY,), 24: (SBP_32_BODY,)}

#: Fill-only reach: groin and upper legs start above Oblivion's waist cut, the neck runs up the head, knees top the calves.
FILL_REACH = {2: (SBP_30_HEAD,), 4: (SBP_32_BODY,), 19: (SBP_38_CALVES,), 20: (SBP_38_CALVES,),
              21: (SBP_32_BODY,), 22: (SBP_32_BODY,)}

#: Every Skyrim body partition a part can overlap.
BODY_PARTITIONS = frozenset(p for parts in PART_PARTITIONS.values() for p in parts)

#: (the slot hiding it, the partitions it holds) per skin file: torso, legs, calves, hands, feet, head.
SKIN_FILES = ((SBP_32_BODY, frozenset({SBP_32_BODY, SBP_34_FOREARMS, SBP_60_RIGHT_FOREARM})),
              (SBP_49_LOWER_BODY, frozenset({SBP_49_LOWER_BODY})), (SBP_38_CALVES, frozenset({SBP_38_CALVES})),
              (SBP_33_HANDS, frozenset({SBP_33_HANDS})), (SBP_59_RIGHT_HAND, frozenset({SBP_59_RIGHT_HAND})),
              (SBP_37_FEET, frozenset({SBP_37_FEET})), (SBP_30_HEAD, frozenset({SBP_30_HEAD})))

#: (record signature, AODT/CTDT type) -> the Skyrim slot of a one-sided piece.
SIDED_SLOTS = {('ARMO', 2): SBP_57_LEFT_PAULDRON, ('ARMO', 3): SBP_58_RIGHT_PAULDRON,
               ('ARMO', 6): SBP_33_HANDS, ('ARMO', 7): SBP_59_RIGHT_HAND,
               ('ARMO', 9): SBP_33_HANDS, ('ARMO', 10): SBP_59_RIGHT_HAND,
               ('CLOT', 5): SBP_59_RIGHT_HAND, ('CLOT', 6): SBP_33_HANDS}

#: (record signature, CTDT type) -> the INDX parts its equip slot reserves whatever the record lists.
SLOT_RESERVED_PARTS = {('CLOT', 4): (3, 4, 5, 11, 12, 13, 14, 19, 20, 21, 22),
                       ('CLOT', 7): (4, 21, 22)}

#: Sided slots that hide no body section.
_DISPLAY_ONLY = frozenset({SBP_57_LEFT_PAULDRON, SBP_58_RIGHT_PAULDRON})

#: INDX slot of the neck: the skin a head-hiding Morrowind helm leaves showing.
NECK_PART = 2

#: TES4 BMDT Head bit; it converts to Skyrim slot 30 (BIPED_SLOT_MAP).
_TES4_HEAD_BIT = 0x1

#: Biped slot of BOD2 bit 0.
_FIRST_SLOT = 30


def wearable_kind(rec: dict):
    """(record signature, AODT/CTDT type) of a Morrowind wearable, or None."""
    kind = rec.get('MorrowindWearableType', '').strip()
    if not kind.isdigit():
        return None
    return rec.get('Signature', '').strip(), int(kind)


def sided_slot(rec: dict):
    """The Skyrim slot a one-sided Morrowind piece takes, or None."""
    return SIDED_SLOTS.get(wearable_kind(rec))


def part_slots(rec: dict) -> list:
    """The INDX slots a Morrowind wearable covers: its parts plus its equip slot's reserved parts.

    Empty for a pauldron, or a record with no parts.
    See: docs/commentary/asset_convert_armor.md#morrowind-skin-fill
    """
    count = int(rec.get('MorrowindPartCount', '0') or 0)
    if not count or sided_slot(rec) in _DISPLAY_ONLY:
        return []
    slots = [int(rec[f'MorrowindPart[{i}].Slot']) for i in range(count)]
    return slots + [p for p in SLOT_RESERVED_PARTS.get(wearable_kind(rec), ()) if p not in slots]


def head_slots(biped_flags: int) -> frozenset:
    """{slot 30} when TES4 BMDT flags claim the Head, which the ARMA then hides; else empty."""
    return frozenset({SBP_30_HEAD}) if biped_flags & _TES4_HEAD_BIT else frozenset()


def covered_partitions(slots) -> frozenset:
    """The Skyrim body partitions the parts in `slots` overlap."""
    return frozenset(p for slot in slots for p in PART_PARTITIONS.get(slot, ()))


def hidden_skin(partitions) -> frozenset:
    """The skin partitions hidden by claiming `partitions`.

    See: docs/commentary/asset_convert_armor.md#body-slot-layout
    """
    return frozenset(p for slot, held in SKIN_FILES
                     for p in (held if slot in partitions else held & partitions))


def coverage_bits(slots) -> int:
    """BOD2 bits of the body partitions the parts in `slots` overlap."""
    bits = 0
    for partition in covered_partitions(slots):
        bits |= 1 << (partition - _FIRST_SLOT)
    return bits


class SkinFill(NamedTuple):
    """A Morrowind worn piece's skin fill: the partitions its ARMA hides, the parts it covers."""

    partitions: frozenset
    covered: frozenset

    def shown(self) -> list:
        """The INDX parts whose skin shows in the hidden partitions, `FILL_REACH` counted."""
        return [slot for slot, parts in PART_PARTITIONS.items()
                if slot not in self.covered
                and self.partitions.intersection(parts + FILL_REACH.get(slot, ()))]

    def over_body(self) -> frozenset:
        """Skin partitions the body goes on drawing under a covered part that claims none: the calves in greaves."""
        return frozenset(p for slot in self.covered if PART_PARTITIONS.get(slot) == ()
                         for p in FILL_REACH[slot]) - self.partitions
