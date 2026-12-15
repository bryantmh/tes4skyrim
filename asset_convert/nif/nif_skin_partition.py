"""``NiTriBasedGeom.update_skin_partition``: split a skinned shape's triangles into bone-limited partitions.

Ported from PyFFI 2.2.3 (BSD; see PYFFI_LICENSE.rst) with its weight sums, set orders and partition
order kept; partitions are written as triangles (no strips), in the native vertex-cache order.
See: docs/commentary/asset_convert_nif_core.md#ported-helpers
"""

import logging
from itertools import repeat

from core.native_ext import load_native

_LOG = logging.getLogger('nif.skinpartition')


# ---------------------------------------------------------------------------
# Bone limits
# ---------------------------------------------------------------------------


def _normalize(weight) -> None:
    """Scale one vertex's [bone, weight] pairs to sum to 1."""
    total = sum([x[1] for x in weight])
    for x in weight:
        x[1] /= total


def _cap_vertex_bones(weights, maxbonespervertex) -> float:
    """Keep each vertex's strongest `maxbonespervertex` bones (renormalized), sorted by bone; the largest weight lost."""
    lost = 0.0
    for weight in weights:
        if len(weight) > maxbonespervertex:
            weight.sort(key=lambda x: x[1], reverse=True)
            lost = max(lost, max([x[1] for x in weight[maxbonespervertex:]]))
            del weight[maxbonespervertex:]
            _normalize(weight)
        weight.sort(key=lambda x: x[0])
    return lost


def _tri_bones(weights, tri) -> set:
    """The bones influencing any vertex of `tri`."""
    bones = []
    for t in tri:
        bones.extend([bonenum for bonenum, _w in weights[t]])
    return set(bones)


def _weakest_bone(weights, tri, tribones):
    """The removable bone with the least summed weight over `tri` (a vertex's only bone is not removable)."""
    sums = {}
    for bonenum in tribones:
        sums[bonenum] = 0.0
    fixed = set()
    for skinweights in [weights[t] for t in tri]:
        if len(skinweights) == 1:
            fixed.add(skinweights[0][0])
        for bonenum, boneweight in skinweights:
            sums[bonenum] += boneweight
    sums = [x for x in list(sums.items()) if x[0] not in fixed]
    if not sums:
        raise ValueError('cannot remove anymore bones in this skin; increase maxbonesperpartition and try again')
    sums.sort(key=lambda x: x[1], reverse=True)
    return sums[-1][0]


def _drop_bone(weights, tri, bone, lost) -> float:
    """Remove `bone` from each vertex of `tri` (renormalizing); the largest weight lost so far."""
    for t in tri:
        weight = weights[t]
        for i, (bonenum, boneweight) in enumerate(weight):
            if bonenum == bone:
                lost = max(lost, boneweight)
                del weight[i]
                _normalize(weight)
                break
    return lost


def _cap_triangle_bones(weights, triangles, maxbones, lost) -> float:
    """Drop the weakest bones until every triangle has at most `maxbones`; the largest weight lost."""
    for tri in triangles:
        tribones = _tri_bones(weights, tri)
        while len(tribones) > maxbones:
            lost = _drop_bone(weights, tri, _weakest_bone(weights, tri, tribones), lost)
            tribones = _tri_bones(weights, tri)
    return lost


# ---------------------------------------------------------------------------
# Partitions
# ---------------------------------------------------------------------------


def _take_matching(part, weights, triangles, partmap):
    """Add to `part` every triangle whose bones it already has (any, while empty) and index matches; the rest."""
    rest, restmap, used = [], [], set()
    for tri, partindex in zip(triangles, partmap):
        tribones = _tri_bones(weights, tri)
        if not part[0] or (part[0] >= tribones and part[2] == partindex):
            part[0] |= tribones
            part[1].append(tri)
            used |= set(tri)
            if part[2] is None:
                part[2] = partindex
        else:
            rest.append(tri)
            restmap.append(partindex)
    return rest, restmap, used


def _take_adjacent(part, weights, triangles, partmap, used, maxbones):
    """Add triangles touching `part` with its index whose bones still fit; (rest, rest map, any added)."""
    rest, restmap, added = [], [], False
    for tri, partindex in zip(triangles, partmap):
        if (used & set(tri)) and part[2] == partindex:
            tribones = _tri_bones(weights, tri)
            if len(part[0] | tribones) <= maxbones:
                part[0] |= tribones
                part[1].append(tri)
                used |= set(tri)
                added = True
                continue
        rest.append(tri)
        restmap.append(partindex)
    return rest, restmap, added


def _grow_partitions(weights, triangles, partmap, maxbones) -> list:
    """[bones, triangles, index] partitions, each grown from its first triangle through its neighbors."""
    parts = []
    while triangles:
        part = [set(), [], None]
        used = set()
        grow = True
        while grow:
            triangles, partmap, more = _take_matching(part, weights, triangles, partmap)
            used |= more
            grow = False
            if len(part[0]) < maxbones:
                triangles, partmap, grow = _take_adjacent(part, weights, triangles, partmap, used, maxbones)
        parts.append(part)
    return parts


def _merge_partitions(parts, maxbones) -> list:
    """Merge partitions of one index while their joint bones fit, until none merge."""
    merged = True
    while merged:
        merged = False
        out, taken = [], set()
        for a, parta in enumerate(parts):
            if a in taken:
                continue
            out.append(parta)
            taken.add(a)
            for b, partb in enumerate(parts):
                if b <= a or b in taken:
                    continue
                if parta[2] == partb[2] and len(parta[0] | partb[0]) <= maxbones:
                    parta[0] |= partb[0]
                    parta[1] += partb[1]
                    taken.add(b)
                    merged = True
        parts = out
    return parts


def _share_bones(parts, maxbones) -> list:
    """Reorder into runs of partitions sharing one bone set (Fallout 3)."""
    out = []
    while parts:
        shared = [parts.pop()]
        boneset = shared[0][0]
        rest = []
        for other in parts:
            if len(boneset | other[0]) <= maxbones:
                boneset |= other[0]
                shared.append(other)
                for part in shared:
                    part[0] = boneset
            else:
                rest.append(other)
        parts = rest
        out.extend(shared)
    return out


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------


def _partition_block(ns, skininst, skindata, count):
    """The skin's NiSkinPartition (the data's, the instance's, else a new one), linked to both, sized `count`."""
    if skindata.skin_partition is not None:
        skinpart = skininst.skin_partition = skindata.skin_partition
    elif skininst.skin_partition is not None:
        skinpart = skindata.skin_partition = skininst.skin_partition
    else:
        skinpart = ns.NiSkinPartition()
        skindata.skin_partition = skininst.skin_partition = skinpart
    skinpart.num_skin_partition_blocks = count
    skinpart.skin_partition_blocks.update_size()
    return skinpart


def _set_dismember(skininst, parts) -> None:
    """Body part, new-bone-set and visibility flags of each dismember partition (caps 100-999 are hidden)."""
    skininst.num_partitions = len(parts)
    skininst.partitions.update_size()
    last = None
    for bodypart, part in zip(skininst.partitions, parts):
        bodypart.body_part = part[2]
        bodypart.part_flag.start_new_boneset = 1 if last is None or last[0] != part[0] else 0
        bodypart.part_flag.editor_visible = part[2] < 100 or part[2] >= 1000
        last = part


def _write_faces(block, triangles, slot) -> None:
    """Vertex count, triangles (in partition vertex numbers) and empty strips of one partition block."""
    block.num_triangles = len(triangles)
    block.num_strips = 0
    block.has_faces = True
    block.strip_lengths.update_size()
    block.strips.update_size()
    block.triangles.update_size()
    for dst, (v_1, v_2, v_3) in zip(block.triangles, triangles):
        dst.v_1, dst.v_2, dst.v_3 = slot[v_1], slot[v_2], slot[v_3]


def _write_weights(block, vertices, weights, bones, padbones) -> None:
    """Vertex map, weights and bone indices (strongest first; by bone index with `padbones`) of one block."""
    slot = {bone: i for i, bone in enumerate(bones)}
    block.has_vertex_map = block.has_vertex_weights = block.has_bone_indices = True
    block.vertex_map.update_size()
    block.vertex_weights.update_size()
    block.bone_indices.update_size()
    n = block.num_weights_per_vertex
    for i, v in enumerate(vertices):
        block.vertex_map[i] = v
        free = set(range(block.num_bones))
        pairs = []
        for j in range(n):
            if j < len(weights[v]):
                index = slot[weights[v][j][0]]
                free.remove(index)
                pairs.append([index, weights[v][j][1]])
            else:
                pairs.append([free.pop() if padbones else 0, 0.0])
        pairs.sort(key=(lambda w: w[0]) if padbones else (lambda w: -w[1]))
        for j, (index, weight) in enumerate(pairs):
            block.bone_indices[i][j] = index
            block.vertex_weights[i][j] = weight


def _write_block(block, part, weights, limits, padbones) -> None:
    """Fill one NiSkinPartition block from [bones, triangles, index]; `limits` = (per partition, per vertex)."""
    bones = sorted(list(part[0]))
    triangles = load_native('_meshkit_native').cache_optimized_triangles(part[1])
    vertices = list(dict.fromkeys(t for tri in triangles for t in tri))
    if padbones and limits[0] != limits[1]:
        raise ValueError('when padding bones maxbonesperpartition must be equal to maxbonespervertex')
    block.num_vertices = len(vertices)
    block.num_bones = limits[0] if padbones else len(bones)
    block.num_weights_per_vertex = limits[1]
    block.bones.update_size()
    for i in range(block.num_bones):
        block.bones[i] = bones[i] if i < len(bones) else 0
    _write_faces(block, triangles, {v: i for i, v in enumerate(vertices)})
    _write_weights(block, vertices, weights, bones, padbones)


def update_skin_partition(self, maxbonesperpartition=4, maxbonespervertex=4, padbones=False,
                          triangles=None, trianglepartmap=None, maximize_bone_sharing=False):
    """Rebuild the skin partition; the largest bone weight dropped to meet the limits.

    `triangles` default to the data's; `trianglepartmap` gives each a partition index (body part on a
    BSDismemberSkinInstance), and triangles of different indices never share a partition. `padbones`
    fills every block to `maxbonesperpartition` bones with unique sorted indices.
    """
    if not self.skin_instance:
        return None
    self._validate_skin()
    skininst = self.skin_instance
    weights = self.get_vertex_weights()
    if min(len(weight) for weight in weights) <= 0:
        _LOG.warning('bad NiSkinData: some vertices have no weights %s' % [v for v, w in enumerate(weights) if not w])
    lost = _cap_vertex_bones(weights, maxbonespervertex)
    if triangles is None:
        triangles = self.data.get_triangles()
    lost = _cap_triangle_bones(weights, triangles, maxbonesperpartition, lost)
    partmap = repeat(0) if trianglepartmap is None else trianglepartmap
    parts = _merge_partitions(_grow_partitions(weights, triangles, partmap, maxbonesperpartition),
                              maxbonesperpartition)
    skinpart = _partition_block(self._ns, skininst, skininst.data, len(parts))
    if maximize_bone_sharing:
        parts = _share_bones(parts, maxbonesperpartition)
    if isinstance(skininst, self._ns.BSDismemberSkinInstance):
        _set_dismember(skininst, parts)
    for block, part in zip(skinpart.skin_partition_blocks, parts):
        _write_block(block, part, weights, (maxbonesperpartition, maxbonespervertex), padbones)
    return lost


#: {struct name: {method name: function}} installed by ``nifcore``.
HELPERS = {'NiTriBasedGeom': {'update_skin_partition': update_skin_partition}}
