"""The Redguard models the visual overhaul draws with Skyrim's own meshes, made from the player's game.

Skyrim's files may not be passed on, so the pack holds none of this: the Meshes step builds each one from the installed
Skyrim. A static keeps its converted collision and takes Skyrim's shapes, turned, scaled and set where the model stood;
an item is Skyrim's whole file, physics included, at its own size, and so is a cliff, but for the picture of its rock.

redguard_swaps.json gives each its `mesh` and, where needed: `scale`, `turn` (degrees about z), `lean` (about x, first),
`lay` (a matrix instead), `parts` (the shapes' names), `fit`, `color` (its mean) with `keep_hue`, `emblem`, `liquid`, `animal`.
See: docs/commentary/assets_redguard_visual_overhaul.md#skyrim-swaps
"""
import io
import json
import math
from collections import defaultdict
from pathlib import Path

import numpy as np
from PIL import Image

from asset_convert.nif.render_shapes import (bake, diffuse_of, lighting_of, nif_bytes, place, points_of,
                                             replace_geometry, shapes_of)
from asset_convert.nif.rigged import rig_geometry
from asset_convert.nif.sse_nif import read_nif
from asset_convert.sources import output_files
from asset_convert.sources.skyrim_assets import get_asset_bytes
from asset_convert.texture.image_transcode import encode_dds

from .redguard_emblem import drawn_with, engraved
from .redguard_swap_animals import ANIMALS
from .redguard_swap_far import far_meshes
from .redguard_swap_strata import FOLDER, layered

#: The swaps, `statics` and `items`, by model name, and the `scenery` by the name it gets.
TABLE = json.loads(Path(__file__).with_name('redguard_swaps.json').read_text(encoding='utf-8'))
#: Where the recolored textures and the pieces of scenery go inside the mod.
TEX_DIR, SCENERY_DIR = 'textures/redguard/skyrim_swaps', 'meshes/redguard/scenery'
#: The share of a recolored texel that keeps its own hue.
KEEP_HUE = .35


def write_swaps(folder: Path, converted: Path) -> list:
    """Write every swap into the mod `folder`, over the models of the converted game `converted`; the paths written."""
    held, files, missing = defaultdict(list), {}, []
    for rel in output_files.files_under(converted / 'meshes' / 'redguard', '.nif'):
        path = 'meshes/redguard/' + rel.replace('\\', '/').lower()
        held[Path(path).stem].append(path)
    for name, how in {**TABLE['statics'], **TABLE['items']}.items():
        raw = get_asset_bytes(f'meshes/{how["mesh"]}.nif') if held[name] else b''
        if raw is None:
            missing.append(name)
            continue
        for rel in held[name]:
            files[rel] = item_swap(how, raw, files) if name in TABLE['items'] else \
                static_swap(name, how, raw, converted / rel, files)
    for name, how in TABLE['scenery'].items():
        raw = get_asset_bytes(f'meshes/{how["mesh"]}.nif')
        if raw is None:
            missing.append(name)
        else:
            files[f'{SCENERY_DIR}/{name}.nif'] = cliff_swap(name, how, raw, files)
            files.update({f'{SCENERY_DIR}/{name}{end}.nif': data for end, data in
                          far_meshes(raw, lambda shapes, name=name: layered(shapes, name, far=True)).items()})
    for rel, data in files.items():
        target = folder / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    print(f"  Skyrim's own meshes: {len(files)} files" + (f', not in this game: {missing}' if missing else ''))
    return sorted(files)


def is_swap(rel: str) -> bool:
    """Whether a file of the mod is made from Skyrim's, so it must never be packed."""
    path = Path(rel.lower())
    return path.as_posix().startswith(TEX_DIR) or any(path.stem.split('_far')[0] in own for own in TABLE.values())


def item_swap(how: dict, raw: bytes, files: dict) -> bytes:
    """Skyrim's own file, recolored if the table asks."""
    data = read_nif(raw)
    for shape in shapes_of(data):
        recolored(shape, how, files)
    return nif_bytes(data)


def cliff_swap(name: str, how: dict, raw: bytes, files: dict) -> bytes:
    """Skyrim's own cliff, physics included, as layered sandstone; the dirt on it is recolored."""
    shapes = layered(shapes_of(read_nif(raw)), name)
    for shape in shapes:
        if not diffuse_of(shape).startswith(FOLDER.as_posix()):
            recolored(shape, how, files)
    return replace_geometry(raw, shapes)


def static_swap(name: str, how: dict, raw: bytes, model: Path, files: dict) -> bytes:
    """The converted `model` with Skyrim's shapes for its own, standing where it stood."""
    source, parts = output_files.read_bytes(model), how.get('parts')
    old = shapes_of(read_nif(source))
    if 'animal' in how:
        return animal_swap(how, raw, source, old, files)
    shapes = [s for s in shapes_of(read_nif(raw)) if parts is None or s.name.decode('latin1') in parts]
    place(shapes, turn_of(how) * how.get('scale', 1.0), np.vstack([points_of(s) for s in old]), how.get('fit', 'base'))
    for shape in shapes:
        recolored(shape, how, files)
    if 'emblem' in how:
        stone = next(s for s in shapes if s.name.decode('latin1') == how['emblem'])
        data = model.parents[3]
        front, *pages = engraved(stone, old, lambda path: picture(get_asset_bytes(path)),
                                 lambda shape: picture(output_files.read_bytes(data / diffuse_of(shape))))
        files.update({f'{TEX_DIR}/{name}{suffix}.dds': dds(page) for suffix, page in zip(('', '_n'), pages)})
        shapes.append(drawn_with(front, f'{TEX_DIR}/{name}'))
    if 'liquid' in how:
        shapes.append(liquid(old, how['liquid']))
    return replace_geometry(source, shapes)


def animal_swap(how: dict, raw: bytes, source: bytes, old: list, files: dict) -> bytes:
    """The converted file `source` drawn with one of Skyrim's animals, moving by itself where the shapes `old` stood."""
    shaped, rigged = ANIMALS[how['animal']]
    shapes = shaped(raw)
    place(shapes, turn_of(how) * how.get('scale', 1.0), np.vstack([points_of(s) for s in old]), how.get('fit', 'base'))
    for shape in shapes:
        recolored(shape, how, files)
    return rig_geometry(source, shapes, rigged(shapes))


def liquid(old: list, how: dict):
    """The source's own liquid, `size` times as wide, standing `up` from the vessel's foot."""
    surface = next(s for s in old if how['texture'] in diffuse_of(s))
    foot = min(points_of(s)[:, 2].min() for s in old)
    points = points_of(surface)
    middle = (points.min(0) + points.max(0)) / 2
    bake(surface, np.diag([how['size'], how['size'], 1.0]), np.array((0.0, 0.0, foot + how['up'] - middle[2])))
    return surface


def turn_of(how: dict):
    """The rotation a swap asks for."""
    if 'lay' in how:
        return np.array(how['lay'], float)
    turn, lean = math.radians(how.get('turn', 0)), math.radians(how.get('lean', 0))
    about_z = np.array([[math.cos(turn), -math.sin(turn), 0], [math.sin(turn), math.cos(turn), 0], [0, 0, 1]])
    return about_z @ np.array([[1, 0, 0], [0, math.cos(lean), -math.sin(lean)], [0, math.sin(lean), math.cos(lean)]])


def recolored(shape, how: dict, files: dict) -> None:
    """Point a shape at its texture brought to the table's `color`, adding that texture to `files` (once, if shapes share it)."""
    path = diffuse_of(shape)
    if 'color' not in how or path.startswith(TEX_DIR):
        return
    rel = f'{TEX_DIR}/{Path(path).stem}_{"%02x%02x%02x" % tuple(how["color"])}.dds'
    if rel not in files:
        files[rel] = dds(tinted(picture(get_asset_bytes(path)), how['color'], how.get('keep_hue', KEEP_HUE)))
    lighting_of(shape).texture_set.textures[0] = rel.replace('/', '\\').encode()


def tinted(image, color, keep_hue: float):
    """`image` with the mean `color`, its light and dark kept, and `keep_hue` of its own hues."""
    rgb = image[..., :3]
    light, own = rgb.mean(-1, keepdims=True), rgb / np.maximum(rgb.reshape(-1, 3).mean(0), 1)
    out = image.copy()
    out[..., :3] = (keep_hue * own + (1 - keep_hue) * light / max(light.mean(), 1)) * np.array(color, float)
    return out


def picture(raw: bytes):
    """A texture as an RGBA float array."""
    with Image.open(io.BytesIO(raw)) as image:
        return np.array(image.convert('RGBA'), np.float32)


def dds(image) -> bytes:
    """DDS bytes of a float RGBA array."""
    return encode_dds(Image.fromarray(np.clip(image, 0, 255).astype(np.uint8), 'RGBA'))
