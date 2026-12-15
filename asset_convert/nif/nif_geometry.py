"""Geometry methods of NIF blocks: triangles, vertex weights, vertex hashes, bounds, packed collision sub shapes.

Ported from PyFFI 2.2.3 (BSD; see PYFFI_LICENSE.rst). `HELPERS` maps each struct name to its methods for
``nifcore``; `self._ns` is the native NifFormat namespace.

See: docs/commentary/asset_convert_nif_core.md#ported-helpers
"""

import logging
from itertools import chain, repeat

#: Largest magnitude float_to_int returns for an infinity.
_INT_LIMIT = 2147483648


# ---------------------------------------------------------------------------
# Number and strip helpers
# ---------------------------------------------------------------------------


def float_to_int(value):
    """`value` rounded half away from zero; NaN becomes 0 and infinities +-2147483648 (each logged)."""
    try:
        return int(value + 0.5 if value > 0 else value - 0.5)
    except ValueError:
        logging.getLogger('nif.math').warning('float_to_int converted nan to 0.')
        return 0
    except OverflowError:
        sign = '+' if value > 0 else '-'
        logging.getLogger('nif.math').warning(
            'float_to_int converted %sinf to %s%i.' % (sign, sign, _INT_LIMIT))
        return _INT_LIMIT if value > 0 else -_INT_LIMIT


def triangulate(strips):
    """The triangles of `strips` with alternating winding; degenerate triangles are dropped."""
    triangles = []
    for strip in strips:
        if len(strip) < 3:
            continue
        it = iter(strip)
        flip = False
        t1, t2 = next(it), next(it)
        for _ in range(2, len(strip)):
            flip = not flip
            t0, t1, t2 = t1, t2, next(it)
            if t0 == t1 or t1 == t2 or t2 == t0:
                continue
            triangles.append((t0, t1, t2) if flip else (t0, t2, t1))
    return triangles


# ---------------------------------------------------------------------------
# Triangles
# ---------------------------------------------------------------------------


def shape_get_triangles(self):
    """The (v_1, v_2, v_3) tuples of a NiTriShapeData."""
    return [(t.v_1, t.v_2, t.v_3) for t in self.triangles]


def shape_set_triangles(self, triangles):
    """Replace a NiTriShapeData's triangles."""
    n = len(triangles)
    self.num_triangles = n
    self.num_triangle_points = 3 * n
    self.has_triangles = n > 0
    self.triangles.update_size()
    for dst, (a, b, c) in zip(self.triangles, triangles):
        dst.v_1, dst.v_2, dst.v_3 = a, b, c


def shape_set_strips(self, strips):
    """Replace a NiTriShapeData's triangles with those of `strips`."""
    self.set_triangles(triangulate(strips))


def strips_get_triangles(self):
    """The triangles of a NiTriStripsData."""
    return triangulate(self.points)


def strips_set_strips(self, strips):
    """Replace a NiTriStripsData's strips."""
    self.num_strips = len(strips)
    self.strip_lengths.update_size()
    for i, strip in enumerate(strips):
        self.strip_lengths[i] = len(strip)
    self.num_triangles = sum(len(strip) - 2 for strip in strips)
    self.points.update_size()
    self.has_points = len(strips) > 0
    for i, strip in enumerate(strips):
        for j, idx in enumerate(strip):
            self.points[i][j] = idx


def strips_set_triangles(self, triangles):
    """Replace a NiTriStripsData's strips with one three-index strip per triangle."""
    self.set_strips([list(tri) for tri in triangles])


def partition_get_triangles(self):
    """The triangles of a skin partition block, in its own vertex numbering."""
    if self.num_strips:
        yield from triangulate(self.strips)
        return
    for tri in self.triangles:
        yield (tri.v_1, tri.v_2, tri.v_3)


def partition_get_mapped_triangles(self):
    """The triangles of a skin partition block, in the geometry's vertex numbering."""
    for tri in self.get_triangles():
        yield tuple(self.vertex_map[v] for v in tri)


def get_dismember_partitions(self):
    """(triangles, body part per triangle) of a BSDismemberSkinInstance."""
    triangles, partmap = [], []
    for bodypart, block in zip(self.partitions, self.skin_partition.skin_partition_blocks):
        part_triangles = list(block.get_mapped_triangles())
        triangles += part_triangles
        partmap += [bodypart.body_part] * len(part_triangles)
    return triangles, partmap


def get_interchangeable_tri_shape(self, triangles=None):
    """A NiTriShape equal to this shape, with its own NiTriShapeData (`triangles` replaces the source's)."""
    ns = self._ns
    shape = ns.NiTriShape().deepcopy(ns.NiTriBasedGeom().deepcopy(self))
    shapedata = ns.NiTriShapeData().deepcopy(ns.NiTriBasedGeomData().deepcopy(self.data))
    shapedata.set_triangles(self.data.get_triangles() if triangles is None else triangles)
    shape.data = shapedata
    return shape


# ---------------------------------------------------------------------------
# Skin weights
# ---------------------------------------------------------------------------


def validate_skin(self):
    """Raise NifError when the skin instance lacks data or a skeleton root, or bone counts disagree."""
    skin = self.skin_instance
    if skin is None:
        return
    error = self._ns.NifError
    if skin.data is None:
        raise error('NiGeometry has NiSkinInstance without NiSkinData')
    if skin.skeleton_root is None:
        raise error('NiGeometry has NiSkinInstance without skeleton root')
    if skin.num_bones != skin.data.num_bones:
        raise error('NiSkinInstance and NiSkinData have different number of bones')


def get_vertex_weights(self):
    """Per vertex, the [bone number, weight] pairs of its nonzero weights (repeats of a bone summed)."""
    if not self.skin_instance:
        raise self._ns.NifError('Cannot get vertex weights of geometry without skin.')
    self._validate_skin()
    weights = [[] for _ in range(self.data.num_vertices)]
    for bonenum, bonedata in enumerate(self.skin_instance.data.bone_list):
        for skinweight in bonedata.vertex_weights:
            if skinweight.weight == 0:
                continue
            pairs = weights[skinweight.index]
            for pair in pairs:
                if pair[0] == bonenum:
                    pair[1] += skinweight.weight
                    break
            else:
                pairs.append([bonenum, skinweight.weight])
    return weights


# ---------------------------------------------------------------------------
# Vertex hashes and bounds
# ---------------------------------------------------------------------------


def get_vertex_hash_generator(self, vertexprecision=3, normalprecision=3, uvprecision=5, vcolprecision=3):
    """Per vertex, a tuple of rounded vertex, normal, uv and color values (precision = digits after the point)."""
    rows = []
    if self.has_vertices:
        rows.append(([self.vertices], 'xyz', 10 ** vertexprecision))
    if self.has_normals:
        rows.append(([self.normals], 'xyz', 10 ** normalprecision))
    if len(self.uv_sets):
        rows.append((list(self.uv_sets), 'uv', 10 ** uvprecision))
    if self.has_vertex_colors:
        rows.append(([self.vertex_colors], 'rgba', 10 ** vcolprecision))
    for i in range(self.num_vertices):
        yield tuple(float_to_int(getattr(array[i], f) * factor)
                    for arrays, fields, factor in rows for array in arrays for f in fields)


def update_center_radius(self):
    """Set center to the bounding box center and radius to the farthest vertex from it (0 without vertices)."""
    if len(self.vertices) == 0:
        self.center.x = self.center.y = self.center.z = 0.0
        self.radius = 0.0
        return
    xs = [v.x for v in self.vertices]
    ys = [v.y for v in self.vertices]
    zs = [v.z for v in self.vertices]
    cx, cy, cz = (min(xs) + max(xs)) * 0.5, (min(ys) + max(ys)) * 0.5, (min(zs) + max(zs)) * 0.5
    self.center.x, self.center.y, self.center.z = cx, cy, cz
    r2 = 0.0
    for v in self.vertices:
        dx, dy, dz = cx - v.x, cy - v.y, cz - v.z
        r2 = max(r2, dx * dx + dy * dy + dz * dz)
    self.radius = r2 ** 0.5


def get_sub_shapes(self):
    """The packed shape's sub shapes: the data's (Fallout 3 on) or its own (Oblivion)."""
    if self.data and self.data.sub_shapes:
        return self.data.sub_shapes
    return self.sub_shapes


def packed_vertex_hash_generator(self, vertexprecision=3, subshape_index=None):
    """Rounded vertices of a packed shape: (sub shape, hash) for all, or the hashes of one sub shape."""
    factor = 10 ** vertexprecision
    subs = self.get_sub_shapes()
    if subshape_index is None:
        owners = chain(*[repeat(i, sub.num_vertices) for i, sub in enumerate(subs)])
        for matid, vert in zip(owners, self.data.vertices):
            yield matid, tuple(float_to_int(value * factor) for value in vert.as_list())
        return
    first = sum(sub.num_vertices for _, sub in zip(range(subshape_index), subs))
    for index in range(first, first + subs[subshape_index].num_vertices):
        yield tuple(float_to_int(value * factor) for value in self.data.vertices[index].as_list())


#: {struct name: {method name: function}} installed by ``nifcore``.
HELPERS = {
    'NiTriShapeData': {'get_triangles': shape_get_triangles, 'set_triangles': shape_set_triangles,
                       'set_strips': shape_set_strips},
    'NiTriStripsData': {'get_triangles': strips_get_triangles, 'set_triangles': strips_set_triangles,
                        'set_strips': strips_set_strips},
    'SkinPartition': {'get_triangles': partition_get_triangles,
                      'get_mapped_triangles': partition_get_mapped_triangles},
    'BSDismemberSkinInstance': {'get_dismember_partitions': get_dismember_partitions},
    'NiTriBasedGeom': {'get_interchangeable_tri_shape': get_interchangeable_tri_shape},
    'NiGeometry': {'_validate_skin': validate_skin, 'get_vertex_weights': get_vertex_weights},
    'NiGeometryData': {'get_vertex_hash_generator': get_vertex_hash_generator,
                       'update_center_radius': update_center_radius},
    'bhkPackedNiTriStripsShape': {'get_sub_shapes': get_sub_shapes,
                                  'get_vertex_hash_generator': packed_vertex_hash_generator},
}
