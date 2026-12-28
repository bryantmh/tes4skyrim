"""The Fallout radio stations a plugin's scripts move: each one's second reach, for LegacyRuntime.

The stations, the places they move to and the doors between them belong to the plugin's masters, so their few records are
read from the masters' exports here.

See: docs/commentary/tes5_import_radio_falloutnv.md#moved-stations
"""

import mmap
import os
import re

from core.plugin_masters import master_dir, master_index_map, masters_from_export_header

from ..base.owned_records import owner_row
from ..base.text_reader import DELIM_BEGIN, DELIM_END, get_formid, parse_record_block
from .radio_range_falloutnv import Doors, reach_rows

#: The fields of a reference and a cell that name another record.
_LINKS = ('FormID', 'ParentCELL', 'ParentWRLD', 'XTEL.Door')


def _matching(path: str, line: bytes) -> list:
    """The records of an export file with a line that `line` matches from its start."""
    if not os.path.isfile(path) or not os.path.getsize(path):
        return []
    out = []
    with open(path, 'rb') as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as text:
        for found in re.finditer(rb'^(?:' + line + rb')', text, re.M | re.I):
            start, end = text.rfind(DELIM_BEGIN, 0, found.start()), text.find(DELIM_END, found.end())
            out.append(parse_record_block(text[start + len(DELIM_BEGIN):end].decode('utf-8').splitlines()))
    return out


def _master_records(export_dir: str, sig: str, line) -> dict:
    """{FormID: record} of the masters' `sig` records matching `line(own index of a FormID there -> the plugin's)`,
    their ids the plugin's; a later master's override wins."""
    header, out = masters_from_export_header(export_dir), {}
    for slot, name in enumerate(header):
        folder = master_dir(export_dir, name)
        index = master_index_map(folder, slot, header)
        for rec in _matching(os.path.join(folder, f'{sig}.txt'), line(index)):
            for key in _LINKS:
                if rec.get(key, '').strip('0'):
                    rec[key] = f"{index.get(int(rec[key][:2], 16), 0xFF):02X}{rec[key][2:]}"
            out[rec['FormID']] = rec
    return out


def _cells(export_dir: str, wanted: set) -> list:
    """The masters' CELL records with the ids `wanted`."""
    def line(index: dict) -> bytes:
        """`FormID=` any of `wanted`, as the master with `index` numbers them."""
        ids = [f'{there:02X}{cell[2:]}' for there, here in index.items() for cell in wanted if int(cell[:2], 16) == here]
        return rb'FormID=(?:' + '|'.join(sorted(ids) or ['-']).encode() + rb')\r?$'

    return list(_master_records(export_dir, 'CELL', line).values())


def _moved_station(at: str, glob: dict, named: dict, doors: Doors, own) -> list:
    """The rows of where the station of `glob` moves to: a place of its own only when a script gives one."""
    place = named.get(glob.get('Station.PosRef', '').lower())
    if place is None:
        return []
    moved = {**place, 'XRDO.Range': '0', 'XRDO.Position': place['FormID'],
             'XRDO.Radius': glob.get('Station.Radius', '0'), 'XRDO.Static': glob.get('Station.Static', '0')}
    return reach_rows(at, moved, doors, {place['FormID']: place}, own)


def moved_rows(by_type: dict, plugin: str, writer, export_dir: str) -> list:
    """`radio.moved.<n>.<key>=value` for LegacyRuntime: a station, its globals and its second reach; [] for most plugins.

    See: docs/commentary/tes5_import_radio_falloutnv.md#moved-stations
    """
    stations = {}
    for glob in by_type.get('GLOB', ()):
        if 'Station' in glob:
            stations.setdefault(glob['Station'].lower(), []).append(glob)
    if not stations:
        return []
    names = {name for globs in stations.values() for g in globs for name in (g['Station'], g.get('Station.PosRef')) if name}
    pattern = rb'EditorID=(?:' + '|'.join(sorted(names)).encode() + rb')\r?$|XTEL\.Door='
    refs = _master_records(export_dir, 'REFR', lambda _index: pattern)
    named = {rec['EditorID'].lower(): rec for rec in refs.values() if 'EditorID' in rec}
    cells = _cells(export_dir, {rec['ParentCELL'] for rec in refs.values() if 'ParentCELL' in rec})
    doors = Doors({'REFR': list(refs.values()), 'CELL': cells})

    def own(key: str, form: str) -> str:
        """The row of a source form."""
        return owner_row(key, get_formid({'FormID': form}, 'FormID'), plugin, writer.masters)

    rows = []
    for number, (station, globs) in enumerate(sorted(stations.items()), 1):
        at = f'radio.moved.{number}'
        if station not in named:
            print(f'  WARNING: no master has the radio station {station}')
            continue
        rows.append(own(f'{at}.ref', named[station]['FormID']))
        for glob in globs:
            listened = glob['EditorID'].lower().startswith('tes4radiolistened')
            rows.append(own(f"{at}.{'listened' if listened else 'reach'}", glob['FormID']))
            rows += _moved_station(at, glob, named, doors, own)
    return rows
