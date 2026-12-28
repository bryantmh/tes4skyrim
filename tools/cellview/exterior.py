"""A whole exterior worldspace as built, for cellview's world page: its land, ground picture, water and placed models.

Everything is read from the converted plugins and their mods in `output/`, loose files before archives, so the page shows
what the game would load. Models are read once, in parallel, and kept in `temp/cellview_world/` by their files' signatures.
See: docs/reference/python_tools.md#world-view
"""
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from dataclasses import dataclass, field
from functools import lru_cache
import hashlib
import io
import json
import os
from pathlib import Path
import struct

import numpy as np
from PIL import Image

from asset_convert.nif.sse_nif import read_nif
from asset_convert.sources import output_files
from asset_convert.sources.skyrim_assets import get_asset_bytes
from tes5_import.base.tes5_reader import masters, walk, zstr
from tools.nif.nif_render import collect_shapes

ROOT = Path(__file__).resolve().parents[2]
OUTPUT, CACHE = ROOT / 'output', ROOT / 'temp/cellview_world'
#: The records whose models are drawn where they stand.
DRAWN = (b'STAT', b'ACTI', b'TREE', b'FLOR', b'DOOR', b'CONT', b'MSTT', b'FURN', b'MISC', b'INGR')
WANTED = (b'WRLD', b'CELL', b'REFR', b'LAND', b'LTEX', b'TXST', *DRAWN)
#: Land vertices along a cell's side, units between them, and units a ground texture repeats over.
SIDE, STEP, REPEAT = 32, 128.0, 4096 / 12
#: Vertices along a quadrant's side, and one entry of VTXT.
QUAD, SPOT = 17, np.dtype([('at', '<u2'), ('unused', '<u2'), ('opacity', '<f4')])
#: Pixels along the ground picture's longer side, and along a ground texture read for it and a model's texture.
PICTURE, GROUND, SKIN = 4096, 64, 512
#: Land the plugins do not hold.
NOTHING = -2048.0
#: Initially disabled or deleted: not standing there.
GONE = 0x800 | 0x20
#: Raised when a cached model's layout changes.
FORMAT = 1


# ----------------------------------------------------------------------------
# The plugins
# ----------------------------------------------------------------------------

@dataclass
class World:
    """One worldspace's records out of a list of plugins, each form named (plugin, object id)."""

    mods: list
    cells: dict = field(default_factory=dict)
    lands: dict = field(default_factory=dict)
    refs: dict = field(default_factory=dict)
    models: dict = field(default_factory=dict)
    grounds: dict = field(default_factory=dict)
    sets: dict = field(default_factory=dict)


def plugin_file(name: str) -> Path:
    """The converted plugin `name`, in the mod folder of its name or of its name without the extension."""
    found = [p for p in (OUTPUT / name / name, OUTPUT / Path(name).stem / name) if p.is_file()]
    if not found:
        raise FileNotFoundError(f'{name} is not converted in {OUTPUT}')
    return found[0]


class Reader:
    """Adds one plugin's records to a World."""

    def __init__(self, world: World, path: Path, editor_id: str, space=None):
        """`editor_id` names the worldspace; `space` is its form when an earlier plugin made it."""
        self.world, self.editor_id, self.space = world, editor_id.lower(), space
        self.raw = path.read_bytes()
        self.names = [name.lower() for name in masters(self.raw)] + [path.name.lower()]

    def key(self, form_id: int) -> tuple:
        """(plugin, object id) of a form as this plugin numbers it."""
        return self.names[min(form_id >> 24, len(self.names) - 1)], form_id & 0xFFFFFF

    def read(self) -> tuple:
        """Take every record that the worldspace or its models need; the worldspace's form."""
        for rec, stack in walk(self.raw, *WANTED):
            if rec.sig == b'WRLD':
                if rec.string(b'EDID').lower() == self.editor_id:
                    self.space = self.key(rec.form_id)
            elif rec.sig in (b'CELL', b'REFR', b'LAND'):
                if stack.worldspace is not None and self.key(stack.worldspace) == self.space:
                    self.placed(rec, stack)
            else:
                self.base(rec)
        return self.space

    def placed(self, rec, stack) -> None:
        """A cell, a land or a reference of the worldspace."""
        key = self.key(rec.form_id)
        if rec.sig == b'CELL':
            grid = rec.sub(b'XCLC')
            if grid:
                self.world.cells[key] = struct.unpack_from('<2i', grid)
        elif rec.sig == b'LAND':
            self.world.lands[self.key(stack.cell)] = self.land(rec)
        elif rec.flags & GONE:
            self.world.refs.pop(key, None)
        else:
            scale = rec.sub(b'XSCL')
            self.world.refs[key] = (self.key(struct.unpack_from('<I', rec.sub(b'NAME'))[0]),
                                    struct.unpack_from('<6f', rec.sub(b'DATA')), struct.unpack('<f', scale)[0] if scale else 1.0)

    def base(self, rec) -> None:
        """A model's, a ground's or a texture set's record."""
        key = self.key(rec.form_id)
        if rec.sig == b'LTEX':
            named = rec.sub(b'TNAM')
            self.world.grounds[key] = self.key(struct.unpack('<I', named)[0]) if named else None
        elif rec.sig == b'TXST':
            self.world.sets[key] = rec.string(b'TX00')
        elif rec.sub(b'MODL'):
            self.world.models[key] = zstr(rec.sub(b'MODL')).replace(chr(92), '/').lower()

    def land(self, rec) -> tuple:
        """(33 x 33 heights or None, [(ground, quadrant, opacity at its 17 x 17 vertices or None for the base)])."""
        heights, layers = None, []
        for tag, data in rec.subs():
            if tag == b'VHGT':
                steps = np.frombuffer(data, np.int8, (SIDE + 1) ** 2, 4).reshape(SIDE + 1, -1).astype(float)
                steps[0, 0] += struct.unpack_from('<f', data)[0]
                steps[:, 0] = np.cumsum(steps[:, 0])
                heights = np.cumsum(steps, 1) * 8
            elif tag in (b'BTXT', b'ATXT'):
                ground, quadrant = struct.unpack_from('<IB', data)
                layers.append((self.key(ground), quadrant, None if tag == b'BTXT' else np.zeros(QUAD * QUAD)))
            elif tag == b'VTXT' and layers:
                spots = np.frombuffer(data, SPOT)
                layers[-1][2][spots['at']] = spots['opacity']
        return heights, layers


def load(plugins: tuple, editor_id: str) -> World:
    """The worldspace `editor_id` out of the converted `plugins`, later ones winning."""
    paths, space = [plugin_file(name) for name in plugins], None
    world = World([path.parent for path in paths])
    for path in paths:
        space = Reader(world, path, editor_id, space).read()
    if not world.lands:
        raise ValueError(f'{", ".join(plugins)} hold no land for {editor_id}')
    return world


def file_bytes(mods: list, rel: str):
    """The bytes of a Data-relative file out of the last mod that has it, else Skyrim's own, else None."""
    for mod in reversed(mods):
        if output_files.exists(mod / rel):
            return output_files.read_bytes(mod / rel)
    return get_asset_bytes(rel.replace('/', chr(92)))


# ----------------------------------------------------------------------------
# The land
# ----------------------------------------------------------------------------

def height_field(world: World) -> tuple:
    """(heights over all cells that hold land, (west, south) cell of their first vertex)."""
    grids = {world.cells[cell]: land[0] for cell, land in world.lands.items() if cell in world.cells and land[0] is not None}
    low, high = np.min(list(grids), 0), np.max(list(grids), 0)
    out = np.full(((high - low + 1) * SIDE + 1)[::-1], NOTHING)
    for (x, y), heights in grids.items():
        row, col = (y - low[1]) * SIDE, (x - low[0]) * SIDE
        out[row:row + SIDE + 1, col:col + SIDE + 1] = heights
    return out, (int(low[0]), int(low[1]))


def ground_shares(world: World, shape: tuple, low: tuple) -> dict:
    """{texture path: its opacity at every vertex}, the layers over a base taken off it."""
    shares, left = {}, {}
    order = [(world.cells[cell], *layer) for cell, land in world.lands.items() if cell in world.cells for layer in land[1]]
    for (x, y), ground, quadrant, opacity in sorted(order, key=lambda layer: layer[3] is None):
        rest = left.setdefault((x, y, quadrant), np.ones((QUAD, QUAD)))
        share = rest if opacity is None else opacity.reshape(QUAD, QUAD)
        if opacity is not None:
            left[x, y, quadrant] = np.maximum(rest - share, 0)
        row, col = (y - low[1]) * SIDE + (quadrant >> 1) * 16, (x - low[0]) * SIDE + (quadrant & 1) * 16
        name = world.sets.get(world.grounds.get(ground), '')
        spot = shares.setdefault(name, np.zeros(shape, np.float32))[row:row + QUAD, col:col + QUAD]
        np.maximum(spot, share, out=spot)
    return shares


def texture_image(mods: list, rel: str, side: int):
    """A texture as an RGBA image at most `side` wide, None when no mod has it."""
    path = rel.replace(chr(92), '/').lower().lstrip('/')
    raw = file_bytes(mods, path if path.startswith('textures/') else f'textures/{path}')
    if raw is None:
        return None
    image = Image.open(io.BytesIO(raw)).convert('RGBA')
    image.thumbnail((side, side))
    return image


def ground_picture(world: World, shape: tuple, low: tuple) -> bytes:
    """The land seen from above as a JPEG, north up, each ground's texture at its share."""
    size = np.array(shape[::-1]) - 1
    wide, tall = (size * PICTURE / size.max()).astype(int).tolist()
    down, across = np.mgrid[:tall, :wide]
    spots = (across + .5) * size[0] * STEP / wide, (tall - down - .5) * size[1] * STEP / tall

    def layer(item) -> tuple:
        """(colors times share, share) of one ground over the picture."""
        name, share = item
        image = texture_image(world.mods, name, GROUND) if name else None
        page = np.asarray(image or Image.new('RGBA', (1, 1), (120, 110, 90, 255)), np.float32)[..., :3]
        grown = np.asarray(Image.fromarray(share[::-1]).resize((wide, tall), Image.BILINEAR))[..., None]
        x, y = (np.floor(axis / REPEAT * page.shape[1 - i]).astype(int) % page.shape[1 - i] for i, axis in enumerate(spots))
        return page[-1 - y, x] * grown, grown

    total, weight = np.zeros((tall, wide, 3), np.float32), np.full((tall, wide, 1), 1e-6, np.float32)
    with ThreadPoolExecutor(4) as pool:
        for color, grown in pool.map(layer, ground_shares(world, shape, low).items()):
            total += color
            weight += grown
    out = io.BytesIO()
    Image.fromarray((total / weight).clip(0, 255).astype(np.uint8)).save(out, 'JPEG', quality=88)
    return out.getvalue()


# ----------------------------------------------------------------------------
# The models
# ----------------------------------------------------------------------------

def packed_model(raw: bytes) -> bytes:
    """A NIF's drawn shapes for the page: a JSON head's length, the head, then each shape's arrays end to end."""
    heads, parts = [], []
    for verts, tris, uvs, texture, _, cut, tint in collect_shapes(read_nif(raw)):
        colors = np.ones((len(verts), 3))
        if tint is not None:
            count = np.maximum(np.bincount(tris.ravel(), minlength=len(verts)), 1)
            colors = np.stack([np.bincount(tris.ravel(), tint[:, i].repeat(3), len(verts)) for i in range(3)], 1) / count[:, None]
        heads.append({'points': len(verts), 'corners': tris.size, 'texture': texture.replace(chr(92), '/').lower(), 'cut': cut})
        uvs = uvs if uvs is not None else np.zeros((len(verts), 2))
        parts += [verts.astype('<f4'), uvs.astype('<f4'), colors.astype('<f4'), tris.astype('<u4')]
    head = json.dumps(heads).encode()
    head += b' ' * (-len(head) % 4)
    return struct.pack('<I', len(head)) + head + b''.join(part.tobytes() for part in parts)


def model_cache(mods: list, model: str) -> Path:
    """Where the packed `model` is kept, by the file it comes from."""
    held = [str(output_files.signature(mod / f'meshes/{model}')) for mod in reversed(mods) if output_files.exists(mod / f'meshes/{model}')]
    name = hashlib.sha256(f'{FORMAT} {model} {held[:1]}'.encode()).hexdigest()[:24]
    return CACHE / f'{name}.bin'


def pack_model(job: tuple) -> str:
    """Pack one model into the cache unless it is there, in a worker; what went wrong, or ''."""
    mods, model = job
    target = model_cache(mods, model)
    if target.exists():
        return ''
    raw, said = file_bytes(mods, f'meshes/{model}'), ''
    packed = struct.pack('<I', 4) + b'[]  '
    try:
        packed = packed_model(raw) if raw else packed
        said = '' if raw else f'{model}: no such mesh'
    except (ValueError, IndexError, AttributeError, struct.error) as error:
        said = f'{model}: {error}'
    whole = target.with_suffix(f'.{os.getpid()}')
    whole.write_bytes(packed)
    os.replace(whole, target)
    return said


# ----------------------------------------------------------------------------
# What the page asks for
# ----------------------------------------------------------------------------

@lru_cache(2)
def opened(plugins: tuple, editor_id: str) -> tuple:
    """(World, heights, west and south cell, ground JPEG) of a worldspace, read once a session."""
    world = load(plugins, editor_id)
    heights, low = height_field(world)
    return world, heights, low, ground_picture(world, heights.shape, low)


def names_of(params: dict) -> tuple:
    """(plugins, worldspace) a request names."""
    return tuple(name.strip() for name in params.get('plugins', '').split(',') if name.strip()), params.get('world', '')


def extra_objects(path: str) -> list:
    """The `placed` things of a JSON file, not built yet: [{model, at: [x, y, z], turn: [x, y, z] radians, scale}]."""
    placed = json.loads(Path(path).read_text('utf-8'))['placed'] if path else []
    return [(one['model'].replace(chr(92), '/').lower(), (*one['at'], *one['turn']), one.get('scale', 1.0)) for one in placed]


def world_scene(params: dict) -> dict:
    """The page's scene: the land's grid and each model with its placements; a file of them (`extra`) replaces those of its models."""
    world, heights, low, _ = opened(*names_of(params))
    placed = {}
    standing = [(world.models[base], at, scale) for base, at, scale in world.refs.values() if base in world.models]
    extra = extra_objects(params.get('extra', ''))
    renewed = {model for model, _, _ in extra}
    for model, at, scale in [one for one in standing if one[0] not in renewed] + extra:
        placed.setdefault(model, []).append([round(v, 4) for v in (*at, scale)])
    CACHE.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(max((os.cpu_count() or 2) - 1, 1)) as pool:
        missing = [said for said in pool.map(pack_model, [(world.mods, model) for model in placed], chunksize=4) if said]
    return {'rows': heights.shape[0], 'cols': heights.shape[1], 'step': STEP, 'west': low[0] * SIDE * STEP, 'south': low[1] * SIDE * STEP,
            'heights': heights.round(1).ravel().tolist(), 'models': placed, 'missing': missing}


def world_ground(params: dict) -> bytes:
    """The land's picture."""
    return opened(*names_of(params))[3]


def world_model(params: dict) -> bytes:
    """One packed model."""
    return model_cache(opened(*names_of(params))[0].mods, params['model']).read_bytes()


def world_texture(params: dict) -> bytes:
    """A model's texture as a PNG, a gray one where no mod has it."""
    image = texture_image(opened(*names_of(params))[0].mods, params['texture'], SKIN) or Image.new('RGBA', (4, 4), (150, 150, 150, 255))
    out = io.BytesIO()
    image.save(out, 'PNG', compress_level=1)
    return out.getvalue()
