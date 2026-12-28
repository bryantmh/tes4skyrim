"""FO3/FNV alternate textures on a converted record: MODS and its MO2S-MO5S siblings, by shape of OUR mesh.

Skyrim swaps by the shape's place in the model alone, and a converted mesh can hold its shapes in another order,
so each place is looked up by the authored shape name.
See: docs/commentary/tes4_export_falloutnv.md#alternate-textures
"""
import os
import struct
from functools import lru_cache

from asset_convert.nif.shape_order import shape_order
from asset_convert.sources import output_files

from ..base.text_reader import get_formid, get_int, get_str
from ..base.writer import pack_subrecord

_WORLD = ('Male.WorldModel', 'Male.BipedModel', 'Female.WorldModel', 'Female.BipedModel')
#: Output type -> {a model subrecord: (its swaps' subrecord, the export keys whose model it may hold, in order)}.
_BY_TYPE = {'ARMO': {b'MOD2': ('MO2S', _WORLD), b'MOD4': ('MO4S', ('Female.WorldModel',))}}
#: The same for every other type.
_MODEL = {b'MODL': ('MODS', ('Model',))}
#: The texture hashes of a model, which come between it and its swaps.
_HASHES = (b'MODT', b'MO2T', b'MO4T')

#: The output root the converted meshes are read from, and its folders.
_OUT = {'root': '', 'folders': ()}


def load_swap_meshes(out_root: str) -> None:
    """Read converted meshes from the output folders under `out_root` from now on."""
    _OUT['root'] = out_root or ''
    _OUT['folders'] = tuple(sorted(os.listdir(out_root))) if out_root and os.path.isdir(out_root) else ()
    _shapes.cache_clear()


@lru_cache(maxsize=None)
def _shapes(model: str) -> tuple:
    """The shape names of converted mesh `model` (relative to Meshes) in the engine's order; () when there is none."""
    for folder in _OUT['folders']:
        path = os.path.join(_OUT['root'], folder, 'meshes', *model.replace('\\', '/').split('/'))
        if output_files.exists(path):
            return tuple(shape_order(output_files.read_bytes(path)))
    return ()


def _place(shapes: tuple, name: str, nth: int, authored: int) -> int:
    """Where the `nth` shape called `name` sits; `authored` when the mesh is not there, -1 when the shape is not."""
    if not shapes:
        return authored
    places = [i for i, shape in enumerate(shapes) if shape.lower() == name.lower()]
    return places[min(nth, len(places) - 1)] if places else -1


def pack_swaps(rec: dict, key: str, sig: str, model: str) -> bytes:
    """Subrecord `sig`: the swaps `rec` authors under `key` (`Model`, `Male.BipedModel`...) as places in `model`."""
    entries, names = [], []
    while (name := rec.get(f'{key}.MODS[{len(names)}].Shape')) is not None:
        swap = f'{key}.MODS[{len(names)}]'
        place = _place(_shapes(model.lower()), name, names.count(name), get_int(rec, f'{swap}.Index'))
        texture = get_formid(rec, f'{swap}.TextureSet')
        names.append(name)
        if place >= 0 and texture:
            shape = name.encode('latin-1', 'replace')
            entries.append(struct.pack('<I', len(shape)) + shape + struct.pack('<II', texture, place))
    return pack_subrecord(sig, struct.pack('<I', len(entries)) + b''.join(entries)) if entries else b''


def _swaps_of(rec: dict, sig: bytes, model: bytes, models: dict) -> bytes:
    """The swaps that follow model subrecord `sig` holding `model`, or b''."""
    swap_sig, keys = models[sig]
    key = next((k for k in keys if get_str(rec, f'{k}.MODL')), '')
    return pack_swaps(rec, key, swap_sig, model.rstrip(b'\0').decode('cp1252', 'replace')) if key else b''


def with_texture_swaps(rec: dict, record: bytes) -> bytes:
    """`record` (a packed record) with the swaps of each of its models after that model and its hashes."""
    if not any('.MODS[0].' in key for key in rec):
        return record
    models = _BY_TYPE.get(record[:4].decode('ascii', 'replace'), _MODEL)
    body, due, pos = b'', b'', 24
    while pos + 6 <= len(record):
        sig, end = record[pos:pos + 4], pos + 6 + struct.unpack_from('<H', record, pos + 4)[0]
        if sig not in _HASHES:
            body, due = body + due, b''
        body += record[pos:end]
        if sig in models:
            due = _swaps_of(rec, sig, record[pos + 6:end], models)
        pos = end
    body += due
    return record[:4] + struct.pack('<I', len(body)) + record[8:24] + body
