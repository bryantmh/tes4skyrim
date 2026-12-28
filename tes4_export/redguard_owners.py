"""Whose a thing is: the owner of a bed, a container or a small thing, by where it stands.

redguard_owners.json: `beds` and `goods`, each a list whose first match counts. An entry names the start of the cell's
EditorID, the owner (an NPC, or the faction every person of the island is in), and, where a cell holds more than one
owner's things, the spot they stand `near` and its `reach`.
See: docs/commentary/tes4_export_redguard.md#owners
"""

import json
import math
from pathlib import Path

from .redguard_additions import line_value

#: The owners of beds and of goods.
TABLE = json.loads(Path(__file__).with_name('redguard_owners.json').read_text(encoding='utf-8'))
#: How far from its `near` spot an entry counts when it gives no `reach`.
NEAR = 64.0


def owner_lines(run, kind: str, cell: str, lines: list) -> list:
    """The owner key of a reference standing in `cell`, by the `kind` list of the table; none where nobody owns it."""
    at = [float(line_value(lines, f'Pos{axis}')) for axis in 'XY']
    owner = next((o['owner'] for o in TABLE[kind] if cell.startswith(o['cell'])
                  and math.dist(o.get('near', at), at) < o.get('reach', NEAR)), None)
    return [f'XOWN.Owner={fid}' for record in ('NPC_', 'FACT') for fid, made in run.out[record]
            if line_value(made, 'EditorID') == owner]
