"""FaceGen's control file (`si.ctl`): which way in face space is older.

Every game ships the same file. After a 32-byte header come the linear
controls of each (geometry or texture, symmetric or not) basis, then age and
gender as a direction and an offset per race set and basis.

See: docs/commentary/asset_convert_facegen.md#age-and-dirt
"""

import struct
from pathlib import Path

import numpy as np

from asset_convert.sources import source_files
from output_layout import assets_for

#: Where an export keeps the control file.
_CTL = 'misc/facegen/si.ctl'

_HEADER = 32


def read_age_axis(data: bytes) -> tuple:
    """(50 weights, offset): a face's age is offset + weights . its symmetric shape coefficients."""
    dims, at = struct.unpack_from('<4I', data, 16), _HEADER
    for size in dims:
        count = struct.unpack_from('<I', data, at)[0]
        at += 4
        for _ in range(count):
            at += size * 4
            at += 4 + struct.unpack_from('<I', data, at)[0]
    weights = np.frombuffer(data, '<f4', dims[0], at).astype(np.float64)
    return weights, struct.unpack_from('<f', data, at + dims[0] * 4)[0]


def load_age_axis(export_dirs):
    """The age axis from the first export folder that ships the control file, or None."""
    for folder in export_dirs:
        path = Path(assets_for(folder)) / _CTL
        if source_files.exists(path):
            return read_age_axis(source_files.read_bytes(path))
    return None
