"""A LAND's per-vertex alpha opacities, packed into one string per layer at parse time.

The export writes each painted vertex as two keys (`Layer[i].VT[j].Pos`, `.Opacity`); a parsed
Oblivion LAND carried ~2,400 of them. They become `Layer[i].VT`, the same text tokens in `j` order
as `"pos opacity pos opacity ..."`, so equal layers stay equal strings for the override diff.
See: docs/commentary/performance.md#land-vertex-packing
"""

import sys

#: The key infix that marks a per-vertex alpha field.
VERTEX_INFIX = '.VT['

#: The per-vertex fields, in the order a packed pair holds them.
VERTEX_FIELDS = ('Pos', 'Opacity')


def _split_vertex_key(key: str):
    """('Layer[i]', j, field index) of a per-vertex key, else None."""
    at = key.find(VERTEX_INFIX)
    if at < 0:
        return None
    close = key.find(']', at)
    field = key[close + 2:]
    if field not in VERTEX_FIELDS or not key[at + 4:close].isdigit():
        return None
    return key[:at], int(key[at + 4:close]), VERTEX_FIELDS.index(field)


def pack_land_vertices(record: dict) -> dict:
    """`record` with every `Layer[i].VT[j].*` pair folded into one `Layer[i].VT` string."""
    out, layers = {}, {}
    for key, value in record.items():
        split = _split_vertex_key(key)
        if split is None:
            out[key] = value
            continue
        layer, j, field = split
        layers.setdefault(layer, {}).setdefault(j, ['0', '0'])[field] = value
    for layer, entries in layers.items():
        out[sys.intern(layer + '.VT')] = ' '.join(
            f'{pair[0]} {pair[1]}' for _, pair in sorted(entries.items()))
    return out


def vertex_pairs(record: dict, layer: str, count: int) -> list:
    """The first `count` (pos text, opacity text) pairs of a packed layer."""
    tokens = (record.get(layer + '.VT') or '').split()
    return list(zip(tokens[0:2 * count:2], tokens[1:2 * count:2]))
