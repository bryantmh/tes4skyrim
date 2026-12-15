"""``NifFormat.Data`` for the native NIF object model: whole-file read and write.

PyFFI's Data algorithm (version check, header, block loop, link fixing, footer; block ordering,
string table and header sizes on write) over the native ``Stream``/``Writer``, so each block is
read or written by one native call. The string table is insertion-ordered.

See: docs/commentary/asset_convert_nif_core.md
"""

import logging
import struct

_V_BLOCK_INDEX = 0x0303000D
_V_BLOCK_TYPES = 0x05000001
_V_BLOCK_TAG = 0x0A01006A
_V_BLOCK_SIZES = 0x14020007
_V_ENDIAN = 0x14000004
_V_USER = 0x0A010000

#: Longest sized string accepted on read.
_MAX_SIZED = 10000

#: (header line prefix, modification) of each NIF dialect; the version string follows the prefix.
_DIALECTS = ((b'NetImmerse File Format, Version ', None), (b'Gamebryo File Format, Version ', None),
             (b'NDSNIF....@....@...., Version ', 'ndoors'),
             (b'Joymaster HS1 Object Format - (JMI), Version ', 'jmihs1'))

#: The version integer a modified dialect writes in place of the real one.
_DIALECT_VERSION = {'neosteam': 0x08F35232, 'ndoors': 0x73615F67}

_LOG = logging.getLogger('nif.data')


# ---------------------------------------------------------------------------
# Version inspection
# ---------------------------------------------------------------------------


def _read_sized(stream) -> bytes:
    """One length-prefixed string."""
    length, = struct.unpack('<I', stream.read(4))
    if length > _MAX_SIZED:
        raise ValueError('string too long (0x%08X at 0x%08X)' % (length, stream.tell()))
    return stream.read(length)


def _sized(text: str) -> bytes:
    """`text` as a length-prefixed string."""
    raw = text.encode('ascii')
    return struct.pack('<I', len(raw)) + raw


def _dialect(line):
    """(version string, modification) of a NIF header line; ValueError when it is no NIF."""
    if line.startswith(b'NS'):
        return 'NS', 'neosteam'
    for prefix, modification in _DIALECTS:
        if line.startswith(prefix):
            return line[len(prefix):].decode('ascii'), modification
    raise ValueError('Not a NIF file.')


def _check_version_int(data, ver, version_str, ver_int) -> None:
    """Raise unless the header's version integer matches its text (Laxe Lore and dialects excepted)."""
    if ver_int == 0x5A000004 and ver == 0x14000004:
        data.modification = 'laxelore'
    elif data.modification in (None, 'jmihs1'):
        if ver_int != ver:
            raise ValueError('Corrupted NIF file: header version string %s does not correspond with header '
                             'version field 0x%08X.' % (version_str, ver_int))
    elif ver_int != _DIALECT_VERSION[data.modification]:
        raise ValueError('Corrupted NIF file: invalid %s version.'
                         % {'neosteam': 'NeoSteam', 'ndoors': 'Ndoors'}[data.modification])


def _user_versions(data, stream, ver) -> tuple:
    """(user version, user version 2) after the version integer, noting big-endian files."""
    if ver >= _V_ENDIAN and struct.unpack('<B', stream.read(1))[0] == 0:
        data._byte_order = '>'
    if ver < _V_USER:
        return 0, 0
    userver, = struct.unpack('<I', stream.read(4))
    if userver < 10:
        return userver, 0
    stream.read(4)
    return userver, struct.unpack('<I', stream.read(4))[0]


def inspect_version_only(self, stream):
    """Set version, user_version and user_version_2 from the stream's header; ValueError for no NIF.

    The stream position is restored.
    """
    pos = stream.tell()
    try:
        line = stream.readline(64).rstrip()
    finally:
        stream.seek(pos)
    self.modification = None
    version_str, self.modification = _dialect(line)
    ver = self.version_number(version_str)
    if ver not in self.versions.values():
        raise ValueError('Nif version %s not supported.' % version_str)
    userver = userver2 = 0
    if ver >= _V_BLOCK_INDEX:
        try:
            stream.readline(64)
            _check_version_int(self, ver, version_str, struct.unpack('<I', stream.read(4))[0])
            userver, userver2 = _user_versions(self, stream, ver)
        finally:
            stream.seek(pos)
    self.version, self.user_version, self.user_version_2 = ver, userver, userver2


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------


def _block_type_name(data, ns, stream, block_num):
    """The type name of the next block, consuming its tag or name from `stream`."""
    if data.version >= _V_BLOCK_TYPES:
        name = data.header.block_types[data.header.block_type_index[block_num] & 0xfff].decode('ascii')
        if data.version <= _V_BLOCK_TAG and not name.startswith('bhk'):
            dummy, = struct.unpack('<I', stream.read(4))
            if dummy != 0:
                raise ns.NifError('non-zero block tag 0x%08X at 0x%08X)' % (dummy, stream.tell()))
        return name
    return _read_sized(stream).decode('ascii')


def _top_level(data, stream):
    """Whether the next block is a root (pre-3.3.0.13 'Top Level Object' marker)."""
    if data.version >= _V_BLOCK_INDEX:
        return False
    pos = stream.tell()
    if _read_sized(stream) == b'Top Level Object':
        return True
    stream.seek(pos)
    return False


def _check_size(data, block, stream, block_num):
    """Skip the bytes the layout of `block` left unread."""
    if data.version < _V_BLOCK_SIZES:
        return
    extra = data.header.block_size[block_num] - block.get_size(data)
    if extra:
        _LOG.error('Block size check failed: corrupt NIF file or bad nif.xml?')
        _LOG.error('Skipping %i bytes in %s' % (extra, block.__class__.__name__))
        stream.seek(extra, 1)


def _read_block(data, ns, stream, block_num):
    """Read one block; returns (block_index, block, is_root), or None at the end marker."""
    is_root = _top_level(data, stream)
    name = _block_type_name(data, ns, stream, block_num)
    usage = access = None
    if name.startswith('NiDataStream\x01'):
        name, usage, access = name.split('\x01')
    block_index = block_num
    if data.version < _V_BLOCK_INDEX:
        if name == 'End Of File':
            return None
        block_index, = struct.unpack('<I', stream.read(4))
        if block_index in data._block_dct:
            raise ns.NifError('duplicate block index (0x%08X at 0x%08X)' % (block_index, stream.tell()))
    try:
        block = getattr(ns, name)()
    except AttributeError:
        raise ValueError("Unknown block type '%s'." % name) from None
    block.read(stream, data)
    if usage is not None:
        block.usage = int(usage)
        block.access.populate_attribute_values(int(access), data)
    _check_size(data, block, stream, block_num)
    return block_index, block, is_root


def _read_blocks(data, ns, stream):
    """Read every block into data.blocks / data._block_dct / data.roots."""
    block_num = 0
    while data.version < _V_BLOCK_INDEX or block_num < data.header.num_blocks:
        got = _read_block(data, ns, stream, block_num)
        if got is None:
            break
        block_index, block, is_root = got
        data._block_dct[block_index] = block
        data.blocks.append(block)
        if is_root:
            data.roots.append(block)
        block_num += 1


def _read_footer(data, ns, stream):
    """The footer (and a NeoSteam file's trailing zero byte)."""
    footer = ns.Footer()
    footer.read(stream, data)
    if data.modification == 'neosteam':
        extra, = struct.unpack('<B', stream.read(1))
        if extra != 0:
            raise ValueError('Expected trailing zero byte in footer, but got %i instead.' % extra)
    return footer


def _read_stream(data, ns, stream):
    """Read a whole file from a native Stream."""
    data.inspect_version_only(stream)
    data.header.read(stream, data)
    data.roots = []
    data._link_stack = []
    data._link_pos = 0
    data._string_list = list(data.header.strings)
    data._block_dct = {}
    data.blocks = []
    _read_blocks(data, ns, stream)
    footer = _read_footer(data, ns, stream)
    if stream.read(1):
        _LOG.error('End of file not reached: corrupt NIF file?')
    for block in data.blocks:
        block.fix_links(data)
    footer.fix_links(data)
    if data._link_pos != len(data._link_stack):
        raise ns.NifError('not all links have been popped from the stack (bug?)')
    if data.version >= _V_BLOCK_INDEX:
        data.roots.extend(footer.roots)


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------


def _make_block_list(data, ns, root, type_names, type_index):
    """Append `root`'s tree to data.blocks in PyFFI's order (Havok children first)."""
    if root in data._block_index_dct:
        return
    name = root.__class__.__name__
    if name == 'NiDataStream':
        name = 'NiDataStream\x01%i\x01%i' % (root.usage, root.access.get_attributes_values(data))
    if name not in type_names:
        type_names.append(name)
    type_index[root] = type_names.index(name)
    if isinstance(root, ns.bhkConstraint):
        for entity in root.entities:
            if entity is not None:
                _make_block_list(data, ns, entity, type_names, type_index)
    later = []
    for child in root.get_refs(data):
        if isinstance(child, ns.bhkRefObject) and not isinstance(child, ns.bhkConstraint):
            _make_block_list(data, ns, child, type_names, type_index)
        else:
            later.append(child)
    data._block_index_dct[root] = len(data.blocks) if data.version >= _V_BLOCK_INDEX else id(root)
    data.blocks.append(root)
    for child in later:
        _make_block_list(data, ns, child, type_names, type_index)


def _fill_array(array, values):
    """Resize a header array from its count and assign `values`."""
    array.update_size()
    for i, value in enumerate(values):
        array[i] = value


def _update_header(data, type_names, type_index):
    """Recompute the header's counts, block types, strings and block sizes."""
    header = data.header
    header.user_version = data.user_version
    header.user_version_2 = data.user_version_2
    header.num_blocks = len(data.blocks)
    header.num_block_types = len(type_names)
    _fill_array(header.block_types, type_names)
    _fill_array(header.block_type_index, [type_index[b] for b in data.blocks])
    header.num_strings = len(data._string_list)
    header.max_string_length = max((len(s) for s in data._string_list), default=0)
    _fill_array(header.strings, data._string_list)
    _fill_array(header.block_size, [b.get_size(data) for b in data.blocks])


def _write_blocks(data, writer):
    """Write every block with its pre-block marker, tag or name."""
    old = data.version < _V_BLOCK_INDEX
    for block in data.blocks:
        if old and any(block is r for r in data.roots):
            writer.write(_sized('Top Level Object'))
        if data.version >= _V_BLOCK_TYPES:
            if data.version <= _V_BLOCK_TAG:
                writer.write(b'\x00\x00\x00\x00')
        else:
            writer.write(_sized(block.__class__.__name__))
        if old:
            writer.write(struct.pack('<i', data._block_index_dct[block]))
        block.write(writer, data)
    if old:
        writer.write(_sized('End Of File'))


def _write(data, ns, core, stream):
    """Write the tree at data.roots through a native Writer (deterministic string table)."""
    data.blocks = []
    data._block_index_dct = {}
    type_names, type_index, strings = [], {}, []
    for root in data.roots:
        _make_block_list(data, ns, root, type_names, type_index)
        for block in root.tree():
            strings.extend(block.get_strings(data))
    data._string_list = list(dict.fromkeys(strings))
    data._string_index = {s: i for i, s in enumerate(data._string_list)}
    _update_header(data, type_names, type_index)
    footer = ns.Footer()
    footer.num_roots = len(data.roots)
    _fill_array(footer.roots, data.roots)
    writer = core.Writer()
    data.header.write(writer, data)
    _write_blocks(data, writer)
    footer.write(writer, data)
    if data.modification == 'neosteam':
        writer.write(b'\x00')
    stream.write(writer.getvalue())


# ---------------------------------------------------------------------------
# The class
# ---------------------------------------------------------------------------


def _uint(value):
    """A version field value: None, or an int in 0..0xFFFFFFFF."""
    if value is None:
        return None
    value = int(value)
    if not 0 <= value <= 0xFFFFFFFF:
        raise ValueError('value out of range (0 - 4294967295): %i' % value)
    return value


def _version_property(name):
    """A property storing a version field checked by `_uint`."""
    slot = '_%s_value' % name
    return property(lambda self: getattr(self, slot), lambda self, value: setattr(self, slot, _uint(value)))


def _replace_global_node(self, oldbranch, newbranch, edge_filter=None):
    """Put `newbranch` wherever `oldbranch` is a root or referenced below one."""
    for i, root in enumerate(self.roots):
        if root is oldbranch:
            self.roots[i] = newbranch
        else:
            root.replace_global_node(oldbranch, newbranch)


def _global_iterator(self, edge_filter=None):
    """Self, then every block below each root, depth first (repeats included)."""
    yield self
    for root in self.roots:
        yield from root.get_global_iterator()


def _class_body(ns, core):
    """The Data class's methods over namespace `ns` and native module `core`."""

    def __init__(self, version=0x04000002, user_version=0, user_version_2=0):
        """An empty NIF document of `version` and user versions."""
        self.version, self.user_version, self.user_version_2 = version, user_version, user_version_2
        self.header = ns.Header()
        self.roots = []
        self.blocks = []
        self.modification = None

    def read(self, stream):
        """Read a NIF file from `stream` (left after the file)."""
        if isinstance(stream, core.Stream):
            _read_stream(self, ns, stream)
            return
        start = stream.tell()
        native = core.Stream(stream.read())
        try:
            _read_stream(self, ns, native)
        finally:
            stream.seek(start + native.tell())

    def inspect(self, stream):
        """Read only the version and header; the stream position is restored."""
        pos = stream.tell()
        try:
            native = core.Stream(stream.read())
            self.inspect_version_only(native)
            self.header.read(native, self)
        finally:
            stream.seek(pos)

    return {'__init__': __init__, 'read': read, 'inspect': inspect,
            'write': lambda self, stream: _write(self, ns, core, stream)}


def make_data_class(ns, core):
    """The NifFormat.Data class: a whole NIF document over namespace `ns`."""
    body = _class_body(ns, core)
    body.update(__module__=__name__, __doc__='A NIF document: header, root blocks and every block below them.',
                version=_version_property('version'), user_version=_version_property('user_version'),
                user_version_2=_version_property('user_version_2'), inspect_version_only=inspect_version_only,
                version_number=staticmethod(ns.version_number), versions=ns.versions,
                get_global_child_nodes=lambda self, edge_filter=None: iter(self.roots),
                get_global_iterator=_global_iterator, replace_global_node=_replace_global_node,
                modification=None, _byte_order='<', _link_stack=None, _block_dct=None, _string_list=None,
                _block_index_dct=None)
    return type('Data', (), body)
