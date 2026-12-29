"""Hair's strand layer blended into its diffuse, which Skyrim's hair shader has no slot for.

Oblivion, Fallout 3 and New Vegas ship `<hair>_hl.dds` beside a nearly flat
`<hair>.dds` and draw lerp(diffuse, layer, layer alpha) * 2 * hair color.

See: docs/commentary/asset_convert_facegen.md#hair-strand-layer
"""

import io
from pathlib import Path

import numpy as np
from PIL import Image

from asset_convert.sources import output_files, source_files
from asset_convert.texture.dds_rgb import open_image
from asset_convert.texture.image_transcode import encode_dds

_HAIR = Path('characters') / 'hair'
_LAYER = '_hl.dds'


def blended(diffuse: Image.Image, layer: Image.Image) -> Image.Image:
    """The diffuse with its layer over it, at the larger one's size; transparency stays the diffuse's."""
    size = max(diffuse.size, layer.size)
    base, top = (np.asarray(im.convert('RGBA').resize(size), dtype=np.float64) for im in (diffuse, layer))
    weight = top[..., 3:] / 255.0
    out = np.concatenate([base[..., :3] * (1 - weight) + top[..., :3] * weight, base[..., 3:]], axis=2)
    return Image.fromarray(out.round().astype(np.uint8), 'RGBA')


def run(tex_src, tex_dst) -> int:
    """Write every hair diffuse of a texture tree that has a strand layer; how many."""
    folder, done = Path(tex_src) / _HAIR, 0
    names = map(str, source_files.relative_paths(folder, _LAYER)) if source_files.is_dir(folder) else []
    for name in names:
        plain = name[:-len(_LAYER)] + '.dds'
        if not source_files.exists(folder / plain):
            continue
        pair = [open_image(io.BytesIO(source_files.read_bytes(folder / n))) for n in (plain, name)]
        output_files.write_output(Path(tex_dst) / str(_HAIR) / plain, encode_dds(blended(*pair)))
        done += 1
    return done
