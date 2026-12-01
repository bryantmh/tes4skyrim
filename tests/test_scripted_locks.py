"""Door locks: which source level needs a key, and which doors a script locks for the AI to pass.

See: docs/commentary/tes5_import_world.md#lock-levels
See: docs/commentary/tes5_import_actors.md#scripted-locks
"""
from tes5_import.base.constants import FALLOUT_KEY_LEVEL, map_lock_level
from tes5_import.base.scripted_locks import index_scripted_locks, is_scripted_lock_door, lock_levels


def test_oblivion_100_needs_a_key_but_fallout_100_is_master():
    """Oblivion's 100 is Requires Key; FO3/FNV keep 255 for that and 100 is Very Hard."""
    assert map_lock_level(100) == 255
    assert map_lock_level(100, key_level=FALLOUT_KEY_LEVEL) == 100
    assert map_lock_level(255, key_level=FALLOUT_KEY_LEVEL) == 255
    assert map_lock_level(25, key_level=FALLOUT_KEY_LEVEL) == 25


def test_lock_calls_are_found_by_name_with_their_level():
    """`Ref.Lock n` names the ref at level n (bare: -1); escaped tabs, comments and Unlock do not."""
    text = ('CG02ReactorStairDoor.SetOpenState 0\\r\\n\\tCG02ReactorStairDoor.Lock 100\\r\\n'
            '; OtherDoor.lock\\r\\nX.unlock\\r\\nCellDoor.lock')
    assert lock_levels(text) == {'cg02reactorstairdoor': 100, 'celldoor': -1}


def _refs():
    """A door locked at 100, a container, a door no script names, a door locked at 255, one authored 255 locked bare."""
    return [{'FormID': '000744B8', 'EditorID': 'StairDoor', 'NAME': '00002130'},
            {'FormID': '00000AAA', 'EditorID': 'Chest', 'NAME': '00000BBB'},
            {'FormID': '00000CCC', 'EditorID': 'OtherDoor', 'NAME': '00002130'},
            {'FormID': '00000DDD', 'EditorID': 'KeyDoor', 'NAME': '00002130'},
            {'FormID': '00000EEE', 'EditorID': 'BareDoor', 'NAME': '00002130', 'XLOC.Level': '255'}]


def test_placed_doors_a_script_locks_are_marked_but_not_requires_key_in_fallout():
    """Only door refs a script locks are marked; with Fallout's key level a 255 lock is not."""
    by_type = {'QUST': [{'Stage[0].Log[0].ResultScript':
                         'StairDoor.Lock 100\\r\\nChest.lock\\r\\nKeyDoor.Lock 255\\r\\nBareDoor.lock'}],
               'DOOR': [{'FormID': '00002130'}], 'REFR': _refs()}
    assert index_scripted_locks(by_type, {}) == 3
    assert index_scripted_locks(by_type, {}, FALLOUT_KEY_LEVEL) == 1
    assert [is_scripted_lock_door(r) for r in by_type['REFR']] == [True, False, False, False, False]
