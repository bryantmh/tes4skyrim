"""Redguard's walk node maps (WDNM) as TES4 pathgrids: one PGRD per cell a scene's nodes stand in.

See: docs/commentary/tes4_export_redguard.md#walk-maps
"""

import math
from collections import defaultdict

from .morrowind_pathgrid import cell_pathgrid_lines, split_by_cell
from .redguard_world import place_point

#: TES4 record flag the Morrowind export gives an exterior PGRD.
EXTERIOR_FLAGS = 262144
#: How near a node an added point is joined to it, and how far above or below it may lie.
JOIN, STEP = 500.0, 40.0


def export_pathgrids(run, sites: dict) -> None:
    """Every scene's walk maps, in the cells of its site, as PGRD records in `run.out`."""
    for scene, site in sites.items():
        run.out['PGRD'] += [(run.form_id(f'pgrd:{scene}:{cell}'), lines) for cell, lines in scene_pathgrids(run, scene, site)]


def scene_pathgrids(run, scene: str, site, added: dict = None) -> list:
    """[(cell, the PGRD's lines)] of a scene's walk maps in the cells of its `site`; `added` ways (`points`, `edges` between
    them) join them, each point it lists in `joins` at the nearest node a person can reach it from."""
    points, edges, graphs = [], set(), {}
    for nodes, routes in run.library.scene(scene).walk_maps:
        edges |= {(len(points) + a, len(points) + b) for a, b in neighbor_routes(nodes, routes)}
        points += [place_point(node, site) for node in nodes]
    if added:
        first, nodes = len(points), list(points)
        points += map(tuple, added['points'])
        edges |= {(first + min(pair), first + max(pair)) for pair in added['edges']}
        for one in added['joins']:
            near = [(math.dist(node, points[first + one]), i) for i, node in enumerate(nodes) if abs(node[2] - points[first + one][2]) < STEP]
            edges |= {(i, first + one) for gap, i in sorted(near)[:1] if gap < JOIN}
    split_by_cell(points, edges, site.cell_at, graphs)
    parent = [f'RecordFlags={EXTERIOR_FLAGS}', f'ParentWRLD={site.world}'] if site.world else ['RecordFlags=0']
    drawn = ((cell, cell_pathgrid_lines(graph)) for cell, graph in sorted(graphs.items()))
    return [(cell, parent + [f'ParentCELL={cell}'] + lines) for cell, lines in drawn if lines is not None]


def neighbor_routes(nodes: list, routes: set) -> set:
    """The routes no authored detour a -> c -> b with both legs shorter than a -> b replaces (connectivity kept).

    See: docs/commentary/tes4_export_redguard.md#walk-maps
    """
    near = defaultdict(dict)
    for a, b in routes:
        near[a][b] = near[b][a] = math.dist(nodes[a], nodes[b])
    return {(a, b) for a, b in routes
            if not any(c != b and max(leg, near[b].get(c, math.inf)) < near[a][b] for c, leg in near[a].items())}
