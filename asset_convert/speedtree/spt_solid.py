"""Which SpeedTrees are solid, by the source game's own test.

See: docs/commentary/asset_convert_speedtree.md#which-trees-are-solid
"""
from pathlib import Path

from asset_convert.sources import source_files

#: Bare trunk below the lowest branch (world units) a tree must exceed to be solid (Oblivion.exe 0x5638d8).
SOLID_CLEAR_TRUNK = 64.0


def is_solid(spt_path: Path, clear_trunk: float) -> bool:
    """True when the source game gives the tree collision: a long clear trunk, or its own collision NIF."""
    own = Path(spt_path).parent.parent / 'meshes' / 'trees' / (Path(spt_path).stem + '.nif')
    return clear_trunk > SOLID_CLEAR_TRUNK or source_files.exists(own)


def drop_collision(geo) -> None:
    """Leave `geo` with nothing to collide with, its fallback capsule included."""
    geo.collision_verts, geo.collision_tris, geo.trunk_capsule = [], [], None
