"""A converted world's painted map, as Enderal draws its own: a picture lying high over the land, seen from above.

Oblivion's games name a map picture for a world (ICON) and the cells it covers (MNAM). Enderal's world map shows only
the coarsest object LOD, so one level-32 tile holding the picture over a table top is the whole map, among empty tiles
for the rest of the grid; nothing else of the game shows that level. See: docs/commentary/enderal.md#world-map
"""
import io
import json
import struct
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

from asset_convert.lod.lod_gen import write_lod_settings
from asset_convert.nif.nifcore import NifFormat
from asset_convert.sources import output_files
from asset_convert.texture.dds_codec import write_dds_dxt1
from core.runtime_paths import SIDECAR_DIR

CELL, LEVEL = 4096, 32
#: The height of Enderal's map, where its DLL puts every marker; the table lies this far under it.
HEIGHT, TABLE_DROP = 100000.15625, 2500.0
#: The table's half size, and how often its texture repeats over it, from Enderal's tile.
TABLE_HALF, TABLE_REPEAT = 1000000.0, 16.9
#: The lowest and highest camera of Enderal's map and its pitch.
LOWEST, HIGHEST, PITCH = 190000.0, 375000.0, 90.0
TABLE_TEXTURE = 'Data\\textures\\map\\enderal_floor.dds'
#: Each shape's glow and texture clamp mode (0 clamps, 3 repeats): as bright as painted, and as Enderal's table.
PICTURE_LOOK, TABLE_LOOK = (0.6, 0), (0.3, 3)
#: A node's flags, and the shape data flag for tangents.
NODE_FLAGS, TANGENTS = 14, 16


@dataclass
class MapArea:
    """The picture's place in the world: its west, north, east and south edges, in game units."""
    west: float
    north: float
    east: float
    south: float

    @property
    def middle(self) -> tuple:
        """The (x, y) of its center."""
        return (self.west + self.east) / 2, (self.north + self.south) / 2

    @property
    def scale(self) -> float:
        """The scale of its shape, whose vertices must stay in half-precision range (65504)."""
        return max(self.east - self.west, self.north - self.south) / CELL


@dataclass
class PaintedWorld:
    """One world with a map picture: its EditorID, the picture under `textures`, MNAM's six numbers, and the forms the
    runtime looks up (`plugin.esm:FormID`): the world, and the global that is not 0 while the land is shown instead."""
    edid: str
    icon: str
    mnam: tuple
    form: str
    land_global: str


def picture_area(mnam: tuple, size: tuple) -> MapArea:
    """Where a picture of `size` pixels lies, by MNAM (usable w, h, NW x, y, SE x, y).

    See: docs/commentary/enderal.md#world-map
    """
    wide, high, west, north, east, south = mnam
    return MapArea(west * CELL, north * CELL, (west + (east - west) * size[0] / wide) * CELL,
                   (north - (north - south) * size[1] / high) * CELL)


def _quad(area: MapArea, repeat: float):
    """The flat shape data of `area` about its center, 1/`area.scale` of its size, its texture repeated `repeat` times.

    The engine hides a lit shape without tangents. The normals face down, so no sun washes the picture out.
    """
    x, y = (area.east - area.west) / 2 / area.scale, (area.north - area.south) / 2 / area.scale
    data = NifFormat.NiTriShapeData()
    data.num_vertices, data.has_vertices, data.has_normals = 4, True, True
    data.num_uv_sets, data.has_uv, data.extra_vectors_flags = 1, True, TANGENTS
    for vectors in (data.vertices, data.normals, data.tangents, data.bitangents, data.uv_sets):
        vectors.update_size()
    corners = ((-x, -y, 0, repeat), (x, -y, repeat, repeat), (-x, y, 0, 0), (x, y, repeat, 0))
    for i, (across, up, u, v) in enumerate(corners):
        data.vertices[i].x, data.vertices[i].y = across, up
        data.normals[i].z, data.tangents[i].x, data.bitangents[i].y = -1.0, 1.0, 1.0
        data.uv_sets[0][i].u, data.uv_sets[0][i].v = u, v
    data.set_triangles([(0, 1, 2), (1, 3, 2)])
    data.update_center_radius()
    return data


def _shader(texture: str, look: tuple):
    """The lighting shader of Enderal's map shapes, showing `texture` with a (glow, clamp mode) `look`."""
    shader = NifFormat.BSLightingShaderProperty()
    first, second = shader.shader_flags_1, shader.shader_flags_2
    for name in first._names:
        setattr(first, name, 1 if name in ('slsf_1_own_emit', 'slsf_1_z_buffer_test') else 0)
    for name in second._names:
        setattr(second, name, 1 if name == 'slsf_2_z_buffer_write' else 0)
    shader.uv_scale.u = shader.uv_scale.v = 1.0
    shader.emissive_color.r = shader.emissive_color.g = shader.emissive_color.b = look[0]
    shader.emissive_multiple = shader.alpha = 1.0
    shader.texture_clamp_mode = look[1]
    textures = NifFormat.BSShaderTextureSet()
    textures.num_textures = 9
    textures.textures.update_size()
    textures.textures[0] = texture.encode('ascii')
    shader.texture_set = textures
    return shader


def _shape(area: MapArea, z: float, repeat: float, shader):
    """The drawn shape covering `area` at height `z`, all of it one segment.

    A segment of two triangles is the bit the schema calls `bsseg_water`; terrain_nif.py's water segments say why.
    """
    shape = NifFormat.BSSegmentedTriShape()
    shape.name, shape.flags, shape.scale, shape.data = b'obj', NODE_FLAGS, area.scale, _quad(area, repeat)
    (shape.translation.x, shape.translation.y), shape.translation.z = area.middle, z
    shape.num_segments = 1
    shape.segment.update_size()
    shape.segment[0].flags.bsseg_water = 1
    shape.bs_properties[0] = shader
    return shape


def _bounded(shape, area: MapArea, z: float):
    """`shape` under the bounding node the LOD manager culls by."""
    box = NifFormat.BSMultiBoundAABB()
    (box.position.x, box.position.y), box.position.z = area.middle, z
    box.extent.x, box.extent.y, box.extent.z = (area.east - area.west) / 2, (area.north - area.south) / 2, TABLE_DROP
    bound = NifFormat.BSMultiBound()
    bound.data = box
    node = NifFormat.BSMultiBoundNode()
    node.name, node.flags, node.multi_bound = b'', NODE_FLAGS, bound
    node.add_child(shape)
    return node


def _nif_bytes(nodes: list) -> bytes:
    """An object LOD tile of `nodes`, in LE's format."""
    root = NifFormat.NiNode()
    root.name, root.flags = b'obj', NODE_FLAGS
    for node in nodes:
        root.add_child(node)
    nif = NifFormat.Data()
    nif.version, nif.user_version, nif.user_version_2 = 0x14020007, 12, 83
    nif.header.endian_type = 1
    nif.roots = [root]
    out = io.BytesIO()
    nif.write(out)
    return out.getvalue()


def map_tile(area: MapArea, texture: str) -> bytes:
    """The .bto of the picture `texture` over `area`, on Enderal's table top."""
    x, y = area.middle
    table = MapArea(x - TABLE_HALF, y + TABLE_HALF, x + TABLE_HALF, y - TABLE_HALF)
    low = HEIGHT - TABLE_DROP
    return _nif_bytes([
        _bounded(_shape(table, low, TABLE_REPEAT, _shader(TABLE_TEXTURE, TABLE_LOOK)), table, low),
        _bounded(_shape(area, HEIGHT, 1.0, _shader(texture, PICTURE_LOOK)), area, HEIGHT)])


def _lod_grid(outdir: Path, lod_mod: Path, world: str, area: MapArea) -> tuple:
    """(west cell, south cell, size) of `world`'s LOD grid: its baked LOD's, else ours, written into `outdir`."""
    baked, ours = (root / 'LODSettings' / f'{world}.lod' for root in (lod_mod, outdir))
    ours.unlink(missing_ok=True)
    if not baked.is_file():
        west, south, east, north = (int(edge // CELL) for edge in (area.west, area.south, area.east, area.north))
        baked = write_lod_settings(world, west, south, east, north, outdir)[0]
    return struct.unpack_from('<2hI', baked.read_bytes())


def _write_tiles(folder: Path, world: str, area: MapArea, grid: tuple, tile: bytes) -> None:
    """Every level-32 tile of `grid`: `tile` under the middle of `area`, empty ones elsewhere; older tiles go."""
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob('*.bto'):
        old.unlink()
    west, south, size = grid
    empty, middle = _nif_bytes([]), tuple(int(m // CELL) for m in area.middle)
    for x in range(west, west + size, LEVEL):
        for y in range(south, south + size, LEVEL):
            here = 0 <= middle[0] - x < LEVEL and 0 <= middle[1] - y < LEVEL
            (folder / f'{world}.{LEVEL}.{x}.{y}.bto').write_bytes(tile if here else empty)


def write_painted_map(outdir: Path, plugin_dir: Path, lod_mod: Path, name: str, world: PaintedWorld) -> None:
    """Write `world`'s painted map into the Data folder `outdir`: its tiles, its texture and `<name>.worldmap.json`."""
    path = plugin_dir / 'textures' / world.icon
    if not output_files.exists(path):
        raise SystemExit(f'the converted {plugin_dir.name} has no map picture {world.icon}')
    picture = Image.open(io.BytesIO(output_files.read_bytes(path))).convert('RGB')
    area = picture_area(world.mnam, picture.size)
    texture = f'map\\{world.edid.lower()}.dds'
    write_dds_dxt1(np.array(picture), outdir / 'textures' / Path(texture), max(picture.size))
    _write_tiles(outdir / 'meshes' / 'terrain' / world.edid / 'Objects', world.edid, area,
                 _lod_grid(outdir, lod_mod, world.edid, area), map_tile(area, 'Data\\textures\\' + texture))
    side = outdir / SIDECAR_DIR / f'{name}.worldmap.json'
    side.parent.mkdir(parents=True, exist_ok=True)
    side.write_text(json.dumps({'world': world.form, 'land_global': world.land_global, 'height': HEIGHT,
                                'lowest': LOWEST, 'highest': HIGHEST, 'pitch': PITCH}, indent=1), encoding='utf-8')
    print(f'  {world.edid}: painted map {picture.size[0]}x{picture.size[1]}')
