"""A parsed `.spt` run through the native SpeedTree generator (`native/src/speedtree/`).

See: docs/commentary/asset_convert_speedtree.md#native-generator
"""
from typing import NamedTuple

import numpy as np

from asset_convert.speedtree.spt_parser import BezierSpline, LevelParams, SptTree
from core.native_ext import load_native

#: The nine curves of a level, in the order module.cpp reads them.
SPLINES = ('disturbance', 'gravity', 'flexibility', 'flex_profile', 'length', 'radius', 'radius_profile',
           'start_angle', 'gravity_profile')
#: The plain values of a level, in the order module.cpp reads them.
FIELDS = ('cross_segments', 'length_segments', 'child_first', 'child_last', 'child_freq', 'u_tile', 'v_tile',
          'u_abs', 'v_abs', 'random_v_offset', 'twist', 'seg_pack', 'flare_count', 'flare_balance',
          'flare_radial_infl', 'flare_radial_infl_var', 'flare_radial_exp', 'flare_radial_dist',
          'flare_radial_dist_var', 'flare_length_dist', 'flare_length_dist_var', 'flare_length_exp')


class EngineTree(NamedTuple):
    """One generated tree, in SpeedTree units."""

    coords: np.ndarray
    normals: np.ndarray
    uvs: np.ndarray
    strips: list
    leaf_centers: np.ndarray
    clear_trunk: float


def _spline_values(spline: BezierSpline | None) -> list:
    """A curve as lo, hi, variance, point count, points; a missing curve has no points and evaluates to 0."""
    if spline is None:
        return [0.0, 0.0, 0.0, 0]
    return [spline.lo, spline.hi, spline.variance, len(spline.points), *(v for p in spline.points for v in p)]


def _level_values(level: LevelParams) -> list:
    """One level's curves, then its plain values."""
    curves = [v for name in SPLINES for v in _spline_values(getattr(level, name))]
    return curves + [getattr(level, name) for name in FIELDS]


def tree_values(tree: SptTree, seed: int) -> np.ndarray:
    """`tree` as the flat array module.cpp reads; seed 1 means the seed the .spt stores, as in the engine."""
    values = [tree.seed if seed == 1 else seed, tree.flare_seed, tree.size, tree.size_variance,
              tree.fronds_enabled, tree.fronds_level, tree.lod_levels, tree.lod_max_volume, tree.lod_fuzziness,
              tree.lod_large_branch, tree.leaf_blossom_distance, tree.leaf_blossom_weight,
              tree.leaf_placement_tolerance, tree.leaf_blossom_depth, tree.leaf_collision, len(tree.levels),
              len(tree.leaf_maps)]
    for level in tree.levels:
        values += _level_values(level)
    for leaf in tree.leaf_maps:
        values += [leaf.blossom, leaf.size[0], leaf.size[1], leaf.orientation_var]
    return np.asarray(values, np.float64)


def generate(tree: SptTree, seed: int = 1) -> EngineTree:
    """The geometry SpeedTreeRT builds for `tree` with `seed`."""
    return EngineTree(*load_native('_speedtree_native').generate(tree_values(tree, seed)))
