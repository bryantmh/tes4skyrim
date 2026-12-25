"""The choice to split two-handed gauntlets into a left and a right item, and which steps a changed choice asks for.

See: docs/commentary/asset_convert_armor.md#split-gauntlets
"""

import os

#: conversion_config.json key: split two-handed gauntlets into a left and a right item.
CONFIG_KEY = 'splitGauntlets'

#: conversion_config.json key: the body-slot patch does the same to Skyrim's own load order.
SKYRIM_KEY = 'splitSkyrimGauntlets'

#: What an export split, beside its record files; there exactly when the export was made with the split on.
PAIRS_NAME = '_HAND_PAIRS.json'

#: The steps that follow the choice: the records, the halves' meshes, and what reads the records.
STEPS = ('export', 'meshes', 'import', 'scripts')

#: A record file every Fallout export holds and no Oblivion one does.
_FALLOUT_FILE = 'TERM.txt'

#: What the plugins whose own gloves stay as they are start with: Morroblivion's patch splits its pairs itself.
_OWN_WHOLE = ('morrowind', 'redguard')


def applies(folder) -> bool:
    """Whether the split covers the TES4 export at `folder`: any but Fallout's."""
    return not os.path.isfile(os.path.join(folder, _FALLOUT_FILE))


def splits_own(plugin: str) -> bool:
    """Whether `plugin`'s own gauntlets split, rather than only its uses of its masters'."""
    return not plugin.lower().startswith(_OWN_WHOLE)


def owed(folder, wanted: bool) -> list:
    """The steps to run again because `folder`'s export was made with the other choice; [] when it matches."""
    exported = os.path.isfile(os.path.join(folder, 'ARMO.txt')) and applies(folder)
    split = os.path.isfile(os.path.join(folder, PAIRS_NAME))
    return list(STEPS) if exported and split != wanted else []
