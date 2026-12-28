"""Weathers and climates built from a Skyrim.esm record: an export names it (`Template=Skyrim:<hex>`) and the
colors of its own sky per time of day (`Look.<time>.<part>=r,g,b`).

See: docs/commentary/tes5_import_weather.md#templated-weathers
"""

import functools
import mmap
import os
import struct

from asset_convert.sources.skyrim_assets import find_skyrim_data

from ..base.tes5_reader import records
from .common import get_float, get_formid, get_int, get_str, pack_record, pack_string_subrecord, pack_subrecord

TIMES = ('Sunrise', 'Day', 'Sunset', 'Night')
#: NAM0 slots written as authored: upper sky, near fog, ambient, sunlight, lower sky, horizon, far fog.
SLOTS = ((0, 'Sky'), (1, 'Fog'), (3, 'Ambient'), (4, 'Sun'), (7, 'Low'), (8, 'Horizon'), (12, 'Horizon'))
#: NAM0 slots of the distant clouds, recolored like the cloud layers.
CLOUD_SLOTS = (10, 11)
#: How far a recolored cloud or ambient direction moves to the authored hue, and to a cloud's authored brightness.
STRENGTH, CLOUD_SHARE = 0.85, 0.5
#: Byte offset, in a DALC block, of the light from below.
FROM_BELOW = 20


@functools.lru_cache(maxsize=None)
def template_subs(signature: bytes, form_id: int) -> tuple:
    """((tag, data), ...) of a Skyrim.esm record; LookupError when the install has none."""
    path = os.path.join(find_skyrim_data() or '', 'Skyrim.esm')
    with open(path, 'rb') as fh, mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ) as raw:
        for rec in records(raw, signature):
            if rec.form_id == form_id:
                return tuple((bytes(tag), bytes(data)) for tag, data in rec.subs())
    raise LookupError(f'{signature.decode()} {form_id:08X} is not in {path}')


def _luminance(rgb) -> float:
    """Perceived brightness of a color, 0..255."""
    return 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]


def recolor(template, authored, share: float = 0.0) -> bytes:
    """`template` moved to the authored hue, its brightness moved toward the authored one by `share`."""
    own, want = max(_luminance(template), 1.0), max(_luminance(authored), 1.0)
    level = own ** (1 - share) * want ** share
    return bytes(min(round((1 - STRENGTH) * t * level / own + STRENGTH * a * level / want), 255)
                 for t, a in zip(template, authored))


def _paint(data: bytes, offsets, authored, share: float) -> bytes:
    """`data` with the RGB at each offset recolored."""
    out = bytearray(data)
    for at in offsets:
        out[at:at + 3] = recolor(out[at:at + 3], authored, share)
    return bytes(out)


def _looks(rec: dict) -> list:
    """Per time of day, {part: (r, g, b)} of the authored sky."""
    return [{key.rsplit('.', 1)[1]: tuple(int(v) for v in value.split(','))
             for key, value in rec.items() if key.startswith(f'Look.{time}.')} for time in TIMES]


def _painted(tag: bytes, data: bytes, looks: list, haze: float, dalc: int) -> bytes:
    """One weather subrecord in the authored colors; `dalc` counts the DALC blocks before it (one per time)."""
    if tag == b'NAM0':
        out = bytearray(data)
        for time, look in enumerate(looks):
            for slot, part in SLOTS:
                at = (slot * 4 + time) * 4
                out[at:at + 3] = bytes(look[part])
        data = bytes(out)
        for time, look in enumerate(looks):
            data = _paint(data, [(slot * 4 + time) * 4 for slot in CLOUD_SLOTS], look['Clouds'], 0.0)
    elif tag == b'PNAM':
        for time, look in enumerate(looks):
            data = _paint(data, range(time * 4, len(data), 16), look['Clouds'], CLOUD_SHARE)
    elif tag == b'DALC':
        data = _paint(data, range(0, FROM_BELOW, 4), looks[dalc]['Ambient'], 0.0)
        data = _paint(data, (FROM_BELOW,), looks[dalc]['Bounce'], 0.0)
    elif tag == b'FNAM':
        near_day, far_day, near_night, far_night = struct.unpack_from('<4f', data)
        data = struct.pack('<4f', near_day, far_day * haze, near_night, far_night * haze) + data[16:]
    return data


def templated_weather(rec: dict) -> bytes:
    """The WTHR of a record with a `Template`: Skyrim's weather in the record's own sky colors,
    with the image spaces of the weather its `Grading` names, `Grading.Night` by night."""
    haze = get_float(rec, 'Look.Haze', 1.0)
    grading = dict(template_subs(b'WTHR', get_formid(rec, 'Grading')))[b'IMSP'][:12]
    grading += struct.pack('<I', get_formid(rec, 'Grading.Night'))
    looks, subs, dalc = _looks(rec), pack_string_subrecord('EDID', get_str(rec, 'EditorID')), 0
    for tag, data in template_subs(b'WTHR', get_formid(rec, 'Template')):
        if tag != b'EDID':
            subs += pack_subrecord(tag.decode('ascii'), grading if tag == b'IMSP' else _painted(tag, data, looks, haze, dalc))
            dalc += tag == b'DALC'
    return pack_record('WTHR', get_formid(rec, 'FormID'), 0, subs)


def templated_climate(rec: dict) -> bytes:
    """The CLMT of a record with a `Template`: Skyrim's climate with the record's own weathers."""
    weathers = b''.join(struct.pack('<IiI', get_formid(rec, f'Weather[{i}].FormID'),
                                    get_int(rec, f'Weather[{i}].Chance'), 0) for i in range(get_int(rec, 'WeatherCount')))
    subs = pack_string_subrecord('EDID', get_str(rec, 'EditorID'))
    for tag, data in template_subs(b'CLMT', get_formid(rec, 'Template')):
        if tag != b'EDID':
            subs += pack_subrecord(tag.decode('ascii'), weathers if tag == b'WLST' else data)
    return pack_record('CLMT', get_formid(rec, 'FormID'), 0, subs)
