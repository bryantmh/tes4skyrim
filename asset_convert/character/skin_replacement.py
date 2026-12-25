"""Skin replacement for converted Oblivion → Skyrim armor/clothing NIFs.

Fills exposed body gaps in armor meshes by splicing clipped Skyrim body geometry.
Also generates _1 weight variants for body-weight interpolation."""

from functools import lru_cache, partial

import numpy as np
from scipy.spatial import cKDTree

from asset_convert import paths
from asset_convert.character.body_cutouts import armor_cloud, covered, find_openings, ringed_patches, opening_fills
from asset_convert.character.neck_fill import cloth, neck_band
from asset_convert.character.body_slots import HEAD_NECKS, is_skin_shape, set_vectors, slot_shapes, write_weights
from asset_convert.character.mesh_cut import cut
from asset_convert.character.morrowind_coverage import NECK_PART
from asset_convert.character.morrowind_fill import seat, skin_field
from asset_convert.character.skin_retarget import load_skeleton, regen_skin_partition, write_node_transform
from asset_convert.character.skyrim_overrides import SBP_30_HEAD
from asset_convert.character.wrap_mesh import (closest_point_on_triangles, geom_triangles, geom_world,
                                                   iter_skinned_geoms)
from asset_convert.nif.nifcore import NifFormat


# Texture path prefixes that identify embedded body-skin geometry in Oblivion
# armor/clothing NIFs.  These nodes render the character body through gaps in the
# armor; Skyrim renders the body separately so they must be removed.
_SKIN_TEX_PREFIX = 'textures\\characters\\'

# Hair lives under textures\characters\hair\ but is NOT body skin: it is a head
# part with its own HDPT, and stripping it deletes the whole mesh (the converted
# NIF ships with the head bone node and no geometry at all).  The body-skin test
# keys off the textures\characters\ prefix, which hair shares, so the hair
# subfolder has to be excluded explicitly.
_HAIR_TEX_MARKER = '\\hair\\'

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

NIF_FLAGS = 14  # Standard Skyrim NiAVObject flags

#: Body NIFs already warned about as missing.
_MISSING_BODIES: set = set()

# Keywords in the Oblivion skin texture path → (male_nif, female_nif) basename
# Order matters: 'upperbody'/'leg' → body NIF, 'hand' → hands NIF, 'foot' → feet NIF
_SKIN_TEX_TO_BODY_NIF = [
    ('upperbody', 'malebody_0.nif',  'femalebody_0.nif'),
    ('leg',       'malebody_0.nif',  'femalebody_0.nif'),
    ('hand',      'malehands_0.nif', 'femalehands_0.nif'),
    ('foot',      'malefeet_0.nif',  'femalefeet_0.nif'),
    ('underwear', 'malebody_0.nif',  'femalebody_0.nif'),
]

#: (male NIF, female NIF, the body partitions it holds) for the Skyrim body, hands and feet.
_BODY_NIF_PARTITIONS = (
    ('malebody_0.nif', 'femalebody_0.nif', frozenset({32, 34, 38, 49, 60})),
    ('malehands_0.nif', 'femalehands_0.nif', frozenset({33, 59})),
    ('malefeet_0.nif', 'femalefeet_0.nif', frozenset({37})),
)

_HANDS_FEET_NIFS = frozenset({
    'malehands_0.nif', 'femalehands_0.nif',
    'malefeet_0.nif', 'femalefeet_0.nif',
})

#: Skyrim's feet files.
_FEET_NIFS = frozenset(_BODY_NIF_PARTITIONS[2][:2])

#: Bone -> the bones Skyrim's body splits its limb with.
_BONE_EXPANSIONS = {
    'NPC R UpperArm [RUar]':       ('NPC R Clavicle [RClv]', 'NPC R UpperarmTwist2 [RUt2]'),
    'NPC L UpperArm [LUar]':       ('NPC L Clavicle [LClv]', 'NPC L UpperarmTwist2 [LUt2]'),
    'NPC R UpperarmTwist1 [RUt1]': ('NPC R UpperarmTwist2 [RUt2]',),
    'NPC L UpperarmTwist1 [LUt1]': ('NPC L UpperarmTwist2 [LUt2]',),
    'NPC R Forearm [RLar]':        ('NPC R ForearmTwist2 [RLt2]',),
    'NPC L Forearm [LLar]':        ('NPC L ForearmTwist2 [LLt2]',),
    'NPC R ForearmTwist1 [RLt1]':  ('NPC R ForearmTwist2 [RLt2]',),
    'NPC L ForearmTwist1 [LLt1]':  ('NPC L ForearmTwist2 [LLt2]',),
    'NPC R Foot [Rft ]':           ('NPC R Toe0 [RToe]',),
    'NPC L Foot [Lft ]':           ('NPC L Toe0 [LToe]',),
    'NPC R Calf [RClf]':           ('NPC R CalfTwist [RClt]',),
    'NPC L Calf [LClf]':           ('NPC L CalfTwist [LClt]',),
}

# Bones NOTHING but a torso is weighted to.  Deliberately excludes upperarm and
# forearm (gauntlets and bracers reach them) and calf and thigh (boots do), so
# this only ever fires on geometry that genuinely spans the chest.
_TORSO_ONLY_BONES = ('spine', 'clavicle', 'neck')


def is_torso_skin(skin) -> bool:
    """True if this skin instance is weighted to the chest."""
    for bi in range(getattr(skin, 'num_bones', 0)):
        bone = skin.bones[bi]
        if bone is None:
            continue
        name = bytes(bone.name).rstrip(b'\x00').decode(
            'latin-1', errors='replace').lower()
        if any(k in name for k in _TORSO_ONLY_BONES):
            return True
    return False


def _forward_skin_verts(block) -> list | None:
    """Return world-space vertex positions of a body-skin block.

    v_world ≈ v_local + block.translation  (flat/armored bone, transform ≈ identity).
    Returns a list of (x, y, z) tuples, or None if no geometry.
    """
    if block.data is None:
        return None
    nv = block.data.num_vertices
    if nv == 0:
        return None
    tx = block.translation.x
    ty = block.translation.y
    tz = block.translation.z
    return [(block.data.vertices[i].x + tx,
             block.data.vertices[i].y + ty,
             block.data.vertices[i].z + tz)
            for i in range(nv)]



def _diffuse(block) -> str:
    """The lowercase diffuse path of a converted shape's BSLightingShaderProperty, or ''."""
    for prop in block.bs_properties:
        textures = getattr(prop, 'texture_set', None)
        if textures is not None:
            return bytes(textures.textures[0]).decode('latin-1', errors='replace').lower().replace('/', chr(92))
    return ''


def _weighted_to(skin, part: bytes) -> bool:
    """True if any vertex of this skin is weighted to a bone with `part` in its name."""
    return any(bone is not None and part in bytes(bone.name) and weights.num_vertices
               for bone, weights in zip(skin.bones, skin.data.bone_list))


def body_nifs(texture: str, skin, hides_body: bool) -> set:
    """The Skyrim body files a source skin shape is replaced from: the one its texture names, the body itself when
    the piece hides the body or the shape has torso bones, the feet when the body's skin has toes, and the hands when
    the feet's skin has fingers.

    See: docs/commentary/asset_convert_armor.md#body-splice-files
    """
    female = 'female' in texture
    named = next((nifs[female] for keyword, *nifs in _SKIN_TEX_TO_BODY_NIF if keyword in texture), None)
    if named is None:
        return set()
    body, hands, feet = (nifs[female] for nifs in _BODY_NIF_PARTITIONS)
    files = {named}
    if named in _HANDS_FEET_NIFS and (hides_body or is_torso_skin(skin)):
        files.add(body)
    if named == body and _weighted_to(skin, b'Toe0'):
        files.add(feet)
    if named == feet and _weighted_to(skin, b'Finger'):
        files.add(hands)
    return files


def _with_neighbors(bones: set) -> set:
    """`bones` plus the twist, clavicle and toe bones Skyrim's body splits their limbs with."""
    return bones.union(*(_BONE_EXPANSIONS.get(bone, ()) for bone in bones))


def collect_skin_info(data, src_path: str = '', hides_body: bool = False) -> dict:
    """The source body skin of a retargeted piece, by the Skyrim body file that replaces it.

    Runs after the bone rename, on Skyrim names and places. `hides_body`: the piece claims the torso or legs.
    Each file maps to {'bones', 'sections' (bones per shape), 'section_tris' (corners per shape), 'shod' (feet to draw
    onto the source's, which the body's texture covered)}.
    """
    result: dict = {}
    for block in (b for root in data.roots if root is not None for b in root.tree() if is_body_skin_geometry(b)):
        skin = block.skin_instance
        bones = {bytes(b.name).rstrip(b'\x00').decode('latin-1', errors='replace')
                 for b in skin.bones if b is not None}
        if not bones:
            continue
        verts = _forward_skin_verts(block)
        for nif_name in body_nifs(_diffuse(block), skin, hides_body):
            entry = result.setdefault(nif_name, {'bones': set(), 'sections': [], 'section_tris': []})
            entry['bones'] |= _with_neighbors(bones)
            entry['shod'] = 'foot' not in _diffuse(block) and nif_name in _FEET_NIFS
            entry['sections'].append(set(bones))
            if verts:
                entry['section_tris'].append(np.array(verts)[geom_triangles(block)])
    return result


def load_body_geom(nif_basename: str) -> tuple:
    """A vanilla Skyrim body NIF's skin shapes (body_slots.SlotShape) in the shared slot layout.

    Empty, with one warning, when no SSE install supplies the mesh.
    See: docs/commentary/asset_convert_armor.md#body-slot-layout
    """
    shapes = slot_shapes(nif_basename)
    if not shapes and nif_basename not in _MISSING_BODIES:
        _MISSING_BODIES.add(nif_basename)
        print('[skin_replacement] WARNING: body mesh %s not found (no SSE install for BSA '
              'extraction) -- body-skin splice DISABLED, armor will have skin holes'
              % nif_basename)
    return shapes


def partition_skin_info(fill, female: bool, race=None) -> dict:
    """Splice input for a Morrowind piece's SkinFill, or {} without one.

    Shaped like `collect_skin_info`'s result, with no proximity cloud: the
    hidden partitions to draw from and the field the fill is cut along, which
    leaves only skin the actor's own uncovered body parts would show. The
    head's skin is vanilla's neck for a head-hiding item, of `race`, kept
    whole when the Neck shows: it is all neck, and the field ends at the body.
    See: docs/commentary/asset_convert_armor.md#morrowind-skin-fill
    """
    if not fill:
        return {}
    field = partial(skin_field, fill, female=female)
    sources = [(female_nif if female else male_nif, held, field)
               for male_nif, female_nif, held in _BODY_NIF_PARTITIONS]
    if NECK_PART in fill.shown():
        sources.append((HEAD_NECKS[(female, race)] + '_0.nif', frozenset({SBP_30_HEAD}), None))
    return {nif_name: {'bones': set(), 'sections': [], 'section_tris': [],
                       'partitions': held & fill.partitions, 'field': cut_field}
            for nif_name, held, cut_field in sources if held & fill.partitions}


#: Source triangles compared per chunk in the proximity clip, bounding its memory.
_SURFACE_CHUNK = 256

#: Height over which a foot drawn onto the source's eases back to Skyrim's below the leg seam.
_ANKLE = 4.0

#: How far off the source skin a patch ringed by kept skin may lie. See: docs/commentary/asset_convert_armor.md#ringed-skin
_RINGED_REACH = 10.0


def _proximity_mask(points, section_tris, threshold: float) -> np.ndarray:
    """Per point: within `threshold` of the sections' surface ((n, 3, 3) corners each); all True without one.

    See: docs/commentary/asset_convert_armor.md#body-splice-surface
    """
    if not section_tris:
        return np.ones(len(points), dtype=bool)
    surface = np.concatenate(section_tris)
    near = np.zeros(len(points), dtype=bool)
    for start in range(0, len(surface), _SURFACE_CHUNK):
        left = np.flatnonzero(~near)
        chunk, pts = surface[start:start + _SURFACE_CHUNK], points[left, None, :]
        closest = closest_point_on_triangles(pts, chunk[None, :, 0], chunk[None, :, 1], chunk[None, :, 2])
        near[left] = (((closest - pts) ** 2).sum(axis=2) < threshold ** 2).any(axis=1)
    return near


def _shod(clip_result, surface: np.ndarray, shift: np.ndarray):
    """A clipped foot drawn onto the source's own foot skin (`surface`, (n,3,3) corners), so it fits the shoe.

    Its top `_ANKLE` units ease back to Skyrim's foot, which meets the leg there. `shift` places the clip's vertices.
    See: docs/commentary/asset_convert_armor.md#body-splice-files
    """
    points = np.array(clip_result[0]) + shift
    closest = np.empty_like(points)
    for i, point in enumerate(points):
        near = closest_point_on_triangles(point[None], surface[:, 0], surface[:, 1], surface[:, 2])
        closest[i] = near[((near - point) ** 2).sum(axis=1).argmin()]
    share = ((points[:, 2].max() - points[:, 2]) / _ANKLE).clip(0, 1)[:, None]
    fitted = points + (closest - points) * share - shift
    return ([tuple(v) for v in fitted.tolist()], *clip_result[1:])


def clip_body_geom(ss, section_tris: list = None, proximity_threshold: float = 6.0,
                   partitions=None, field=None, ringed=None, band=None):
    """Clip a skin shape (a body_slots.SlotShape) to the region matching removed body skin.

    `section_tris` (post-retarget triangle corners) keeps triangles all within
    `proximity_threshold` of them, by `ringed` (keep mask -> patch mask) patches they ring, and the mask `band`;
    `partitions` keeps only triangles in those body parts;
    `field(points)` then cuts the rest at its zero line, keeping the negative.
    Returns (verts, normals, uvs, tris, kept_weights, bi_to_name) or None.
    See: docs/commentary/asset_convert_armor.md#exact-skin-cut
    """
    t = ss.shape.translation
    points = ss.arrays['verts'] + np.array([t.x, t.y, t.z])
    keep = _proximity_mask(points, section_tris, proximity_threshold)[ss.tris].all(axis=1)
    if section_tris and ringed is not None and keep.any():
        keep |= ringed(keep) & _proximity_mask(points, section_tris, _RINGED_REACH)[ss.tris].all(axis=1)
    if band is not None:
        keep = keep | band if section_tris else band
    if partitions:
        keep &= np.isin(ss.parts, list(partitions))
    arrays, tris = ss.arrays, ss.tris[keep]
    if field is not None and len(tris):
        c = cut(tris, field(points))
        arrays, tris = {k: c.lerp(v) for k, v in arrays.items()}, c.tris[c.side]
    return _compact(arrays, tris, ss.bones)


def _compact(arrays: dict, tris, bones: list):
    """The clip result over the vertices `tris` use, reindexed in source order; None when empty."""
    if len(tris) == 0:
        return None
    used, local = np.unique(tris, return_inverse=True)
    weights = [{int(b): float(row[b]) for b in np.flatnonzero(row > 0.0)}
               for row in arrays['weights'][used]]
    normals = arrays['normals'][used].tolist() if 'normals' in arrays else []
    return ([tuple(v) for v in arrays['verts'][used].tolist()], [tuple(n) for n in normals],
            [tuple(uv) for uv in arrays['uvs'][used].tolist()],
            [tuple(tri) for tri in local.reshape(-1, 3).tolist()], weights,
            dict(enumerate(bones)))


def _joined(first, second):
    """Two clip results of one source shape as one."""
    shift = len(first[0])
    tris = [tuple(corner + shift for corner in tri) for tri in second[3]]
    return (first[0] + second[0], first[1] + second[1], first[2] + second[2], first[3] + tris,
            first[4] + second[4], first[5])


# Occlusion trim of the spliced fill (2026-08-23).  The removed OB skin often
# includes the whole body section hidden inside the armor (Oblivion bakes the
# full upperbody into a cuirass), so the proximity clip keeps skyrim skin that
# is never visible -- measured on the iron cuirass, 71.9% of the fill's verts
# have armor directly outside them.  That hidden skin exists only to poke
# through the armor when animation moves the two meshes differently.
#
# Coverage is measured along the FILL VERTEX'S OWN NORMAL (armor centroid
# within FILL_COVER_ALONG outward, lateral offset under FILL_COVER_PERP) --
# a signed distance against the nearest armor triangle is useless here, the
# armor's plates and straps flip its sign vertex to vertex.  The covered set
# is then ERODED by one ring and only triangles fully inside it are dropped,
# so the kept fill always ends two triangle-rings UNDER the armor edge --
# never at it (no visible seam, no hole).  Iron cuirass: 49.7% of fill tris
# dropped, 120/221 verts kept.
# 2026-08-24 (in-game): the first cut was too aggressive — armor with view
# gaps (the female iron pauldron over the upper arm, open shirts) reads as
# "covering" to a ray test, and visible skin was cut away.  Better to cut
# not enough than too much: only skin buried DEEP under CLOSE armor goes,
# and the kept region is eroded by two rings, not one.
FILL_COVER_ALONG = (2.0, 3.5)   # armor this far outward along the vert normal
FILL_COVER_PERP = 1.0           # ...within this lateral distance of the ray
_FILL_COVER_EROSIONS = 2        # rings of covered verts spared at the border
_FILL_COVER_K = 24              # armor triangles examined per fill vert


def _armor_surface(armor_root):
    """KD-tree of the NIF's armor triangle centroids, or None.  Called AFTER
    strip_body_skin_geometry, so every trishape under the root is armor."""
    parts = []
    for block in armor_root.tree():
        if not isinstance(block, (NifFormat.NiTriShape, NifFormat.NiTriStrips)):
            continue
        if block.data is None or block.data.num_vertices == 0:
            continue
        try:
            tris = np.array([tuple(t) for t in block.data.get_triangles()],
                            dtype=np.int64)
        except Exception:
            continue
        if tris.size == 0:
            continue
        v = np.array([[p.x, p.y, p.z] for p in block.data.vertices])
        parts.append(v[tris].mean(axis=1))
    if not parts:
        return None
    cent = np.vstack(parts)
    return cKDTree(cent), cent


def drop_armor_covered_tris(clip_result, armor_surf, translation):
    """Drop fill triangles fully hidden under the armor surface.

    clip_result verts are body-local; `translation` is the body geom's
    translation (the same offset build_clipped_geom bakes in), which puts
    them in the armor's skeleton space for the occlusion test.
    """
    if armor_surf is None:
        return clip_result
    verts, normals, uvs, tris, kept_weights, bi_to_name = clip_result
    if not tris:
        return clip_result
    tree, cent = armor_surf
    v = np.asarray(verts, dtype=np.float64) + np.asarray(translation)
    t = np.asarray(tris, dtype=np.int64)

    # fill vertex normals from its own triangles (robust: the clip may have
    # been built from a source without normals)
    fn = np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]])
    n = np.zeros_like(v)
    for i in range(3):
        np.add.at(n, t[:, i], fn)
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)

    k = min(_FILL_COVER_K, len(cent))
    _, ti = tree.query(v, k=k)
    if k == 1:
        ti = ti[:, None]
    rel = cent[ti] - v[:, None, :]
    along = np.einsum('pki,pi->pk', rel, n)
    perp = np.linalg.norm(rel - along[..., None] * n[:, None, :], axis=2)
    covered = ((along > FILL_COVER_ALONG[0]) & (along < FILL_COVER_ALONG[1])
               & (perp < FILL_COVER_PERP)).any(axis=1)

    # erode: covered verts within _FILL_COVER_EROSIONS rings of an exposed
    # one stay, so the kept fill always ends well under the armor edge
    eroded = covered.copy()
    edges = np.vstack([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]])
    for _ in range(_FILL_COVER_EROSIONS):
        nbr_unc = np.zeros(len(v), bool)
        unc_a = ~eroded[edges[:, 0]]
        unc_b = ~eroded[edges[:, 1]]
        np.logical_or.at(nbr_unc, edges[:, 1], unc_a)
        np.logical_or.at(nbr_unc, edges[:, 0], unc_b)
        eroded = eroded & ~nbr_unc

    drop = eroded[t].all(axis=1)
    if not drop.any() or drop.all():
        # nothing hidden -- or everything (a fully-enclosed fill some armor
        # legitimately keeps as backing); leave the fill alone either way
        return clip_result
    keep_tris = t[~drop]
    used = sorted(set(int(i) for i in keep_tris.ravel()))
    remap = {old: new for new, old in enumerate(used)}
    return ([verts[i] for i in used],
            [normals[i] for i in used] if normals else [],
            [uvs[i] for i in used] if uvs else [],
            [(remap[a], remap[b], remap[c]) for a, b, c in keep_tris],
            [kept_weights[i] for i in used],
            bi_to_name)


def _source_colors(source, verts) -> np.ndarray:
    """The RGBA vertex colors shape data `source` has at the nearest vertex to each of `verts`.

    See: docs/commentary/asset_convert_armor.md#spliced-skin-colors
    """
    places = np.array([(v.x, v.y, v.z) for v in source.vertices])
    colors = np.array([(c.r, c.g, c.b, c.a) for c in source.vertex_colors])
    return colors[cKDTree(places).query(verts)[1]]


def _clipped_data(source, clip_result, shift: np.ndarray):
    """A NiTriShapeData of a clip result moved by `shift`, its vertex colors taken from the shape data `source`."""
    verts, normals, uvs, tris = (np.array(rows, dtype=np.float64) for rows in clip_result[:4])
    data = NifFormat.NiTriShapeData()
    data.consistency_flags = 0x4000
    data.num_vertices, data.has_vertices = len(verts), True
    set_vectors(data.vertices, verts + shift, 'xyz')
    if len(normals):
        data.has_normals = True
        set_vectors(data.normals, normals, 'xyz')
    if len(uvs):
        data.num_uv_sets = 1
        data.uv_sets.update_size()
        set_vectors(data.uv_sets[0], uvs, 'uv', resize=False)
    if source.has_vertex_colors:
        data.has_vertex_colors = True
        set_vectors(data.vertex_colors, _source_colors(source, verts), 'rgba')
    data.set_triangles(tris.astype(int).tolist())
    return data


def _bone_node(name: str, armor_root, bone_map: dict, sk_skel: dict | None):
    """The armor's node for a bone, added under its root at the bone's Skyrim place when it has none."""
    if name not in bone_map:
        node = NifFormat.NiNode()
        node.name = name.encode('latin-1')
        node.flags = NIF_FLAGS
        if sk_skel is not None and name in sk_skel:
            write_node_transform(node, sk_skel[name])
        armor_root.add_child(node)
        bone_map[name] = node
    return bone_map[name]


def _clipped_skin(clip_result, armor_root, bone_map: dict, sk_skel: dict | None):
    """A dismember skin holding a clip result's weights, its binds and partitions still to be made."""
    *_, kept_weights, bone_names = clip_result
    used = sorted({bone for row in kept_weights for bone in row})
    skin = NifFormat.BSDismemberSkinInstance()
    skin.skeleton_root, skin.data = armor_root, NifFormat.NiSkinData()
    skin.num_bones = skin.data.num_bones = len(used)
    skin.bones.update_size()
    skin.data.bone_list.update_size()
    for i, bone in enumerate(used):
        skin.bones[i] = _bone_node(bone_names.get(bone, f'Bone{bone}'), armor_root, bone_map, sk_skel)
    write_weights(skin.data, np.array([[row.get(bone, 0.0) for bone in used] for row in kept_weights]))
    return skin


def build_clipped_geom(src_geom, clip_result, armor_root, bone_map: dict, geom_name: bytes, sk_skel: dict | None = None):
    """A new NiTriShape of clipped body geometry, in the armor's skeleton space.

    The body file's shape translation is baked into the vertices, so the shape sits at the origin as
    armor shapes do. Its binds and partitions are `_attach_fill`'s to make. `sk_skel` places the bones
    the armor file lacks.
    """
    shift = src_geom.translation
    geom = NifFormat.NiTriShape()
    geom.name, geom.flags = geom_name, NIF_FLAGS
    geom.data = _clipped_data(src_geom.data, clip_result, np.array([shift.x, shift.y, shift.z]))
    geom.skin_instance = _clipped_skin(clip_result, armor_root, bone_map, sk_skel)
    for i, prop in enumerate(src_geom.bs_properties):
        geom.bs_properties[i] = prop
    return geom


def apply_armor_offset(data, cfg, only_block_ids: set | None = None,
                       exclude_block_ids: set | None = None) -> None:
    """Shift, scale, and optionally tilt all skinned armor geometry vertices.

    cfg : ArmorOffsetConfig (from skyrim_overrides)
        dx/dy/dz   – translation applied last.
        sx/sy/sz   – independent per-axis scale around world origin.
        rotate     – front-to-back tilt in radians in the YZ plane around
                     the mesh centroid.
    only_block_ids / exclude_block_ids : set of id(block) values
        Restrict the offset to (or exempt from it) specific geometry blocks —
        used to give PRN-attached rigid pieces their own offset config
        (ARMOR_PIECE_OFFSETS_PRN) separate from FK-retargeted skinned pieces.

    Body skin geometry blocks are always skipped.  Recomputes NiSkinData
    bind matrices after moving vertices.
    """
    dx = getattr(cfg, 'dx', 0.0)
    dy = getattr(cfg, 'dy', 0.0)
    dz = getattr(cfg, 'dz', 0.0)
    sx = getattr(cfg, 'sx', 1.0)
    sy = getattr(cfg, 'sy', 1.0)
    sz = getattr(cfg, 'sz', 1.0)
    rotate = getattr(cfg, 'rotate', 0.0)

    has_work = (abs(dx) > 1e-6 or abs(dy) > 1e-6 or abs(dz) > 1e-6
                or abs(sx - 1.0) > 1e-6 or abs(sy - 1.0) > 1e-6 or abs(sz - 1.0) > 1e-6
                or abs(rotate) > 1e-6)
    if not has_work:
        return

    from asset_convert.character.skin_retarget import manual_update_bind_position, m44_to_np as _sr_m44

    # ---------------------------------------------------------------------- #
    # Helper: iterate armor (non-body-skin) skinned geometry blocks.
    # Body skin is always excluded so offsets don't move the fill skin.
    # ---------------------------------------------------------------------- #
    def _armor_blocks():
        for root in data.roots:
            if root is None:
                continue
            skel_root = None
            # Find skeleton root from any skin instance
            for block in root.tree():
                skin = getattr(block, 'skin_instance', None)
                if skin is not None and skin.skeleton_root is not None:
                    skel_root = skin.skeleton_root
                    break
            if skel_root is None:
                skel_root = root

            for block in root.tree():
                if not isinstance(block, (NifFormat.NiTriShape, NifFormat.NiTriStrips)):
                    continue
                if only_block_ids is not None and id(block) not in only_block_ids:
                    continue
                if exclude_block_ids is not None and id(block) in exclude_block_ids:
                    continue
                if is_body_skin_geometry(block):
                    continue  # never shift body fill skin
                skin = getattr(block, 'skin_instance', None)
                if skin is None:
                    continue
                geom_data = block.data
                if geom_data is None or geom_data.num_vertices == 0:
                    continue

                # Get geometry world transform to convert between local and world space
                try:
                    G = _sr_m44(block.get_transform(skel_root))
                except (ValueError, RuntimeError):
                    G = np.eye(4, dtype=np.float64)
                yield block, skin, G, skel_root

    # ---------------------------------------------------------------------- #
    # Pass 1: collect world-space vertices to compute centroids for  #
    # rotate pivot.  Runs only when rotate is non-zero.              #
    # ---------------------------------------------------------------------- #
    x_cen = 0.0
    y_mid = 0.0
    z_mid = 0.0
    if abs(rotate) > 1e-6:
        vw_parts: list = []
        for block, _sk, G, _sr in _armor_blocks():
            n = block.data.num_vertices
            v = np.array([[block.data.vertices[i].x,
                           block.data.vertices[i].y,
                           block.data.vertices[i].z] for i in range(n)],
                         dtype=np.float64)
            if not np.allclose(G, np.eye(4), atol=1e-6):
                v = v @ G[:3, :3] + G[3, :3]
            vw_parts.append(v)

        if vw_parts:
            all_vw = np.vstack(vw_parts)
            x_cen = float(all_vw[:, 0].mean())
            y_mid = float(all_vw[:, 1].mean())
            z_mid = float(all_vw[:, 2].mean())

    # ---------------------------------------------------------------------- #
    # Pass 2: apply transforms and recompute bind matrices.                  #
    # ---------------------------------------------------------------------- #
    cos_r = np.cos(rotate)
    sin_r = np.sin(rotate)
    do_rotate = abs(rotate) > 1e-6
    translate = np.array([dx, dy, dz], dtype=np.float64)

    for block, skin, G, skel_root in _armor_blocks():
        G_rot = G[:3, :3]
        G_trans = G[3, :3]
        G_is_identity = np.allclose(G, np.eye(4), atol=1e-6)

        n = block.data.num_vertices
        verts = np.array([[block.data.vertices[i].x,
                           block.data.vertices[i].y,
                           block.data.vertices[i].z] for i in range(n)],
                         dtype=np.float64)

        if G_is_identity:
            vw = verts.copy()
        else:
            vw = verts @ G_rot + G_trans

        # 1. Per-axis scale around world origin (0, 0, 0).
        vw[:, 0] *= sx
        vw[:, 1] *= sy
        vw[:, 2] *= sz


        # 3. Front-to-back tilt: proper 2D rotation in the YZ plane around
        #    the mesh centroid (y_mid, z_mid).  Both Y and Z are modified,
        #    preserving mesh shape (no shear distortion).
        #      new_Y = y_mid + (Y-y_mid)*cos(r) - (Z-z_mid)*sin(r)
        #      new_Z = z_mid + (Y-y_mid)*sin(r) + (Z-z_mid)*cos(r)
        if do_rotate:
            y_off = vw[:, 1] - y_mid
            z_off = vw[:, 2] - z_mid
            vw[:, 1] = y_mid + y_off * cos_r - z_off * sin_r
            vw[:, 2] = z_mid + y_off * sin_r + z_off * cos_r

        # 4. Final translation.
        vw += translate

        # Convert back to local space.
        if G_is_identity:
            verts_new = vw
        else:
            verts_new = (vw - G_trans) @ np.linalg.inv(G_rot)

        geom_data = block.data
        for i in range(n):
            geom_data.vertices[i].x = float(verts_new[i, 0])
            geom_data.vertices[i].y = float(verts_new[i, 1])
            geom_data.vertices[i].z = float(verts_new[i, 2])

        # Recompute bind matrices so M@B@W = I with new vertex positions.
        manual_update_bind_position(block, skin, skel_root)


def _recompute_body_binds(geom, armor_root):
    """Recompute NiSkinData transforms for spliced body geometry.

    Mirrors manual_update_bind_position from skin_retarget: uses PyFFI's
    get_transform(skel_root) to traverse the actual node hierarchy so that
    bones at any depth (not just flat children of armor_root) are handled
    correctly.

    S = inv(G)  where G = geom.get_transform(armor_root)
    B_i = G @ inv(W_i)  where W_i = bone.get_transform(armor_root)
    Guarantees S @ B_i @ W_i = I at rest pose.
    """
    skin = getattr(geom, 'skin_instance', None)
    if skin is None:
        return
    skin_data = skin.data
    if skin_data is None:
        return

    from asset_convert.character.skin_retarget import m44_to_np as _sr_m44, write_skin_transform

    try:
        G = _sr_m44(geom.get_transform(armor_root))
    except (ValueError, RuntimeError):
        G = np.eye(4, dtype=np.float64)

    G_inv = np.linalg.inv(G)
    write_skin_transform(skin_data.skin_transform, G_inv)

    for i in range(skin_data.num_bones):
        if i >= skin.num_bones:
            break
        bone = skin.bones[i]
        if bone is None:
            continue
        try:
            W = _sr_m44(bone.get_transform(armor_root))
        except (ValueError, RuntimeError):
            continue
        B = G @ np.linalg.inv(W)
        write_skin_transform(skin_data.bone_list[i].skin_transform, B)


def _armor_bone_map(data) -> tuple:
    """(last non-None root, {node name: NiNode}) of the armor NIF."""
    bone_map: dict = {}
    armor_root = None
    for root in data.roots:
        if root is None:
            continue
        armor_root = root
        for block in root.tree():
            if isinstance(block, NifFormat.NiNode):
                raw = bytes(block.name).rstrip(b'\x00').decode('latin-1', errors='replace')
                bone_map[raw] = block
    return armor_root, bone_map


def _skyrim_skeletons() -> tuple:
    """(male, female) Skyrim bone maps; empty dicts when unavailable."""
    try:
        return (load_skeleton(paths.GENERATED / 'skeleton_bones_skyrim_male.json'),
                load_skeleton(paths.GENERATED / 'skeleton_bones_skyrim_female.json'))
    except Exception:
        return {}, {}


def _spliceable(src_geom) -> bool:
    """A dismember-skinned skin shape (`is_skin_shape`) with data."""
    skin = getattr(src_geom, 'skin_instance', None)
    if not isinstance(skin, NifFormat.BSDismemberSkinInstance) or src_geom.data is None:
        return False
    return is_skin_shape(src_geom)


def _attach_fill(new_geom, armor_root, fill_body_part: int) -> None:
    """Parent a fill shape, rebind it to the armor's bones, and slot its partitions."""
    old_n = armor_root.num_children
    armor_root.num_children = old_n + 1
    armor_root.children.update_size()
    armor_root.children[old_n] = new_geom
    _recompute_body_binds(new_geom, armor_root)
    try:
        geom_name_str = bytes(new_geom.name).rstrip(b'\x00').decode('latin-1', errors='replace')
        regen_skin_partition(new_geom, new_geom.skin_instance, geom_name_str)
    except Exception:
        pass
    fill_skin = new_geom.skin_instance
    if isinstance(fill_skin, NifFormat.BSDismemberSkinInstance):
        for pi in range(fill_skin.num_partitions):
            fill_skin.partitions[pi].body_part = fill_body_part


@lru_cache(maxsize=None)
def _skins(nif_name: str) -> tuple:
    """(skin shape, its Openings, the file's underwear shapes) for each skin shape of a Skyrim body file."""
    shapes = load_body_geom(nif_name)
    underwear = tuple(s for s in shapes if not _spliceable(s.shape))
    return tuple((s, find_openings(s, underwear), underwear) for s in shapes if _spliceable(s.shape))


def _splice_nif(nif_name: str, info: dict, armor, sk_skel, fill_body_part) -> list:
    """Splice one Skyrim body NIF's clipped, trimmed shapes, and the underwear over any opening left bare.

    `armor` is (root, bone map, occlusion surface, armor cloud, its triangles, claimed body parts). Returns the shapes added.
    """
    armor_root, bone_map, armor_surf, cloud, corners, claimed = armor
    section_tris = info.get('section_tris', []) or None
    spliced = []
    for ss, openings, underwear in _skins(nif_name):
        bare = ~covered(ss, cloud) if section_tris else None
        band = neck_band(ss, openings, corners) if info.get('neck') else None
        if info.get('neck') and band is None and not section_tris:
            continue
        clip_result = clip_body_geom(ss, section_tris=section_tris, proximity_threshold=3.8,
                                     partitions=info.get('partitions'), field=info.get('field'),
                                     ringed=lambda keep: ringed_patches(openings, keep) & bare[ss.tris].any(axis=1),
                                     band=band)
        if clip_result is None:
            continue
        t = ss.shape.translation
        if info.get('shod') and section_tris:
            clip_result = _shod(clip_result, np.concatenate(section_tris), np.array([t.x, t.y, t.z]))
        clip_result = drop_armor_covered_tris(clip_result, armor_surf, (t.x, t.y, t.z))
        parts = []
        if section_tris:
            kept = np.array(clip_result[0]) + np.array([t.x, t.y, t.z])
            for piece, tris in opening_fills(ss, openings, kept, underwear, cloud, claimed):
                clipped = _compact(piece.arrays, tris, piece.bones)
                if piece.shape is ss.shape:
                    clip_result = _joined(clip_result, clipped)
                else:
                    parts.append((piece, clipped))
        for source, clipped in [(ss, clip_result), *parts]:
            new_geom = build_clipped_geom(source.shape, clipped, armor_root, bone_map,
                                          bytes(source.shape.name) or b'BodyFill', sk_skel=sk_skel)
            if new_geom is not None:
                _attach_fill(new_geom, armor_root, fill_body_part)
                spliced.append(new_geom)
    return spliced


def splice_body_geometry(data, skin_info: dict, fill_body_part: int = 32,
                         fill=None, female: bool = False, race=None, claimed=None) -> int:
    """Attach clipped Skyrim body geometry to a retargeted armor NIF; the count.

    skin_info: `collect_skin_info`'s result; without one, `fill` is a Morrowind
    piece's SkinFill. fill_body_part: every fill partition's body part, a slot
    the item's ARMA claims, or the engine culls it. claimed: the parts whose
    underwear may be added (None: any). Sunk armor is seated.
    See: docs/commentary/asset_convert_armor.md#body-splice-fill-partition
    See: docs/commentary/asset_convert_armor.md#morrowind-skin-fill
    See: docs/commentary/asset_convert_armor.md#sunk-armor
    """
    morrowind_fill = not skin_info and fill
    skin_info = skin_info or partition_skin_info(fill, female, race)
    if not skin_info:
        return 0
    armor_root, bone_map = _armor_bone_map(data)
    if armor_root is None or not bone_map:
        return 0
    armor_shapes = [b for b in armor_root.tree() if isinstance(b, NifFormat.NiTriShape)
                    and b.skin_instance is not None and b.skin_instance.num_bones > 1]
    cloud = armor_cloud((geom_world(b, root)[0], geom_triangles(b)) for b, root in iter_skinned_geoms(data))
    armor = (armor_root, bone_map, _armor_surface(armor_root), cloud, cloth(data), claimed)
    sk_skel_m, sk_skel_f = _skyrim_skeletons()
    spliced = []
    for nif_name, info in sorted(skin_info.items()):
        sk_skel = sk_skel_f if (female if morrowind_fill else nif_name.lower().startswith('female')) else sk_skel_m
        spliced += _splice_nif(nif_name, info, armor, sk_skel, fill_body_part)
    seat(armor_shapes, spliced)
    return len(spliced)


def is_body_skin_geometry(block) -> bool:
    """Return True if this geometry block is embedded body skin.

    Oblivion armor NIFs include the character body mesh (skinned with the
    character skeleton) to show skin through armor gaps.  These nodes use
    textures from textures\\characters\\  (UpperBodyMale.dds, LegFemale.dds,
    HandMale.dds, FootFemale.dds, etc.) rather than the armor texture directory.

    Works both before conversion (NiTexturingProperty in properties) and after
    conversion (BSLightingShaderProperty in bs_properties with tes4\\ prefix).
    """
    if not isinstance(block, (NifFormat.NiTriShape, NifFormat.NiTriStrips)):
        return False
    if getattr(block, 'skin_instance', None) is None:
        return False  # only skinned geometry can be body skin
    # Pre-conversion: NiTexturingProperty in properties
    for prop in block.properties:
        if isinstance(prop, NifFormat.NiTexturingProperty):
            if prop.has_base_texture and prop.base_texture.source:
                tex = bytes(prop.base_texture.source.file_name).decode(
                    'latin-1', errors='replace').lower().replace('/', '\\')
                if tex.startswith(_SKIN_TEX_PREFIX) and \
                        _HAIR_TEX_MARKER not in tex:
                    return True
    # Post-conversion: BSLightingShaderProperty in bs_properties (tes4\\ prefix added)
    for prop in getattr(block, 'bs_properties', []):
        if prop is None:
            continue
        if isinstance(prop, NifFormat.BSLightingShaderProperty):
            ts = getattr(prop, 'texture_set', None)
            if ts is None:
                continue
            tex = bytes(ts.textures[0]).decode('latin-1', errors='replace').lower().replace('/', '\\')
            if '\\characters\\' in tex and _HAIR_TEX_MARKER not in tex:
                return True
    return False


def strip_body_skin_geometry(data) -> int:
    """Remove embedded body-skin geometry from armor/clothing NIFs.

    Walks the NIF tree and removes any NiTriShape/NiTriStrips child nodes that
    are identified as body skin (texture from textures\\characters\\).

    Removing these nodes lets the Skyrim body mesh show through naturally.
    Skyrim's BSDismemberSkinInstance partition system controls which body-part
    slots the armor covers; any slot not present in the armor's partitions
    continues to display the body mesh underneath.

    Returns the number of geometry nodes removed.
    """
    removed = 0

    def _prune_children(node):
        nonlocal removed
        if not hasattr(node, 'children'):
            return
        keep = []
        for child in node.children:
            if child is not None and is_body_skin_geometry(child):
                removed += 1
            else:
                if child is not None and hasattr(child, 'children'):
                    _prune_children(child)
                keep.append(child)
        if len(keep) < node.num_children:
            node.num_children = len(keep)
            node.children.update_size()
            for ci, cv in enumerate(keep):
                node.children[ci] = cv

    for root in data.roots:
        if root is not None:
            _prune_children(root)

    return removed
