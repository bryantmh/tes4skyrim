"""Survival Mode's lists for a converted plugin: where it can snow, which worlds are Oblivion, what is a fire."""

from tes5_import.record_types import survival_mode as survival


def _region(fid, weathers, areas=1):
    """A region with an outline whose weather list names `weathers` by FormID."""
    rec = {'FormID': fid, 'AreaCount': str(areas)}
    return {**rec, **{f'RegionData[0].Weather[{i}].FormID': w for i, w in enumerate(weathers)}}


def test_only_regions_whose_weather_can_be_snow_are_cold():
    """A snow weather counts; rain and a snow class that drops nothing do not, nor does a region with no outline."""
    plugin = {'WTHR': [{'FormID': '01000001', 'DATA.Classification': '8', 'Model.MODL': 'Snow.NIF'},
                       {'FormID': '01000003', 'DATA.Classification': '8'}, {'FormID': '01000002', 'DATA.Classification': '4'}],
              'REGN': [_region('01000010', ['01000002', '01000001']), _region('01000011', ['01000002', '01000003']),
                       _region('01000012', ['01000001'], areas=0),
                       {'FormID': '01000013', 'AreaCount': '1', 'RegionData[0].Weather[0].MorrowindType': '9'}]}
    assert [fid & 0xFFFFFF for fid in survival.snow_regions(plugin, {})] == [0x10, 0x13]
    assert [fid & 0xFFFFFF for fid in survival.fake_snow(plugin)] == [3]


def test_open_fires_give_heat_and_torches_do_not():
    """Each game's open fires are found by model; its torches, hydrants and burnt things are not."""
    models = [chr(92).join(path) for path in (('Fire', 'FireOpenMedium.nif'), ('Fire', 'FireTorchLarge.nif'),
              ('Clutter', 'Barrel02fireLight.NIF'), ('Effects', '', 'Ambient', 'FXFireSmall01.NIF'),
              ('StreetDressing', 'FireHydrant01.NIF'), ('l', 'Light_Fire.NIF'))]
    plugin = {'ACTI': [{'FormID': f'0100000{i}', 'Model.MODL': model} for i, model in enumerate(models)]}
    assert [fid & 0xFF for fid in survival.fires(plugin, {})] == [0, 2, 3, 5]
