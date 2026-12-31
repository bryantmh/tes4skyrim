"""One NPC's prebuilt head (FaceGeom NIF and FaceTint DDS), as the Creation Kit exports it.

A FaceGeom is the NPC's head parts under `BSFaceGenNiNodeSkinned`, one shape
per part named by its HDPT EditorID, vertices already moved. The FaceTint is
the skin tone with the painted tint masks over it.

See: docs/commentary/asset_convert_facegen.md#baked-faces
"""

import io
from dataclasses import dataclass, field
from functools import lru_cache

import numpy as np
from PIL import Image
from scipy.spatial import cKDTree

from asset_convert.character.body_slots import keep_triangles, slot_shape
from asset_convert.character.facegen_shape import clear_of_skin, nearest_on, vertex_normals
from asset_convert.nif.nifcore import NifFormat
from asset_convert.nif.sse_nif import read_nif
from asset_convert.texture.image_transcode import encode_dds

#: HDPT part types.
MOUTH, HEAD, EYES, HAIR, BEARD, SCAR, BROWS = range(7)

#: The type a mouth shares with a hair's extra part.
EXTRA = MOUTH

#: Texture slots of a FaceGeom head's normal map and its own tint.
_NORMAL_SLOT, _TINT_SLOT = 1, 6

#: Name ending of a normal map in the head's own space; any other follows the surface.
_MODEL_SPACE = '_msn.dds'

#: Head vertices this near an eye are its lids, in units.
_LID = 0.45

#: BSLightingShaderProperty types: environment map, hair tint, eye reflection.
_ENVIRONMENT, _HAIR_TINT, _EYE = 1, 6, 16

#: Shapes of a Fallout hair mesh: the one shown under a hat, dropped when the bare-headed one is there.
_UNDER_HAT, _BARE = b'Hat', b'NoHat'

#: How far a beard's and a brow's surface stands off the skin.
_STAND_OFF = {BEARD: 0.08, BROWS: 0.04}

#: Flag bit of a shape the game keeps but does not draw.
_HIDDEN = 1

#: How closely the UVs of a converted shape match its source's.
_SAME_UV = 0.01

#: Alpha flags of vanilla's beards and brows: blended, not cut.
_SOFT_ALPHA = 0x10ED

#: Alpha flags of vanilla's hair: cut, not blended.
_CUT_ALPHA = 0x12EC

#: The alpha flag that blends, and the opacity (of 255) from which hair is drawn solid.
_BLENDS, _SOLID = 1, 128

#: How far beneath the solid hair its see-through ends lie, so that they never cover it.
_BENEATH = 0.03

#: Hair farther than this from the skin hangs free and has no see-through ends.
_ON_SKIN = 1.0

#: How many head vertices each vertex of a mouth moves with.
_MOUTH_SKIN = 40

#: Side of a one-color tint, in texels.
TINT_SIZE = 16


@dataclass
class Part:
    """A head part: HDPT EditorID, type, mesh bytes, race morph offsets if any, {texture slot: path} it swaps in,
    [(UVs, vertices)] where the source game itself puts its shapes, and on a hair drawn twice whether this is its
    see-through ends (True) or the solid hair over them (False)."""

    edid: str
    kind: int
    mesh: bytes
    race_offsets: np.ndarray = None
    textures: dict = field(default_factory=dict)
    stands: list = ()
    ends: bool = None


@dataclass
class Look:
    """What a bake shows: the FaceTint's path, the hair color record's RGB 0..1 (None keeps the mesh's), how much of the
    race morph each head vertex takes, and the part types the face's own texture already paints."""

    tint: str
    hair_rgb: tuple = None
    race_share: np.ndarray = 1.0
    painted: tuple = ()


def _shapes(root) -> list:
    """Every triangle shape under `root`, less a hair's under-hat twin."""
    found = [b for b in root.tree() if isinstance(b, NifFormat.NiTriBasedGeom) and b.data and b.data.num_vertices]
    twins = {s.name for s in found} >= {_UNDER_HAT, _BARE}
    return [s for s in found if not (twins and s.name == _UNDER_HAT)]


def positions(shape) -> np.ndarray:
    """(V,3) vertices of a shape."""
    return np.array([(p.x, p.y, p.z) for p in shape.data.vertices], dtype=np.float64)


def _normals(shape) -> np.ndarray:
    """(V,3) unit normals of a shape's surface."""
    return vertex_normals(positions(shape), np.array(shape.data.get_triangles(), dtype=np.int64))


def _move(shape, offsets: np.ndarray) -> None:
    """Add per-vertex offsets to a shape, then refresh its bounds and tangents."""
    for point, (x, y, z) in zip(shape.data.vertices, offsets):
        point.x += float(x)
        point.y += float(y)
        point.z += float(z)
    shape.data.update_center_radius()
    if shape.data.has_normals:
        shape.update_tangent_space()
    for prop in shape.bs_properties:
        if isinstance(prop, NifFormat.BSLightingShaderProperty) and prop.skyrim_shader_type == _EYE:
            _reflect_by_surface(prop)


def _reflect_by_surface(prop) -> None:
    """Turn the eye shader into the environment map one, whose reflection needs no per-vertex eye number.

    See: docs/commentary/asset_convert_facegen.md#eye-glare
    """
    prop.skyrim_shader_type, prop.environment_map_scale = _ENVIRONMENT, prop.eye_cubemap_scale
    prop.shader_flags_1.slsf_1_eye_environment_mapping = 0
    prop.shader_flags_1.slsf_1_environment_mapping = 1


def _placed(shape, stands: list):
    """The vertices of the entry of `stands` that is this shape, told by its UVs; None without one."""
    uvs = np.array([(t.u, t.v) for t in shape.data.uv_sets[0]])
    return next((verts for own, verts in stands if own.shape == uvs.shape and np.abs(own - uvs).max() < _SAME_UV), None)


def _follow(kind: int, verts: np.ndarray, head: np.ndarray, faces: np.ndarray, moved: np.ndarray) -> np.ndarray:
    """A part's offsets from the head's: each vertex follows the skin nearest it, an eyeball fills its lids, a mouth its lips.

    See: docs/commentary/asset_convert_facegen.md#mouth-lining
    """
    if kind == EYES:
        offsets = np.zeros_like(verts)
        for side in (verts[:, 0] < 0, verts[:, 0] >= 0):
            if side.any():
                offsets[side] = _in_lids(verts[side], head, moved)
        return offsets
    if kind == MOUTH:
        away, ids = cKDTree(head).query(verts, k=min(_MOUTH_SKIN, len(head)))
        near = 1 / (away + 0.1) ** 2
        return np.einsum('vk,vkc->vc', near / near.sum(axis=1, keepdims=True), moved[ids])
    ids, weights = nearest_on(verts, head, faces)
    return np.einsum('vk,vkc->vc', weights, moved[ids])


def _in_lids(eye: np.ndarray, head: np.ndarray, moved: np.ndarray) -> np.ndarray:
    """The offsets of an eyeball: shifted and sized, alike on every axis, as the skin around it is."""
    lids = cKDTree(eye).query(head)[0] < _LID
    if not lids.any():
        lids = cKDTree(eye).query(head)[0].argsort()[:8]
    was, now = head[lids], head[lids] + moved[lids]
    spread, spread_now = was - was.mean(axis=0), now - now.mean(axis=0)
    scale = (spread * spread_now).sum() / (spread * spread).sum()
    return scale * (eye - was.mean(axis=0)) + now.mean(axis=0) - eye


def _paint(shape, part: Part, look: Look) -> None:
    """Swap in the part's textures, point the head at its tint, and give hair, brows and beards the hair color.

    A baked hair tint is twice the color record's value.
    """
    for prop in shape.bs_properties:
        if isinstance(prop, NifFormat.NiAlphaProperty) and part.kind in _STAND_OFF:
            prop.flags = _SOFT_ALPHA
        elif isinstance(prop, NifFormat.NiAlphaProperty) and part.kind == HAIR:
            prop.flags |= _BLENDS
        if isinstance(prop, NifFormat.NiAlphaProperty) and part.ends is False:
            prop.flags, prop.threshold = _CUT_ALPHA, _SOLID
        if not isinstance(prop, NifFormat.BSLightingShaderProperty):
            continue
        slots = {**part.textures, _TINT_SLOT: look.tint} if part.kind == HEAD else part.textures
        for slot, path in slots.items() if prop.texture_set else ():
            prop.texture_set.textures[slot] = path.encode('latin-1')
        if part.kind == HEAD and not slots.get(_NORMAL_SLOT, _MODEL_SPACE).lower().endswith(_MODEL_SPACE):
            prop.shader_flags_1.slsf_1_model_space_normals = 0
            _smooth(shape)
        if look.hair_rgb and prop.skyrim_shader_type == _HAIR_TINT:
            color = prop.hair_tint_color
            color.r, color.g, color.b = (2.0 * v for v in look.hair_rgb)


def _smooth(shape) -> None:
    """Give a shape the normals and tangents of its moved surface, which a surface normal map needs."""
    normals = _normals(shape)
    shape.data.has_normals = True
    shape.data.normals.update_size()
    for normal, (x, y, z) in zip(shape.data.normals, normals.tolist()):
        normal.x, normal.y, normal.z = x, y, z
    shape.update_tangent_space()


@lru_cache(maxsize=32)
def head_textures(mesh: bytes) -> dict:
    """{texture slot: path} a head part's mesh names itself."""
    for shape in _shapes(read_nif(mesh).roots[0]):
        for prop in shape.bs_properties:
            if isinstance(prop, NifFormat.BSLightingShaderProperty) and prop.texture_set:
                return {slot: path.decode('latin-1') for slot, path in enumerate(prop.texture_set.textures) if path}
    return {}


def _bone_nodes(shapes: list) -> dict:
    """{bone name: a childless node placed as its first user's} for every bone the shapes are skinned to."""
    nodes = {}
    for shape in shapes:
        for bone in shape.skin_instance.bones if shape.skin_instance else ():
            if bone is not None and bone.name not in nodes:
                node = NifFormat.NiNode()
                node.name, node.flags = bone.name, 14
                node.set_transform(bone.get_transform())
                nodes[bone.name] = node
    return nodes


def _adopt(parent, shape, bones: dict) -> None:
    """Hang a shape under `parent`, skinned to the shared bone nodes."""
    parent.add_child(shape)
    skin = shape.skin_instance
    if skin:
        skin.skeleton_root = parent
        for i, bone in enumerate(skin.bones):
            if bone is not None:
                skin.bones[i] = bones[bone.name]


def _offsets(shape, part: Part, skin: tuple, look: Look) -> np.ndarray:
    """How far each vertex of a part's shape moves on the head `skin`: (vertices, triangles, offsets)."""
    verts, (head, faces, moved) = positions(shape), skin
    stands = _placed(shape, part.stands)
    if part.kind == HEAD:
        offsets = moved
    else:
        offsets = _follow(part.kind, verts, head, faces, moved) if stands is None else stands - verts
    if part.race_offsets is not None and len(part.race_offsets) == len(verts):
        offsets = offsets + part.race_offsets * (look.race_share if part.kind == HEAD else np.ndim(look.race_share) == 0)
    if part.kind in _STAND_OFF:
        own = np.array(shape.data.get_triangles(), dtype=np.int64)
        offsets = clear_of_skin(verts + offsets, own, head + moved, faces, _STAND_OFF[part.kind]) - verts
    return offsets - _BENEATH * _normals(shape) if part.ends else offsets


def _ends_on_skin(shape, skin: tuple) -> bool:
    """Cut a hair's see-through ends down to those that lie on the skin; False if none do.

    See: docs/commentary/asset_convert_facegen.md#hair-layers
    """
    if not any(isinstance(p, NifFormat.NiAlphaProperty) for p in shape.bs_properties):
        return False
    verts, (head, faces, moved) = positions(shape), skin
    ids, weights = nearest_on(verts, head + moved, faces)
    away = np.linalg.norm(verts - np.einsum('vk,vkc->vc', weights, (head + moved)[ids]), axis=1)
    cut = slot_shape(shape)
    return keep_triangles(cut, away[cut.tris].max(axis=1) < _ON_SKIN)


def bake_head(name: str, parts: list, moved: np.ndarray, look: Look) -> bytes:
    """The FaceGeom NIF of head `parts` (exactly one of type HEAD), its head moved by (V,3) `moved`."""
    data, kept, skin = None, [], None
    for part in sorted(parts, key=lambda p: p.kind != HEAD):
        source = read_nif(part.mesh)
        data = data or source
        for shape in _shapes(source.roots[0]):
            if part.kind == HEAD:
                skin = positions(shape), np.array(shape.data.get_triangles(), dtype=np.int64), moved
            _move(shape, _offsets(shape, part, skin, look))
            if part.ends and not _ends_on_skin(shape, skin):
                continue
            _paint(shape, part, look)
            shape.name = part.edid.encode('latin-1')
            shape.flags |= _HIDDEN * (part.kind in look.painted)
            kept.append(shape)
    root, group = NifFormat.BSFadeNode(), NifFormat.NiNode()
    root.name, root.flags = name.encode('latin-1'), 14
    group.name, group.flags = b'BSFaceGenNiNodeSkinned', 14
    bones = _bone_nodes(kept)
    for node in bones.values():
        root.add_child(node)
    root.add_child(group)
    for shape in kept:
        _adopt(group, shape, bones)
    data.roots = [root]
    out = io.BytesIO()
    data.write(out)
    return out.getvalue()


def flat_tint(skin: tuple) -> bytes:
    """The FaceTint DDS of a face in one color, 0..255."""
    return encode_dds(Image.new('RGBA', (TINT_SIZE, TINT_SIZE), tuple(round(v) for v in skin) + (255,)))
