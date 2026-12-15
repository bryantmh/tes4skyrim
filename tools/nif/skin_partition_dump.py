#!/usr/bin/env python3
"""Dump NiSkinInstance / NiSkinData / NiSkinPartition details for NIF files.

Prints per-partition bone/vertex/triangle counts plus consistency checks that
mirror what the engine assumes at render time (the checks that, when violated,
produce vmovdqa/memcpy access violations in BSBatchRenderer):

  - partition bone indices within NiSkinInstance bone array
  - vertex map indices within geometry vertex count
  - triangle indices within partition vertex count
  - bones-per-partition GPU palette limits
  - union of partition vertices vs geometry vertex count

For BSDismemberSkinInstance geometry it also prints each partition's biped
body_part slot and the part flags, which is what decides whether the engine
renders a partition at all: a partition whose slot is not claimed by the
wearing ARMA is culled (invisible skin), and an equipped item hides entire
shapes of other addons whose partition slots intersect its ARMO biped slots.

Usage:
    python tools/nif/skin_partition_dump.py <nif> [<nif> ...]
    python tools/nif/skin_partition_dump.py <dir>          # scans *.nif recursively
    python tools/nif/skin_partition_dump.py --slots <nif>  # one line per shape/slot
"""

import sys
import time
from pathlib import Path

if not hasattr(time, 'clock'):
    time.clock = time.perf_counter

from asset_convert.nif.nifcore import NifFormat

# GPU bone-palette limits: Oblivion-era hardware allowed more, but Skyrim
# (LE and SSE) cap skinned draw calls at 80 bones per partition; vanilla
# assets stay well under (typically <= 60).
SKYRIM_MAX_BONES_PER_PARTITION = 80


def _dismember_parts(skin):
    """Return the BSDismemberSkinInstance partition list, or [] if not one.

    Each entry is (body_part, part_flags).  body_part is the raw biped slot
    value: Skyrim stores it as 30 + slot index (32 = body, 33 = hands,
    34 = forearms, 37 = feet, 38 = calves, 44 = the slot this pipeline gives
    Oblivion LowerBody items).
    """
    if not isinstance(skin, getattr(NifFormat, 'BSDismemberSkinInstance', ())):
        return []
    return [(int(pd.body_part), int(pd.part_flag))
            for pd in getattr(skin, 'partitions', [])]


def dump_slots(path: str) -> int:
    """Compact per-shape body-part slot listing (one line per geometry)."""
    data = NifFormat.Data()
    with open(path, 'rb') as f:
        data.read(f)
    print(f'\n=== {path}')
    for root in data.roots:
        if root is None:
            continue
        for block in root.tree():
            if not isinstance(block, (NifFormat.NiTriShape,
                                      NifFormat.NiTriStrips,
                                      getattr(NifFormat, 'BSTriShape', ()))):
                continue
            skin = getattr(block, 'skin_instance', None)
            if skin is None:
                continue
            name = bytes(block.name).rstrip(b'\x00').decode('latin-1', 'replace')
            parts = _dismember_parts(skin)
            slots = ','.join(str(bp) for bp, _ in parts) if parts else '-'
            print(f'  {name:<32} slots=[{slots}] skin={skin.__class__.__name__}')
    return 0


def dump_nif(path: str) -> int:
    """Print skin info for one NIF. Returns number of problems found."""
    problems = 0
    data = NifFormat.Data()
    with open(path, 'rb') as f:
        data.read(f)

    print(f'\n=== {path}')
    print(f'    Version: 0x{data.version:08X} UserVer: {data.user_version} '
          f'UV2: {getattr(data, "user_version_2", "?")}')

    found = False
    for root in data.roots:
        if root is None:
            continue
        for block in root.tree():
            if not isinstance(block, (NifFormat.NiTriShape,
                                      NifFormat.NiTriStrips,
                                      getattr(NifFormat, 'BSTriShape', ()))):
                continue
            skin = getattr(block, 'skin_instance', None)
            if skin is None:
                continue
            found = True
            name = bytes(block.name).rstrip(b'\x00').decode('latin-1', 'replace')
            geom_data = getattr(block, 'data', None)
            n_geom_verts = getattr(geom_data, 'num_vertices', 0) if geom_data else 0
            n_skin_bones = skin.num_bones
            print(f'  Geometry "{name}" ({block.__class__.__name__}) '
                  f'verts={n_geom_verts} skin={skin.__class__.__name__} '
                  f'bones={n_skin_bones}')

            if n_skin_bones > SKYRIM_MAX_BONES_PER_PARTITION:
                print(f'    !! {n_skin_bones} total skin bones exceeds the SSE '
                      f'per-shape renderer cap of '
                      f'{SKYRIM_MAX_BONES_PER_PARTITION} (CTD on render)')
                problems += 1

            sd = skin.data
            if sd is not None and sd.num_bones != n_skin_bones:
                print(f'    !! NiSkinData bone count {sd.num_bones} != '
                      f'NiSkinInstance bone count {n_skin_bones}')
                problems += 1

            sp = skin.skin_partition
            if sp is None and sd is not None:
                sp = getattr(sd, 'skin_partition', None)
            if sp is None:
                print('    (no NiSkinPartition)')
                continue

            dismember = _dismember_parts(skin)
            if dismember:
                print('    Dismember slots: ' + ', '.join(
                    f'[{i}] body_part={bp} flags=0x{fl:04X}'
                    for i, (bp, fl) in enumerate(dismember)))
                if len(dismember) != sp.num_skin_partition_blocks:
                    print(f'      !! {len(dismember)} dismember partitions != '
                          f'{sp.num_skin_partition_blocks} NiSkinPartition '
                          f'blocks (engine indexes them in lockstep)')
                    problems += 1

            covered = set()
            for pi in range(sp.num_skin_partition_blocks):
                p = sp.skin_partition_blocks[pi]
                nb = p.num_bones
                nv = p.num_vertices
                nt = p.num_triangles
                ns = p.num_strips
                nw = p.num_weights_per_vertex
                has_map = p.has_vertex_map or p.num_vertices == len(p.vertex_map)
                print(f'    Partition[{pi}]: bones={nb} verts={nv} tris={nt} '
                      f'strips={ns} weightsPerVert={nw} '
                      f'hasVertMap={bool(p.has_vertex_map)} '
                      f'hasVertWeights={bool(p.has_vertex_weights)} '
                      f'hasBoneIndices={bool(p.has_bone_indices)}')

                if nb > SKYRIM_MAX_BONES_PER_PARTITION:
                    print(f'      !! {nb} bones exceeds Skyrim per-partition '
                          f'limit of {SKYRIM_MAX_BONES_PER_PARTITION}')
                    problems += 1
                bad_bone = [b for b in p.bones if b >= n_skin_bones]
                if bad_bone:
                    print(f'      !! bone indices out of range: {bad_bone[:8]} '
                          f'(skin has {n_skin_bones})')
                    problems += 1
                if has_map:
                    bad_v = [v for v in p.vertex_map if v >= n_geom_verts]
                    covered.update(int(v) for v in p.vertex_map)
                    if bad_v:
                        print(f'      !! vertex map indices out of range: '
                              f'{bad_v[:8]} (geometry has {n_geom_verts})')
                        problems += 1
                for t in p.triangles:
                    if t.v_1 >= nv or t.v_2 >= nv or t.v_3 >= nv:
                        print(f'      !! triangle ({t.v_1},{t.v_2},{t.v_3}) '
                              f'indexes past partition vert count {nv}')
                        problems += 1
                        break
                if p.has_bone_indices:
                    bad_pal = 0
                    for bi in p.bone_indices:
                        for k in range(nw):
                            if bi[k] >= nb:
                                bad_pal += 1
                                break
                    if bad_pal:
                        print(f'      !! {bad_pal} vertices reference palette '
                              f'slots >= {nb}')
                        problems += 1

            if n_geom_verts and covered and len(covered) != n_geom_verts:
                print(f'    NOTE: partitions cover {len(covered)} of '
                      f'{n_geom_verts} geometry vertices')

    if not found:
        print('  (no skinned geometry)')
    return problems


def main():
    args = sys.argv[1:]
    if not args or '-h' in args or '--help' in args:
        print(__doc__)
        sys.exit(0 if args else 1)
    slots_only = '--slots' in args
    args = [a for a in args if a != '--slots']
    paths = []
    for a in args:
        p = Path(a)
        if p.is_dir():
            paths.extend(sorted(p.rglob('*.nif')))
        else:
            paths.append(p)
    total = 0
    for p in paths:
        try:
            total += (dump_slots if slots_only else dump_nif)(str(p))
        except Exception as e:
            print(f'\n=== {p}\n  ERROR: {e}')
            total += 1
    print(f'\n{total} problem(s) found across {len(paths)} file(s).')
    sys.exit(1 if total else 0)


if __name__ == '__main__':
    main()
