"""The trap and probe tables: Skyrim's REFR has no trap field, so LegacyRuntime springs and disarms them.

See: docs/commentary/morrowind_runtime.md#traps
"""

import os

from asset_convert.sources import source_registry
from core.plugin_masters import export_root, masters_from_export_header
from tes5_import.record_types.probe_morrowind import is_probe
from .morrowind_placements import export_records, folder_tables, owner_of

#: The sidecar file: `Plugin|ref=TES3 spell id|spell cost`, one row per trapped reference.
TRAPS_TABLE = 'traps.txt'
#: The sidecar file: `TES3 probe id=Plugin|FormID|quality|uses`.
PROBES_TABLE = 'probes.txt'

_PROBE_KEYS = ('FormID', 'EditorID', 'MorrowindTool', 'MorrowindQuality', 'MorrowindUses')


def _spell_costs(folder: str, masters: list) -> dict:
    """`{lower TES3 spell id: cost}` over the export and its exported masters, the nearest winning."""
    root = export_root(folder)
    costs = {}
    for where in [folder] + [str(source_registry.record_dir(root, name)) for name in reversed(masters)]:
        for rec in export_records(os.path.join(where, 'SPEL.txt'), ('EditorID', 'SPIT.Cost')):
            costs.setdefault(rec.get('EditorID', '').lower(), rec.get('SPIT.Cost', '0'))
    return costs


def trap_rows(export_dir: str, plugin_name: str) -> list:
    """The trap table's rows for the references this plugin's export places or overrides."""
    trapped = folder_tables(export_dir)['trapped']
    if not trapped:
        return []
    plugin = os.path.basename(plugin_name)
    masters = masters_from_export_header(export_dir)
    costs = _spell_costs(export_dir, masters)
    return [f"{owner_of(rec['FormID'], plugin, masters)}={rec['MorrowindTrap']}|"
            f"{costs.get(rec['MorrowindTrap'].lower(), '0')}" for rec in trapped]


def probe_rows(export_dir: str, plugin_name: str) -> list:
    """The probe table's rows for this plugin's own probes."""
    plugin = os.path.basename(plugin_name)
    masters = masters_from_export_header(export_dir)
    return [f"{rec['EditorID']}={owner_of(rec['FormID'], plugin, masters)}|"
            f"{rec['MorrowindQuality']}|{rec['MorrowindUses']}"
            for rec in export_records(os.path.join(export_dir, 'MISC.txt'), _PROBE_KEYS)
            if is_probe(rec)]
