"""FNV recipes: the COBJ, bench and script shapes."""

import struct

from script_convert.pipeline import build_vmad_object_script
from tes5_import.record_types import recipe_falloutnv as recipes


class _Writer:
    """The two writer calls the recipe pass makes."""

    def __init__(self):
        """Nothing written yet."""
        self.records = {}
        self.next = 0x01000800

    def derive_formid(self, site, key):
        """The next free id."""
        self.next += 1
        return self.next

    def add_record(self, sig, blob):
        """Keep `blob` under its group."""
        self.records.setdefault(sig, []).append(blob)


def _subs(blob: bytes) -> list:
    """[(signature, payload)] of one packed record."""
    out, i = [], 24
    while i < len(blob):
        size = struct.unpack_from('<H', blob, i + 4)[0]
        out.append((blob[i:i + 4].decode(), blob[i + 6:i + 6 + size]))
        i += 6 + size
    return out


def _category(fid: str, edid: str) -> dict:
    """One RCCT export record."""
    return {'FormID': fid, 'EditorID': edid, 'FULL': edid, 'DATA.Subcategory': '254'}


def _recipe(outputs: list, **extra) -> dict:
    """One RCPE export record in the workbench category, from MISC 10."""
    rec = {'FormID': '00000100', 'EditorID': 'R', 'FULL': 'Recipe', 'DATA.Category': '00000001',
           'DATA.Skill': '-1', 'DATA.Level': '0', 'IngredientCount': '1', 'Ingredient[0].Item': '00000010',
           'Ingredient[0].Count': '2', 'OutputCount': str(len(outputs))}
    for i, (item, count) in enumerate(outputs):
        rec[f'Output[{i}].Item'], rec[f'Output[{i}].Count'] = item, str(count)
    return {**rec, **extra}


def _placed_bench() -> dict:
    """A workbench script, its activator and two placed copies, the exterior one first by FormID."""
    return {'SCPT': [{'FormID': '00000020', 'SCTX': 'Begin OnActivate\\r\\n  player.ShowRecipeMenu WorkbenchRecipes'}],
            'ACTI': [{'FormID': '00000021', 'SCRI': '00000020'}],
            'REFR': [{'FormID': '00000030', 'NAME': '00000021', 'ParentWRLD': '0000003C', 'PosZ': '5.0'},
                     {'FormID': '00000031', 'NAME': '00000021', 'ParentCELL': '0000003D', 'PosZ': '100.0'}]}


def _build(recipe: dict) -> tuple:
    """(writer, bench properties, by_type) after converting `recipe`."""
    by_type = {'RCCT': [_category('00000001', 'WorkbenchRecipes'), _category('00000002', 'CampfireRecipes')],
               'RCPE': [recipe],
               'MISC': [{'FormID': f, 'EditorID': f'M{f}'} for f in ('00000010', '00000011', '00000012')],
               **_placed_bench()}
    writer = _Writer()
    props = recipes.create_recipe_benches(writer, None, by_type, None)
    recipes.create_recipes(writer, by_type, None)
    return writer, props, by_type


def test_each_bench_is_a_persistent_reference_under_its_activator():
    """The workbench's script binds a persistent copy of its bench placed below the interior activator."""
    writer, props, by_type = _build(_recipe([('00000011', 1)]))
    ref = by_type['REFR'][-1]
    assert props == {'TES4BenchRefWorkbenchRecipes': int(ref['FormID'], 16)}
    assert ref['ParentCELL'] == '0000003D' and float(ref['PosZ']) == 100.0 - 10000.0
    assert int(ref['RecordFlags']) & 0x400
    assert len(writer.records['FURN']) == 2 and len(writer.records['KYWD']) == 1


def test_single_output_cobj():
    """Ingredients, output, bench keyword and count land in the COBJ."""
    writer, _, _ = _build(_recipe([('00000011', 3)]))
    subs = dict(_subs(writer.records['COBJ'][0]))
    assert struct.unpack('<Ii', subs['CNTO']) == (0x10, 2)
    assert struct.unpack('<I', subs['CNAM'])[0] == 0x11
    assert struct.unpack('<H', subs['NAM1'])[0] == 3
    assert 'MISC' not in writer.records


def test_several_outputs_make_a_bundle():
    """Two outputs create one token item whose script holds both."""
    writer, _, _ = _build(_recipe([('00000011', 3), ('00000012', 5)]))
    token = writer.records['MISC'][0]
    cobj = dict(_subs(writer.records['COBJ'][0]))
    assert struct.unpack('<I', cobj['CNAM']) == struct.unpack_from('<I', token, 12)
    assert b'TES4_RecipeBundle' in dict(_subs(token))['VMAD']
    assert struct.pack('<ii', 3, 5) in dict(_subs(token))['VMAD']


def test_perk_condition_reads_the_stand_in_global():
    """HasPerk becomes GetGlobalValue, keeping the operator and comparand."""
    raw = struct.pack('<B3xfH2xIIII', 0, 1.0, 449, 0x1234, 0, 0, 0)
    writer, _, _ = _build(_recipe([('00000011', 1)], ConditionCount='1', **{'Condition[0].Raw': raw.hex()}))
    ctda = dict(_subs(writer.records['COBJ'][0]))['CTDA']
    assert struct.unpack_from('<fH', ctda, 4) == (1.0, 74)
    assert struct.unpack_from('<I', ctda, 12)[0] != 0x1234


def test_int_array_property():
    """An 'ints' property is VMAD type 13 with its count."""
    vmad = build_vmad_object_script('S', value_props={'C': ('ints', [7, 9])})
    assert vmad.endswith(struct.pack('<BBIii', 13, 1, 2, 7, 9))
