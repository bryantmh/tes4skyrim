"""The faces step for FO3/FNV: a spawn stub's face is the one its template owns.

See: docs/commentary/tes5_import_falloutnv_actors.md#a-claimed-category-is-never-the-stubs
"""

from pathlib import Path

from asset_convert.character.hair_plan import iter_records
from core.plugin_masters import master_dir, master_index_map, masters_from_export_header
from tes5_import.record_types.actors_falloutnv import TEMPLATE_KEYS, TEMPLATE_SIGS, flatten_actor_templates


def _read(folder) -> dict:
    """{signature: records} of every actor and leveled actor list in one export."""
    return {sig: list(iter_records(str(Path(folder) / f'{sig}.txt'))) for sig in TEMPLATE_SIGS}


def _of_master(folder, slot: int, header: list) -> dict:
    """{FormID: actor record} of a master, the ids a template chain follows numbered as in the plugin with masters `header`."""
    index, found = master_index_map(folder, slot, header), {}
    for rec in (rec for recs in _read(folder).values() for rec in recs):
        ids = {key: int(rec[key], 16) for key in TEMPLATE_KEYS if key in rec}
        if all(fid >> 24 in index for fid in ids.values()):
            ids = {key: f'{index[fid >> 24]:02X}{fid & 0xFFFFFF:06X}' for key, fid in ids.items()}
            found[ids['FormID']] = {**rec, **ids}
    return found


def resolved_people(export_dir) -> list:
    """The export's NPC_ records, each with every category its template flags claim taken from that category's owner."""
    header, by_type = masters_from_export_header(str(export_dir)), _read(export_dir)
    masters = {}
    for slot, name in enumerate(header):
        masters.update(_of_master(master_dir(export_dir, name), slot, header))
    flatten_actor_templates(by_type, masters)
    return by_type['NPC_']
