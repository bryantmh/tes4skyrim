"""The game a plugin's lands belong to, for the menus' Automatic design.

See: docs/commentary/morrowind_runtime.md#automatic-design
"""

import os

from core.plugin_masters import is_redguard_export
from tes5_import.record_types.equipment_falloutnv import write_runtime_sidecar


#: Files whose land another game's rules play: Tale of Two Wastelands' Capital Wasteland, and Morroblivion.
LAND_FILES = {'fallout3.esm': 'fallout3', 'morrowind_ob.esm': 'morrowind'}


def land_game(plugin: str, masters: list, export_dir: str, rules: str) -> str:
    """The game whose land `plugin` holds: Redguard, that of a file in LAND_FILES or built on one, else `rules`."""
    if is_redguard_export(export_dir):
        return 'redguard'
    return next((LAND_FILES[name.lower()] for name in (plugin, *masters) if name.lower() in LAND_FILES), rules)


def write_land_sidecar(by_type: dict, output_path: str, export_dir: str, masters: list, rules: str) -> int:
    """Write `<plugin>.land.json` with its `land_game` when the plugin has cells. Files written."""
    if not by_type.get('CELL') and not by_type.get('WRLD'):
        return 0
    plugin = os.path.basename(output_path)
    write_runtime_sidecar(os.path.dirname(output_path), plugin, 'land',
                          {'game': land_game(plugin, masters, export_dir, rules)})
    return 1
