"""FO3/FNV explosions that leave radiation behind, as an object the converted explosion places.

An EXPL's radiation block (level, dissipation time, radius) makes the blast a radiation source whose level
falls to nothing over the dissipation time (Explosion_UpdateRadiation, FNV 0x009b13a0). Skyrim's EXPL places
one object; for such a blast that is a model-less activator (526 of Skyrim.esm's 1870 ACTIs have no model)
whose `TES4_RadiationBurst` script tells LegacyRuntime about the burst and removes the object once it is spent.

See: docs/commentary/tes_runtime_radiation.md#explosions
"""

from script_convert.pipeline import build_vmad_object_script

from ..base.text_reader import get_float, get_formid, get_str
from ..base.writer import pack_obnd, pack_record, pack_string_subrecord, pack_subrecord
from ..overrides.adoption import generated_formid

#: The script every burst activator carries.
BURST_SCRIPT = 'TES4_RadiationBurst'

#: (writer, FormID) of each burst activator this process has written, so a blast converted twice writes one.
_written: set = set()


def burst_object(writer, rec: dict) -> int:
    """The activator an EXPL with radiation places, written once; 0 for a blast with none or with no writer."""
    level, dissipation, radius = (get_float(rec, f'DATA.{key}') for key in
                                  ('RadiationLevel', 'RadiationDissipation', 'RadiationRadius'))
    if writer is None or min(level, dissipation, radius) <= 0:
        return 0
    edid = 'TES4RadBurst' + get_str(rec, 'EditorID')
    fid = generated_formid(writer, 'ACTI', edid, 'RADBURST', get_formid(rec, 'FormID'))
    vmad = build_vmad_object_script(BURST_SCRIPT, {}, {'Level': ('float', level),
                                                        'Dissipation': ('float', dissipation),
                                                        'Radius': ('float', radius)})
    subs = pack_string_subrecord('EDID', edid) + pack_subrecord('VMAD', vmad) + pack_obnd(0, 0, 0, 0, 0, 0)
    if (id(writer), fid) not in _written:
        _written.add((id(writer), fid))
        writer.add_record('ACTI', pack_record('ACTI', fid, 0, subs))
    return fid
