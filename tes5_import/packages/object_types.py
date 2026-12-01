"""Package object types (PTDT / PLDT type 2 / 5) of the source game, read as Skyrim's.

Each game numbers object kinds its own way: Oblivion has Apparatus at 2, so
its Furniture (12) is Skyrim's Ammo; Fallout's list differs again
(object_types_falloutnv). A raw value is always read through its own game.

See: docs/commentary/tes5_import_package.md#fallout-object-types
"""

from ..record_types.world_falloutnv import is_fallout_source
from .object_types_falloutnv import (FALLOUT_OBJTYPE_ACTORS, FALLOUT_OBJTYPE_FURNITURE, FALLOUT_OBJTYPE_ITEMS,
                                     FALLOUT_TO_TES5_OBJECT_TYPE)

#: TES4 object type -> Skyrim wbObjectTypeEnum (xEdit wbDefinitionsTES4.pas vs wbDefinitionsTES5.pas).
TES4_TO_TES5_OBJECT_TYPE = {
    0: 0,    # None
    1: 1,    # Activators
    2: 0,    # Apparatus            -> (no TES5 kind)
    3: 2,    # Armor
    4: 3,    # Books
    5: 17,   # Clothing             -> All: Wearable (Skyrim clothes are ARMO)
    6: 4,    # Containers
    7: 5,    # Doors
    8: 6,    # Ingredients
    9: 7,    # Lights
    10: 8,   # Miscellaneous
    11: 9,   # Flora
    12: 10,  # Furniture
    13: 11,  # Weapons: Any
    14: 12,  # Ammo
    15: 25,  # NPCs                 -> Actors: Any
    16: 25,  # Creatures            -> Actors: Any
    17: 0,   # Soul Gems            -> (no TES5 kind)
    18: 13,  # Keys
    19: 14,  # Alchemy
    20: 15,  # Food
    21: 16,  # All: Combat Wearable
    22: 17,  # All: Wearable
    23: 18,  # Weapons: None
    24: 19,  # Weapons: Melee
    25: 20,  # Weapons: Ranged
    26: 21,  # Spells: Any
    27: 22,  # Spells: Range Target
    28: 23,  # Spells: Range Touch
    29: 24,  # Spells: Range Self
    30: 21, 31: 21, 32: 21, 33: 21, 34: 21, 35: 21,   # Spells: School X -> Any
}

#: TES4 object types an actor picks up.
TES4_OBJTYPE_ITEMS = frozenset({3, 4, 5, 8, 9, 10, 13, 14, 17, 18, 19, 20, 21, 22, 23, 24, 25})
#: TES4 object types an actor sits on.
TES4_OBJTYPE_FURNITURE = frozenset({12})
#: TES4 object types that are actors.
TES4_OBJTYPE_ACTORS = frozenset({15, 16})


def skyrim_object_type(value: int) -> int:
    """The Skyrim object type for the source game's `value`; 0 when Skyrim has none."""
    table = FALLOUT_TO_TES5_OBJECT_TYPE if is_fallout_source() else TES4_TO_TES5_OBJECT_TYPE
    return table.get(int(value), 0)


def object_type_kind(value: int) -> str:
    """'actor' / 'item' / 'furniture' / '' for the source game's object type `value`."""
    fallout = is_fallout_source()
    if value in (FALLOUT_OBJTYPE_ACTORS if fallout else TES4_OBJTYPE_ACTORS):
        return 'actor'
    if value in (FALLOUT_OBJTYPE_ITEMS if fallout else TES4_OBJTYPE_ITEMS):
        return 'item'
    if value in (FALLOUT_OBJTYPE_FURNITURE if fallout else TES4_OBJTYPE_FURNITURE):
        return 'furniture'
    return ''
