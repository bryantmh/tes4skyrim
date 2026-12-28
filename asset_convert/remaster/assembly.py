"""Put remade parts into a converted model: where its own shapes hung, a scabbard on its node, a picked plant on
Skyrim's switch, and a container's lids and drawers on nodes that the engine opens and closes.

See: docs/commentary/asset_convert_remaster.md#blueprints
"""
from dataclasses import dataclass, field

import numpy as np

from asset_convert.nif.morphs import object_palette
from asset_convert.nif.object_anim_morrowind import start_end_keys
from asset_convert.nif.render_shapes import collision_blocks, diffuse_of, nif_bytes
from asset_convert.nif.sequences import transform_manager
from asset_convert.nif.sse_nif import NifFormat, read_nif

#: What a part is besides a fixed one: a sword's scabbard, a plant's look once picked.
SCABBARD, PICKED = 'scabbard', 'picked'
#: The node Skyrim hides and shows a scabbard by.
SCABBARD_NODE = b'Scb'
#: Unreal centimeters in one unit, and the axis Unreal points the other way.
UNIT_CM, FLIP = 1.42875, np.diag((1.0, -1.0, 1.0))
#: When the parts of a container set off, by phase, and how long each takes, opening and closing, in seconds.
OPENS = {'3rd': (0.0, 0.4), 'before': (0.1, 0.35), 'after': (0.3, 0.35)}
CLOSES = {'after': (0.0, 0.5), 'before': (0.3, 0.5), '3rd': (0.7, 0.5)}
#: Keys a movement is written with, eased in and out.
KEYS = 6
#: Vanilla's flags: a moving node, the controller of a chest's lid; a sequence that stops at its end; linear keys.
MOVING, LID_CONTROLLER, CLAMP, LINEAR = 142, 108, 2, 1
#: Vanilla's flags of the switch of a plant that can be picked.
SWITCH = 3
#: The flag bit of a model that animates.
ANIMATED = 0x01


# ----------------------------------------------------------------------------
#  Parts
# ----------------------------------------------------------------------------

@dataclass
class Part:
    """One remade mesh of a model: what it is, its materials where not its own, and its place (centimeters) and
    (pitch, yaw, roll) on the part `parent`; `name` and `opening` for one that moves."""

    mesh: str
    role: str = ''
    materials: list = field(default_factory=list)
    place: tuple = (0.0, 0.0, 0.0)
    rotation: tuple = (0.0, 0.0, 0.0)
    parent: str = ''
    name: str = ''
    opening: object = None


# ----------------------------------------------------------------------------
#  Poses
# ----------------------------------------------------------------------------

def turned(rotation) -> np.ndarray:
    """The matrix, on column vectors and in a NIF's axes, of Unreal's (pitch, yaw, roll) in degrees."""
    (sp, sy, sr), (cp, cy, cr) = np.sin(np.radians(rotation)), np.cos(np.radians(rotation))
    axes = np.array(((cp * cy, cp * sy, sp),
                     (sr * sp * cy - cr * sy, sr * sp * sy + cr * cy, -sr * cp),
                     (-(cr * sp * cy + sr * sy), cy * sr - cr * sp * sy, cr * cp)))
    return FLIP @ axes.T @ FLIP


def pose(place, rotation) -> tuple:
    """(matrix, offset) of an Unreal place and rotation, in a NIF's units and axes."""
    return turned(rotation), FLIP @ np.asarray(place, float) / UNIT_CM


def onto(outer: tuple, inner: tuple) -> tuple:
    """The pose `inner` as seen from outside `outer`."""
    return outer[0] @ inner[0], outer[0] @ inner[1] + outer[1]


def moved(rows: np.ndarray, frame: tuple) -> np.ndarray:
    """Vertex rows (position, normal, uv) carried by the pose `frame`."""
    matrix, offset = frame
    turn = matrix / np.cbrt(abs(np.linalg.det(matrix)))
    return np.hstack([rows[:, :3] @ matrix.T + offset, rows[:, 3:6] @ turn.T, rows[:, 6:]])


def world(parts: list, part: Part) -> tuple:
    """The pose of `part` in the space its model is made in, through the parts it hangs on."""
    own = pose(part.place, part.rotation)
    above = next((p for p in parts if part.parent and p.name == part.parent), None)
    return onto(world(parts, above), own) if above else own


def frames_of(root) -> list:
    """The poses, each once, of the nodes under `root` that its lit shapes hang on, the root's own first."""
    out = [(np.eye(3), np.zeros(3))]

    def walk(node, frame):
        """Collect the frames at and below `node`."""
        for child in getattr(node, 'children', ()):
            if child is None:
                continue
            if isinstance(child, NifFormat.NiTriShape):
                if diffuse_of(child) and not any(np.allclose(np.c_[frame], np.c_[f]) for f in out):
                    out.append(frame)
            elif child.name != SCABBARD_NODE:
                walk(child, onto(frame, node_pose(child)))

    walk(root, out[0])
    return out


def node_pose(node) -> tuple:
    """The pose of a node on its parent."""
    return np.array(node.rotation.as_list()).T * node.scale, np.array(node.translation.as_list())


# ----------------------------------------------------------------------------
#  Building
# ----------------------------------------------------------------------------

def rebuilt(data, collision: list, parts: list, shapes: list, frame: tuple) -> bytes:
    """The model `data` with its shapes replaced by those of `parts`: `shapes[i]` are part i's, posed as `resting` says,
    and `frame` poses the parts' space. Its `collision` must come out as it went in.
    """
    root = data.roots[0]
    scabbard = scabbard_node(root)
    _clear(root)
    nodes, picked = {}, []
    for part, own in zip(parts, shapes):
        if part.opening:
            own_pose = pose(part.place, part.rotation)
            nodes[part.name] = _node(part.name.encode(), own_pose if part.parent in nodes else onto(frame, own_pose))
            nodes.get(part.parent, root).add_child(nodes[part.name])
        if part.role == PICKED:
            picked = own
            continue
        holder = nodes.get(part.name) or nodes.get(part.parent) or (scabbard if part.role == SCABBARD else root)
        for shape in own:
            holder.add_child(shape)
    if picked:
        _switch(root, picked)
    if nodes:
        _animate(root, parts, nodes, frame)
    out = nif_bytes(data)
    if _collision_alone(out) != collision:
        raise ValueError('its collision came out changed')
    return out


def _collision_alone(raw: bytes) -> list:
    """The collision of the model `raw` numbered as in one without animation, whose blocks would come before it."""
    data = read_nif(raw)
    data.roots[0].controller = None
    return collision_blocks(nif_bytes(data))


def resting(root, parts: list, part: Part, frame: tuple) -> tuple:
    """The pose that carries `part`'s own points into the space of the node its shapes will hang on."""
    if part.opening:
        return np.eye(3), np.zeros(3)
    if any(p.name == part.parent and p.opening for p in parts if part.parent):
        return pose(part.place, part.rotation)
    placed = onto(frame, world(parts, part))
    if part.role != SCABBARD:
        return placed
    outer = _pose_below(root, scabbard_node(root))
    if outer is None:
        raise ValueError('it has no scabbard node')
    back = np.linalg.inv(outer[0])
    return back @ placed[0], back @ (placed[1] - outer[1])


def scabbard_node(root):
    """The node below `root` that holds the scabbard, None without one."""
    return next((n for n in root.tree() if isinstance(n, NifFormat.NiNode) and n.name == SCABBARD_NODE), None)


def _pose_below(node, wanted):
    """The pose of the node `wanted` in the space of `node`, None when it is not below it."""
    for child in node.children:
        if isinstance(child, NifFormat.NiNode):
            below = (np.eye(3), np.zeros(3)) if child is wanted else _pose_below(child, wanted)
            if below:
                return onto(node_pose(child), below)
    return None


def _clear(node) -> None:
    """Take every shape from under `node`."""
    kept = [c for c in node.children if c is not None and not isinstance(c, NifFormat.NiTriShape)]
    for child in kept:
        _clear(child)
    node.set_children(kept)


def _node(name: bytes, frame: tuple, flags: int = MOVING):
    """A node posed by `frame`."""
    node = NifFormat.NiNode()
    node.name, node.flags = name, flags
    matrix, offset = frame
    node.scale = float(np.cbrt(abs(np.linalg.det(matrix))))
    node.translation.x, node.translation.y, node.translation.z = offset.tolist()
    for i, row in enumerate((matrix / node.scale).T.tolist()):
        for j, value in enumerate(row):
            setattr(node.rotation, f'm_{i + 1}_{j + 1}', value)
    return node


def _switch(root, picked: list) -> None:
    """Hang the plant under `root` on a switch the engine turns when it is picked: whole first, then `picked`."""
    switch, still = NifFormat.NiSwitchNode(), (np.eye(3), np.zeros(3))
    switch.name, switch.flags, switch.unknown_flags_1 = root.name, 14, SWITCH
    whole, bare = (_node(b'', still, 14) for _ in range(2))
    whole.set_children([c for c in root.children if c is not None])
    bare.set_children(picked)
    switch.set_children([whole, bare])
    root.set_children([switch])


# ----------------------------------------------------------------------------
#  Opening and closing
# ----------------------------------------------------------------------------


def _animate(root, parts: list, nodes: dict, frame: tuple) -> None:
    """Give `root` the sequences Open and Close that move `nodes` as the parts' openings say."""
    flags = next((e for e in root.extra_data_list if isinstance(e, NifFormat.BSXFlags)), None)
    if flags is None:
        raise ValueError('a container without flags')
    flags.integer_data |= ANIMATED
    moving = [p for p in parts if p.opening]
    targets = [nodes[p.name] for p in moving]
    manager, controller = transform_manager(root, object_palette(targets), targets, LID_CONTROLLER)
    manager.num_controller_sequences = 2
    manager.controller_sequences.update_size()
    for i, (name, phases) in enumerate(((b'Open', OPENS), (b'Close', CLOSES))):
        used = [phases[p.opening.phase] for p in moving]
        first = min(start for start, _ in used)
        length = max(start + span for start, span in used) - first
        sequence = _sequence(name, manager, length, len(moving))
        sequence.target_name = root.name
        for block, part in zip(sequence.controlled_blocks, moving):
            start, span = phases[part.opening.phase]
            block.node_name, block.controller_type, block.controller = part.name.encode(), b'NiTransformController', controller
            outer = None if part.parent in nodes else frame
            block.interpolator = _movement(part, outer, name == b'Close', (start - first, span, length))
        manager.controller_sequences[i] = sequence


def _sequence(name: bytes, manager, length: float, blocks: int):
    """An empty sequence of `length` seconds for `blocks` moving nodes, which stops at its end."""
    sequence = NifFormat.NiControllerSequence()
    sequence.name, sequence.cycle_type, sequence.frequency, sequence.weight = name, CLAMP, 1.0, 1.0
    sequence.start_time, sequence.stop_time = 0.0, length
    sequence.manager, sequence.text_keys = manager, start_end_keys(length)
    sequence.num_controlled_blocks = blocks
    sequence.controlled_blocks.update_size()
    return sequence


def _posed(part: Part, outer, amount: float) -> tuple:
    """The pose of a moving part opened by `amount` of 0 to 1, seen from outside `outer` when it has one."""
    rest = np.array((part.place, part.rotation))
    end = np.array((part.opening.place or part.place, part.opening.rotation or part.rotation))
    own = pose(*(rest + amount * (end - rest)))
    return onto(outer, own) if outer else own


def _movement(part: Part, outer, closing: bool, when: tuple):
    """The interpolator that moves `part` between closed and open, `when` = (start, how long, the sequence's length)."""
    start, span, length = when
    steps = np.linspace(0, 1, KEYS)
    keys = {0.0: 0.0} | {round(float(start + s * span), 4): float(s * s * (3 - 2 * s)) for s in steps} | {round(length, 4): 1.0}
    data = NifFormat.NiTransformData()
    data.rotation_type, data.num_rotation_keys = LINEAR, len(keys)
    data.quaternion_keys.update_size()
    data.translations.interpolation, data.translations.num_keys = LINEAR, len(keys)
    data.translations.keys.update_size()
    for turn, move, (time, amount) in zip(data.quaternion_keys, data.translations.keys, keys.items()):
        matrix, offset = _posed(part, outer, 1 - amount if closing else amount)
        turn.time = move.time = time
        turn.value.w, turn.value.x, turn.value.y, turn.value.z = quaternion(matrix)
        move.value.x, move.value.y, move.value.z = offset.tolist()
    out = NifFormat.NiTransformInterpolator()
    matrix, offset = _posed(part, outer, 0.0)
    out.data, out.scale = data, float(np.cbrt(abs(np.linalg.det(matrix))))
    out.translation.x, out.translation.y, out.translation.z = offset.tolist()
    out.rotation.w, out.rotation.x, out.rotation.y, out.rotation.z = quaternion(matrix)
    return out


def quaternion(matrix: np.ndarray) -> list:
    """[w, x, y, z], w not negative, of a rotation matrix on column vectors, its scale dropped."""
    m = matrix / np.cbrt(abs(np.linalg.det(matrix)))
    k = np.array(((m[0, 0] + m[1, 1] + m[2, 2], 0, 0, 0),
                  (m[2, 1] - m[1, 2], m[0, 0] - m[1, 1] - m[2, 2], 0, 0),
                  (m[0, 2] - m[2, 0], m[1, 0] + m[0, 1], m[1, 1] - m[0, 0] - m[2, 2], 0),
                  (m[1, 0] - m[0, 1], m[2, 0] + m[0, 2], m[2, 1] + m[1, 2], m[2, 2] - m[0, 0] - m[1, 1])))
    q = np.linalg.eigh(k)[1][:, -1]
    return (q if q[0] >= 0 else -q).tolist()
