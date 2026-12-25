"""Area bursts, enchantment charges and the charge time of a hand spell."""

import struct

import pytest

from tes5_import.record_types import equipment, magic, magic_art
from tes5_import.record_types.magic_art_morrowind import FIRE_BURST, FROST_BURST, area_burst


def _sub(blob: bytes, tag: bytes) -> bytes:
    """The data of the first `tag` subrecord in `blob`."""
    at = blob.index(tag)
    size = struct.unpack_from('<H', blob, at + 4)[0]
    return blob[at + 6:at + 6 + size]


class _Writer:
    """Keeps the records a companion writes."""

    def __init__(self):
        self.records = []

    def derive_formid(self, _sig, _key):
        """A fixed id."""
        return 0x01000800

    def add_record(self, sig, blob):
        """Keep one record."""
        self.records.append((sig, blob))


@pytest.mark.parametrize('index, area, mesh', [
    ('14', 'VFX_DestructArea', FIRE_BURST), ('16', 'VFX_FrostArea', FROST_BURST), ('41', '', '')])
def test_a_morrowind_effect_bursts_by_its_area_visual(index, area, mesh):
    """Fire Damage outranks the generic destruction visual; no visual, no burst."""
    assert area_burst({'MorrowindEffectIndex': index, 'MorrowindArt.Area': area}) == mesh


def test_a_morrowind_burst_is_an_explosion_without_force(tmp_path):
    """The EXPL plays the borrowed mesh and pushes nobody."""
    writer = _Writer()
    magic_art.begin(writer, str(tmp_path), [])
    assert magic_art.explosion({'MorrowindEffectIndex': '16', 'MorrowindArt.Area': 'VFX_FrostArea'})
    sig, blob = writer.records[0]
    assert sig == 'EXPL' and _sub(blob, b'MODL')[:-1].decode() == FROST_BURST
    assert struct.unpack_from('<f', _sub(blob, b'DATA'), 24)[0] == 0.0


def test_a_morrowind_weapon_holds_its_enchantments_charge():
    """WPDT's number is the enchanting capacity; TES4's is the pool."""
    equipment.set_ench_index([{'FormID': '00000AAA', 'ENIT.Charge': '200'}])
    weapon = {'ENAM': '00000AAA', 'ANAM': '14'}
    try:
        assert equipment.enchantment_charge(dict(weapon, MorrowindWeaponType='5')) == 200
        assert equipment.enchantment_charge(weapon) == 14
    finally:
        equipment.set_ench_index([])


@pytest.mark.parametrize('kind, cost, manual', [('2', '16', 1), ('1', '37', 1), ('2', '0', 0), ('3', '40', 0)])
def test_a_charged_enchantment_keeps_its_authored_cost(kind, cost, manual):
    """A weapon's or staff's cost is written No Auto-Calc; apparel and a cost of 0 stay computed."""
    enit = _sub(equipment.convert_ENCH({'FormID': '1', 'ENIT.Type': kind, 'ENIT.Cost': cost}), b'ENIT')
    assert struct.unpack_from('<II', enit) == (int(cost), manual)


@pytest.mark.parametrize('kind, seconds', [('0', 0.5), ('2', 0.0), ('4', 0.0)])
def test_only_a_hand_spell_takes_time_to_charge(kind, seconds):
    """A Spell charges half a second as vanilla's do; a power and an ability do not."""
    spit = _sub(equipment.convert_SPEL({'FormID': '1', 'EditorID': 'x', 'SPIT.Type': kind}), b'SPIT')
    assert struct.unpack_from('<f', spit, 12)[0] == seconds


@pytest.mark.parametrize('area, written', [(0, 0), (1, 0), (5, 8), (20, 20)])
def test_a_strikes_area_holds_the_one_struck(area, written):
    """Skyrim loses a strike's whole enchantment when its area is under 6 feet."""
    effect = {'EffectCount': '1', 'Effect[0].Type': 'Touch', 'Effect[0].Area': str(area)}
    assert equipment.slot_area(effect, 0, 1) == written
    assert equipment.slot_area(effect, 0, None) == area


def test_a_nameless_enchantment_is_called_by_its_first_effect():
    """The enchanting menu lists learned enchantments by name, and the sources give most none."""
    magic.register_mgef_formids([{'EditorID': 'FIDG', 'FormID': '0000F1D6', 'FULL': 'Fire Damage'}])
    blob = equipment.convert_ENCH({'FormID': '1', 'ENIT.Type': '3', 'EffectCount': '1', 'Effect[0].EFID': 'FIDG'})
    assert _sub(blob, b'FULL') == b'Fire Damage\0'
