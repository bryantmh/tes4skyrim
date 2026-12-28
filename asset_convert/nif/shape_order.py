"""The names of a converted NIF's shapes in the order Skyrim counts them, read without parsing the geometry.

See: docs/commentary/tes4_export_falloutnv.md#alternate-textures
"""
import struct

_VERSION, _USER = 0x14020007, 12
#: What the engine casts to a geometry, particle systems included.
_SHAPES = ('NiTriShape', 'NiTriStrips', 'BSTriShape', 'BSSubIndexTriShape', 'BSDynamicTriShape', 'BSLODTriShape',
           'BSSegmentedTriShape', 'NiParticleSystem', 'BSStripParticleSystem')
#: Flags, translation, rotation, scale and the collision reference of an NiAVObject.
_AV_BYTES = 4 + 12 + 36 + 4 + 4


def _header(data: bytes) -> tuple:
    """(each block's type, each block's offset, the string table) of a Skyrim NIF; ValueError for any other."""
    at = data.index(b'\n') + 1
    version, _endian, user, count, _stream = struct.unpack_from('<IBIII', data, at)
    if (version, user) != (_VERSION, _USER):
        raise ValueError('not a Skyrim NIF')
    at += 17
    for _ in range(3):
        at += 1 + data[at]
    types, at = _strings(data, at + 2, struct.unpack_from('<H', data, at)[0])
    kinds = [types[k & 0x7FFF] for k in struct.unpack_from(f'<{count}H', data, at)]
    sizes = struct.unpack_from(f'<{count}I', data, at + 2 * count)
    at += 6 * count
    names, at = _strings(data, at + 8, struct.unpack_from('<I', data, at)[0])
    at += 4 + 4 * struct.unpack_from('<I', data, at)[0]
    starts = [at]
    for size in sizes:
        starts.append(starts[-1] + size)
    return kinds, starts, names


def _strings(data: bytes, at: int, count: int) -> tuple:
    """(`count` length-prefixed strings at `at`, the offset past them)."""
    out = []
    for _ in range(count):
        size = struct.unpack_from('<I', data, at)[0]
        out.append(data[at + 4:at + 4 + size].decode('latin-1'))
        at += 4 + size
    return out, at


def _children(data: bytes, at: int) -> tuple:
    """The child block numbers of the NiNode at `at`."""
    extras = struct.unpack_from('<I', data, at + 4)[0]
    at += 8 + 4 * extras + 4 + _AV_BYTES
    count = struct.unpack_from('<I', data, at)[0]
    return struct.unpack_from(f'<{count}i', data, at + 4)


def shape_order(data: bytes) -> list:
    """Every shape's name, depth first from the root: the index a texture swap names is a place in this list."""
    kinds, starts, names = _header(data)
    order, todo = [], [0]
    while todo:
        block = todo.pop()
        if not 0 <= block < len(kinds):
            continue
        if kinds[block] in _SHAPES:
            name = struct.unpack_from('<i', data, starts[block])[0]
            order.append(names[name] if 0 <= name < len(names) else '')
        elif kinds[block].endswith('Node'):
            todo.extend(reversed(_children(data, starts[block])))
    return order
