"""Compass and map markers for the objectives of games that had none: Morrowind-format journals and Redguard's log.

What each objective points at is written by hand in `generated/quest_targets/<plugin>.json`, `{quest: {objective:
[target]}}`; a target is a placed base's EditorID, `EditorID@CELL` where it stands in several cells, or in a
Morrowind-format table `cell:NAME`, the door into that place. Each marker is
gated on one global, `TES4QuestMarkers`, 0 until LegacyRuntime writes the player's setting into it.

See: docs/commentary/tes_runtime_quest_markers.md
"""

import functools
import json
import os
import re
import struct

from core.plugin_masters import is_redguard_export, is_tes3_export

from ..base.conditions import FUNC_GET_GLOBAL_VALUE, build_ctda
from ..base.master_export import records_of
from ..base.owned_records import adopt_or_write, global_record
from ..record_types.bodypart_falloutnv import form_ref
from ..record_types.common import (get_formid, get_int, get_str, pack_string_subrecord, pack_subrecord,
                                   pack_uint32_subrecord)
from ..record_types.equipment_falloutnv import write_runtime_sidecar
from .morrowind_placements import export_records

#: The global every marker is gated on: 1 shows them.
MARKERS_GLOBAL = 'TES4QuestMarkers'

#: The hand-written targets, one file per plugin that owns the quests.
_TABLES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'generated', 'quest_targets')

#: The types a journal target's base can be.
TARGET_BASES = ('NPC_', 'CREA', 'DOOR', 'CONT', 'ACTI', 'BOOK', 'KEYM', 'MISC', 'WEAP', 'ARMO', 'CLOT', 'ALCH',
                'INGR', 'APPA', 'LIGH')

#: The placements a target can be.
_PLACEMENTS = ('ACHR', 'ACRE', 'REFR')

_PERSISTENT = 0x400

#: Alias FNAM "Optional": a reference that cannot fill never stops its journal quest starting.
_ALIAS_OPTIONAL = 0x2

_NOT_IDENTIFIER = re.compile(r'[^A-Za-z0-9_]')

#: The run's marker global, 0 when the source game had markers of its own, and the journal targets this plugin places.
_state = {'global': 0, 'journal': {}}


def create_marker_global(writer, master_index, export_dir: str) -> int:
    """The marker global of a game that had no markers, a master's adopted; 0 for any other source."""
    _state['global'] = 0
    if is_tes3_export(export_dir) or is_redguard_export(export_dir):
        _state['global'], _own = adopt_or_write(writer, master_index, 'GLOB', MARKERS_GLOBAL,
                                                lambda fid: global_record(fid, MARKERS_GLOBAL, 's'))
    return _state['global']


def marker_gate() -> bytes:
    """The CTDA a marker carries, `TES4QuestMarkers == 1`; b'' for a game whose markers always show."""
    fid = _state['global']
    return pack_subrecord('CTDA', build_ctda(FUNC_GET_GLOBAL_VALUE, param1=fid)) if fid else b''


@functools.lru_cache(maxsize=None)
def _table(plugin: str) -> dict:
    """`plugin`'s whole table file, {} when it has none."""
    path = os.path.join(_TABLES, plugin + '.json')
    if not os.path.isfile(path):
        return {}
    with open(path, encoding='utf-8') as handle:
        return json.load(handle)


def quest_targets_table(plugin: str) -> dict:
    """`{quest: {objective: [target]}}` written for `plugin`'s quests, {} when it has none."""
    return _table(plugin).get('quests', {})


def journal_table(plugin: str, topics_file: str) -> dict:
    """The table for a Morrowind-format plugin: its own, or the one whose quests it mostly has, as a translation does.

    `topics_file` is the plugin's exported dialogue topics.
    See: docs/commentary/tes_runtime_quest_markers.md#translations
    """
    if _table(plugin) or not os.path.isfile(topics_file):
        return _table(plugin)
    journals = {rec['EditorID'].lower() for rec in export_records(topics_file, ('EditorID', 'DialType'))
                if rec.get('DialType') == 'Journal' and rec.get('EditorID')}
    shared = {name: sum(quest.lower() in journals for quest in _table(name)['quests']) / len(_table(name)['quests'])
              for name in (file[:-len('.json')] for file in sorted(os.listdir(_TABLES)))}
    best = max(shared, key=shared.get)
    return _table(best) if shared[best] > 0.5 else {}


def _placed(by_type: dict) -> dict:
    """`{EditorID or EditorID@CELL: [placement]}` over the plugin's named bases."""
    names = {get_formid(rec, 'FormID'): get_str(rec, 'EditorID')
             for sig, recs in by_type.items() if sig not in _PLACEMENTS for rec in recs if rec.get('EditorID')}
    out = {}
    for sig in _PLACEMENTS:
        for ref in by_type.get(sig, ()):
            base = names.get(get_formid(ref, 'NAME'))
            if base:
                out.setdefault(base, []).append(ref)
                out.setdefault(f"{base}@{names.get(get_formid(ref, 'ParentCELL'), '')}", []).append(ref)
    return out


def add_objective_targets(by_type: dict, plugin: str) -> int:
    """Give each authored objective of the export the targets written for it, their references persistent; how many.

    A target naming no single placed reference stops the import: the table is checked as it is written.
    """
    table = quest_targets_table(plugin)
    placed = _placed(by_type) if table else {}
    added = 0
    for rec in by_type.get('QUST', ()) if table else ():
        wanted = table.get(get_str(rec, 'EditorID'), {})
        for i in range(get_int(rec, 'ObjectiveCount')):
            targets = wanted.get(rec[f'Objective[{i}].Index'], ())
            for t, target in enumerate(targets):
                refs = placed.get(target, ())
                if len(refs) != 1:
                    raise ValueError(f'{plugin}: quest target {target!r} is placed {len(refs)} times')
                refs[0]['RecordFlags'] = str(get_int(refs[0], 'RecordFlags') | _PERSISTENT)
                rec[f'Objective[{i}].Target[{t}].FormID'] = refs[0]['FormID']
            if targets:
                rec[f'Objective[{i}].TargetCount'] = str(len(targets))
                added += len(targets)
    return added


def _cell_name(cell: dict) -> str:
    """The lower-case name a Morrowind-format table calls a cell by."""
    return (get_str(cell, 'FULL') or get_str(cell, 'EditorID')).lower()


def _raw(rec: dict, key: str) -> str:
    """A FormID as the export spells it, which is how a master's records are keyed."""
    return (rec.get(key) or '').upper()


def _journal_places(by_type: dict, master_export) -> dict:
    """`{lower target: [placement]}`: each named base, alone and `@cell name`, and `cell:NAME`, outdoor doors first.

    The placements are this plugin's own; what they place is often a master's.
    """
    bases = records_of(master_export, *TARGET_BASES) + [(_raw(rec, 'FormID'), rec) for sig in TARGET_BASES
                                                        for rec in by_type.get(sig, ())]
    names = {key: get_str(rec, 'EditorID').lower().strip() for key, rec in bases if rec.get('EditorID')}
    cells = dict(records_of(master_export, 'CELL')) | {_raw(rec, 'FormID'): rec for rec in by_type.get('CELL', ())}
    refs = [ref for sig in _PLACEMENTS for ref in by_type.get(sig, ())]
    stands = {_raw(ref, 'FormID'): cells.get(_raw(ref, 'ParentCELL'), {}) for ref in refs}
    out = {}
    for ref in sorted(refs, key=lambda ref: 'ParentWRLD' not in stands[_raw(ref, 'FormID')]):
        cell = stands[_raw(ref, 'FormID')]
        base, spot = names.get(_raw(ref, 'NAME')), _cell_name(cell)
        for key in (base, f'{base}@{spot}') if base else ():
            out.setdefault(key, []).append(ref)
        inside = stands.get(_raw(ref, 'XTEL.Door'), {}) if ref.get('XTEL.Door') else {}
        if inside and 'ParentWRLD' not in inside and _cell_name(inside) != spot:
            out.setdefault('cell:' + _cell_name(inside), []).append(ref)
    return out


def _translated_cells(cells: dict, places: dict) -> dict:
    """`{the table's cell: this plugin's}`, lower case, for each it calls something else.

    `cells` gives a few things that stand only in each; the one cell holding most of them, over half, is it.
    """
    contents = {}
    for place in places:
        base, at, cell = place.partition('@')
        if at:
            contents.setdefault(cell, set()).add(base)
    out = {}
    for name, things in cells.items():
        held = sorted(((len(found.intersection(things)), cell) for cell, found in contents.items()), reverse=True)
        if name.lower() not in contents and held and held[0][0] * 2 > len(things) and held[0][0] > held[1][0]:
            out[name.lower()] = held[0][1]
    return out


def index_journal_targets(by_type: dict, plugin: str, table: dict, master_export=None) -> int:
    """Find the references `table` names among the plugin's own, and make them persistent; how many.

    One it does not place is looked up in the masters' tables later; one standing in several cells is left out.
    """
    _state['journal'] = {}
    places = _journal_places(by_type, master_export) if table else {}
    renamed = _translated_cells(table.get('cells', {}), places)
    quests = table.get('quests', {})
    for target in {t.lower() for pages in quests.values() for targets in pages.values() for t in targets}:
        kind, mark, cell = target.partition('cell:' if target.startswith('cell:') else '@')
        refs = places.get(kind + mark + renamed.get(cell, cell), ())
        if len(refs) == 1 or refs and mark:
            refs[0]['RecordFlags'] = str(get_int(refs[0], 'RecordFlags') | _PERSISTENT)
            _state['journal'][target] = (plugin, get_formid(refs[0], 'FormID') & 0xFFFFFF)
    return len(_state['journal'])


def index_quest_markers(by_type: dict, writer, export_dir: str, plugin: str, master_export) -> None:
    """The marker global of a game that had no quest markers, and the references written for its objectives."""
    create_marker_global(writer, getattr(writer.adoption, 'master_index', None), export_dir)
    if is_tes3_export(export_dir):
        table = journal_table(plugin, os.path.join(export_dir, 'MWDI.txt'))
        n_targets = index_journal_targets(by_type, plugin, table, master_export)
    else:
        n_targets = add_objective_targets(by_type, plugin)
    if n_targets:
        print(f'  Quest markers: {n_targets} target(s)')


def own_journal_refs() -> dict:
    """`{lower target: (plugin, local FormID)}` that `index_journal_targets` found."""
    return _state['journal']


def write_marker_sidecar(output_path: str, masters: list) -> int:
    """`<plugin>.questmarkers.json`, naming the marker global for LegacyRuntime; files written."""
    if not _state['global']:
        return 0
    plugin = os.path.basename(output_path)
    write_runtime_sidecar(os.path.dirname(output_path), plugin, 'questmarkers',
                          {'global': form_ref(_state['global'], plugin, masters)})
    return 1


def journal_targets(plugins: list) -> dict:
    """`{lower journal id: {page index: [TES3 id]}}` over the tables of `[(plugin, sidecar dir)]`, a later page winning."""
    out = {}
    for plugin, side_dir in plugins:
        for journal, pages in journal_table(plugin, os.path.join(side_dir, 'DIAL.txt')).get('quests', {}).items():
            out.setdefault(journal.lower(), {}).update(
                {int(page): [target.lower() for target in targets] for page, targets in pages.items()})
    return out


def marker_alias(alias_id: int, target: str, ref: int) -> bytes:
    """One forced-reference alias holding `ref`, laid out as vanilla's are."""
    return (pack_uint32_subrecord('ALST', alias_id)
            + pack_string_subrecord('ALID', 'Marker_' + _NOT_IDENTIFIER.sub('_', target))
            + pack_uint32_subrecord('FNAM', _ALIAS_OPTIONAL) + pack_uint32_subrecord('ALFR', ref)
            + pack_uint32_subrecord('VTCK', 0) + pack_subrecord('ALED', b''))


def page_targets(aliases: list, targets: list) -> bytes:
    """A page's QSTA run: each target by its place in `aliases`, behind the marker gate."""
    return b''.join(pack_subrecord('QSTA', struct.pack('<iB3x', aliases.index(target), 0)) + marker_gate()
                    for target in targets)
