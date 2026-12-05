"""A weather's authored precipitation model becomes its camera-attached visual effect.

See: docs/commentary/tes5_import_weather.md#precipitation-models
"""

import struct

from tes5_import.record_types import weather_effect
from tes5_import.record_types.weather import convert_WTHR

#: Vanilla RainStormParticles, the SPGD a thundering rain weather stands on.
RAIN_STORM = 0x0010780F


class FakeWriter:
    """Records what the converter writes; FormIDs count up from 0xF00."""

    def __init__(self):
        """Start with nothing written."""
        self.records, self.ids = [], {}

    def derive_formid(self, site, key):
        """A stable id per (site, key)."""
        return self.ids.setdefault((site, key), 0xF00 + len(self.ids))

    def add_record(self, sig, blob):
        """Keep the packed record."""
        self.records.append((sig, blob))


def _subs(blob: bytes) -> dict:
    """{signature: payload} of a packed record's subrecords (first of each)."""
    out, pos = {}, 24
    while pos < len(blob):
        sig, size = blob[pos:pos + 4], struct.unpack_from('<H', blob, pos + 4)[0]
        out.setdefault(sig, blob[pos + 6:pos + 6 + size])
        pos += 6 + size
    return out


def _weather(model='', classification='2', form_id='00000200'):
    """A minimal TES4 weather export record."""
    return {'Signature': 'WTHR', 'FormID': form_id, 'RecordFlags': '0', 'EditorID': 'W' + form_id,
            'Model.MODL': model, 'DATA.Classification': classification, 'DATA.ThunderFrequency': '100',
            'DATA.PrecipBeginFadeIn': '205', 'DATA.PrecipEndFadeOut': '50'}


def _setup(tmp_path):
    """A source mesh tree holding a plain particle model and a mesh-particle one; a fresh writer."""
    sky = tmp_path / 'meshes' / 'sky'
    sky.mkdir(parents=True)
    (sky / 'ashstorm.nif').write_bytes(b'Gamebryo File Format\x00NiParticleSystem\x00')
    (sky / 'rainheavy.nif').write_bytes(b'Gamebryo File Format\x00NiMeshParticleSystem\x00')
    weather_effect.begin([tmp_path / 'meshes'])
    return FakeWriter()


def _ids(blob: bytes) -> tuple:
    """(MNAM, NNAM, visual effect begin, end) of a converted weather."""
    subs = _subs(blob)
    data = subs[b'DATA']
    return (struct.unpack('<I', subs[b'MNAM'])[0], struct.unpack('<I', subs[b'NNAM'])[0], data[15], data[16])


def test_a_particle_model_rides_the_camera_whatever_the_classification(tmp_path):
    """Ash (Cloudy) and a sandstorm (Rainy) both show their own model, with no shader rain, one effect per model."""
    writer = _setup(tmp_path)
    ash, _ = convert_WTHR(_weather('Sky\\Ashstorm.nif', '2'), writer)
    sand, _ = convert_WTHR(_weather('Sky\\Ashstorm.nif', '4', '00000201'), writer)
    effect = writer.ids[('WTHR_RFCT', 'sky\\ashstorm.nif')]
    assert _ids(ash) == _ids(sand) == (0, effect, 205, 50)
    assert [sig for sig, _blob in writer.records] == ['ARTO', 'RFCT']
    art = dict(writer.records)
    assert _subs(art['RFCT'])[b'DATA'] == struct.pack('<3I', writer.ids[('WTHR_ARTO', 'sky\\ashstorm.nif')], 0, 6)
    assert _subs(art['ARTO'])[b'MODL'].rstrip(b'\x00').lower().endswith(b'\\sky\\ashstorm.nif')


def test_mesh_particle_rain_keeps_the_shader_precipitation(tmp_path):
    """Rain streaks stay Skyrim's SPGD; so does a weather whose model no source tree holds."""
    writer = _setup(tmp_path)
    rain, _ = convert_WTHR(_weather('Sky\\RainHeavy.nif', '4'), writer)
    lost, _ = convert_WTHR(_weather('Sky\\Missing.nif', '4', '00000201'), writer)
    assert _ids(rain) == _ids(lost) == (RAIN_STORM, 0, 0, 0)
    assert writer.records == []
