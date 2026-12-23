"""NiControllerSequence conversion: the animation half of a NIF.

Oblivion drives in-NIF animation through a NiControllerManager holding named
sequences; Skyrim keeps the same structure but accepts a much narrower set of
controller types and stores its strings differently.  Everything that reads or
rewrites a sequence lives here.

See: docs/commentary/asset_convert_nif.md#nif-controller-sequences
"""

import math

from asset_convert.nif.nifcore import NifFormat
from asset_convert.nif.nif_flags import (TT_SCALE_U, TT_SCALE_V,
                                         TT_TRANSLATE_U,
                                         TT_TRANSLATE_V)
from asset_convert.nif.uv_transform import (OFFSET_OP_OF_SCALE,
                                            affine_interpolator,
                                            scale_offset_affine, target_map,
                                            translate_affine)

#: Types vanilla ships in a controlled block. See: docs/commentary/asset_convert_nif.md#sequence-controller-retargeting
_VANILLA_SEQ_CONTROLLERS = frozenset({
    'BSEffectShaderPropertyFloatController',
    'BSEffectShaderPropertyColorController',
    'BSLightingShaderPropertyFloatController',
    'BSLightingShaderPropertyColorController',
    'BSNiAlphaPropertyTestRefController',
    'BSFrustumFOVController',
    'BSLagBoneController',
    'BSProceduralLightningController',
    'BSPSysMultiTargetEmitterCtlr',
    'NiControllerManager',
    'NiMultiTargetTransformController',
    'NiTransformController',
    'NiVisController',
    'NiFloatExtraDataController',
    'NiBSBoneLODController',
    'NiPSysUpdateCtlr',
    'NiPSysEmitterCtlr',
    'NiPSysModifierActiveCtlr',
    'NiPSysEmitterSpeedCtlr',
    'NiPSysGravityStrengthCtlr',
    'NiPSysEmitterInitialRadiusCtlr',
    'NiPSysEmitterLifeSpanCtlr',
    'NiPSysEmitterPlanarAngleCtlr',
    'NiPSysEmitterDeclinationCtlr',
    'NiPSysInitialRotSpeedCtlr',
})

#: operation -> (lighting float var, effect float var); TT_ROTATE has no Skyrim equivalent and is dropped.
TEX_TRANSFORM_VARS = {
    TT_TRANSLATE_U: (20, 6),
    TT_TRANSLATE_V: (22, 8),
    TT_SCALE_U: (21, 7),
    TT_SCALE_V: (23, 9),
}

#: NiMaterialColorController.target_color 3 = TC_SELF_ILLUM, the only channel with a Skyrim analogue.
MATERIAL_COLOR_EMISSIVE = 3

#: NiTimeController flags of a sequence-driven controller: active, clamp, compute scaled time.
MANAGED_CONTROLLER_FLAGS = 0x4C

#: NiMultiTargetTransformController flags on all 157 vanilla animated door/activator meshes.
VANILLA_MTTC_FLAGS = 0x6C

#: Emissive color-controller type, (lighting, effect). See: docs/commentary/asset_convert_shader.md#ob-enums
_SHADER_COLOR_EMISSIVE = (1, 0)

#: Opacity float-controller variable, (lighting, effect). See: docs/commentary/asset_convert_shader.md#ob-enums
_SHADER_ALPHA_VAR = (12, 5)

#: Group names a script can `playgroup`. See: docs/commentary/asset_convert_nif.md#script-driven-sequence-names
SCRIPT_DRIVEN_SEQUENCES = frozenset((
    'forward', 'backward', 'fastforward', 'fastbackward',
    'left', 'right', 'equip', 'unequip', 'specialidle', 'stagger',
))

#: Suffix of a group's held last frame. See: docs/commentary/asset_convert_animation.md#held-end-poses
END_POSE_SUFFIX = 'EndPose'

#: Vanilla's self-playing pair. See: docs/commentary/asset_convert_nif.md#autoplay-ambient-sequences
AUTOPLAY_SEQUENCE = 'AutoPlay'
AUTOLOOP_SEQUENCE = 'AutoLoop'

#: Name suffixes of a looping sequence's own lead-in and lead-out, played once around its loop.
INTRO_SUFFIX = ' Intro'
OUTRO_SUFFIX = ' Outro'

#: nif.xml CycleType LOOP.
CYCLE_LOOP = 0
#: nif.xml CycleType CLAMP (1 is REVERSE).
CYCLE_CLAMP = 2

#: Oblivion names meaning "ambient, plays by itself"; script-driven names keep theirs.
_AMBIENT_SEQUENCES = frozenset(('idle',))


def _drop_mttc_target(mgr, node_name: bytes) -> int:
    """Remove `node_name` from every NiMultiTargetTransformController's targets.

    The extra-target list is POSITIONAL -- the engine pairs slot N with the
    NiControllerSequence entry that drives it -- so a target whose entry has
    been removed leaves a null interpolator that
    BGSGamebryoSequenceGenerator dereferences when the object animates.
    Whenever a controlled block goes, its target must go with it.

    Returns the number of slots removed (for stats/tests).
    """
    removed = 0
    for ctrl in _iter_controllers(mgr):
        if not isinstance(ctrl, NifFormat.NiMultiTargetTransformController):
            continue
        targets = list(getattr(ctrl, 'extra_targets', None) or ())
        kept = [t for t in targets
                if t is None
                or bytes(getattr(t, 'name', b'') or b'') != node_name]
        if len(kept) == len(targets):
            continue
        removed += len(targets) - len(kept)
        ctrl.num_extra_targets = len(kept)
        ctrl.extra_targets.update_size()
        for i, t in enumerate(kept):
            ctrl.extra_targets[i] = t
    return removed


def _iter_controllers(mgr):
    """Every controller reachable from a NiControllerManager."""
    ctrl = getattr(mgr, 'next_controller', None)
    while ctrl is not None:
        yield ctrl
        ctrl = getattr(ctrl, 'next_controller', None)
    for seq in (getattr(mgr, 'controller_sequences', None) or ()):
        for cb in (getattr(seq, 'controlled_blocks', None) or ()):
            c = getattr(cb, 'controller', None)
            if c is not None:
                yield c


#: Gamebryo's "this channel has no value" sentinel.
_NO_VALUE = -3.4028234663852886e+38


def _find_named_node(root, name):
    """The first node under `root` called `name` that carries a transform."""
    for b in root.tree():
        nm = getattr(b, 'name', None)
        if nm is not None and bytes(nm) == name and hasattr(b, 'translation'):
            return b
    return None


def _authored_pose(node):
    """(translation, moved, rotation-is-identity) for a node's authored pose."""
    t = node.translation
    m = node.rotation
    trace = m.m_11 + m.m_22 + m.m_33
    cos = max(-1.0, min(1.0, (trace - 1.0) / 2.0))
    rot_identity = math.degrees(math.acos(cos)) < 0.1
    root_t = (t.x, t.y, t.z)
    return root_t, max(abs(v) for v in root_t) >= 0.05, rot_identity


def _nonaccum_transform(seq, na_name, resolve_name):
    """(first translation, whether a rotation is animated) for NonAccum."""
    for cb in seq.controlled_blocks:
        nm = resolve_name(cb, seq, 'node_name')
        nm = nm.encode('latin-1') if isinstance(nm, str) else bytes(nm or b'')
        if nm != na_name:
            continue
        it = cb.interpolator
        if it is None or not hasattr(it, 'rotation'):
            continue
        d = getattr(it, 'data', None)
        na_t = None
        if d is not None and d.translations.num_keys:
            k = d.translations.keys[0].value
            na_t = (k.x, k.y, k.z)
        elif it.translation.x > _NO_VALUE:
            na_t = (it.translation.x, it.translation.y, it.translation.z)
        animated = bool(
            d is not None and (getattr(d, 'num_rotation_keys', 0)
                               or any(g.num_keys for g in d.xyz_rotations)))
        if not animated and it.rotation.w > _NO_VALUE:
            animated = True
        return na_t, animated
    return None, False


def _accum_root_mode(seq, root, resolve_name):
    """How the sequence's accum-root controlled block must be converted.

    'transferred' when the node's real transform lives on its NonAccum child,
    so playing the exporter's identity pose is correct and the entry must be
    left as authored; 'orphan' when nothing carries it, so every channel is
    sentinelled; None when there is no accum root or its pose is identity.
    See: docs/commentary/asset_convert_nif.md#accum-root-classification
    """
    accum = getattr(seq, 'target_name', b'') or b''
    if isinstance(accum, str):
        accum = accum.encode('latin-1')
    accum = bytes(accum)
    if not accum:
        return None
    anode = _find_named_node(root, accum)
    if anode is None:
        return None

    root_t, root_moved, rot_identity = _authored_pose(anode)
    if not root_moved and rot_identity:
        return None

    na_t, na_rot_animated = _nonaccum_transform(
        seq, accum + b' NonAccum', resolve_name)
    if root_moved:
        if (na_t is not None
                and max(abs(a - b) for a, b in zip(na_t, root_t)) < 1.0):
            return 'transferred'
        return 'orphan'
    return 'transferred' if na_rot_animated else 'orphan'


def _property_ctrl_index(root):
    """id(property controller) -> [geometry names wearing that property].

    Built once per manager (one tree walk), looked up per entry.
    See: docs/commentary/asset_convert_nif.md#shared-property-fan-out
    """
    index = {}
    for blk in root.tree():
        if not hasattr(blk, 'properties') or not hasattr(blk, 'data'):
            continue
        nm = bytes(getattr(blk, 'name', b'') or b'')
        if not nm:
            continue
        for prop in blk.properties or ():
            if prop is None:
                continue
            c = getattr(prop, 'controller', None)
            while c is not None:
                lst = index.setdefault(id(c), [])
                if nm not in lst:
                    lst.append(nm)
                c = getattr(c, 'next_controller', None)
    return index


def _shapes_sharing_property_ctrl(index, src_ctrl, own_name):
    """Names of the OTHER geometries whose Oblivion property carries *src_ctrl*."""
    return [nm for nm in index.get(id(src_ctrl), ()) if nm != own_name]


#: Controlled-block string offsets, reset to -1 on a synthesized entry.
CB_OFFSETS = ('node_name_offset', 'property_type_offset',
              'controller_type_offset', 'variable_1_offset',
              'variable_2_offset')

#: Private markers match_seq_shader_types reads back off a converted controller.
_CTRL_RESTAMP_MARKERS = ('_tt_operation', '_alpha_ctrl', '_is_color_ctrl')


def _entry_signature(cb):
    """(node name, controller class, variable, color) identifying an entry."""
    return (bytes(cb.node_name or b''), cb.controller.__class__.__name__,
            getattr(cb.controller, 'type_of_controlled_variable', None),
            getattr(cb.controller, 'type_of_controlled_color', None))


def shallow_clone(block):
    """A same-class copy of a pyffi block, field by declared field."""
    out = block.__class__()
    for m in block._get_names():
        try:
            setattr(out, m, getattr(block, m))
        except Exception:
            pass
    return out


def _clone_sibling_controller(src_ctrl):
    """A per-shape copy of a converted controller, key data shared."""
    c2 = shallow_clone(src_ctrl)
    for priv in _CTRL_RESTAMP_MARKERS:
        if hasattr(src_ctrl, priv):
            setattr(c2, priv, getattr(src_ctrl, priv))
    c2.next_controller = None
    c2.target = None
    return c2


def append_sibling_entry(seq, src_cb, sib):
    """Append and return a controlled block driving `sib` the way `src_cb` drives its own."""
    seq.num_controlled_blocks += 1
    seq.controlled_blocks.update_size()
    cb = seq.controlled_blocks[seq.num_controlled_blocks - 1]
    for m in src_cb._get_names():
        setattr(cb, m, getattr(src_cb, m))
    cb.node_name = sib
    for off in CB_OFFSETS:
        if hasattr(cb, off):
            try:
                setattr(cb, off, -1)
            except Exception:
                pass
    c2 = _clone_sibling_controller(src_cb.controller)
    if src_cb.interpolator is not None:
        i2 = shallow_clone(src_cb.interpolator)
        c2.interpolator = i2
        cb.interpolator = i2
    cb.controller = c2
    return cb


def _append_uv_companions(seq, ctx):
    """Give each center-scaled UV scale entry the offset entry its scale moves.

    Shapes sharing the source entry's property get the companion as well; an
    axis whose translate is animated too keeps that curve alone.
    See: docs/commentary/asset_convert_shader.md#texture-transform
    """
    animated = {(ctx['resolve'](cb, seq, 'node_name'),
                 getattr(cb.controller, '_tt_operation', None))
                for cb in seq.controlled_blocks}
    for src_cb, name in ctx['uv_companions']:
        op = OFFSET_OP_OF_SCALE[src_cb.controller._tt_operation]
        if (name, op) in animated:
            continue
        cb = append_sibling_entry(seq, src_cb, name)
        ctrl = cb.controller
        ctrl._tt_operation = op
        ctrl.type_of_controlled_variable = TEX_TRANSFORM_VARS[op][0]
        ctrl.interpolator = cb.interpolator = affine_interpolator(
            src_cb.interpolator, *src_cb.controller._uv_offset_affine)
        ctx['shared_extras'] += [(cb, sib) for src, sib in ctx['shared_extras']
                                 if src is src_cb]


def _fan_out_shared_entries(seq, extras):
    """Append one controlled block per (source entry, sibling name) pair.

    See: docs/commentary/asset_convert_nif.md#shared-property-fan-out
    """
    if not extras:
        return 0
    have = {_entry_signature(cb) for cb in seq.controlled_blocks}
    added = 0
    for src_cb, sib in extras:
        sc = src_cb.controller
        sig = (sib, sc.__class__.__name__,
               getattr(sc, 'type_of_controlled_variable', None),
               getattr(sc, 'type_of_controlled_color', None))
        if sig in have:
            continue
        have.add(sig)
        append_sibling_entry(seq, src_cb, sib)
        added += 1
    return added


def _apply_rotation(m, quat):
    """Write quaternion (w,x,y,z) into a pyffi Matrix33 (row-vector layout)."""
    w, x, y, z = quat
    m.m_11 = 1 - 2 * (y * y + z * z)
    m.m_21 = 2 * (x * y - z * w)
    m.m_31 = 2 * (x * z + y * w)
    m.m_12 = 2 * (x * y + z * w)
    m.m_22 = 1 - 2 * (x * x + z * z)
    m.m_32 = 2 * (y * z - x * w)
    m.m_13 = 2 * (x * z - y * w)
    m.m_23 = 2 * (y * z + x * w)
    m.m_33 = 1 - 2 * (x * x + y * y)


def _bake_accum_root_pose(root, quat):
    """Pose the root as the dropped accum entry did; its authored rotation moves to NonAccum.

    The exporter stores the real pose as NonAccum's frame 0, so NonAccum's rest
    must carry it too, or a sequence that never plays leaves the mesh unrotated.
    See: docs/commentary/asset_convert_nif.md#accum-root-classification
    """
    na = _find_named_node(root, bytes(root.name) + b' NonAccum')
    if na is None:
        return
    authored = root.rotation.get_copy()
    _apply_rotation(root.rotation, quat)
    delta = authored * root.rotation.get_transpose()
    na.rotation = na.rotation * delta
    na.translation = na.translation * delta


def _rotation_keyed(interp):
    """Does the interpolator's data hold a rotation key, in either key form?

    Without one the pose rotation is what plays, whatever the other channels key.
    See: docs/commentary/asset_convert_nif.md#accum-root-classification
    """
    d = getattr(interp, 'data', None)
    return d is not None and bool(
        getattr(d, 'num_rotation_keys', 0)
        or any(g.num_keys for g in d.xyz_rotations))


def _dropped_accum_root_pose(root, mgr, resolve_name):
    """Apply the accum-root entry's pose to the root NODE, since the entry dies.

    Only for an entry naming the FILE ROOT, the one the root-name rule drops,
    and only while its rotation is un-keyed: the pose is then what plays.
    See: docs/commentary/asset_convert_nif.md#accum-root-classification
    """
    root_name = bytes(getattr(root, 'name', b'') or b'')
    if not root_name:
        return None
    for seq in mgr.controller_sequences:
        accum = getattr(seq, 'target_name', b'') or b''
        accum = accum.encode('latin-1') if isinstance(accum, str) else bytes(accum)
        if accum != root_name:
            continue
        for cb in seq.controlled_blocks:
            nm = resolve_name(cb, seq, 'node_name')
            nm = nm.encode('latin-1') if isinstance(nm, str) else bytes(nm or b'')
            if nm != accum:
                continue
            it = cb.interpolator
            if (isinstance(it, NifFormat.NiTransformInterpolator) and
                    not _rotation_keyed(it) and it.rotation.w > _NO_VALUE):
                q = it.rotation
                return (float(q.w), float(q.x), float(q.y), float(q.z))
            break
        break
    return None


def _seq_name_resolver(palette):
    """A reader for controlled-block names, palette-aware.

    Names live EITHER in the bytes field OR at an offset into the sequence's
    NiStringPalette; Oblivion NIFs written with a palette leave the bytes
    EMPTY, and reading only those returned '' for every entry.
    See: docs/commentary/asset_convert_nif.md#controlled-block-names
    """
    def resolve(blk, seq, attr):
        """The named string off a controlled block, bytes field or palette."""
        val = getattr(blk, attr, b'')
        if isinstance(val, bytes) and val:
            return val
        if isinstance(val, int) and val and palette is not None:
            try:
                return palette.get_string(val)
            except Exception:
                pass
        return palette_lookup(
            palette_bytes(getattr(seq, 'string_palette', None)),
            getattr(blk, attr + '_offset', None))
    return resolve


def _shader_float_ctrl(src_ctrl, interp, variable):
    """A Skyrim shader float controller carrying `src_ctrl`'s timing.

    The variable is provisionally the Lighting one.
    See: docs/commentary/asset_convert_shader.md#shader-float-controller-flags
    """
    new = NifFormat.BSLightingShaderPropertyFloatController()
    new.flags = 0x48 | (int(getattr(src_ctrl, 'flags', 0)) & 0x06)
    new.frequency = getattr(src_ctrl, 'frequency', 1.0) or 1.0
    new.phase = getattr(src_ctrl, 'phase', 0.0)
    new.start_time = src_ctrl.start_time
    new.stop_time = src_ctrl.stop_time
    new.interpolator = interp
    new.type_of_controlled_variable = variable
    return new


def _neutralise_transform(blk, node_name, accum_name, accum_mode):
    """Sentinel a dataless NiTransformInterpolator instead of dropping it.

    Vanilla keeps these and stores -FLT_MAX per channel, which tells the
    engine the channel has no value.  The accum root is the exception both
    ways.
    See: docs/commentary/asset_convert_nif.md#dataless-transform-interpolators
    """
    interp = blk.interpolator
    nn = (node_name.encode('latin-1') if isinstance(node_name, str)
          else bytes(node_name or b''))
    is_accum_root = bool(nn) and nn == accum_name
    if (accum_mode == 'transferred' and bool(nn)
            and (is_accum_root or nn == accum_name + b' NonAccum')):
        return
    if is_accum_root and interp.data is not None:
        d = interp.data
        if (getattr(d, 'num_rotation_keys', 0) == 0
                and d.translations.num_keys == 0
                and d.scales.num_keys == 0
                and all(g.num_keys == 0 for g in d.xyz_rotations)):
            interp.data = None
    if interp.data is None:
        interp.rotation.w = _NO_VALUE
        interp.rotation.x = _NO_VALUE
        interp.rotation.y = _NO_VALUE
        interp.rotation.z = _NO_VALUE
        interp.scale = _NO_VALUE
        if is_accum_root and accum_mode == 'orphan':
            interp.translation.x = _NO_VALUE
            interp.translation.y = _NO_VALUE
            interp.translation.z = _NO_VALUE


def _harvest_morph(node, seq, blk, node_name, resolve):
    """Record what emulate_morphs needs to rebuild this morph as geometry.

    Skyrim has no NiGeomMorpherController RTTI class at all, so the entry
    must go -- but the morph IS the visible effect for a family of meshes.
    See: docs/commentary/asset_convert_nif.md#morph-emulation
    """
    seen = getattr(node, '_morph_cb_seen', None)
    if seen is None:
        seen = node._morph_cb_seen = {}
    k = (id(seq), bytes(node_name))
    ordinal = seen.get(k, 0)
    seen[k] = ordinal + 1
    if getattr(blk.interpolator, 'data', None) is None:
        return
    swaps = getattr(node, '_morph_swaps', None)
    if swaps is None:
        swaps = node._morph_swaps = []
    swaps.append({
        'seq': seq,
        'shape': bytes(node_name),
        'frame': bytes(resolve(blk, seq, 'variable_2') or b''),
        'ordinal': ordinal,
        'interp': blk.interpolator,
        'morpher': blk.controller,
    })


def _convert_color_ctrl(blk):
    """Retarget an emissive NiMaterialColorController; True when converted.

    Deleting it froze the animation at its first key, which for
    se11sheopooffx's Cone01 is emissive black.
    See: docs/commentary/asset_convert_nif.md#sequence-controller-retargeting
    """
    if (int(getattr(blk.controller, 'target_color', -1))
            != MATERIAL_COLOR_EMISSIVE
            or not isinstance(blk.interpolator, NifFormat.NiPoint3Interpolator)):
        return False
    src = blk.controller
    new = NifFormat.BSLightingShaderPropertyColorController()
    new.flags = 0x48 | (int(getattr(src, 'flags', 0)) & 0x06)
    new.frequency = getattr(src, 'frequency', 1.0) or 1.0
    new.phase = getattr(src, 'phase', 0.0)
    new.start_time = src.start_time
    new.stop_time = src.stop_time
    new.type_of_controlled_color = _SHADER_COLOR_EMISSIVE[0]
    new.interpolator = blk.interpolator
    new._is_color_ctrl = True
    blk.controller = new
    blk.controller_type = b'BSLightingShaderPropertyColorController'
    return True


def _convert_tex_transform(blk):
    """Retarget a NiTextureTransformController; True when converted.

    Vanilla ships ZERO of these, and the engine instantiates a controlled
    block's type by NAME, so leaving one rejects the whole NIF.  TT_ROTATE has
    no Skyrim equivalent.  A translate's keys move onto the Skyrim offset; a
    scale records the offset curve its companion entry will carry.
    See: docs/commentary/asset_convert_shader.md#texture-transform
    """
    src = blk.controller
    op = getattr(src, 'operation', None)
    if op not in TEX_TRANSFORM_VARS:
        return False
    desc = target_map(src)
    if op in OFFSET_OP_OF_SCALE:
        offset_ab = scale_offset_affine(desc, op)
    else:
        offset_ab = None
        ab = translate_affine(desc, op)
        if ab is not None:
            blk.interpolator = affine_interpolator(blk.interpolator, *ab)
    new = _shader_float_ctrl(src, blk.interpolator, TEX_TRANSFORM_VARS[op][0])
    new._tt_operation = op
    new._uv_offset_affine = offset_ab
    blk.controller = new
    blk.controller_type = b'BSLightingShaderPropertyFloatController'
    return True


def _convert_alpha_ctrl(blk):
    """Retarget a NiAlphaController onto the shader's Alpha; True if done.

    Dropping it froze the fade and left the surface static.
    See: docs/commentary/asset_convert_nif.md#sequence-controller-retargeting
    """
    if not isinstance(blk.interpolator, NifFormat.NiFloatInterpolator):
        return False
    new = _shader_float_ctrl(blk.controller, blk.interpolator,
                             _SHADER_ALPHA_VAR[0])
    new._alpha_ctrl = True
    blk.controller = new
    blk.controller_type = b'BSLightingShaderPropertyFloatController'
    return True


#: Retargeting handlers, tried in order; each returns True when it converted.
_CTRL_CONVERTERS = (
    (NifFormat.NiMaterialColorController, _convert_color_ctrl),
    (NifFormat.NiTextureTransformController, _convert_tex_transform),
    (NifFormat.NiAlphaController, _convert_alpha_ctrl),
)


def _drop_block(seq, key):
    """Remove controlled block `key`; the loop index does not advance."""
    seq.controlled_blocks.pop(key)
    seq.num_controlled_blocks -= 1


def _handle_block(ctx, seq, key):
    """Convert or drop one controlled block; True when it survived.

    See: docs/commentary/asset_convert_nif.md#sequence-controller-retargeting
    """
    node, mgr, resolve = ctx['node'], ctx['mgr'], ctx['resolve']
    blk = seq.controlled_blocks[key]
    node_name = resolve(blk, seq, 'node_name')

    if not node_name or node_name == ctx['root_name']:
        if node_name:
            _drop_mttc_target(mgr, node_name)
        return False

    if isinstance(blk.interpolator, NifFormat.NiTransformInterpolator):
        _neutralise_transform(blk, node_name, ctx['accum_name'],
                              ctx['accum_mode'])

    if isinstance(blk.controller, NifFormat.NiGeomMorpherController):
        _harvest_morph(node, seq, blk, node_name, resolve)
        return False

    for cls, convert in _CTRL_CONVERTERS:
        if isinstance(blk.controller, cls):
            src_ctrl = blk.controller
            if not convert(blk):
                return False
            if getattr(blk.controller, '_uv_offset_affine', None) is not None:
                ctx['uv_companions'].append((blk, node_name))
            if ctx['prop_index'] is None:
                ctx['prop_index'] = _property_ctrl_index(node)
            for sib in _shapes_sharing_property_ctrl(ctx['prop_index'],
                                                     src_ctrl, node_name):
                ctx['shared_extras'].append((blk, sib))
            return True

    if isinstance(blk.controller, NifFormat.NiFlipController):
        return False

    ctrl_cls = blk.controller.__class__.__name__ if blk.controller else None
    return ctrl_cls is None or ctrl_cls in _VANILLA_SEQ_CONTROLLERS


def process_controller_manager(node, palette):
    """Strip and retarget a NiControllerManager's sequences for Skyrim.

    Resolves node names through the string palette, drops blocks naming the
    root, converts the Oblivion-only controller types vanilla never ships, and
    sentinels dataless transform interpolators.
    See: docs/commentary/asset_convert_nif.md#sequence-controller-retargeting
    """
    mgr = node.controller
    resolve = _seq_name_resolver(palette)
    ctx = {'node': node, 'mgr': mgr, 'resolve': resolve,
           'root_name': node.name, 'prop_index': None}

    pending_bake = _dropped_accum_root_pose(node, mgr, resolve)
    for seq in mgr.controller_sequences:
        accum_name = getattr(seq, 'target_name', b'') or b''
        if isinstance(accum_name, str):
            accum_name = accum_name.encode('latin-1')
        ctx['accum_name'] = bytes(accum_name)
        ctx['accum_mode'] = _accum_root_mode(seq, node, resolve)
        ctx['shared_extras'] = []
        ctx['uv_companions'] = []
        key = 0
        while key < seq.num_controlled_blocks:
            if _handle_block(ctx, seq, key):
                key += 1
            else:
                _drop_block(seq, key)
        _append_uv_companions(seq, ctx)
        _fan_out_shared_entries(seq, ctx['shared_extras'])

    if pending_bake is not None:
        _bake_accum_root_pose(node, pending_bake)


#: NiAVObject.flags bit 0. Only scene-graph objects have it.
_FLAG_HIDDEN = 0x0001


def _cb_rest_visible(cb):
    """Is this NiVisController entry's node visible at t=0? None if unreadable.

    A dataless NiBoolInterpolator is a CONSTANT whose bool_value IS the rest
    state. See: docs/commentary/asset_convert_nif.md#rest-visibility
    """
    interp = cb.interpolator
    if interp is None:
        return None
    data = getattr(interp, 'data', None)
    keys = getattr(data, 'data', None) if data is not None else None
    if keys is not None and keys.num_keys:
        return bool(min(keys.keys, key=lambda k: k.time).value)
    if not isinstance(interp, NifFormat.NiBoolInterpolator):
        return None
    return bool(getattr(interp, 'bool_value', True))


def _hide_named_nodes(root, name):
    """Set the hidden bit on every NiAVObject called `name`; how many changed."""
    hidden = 0
    for node in root.tree():
        if not isinstance(node, NifFormat.NiAVObject):
            continue
        if bytes(getattr(node, 'name', b'') or b'') != name:
            continue
        if not int(getattr(node, 'flags', 0)) & _FLAG_HIDDEN:
            node.flags = int(node.flags) | _FLAG_HIDDEN
            hidden += 1
    return hidden


def _vis_entries(block):
    """(entry, node name) for each NiVisController entry in a sequence."""
    raw = palette_bytes(getattr(block, 'string_palette', None))
    out = []
    for cb in block.controlled_blocks:
        ctrl_type = bytes(getattr(cb, 'controller_type', b'') or b'')
        if not ctrl_type:
            ctrl_type = palette_lookup(
                raw, getattr(cb, 'controller_type_offset', None))
        if ctrl_type != b'NiVisController':
            continue
        name = bytes(getattr(cb, 'node_name', b'') or b'')
        if not name:
            name = palette_lookup(raw, getattr(cb, 'node_name_offset', None))
        if name:
            out.append((cb, name))
    return out


def _plays_from_cell_load(block):
    """True for the AutoPlay/AutoLoop pair, whose own keys set visibility."""
    seq_name = bytes(getattr(block, 'name', b'') or b'')
    return seq_name in (AUTOPLAY_SEQUENCE.encode('latin-1'),
                        AUTOLOOP_SEQUENCE.encode('latin-1'))


#: Sequences Oblivion starts when an object loads, lowercase.
_LOAD_SEQUENCES = (b'idle', b'specialidle')


def resting_sequences(manager):
    """The sequences whose start is the manager's object at rest, as Oblivion loads it.

    Its Idle and SpecialIdle; without either, the first sequence, which the
    engine poses at its first key and stops.
    See: docs/commentary/asset_convert_nif.md#rest-visibility
    """
    sequences = [s for s in manager.controller_sequences if s is not None]
    loaded = [s for s in sequences
              if _plays_from_cell_load(s) or bytes(s.name or b'').lower() in _LOAD_SEQUENCES]
    return loaded or sequences[:1]


def apply_rest_visibility(root, stats=None):
    """Hide the nodes an object's resting sequence starts hidden.

    See: docs/commentary/asset_convert_nif.md#rest-visibility
    """
    hidden = 0
    managers = [b for b in root.tree() if isinstance(b, NifFormat.NiControllerManager)]
    for block in (s for m in managers for s in resting_sequences(m)):
        if _plays_from_cell_load(block):
            continue
        for cb, name in _vis_entries(block):
            if _cb_rest_visible(cb) is False:
                hidden += _hide_named_nodes(root, name)
    if hidden and stats is not None:
        stats['rest_hidden_nodes'] = stats.get('rest_hidden_nodes', 0) + hidden
    return hidden


#: The two Skyrim shader property classes a sequence entry can drive.
_SHADER_CLASSES = ('BSLightingShaderProperty', 'BSEffectShaderProperty')

#: Below this a NiPoint3Interpolator pose is the "use the key data" sentinel.
_POSE_SENTINEL_LIMIT = -1e30


def _rest_emissive(cb):
    """(r, g, b) an emissive color entry holds at time 0, or None."""
    ctrl = cb.controller
    effect = isinstance(ctrl, NifFormat.BSEffectShaderPropertyColorController)
    if not (effect or isinstance(ctrl, NifFormat.BSLightingShaderPropertyColorController)):
        return None
    if ctrl.type_of_controlled_color != _SHADER_COLOR_EMISSIVE[1 if effect else 0]:
        return None
    interp = cb.interpolator
    data = getattr(interp, 'data', None)
    keys = getattr(data, 'data', None) if data is not None else None
    if keys is not None and keys.num_keys:
        value = min(keys.keys, key=lambda k: k.time).value
    else:
        value = getattr(interp, 'point_3_value', None)
        if value is None or value.x < _POSE_SENTINEL_LIMIT:
            return None
    return tuple(max(0.0, c) for c in (value.x, value.y, value.z))


def apply_rest_emissive(root, stats=None):
    """Give each sequence-animated emissive its time-0 value as the resting color.

    Before a sequence plays the engine draws the shader's static color, which
    an effect shader holds at white when Oblivion authored black.
    See: docs/commentary/asset_convert_shader.md#rest-emissive
    """
    shaders = _shader_by_node_name(root)
    done = set()
    for block in root.tree():
        if (not isinstance(block, NifFormat.NiControllerSequence)
                or _plays_from_cell_load(block)):
            continue
        raw = palette_bytes(getattr(block, 'string_palette', None))
        for cb in block.controlled_blocks:
            rgb = _rest_emissive(cb)
            name = (bytes(getattr(cb, 'node_name', b'') or b'')
                    or palette_lookup(raw, getattr(cb, 'node_name_offset', None)))
            shader = shaders.get(name)
            if rgb is None or shader is None or name in done:
                continue
            done.add(name)
            color = shader.emissive_color
            color.r, color.g, color.b = rgb
    if done and stats is not None:
        stats['rest_emissive'] = stats.get('rest_emissive', 0) + len(done)
    return len(done)


def _shader_by_node_name(root):
    """{node name: its BS*ShaderProperty} for every named block in the tree."""
    shaders = {}
    for block in root.tree():
        nm = bytes(getattr(block, 'name', b'') or b'')
        if not nm:
            continue
        for pr in getattr(block, 'bs_properties', []) or []:
            if pr is not None and pr.__class__.__name__ in _SHADER_CLASSES:
                shaders[nm] = pr
    return shaders


def _already_chained(shader, ctrl):
    """Is `ctrl` already somewhere on the shader's controller chain?"""
    probe = shader.controller
    while probe is not None:
        if probe is ctrl:
            return True
        probe = probe.next_controller
    return False


def _chained_twin(shader, ctrl):
    """The controller already on the shader driving the same value as `ctrl`, or None."""
    probe = shader.controller
    while probe is not None:
        if (type(probe) is type(ctrl)
                and getattr(probe, 'type_of_controlled_variable', None)
                == getattr(ctrl, 'type_of_controlled_variable', None)
                and getattr(probe, 'type_of_controlled_color', None)
                == getattr(ctrl, 'type_of_controlled_color', None)):
            return probe
        probe = probe.next_controller
    return None


def attach_seq_shader_controllers(root, stats=None):
    """Hang each sequence's shader controller off the shader it drives; every
    sequence driving the same shader value shares that one controller, as vanilla does.

    See: docs/commentary/asset_convert_nif.md#seq-shader-controller-attach
    """
    shaders = _shader_by_node_name(root)
    attached = 0
    for block in root.tree():
        if not isinstance(block, NifFormat.NiControllerSequence):
            continue
        raw = palette_bytes(getattr(block, 'string_palette', None))
        for cb in block.controlled_blocks:
            ctrl = cb.controller
            if ctrl is None or 'ShaderProperty' not in ctrl.__class__.__name__:
                continue
            name = bytes(getattr(cb, 'node_name', b'') or b'')
            if not name:
                name = palette_lookup(raw, getattr(cb, 'node_name_offset', None))
            shader = shaders.get(name)
            if shader is None or _already_chained(shader, ctrl):
                continue
            twin = _chained_twin(shader, ctrl)
            if twin is not None:
                cb.controller = twin
                continue
            ctrl.target = shader
            ctrl.next_controller = shader.controller
            shader.controller = ctrl
            attached += 1
    if attached and stats is not None:
        stats['seq_shader_ctrls_attached'] = \
            stats.get('seq_shader_ctrls_attached', 0) + attached
    return attached


def clone_sequence_as(root, seq, new_name, cycle_type):
    """Add a second NiControllerSequence named *new_name* beside *seq*.

    None when the manager cannot be reached -- a sequence with no manager is
    unreachable by the graph, so there is nothing to register.
    See: docs/commentary/asset_convert_nif.md#autoplay-ambient-sequences
    """
    mgr = getattr(seq, 'manager', None)
    if mgr is None:
        return None
    clone = NifFormat.NiControllerSequence()
    clone.name = new_name.encode('latin-1')
    clone.cycle_type = cycle_type
    clone.frequency = seq.frequency
    clone.start_time = seq.start_time
    clone.stop_time = seq.stop_time
    clone.manager = mgr
    clone.text_keys = seq.text_keys
    clone.string_palette = seq.string_palette
    if hasattr(seq, 'target_name'):
        clone.target_name = seq.target_name
    clone.num_controlled_blocks = seq.num_controlled_blocks
    clone.array_grow_by = getattr(seq, 'array_grow_by', 0)
    clone.controlled_blocks.update_size()
    names = list(seq.controlled_blocks[0]._get_names()) if seq.num_controlled_blocks else []
    for dst, src in zip(clone.controlled_blocks, seq.controlled_blocks):
        for member in names:
            setattr(dst, member, getattr(src, member))
    mgr.num_controller_sequences += 1
    mgr.controller_sequences.update_size()
    mgr.controller_sequences[mgr.num_controller_sequences - 1] = clone
    return clone


def autoplay_ambient_sequences(root, stats=None):
    """Turn Oblivion's self-playing "Idle" sequence into vanilla's AutoPlay pair.

    The authored Idle becomes AutoLoop and KEEPS its cycle type. The graph's
    start state plays AutoPlay: Idle's own lead-in (`Idle Intro`) when it has
    one, else a CLAMP clone of Idle. Script-driven names are left alone.
    See: docs/commentary/asset_convert_nif.md#autoplay-ambient-sequences
    """
    named = []
    for block in root.tree():
        if isinstance(block, NifFormat.NiControllerSequence):
            raw = getattr(block, 'name', b'') or b''
            name = raw.decode('latin-1') if isinstance(raw, bytes) else str(raw)
            named.append((name.lower(), block))
    by_name = dict(reversed(named))
    renamed = 0
    for name, block in named:
        if name not in _AMBIENT_SEQUENCES:
            continue
        block.name = AUTOLOOP_SEQUENCE.encode('latin-1')
        intro = by_name.get((name + INTRO_SUFFIX).lower())
        if intro is not None:
            intro.name = AUTOPLAY_SEQUENCE.encode('latin-1')
        else:
            clone_sequence_as(root, block, AUTOPLAY_SEQUENCE, CYCLE_CLAMP)
        renamed += 1
    if renamed and stats is not None:
        stats['autoplay_sequences'] = stats.get('autoplay_sequences', 0) + renamed
    return renamed


def palette_bytes(string_palette):
    """Raw NUL-separated blob out of a NiStringPalette ref, or b''.

    PyFFI nests it: NiStringPalette.palette is a StringPalette struct whose own
    `palette` member is the byte string.
    """
    if string_palette is None:
        return b''
    pal = getattr(string_palette, 'palette', string_palette)
    raw = getattr(pal, 'palette', pal)
    if isinstance(raw, bytes):
        return raw
    try:
        return bytes(raw)
    except Exception:
        return b''


def palette_lookup(raw, offset):
    """Read the NUL-terminated string at `offset` in a palette blob."""
    if not raw or offset is None or offset == 0xFFFFFFFF or offset >= len(raw):
        return b''
    end = raw.find(b'\x00', offset)
    return raw[offset:end] if end >= 0 else raw[offset:]


def _bind_shader_ctrl_target(ctrl, shader):
    """Point a BS*ShaderProperty*Controller at the shader property it drives.

    A Lighting controller is never bound to an Effect shader or vice versa.
    See: docs/commentary/asset_convert_nif.md#controlled-block-id-strings
    """
    if ctrl is None or shader is None:
        return
    cn = ctrl.__class__.__name__
    if 'ShaderProperty' not in cn or 'Controller' not in cn:
        return
    want = ('BSEffectShaderProperty' if cn.startswith('BSEffectShaderProperty')
            else 'BSLightingShaderProperty')
    if shader.__class__.__name__ != want:
        return
    ctrl.target = shader


def _shader_block_index(root):
    """{node name: its shader property block}."""
    shader_block_of = {}
    for blk in root.tree():
        nm = getattr(blk, 'name', None)
        if not nm:
            continue
        for pr in getattr(blk, 'bs_properties', []) or []:
            if pr is not None and pr.__class__.__name__ in _SHADER_CLASSES:
                shader_block_of[bytes(nm)] = pr
    return shader_block_of


def _copy_ctrl_timing(dst, src):
    """Carry a controller's flags, timing and interpolator onto a replacement."""
    dst.flags = src.flags
    dst.frequency = src.frequency
    dst.phase = src.phase
    dst.start_time = src.start_time
    dst.stop_time = src.stop_time
    dst.interpolator = src.interpolator


def _effect_variant_of(ctrl):
    """The Effect-shader controller replacing `ctrl`, or None if it needs none.

    Keyed on the private markers the retargeting pass stamped.
    """
    op = getattr(ctrl, '_tt_operation', None)
    if op is not None:
        eff = NifFormat.BSEffectShaderPropertyFloatController()
        eff.type_of_controlled_variable = TEX_TRANSFORM_VARS[op][1]
    elif getattr(ctrl, '_alpha_ctrl', False):
        eff = NifFormat.BSEffectShaderPropertyFloatController()
        eff.type_of_controlled_variable = _SHADER_ALPHA_VAR[1]
    elif getattr(ctrl, '_is_color_ctrl', False):
        eff = NifFormat.BSEffectShaderPropertyColorController()
        eff.type_of_controlled_color = _SHADER_COLOR_EMISSIVE[1]
    else:
        return None
    _copy_ctrl_timing(eff, ctrl)
    return eff


def _restamp_entry(cb, shader):
    """Bind one entry to `shader`, first re-stamped as its Effect variant when `shader` is an Effect shader.

    See: docs/commentary/asset_convert_nif.md#geometry-suffix-entries
    """
    eff = (_effect_variant_of(cb.controller)
           if isinstance(shader, NifFormat.BSEffectShaderProperty) else None)
    if eff is not None:
        cb.controller = eff
        cb.controller_type = eff.__class__.__name__.encode('ascii')
    _bind_shader_ctrl_target(cb.controller, shader)


def match_seq_shader_types(root):
    """Make each retargeted UV controller match its target node's shader.

    Must run AFTER the geometry walk, which is what decides Lighting vs Effect.
    See: docs/commentary/asset_convert_nif.md#controlled-block-id-strings
    """
    shader_block_of = _shader_block_index(root)
    for blk in root.tree():
        if not isinstance(blk, NifFormat.NiControllerSequence):
            continue
        raw = palette_bytes(getattr(blk, 'string_palette', None))
        for cb in blk.controlled_blocks:
            if cb.controller is None:
                continue
            name = bytes(getattr(cb, 'node_name', b'') or b'')
            if not name:
                name = palette_lookup(raw, getattr(cb, 'node_name_offset', None))
            _restamp_entry(cb, shader_block_of.get(name))

    _retarget_geometry_suffix_entries(root)
    for blk in root.tree():
        if isinstance(blk, NifFormat.NiControllerSequence):
            _drop_duplicate_entries(blk)
    _normalize_shader_cb_strings(root)


def _normalize_shader_cb_strings(root):
    """Stamp vanilla controlled-block ID strings on converted shader controllers.

    See: docs/commentary/asset_convert_nif.md#controlled-block-id-strings
    """
    for blk in root.tree():
        if not isinstance(blk, NifFormat.NiControllerSequence):
            continue
        for cb in blk.controlled_blocks:
            ctrl = cb.controller
            if ctrl is None:
                continue
            cn = ctrl.__class__.__name__
            if not (cn.startswith(('BSEffectShaderProperty',
                                   'BSLightingShaderProperty'))
                    and cn.endswith('Controller')):
                continue
            cb.property_type = (
                b'BSEffectShaderProperty' if cn.startswith('BSEffectShaderProperty')
                else b'BSLightingShaderProperty')
            cb.controller_type = cn.encode('ascii')
            var = getattr(ctrl, 'type_of_controlled_variable',
                          getattr(ctrl, 'type_of_controlled_color', None))
            cb.variable_1 = (b'' if var is None else str(int(var)).encode('ascii'))
            cb.variable_2 = b''
def _drop_duplicate_entries(seq):
    """Keep the first of several entries driving the same (node, controller class, variable).

    A `<node>:<index>` entry renamed onto its geometry can repeat a fanned-out sibling entry.
    See: docs/commentary/asset_convert_nif.md#geometry-suffix-entries
    """
    seen, kept = set(), []
    for cb in seq.controlled_blocks:
        shader = cb.controller is not None and 'ShaderProperty' in cb.controller.__class__.__name__
        sig = _entry_signature(cb) if shader else None
        if sig is None or sig not in seen:
            kept.append({m: getattr(cb, m) for m in cb._get_names()})
        seen.add(sig)
    if len(kept) == seq.num_controlled_blocks:
        return
    seq.num_controlled_blocks = len(kept)
    seq.controlled_blocks.update_size()
    for cb, values in zip(seq.controlled_blocks, kept):
        for m, v in values.items():
            setattr(cb, m, v)


def _retarget_geometry_suffix_entries(root):
    """Bind sequence entries that name geometry as "<node>:<index>".

    See: docs/commentary/asset_convert_nif.md#geometry-suffix-entries
    """
    for blk in root.tree():
        if not isinstance(blk, NifFormat.NiControllerSequence):
            continue
        raw = palette_bytes(getattr(blk, 'string_palette', None))
        for cb in blk.controlled_blocks:
            ctrl = cb.controller
            cn = ctrl.__class__.__name__ if ctrl is not None else ''
            if 'ShaderProperty' not in cn or 'Controller' not in cn:
                continue
            if getattr(ctrl, 'target', None) is not None:
                continue
            name = bytes(getattr(cb, 'node_name', b'') or b'')
            if not name:
                name = palette_lookup(raw, getattr(cb, 'node_name_offset', None))
            shader = _resolve_geometry_suffix(root, name)
            if shader is None:
                continue
            _restamp_entry(cb, shader)
            owner = getattr(shader, '_owner_name', None)
            if owner:
                cb.node_name = owner


def _resolve_geometry_suffix(root, name):
    """Map a "<node>:<index>" palette name onto that node's Nth shader."""
    if not name or b':' not in name:
        return None
    parent, _, idx = name.rpartition(b':')
    try:
        want = int(idx)
    except ValueError:
        return None

    target = None
    for blk in root.tree():
        if bytes(getattr(blk, 'name', b'') or b'') == parent:
            target = blk
            break
    if target is None:
        return None

    geoms = []
    for blk in target.tree():
        if not isinstance(blk, NifFormat.NiTriBasedGeom):
            continue
        for pr in getattr(blk, 'bs_properties', []) or []:
            if pr is None:
                continue
            if pr.__class__.__name__ in _SHADER_CLASSES:
                geoms.append((blk, pr))
                break
    if want >= len(geoms):
        return None
    node, shader = geoms[want]
    shader._owner_name = bytes(getattr(node, 'name', b'') or b'')
    return shader


def _managed(ctrl, target, flags):
    """Fill a NiTimeController as a sequence-driven one on `target`."""
    ctrl.flags = flags
    ctrl.frequency = 1.0
    ctrl.phase = 0.0
    ctrl.start_time = 3.402823e38
    ctrl.stop_time = -3.402823e38
    ctrl.target = target
    return ctrl


def transform_manager(root, palette, targets, target_flags=VANILLA_MTTC_FLAGS):
    """(manager, controller): a NiControllerManager on `root` over `palette`
    whose sequences move `targets` through one NiMultiTargetTransformController,
    vanilla's layout for in-mesh transform animation.
    See: docs/commentary/asset_convert_falloutnv.md#gun-parts
    """
    manager = _managed(NifFormat.NiControllerManager(), root, MANAGED_CONTROLLER_FLAGS)
    manager.cumulative = False
    manager.object_palette = palette
    controller = _managed(NifFormat.NiMultiTargetTransformController(), root, target_flags)
    controller.num_extra_targets = len(targets)
    controller.extra_targets.update_size()
    for i, node in enumerate(targets):
        controller.extra_targets[i] = node
    manager.next_controller = controller
    root.add_controller(manager)
    return manager, controller
