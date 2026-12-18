"""Redguard's walk node maps (WDNM) as TES4 pathgrids: one PGRD per cell a scene's nodes stand in.

See: docs/commentary/tes4_export_redguard.md#walk-maps
"""

import math
from collections import defaultdict

from .morrowind_pathgrid import cell_pathgrid_lines, split_by_cell
from .redguard_world import place_point

#: TES4 record flag the Morrowind export gives an exterior PGRD.
EXTERIOR_FLAGS = 262144


def export_pathgrids(run, sites: dict) -> None:
    """Every scene's walk maps, in the cells of its site, as PGRD records in `run.out`."""
    for scene, site in sites.items():
        graphs = {}
        for nodes, routes in run.library.scene(scene).walk_maps:
            split_by_cell([place_point(node, site) for node in nodes], neighbor_routes(nodes, routes),
                          site.cell_at, graphs)
        for cell, graph in sorted(graphs.items()):
            lines = cell_pathgrid_lines(graph)
            if lines is None:
                continue
            parent = [f'RecordFlags={EXTERIOR_FLAGS}', f'ParentWRLD={site.world}'] if site.world else ['RecordFlags=0']
            run.out['PGRD'].append((run.form_id(f'pgrd:{scene}:{cell}'), parent + [f'ParentCELL={cell}'] + lines))


def neighbor_routes(nodes: list, routes: set) -> set:
    """The routes no authored detour a -> c -> b with both legs shorter than a -> b replaces (connectivity kept).

    See: docs/commentary/tes4_export_redguard.md#walk-maps
    """
    near = defaultdict(dict)
    for a, b in routes:
        near[a][b] = near[b][a] = math.dist(nodes[a], nodes[b])
    return {(a, b) for a, b in routes
            if not any(c != b and max(leg, near[b].get(c, math.inf)) < near[a][b] for c, leg in near[a].items())}
