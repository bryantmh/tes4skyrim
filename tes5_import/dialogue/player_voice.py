"""The player character's recorded lines, for LegacyRuntime to say when the player picks them.

See: docs/commentary/tes_runtime_player_voice.md
"""

import json
import os

from tes4_export.redguard_player_voice import LINES_NAME

from ..record_types.equipment_falloutnv import write_runtime_sidecar


def write_player_voice_sidecar(export_dir: str, output_path: str) -> int:
    """`<plugin>.playervoice.json` from the export's list of recorded player lines; files written."""
    path = os.path.join(export_dir, LINES_NAME)
    if not os.path.isfile(path):
        return 0
    with open(path, encoding='utf-8') as handle:
        listed = json.load(handle)
    write_runtime_sidecar(os.path.dirname(output_path), os.path.basename(output_path), 'playervoice', listed)
    return 1
