"""Morrowind legacy particle emitters -> Oblivion-shaped NiParticleSystem.

Morrowind predates the NiPSys* vocabulary: an emitter is a NiParticles
subclass (NiRotatingParticles / NiAutoNormalParticles) whose emission is
driven by a NiParticleSystemController and whose affectors hang off that
controller's `particle_extra` chain.  Skyrim has no RTTI for any of those
types, so the whole file is rejected and renders as the missing-model red
triangle.

Upgrading to NiParticleSystem here, during the Morrowind pre-pass, lets the
normal Oblivion path in `particles.py` finish the job unchanged.

See: docs/commentary/asset_convert_nif.md#morrowind-particle-systems
"""

import math

import numpy as np

from asset_convert.nif.nifcore import NifFormat

from asset_convert.nif.morphs import bool_key_data
from asset_convert.nif.nif_flags import NIF_FLAGS

#: The legacy NiParticles subclasses Morrowind emits with.
LEGACY_EMITTERS = ('NiRotatingParticles', 'NiAutoNormalParticles')

#: Controllers that drive a legacy emitter (NiBSPArrayController is a subclass).
_LEGACY_CTLRS = ('NiParticleSystemController', 'NiBSPArrayController')

#: Active | Compute Scaled Time, the flags vanilla puts on every psys controller.
_PSYS_CTRL_FLAGS = 0x48

#: NiTimeController cycle type (loop / reverse / clamp), copied from the source controller.
_CYCLE_TYPE_BITS = 0x6

#: The update controller adds the loop bit; 0x4c on all 31 vanilla ones sampled.
_UPDATE_CTRL_FLAGS = 0x4c

#: Smallest particle pool Skyrim will allocate into.
_MIN_POOL = 75

#: NiBSPArrayController flag: emit at the emitter's vertices, not its nodes (OpenMW BSPArrayController_AtVertex).
_ARRAY_AT_VERTEX = 0x10
#: The hidden shape along a bone's segments: its name, half width, and the shortest segment worth one.
_SEGMENT_NAME, _SLIVER_WIDTH, _MIN_SEGMENT = b'EmitterSegments', 0.05, 0.01
#: NiPSysMeshEmitter VelocityType and EmitFrom (nif.xml): along the mesh normals, anywhere on a face.
_USE_NORMALS, _FACE_SURFACE = 0, 3
#: Emitter meshes one model may name: the engine lists them in a 100-entry stack array it never checks.
_MAX_EMITTER_MESHES = 100
#: Geometry keep flags of an emitter's mesh: positions, normals and indices stay readable once uploaded.
_KEEP_FOR_EMITTER = 51

#: Emission volume for a point emitter; Morrowind emits from the node origin.
_POINT_EMITTER_EXTENT = 0.0


def _legacy_controller(node):
    """The NiParticleSystemController driving `node`, or None."""
    ctrl = node.controller
    while ctrl is not None:
        if type(ctrl).__name__ in _LEGACY_CTLRS:
            return ctrl
        ctrl = getattr(ctrl, 'next_controller', None)
    return None


def _extra_chain(ctrl):
    """Every affector on the controller's `particle_extra` linked list."""
    out = []
    node = getattr(ctrl, 'particle_extra', None)
    while node is not None and node not in out:
        out.append(node)
        node = getattr(node, 'next_modifier', None)
    return out


def _grow_fade_from(extra):
    """A NiPSysGrowFadeModifier carrying the legacy grow/fade seconds."""
    mod = NifFormat.NiPSysGrowFadeModifier()
    mod.grow_time = extra.grow
    mod.fade_time = extra.fade
    mod.base_scale = 1.0
    return mod


def _gravity_from(extra, frame):
    """A NiPSysGravityModifier carrying the legacy NiGravity force.

    FieldType and ForceType share their values -- wind/planar 0, point/
    spherical 1 -- so `type` passes straight through.  PyFFI's older nif.xml
    names NiGravity's leading Decay float `unknown_float_1`.  `frame` is the
    emitter NiNode: the field is a Ptr to NiNode, and all 40 vanilla gravity
    modifiers sampled carry one.
    """
    mod = NifFormat.NiPSysGravityModifier()
    mod.strength = extra.force
    mod.force_type = extra.type
    mod.gravity_axis.x = extra.direction.x
    mod.gravity_axis.y = extra.direction.y
    mod.gravity_axis.z = extra.direction.z
    mod.decay = extra.unknown_float_1
    mod.turbulence = 0.0
    mod.turbulence_scale = 1.0
    mod.gravity_object = frame
    return mod


def _color_from(extra=None):
    """A NiPSysColorModifier on the legacy color curve; none means neutral."""
    mod = NifFormat.NiPSysColorModifier()
    mod.data = getattr(extra, 'color_data', None)
    return mod


def _translate_extra(extra, frame):
    """The Skyrim modifier a legacy affector becomes, or None when unmapped."""
    name = type(extra).__name__
    if name == 'NiParticleGrowFade':
        return _grow_fade_from(extra)
    if name == 'NiGravity':
        return _gravity_from(extra, frame)
    if name == 'NiParticleRotation':
        return NifFormat.NiPSysRotationModifier()
    if name == 'NiParticleColorModifier':
        return _color_from(extra)
    return None


def _emission_frame(ctrl, node, parents):
    """The NiNode whose transform orients the emission cone.

    The controller's `emitter` is a Ptr to NiNode, but 12 of the 298 in the
    corpus point at the particle block ITSELF (self-emitting) -- which becomes
    a NiParticleSystem, not a NiNode. Those fall back to the block's parent.
    """
    target = ctrl.emitter
    if isinstance(target, NifFormat.NiNode):
        return target
    return parents.get(id(node))


def _emits_along_nodes(ctrl) -> bool:
    """Whether the controller spreads its particles over the emitter's descendant nodes."""
    return isinstance(ctrl, NifFormat.NiBSPArrayController) and not int(ctrl.flags) & _ARRAY_AT_VERTEX


def _segment_ends(frame) -> list:
    """(bone, the positions of its child bones) for each bone under `frame` with a child bone away from it."""
    found = []
    for node in frame.tree():
        if isinstance(node, NifFormat.NiNode):
            ends = [(c.translation.x, c.translation.y, c.translation.z)
                    for c in node.children if isinstance(c, NifFormat.NiNode)]
            found.append((node, [e for e in ends if max(map(abs, e)) > _MIN_SEGMENT]))
    return [(node, ends) for node, ends in found if ends]


def _segment_meshes(frame, axis: tuple) -> list:
    """The hidden shapes lying along every bone segment under `frame`, one on each parent bone, made on first use."""
    return [next((c for c in node.children if c is not None and c.name == _SEGMENT_NAME), None)
            or _add_segments(node, ends, axis) for node, ends in _segment_ends(frame)]


def _add_segments(node, ends: list, axis: tuple):
    """A hidden shape on `node`: one sliver from its origin to each point of `ends`, its normals all `axis`."""
    data = NifFormat.NiTriShapeData()
    data.num_vertices, data.has_vertices, data.has_normals = 4 * len(ends), True, True
    data.keep_flags = _KEEP_FOR_EMITTER
    data.vertices.update_size()
    data.normals.update_size()
    for normal in data.normals:
        normal.x, normal.y, normal.z = axis
    data.num_triangles, data.num_triangle_points, data.has_triangles = 2 * len(ends), 6 * len(ends), True
    data.triangles.update_size()
    for i, end in enumerate(ends):
        side = np.cross(end, np.eye(3)[int(np.argmin(np.abs(end)))])
        side *= _SLIVER_WIDTH / np.linalg.norm(side)
        for j, point in enumerate((-side, side, end - side, end + side)):
            vertex = data.vertices[4 * i + j]
            vertex.x, vertex.y, vertex.z = map(float, point)
        for j, corners in enumerate(((0, 1, 2), (1, 3, 2))):
            triangle = data.triangles[2 * i + j]
            triangle.v_1, triangle.v_2, triangle.v_3 = (4 * i + c for c in corners)
    data.update_center_radius()
    shape = NifFormat.NiTriShape()
    shape.name, shape.flags, shape.scale, shape.data = _SEGMENT_NAME, NIF_FLAGS | 1, 1.0, data
    shape.rotation.set_identity()
    node.add_child(shape)
    return shape


def _mesh_emitter(meshes: list):
    """A NiPSysMeshEmitter over the surface of `meshes`, thrown along their normals as every vanilla one is."""
    emitter = NifFormat.NiPSysMeshEmitter()
    emitter.num_emitter_meshes = len(meshes)
    emitter.emitter_meshes.update_size()
    for i, mesh in enumerate(meshes):
        emitter.emitter_meshes[i] = mesh
    emitter.initial_velocity_type, emitter.emission_type = _USE_NORMALS, _FACE_SURFACE
    emitter.emission_axis.x = 1.0
    return emitter


def _throw_axis(ctrl) -> tuple:
    """The direction the controller throws its particles, from its declination and planar angle."""
    down, around = float(ctrl.vertical_direction), float(ctrl.horizontal_direction)
    return math.sin(down) * math.cos(around), math.sin(down) * math.sin(around), math.cos(down)


def emitter_from(ctrl, frame, room: int = 100):
    """An emitter carrying the controller's authored emission cone: at one point, or along the bones under `frame`.

    Morrowind's controller holds the rate, speed, life and cone half-angles
    directly; `frame` is the node whose transform orients the cone, `room` how
    many more emitter meshes the file may hold.
    See: docs/commentary/asset_convert_nif.md#morrowind-array-emitter
    """
    along = _emits_along_nodes(ctrl) and frame is not None and len(_segment_ends(frame)) <= room
    segments = _segment_meshes(frame, _throw_axis(ctrl)) if along else []
    emitter = _mesh_emitter(segments) if segments else NifFormat.NiPSysBoxEmitter()
    emitter.speed = ctrl.speed
    emitter.speed_variation = ctrl.speed_random
    emitter.declination = ctrl.vertical_direction
    emitter.declination_variation = ctrl.vertical_angle
    emitter.planar_angle = ctrl.horizontal_direction
    emitter.planar_angle_variation = ctrl.horizontal_angle
    emitter.life_span = ctrl.lifetime
    emitter.life_span_variation = ctrl.lifetime_random
    if not segments:
        emitter.emitter_object = frame
        emitter.width = emitter.height = emitter.depth = _POINT_EMITTER_EXTENT
    emitter.initial_radius = ctrl.size
    emitter.initial_color.r = emitter.initial_color.g = 1.0
    emitter.initial_color.b = emitter.initial_color.a = 1.0
    return emitter


def _emit_active(lo, hi, on, off):
    """Emitter-active interpolator: true while the cycle time is in [on, off).

    See: docs/commentary/asset_convert_nif.md#morrowind-emit-window
    """
    active = NifFormat.NiBoolInterpolator()
    active.bool_value = True
    if on <= lo and off >= hi:
        return active
    toggles = [t for t in (on, off) if lo < t < hi]
    active.data, first = bool_key_data(on <= lo < off, toggles)
    active.bool_value = bool(first)
    return active


def _emitter_ctlr(ctrl, emitter, psys):
    """The NiPSysEmitterCtlr that carries the authored birth rate and cycle.

    `target` is NOT optional: the engine loads it unconditionally and walks
    it, so a null there is an access violation the moment the system updates.
    See: docs/commentary/asset_convert_nif.md#morrowind-emit-window
    """
    shift = max(0.0, -ctrl.start_time)
    ectlr = NifFormat.NiPSysEmitterCtlr()
    ectlr.flags = _PSYS_CTRL_FLAGS | (ctrl.flags & _CYCLE_TYPE_BITS)
    ectlr.frequency = ctrl.frequency
    ectlr.start_time = ctrl.start_time + shift
    ectlr.stop_time = ctrl.stop_time + shift
    ectlr.modifier_name = emitter.name
    ectlr.target = psys
    interp = NifFormat.NiFloatInterpolator()
    interp.float_value = ctrl.emit_rate
    ectlr.interpolator = interp
    ectlr.visibility_interpolator = _emit_active(
        ectlr.start_time, ectlr.stop_time,
        ctrl.emit_start_time + shift, ctrl.emit_stop_time + shift)
    return ectlr


def _build_modifiers(ctrl, frame, room: int):
    """The Skyrim modifier chain for one legacy emitter, before ordering."""
    emitter = emitter_from(ctrl, frame, room)
    mods = [NifFormat.NiPSysAgeDeathModifier(), emitter]
    for extra in _extra_chain(ctrl):
        translated = _translate_extra(extra, frame)
        if translated is not None:
            mods.append(translated)
    if not any(isinstance(m, NifFormat.NiPSysColorModifier) for m in mods):
        mods.append(_color_from())
    mods.append(NifFormat.NiPSysPositionModifier())
    mods.append(NifFormat.NiPSysBoundUpdateModifier())
    return mods, emitter


def _stamp(mods, psys):
    """Give every modifier the name/target/active fields NiPSysModifier needs."""
    for i, mod in enumerate(mods):
        mod.name = ('%s:%d' % (type(mod).__name__, i)).encode('latin1')
        mod.target = psys
        mod.active = True


def _psys_data(legacy_data):
    """A NiPSysData sized from the legacy particle pool."""
    data = NifFormat.NiPSysData()
    data.bs_max_vertices = max(getattr(legacy_data, 'num_vertices', 0),
                               _MIN_POOL)
    data.has_vertices = True
    data.has_normals = False
    return data


def _copy_avobject(psys, node):
    """Carry the emitter's name, hidden bit, transform and properties onto the new block."""
    psys.name = node.name
    psys.flags = NIF_FLAGS | (int(node.flags) & 1)
    psys.translation = node.translation
    psys.rotation = node.rotation
    psys.scale = node.scale
    psys.num_properties = node.num_properties
    psys.properties.update_size()
    for i, prop in enumerate(node.properties):
        psys.properties[i] = prop


def _as_particle_system(node, parents, room: int):
    """The NiParticleSystem a legacy emitter becomes, or None when undrivable; a hidden one gets no bone meshes."""
    ctrl = _legacy_controller(node)
    if ctrl is None:
        return None
    psys = NifFormat.NiParticleSystem()
    _copy_avobject(psys, node)
    psys.data = _psys_data(node.data)

    mods, emitter = _build_modifiers(ctrl, _emission_frame(ctrl, node, parents),
                                     0 if int(node.flags) & 1 else room)
    _stamp(mods, psys)
    psys.num_modifiers = len(mods)
    psys.modifiers.update_size()
    for i, mod in enumerate(mods):
        psys.modifiers[i] = mod

    ectlr = _emitter_ctlr(ctrl, emitter, psys)
    update = NifFormat.NiPSysUpdateCtlr()
    update.flags = _UPDATE_CTRL_FLAGS
    update.frequency = ctrl.frequency
    update.target = psys
    ectlr.next_controller = update
    psys.controller = ectlr
    return psys


def upgrade_legacy_particles(data, stats=None) -> int:
    """Rewrite every legacy particle emitter as a NiParticleSystem.

    Returns how many were upgraded.  An emitter with no controller carries no
    emission and is left alone for the geometry walk to handle.
    See: docs/commentary/asset_convert_nif.md#morrowind-particle-systems
    """
    parents = {id(child): block for block in data.blocks
               for child in (getattr(block, 'children', None) or [])
               if child is not None and isinstance(block, NifFormat.NiNode)}
    replaced, room = {}, _MAX_EMITTER_MESHES
    for block in data.blocks:
        if type(block).__name__ not in LEGACY_EMITTERS:
            continue
        psys = _as_particle_system(block, parents, room)
        if psys is not None:
            replaced[id(block)] = (block, psys)
            room -= sum(m.num_emitter_meshes for m in psys.modifiers if isinstance(m, NifFormat.NiPSysMeshEmitter))
    if not replaced:
        return 0
    holders = list(data.blocks) + [new for _, new in replaced.values()]
    for old, new in replaced.values():
        for holder in holders:
            holder.replace_global_node(old, new)
        data.roots = [new if r is old else r for r in data.roots]
    if stats is not None:
        stats['mw_psys_upgraded'] = (stats.get('mw_psys_upgraded', 0)
                                     + len(replaced))
    return len(replaced)
