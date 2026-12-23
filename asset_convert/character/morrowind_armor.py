"""
Assemble Morrowind's per-body-part wearables into one worn NIF per record.

Morrowind dresses an actor from BODY meshes hung on named nodes of its
skeleton; Skyrim wants one skinned mesh per armor addon. The export lists each
wearable's parts (`MorrowindPart[i].Slot/.Male/.Female`) and names the worn
model it expects; this module builds that model from the parts and the
rest-pose skeleton, at Morrowind's own NIF version: a rigid part becomes a
one-bone Prn piece hung from base_anim's attach node, a skinned part is bound
to the T-posed bind skeleton every vanilla skinned part shares (the retarget
then runs from Morrowind's own rig), and a shield sits in Oblivion's shield
attach frame.

See: docs/commentary/asset_convert_armor.md#morrowind-armor-assembly
See: docs/commentary/asset_convert_armor.md#morrowind-pose-cache
"""

import io
import os
from functools import lru_cache
from pathlib import Path

import numpy as np

from asset_convert.nif.nifcore import NifFormat

from asset_convert import paths
from asset_convert.character.body_wrap import field_path
from asset_convert.character.morrowind_arm_fit import rotation_between, stretch_along
from asset_convert.character.arm_weights import bone_share, limb_centre, skin_reference
from asset_convert.character.prn_skin import (rigid_skin_data,
                                              rigid_skin_instance)
from asset_convert.character.skin_retarget import (
    SKEL_MORROWIND, SKEL_SKYRIM_FEMALE, SKEL_SKYRIM_MALE, get_block_name,
    load_skeleton, local_for_world, m44_to_np, manual_update_bind_position,
    skin_transform_to_np, write_node_transform)
from asset_convert.character.skyrim_overrides import OBLIVION_TO_SKYRIM_BONE_MAP
from asset_convert.character.wearable_plan import iter_records
from asset_convert.nif.nif_flags import NIF_FLAGS
from asset_convert.nif.sse_nif import read_nif
from asset_convert.sources import base_plugins, source_files
from asset_convert.sources.morrowind_assets import resolve_mesh
from tes4_export.morrowind_armor import PENDANT_DIR, RING_DIR, WORN_DIR

#: Body-part slot -> the skeleton node Morrowind hangs it on (OpenMW npcanimation.cpp sPartList).
PART_ATTACH_NODES = {
    0: 'Head', 1: 'Head', 2: 'Neck', 3: 'Chest', 4: 'Groin', 5: 'Groin',
    6: 'Right Hand', 7: 'Left Hand', 8: 'Right Wrist', 9: 'Left Wrist',
    10: 'Shield', 11: 'Right Forearm', 12: 'Left Forearm',
    13: 'Right Upper Arm', 14: 'Left Upper Arm', 15: 'Right Foot',
    16: 'Left Foot', 17: 'Right Ankle', 18: 'Left Ankle', 19: 'Right Knee',
    20: 'Left Knee', 21: 'Right Upper Leg', 22: 'Left Upper Leg',
    23: 'Right Clavicle', 24: 'Left Clavicle', 25: 'Weapon Bone', 26: 'Tail',
}

#: Slots whose rig shapes are picked by another name than their attach node (OpenMW npcanimation: Hair hangs on Head).
PART_SHAPE_FILTERS = {1: 'Hair'}

#: Gender -> the rest-pose skeleton its parts are placed against; the female file is optional.
SKELETON_NIFS = {False: 'base_anim.nif', True: 'base_anim_female.nif'}

#: The shield slot; its part stays rigid in the forearm's frame, which is Oblivion's shield frame.
_SHIELD_SLOT = 10
_SHIELD_BONE = 'Bip01 L Forearm'

#: Slots whose rigid parts the body fit places. See: docs/commentary/asset_convert_armor.md#fitted-rigid-parts
_FITTED_SLOTS = frozenset({4, 5, 6, 7, 8, 9, 11, 12, 15, 16, 17, 18, 19, 20, 21, 22})

#: Part node whose own translation offsets a rigid part from its attach node.
_BONE_OFFSET = 'BoneOffset'

#: Attach nodes containing this are mirrored in X, sharing the right side's mesh.
_LEFT = 'Left'

#: Shape-name prefix the skinned-part filter looks past.
_TRI_PREFIX = 'tri '

#: Prefix of the skeleton's bone nodes; everything else under them is an attach node.
_BONE_PREFIX = 'Bip01'

#: Record files that carry wearables.
_WEARABLE_FILES = ('ARMO.txt', 'CLOT.txt')

#: Row-vector mirror in X, as a 4x4: a left part's correction is its right twin's mirrored.
_MIRROR_X = np.diag([-1.0, 1.0, 1.0, 1.0])

#: Leg slots (ankle, knee, upper leg) whose rigid parts take the twist-and-shift correction; arms looked worse.
_CORRECTED_SLOTS = (17, 18, 19, 20, 21, 22)

#: Arm slots (forearm, upper arm) whose pauldron parts are centred on the Skyrim arm.
_CENTRED_SLOTS = (11, 12, 13, 14)

#: Worn jewelry folder -> the bone its ground model hangs from.
_JEWELRY_BONES = {RING_DIR: 'Bip01 R Finger1', PENDANT_DIR: 'Bip01 Spine2'}

#: Clavicle slots: their parts keep Morrowind's turn and hang from the shoulder joint, not the Skyrim clavicle line.
_SHOULDER_SLOTS = (23, 24)

#: Pauldron side -> the Morrowind reference skin slots (chest, forearm, upper arm) a part may lie inside.
REFERENCE_SLOTS = {'R': (3, 11, 13), 'L': (3, 12, 14)}

#: Record files that carry pauldrons, and the MorrowindWearableType values that are one.
_PAULDRON_FILE, _PAULDRON_TYPES = 'ARMO.txt', ('2', '3')


def shape_vertices(shape) -> np.ndarray:
    """The shape's stored vertices as an (n, 3) array."""
    return np.array([[v.x, v.y, v.z] for v in shape.data.vertices],
                    dtype=np.float64)


def shape_normals(shape):
    """The shape's stored normals as an (n, 3) array, or None."""
    if not getattr(shape.data, 'has_normals', 0):
        return None
    return np.array([[n.x, n.y, n.z] for n in shape.data.normals],
                    dtype=np.float64)


def write_geometry(shape, verts, normals) -> None:
    """Store `verts`/`normals` and zero the shape's own transform."""
    data = shape.data
    for v, (x, y, z) in zip(data.vertices, verts):
        v.x, v.y, v.z = float(x), float(y), float(z)
    if normals is not None:
        lengths = np.linalg.norm(normals, axis=1, keepdims=True)
        lengths[lengths == 0] = 1.0
        for n, (x, y, z) in zip(data.normals, normals / lengths):
            n.x, n.y, n.z = float(x), float(y), float(z)
    data.update_center_radius()
    write_node_transform(shape, np.eye(4))


def _world_in(node, root) -> np.ndarray:
    """`node`'s transform relative to `root` (identity when it is the root)."""
    if node is root:
        return np.eye(4)
    return m44_to_np(node.get_transform(root))


def _full_transform(node, part_root) -> np.ndarray:
    """The node's transform in the part file's frame, root transform included."""
    return _world_in(node, part_root) @ m44_to_np(part_root.get_transform())


def bind_worlds(path) -> dict:
    """{Bip01 bone: 4x4} of a part file's bind skeleton, root transform included."""
    root = read_nif(source_files.read_bytes(path)).roots[0]
    return {get_block_name(n): _full_transform(n, root) for n in root.tree()
            if isinstance(n, NifFormat.NiNode) and get_block_name(n).startswith(_BONE_PREFIX)}


def _twist_shift(placed: np.ndarray, target: np.ndarray, axis: np.ndarray) -> np.ndarray:
    """4x4 turning `placed` about `axis` through its centre and shifting it across `axis`, best onto `target`.

    Only the components across the axis are fitted (2D Procrustes); nothing
    moves along it.
    """
    axis = axis / np.linalg.norm(axis)
    side = np.cross(axis, [0.0, 0.0, 1.0] if abs(axis[2]) < 0.9 else [0.0, 1.0, 0.0])
    side /= np.linalg.norm(side)
    frame = np.stack([side, np.cross(axis, side), axis], axis=1)
    a, b = placed @ frame[:, :2], target @ frame[:, :2]
    h = (a - a.mean(axis=0)).T @ (b - b.mean(axis=0))
    angle = np.arctan2(h[0, 1] - h[1, 0], h[0, 0] + h[1, 1])
    turn = np.eye(3)
    turn[:2, :2] = [[np.cos(angle), np.sin(angle)], [-np.sin(angle), np.cos(angle)]]
    out = np.eye(4)
    out[:3, :3] = frame @ turn @ frame.T
    centre = placed.mean(axis=0)
    out[3, :3] = centre - centre @ out[:3, :3] + (b.mean(axis=0) - a.mean(axis=0)) @ frame[:, :2].T
    return out


def _geometries(root) -> list:
    """Every triangle shape at or under `root`."""
    if isinstance(root, NifFormat.NiTriBasedGeom):
        return [root]
    return [b for b in root.tree() if isinstance(b, NifFormat.NiTriBasedGeom)]


def _weights(shape, skin) -> np.ndarray:
    """(vertices, bones) skin weights, rows normalized where they carry any."""
    table = np.zeros((shape.data.num_vertices, skin.num_bones))
    for i in range(min(skin.num_bones, skin.data.num_bones)):
        for vw in skin.data.bone_list[i].vertex_weights:
            table[vw.index, i] = vw.weight
    total = table.sum(axis=1, keepdims=True)
    total[total == 0] = 1.0
    return table / total


def _blend(verts, normals, weights, chains) -> tuple:
    """Linear-blend `verts` (n, 4) and `normals` over one 4x4 chain per bone."""
    moved, turned = np.zeros((len(verts), 3)), np.zeros((len(verts), 3))
    for i, chain in enumerate(chains):
        moved += weights[:, i:i + 1] * (verts @ chain[:, :3])
        if normals is not None:
            turned += weights[:, i:i + 1] * (normals @ chain[:3, :3])
    return moved, turned if normals is not None else None


def _bind_world(shape, weights, part_root) -> tuple:
    """The skinned shape's bind-pose vertices and normals in the part file's frame.

    Each stored vertex is blended over `bone's skin transform @ bone world`
    alone: the shape's own transform and the skin's overall transform are not
    applied (vanilla parts leave both cancelling; Arktwend's DMDB set stores
    upside-down vertices that the bone transforms alone stand upright).
    See: docs/commentary/asset_convert_armor.md#unresolved-skin-root
    """
    skin = shape.skin_instance
    chains = [skin_transform_to_np(skin.data.bone_list[i].skin_transform)
              @ _full_transform(skin.bones[i], part_root)
              for i in range(skin.num_bones)]
    verts = shape_vertices(shape)
    return _blend(np.hstack([verts, np.ones((len(verts), 1))]), shape_normals(shape),
                  weights, chains)


def _flat_bone(parent, name: str):
    """A new bone node named `name` under `parent`, as `add_prn_skin` builds."""
    node = NifFormat.NiNode()
    node.name = name.encode('latin-1')
    node.flags = NIF_FLAGS
    parent.add_child(node)
    return node


def _wears(shape, node_name: str) -> bool:
    """Whether a skinned part's shape belongs on `node_name`.

    OpenMW `CopyRigVisitor::filterMatches`: the shape name starts with the
    attach node's name, case-insensitively, optionally after `Tri `.
    """
    name = get_block_name(shape).lower()
    if name.startswith(_TRI_PREFIX):
        name = name[len(_TRI_PREFIX):]
    return name.startswith(node_name.lower())


def _attach_frame(part_root, node_name: str, node_world) -> np.ndarray:
    """The frame a rigid part's root is placed in, as OpenMW `attach` builds it.

    A `BoneOffset` node's translation offsets the part, and a node whose name
    holds `Left` mirrors it in X: Morrowind ships one mesh for both sides.
    """
    frame = np.eye(4)
    if _LEFT in node_name:
        frame[0, 0] = -1.0
    for node in part_root.tree():
        if isinstance(node, NifFormat.NiNode) \
                and get_block_name(node) == _BONE_OFFSET:
            frame[3, :3] = [node.translation.x, node.translation.y,
                            node.translation.z]
            break
    return frame @ node_world


def _reverse_winding(shape) -> None:
    """Flip every triangle so a mirrored part keeps its faces outward."""
    for tri in shape.data.triangles:
        tri.v_2, tri.v_3 = tri.v_3, tri.v_2


def _prune_bones(root, used) -> None:
    """Drop every bone node no part references, keeping the ancestors of `used`."""
    nodes = [n for n in root.tree() if isinstance(n, NifFormat.NiNode)]
    parents = {id(c): n for n in nodes for c in n.children if c is not None}
    keep = set()
    for node in used:
        while node is not None and id(node) not in keep:
            keep.add(id(node))
            node = parents.get(id(node))
    for node in nodes:
        wanted = [c for c in node.children if c is not None and (
            id(c) in keep or not get_block_name(c).startswith(_BONE_PREFIX))]
        if len(wanted) != node.num_children:
            node.num_children = len(wanted)
            node.children.update_size()
            for i, child in enumerate(wanted):
                node.children[i] = child


def _bone_tree(data, old_root) -> bytes:
    """The skeleton's bone subtree alone, under a fresh root, as NIF bytes."""
    bones = [b for b in old_root.tree() if isinstance(b, NifFormat.NiNode)
             and get_block_name(b).startswith(_BONE_PREFIX)]
    for bone in bones:
        keep = [c for c in bone.children if isinstance(c, NifFormat.NiNode)
                and get_block_name(c).startswith(_BONE_PREFIX)]
        bone.num_children = len(keep)
        bone.children.update_size()
        for i, child in enumerate(keep):
            bone.children[i] = child
        bone.controller = None
        bone.extra_data = None
    root = NifFormat.NiNode()
    root.flags = NIF_FLAGS
    root.add_child(bones[0])
    data.roots = [root]
    buffer = io.BytesIO()
    data.write(buffer)
    return buffer.getvalue()


class RestSkeleton:
    """A rest-pose skeleton: bone frames, attach nodes, and a bones-only tree.

    `world` holds every bone's frame in base_anim's animation rest (where
    rigid parts hang), `bind` the T-posed bind skeleton skinned parts are
    authored in, `attach` every attach node as (bone name, node world frame),
    and `tree` the bone hierarchy as NIF bytes a record can load fresh.
    See: docs/commentary/asset_convert_armor.md#morrowind-pose-cache
    """

    def __init__(self, path, skyrim: dict, bind: dict = None, female: bool = False):
        """Index `path` against the Skyrim skeleton `skyrim` and the bind skeleton `bind`."""
        data = read_nif(source_files.read_bytes(path))
        old_root = data.roots[0]
        self.skyrim, self.bind, self.female, self._corrections = skyrim, bind or {}, female, None
        self._centrings = None
        self.world, self.parent, self.child, self.attach = {}, {}, {}, {}
        for node in old_root.tree():
            if isinstance(node, NifFormat.NiNode) \
                    and get_block_name(node).startswith(_BONE_PREFIX):
                self._index_bone(node, old_root)
        self.tree = _bone_tree(data, old_root)

    def _index_bone(self, node, old_root) -> None:
        """Record the bone's frame, its first bone child and its attach nodes."""
        name = get_block_name(node)
        self.world[name] = m44_to_np(node.get_transform(old_root))
        for kid in node.children:
            if not isinstance(kid, NifFormat.NiNode):
                continue
            kid_name = get_block_name(kid)
            if kid_name.startswith(_BONE_PREFIX):
                self.parent[kid_name] = name
                self.child.setdefault(name, kid_name)
            else:
                self._index_attach(kid, name, old_root)

    def _index_attach(self, node, bone: str, old_root) -> None:
        """Record `node` and its descendants as attach points of `bone`."""
        self.attach[get_block_name(node)] = (
            bone, m44_to_np(node.get_transform(old_root)))
        for kid in node.children:
            if isinstance(kid, NifFormat.NiNode):
                self._index_attach(kid, bone, old_root)

    def rest_world(self, name: str):
        """The bone's skinned rest frame: the bind skeleton's, else base_anim's, else None."""
        return self.bind.get(name, self.world.get(name))

    def _segment(self, bone):
        """(Morrowind, Skyrim) vectors from the bone's pivot to its bone child's, or None.

        None for a bone without a mapped bone child (the head) and for the
        body's root bone (the pelvis), which stands upright in both rests.
        See: docs/commentary/asset_convert_armor.md#morrowind-armor-assembly
        """
        child = self.child.get(bone)
        sk_bone = OBLIVION_TO_SKYRIM_BONE_MAP.get(bone)
        sk_child = OBLIVION_TO_SKYRIM_BONE_MAP.get(child)
        if child is None or self.parent.get(bone) not in self.parent or sk_bone not in self.skyrim \
                or sk_child not in self.skyrim:
            return None
        return (self.world[child][3, :3] - self.world[bone][3, :3],
                self.skyrim[sk_child][3, :3] - self.skyrim[sk_bone][3, :3])

    def direction_delta(self, bone: str) -> np.ndarray:
        """Rotation turning the bone's segment onto the Skyrim one; else identity."""
        segment = self._segment(bone)
        return np.eye(3) if segment is None else rotation_between(*segment)

    def stretch(self, bone: str, verts: np.ndarray) -> np.ndarray:
        """Pivot offsets turned onto the Skyrim bone, stretched along it to its length.

        Between the pivot and the child joint, distance along the bone scales
        by Skyrim's segment length over Morrowind's; past the child joint it
        keeps its offset from that joint, so a piece meets both joints.
        Unchanged where direction_delta is identity.
        See: docs/commentary/asset_convert_armor.md#morrowind-armor-assembly
        """
        segment = self._segment(bone)
        if segment is None:
            return verts
        mw_len, sk_len = (float(np.linalg.norm(v)) for v in segment)
        return stretch_along(verts, segment[1] / sk_len, mw_len, sk_len)

    def pivot(self, bone: str) -> np.ndarray:
        """The Skyrim rest position of the bone a Morrowind bone is renamed onto."""
        return self.skyrim[OBLIVION_TO_SKYRIM_BONE_MAP[bone]][3, :3]

    def place(self, slot: int, bone: str, offsets: np.ndarray) -> tuple:
        """(offsets from the Skyrim pivot, turn) of `offsets` from the Morrowind pivot of `slot`'s `bone`.

        A part is turned onto the Skyrim bone and stretched along it; a
        _SHOULDER_SLOTS part keeps its turn and its offset from the shoulder
        joint, since the Skyrim clavicle runs back from the sternum.
        See: docs/commentary/asset_convert_armor.md#morrowind-pauldron-fit
        """
        segment = self._segment(bone)
        if slot in _SHOULDER_SLOTS and segment is not None:
            return offsets - segment[0] + segment[1], np.eye(3)
        turn = self.direction_delta(bone)
        return self.stretch(bone, offsets @ turn), turn

    def _placed(self, slot: int, points: np.ndarray) -> np.ndarray:
        """Bind-rest points on `slot`'s bone placed as its rigid parts are (`place`), at the Skyrim pivot."""
        bone = self.attach[PART_ATTACH_NODES[slot]][0]
        carry = np.linalg.inv(self.rest_world(bone)) @ self.world[bone]
        base = points @ carry[:3, :3] + carry[3, :3] - self.world[bone][3, :3]
        return self.place(slot, bone, base)[0] + self.pivot(bone)

    def reference_skin(self, slots) -> np.ndarray:
        """Morrowind reference skin triangles (n, 3, 3) of `slots`, placed and centred as their parts are."""
        field = self._field()
        if field is None:
            return np.zeros((0, 3, 3))
        labels, src, tris = field
        out = [np.zeros((0, 3, 3))]
        for slot in slots:
            faces = tris[(labels[tris] == slot).all(axis=1)]
            if len(faces) and PART_ATTACH_NODES[slot] in self.attach:
                out.append(self._placed(slot, src[faces].reshape(-1, 3)).reshape(-1, 3, 3) + self.centring(slot))
        return np.vstack(out)

    def _field(self):
        """(slot labels, Morrowind reference skin, triangles) of the wrap field; None without one."""
        path = field_path(self.female, 'morrowind')
        if not path.exists():
            return None
        with np.load(path, allow_pickle=False) as z:
            if 'mw_slot' not in z:
                return None
            return z['mw_slot'], z['src'].astype(np.float64), z['tris']

    def _fit_corrections(self) -> dict:
        """{INDX slot: 4x4} twisting and shifting each placed reference part onto its fitted Skyrim place.

        A right slot is fitted together with its mirrored left twin, and the
        left takes the mirrored result. Empty without the Morrowind wrap field.
        See: docs/commentary/asset_convert_armor.md#morrowind-armor-assembly
        """
        path = field_path(self.female, 'morrowind')
        if not path.exists():
            return {}
        with np.load(path, allow_pickle=False) as z:
            if 'mw_slot' not in z:
                return {}
            labels, src, dst = z['mw_slot'], z['src'].astype(np.float64), z['dst0'].astype(np.float64)
        out = {}
        for slot, node in ((s, PART_ATTACH_NODES[s]) for s in _CORRECTED_SLOTS):
            twin = next((s for s, n in PART_ATTACH_NODES.items() if 'Right' in node
                         and n == node.replace('Right', 'Left')), None)
            segment = self._segment(self.attach[node][0]) if node in self.attach else None
            if _LEFT in node or segment is None or not (labels == slot).any():
                continue
            pairs = [(self._placed(slot, src[labels == slot]), dst[labels == slot])]
            if twin is not None:
                pairs.append((self._placed(twin, src[labels == twin]) * [-1.0, 1.0, 1.0],
                              dst[labels == twin] * [-1.0, 1.0, 1.0]))
            out[slot] = _twist_shift(np.vstack([p for p, _t in pairs]), np.vstack([t for _p, t in pairs]),
                                     segment[1])
            if twin is not None:
                out[twin] = _MIRROR_X @ out[slot] @ _MIRROR_X
        return out

    def centring(self, slot: int) -> np.ndarray:
        """Shift centring a placed part of `slot` on the Skyrim arm (`_centre_shift`); else zero."""
        if self._centrings is None:
            self._centrings = self._fit_centrings()
        return self._centrings.get(slot, np.zeros(3))

    def _fit_centrings(self) -> dict:
        """{INDX slot: shift} for _CENTRED_SLOTS from the Morrowind reference skin and the Skyrim one."""
        field = self._field()
        if field is None:
            return {}
        skin, out = skin_reference(self.female, 0, keep=bool), {}
        for slot in _CENTRED_SLOTS:
            node = PART_ATTACH_NODES[slot]
            if node in self.attach and (field[0] == slot).any():
                out[slot] = self._centre_shift(slot, field, skin)
        return out

    def _centre_shift(self, slot: int, field, skin) -> np.ndarray:
        """Skyrim arm centre minus the placed Morrowind arm centre over the same stretch, across the bone."""
        labels, src, tris = field
        bone = self.attach[PART_ATTACH_NODES[slot]][0]
        pivot, axis = self.pivot(bone), self._segment(bone)[1]
        faces = tris[(labels[tris] == slot).all(axis=1)]
        placed = self._placed(slot, src[faces].reshape(-1, 3)).reshape(-1, 3, 3)
        name = OBLIVION_TO_SKYRIM_BONE_MAP[bone]
        sky = limb_centre(skin, (pivot, pivot + axis), bone_share(skin, name), placed.reshape(-1, 3))
        unit = axis / np.linalg.norm(axis)
        lo, hi = np.percentile((placed.reshape(-1, 3) - pivot) @ unit, [5, 95])
        centres = placed.mean(axis=1)
        along = (centres - pivot) @ unit
        keep = (along >= lo) & (along <= hi)
        area = 0.5 * np.linalg.norm(np.cross(placed[:, 1] - placed[:, 0], placed[:, 2] - placed[:, 0]), axis=1)[keep]
        mw = (centres[keep] * area[:, None]).sum(axis=0) / area.sum()
        return (sky - mw) - ((sky - mw) @ unit) * unit

    def correction(self, slot: int) -> np.ndarray:
        """4x4 moving a placed rigid part of `slot` across its bone; else identity."""
        if self._corrections is None:
            self._corrections = self._fit_corrections()
        return self._corrections.get(slot, np.eye(4))

    def hierarchy(self) -> tuple:
        """(fresh Data of the bone tree posed at `rest_world`, {lower-case bone name: node}).

        Keyed lower-case because Morrowind binds skins to bones by
        case-insensitive name (`Bip01 R Upperarm` on a shirt, `UpperArm` on
        the skeleton).
        """
        data = read_nif(self.tree)
        bones = {get_block_name(b).lower(): b for b in data.roots[0].tree()
                 if isinstance(b, NifFormat.NiNode)
                 and get_block_name(b).startswith(_BONE_PREFIX)}
        for node in bones.values():
            name = get_block_name(node)
            world = self.rest_world(name)
            parent = self.parent.get(name)
            if world is not None:
                write_node_transform(node, world if parent is None
                                     else local_for_world(world, self.rest_world(parent)))
        return data, bones


def _adopt_rigid(shape, part, bone, skel, root, flat) -> None:
    """Skin a rigid part onto a flat bone node as upright offsets from the pivot.

    The stored vertices are what `add_prn_skin` leaves for an Oblivion helmet:
    the bone pivot's position with the world's orientation, placed on the Skyrim
    bone (`RestSkeleton.place`), then twisted and shifted
    across it by the slot's `correction`, plus `shift`. `part` is (slot, part
    root, frame, shift).
    See: docs/commentary/asset_convert_armor.md#morrowind-armor-assembly
    """
    slot, part_root, frame, shift = part
    full = _full_transform(shape, part_root) @ frame
    verts, turn = skel.place(slot, bone, shape_vertices(shape) @ full[:3, :3] + full[3, :3]
                             - skel.world[bone][3, :3])
    verts = verts + shift
    fix = skel.correction(slot)
    if not np.array_equal(fix, np.eye(4)):
        pivot = skel.pivot(bone)
        verts = (verts + pivot) @ fix[:3, :3] + fix[3, :3] - pivot
        turn = turn @ fix[:3, :3]
    normals = shape_normals(shape)
    if normals is not None:
        normals = normals @ full[:3, :3] @ turn
    write_geometry(shape, verts, normals)
    if np.linalg.det(full[:3, :3]) < 0:
        _reverse_winding(shape)
    if bone not in flat:
        flat[bone] = _flat_bone(root, bone)
    shape.skin_instance = rigid_skin_instance(
        root, flat[bone], rigid_skin_data(shape.data), 0, True)
    root.add_child(shape)


def _graft(bone, part_root, skel, bones) -> tuple:
    """(node, rest world) for a skin bone the shared tree lacks, hung from its nearest shared ancestor.

    Morrowind skins also bind to attach nodes (`Weapon Bone`, `Shield Bone`)
    and beast bones (`Bip01 Tail`) that base_anim's Bip01 tree does not hold.
    The bone takes the bind skeleton's rest when it has one, else keeps its
    authored offset from the ancestor. Raises ValueError without an ancestor.
    See: docs/commentary/asset_convert_armor.md#morrowind-armor-assembly
    """
    name = get_block_name(bone)
    parents = {id(c): n for n in part_root.tree() if isinstance(n, NifFormat.NiNode)
               for c in n.children if c is not None}
    anc = parents.get(id(bone))
    while anc is not None and get_block_name(anc).lower() not in bones:
        anc = parents.get(id(anc))
    if anc is None:
        raise ValueError(f'skinned part names unknown bone {name!r}')
    shared = bones[get_block_name(anc).lower()]
    anc_world = skel.rest_world(get_block_name(shared))
    target = skel.bind.get(name)
    if target is None:
        target = (_full_transform(bone, part_root)
                  @ np.linalg.inv(_full_transform(anc, part_root)) @ anc_world)
    node = _flat_bone(shared, name)
    write_node_transform(node, local_for_world(target, anc_world))
    bones[name.lower()] = node
    return node, target


def _adopt_skinned(shape, part_root, skel, root, bones) -> list:
    """Re-bind a skinned part to the shared skeleton at its rest (bind) pose.

    Bind-pose vertices are moved from the part's own bind skeleton onto the
    shared rest bone by bone (linear blend; a no-op for the vanilla parts,
    which share one bind skeleton), then bound to the tree `hierarchy` builds
    in that pose; a bone the tree lacks is grafted on. Returns the shared
    bones the shape now uses.
    """
    skin = shape.skin_instance
    weights = _weights(shape, skin)
    verts, normals = _bind_world(shape, weights, part_root)
    shared, deltas = [], []
    for i in range(skin.num_bones):
        node = bones.get(get_block_name(skin.bones[i]).lower())
        if node is None:
            node, target = _graft(skin.bones[i], part_root, skel, bones)
        else:
            target = skel.rest_world(get_block_name(node))
        rest = _full_transform(skin.bones[i], part_root)
        deltas.append(np.linalg.inv(rest) @ (rest if target is None else target))
        shared.append(node)
    verts, normals = _blend(np.hstack([verts, np.ones((len(verts), 1))]),
                            normals, weights, deltas)
    write_geometry(shape, verts, normals)
    for i, node in enumerate(shared):
        skin.bones[i] = node
    skin.skeleton_root = root
    root.add_child(shape)
    manual_update_bind_position(shape, skin, root)
    return shared


def _adopt_shield(shape, part_root, frame, skel, root) -> None:
    """Keep a shield rigid in the forearm's local frame.

    That frame is `Bip01 L ForearmTwist`'s convention as measured on both
    games' iron shields (X along the arm, boss at -Y, width on Z), so once
    `equipment_rig.name_morrowind_shield` names the Prn the Oblivion shield
    path seats it.
    See: docs/commentary/asset_convert_armor.md#morrowind-armor-assembly
    """
    full = _full_transform(shape, part_root) @ frame
    forearm = skel.world[_SHIELD_BONE]
    turn = np.linalg.inv(forearm[:3, :3])
    verts = (shape_vertices(shape) @ full[:3, :3] + full[3, :3] - forearm[3, :3]) @ turn
    normals = shape_normals(shape)
    if normals is not None:
        normals = normals @ full[:3, :3] @ turn
    write_geometry(shape, verts, normals)
    if np.linalg.det(full[:3, :3]) < 0:
        _reverse_winding(shape)
    root.add_child(shape)


def _adopt_rigid_world(shape, part_root, frame, bone, skel, place) -> list:
    """Skin a rigid part fully to its real bone, carried from base_anim onto the rest pose.

    Where the skinned rest holds its bone is where the reference body of the
    Morrowind wrap field needs it, and what lets the field fit a worn part.
    See: docs/commentary/asset_convert_armor.md#fitted-rigid-parts
    """
    root, bones = place[1], place[2]
    full = (_full_transform(shape, part_root) @ frame @ np.linalg.inv(skel.world[bone])
            @ skel.rest_world(bone))
    normals = shape_normals(shape)
    write_geometry(shape, shape_vertices(shape) @ full[:3, :3] + full[3, :3],
                   None if normals is None else normals @ full[:3, :3])
    if np.linalg.det(full[:3, :3]) < 0:
        _reverse_winding(shape)
    shape.skin_instance = rigid_skin_instance(
        root, bones[bone.lower()], rigid_skin_data(shape.data), 0, True)
    root.add_child(shape)
    manual_update_bind_position(shape, shape.skin_instance, root)
    return [bones[bone.lower()]]


def _is_skinned_file(part_root) -> bool:
    """Whether any shape of the part file is skinned, which makes the file a rig."""
    return any(shape.skin_instance is not None for shape in _geometries(part_root))


def _adopt_shape(shape, part, place) -> list:
    """Move one shape onto the worn root by its kind; the bones it now uses.

    A rig file (any skinned shape) wears only its skinned shapes named for
    the attach node (OpenMW `CopyRigVisitor`); a file with no skin hangs
    whole on the node. `part` is (slot, attach node, part root, frame, rig),
    `rig` judged before any shape is adopted; `place` is (skeleton, worn
    root, shared bones, flat Prn bones, fitted: slots whose rigid parts sit on real bones, centred: a
    pauldron's parts centred).
    See: docs/commentary/asset_convert_armor.md#morrowind-armor-assembly
    """
    slot, node_name, part_root, frame, rig = part
    skel, root, bones, flat, fitted = place[:5]
    bone = skel.attach[node_name][0]
    if slot == _SHIELD_SLOT:
        _adopt_shield(shape, part_root, frame, skel, root)
        return []
    if rig:
        if shape.skin_instance is None or not _wears(shape, PART_SHAPE_FILTERS.get(slot, node_name)):
            return []
        return _adopt_skinned(shape, part_root, skel, root, bones)
    if slot in fitted:
        return _adopt_rigid_world(shape, part_root, frame, bone, skel, place)
    shift = skel.centring(slot) if place[5] else np.zeros(3)
    _adopt_rigid(shape, (slot, part_root, frame, shift), bone, skel, root, flat)
    return [flat[bone]]


def assemble(skel: RestSkeleton, parts, roots, out_name: str,
             rigid_world: bool = False, centred: bool = False) -> NifFormat.Data:
    """One worn NIF from `parts`, each (slot, mesh path relative to a root).

    Rigid parts of `_FITTED_SLOTS` (every slot with `rigid_world`, none when
    `centred`) are bound to their real bones at the rest pose, keeping the bone
    tree, and the rest as Prn pieces. `centred` (pauldrons) centres arm parts
    on the Skyrim arm.
    """
    fitted = PART_ATTACH_NODES if rigid_world else frozenset() if centred else _FITTED_SLOTS
    loaded = []
    for slot, rel in parts:
        path = resolve_mesh(roots, rel, paths.EXPORT)
        if path is None:
            raise ValueError(f'part mesh not found: {rel}')
        node_name = PART_ATTACH_NODES.get(slot)
        if node_name not in skel.attach:
            raise ValueError(f'slot {slot} has no attach node in the skeleton')
        loaded.append((slot, node_name, read_nif(source_files.read_bytes(path)).roots[0]))
    skinned = any(
        slot != _SHIELD_SLOT and (slot in fitted or shape.skin_instance is not None)
        for slot, _node, part_root in loaded for shape in _geometries(part_root))
    data, bones = skel.hierarchy()
    root = data.roots[0]
    root.name = out_name.encode('latin-1', 'replace')
    if not skinned:
        root.num_children = 0
        root.children.update_size()
    place, used = (skel, root, bones, {}, fitted, centred), []
    for slot, node_name, part_root in loaded:
        part = (slot, node_name, part_root,
                _attach_frame(part_root, node_name, skel.attach[node_name][1]),
                _is_skinned_file(part_root))
        for shape in _geometries(part_root):
            used.extend(_adopt_shape(shape, part, place))
    if skinned:
        _prune_bones(root, used)
    return data


def _assembled(model: str) -> bool:
    """Whether a worn model is one this assembler writes: under WORN_DIR, not a swapped-in mesh."""
    return model.replace(chr(92) * 2, chr(92)).lower().startswith(WORN_DIR + chr(92))


def _worn_specs(rec_dir):
    """(worn model, [(slot, part mesh)], female, pauldron) for every wearable the export lists."""
    for name in _WEARABLE_FILES:
        for rec in iter_records(Path(rec_dir) / name):
            count = int(rec.get('MorrowindPartCount', '0') or 0)
            male_out = rec.get('Male.BipedModel.MODL', '')
            if not count or not _assembled(male_out):
                continue
            parts = [(int(rec[f'MorrowindPart[{i}].Slot']),
                      rec.get(f'MorrowindPart[{i}].Male', ''),
                      rec.get(f'MorrowindPart[{i}].Female', ''))
                     for i in range(count)]
            pauldron = name == _PAULDRON_FILE and rec.get('MorrowindWearableType', '').strip() in _PAULDRON_TYPES
            yield male_out, [(s, m or f) for s, m, f in parts], False, pauldron
            female_out = rec.get('Female.BipedModel.MODL', '')
            if _assembled(female_out):
                yield female_out, [(s, f or m) for s, m, f in parts], True, pauldron


def _jewelry_specs(rec_dir) -> dict:
    """Worn mesh -> ground model of every ring and amulet the export hangs without body parts."""
    out = {}
    for rec in iter_records(Path(rec_dir) / 'CLOT.txt'):
        for key in ('Male.BipedModel.MODL', 'Female.BipedModel.MODL'):
            model = rec.get(key, '').replace(chr(92) * 2, chr(92))
            if _assembled(model) and model.split(chr(92))[-2] in _JEWELRY_BONES and 'MorrowindPartCount' not in rec:
                out[model] = rec.get('Male.WorldModel.MODL', '')
    return out


def worn_jewel(ground: bytes, folder: str) -> NifFormat.Data:
    """A ground ring or amulet as a worn piece: its shapes skinned to its folder's bone, its picking box gone."""
    data = read_nif(ground)
    root = data.roots[0]
    boxes = {id(s) for n in root.tree() if isinstance(n, NifFormat.RootCollisionNode) for s in _geometries(n)}
    placed = [(s, _full_transform(s, root)) for s in _geometries(root) if id(s) not in boxes]
    root.num_children = 0
    root.children.update_size()
    write_node_transform(root, np.eye(4))
    bone = _flat_bone(root, _JEWELRY_BONES[folder])
    for shape, full in placed:
        normals = shape_normals(shape)
        write_geometry(shape, shape_vertices(shape) @ full[:3, :3] + full[3, :3],
                       None if normals is None else normals @ full[:3, :3])
        shape.skin_instance = rigid_skin_instance(root, bone, rigid_skin_data(shape.data), 0, True)
        root.add_child(shape)
    return data


def _write_jewelry(rec_dir, roots, out_root, log) -> int:
    """Write every worn ring and amulet the export names under `out_root`; how many were written."""
    specs, written = _jewelry_specs(rec_dir), 0
    for model, ground in specs.items():
        path = resolve_mesh(roots, ground.replace(chr(92) * 2, chr(92)), paths.EXPORT)
        if path is None:
            log(f'  [skip] {model}: ground mesh not found: {ground}')
            continue
        out_path = Path(out_root) / model.replace(chr(92), '/')
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with open(out_path, 'wb') as fh:
            worn_jewel(source_files.read_bytes(path), model.split(chr(92))[-2]).write(fh)
        written += 1
    if specs:
        log(f'  Morrowind jewelry: {written} of {len(specs)} worn meshes written')
    return written


def rest_skeleton(nif, female: bool) -> RestSkeleton:
    """The gender's rest skeleton from base_anim `nif` and the generated bind skeleton."""
    return RestSkeleton(nif, load_skeleton(SKEL_SKYRIM_FEMALE if female else SKEL_SKYRIM_MALE),
                        load_skeleton(SKEL_MORROWIND[female]), female)


@lru_cache(maxsize=1)
def _vanilla_skeletons() -> dict:
    """`_skeletons` from the vanilla Morrowind install alone, built once per process."""
    return rest_skeletons([])


def reference_arm(female: bool, side: str) -> np.ndarray:
    """Morrowind reference skin a `side` pauldron's parts may lie inside (`RestSkeleton.reference_skin`)."""
    skel = _vanilla_skeletons().get(female)
    return np.zeros((0, 3, 3)) if skel is None else skel.reference_skin(REFERENCE_SLOTS[side])


def rest_skeletons(roots) -> dict:
    """{female: RestSkeleton} for both genders; the female file falls back to the male."""
    male = resolve_mesh(roots, SKELETON_NIFS[False], paths.EXPORT)
    if male is None:
        return {}
    female = resolve_mesh(roots, SKELETON_NIFS[True], paths.EXPORT) or male
    return {False: rest_skeleton(male, False), True: rest_skeleton(female, True)}


def assemble_armor(rec_dir, meshes_root, out_root, log=print) -> int:
    """Write every worn NIF the export's wearables name under `out_root`; how many were written.

    Part meshes and the skeletons resolve through this plugin's mesh tree
    (`meshes_root`), its masters', then the vanilla Morrowind install. An older
    build wrote them into `meshes_root`, the export; those copies are deleted.
    See: docs/commentary/asset_convert_armor.md#assembled-outside-the-export
    """
    specs = list(_worn_specs(rec_dir))
    roots = [Path(meshes_root)] + [Path(d) / 'meshes'
                                   for d in base_plugins.export_dirs(rec_dir)]
    jewelry = _write_jewelry(rec_dir, roots, out_root, log)
    if not specs:
        return jewelry
    for out_rel, _parts, _female, _pauldron in specs:
        (Path(meshes_root) / out_rel.replace(chr(92), '/')).unlink(missing_ok=True)
    skeletons = rest_skeletons(roots)
    if not skeletons:
        log(f'  Morrowind armor: {SKELETON_NIFS[False]} not found; '
            f'{len(specs)} worn meshes skipped')
        return jewelry
    written, failed = 0, 0
    for out_rel, parts, female, pauldron in specs:
        stem = os.path.splitext(os.path.basename(out_rel.replace(chr(92), '/')))[0]
        try:
            data = assemble(skeletons[female], parts, roots, stem, centred=pauldron)
        except (OSError, ValueError, KeyError) as exc:
            failed += 1
            log(f'  [skip] {out_rel}: {exc}')
            continue
        out_path = Path(out_root) / out_rel.replace(chr(92), '/')
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with open(out_path, 'wb') as fh:
            data.write(fh)
        written += 1
    log(f'  Morrowind armor: {written} worn meshes assembled'
        + (f', {failed} failed' if failed else ''))
    return written + jewelry
