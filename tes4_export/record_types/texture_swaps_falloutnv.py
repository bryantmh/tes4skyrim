"""FO3/FNV alternate textures: the texture sets a record puts on named shapes of its model.

See: docs/commentary/tes4_export_falloutnv.md#alternate-textures
"""
import struct

from ..tes4_reader import Record, get_formid_str, get_subrecord


def emit_texture_swaps(lines: list, key: str, rec: Record, sig: str = 'MODS'):
    """Subrecord `sig` as `key`[i]: each swapped shape's name, texture set and index in the model."""
    swaps = get_subrecord(rec, sig)
    if not swaps:
        return
    at = 4
    for i in range(struct.unpack_from('<I', swaps.data, 0)[0]):
        size = struct.unpack_from('<I', swaps.data, at)[0]
        name = swaps.data[at + 4:at + 4 + size].decode('latin-1')
        texture, index = struct.unpack_from('<II', swaps.data, at + 4 + size)
        at += 12 + size
        lines.append(f"{key}[{i}].Shape={name}")
        lines.append(f"{key}[{i}].TextureSet={get_formid_str(texture)}")
        lines.append(f"{key}[{i}].Index={index}")
