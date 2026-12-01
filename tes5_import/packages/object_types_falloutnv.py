"""FO3/FNV package object types (PTDT / PLDT type 2 / 5), an enum of their own.

Fallout dropped Oblivion's Apparatus and Soul Gems, reordered the weapon kinds
and renamed spells Actor Effects, so no Oblivion value means the same thing.
Values from xEdit wbDefinitionsFO3.pas / wbDefinitionsFNV.pas wbObjectTypeEnum.

See: docs/commentary/tes5_import_package.md#fallout-object-types
"""

#: FO3/FNV object type -> Skyrim wbObjectTypeEnum (wbDefinitionsTES5.pas).
FALLOUT_TO_TES5_OBJECT_TYPE = {
    0: 0,    # NONE
    1: 1,    # Activators
    2: 2,    # Armor
    3: 3,    # Books
    4: 17,   # Clothing             -> All: Wearable (Skyrim clothes are ARMO)
    5: 4,    # Containers
    6: 5,    # Doors
    7: 6,    # Ingredients
    8: 7,    # Lights
    9: 8,    # Misc
    10: 9,   # Flora
    11: 10,  # Furniture
    12: 11,  # Weapons: Any
    13: 12,  # Ammo
    14: 25,  # NPCs                 -> Actors: Any
    15: 25,  # Creatures            -> Actors: Any
    16: 13,  # Keys
    17: 14,  # Alchemy
    18: 15,  # Food
    19: 16,  # All: Combat Wearable
    20: 17,  # All: Wearable
    21: 20,  # Weapons: Ranged
    22: 19,  # Weapons: Melee
    23: 18,  # Weapons: NONE
    24: 21,  # Actor Effects: Any
    25: 22,  # Actor Effects: Range Target
    26: 23,  # Actor Effects: Range Touch
    27: 24,  # Actor Effects: Range Self
    28: 25,  # Actors: Any (FNV numbering)
    29: 25,  # Actors: Any (FO3 numbering)
}

#: Fallout object types an actor picks up.
FALLOUT_OBJTYPE_ITEMS = frozenset({2, 3, 4, 7, 8, 9, 12, 13, 16, 17, 18, 19, 20, 21, 22, 23})
#: Fallout object types an actor sits on.
FALLOUT_OBJTYPE_FURNITURE = frozenset({11})
#: Fallout object types that are actors.
FALLOUT_OBJTYPE_ACTORS = frozenset({14, 15, 28, 29})
