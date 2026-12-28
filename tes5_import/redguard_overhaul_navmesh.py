"""Navmesh for the cells of Redguard's island that the visual overhaul changes.

The island is navmeshed again with the overhaul's scenery, land and bridge heads in place; what comes out unlike Redguard.esm's
own navmesh is an override of it.
See: docs/commentary/assets_redguard_visual_overhaul.md#overhaul-navmesh
"""
import math
from pathlib import Path
import struct

from asset_convert.collision.collision_extract import scan_mesh_data
from asset_convert.sources.skyrim_assets import find_skyrim_data
from core.plugin_masters import master_dir
from output_layout import asset_cache_chain, assets_for

from .base.master_export import MasterExport
from .base.mesh_bounds import load_mesh_bounds
from .base.navmesh_pins import use_plugin
from .base.tes5_reader import decompress, subrecords
from .base.text_reader import get_int, group_records_by_type, parse_export_directory
from .base.writer import pack_record, pack_subrecord
from .navmesh import pool
from .navmesh.edge_links import build_edge_links, extract_nvnm
from .navmesh.lattice.build import set_activators
from .navmesh.navi import NAVI_SINGLETON_FID, build_navi_record, read_master_nvpp
from .pipeline_records import without_marker_doors

#: The plugin whose navmesh this redoes, its worldspace, and the models of its own that the overhaul makes solid anew.
OWNER, WORLD, REMADE = 'Redguard.esm', 'RGISLAND', ('redguard/island/pebkbrbs.nif', 'redguard/island/peftbrbs.nif')
#: The bases that stand in the way or are walked on or through.
BASES = ('STAT', 'CONT', 'FURN', 'ACTI', 'TREE', 'DOOR')
#: What a navmesh is built from in a cell, and what else says where one belongs.
PLACED, PLACES = ('REFR', 'ACHR', 'ACRE', 'LAND', 'PGRD'), ('WRLD', 'CELL', 'REGN', 'CREA')
#: The overhaul's collision and boxes, beside Redguard's own so that both share one geometry cache.
CACHES = ('overhaul_collision_cache.bin', 'overhaul_mesh_bounds_cache.json')
#: Bytes of a record before its body, and the flag of a packed one.
HEADER, COMPRESSED = 24, 0x00040000


class Numbering:
    """Hands out the ids Redguard.esm's navmeshes already have, and `writer`'s own for cells that had none."""

    def __init__(self, writer, index):
        """`index` finds the converted masters' records."""
        self.writer, self.index = writer, index

    def derive_formid(self, kind, key):
        """The FormID of the navmesh of the cell that `key` starts with."""
        own = self.index.navms(key[0])
        return own[0] if own else self.writer.derive_formid(kind, key)


def _island(redguard: dict, own: dict) -> dict:
    """What the island's navmesh is built from: `redguard`'s records there, changed and added to by the overhaul's `own`."""
    world = _world(redguard)
    out = {sig: list(redguard.get(sig, ())) for sig in (*BASES, 'REGN', 'CREA')}
    out['WRLD'] = [rec for rec in redguard['WRLD'] if rec['FormID'] == world]
    out['CELL'] = [rec for rec in redguard['CELL'] if rec.get('ParentWRLD') == world]
    cells = {rec['FormID'] for rec in out['CELL']}
    for sig in PLACED:
        out[sig] = [rec for rec in redguard.get(sig, ()) if rec.get('ParentCELL') in cells or rec.get('XTEL.Door')]
    for sig in ('LAND', 'PGRD'):
        moved = {rec['FormID']: rec for rec in own.get(sig, ())}
        out[sig] = [moved.pop(rec['FormID'], rec) for rec in out[sig]] + list(moved.values())
    stone = {rec['FormID']: dict(rec, **{'Model.MODB': str(_radius(rec))}) for rec in own.get('STAT', ())}
    out['STAT'] += stone.values()
    out['REFR'] += [rec for rec in own.get('REFR', ()) if rec['NAME'] in stone]
    return without_marker_doors(out)


def _world(redguard: dict):
    """The FormID of the island's worldspace among `redguard`'s records, or None."""
    return next((rec['FormID'] for rec in redguard.get('WRLD', ()) if rec.get('EditorID') == WORLD), None)


def _radius(rec) -> float:
    """The radius of the ball round the origin that holds a base's box."""
    low, high = ([get_int(rec, f'OBND.{axis}{end}') for axis in 'XYZ'] for end in (1, 2))
    return math.hypot(*(max(abs(a), abs(b)) for a, b in zip(low, high)))


def _borrowed(folder, refs) -> MasterExport:
    """The records of Redguard's own master that `refs` stand for, by FormID."""
    used = {rec.get('NAME') for rec in refs}
    found = parse_export_directory(master_dir(str(folder), 'Oblivion.esm'), type_filter=set(BASES))
    return MasterExport((rec['FormID'], rec) for rec in found if rec['FormID'] in used)


def _solids(folder, mod, own) -> tuple:
    """Every collision cache the island needs, the overhaul's last, written here from the models of `mod`; loads the boxes too."""
    collision, boxes = (str(assets_for(folder) / name) for name in CACHES)
    models = {pool.base_model_key(rec) for rec in own.get('STAT', ())}
    scan_mesh_data(str(Path(mod) / 'meshes'), collision, boxes, only={*models, *REMADE})
    load_mesh_bounds((*asset_cache_chain(folder, 'mesh_bounds_cache.json'), boxes))
    return (*pool.collision_cache_chain(folder), collision)


def _door(raw: bytes, link) -> bytes:
    """The converted door reference `raw` with its navmesh link set to `link` (navmesh, triangle)."""
    flags, form_id = struct.unpack_from('<II', raw, 8)
    body = b''.join(pack_subrecord(tag.decode('ascii'), struct.pack('<Ihxx', *link) if tag == b'XNDP' else data)
                    for tag, data in subrecords(decompress(raw[HEADER:], flags)))
    return pack_record('REFR', form_id, flags & ~COMPRESSED, body)


def build(folder, mod, own: dict, writer, index) -> dict:
    """{(cell, pathgrid): (NAVM record, its facts)} of the whole island; none where the export has no island.

    `folder` is Redguard's export, `mod` the overhaul's folder in the output, `own` its records by type, `index` the
    converted masters.
    """
    redguard = group_records_by_type(parse_export_directory(str(folder), type_filter={*BASES, *PLACED, *PLACES}))
    if not _world(redguard):
        return {}
    by_type = _island(redguard, own)
    masters = _borrowed(folder, by_type['REFR'])
    movers = pool.build_activator_fid_set(by_type, masters)
    set_activators(movers)
    use_plugin(OWNER, OWNER)
    made = pool.precompute_navmeshes(
        by_type, Numbering(writer, index), pool.build_base_model_index(by_type, masters), pool.build_door_fid_set(by_type, masters),
        collision_cache=_solids(folder, mod, own), master_export=masters, activator_fids=movers, stamp=False, seed_bare=True)
    build_edge_links(made)
    return made


def write_navmeshes(folder, mod, own: dict, writer, index) -> list:
    """Register every navmesh the overhaul changes with `writer`; [(FormID, record, its place in the file)] of them and of
    the doors on them. The arguments are `build`'s."""
    placed, facts = changed(build(folder, mod, own, writer, index), index)
    if facts:
        writer.add_raw_group('NAVI', build_navi_record(NAVI_SINGLETON_FID, facts, master_nvpp=read_master_nvpp(find_skyrim_data())))
    print(f"  Navmesh: {len(facts)} cells changed by the overhaul, {len(placed) - len(facts)} doors bound anew")
    return placed


def changed(made: dict, index) -> tuple:
    """([(FormID, record, its place in the file)], [navmesh facts]) of every mesh in `made` that is unlike the converted
    masters'; the objects a record names beside its mesh do not count."""
    out, facts = [], []
    for (cell, _), (raw, fact) in made.items():
        if not raw or extract_nvnm(raw)[0] == extract_nvnm(index.record(fact['fid']))[0]:
            continue
        label = struct.pack('<I', cell)
        out.append((fact['fid'], raw, index.group_path(fact['fid']) or (*index.group_path(cell), (6, label), (9, label))))
        facts.append(fact)
        for door, link in (fact.get('door_xndp') or {}).items():
            old = index.record(door)
            new = _door(old, link)
            if new != old:
                out.append((door, new, index.group_path(door)))
    return out, facts
