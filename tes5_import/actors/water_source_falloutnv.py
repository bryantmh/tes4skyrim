"""FO3/FNV water sources: an activator with a water type (ACTI WNAM) is drunk from, giving the water's
actor effect (WATR XNAM). Each gets `TES4_WaterSource` beside any script of its own.

See: docs/commentary/tes_runtime_radiation.md#drinking
"""

from ..base.object_scripts import add_object_script
from ..base.text_reader import get_formid
from ..packages.aliases import master_records

#: The script every water source carries.
SOURCE_SCRIPT = 'TES4_WaterSource'


def attach_water_sources(by_type: dict, master_export) -> int:
    """Puts TES4_WaterSource on each of this plugin's water sources whose water has an actor effect; how many."""
    waters = [r for _, r in master_records(master_export, 'WATR')] + list(by_type.get('WATR', ()))
    spells = {get_formid(w, 'FormID'): get_formid(w, 'XNAM.ActorEffect') for w in waters}
    count = 0
    for acti in by_type.get('ACTI', ()):
        spell = spells.get(get_formid(acti, 'WNAM.WaterType'))
        if spell:
            add_object_script(get_formid(acti, 'FormID'), SOURCE_SCRIPT, {'Drink': spell})
            count += 1
    return count
