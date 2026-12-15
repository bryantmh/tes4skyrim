"""Which hair is fitted through a beast race's own head pair, and the human head the shipped field was built from.

Light on purpose: the import stage routes hair by these names without loading the fitting code.
See: docs/commentary/asset_convert_armor.md#race-packs
"""

from pathlib import Path

#: The Oblivion head the shipped field was built from (relative to characters\).
OB_HEAD_MESH = Path('imperial') / 'headhuman.nif'

#: race -> (OB head rel, SK mesh name per gender, SK ear-box key or None); no orc pack: orcs share the human head.
RACE_PACKS = {
    'khajiit': (('khajiit', 'headkhajiit.nif'),
                {'male': 'maleheadkhajiit.nif',
                 'female': 'femaleheadkhajiit.nif'}, 'khajiit'),
    'argonian': (('argonian', 'headargonian.nif'),
                 {'male': 'maleheadargonian.nif',
                  'female': 'femaleheadargonian.nif'}, None),
}


def fit_race_for_hair(edid: str):
    """The race pack a hair record is fitted with, or None (human), matched on its EditorID like HDPT RNAM routing."""
    low = (edid or '').lower()
    for race in RACE_PACKS:
        if race in low:
            return race
    return None
