"""Read/write overrides installed on the NifFormat namespace.

Layout fixes that change the attribute tables live in ``nif_schema_fixes``; the
overrides here replace whole read/write methods, installed with
``apply_behavior_patches``.

See: docs/commentary/asset_convert_nif_core.md#behavior-patches
"""

import struct

import numpy as np

from asset_convert.nif.nif_tangent_space import install_tangent_space

#: The 20.2.0.7 version shared by Fallout 3, New Vegas and Skyrim.
V20_2_0_7 = 0x14020007
#: BSVER (user_version_2) of Skyrim LE; Fallout reports 34.
SKYRIM_BSVER = 83
#: BSVER of Skyrim SE meshes.
SSE_BSVER = 100
#: Version range whose blend interpolators carry the old runtime blend array.
_V_BLEND_OLD = (0x0A010068, 0x0A01006B)
#: Bytes of each old blend interpolator's value snapshot after the shared prefix.
_BLEND_SNAPSHOT = {'NiBlendTransformInterpolator': 35, 'NiBlendPoint3Interpolator': 12,
                   'NiBlendFloatInterpolator': 4, 'NiBlendBoolInterpolator': 1}

#: Field names of the hand-rolled Skyrim NiPSysData prefix, parallel to `_psys_fields`.
_PSYS_NAMES = (
    'group_id', 'bs_max_vertices', 'keep_flags', 'compress_flags', 'has_vertices', 'bs_data_flags',
    'material_crc', 'has_normals', 'cx', 'cy', 'cz', 'radius', 'has_vertex_colors', 'consistency_flags',
    'additional_data', 'has_radii', 'num_active', 'has_sizes', 'has_rotations', 'has_rotation_angles',
    'has_rotation_axes', 'has_texture_indices', 'num_subtexture_offsets',
)

#: NiPSysData after its windows: aspect ratio, aspect flags, three speed-to-aspect floats, has rotation speeds.
_PSYS_TAIL = '<fHfffB'

#: BSStripPSysData's fields after its NiPSysData part, as PyFFI names them, and their packing (11 bytes).
_STRIP_LAYOUT = (('unknown_short_5', '<h'), ('unknown_byte_6', '<B'), ('unknown_int_7', '<i'),
                 ('unknown_float_8', '<f'))

# ---------------------------------------------------------------------------
# Version tests
# ---------------------------------------------------------------------------


def is_skyrim(data):
    """Whether `data` is a Skyrim (BSVER >= 83) NIF."""
    return (data is not None and getattr(data, 'version', 0) == V20_2_0_7
            and getattr(data, 'user_version_2', 0) >= SKYRIM_BSVER)


def is_sse(data):
    """Whether `data` is a Skyrim SE (BSVER 100) NIF."""
    return (data is not None and getattr(data, 'version', 0) == V20_2_0_7
            and getattr(data, 'user_version_2', 0) == SSE_BSVER)


# ---------------------------------------------------------------------------
# Skyrim NiPSysData
# ---------------------------------------------------------------------------


def _psys_fields(block):
    """(value, format) of the Skyrim NiPSysData layout with an empty particle pool, up to the texture windows.

    See: docs/commentary/asset_convert_nif_core.md#skyrim-nipsysdata-layout
    """
    flags = int(getattr(block, 'num_uv_sets', 0)) & 0x3F
    c = block.center
    pool = max(int(getattr(block, 'num_vertices', 0)), int(getattr(block, 'bs_max_vertices', 0)), 75)
    windows = len(block.subtexture_offset_u_vs)
    return [
        (0, '<i'), (pool, '<H'), (int(getattr(block, 'keep_flags', 0)), '<B'),
        (int(getattr(block, 'compress_flags', 0)), '<B'), (1, '<B'), (flags, '<H'), (0, '<I'), (0, '<B'),
        (float(c.x), '<f'), (float(c.y), '<f'), (float(c.z), '<f'), (float(block.radius), '<f'),
        (1, '<B'), (0, '<H'), (-1, '<i'), (1, '<B'), (int(getattr(block, 'num_active', 0)), '<H'),
        (1 if getattr(block, 'has_sizes', True) else 0, '<B'), (0, '<B'),
        (1 if block.has_rotation_angles else 0, '<B'), (0, '<B'), (1 if windows else 0, '<B'), (windows, '<I'),
    ]


def _psys_tail(block):
    """The packed Skyrim NiPSysData fields from the texture windows on; angles and speeds of rotation go together.

    See: docs/commentary/asset_convert_nif_core.md#particle-texture-windows
    """
    windows = b''.join(struct.pack('<4f', w.x, w.y, w.z, w.w) for w in block.subtexture_offset_u_vs)
    return windows + struct.pack(_PSYS_TAIL, 1.0, 0, 0.0, 0.0, 0.0, 1 if block.has_rotation_angles else 0)


def set_texture_windows(block, windows):
    """Give a NiPSysData the (x, width, y, height) `windows` of its texture sheet."""
    block.has_subtexture_offset_u_vs = bool(windows)
    block.num_subtexture_offset_u_vs = len(windows)
    block.subtexture_offset_u_vs.update_size()
    for own, (x, width, y, height) in zip(block.subtexture_offset_u_vs, windows):
        own.x, own.y, own.z, own.w = x, width, y, height


def _restore_psys(block, vals, data):
    """Set the attributes callers read back from a Skyrim NiPSysData prefix."""
    block.num_vertices = 0
    block.bs_max_vertices = vals['bs_max_vertices']
    block.keep_flags = vals['keep_flags']
    block.compress_flags = vals['compress_flags']
    block.has_vertices = True
    block.num_uv_sets = vals['bs_data_flags'] & 0x3F
    block.center.x, block.center.y, block.center.z = vals['cx'], vals['cy'], vals['cz']
    block.radius = vals['radius']
    block.num_active = vals['num_active']
    block.has_sizes = bool(vals['has_sizes'])
    block.has_rotation_angles = bool(vals['has_rotation_angles'])
    if getattr(data, '_link_stack', None) is not None:
        add = vals['additional_data']
        data._link_stack.append(add if add >= 0 else -1)


def install_psys_serializer(NifFormat):
    """Read and write NiPSysData with the Skyrim layout PyFFI's nif.xml lacks.

    See: docs/commentary/asset_convert_nif_core.md#skyrim-nipsysdata-layout
    """
    psys = NifFormat.NiPSysData
    base_size, base_write, base_read = psys.get_size, psys.write, psys.read

    def get_size(self, data=None):
        """The fixed Skyrim prefix size, else PyFFI's."""
        if is_skyrim(data):
            return sum(struct.calcsize(fmt) for _v, fmt in _psys_fields(self)) + len(_psys_tail(self))
        return base_size(self, data=data)

    def write(self, stream, data=None):
        """Write the Skyrim prefix, else PyFFI's layout."""
        if not is_skyrim(data):
            base_write(self, stream, data=data)
            return
        for value, fmt in _psys_fields(self):
            stream.write(struct.pack(fmt, value))
        stream.write(_psys_tail(self))

    def read(self, stream, data=None):
        """Read the Skyrim layout of a system saved with no particles, else PyFFI's."""
        if not is_skyrim(data):
            base_read(self, stream, data=data)
            return
        vals = {}
        for name, (_v, fmt) in zip(_PSYS_NAMES, _psys_fields(self)):
            vals[name] = struct.unpack(fmt, stream.read(struct.calcsize(fmt)))[0]
        windows = stream.read(16 * vals['num_subtexture_offsets'])
        stream.read(struct.calcsize(_PSYS_TAIL))
        _restore_psys(self, vals, data)
        set_texture_windows(self, list(struct.iter_unpack('<4f', windows)))

    psys.get_size, psys.write, psys.read = get_size, write, read


def install_strip_psys(NifFormat):
    """Give BSStripPSysData its strip fields after the Skyrim NiPSysData prefix.

    See: docs/commentary/asset_convert_nif.md#strip-particles
    """
    strip = NifFormat.BSStripPSysData
    base_size, base_write, base_read = strip.get_size, strip.write, strip.read

    def get_size(self, data=None):
        """The prefix, plus the strip fields in a Skyrim NIF."""
        extra = sum(struct.calcsize(fmt) for _n, fmt in _STRIP_LAYOUT) if is_skyrim(data) else 0
        return base_size(self, data=data) + extra

    def write(self, stream, data=None):
        """Write the prefix, then the strip fields in a Skyrim NIF."""
        base_write(self, stream, data=data)
        for name, fmt in _STRIP_LAYOUT if is_skyrim(data) else ():
            stream.write(struct.pack(fmt, getattr(self, name)))

    def read(self, stream, data=None):
        """Read the prefix, then the strip fields in a Skyrim NIF."""
        base_read(self, stream, data=data)
        for name, fmt in _STRIP_LAYOUT if is_skyrim(data) else ():
            setattr(self, name, struct.unpack(fmt, stream.read(struct.calcsize(fmt)))[0])

    strip.get_size, strip.write, strip.read = get_size, write, read


def install_mesh_psys(NifFormat):
    """Give NiMeshPSysData its pool size, fill flag, generations and meshes' node after the Skyrim NiPSysData prefix.

    See: docs/commentary/asset_convert_nif.md#mesh-particles
    """
    mesh = NifFormat.NiMeshPSysData
    base_size, base_write, base_read = mesh.get_size, mesh.write, mesh.read

    def get_size(self, data=None):
        """The prefix, plus the mesh fields in a Skyrim NIF."""
        return base_size(self, data=data) + (13 + 4 * len(self.unknown_ints_1) if is_skyrim(data) else 0)

    def write(self, stream, data=None):
        """Write the prefix, then the mesh fields in a Skyrim NIF."""
        base_write(self, stream, data=data)
        if is_skyrim(data):
            counts = list(self.unknown_ints_1)
            node = -1 if self.unknown_node is None else data._block_index_dct[self.unknown_node]
            stream.write(struct.pack('<IBI%dIi' % len(counts), self.unknown_int_2, self.unknown_byte_3,
                                     len(counts), *counts, node))

    def read(self, stream, data=None):
        """Read the prefix, then the mesh fields in a Skyrim NIF."""
        base_read(self, stream, data=data)
        if is_skyrim(data):
            self.unknown_int_2, self.unknown_byte_3, count = struct.unpack('<IBI', stream.read(9))
            self.num_unknown_ints_1 = count
            self.unknown_ints_1.update_size()
            for i, value in enumerate(struct.unpack('<%dI' % count, stream.read(4 * count))):
                self.unknown_ints_1[i] = value
            data._link_stack.append(struct.unpack('<i', stream.read(4))[0])

    mesh.get_size, mesh.write, mesh.read = get_size, write, read


# ---------------------------------------------------------------------------
# Early blend interpolators
# ---------------------------------------------------------------------------


def install_blend_interpolator_read(NifFormat):
    """Consume the 10.1.0.104-10.1.0.107 blend interpolator layout PyFFI does not know.

    The old runtime blend array is skipped and the attributes keep their defaults;
    item refs are not pushed on the link stack (the class declares no Ref for them).
    See: docs/commentary/asset_convert_nif_core.md#old-blend-interpolators
    """
    blend = NifFormat.NiBlendInterpolator
    base_read = blend.read

    def read(self, stream, data=None):
        """Skip the old blend state, or read PyFFI's layout."""
        ver = getattr(data, 'version', 0) if data is not None else 0
        if not (_V_BLEND_OLD[0] <= ver <= _V_BLEND_OLD[1]):
            base_read(self, stream, data=data)
            return
        n, _grow = struct.unpack('<HH', stream.read(4))
        stream.read(n * 20 + 6 + 4 + 8)
        extra = _BLEND_SNAPSHOT.get(type(self).__name__, 0)
        if extra:
            stream.read(extra)

    blend.read = read


# ---------------------------------------------------------------------------
# Skyrim SE readers
# ---------------------------------------------------------------------------


def _vertex_columns(rec, vdesc, attrs):
    """Decode the position, UV, normal and tangent columns of SSE vertex records."""
    out = {}
    bit = [None, None, None]
    if attrs & 0x1:
        out['sse_verts'] = rec[:, 0:12].copy().view('<f4')
        if attrs & 0x10:
            bit[0] = rec[:, 12:16].copy().view('<f4')[:, 0]
    if attrs & 0x2:
        off = ((vdesc >> 8) & 0xF) * 4
        out['sse_uvs'] = rec[:, off:off + 4].copy().view('<f2').astype(np.float32)
    if attrs & 0x8:
        off = ((vdesc >> 16) & 0xF) * 4
        out['sse_normals'] = rec[:, off:off + 3].astype(np.float32) / 255.0 * 2.0 - 1.0
        bit[1] = rec[:, off + 3].astype(np.float32) / 255.0 * 2.0 - 1.0
    if (attrs & 0x18) == 0x18:
        off = ((vdesc >> 20) & 0xF) * 4
        out['sse_tangents'] = rec[:, off:off + 3].astype(np.float32) / 255.0 * 2.0 - 1.0
        bit[2] = rec[:, off + 3].astype(np.float32) / 255.0 * 2.0 - 1.0
    if all(b is not None for b in bit):
        out['sse_bitangents'] = np.stack(bit, axis=1)
    return out


def decode_sse_vertex_block(raw, num_vertices, vdesc):
    """Decode an SSE packed vertex buffer into numpy arrays (None where absent).

    See: docs/commentary/asset_convert_nif.md#sse-format-nif-read-support
    """
    out = dict.fromkeys(('sse_verts', 'sse_uvs', 'sse_normals', 'sse_tangents', 'sse_bitangents',
                         'sse_colors', 'sse_bone_weights', 'sse_bone_indices'))
    if num_vertices == 0:
        return out
    attrs = (vdesc >> 44) & 0xFFF
    rec = np.frombuffer(raw, dtype=np.uint8).reshape(num_vertices, (vdesc & 0xF) * 4)
    out.update(_vertex_columns(rec, vdesc, attrs))
    if attrs & 0x20:
        off = ((vdesc >> 24) & 0xF) * 4
        out['sse_colors'] = rec[:, off:off + 4].copy()
    if attrs & 0x40:
        off = ((vdesc >> 28) & 0xF) * 4
        out['sse_bone_weights'] = rec[:, off:off + 8].copy().view('<f2').astype(np.float32)
        out['sse_bone_indices'] = rec[:, off + 8:off + 12].copy()
    return out


def _read_tri_shape_payload(self, stream):
    """Read a BSTriShape's packed vertices, triangles and particle copy; returns the vertex count."""
    vdesc = int(self.vertex_desc_lo) | (int(self.vertex_desc_hi) << 32)
    self.sse_vertex_desc = vdesc
    nv, nt = int(self.num_vertices), int(self.num_triangles)
    self.sse_triangles = None
    for key, value in decode_sse_vertex_block(b'', 0, vdesc).items():
        setattr(self, key, value)
    if int(self.data_size) > 0:
        decoded = decode_sse_vertex_block(stream.read(nv * (vdesc & 0xF) * 4), nv, vdesc)
        for key, value in decoded.items():
            setattr(self, key, value)
        self.sse_triangles = np.frombuffer(stream.read(nt * 6), dtype='<u2').reshape(nt, 3).copy()
    psize, = struct.unpack('<I', stream.read(4))
    self.sse_particle_raw = stream.read(nv * 12 + nt * 6) if psize > 0 else b''
    return nv


def install_sse_shape_readers(NifFormat):
    """Read-only BSTriShape / BSDynamicTriShape payloads for Skyrim SE meshes.

    See: docs/commentary/asset_convert_nif.md#sse-format-nif-read-support
    """
    shape = NifFormat.BSTriShape
    base_read, base_size = NifFormat.NiAVObject.read, NifFormat.NiAVObject.get_size

    def read(self, stream, data=None):
        """Read the fixed fields, then the packed payload."""
        start = stream.tell()
        base_read(self, stream, data)
        nv = _read_tri_shape_payload(self, stream)
        self._read_dynamic(stream, nv)
        self._sse_size = stream.tell() - start

    def get_size(self, data=None):
        """The size read, else the fixed fields' size."""
        return getattr(self, '_sse_size', None) or base_size(self, data=data)

    def write(self, stream, data=None):
        """Refuse: SSE graphs are converted to LE before writing."""
        raise NifFormat.NifError('BSTriShape is read-only: convert SSE graphs with '
                                 'asset_convert.nif.sse_nif.sse_to_le() before writing')

    def read_dynamic(self, stream, nv):
        """Positions of a dynamic shape: the trailing full-precision Vector4 array."""
        size, = struct.unpack('<I', stream.read(4))
        self.sse_verts = np.frombuffer(stream.read(size), dtype='<f4').reshape(size // 16, 4)[:, :3].copy()

    shape.read, shape.get_size, shape.write = read, get_size, write
    shape._read_dynamic = lambda self, stream, nv: None
    NifFormat.BSDynamicTriShape._read_dynamic = read_dynamic


def _read_sse_partition(stream):
    """One SSE skin partition record as a dict of numpy arrays."""
    nv, ntri, nbones, nstrips, wpv = struct.unpack('<5H', stream.read(10))
    part = {'bones': struct.unpack('<%dH' % nbones, stream.read(2 * nbones)), 'num_weights_per_vertex': wpv,
            'vertex_map': None, 'weights': None, 'bone_indices': None, 'triangles': None}
    if stream.read(1)[0]:
        part['vertex_map'] = np.frombuffer(stream.read(2 * nv), dtype='<u2').copy()
    if stream.read(1)[0]:
        part['weights'] = np.frombuffer(stream.read(4 * nv * wpv), dtype='<f4').reshape(nv, wpv).copy()
    strip_lens = struct.unpack('<%dH' % nstrips, stream.read(2 * nstrips))
    if stream.read(1)[0]:
        if nstrips:
            stream.read(2 * sum(strip_lens))
        else:
            part['triangles'] = np.frombuffer(stream.read(6 * ntri), dtype='<u2').reshape(ntri, 3).copy()
    if stream.read(1)[0]:
        part['bone_indices'] = np.frombuffer(stream.read(nv * wpv), dtype=np.uint8).reshape(nv, wpv).copy()
    stream.read(10)
    part['triangles_copy'] = np.frombuffer(stream.read(6 * ntri), dtype='<u2').reshape(ntri, 3).copy()
    return part


def install_sse_skin_partition(NifFormat):
    """Read the SSE NiSkinPartition layout (shared vertex buffer + partitions); writing it is refused.

    See: docs/commentary/asset_convert_nif.md#sse-format-nif-read-support
    """
    skp = NifFormat.NiSkinPartition
    base_read, base_write, base_size = skp.read, skp.write, skp.get_size

    def read(self, stream, data=None):
        """Read the SSE layout, else PyFFI's."""
        if not is_sse(data):
            base_read(self, stream, data=data)
            return
        start = stream.tell()
        nparts, dsize, vsize = struct.unpack('<III', stream.read(12))
        vdesc, = struct.unpack('<Q', stream.read(8))
        self.sse_vertex_desc = vdesc
        self.sse_num_vertices = dsize // vsize if vsize else 0
        for key, value in decode_sse_vertex_block(stream.read(dsize), self.sse_num_vertices, vdesc).items():
            setattr(self, key, value)
        self.sse_partitions = [_read_sse_partition(stream) for _p in range(nparts)]
        self._sse_size = stream.tell() - start

    def get_size(self, data=None):
        """The size read from an SSE file, else PyFFI's."""
        return self._sse_size if hasattr(self, '_sse_size') else base_size(self, data=data)

    def write(self, stream, data=None):
        """Refuse to write a partition read from an SSE file."""
        if hasattr(self, '_sse_size'):
            raise NifFormat.NifError('SSE-read NiSkinPartition is read-only: regenerate the partition '
                                     '(skin_retarget._regen_skin_partition) before writing')
        base_write(self, stream, data=data)

    skp.read, skp.get_size, skp.write = read, get_size, write


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def apply_behavior_patches(NifFormat):
    """Install every read/write override on `NifFormat`."""
    install_psys_serializer(NifFormat)
    install_strip_psys(NifFormat)
    install_mesh_psys(NifFormat)
    install_blend_interpolator_read(NifFormat)
    install_sse_shape_readers(NifFormat)
    install_sse_skin_partition(NifFormat)
    install_tangent_space(NifFormat)
