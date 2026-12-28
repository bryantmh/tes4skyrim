"""Layout corrections to nif.xml 0.7.1.1's tables, checked against nif.xml 0.9/0.10 and real files.

`apply(ns)` edits the classes `nif_schema.load` made: field gates (version ranges, user versions,
conditions), early-Oblivion and Morrowind fields, and block types the old nif.xml never declared.
Whole read/write overrides live in ``nif_behavior_patches`` and are installed on the native namespace.

See: docs/commentary/asset_convert_nif.md#schema-layout-fixes
"""

from asset_convert.nif.nif_expression import Expression
from asset_convert.nif.nif_schema import StructAttribute, finish_struct, refresh

_V10_0_1_2 = 0x0A000102
_V10_1_0_0 = 0x0A010000
_V10_1_0_104 = 0x0A010068
_V10_1_0_108 = 0x0A01006C
_V10_2_0_0 = 0x0A020000
_V20_1_0_2 = 0x14010002
#: Last version storing NiGeometryData's UV-set count as a ushort.
_V4_2_2_0 = 0x04020200

#: Block types that are a bare NiNode with no extra fields (nif.xml 0.9/0.10).
_LEGACY_NINODE_BLOCKS = ('NiCollisionSwitch',)
#: Draw-order helpers with no fields at all (OpenMW `nif/node.hpp`, NiAccumulator::read).
_EMPTY_BLOCKS = ('NiAlphaAccumulator', 'NiClusterAccumulator')

#: BSVER at which bhkRigidBody's Body Flags narrows from uint to ushort.
_BSVER_BODY_FLAGS_USHORT = 76

#: `(class, field)` whose nif.xml variants are gated by enumerating BSVER.
_SSE_VARIANT_FIELDS = (
    ('HavokColFilter', 'layer'),
    ('HavokMaterial', 'material'),
)

#: One vercond per variant, in nif.xml order: Oblivion (before 20.2.0.7), FO3/FNV (20.2.0.7, BSVER <= 34), Skyrim+.
_SSE_VARIANT_CONDS = ('version < 335675399', '(version >= 335675399) && (user_version_2 <= 34)',
                      'user_version_2 > 34')

#: bhkRigidBody CInfo fields that exist since 10.1.0.0.
_RIGID_BODY_SINCE_10_1 = ('unknown_2_shorts', 'havok_col_filter_copy', 'unknown_6_shorts', 'max_linear_velocity',
                          'max_angular_velocity', 'penetration_depth')

#: BSTriShape's fixed fields: (name, type, template).
_BSTRISHAPE_FIELDS = (
    ('Center', 'Vector3', None), ('Radius', 'float', None), ('Skin', 'Ref', 'NiObject'),
    ('Shader Property', 'Ref', 'NiProperty'), ('Alpha Property', 'Ref', 'NiProperty'),
    ('Vertex Desc Lo', 'uint', None), ('Vertex Desc Hi', 'uint', None),
    ('Num Triangles', 'ushort', None), ('Num Vertices', 'ushort', None), ('Data Size', 'uint', None))

# ---------------------------------------------------------------------------
# Field helpers
# ---------------------------------------------------------------------------


def _make_attr(ns, xml_attrs, ver1=None, ver2=None, template=None):
    """A field declared from an xml-style attribute dict, with its version range and template class."""
    attr = StructAttribute(ns, xml_attrs)
    attr.ver1 = ver1
    attr.ver2 = ver2
    if template is not None:
        attr.template = template
    return attr


def _fields(cls, *names):
    """`cls`'s own field declarations named one of `names`."""
    return [a for a in cls._attrs if a.name in names]


# ---------------------------------------------------------------------------
# Particles
# ---------------------------------------------------------------------------


def _fix_particles(ns):
    """GrowFade base_scale for every 20.2 file; NiPSysData's added-particle shorts absent for Bethesda 20.2.

    See: docs/commentary/asset_convert_nif.md#schema-layout-fixes
    """
    for attr in _fields(ns.NiPSysGrowFadeModifier, 'base_scale')[:1]:
        attr.userver = None
    fixed = Expression('!((version >= 335675399) && (user_version >= 11))')
    for attr in _fields(ns.NiPSysData, 'unknown_short_1', 'unknown_short_2'):
        attr.vercond = fixed


# ---------------------------------------------------------------------------
# Early-Oblivion layouts (10.0.1.x, 10.1.0.10x)
# ---------------------------------------------------------------------------


def _fix_early_havok(ns):
    """The pre-10.1 Havok fields: extra ints, the CInfo gate, MOPP origin and size, strips-shape scale.

    See: docs/commentary/asset_convert_nif.md#schema-layout-fixes
    """
    early = {'name': 'Unknown Int Early', 'type': 'uint'}
    if not _fields(ns.bhkWorldObject, 'unknown_int_early'):
        ns.bhkWorldObject._attrs.insert(1, _make_attr(ns, early, ver2=_V10_0_1_2))
    if not _fields(ns.HavokMaterial, 'unknown_int_early'):
        ns.HavokMaterial._attrs.insert(0, _make_attr(ns, early, ver2=_V10_0_1_2))
    body = ns.bhkRigidBody
    for attr in _fields(body, *_RIGID_BODY_SINCE_10_1):
        attr.ver1 = attr.ver1 if attr.ver1 is not None else _V10_1_0_0
    if not _fields(body, 'unused_early'):
        at = next(i for i, a in enumerate(body._attrs) if a.name == 'unknown_6_shorts')
        body._attrs.insert(at + 1, _make_attr(ns, {'name': 'Unused Early', 'type': 'ushort', 'arr1': '2'},
                                              ver2=_V10_0_1_2))
    for attr in ns.bhkMoppBvTreeShape._attrs:
        if attr.name in ('origin', 'scale') and attr.ver1 is None:
            attr.ver1 = _V10_1_0_0
        if attr.name == 'old_mopp_data':
            attr.ver2 = 0x0A000100 - 1
        if attr.name == 'mopp_data':
            attr.ver1 = 0x0A000100
    for attr in _fields(ns.bhkNiTriStripsShape, 'scale', 'unknown_int_3'):
        attr.ver1 = attr.ver1 if attr.ver1 is not None else _V10_1_0_0


def _fix_early_controllers(ns):
    """10.1.0.104 interpolator fields, the Manager Controlled byte, and the morpher's real layout.

    See: docs/commentary/asset_convert_nif.md#schema-layout-fixes
    """
    for attr in (_fields(ns.NiSingleInterpController, 'interpolator')
                 + _fields(ns.NiPSysEmitterCtlr, 'visibility_interpolator')):
        attr.ver1 = _V10_1_0_104
    if not _fields(ns.NiInterpController, 'manager_controlled'):
        ns.NiInterpController._attrs.insert(0, _make_attr(
            ns, {'name': 'Manager Controlled', 'type': 'byte'}, ver1=_V10_1_0_104, ver2=_V10_1_0_108))
    morpher = ns.NiGeomMorpherController
    morpher._attrs[:] = [a for a in morpher._attrs if a.name != 'unknown_2']
    bsver_over_9 = Expression('user_version_2 > 9')
    for attr in _fields(morpher, 'num_unknown_ints', 'unknown_ints'):
        attr.ver1 = _V10_2_0_0
        attr.vercond = bsver_over_9
    legacy_weight = Expression('user_version_2 < 10')
    for attr in _fields(ns.Morph, 'unknown_int'):
        attr.ver1, attr.ver2, attr.userver, attr.vercond = _V10_1_0_104, _V20_1_0_2, None, legacy_weight


def _add_convex_sweep_shape(ns):
    """Declare bhkConvexSweepShape (10.0.1.0 clutter) over bhkShape.

    See: docs/commentary/asset_convert_nif.md#schema-layout-fixes
    """
    if hasattr(ns, 'bhkConvexSweepShape'):
        return
    attrs = [_make_attr(ns, {'name': 'Shape', 'type': 'Ref', 'template': 'bhkShape'}, template=ns.bhkShape),
             _make_attr(ns, {'name': 'Material', 'type': 'HavokMaterial'}),
             _make_attr(ns, {'name': 'Radius', 'type': 'float'}),
             _make_attr(ns, {'name': 'Unknown', 'type': 'Vector3'})]
    cls = type('bhkConvexSweepShape', (ns.bhkShape,), {'_attrs': attrs, '_is_template': False,
                                                       '_is_abstract': False})
    finish_struct(cls)
    ns.bhkConvexSweepShape = cls


# ---------------------------------------------------------------------------
# Skyrim SE layouts
# ---------------------------------------------------------------------------


def _add_sse_shapes(ns):
    """Declare BSTriShape and BSDynamicTriShape (Skyrim SE) with their fixed fields.

    The packed vertex payload is read by `nif_behavior_patches.install_sse_shape_readers`.
    See: docs/commentary/asset_convert_nif.md#sse-format-nif-read-support
    """
    if hasattr(ns, 'BSTriShape'):
        return
    attrs = [_make_attr(ns, dict({'name': n, 'type': t}, **({'template': tm} if tm else {})),
                        template=getattr(ns, tm) if tm else None) for n, t, tm in _BSTRISHAPE_FIELDS]
    shape = type('BSTriShape', (ns.NiAVObject,), {'_attrs': attrs, '_is_template': False, '_is_abstract': False})
    finish_struct(shape)
    dynamic = type('BSDynamicTriShape', (shape,), {'_attrs': []})
    finish_struct(dynamic)
    ns.BSTriShape, ns.BSDynamicTriShape = shape, dynamic


def _fix_sse_havok(ns):
    """Gate the Havok BSVER variants by range, and bhkRigidBody's two Body Flags widths.

    Every multi-term vercond is parenthesized: an unbracketed one evaluates False.
    See: docs/commentary/asset_convert_nif.md#patch-16-sse-havok-layouts
    """
    for cls_name, field in _SSE_VARIANT_FIELDS:
        variants = _fields(getattr(ns, cls_name), field)
        if len(variants) == len(_SSE_VARIANT_CONDS):
            for attr, cond in zip(variants, _SSE_VARIANT_CONDS):
                attr.vercond = Expression(cond)
    for attr in _fields(ns.bhkRigidBody, 'unknown_int_9'):
        attr.vercond = Expression('user_version_2 < %d' % _BSVER_BODY_FLAGS_USHORT)
    for attr in _fields(ns.bhkRigidBody, 'unknown_int_91'):
        attr.vercond = Expression('user_version_2 >= %d' % _BSVER_BODY_FLAGS_USHORT)


# ---------------------------------------------------------------------------
# Morrowind layouts
# ---------------------------------------------------------------------------


def _fix_morrowind_uv_sets(ns):
    """NiGeometryData's two 'Num UV Sets' declarations share one width-aware type (ushort until 4.2.2.0).

    See: docs/commentary/asset_convert_nif.md#morrowind-num-uv-sets
    See: docs/commentary/asset_convert_nif.md#bethesda-geometry-data-flags
    """
    declarations = _fields(ns.NiGeometryData, 'num_uv_sets')
    modern = [a for a in declarations if a.ver2 is None]
    if not modern or not [a for a in declarations if a.ver2 == _V4_2_2_0]:
        return
    shared = type('NumUVSets', (modern[0].type_,), {'kind': 'numuvsets'})
    for attr in declarations:
        attr.type_ = shared


def _add_legacy_block_types(ns):
    """Declare the pre-Oblivion blocks nif.xml 0.7.1.1 lacks: NiNode aliases, empty ones, the flipbook node.

    See: docs/commentary/asset_convert_nif.md#legacy-block-types
    """
    parents = dict.fromkeys(_LEGACY_NINODE_BLOCKS, ns.NiNode) | dict.fromkeys(_EMPTY_BLOCKS, ns.NiObject)
    for name, parent in parents.items():
        if not hasattr(ns, name):
            cls = type(name, (parent,), {'_attrs': []})
            finish_struct(cls)
            setattr(ns, name, cls)
    flipbook = type('NiFltAnimationNode', (ns.NiSwitchNode,),
                    {'_attrs': [_make_attr(ns, {'name': 'Duration', 'type': 'float'})]})
    finish_struct(flipbook)
    ns.NiFltAnimationNode = flipbook


def apply(ns):
    """Apply every layout fix to `ns` (a fresh `nif_schema.load()` namespace), refresh its tables; returns `ns`."""
    _fix_particles(ns)
    _fix_early_havok(ns)
    _fix_early_controllers(ns)
    _add_convex_sweep_shape(ns)
    _add_sse_shapes(ns)
    _fix_morrowind_uv_sets(ns)
    _add_legacy_block_types(ns)
    _fix_sse_havok(ns)
    refresh(ns, (ns.bhkWorldObject, ns.HavokMaterial, ns.HavokColFilter, ns.bhkRigidBody, ns.bhkMoppBvTreeShape,
                 ns.bhkNiTriStripsShape, ns.NiSingleInterpController, ns.NiInterpController,
                 ns.NiGeomMorpherController, ns.NiPSysEmitterCtlr, ns.NiGeometryData))
    return ns
