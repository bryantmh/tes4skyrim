"""The body-slot patch's slot rules for races and items.

See: docs/commentary/asset_convert_armor.md#body-slot-layout
"""

import struct
from types import SimpleNamespace

from tools.creature import patch_body_slots
from tools.creature.patch_body_slots import EXTRAS, extended, list_presets
from tools.creature.patch_records import Source
from tools.esm.tes5_esm_reader import Sub

#: BOD2 of a vanilla playable race: slots 32, 33, 34, 36, 39 and 61.
_PLAYABLE_RACE = 0x8000025C


def test_races_draw_right_hand_and_pauldrons_in_first_person():
    """A race drawing hands in first person gains 59, the right forearm 60 and the pauldrons' 57/58, nothing else."""
    assert extended(_PLAYABLE_RACE, EXTRAS['RACE']) == _PLAYABLE_RACE | (1 << 27) | (1 << 28) | (1 << 29) | (1 << 30)


def test_items_never_gain_pauldron_slots():
    """Gloves gain 59 alone; a race with no hand slot gains nothing."""
    assert extended(1 << 3, EXTRAS['ARMO']) == (1 << 3) | (1 << 29)
    assert extended(1 << 2, EXTRAS['RACE']) == 1 << 2


def test_a_converted_plugins_preset_joins_the_winning_race():
    """The race keeps its own presets, gains the plugin's last, and its map reaches the plugin."""
    race = SimpleNamespace(subrecords=[Sub('RPRM', struct.pack('<I', 0x5B4F8)), Sub('RPRF', b'last')])
    src = Source(race, 'Skyrim.esm', {0: 0}, {}, False)
    header = SimpleNamespace(subrecords=[Sub('MAST', b'Skyrim.esm\0')])
    list_presets({0x13748: src}, [('Redguard.esm', header, {0x13748: [0x01123456]})], ['Skyrim.esm', 'Redguard.esm'])
    assert [struct.unpack('<I', sub.data)[0] for sub in race.subrecords[:2]] == [0x5B4F8, 0x01123456]
    assert (race.subrecords[2].type, src.to_merged) == ('RPRF', {0: 0, 1: 1})


def test_skyrims_clothes_keep_their_models():
    """A sleeved outfit's addon gains slots alone: its models, their hashes and its textures stay Skyrim's."""
    worn = [('MOD2', b'Clothes/Farm/robe_1.nif\0'), ('MO2T', bytes(12)), ('MOD3', b'Clothes/Farm/robef_1.nif\0'), ('MO3S', bytes(4))]
    subs = [Sub('BODT', struct.pack('<III', 1 << 2 | 1 << 4, 0, 2)), *(Sub(sig, data) for sig, data in worn)]
    rec = SimpleNamespace(type='ARMA', form_id=0x261C2, flags=0, form_version=44, subrecords=subs)
    written = []
    patch = SimpleNamespace(resolved={0x261C2: Source(rec, 'Skyrim.esm', {0: 0}, {}, False)}, warnings=[],
                            emit=lambda src, form_id, body: written.append(body))
    assert patch_body_slots._Patch.extend_items(patch, set()) == 1
    for sig, data in worn:
        assert sig.encode() + struct.pack('<H', len(data)) + data in written[0]
    assert struct.pack('<I', 1 << 2 | 1 << 4 | 1 << 19 | 1 << 30) in written[0]
