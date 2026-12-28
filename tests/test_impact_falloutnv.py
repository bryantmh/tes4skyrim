"""FO3/FNV explosions as imported.

See: docs/commentary/tes4_export_falloutnv.md#explosions
"""

from tes5_import.record_types.impact_falloutnv import flatten_blast_areas


def _enchantment(fid: str) -> dict:
    """An ENCH burning everyone within 15 feet."""
    return {'FormID': fid, 'EffectCount': '1', 'Effect[0].Area': '15', 'Effect[0].Magnitude': '6'}


def test_only_a_blasts_own_enchantment_loses_its_area():
    """One a weapon carries too, or alone, keeps its area; magnitudes stay."""
    blast, shared, weapon = _enchantment('01000001'), _enchantment('01000002'), _enchantment('01000003')
    by_type = {'ENCH': [blast, shared, weapon],
               'EXPL': [{'EITM': '01000001'}, {'EITM': '01000002'}, {'EITM': '00000000'}],
               'WEAP': [{'EITM': '01000002'}, {'EITM': '01000003'}]}
    assert flatten_blast_areas(by_type) == 1
    assert [rec['Effect[0].Area'] for rec in by_type['ENCH']] == ['0', '15', '15']
    assert blast['Effect[0].Magnitude'] == '6'
