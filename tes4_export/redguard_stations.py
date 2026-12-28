"""Skyrim's crafting stations in Redguard, each placed by a model already there.

See: docs/commentary/tes4_export_redguard.md#stations
"""

import json
import math
from pathlib import Path

from .redguard_additions import line_value
from .redguard_chests import drop_unused, model_stem_of

#: Each station: its Skyrim form or island `model`, the cell, the model it stands `at` an offset from, if `instead` of it.
STATIONS = json.loads(Path(__file__).with_name('redguard_stations.json').read_text(encoding='utf-8'))


def export_stations(run) -> None:
    """Place every station and take out the models they stand instead of."""
    models = {fid: line_value(lines, 'Model.MODL') for kind in ('STAT', 'ACTI') for fid, lines in run.out[kind]}
    cells = {line_value(lines, 'EditorID'): fid for fid, lines in run.out['CELL']}
    gone = set()
    for station in STATIONS:
        cell = cells[station['cell']]
        beside, lines = _placed(run, models, cell, station['by'])
        run.out['REFR'].append((run.form_id(f'refr:station:{station["key"]}'), _reference(run, station, cell, lines)))
        if station.get('instead'):
            gone.add(beside)
    bases = {line_value(lines, 'NAME') for fid, lines in run.out['REFR'] if fid in gone}
    run.out['REFR'] = [(fid, lines) for fid, lines in run.out['REFR'] if fid not in gone]
    drop_unused(run, bases, models)
    print(f'[Redguard.esm] Crafting stations: {len(STATIONS)} placed')


def _placed(run, models: dict, cell: str, stem: str) -> tuple:
    """(FormID, lines) of the reference in `cell` that draws the model `stem`."""
    return next((fid, lines) for fid, lines in run.out['REFR'] if f'ParentCELL={cell}' in lines
                and model_stem_of(models.get(line_value(lines, 'NAME'), '')) == stem)


def _reference(run, station: dict, cell: str, beside: list) -> list:
    """The lines of a station's reference, at its offset from the reference `beside`."""
    at = [float(line_value(beside, f'Pos{axis}')) + move for axis, move in zip('XYZ', station['at'])]
    base = f'Skyrim:{station["form"]}' if 'form' in station else run.static_for('ISLAND', 'ISLAND', station['model'])
    return ['RecordFlags=0', f'NAME={base}', f'ParentCELL={cell}',
            *(f'Pos{axis}={value}' for axis, value in zip('XYZ', at)), 'RotX=0.0', 'RotY=0.0',
            f'RotZ={math.radians(station.get("turn", 0))}']
