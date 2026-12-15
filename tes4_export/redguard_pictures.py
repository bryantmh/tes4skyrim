"""Redguard's screen pictures (ViewGXA's .GXA images) as notes that show them, in the list TMRgState reads.

Ported from TamrielMerge's BuildPictures and ReadGxa (RgEngine.cs), permission granted. A .GXA is GXlib's chunks
(4-byte tag, big-endian length): BPAL a 6-bit VGA palette, BBMP per frame an 18-byte header (width at 2, height at 4)
and the 8-bit pixels; the first frame is the picture. Each becomes a texture under `textures\\menus\\rg\\pictures\\`
and a note whose one page is the image, which TMRgState.ShowPicture opens.
See: docs/commentary/tes4_export_redguard.md#screen-pictures
"""

import struct

import numpy as np
from PIL import Image

from asset_convert.texture.image_transcode import encode_dds

from .record_types.common import escape_value

#: Under `textures\menus\` (where a TES4 book's IMG path is relative to).
PICTURE_FOLDER = 'rg/pictures'
#: A page's image width, as TamrielMerge sizes it.
PAGE_WIDTH = 440
#: BBMP frame header length.
FRAME_HEADER = 18
#: TES4 BOOK DATA.Flags: a scroll (a note), can't be taken.
NOTE_FLAGS = 0x01 | 0x02
TEACHES_NOTHING = 255
#: Titles by file name prefix (TamrielMerge's).
TITLES = (('stmap', 'Through the Telescope'), ('mirror', "The Mirror's Vision"))


def read_gxa(b: bytes) -> np.ndarray:
    """A .GXA's first image as an RGBA array (height x width x 4); ValueError when it has none."""
    palette = np.zeros((256, 4), np.uint8)
    palette[:, 3] = 255
    p = 0
    while p + 8 <= len(b):
        tag, length = b[p:p + 4], struct.unpack_from('>I', b, p + 4)[0]
        o = p + 8
        if tag == b'BPAL':
            n = min(256, (len(b) - o) // 3)
            vga = np.frombuffer(b, np.uint8, n * 3, o).reshape(n, 3).astype(np.uint32)
            palette[:n, :3] = np.minimum(255, vga * 255 // 63)
        elif tag == b'BBMP':
            w, h = struct.unpack_from('<HH', b, o + 2)
            if not w or not h or o + FRAME_HEADER + w * h > len(b):
                raise ValueError('bad BBMP')
            return palette[np.frombuffer(b, np.uint8, w * h, o + FRAME_HEADER).reshape(h, w)]
        elif tag == b'END ':
            break
        p = o + length
    raise ValueError('no BBMP')


def write_pictures(run, pictures: list, form_list, xmarker: str) -> tuple:
    """RGPictures: a note per picture (an XMarker where a file can't be read); (FormList FormID, unreadable count)."""
    textures = run.meshes.parent / 'textures' / 'menus' / PICTURE_FOLDER
    members, bad = [], 0
    for rel in pictures:
        stem = rel.rsplit('/', 1)[-1].rsplit('.', 1)[0].lower()
        try:
            rgba = read_gxa(run.library.files.read(rel))
        except ValueError:
            members.append(xmarker)
            bad += 1
            continue
        textures.mkdir(parents=True, exist_ok=True)
        (textures / f'{stem}.dds').write_bytes(encode_dds(Image.fromarray(rgba, 'RGBA')))
        h, w = rgba.shape[:2]
        title = next((t for prefix, t in TITLES if stem.startswith(prefix)), stem)
        page = (f'<p align="center"><IMG src="{PICTURE_FOLDER}/{stem}.png" width="{PAGE_WIDTH}" '
                f'height="{PAGE_WIDTH * h // max(1, w)}"></p>')
        fid = run.form_id(f'book:picture:{rel}')
        run.out['BOOK'].append((fid, [f'EditorID=RGPicture{stem.title().replace("_", "")}', f'FULL={escape_value(title)}',
                                      f'DESC={escape_value(page)}', f'DATA.Flags={NOTE_FLAGS}',
                                      f'DATA.Teaches={TEACHES_NOTHING}', 'DATA.Value=0', 'DATA.Weight=0']))
        members.append(fid)
    return form_list('RGPictures', members), bad
