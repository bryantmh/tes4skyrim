"""SpeedTree .spt parser (Oblivion to New Vegas, SpeedTreeCAD 4.x, "__IdvSpt_02_").

The file is a flat stream of <int32 section id> <payload>. Every section is consumed and an unknown id raises.
The section ids are documented in references/spttools-master/FORMAT.

Usage:
    python -m asset_convert.speedtree.spt_parser <spt_or_dir>... [--survey]

See: docs/commentary/asset_convert_speedtree.md#spt-sections
"""
from __future__ import annotations

import argparse
import struct
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from asset_convert.sources import source_files

# ---------------------------------------------------------------------------
# Structures
# ---------------------------------------------------------------------------

@dataclass
class BezierSpline:
    """A curve y(x) over [0, 1] through `points` (x, y, tangent x, tangent y, tangent length), scaled to [lo, hi]."""

    lo: float = 0.0
    hi: float = 0.0
    variance: float = 0.0
    points: list = field(default_factory=list)

    @classmethod
    def parse(cls, text: str) -> BezierSpline:
        """The curve in "BezierSpline lo hi variance { count points }"."""
        words = text.replace('{', ' ').replace('}', ' ').split()
        if words[0] != 'BezierSpline':
            raise SptParseError(f'bad spline header: {text[:40]!r}')
        values = [float(w) for w in words[5:5 + int(words[4]) * 5]]
        return cls(*map(float, words[1:4]), [tuple(values[i:i + 5]) for i in range(0, len(values), 5)])


@dataclass
class LevelParams:
    """Shape parameters of one level: trunk, branches or leaves."""

    disturbance: BezierSpline = None
    gravity: BezierSpline = None
    flexibility: BezierSpline = None
    flex_profile: BezierSpline = None
    length: BezierSpline = None
    radius: BezierSpline = None
    radius_profile: BezierSpline = None
    start_angle: BezierSpline = None
    gravity_profile: BezierSpline = None
    cross_segments: int = 3
    length_segments: int = 3
    child_first: float = 0.0
    child_last: float = 1.0
    child_freq: float = 0.0
    u_tile: float = 1.0
    v_tile: float = 1.0
    u_abs: int = 0
    v_abs: int = 0
    random_v_offset: int = 0
    twist: float = 0.0
    seg_pack: float = 1.0
    flare_count: int = 0
    flare_balance: float = 1.0
    flare_radial_infl: float = 0.0
    flare_radial_infl_var: float = 0.0
    flare_radial_exp: float = 1.0
    flare_radial_dist: float = 0.0
    flare_radial_dist_var: float = 0.0
    flare_length_dist: float = 0.0
    flare_length_dist_var: float = 0.0
    flare_length_exp: float = 1.0
    rough_amount: float = 0.0
    seg_keep_length: float = 1.0
    seg_keep_cross: float = 1.0
    gen_dist: float = 0.0
    gen_depth: int = 0
    fork_enabled: int = 0
    fork_bias: float = 0.0
    fork_angle: float = 0.0
    fork_limit: int = 0
    cross_profile: BezierSpline = None
    normal_profile: BezierSpline = None
    rough_vert_freq: float = 0.0
    rough_horiz_freq: float = 0.0
    rough_amount_var: float = 0.0
    rough_profile: BezierSpline = None
    gen_profile: BezierSpline = None
    seam_bias: BezierSpline = None
    gnarl: float = 0.0
    gnarl_profile: BezierSpline = None
    rough_unison: int = 0


@dataclass
class LeafMap:
    """One leaf texture; `size` is a share of the tree's, `world_size` the product the CAD tool stored."""

    blossom: int = 0
    color: tuple = (1.0, 1.0, 1.0)
    orientation_var: float = 0.0
    texture: str = ''
    origin: tuple = (0.5, 0.5, 0.0)
    size: tuple = (0.1, 0.1, 0.0)
    world_size: tuple = (0.0, 0.0, 0.0)
    unknown7: float = 1.0
    use_mesh: int = 0
    mesh_index: int = 0
    hang: float = 0.0
    rotate: float = 0.0


@dataclass
class FrondMap:
    """One frond texture."""

    texture: str = ''
    unknown3: float = 1.0
    size_factor: float = 1.0
    min_angle: float = 0.0
    max_angle: float = 0.0


@dataclass
class Collision:
    """A sphere (x, y, z, radius), capsule (x, y, z, radius, length) or box (6 floats)."""

    kind: str = 'sphere'
    values: tuple = ()
    angles: tuple = (0.0, 0.0, 0.0)


@dataclass
class TexLayer:
    """One texture layer's coordinate mapping; a tree stores seven per level and seven for the roots, or none."""

    u_tile: float = 1.0
    v_tile: float = 1.0
    u_abs: int = 0
    v_abs: int = 0
    twist: float = 0.0
    random_v_offset: int = 0
    v_offset: float = 0.0
    clamp_u: int = 0
    clamp_v: int = 0
    left: float = 0.0
    right: float = 1.0
    bottom: float = 0.0
    top: float = 1.0
    u_offset: float = 0.0
    sync_to_diffuse: int = 1


@dataclass
class LeafMesh:
    """One mesh leaf: `tris` is a flat list of vertex indices."""

    name: str = ''
    verts: list = field(default_factory=list)
    uvs: list = field(default_factory=list)
    tris: list = field(default_factory=list)


@dataclass
class SptTree:
    """Everything a .spt stores; `levels` runs from the trunk to the leaves."""

    path: str = ''
    version: str = ''
    bark_texture: str = ''
    seed: int = 0
    size: float = 100.0
    size_variance: float = 0.0
    orientation_angle: float = 0.0
    num_levels: int = 0
    levels: list = field(default_factory=list)
    roots_level: LevelParams | None = None
    roots_depth: int = 0
    roots_first: float = 0.0
    roots_last: float = 1.0
    roots_freq: float = 0.0
    leaf_maps: list = field(default_factory=list)
    frond_maps: list = field(default_factory=list)
    fronds_enabled: int = 0
    fronds_level: int = 0
    fronds_num_blades: int = 1
    fronds_extruded: int = 0
    collisions: list = field(default_factory=list)
    floor_enabled: int = 0
    floor_value: float = 0.0
    floor_level: int = 0
    floor_exponent: float = 1.0
    floor_bias: float = 0.0
    composite_map: str = ''
    leaf_quads: list = field(default_factory=list)
    billboard_quads: list = field(default_factory=list)
    frond_quads: list = field(default_factory=list)
    leaf_blossom_distance: float = 0.0
    leaf_blossom_depth: int = 0
    leaf_blossom_weight: float = 0.0
    leaf_placement_tolerance: float = 0.0
    leaf_collision: int = 0
    leaf_rock: float = 0.0
    leaf_rustle: float = 0.0
    wind_level: int = 0
    first_visible_level: int = 0
    flare_seed: int = 444
    lod_levels: int = 6
    lod_max_volume: float = 1.0
    lod_fuzziness: float = 0.0
    lod_large_branch: float = 0.05
    branch_material: tuple = ()
    leaf_material: tuple = ()
    leaf_meshes: list = field(default_factory=list)


    tex_layers: list = field(default_factory=list)


# ---------------------------------------------------------------------------
# Sections: ids, attributes and value patterns
# ---------------------------------------------------------------------------

#: Section ids without a payload that change nothing.
_MARKERS = {
    1001, 1002, 1003, 1004, 1005, 1008, 1009, 1010, 1011, 1012, 1015, 1016,
    7000, 7001, 8000, 8001, 9000, 9001, 9005, 9006, 10000, 10001, 11000, 11001,
    12000, 12001, 13000, 13001, 14001, 15000, 15001, 16000, 16001,
    18000, 18001, 19000, 19001, 20000, 20001, 25000, 25001,
    26000, 26001, 27000, 27001, 28000, 28001, 29000, 29001, 30000, 30001,
    26002, 26003, 40006, 40007, 40008, 50000, 50001, 50003,
    60000, 60001, 60002, 60003, 60004, 60005, 60009,
    70000, 70001,
    71000, 71005, 71011, 71014, 71015, 72000, 72004, 73000, 73001, 73002,
    74000, 74001, 75000, 75001,
}

#: Payloads read and dropped, one letter per value: float, int, byte, string.
_PATTERNS = {
    1006: 'i', 71001: 'i', 71004: 'i', 71007: 'fff', 71008: 'fff', 71009: 'fff', 71012: 'i',
    2001: 'f', 2002: 'b', 2003: 'f', 2004: 'i',
    3003: 'b', 3004: 'f', 3005: 'f',
    3006: 'b', 3009: 'b', 3010: 'f',
    5000: 'fff', 5001: 'fff', 5002: 'fff', 5003: 'fff', 5004: 'fff',
    5005: 'f', 5006: 'b',
    8002: 'i', 8004: 'i', 8006: 'f',
    8007: 'i', 8008: 'i', 8009: 'f' * 13,
    9002: 'i', 9003: 'f', 9004: 'f', 9008: 'f', 9009: 'f',
    9010: 'f', 9011: 'i',
    13005: 's', 13006: 'i', 13008: 'i', 13009: 'i', 13010: 'f',
    13011: 'f', 13012: 'f', 13013: 'f',
    14007: 'i', 14008: 'i',
    16014: 'f',
    18002: 'fff', 18003: 'fff', 18004: 'fff', 18005: 's',
    19002: 'i',
    20003: 'b', 20004: 'b', 20005: 'f' * 8,
    22000: 'b', 23002: 'f', 23003: 'f',
    25002: 'f', 25003: 'i', 25004: 'i', 25005: 'i', 25006: 'i', 25007: 'b',
    28002: 'b', 28003: 'f', 28004: 'i',
    30002: 'f', 30003: 'f', 30004: 'f', 30005: 'f', 30006: 'f',
    30007: 'f', 30008: 'f', 30009: 'f',
    60006: 's', 60007: 'i', 60008: 'i',
    70002: 's', 70003: 's', 70004: 's', 70005: 's', 70006: 's',
    70007: 's', 70008: 's',
    75002: 'f', 75003: 'f', 75004: 'b', 75005: 'f',
}

_LEVEL_FIELDS = {6008: ('cross_segments', 'i'), 6009: ('length_segments', 'i'),
                 6010: ('child_first', 'f'), 6011: ('child_last', 'f'),
                 6012: ('child_freq', 'f'), 6013: ('u_tile', 'f'),
                 6014: ('v_tile', 'f'), 6015: ('u_abs', 'b'),
                 6016: ('v_abs', 'b'),
                 6000: ('disturbance', 'S'), 6001: ('gravity', 'S'), 6002: ('flexibility', 'S'),
                 6003: ('flex_profile', 'S'), 6004: ('length', 'S'), 6005: ('radius', 'S'),
                 6006: ('radius_profile', 'S'), 6007: ('start_angle', 'S'), 6017: ('gravity_profile', 'S')}
_FLARE_FIELDS = {16002: ('seg_pack', 'f'), 16003: ('flare_count', 'i'),
                 16004: ('flare_balance', 'f'),
                 16005: ('flare_radial_infl', 'f'),
                 16006: ('flare_radial_infl_var', 'f'),
                 16007: ('flare_radial_exp', 'f'),
                 16008: ('flare_radial_dist', 'f'),
                 16009: ('flare_radial_dist_var', 'f'),
                 16010: ('flare_length_dist', 'f'),
                 16011: ('flare_length_dist_var', 'f'),
                 16012: ('flare_length_exp', 'f')}
_ROUGH_FIELDS = {26004: ('rough_amount', 'f'), 26005: ('seg_keep_length', 'f'),
                 26006: ('seg_keep_cross', 'f'), 26007: ('gen_dist', 'f'),
                 26008: ('gen_depth', 'i'), 26009: ('fork_enabled', 'b'),
                 26010: ('fork_bias', 'f'), 26011: ('fork_angle', 'f'),
                 26012: ('fork_limit', 'i'), 26013: ('cross_profile', 'S'),
                 26014: ('normal_profile', 'S'), 26015: ('rough_vert_freq', 'f'),
                 26016: ('rough_horiz_freq', 'f'),
                 26017: ('rough_amount_var', 'f'), 26018: ('rough_profile', 'S'),
                 26019: ('gen_profile', 'S'), 26020: ('seam_bias', 'S'),
                 26021: ('gnarl', 'f'), 26022: ('gnarl_profile', 'S'),
                 26023: ('rough_unison', 'b')}
_LEAF_FIELDS = {4000: ('blossom', 'b'), 4001: ('color', 'fff'),
                4002: ('orientation_var', 'f'), 4003: ('texture', 's'),
                4004: ('origin', 'fff'), 4005: ('size', 'fff'),
                4006: ('world_size', 'fff'), 4007: ('unknown7', 'f')}
_FROND_FIELDS = {14002: ('texture', 's'), 14003: ('unknown3', 'f'),
                 14004: ('size_factor', 'f'), 14005: ('min_angle', 'f'),
                 14006: ('max_angle', 'f')}
_TEXLAYER_FIELDS = {50004: ('u_tile', 'f'), 50005: ('v_tile', 'f'),
                    50006: ('u_abs', 'b'), 50007: ('v_abs', 'b'),
                    50008: ('twist', 'f'), 50009: ('random_v_offset', 'b'),
                    50010: ('v_offset', 'f'), 50011: ('clamp_u', 'b'),
                    50012: ('clamp_v', 'b'), 50013: ('left', 'f'),
                    50014: ('right', 'f'), 50015: ('bottom', 'f'),
                    50016: ('top', 'f'), 50017: ('u_offset', 'f'),
                    50018: ('sync_to_diffuse', 'b')}
_LEAFMESH_FIELDS = {72001: ('use_mesh', 'b'), 72003: ('mesh_index', 'i'),
                    72005: ('hang', 'f'), 72006: ('rotate', 'f')}
_TREE_FIELDS = {1000: ('version', 's'), 1014: ('num_levels', 'i'), 2000: ('bark_texture', 's'), 2005: ('seed', 'i'),
                2006: ('size', 'f'), 2007: ('size_variance', 'f'), 3000: ('leaf_blossom_distance', 'f'),
                3001: ('leaf_blossom_depth', 'i'), 3002: ('leaf_blossom_weight', 'f'),
                3007: ('leaf_placement_tolerance', 'f'), 3008: ('leaf_collision', 'i'),
                8003: ('branch_material', 'f' * 13), 8005: ('leaf_material', 'f' * 13),
                9007: ('lod_levels', 'i'), 9012: ('lod_max_volume', 'f'), 9013: ('lod_fuzziness', 'f'),
                9014: ('lod_large_branch', 'f'), 11002: ('wind_level', 'i'), 13002: ('fronds_level', 'i'),
                13003: ('fronds_extruded', 'i'), 13004: ('fronds_num_blades', 'i'), 13007: ('fronds_enabled', 'b'),
                16013: ('flare_seed', 'i'), 20002: ('composite_map', 's'), 21000: ('leaf_rock', 'f'),
                21001: ('leaf_rustle', 'f'), 27002: ('floor_enabled', 'b'), 27003: ('floor_value', 'f'),
                27004: ('floor_level', 'i'), 27005: ('floor_exponent', 'f'), 29002: ('first_visible_level', 'i'),
                40002: ('roots_depth', 'i'), 40003: ('roots_first', 'f'), 40004: ('roots_last', 'f'),
                40005: ('roots_freq', 'f'), 74002: ('orientation_angle', 'f')}
_TWIST_FIELDS = {15002: ('random_v_offset', 'b'), 15003: ('twist', 'f')}

#: Section id -> (owner, attribute, pattern) of every section that sets one attribute; see `_Sections.owner`.
_FIELDS = {sid: (owner, *spec) for owner, table in (
    ('tree', _TREE_FIELDS), ('level', _LEVEL_FIELDS), ('twist', _TWIST_FIELDS), ('flare', _FLARE_FIELDS),
    ('rough', _ROUGH_FIELDS), ('leaf_maps', _LEAF_FIELDS), ('leaf_extra', _LEAFMESH_FIELDS),
    ('frond_maps', _FROND_FIELDS), ('tex_layers', _TEXLAYER_FIELDS), ('leaf_meshes', {71003: ('name', 's')}),
) for sid, spec in table.items()}

#: Section id -> the group it moves to its next member: the fields of these groups come in level (or map) order.
_NEXT_IN_GROUP = {7000: 'leaf_extra', 15002: 'twist', 16002: 'flare', 26002: 'rough'}
#: Section id -> (tree list, class) of the sections that open a list entry.
_NEW_ENTRY = {1007: ('leaf_maps', LeafMap), 14000: ('frond_maps', FrondMap), 50002: ('tex_layers', TexLayer),
              71002: ('leaf_meshes', LeafMesh)}
_COLLISIONS = {12002: ('sphere', 'ffff'), 12003: ('capsule', 'fffff'), 12004: ('box', 'ffffff')}
_QUADS = {10002: 'leaf_quads', 10003: 'billboard_quads', 10004: 'frond_quads'}
_MESH_ITEMS = {71006: ('verts', 'fff'), 71010: ('uvs', 'ff'), 71013: ('tris', 'i')}
#: Struct codes of the patterns' letters; the rest are strings ('s') and splines ('S').
_CODES = {'f': '<f', 'i': '<i', 'b': 'B'}


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------

class SptParseError(Exception):
    """A .spt that does not follow the format."""


class _Sections:
    """Reads one file's sections into `tree`."""

    def __init__(self, path, data: bytes):
        """Start at the head of `data`."""
        self.tree = SptTree(path=str(path))
        self.data, self.pos = data, 0
        self.in_roots = False
        self.level = None
        self.at = Counter()

    def one(self, letter: str):
        """The next value of a pattern letter."""
        if letter in _CODES:
            value, = struct.unpack_from(_CODES[letter], self.data, self.pos)
            self.pos += struct.calcsize(_CODES[letter])
            return value
        size = self.one('i')
        if not 0 <= size <= 1 << 20:
            raise SptParseError(f'bad string length {size} at {self.pos - 4}')
        text = self.data[self.pos:self.pos + size].decode('latin-1').rstrip('\x00')
        self.pos += size
        return BezierSpline.parse(text) if letter == 'S' else text

    def read(self, pattern: str):
        """The next value, or the tuple of them when `pattern` has several letters."""
        values = tuple(map(self.one, pattern))
        return values if len(values) > 1 else values[0]

    def level_owner(self, name: str) -> LevelParams | None:
        """The level that takes a field of group `name`: the roots, the open level, or the group's next in turn."""
        tree = self.tree
        if self.in_roots:
            tree.roots_level = tree.roots_level or LevelParams()
            return tree.roots_level
        if name == 'level':
            if self.level is None:
                self.level = LevelParams()
                tree.levels.append(self.level)
            return self.level
        return tree.levels[self.at[name] - 1] if 0 < self.at[name] <= len(tree.levels) else None

    def owner(self, name: str):
        """The object that takes a field of group `name`, or None to drop it."""
        if name == 'tree':
            return self.tree
        if name == 'leaf_extra':
            index = self.at[name]
            return self.tree.leaf_maps[index - 1] if 0 < index <= len(self.tree.leaf_maps) else None
        entries = getattr(self.tree, name, None)
        return self.level_owner(name) if entries is None else entries[-1]

    def capsule_angle(self, sid: int) -> None:
        """One angle of the current capsule; the 73000 groups follow the capsules' order."""
        angle = self.read('f')
        capsules = [c for c in self.tree.collisions if c.kind == 'capsule'][self.at['capsule']:]
        if capsules:
            angles = list(capsules[0].angles)
            angles[sid - 73004] = angle
            capsules[0].angles = tuple(angles)

    def add_items(self, sid: int) -> bool:
        """Take a section holding list items; False when `sid` is none."""
        if sid in _COLLISIONS:
            kind, pattern = _COLLISIONS[sid]
            self.tree.collisions.append(Collision(kind, self.read(pattern)))
            return True
        if sid in _QUADS:
            getattr(self.tree, _QUADS[sid]).extend(self.read('f' * 8) for _ in range(self.read('i')))
            return True
        if sid in _MESH_ITEMS:
            name, pattern = _MESH_ITEMS[sid]
            getattr(self.tree.leaf_meshes[-1], name).append(self.read(pattern))
            return True
        return False

    def change_state(self, sid: int) -> bool:
        """Take a section that says what the next ones belong to, or needs converting; False when `sid` is none."""
        if sid in (40000, 40001):
            self.in_roots = sid == 40000
            return True
        if sid == 1017:
            self.level = None
            return True
        if sid == 27006:
            self.tree.floor_bias = 1.0 - self.read('f')
            return True
        if sid == 73003:
            self.at['capsule'] += 1
            return True
        if sid in (73004, 73005, 73006):
            self.capsule_angle(sid)
            return True
        return False

    def take(self, sid: int) -> None:
        """Consume section `sid`."""
        if sid in _NEXT_IN_GROUP and not self.in_roots:
            self.at[_NEXT_IN_GROUP[sid]] += 1
        if sid in _NEW_ENTRY:
            name, kind = _NEW_ENTRY[sid]
            getattr(self.tree, name).append(kind())
        elif sid in _FIELDS:
            group, name, pattern = _FIELDS[sid]
            value, target = self.read(pattern), self.owner(group)
            if target is not None:
                setattr(target, name, value)
        elif sid in _PATTERNS:
            self.read(_PATTERNS[sid])
        elif not (sid in _MARKERS or self.add_items(sid) or self.change_state(sid)):
            raise SptParseError(f'unknown section {sid} at offset {self.pos - 4}')


def parse_spt(path) -> SptTree:
    """The tree in a .spt file; raises `SptParseError` when any of it cannot be read."""
    data = source_files.read_bytes(path)
    sections = _Sections(path, data)
    try:
        while sections.pos < len(data) - 3:
            sections.take(sections.one('i'))
    except (struct.error, IndexError) as e:
        raise SptParseError(f'{path}: truncated read at {sections.pos}: {e}') from e
    except SptParseError as e:
        raise SptParseError(f'{path}: {e}') from e
    tree = sections.tree
    if sections.pos != len(data):
        raise SptParseError(f'{path}: trailing bytes ({sections.pos}/{len(data)})')
    if tree.num_levels and len(tree.levels) != tree.num_levels:
        raise SptParseError(f'{path}: {len(tree.levels)} levels parsed, {tree.num_levels} declared')
    return tree


# ---------------------------------------------------------------------------
# CLI: dump / survey
# ---------------------------------------------------------------------------

def _dump_level(index: int, level: LevelParams) -> None:
    """Print one level's curves and counts."""
    curves = ' '.join(f'{name}=({curve.lo:.4g},{curve.hi:.4g}+-{curve.variance:.4g})'
                      for name, curve in vars(level).items() if isinstance(curve, BezierSpline))
    print(f'  [{index}] {curves}')
    print(f'       segs={level.cross_segments}x{level.length_segments} children: first={level.child_first} '
          f'last={level.child_last} freq={level.child_freq} fork={level.fork_enabled} flares={level.flare_count} '
          f'gnarl={level.gnarl}')


def _dump(tree: SptTree) -> None:
    """Print what a tree stores."""
    print(f'== {tree.path}')
    print(f'  version={tree.version} seed={tree.seed} size={tree.size} +-{tree.size_variance} '
          f'bark={tree.bark_texture!r}')
    for i, level in enumerate(tree.levels):
        _dump_level(i, level)
    for entry in (*tree.leaf_maps, *tree.frond_maps, *tree.collisions):
        print(f'  {entry}')
    print(f'  fronds: on={tree.fronds_enabled} level={tree.fronds_level} blades={tree.fronds_num_blades}')
    print(f'  floor: on={tree.floor_enabled} val={tree.floor_value} level={tree.floor_level}')
    print(f'  roots: freq={tree.roots_freq}')


def _survey(trees: list) -> None:
    """Print how many trees use each feature the converter leaves out."""
    for title, uses in (('fronds enabled', lambda t: t.fronds_enabled),
                        ('leaf meshes used', lambda t: any(m.use_mesh for m in t.leaf_maps)),
                        ('box collisions', lambda t: any(c.kind == 'box' for c in t.collisions))):
        found = [Path(t.path).name for t in trees if uses(t)]
        print(f'{title}: {len(found)} {found[:10]}')


def main() -> None:
    """Dump or survey the .spt files named on the command line."""
    ap = argparse.ArgumentParser(description='Parse/dump .spt files')
    ap.add_argument('paths', nargs='+', help='.spt files or directories')
    ap.add_argument('--survey', action='store_true', help='aggregate stats over all files instead of full dumps')
    args = ap.parse_args()
    files = [f for p in map(Path, args.paths) for f in (
        [p / rel for rel in source_files.relative_paths(p, '.spt')] if source_files.is_dir(p) else [p])]
    trees = []
    for f in files:
        try:
            trees.append(parse_spt(f))
        except SptParseError as e:
            print(' FAIL', e)
    print(f'parsed {len(trees)}/{len(files)}')
    if args.survey:
        _survey(trees)
        return
    for tree in trees:
        _dump(tree)


if __name__ == '__main__':
    main()
