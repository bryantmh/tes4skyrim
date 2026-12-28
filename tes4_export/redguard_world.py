"""Redguard's terrain scenes as worldspaces: a WRLD, its exterior cells, LAND from the .WLD heightmap, LTEX per ground.

Ported from TamrielMerge's RgPluginBuilder (CreateWorldspace, StoodOnWater, BuildTerrain), permission granted,
without its world stretch (RgWarp); grounds are redguard_ground's, inland water redguard_streams'. A WLD's 256 x
256 grid of 256-unit squares spans 16 x 16 Skyrim cells at Skyrim's 128-unit vertex spacing, heights interpolated.
See: docs/commentary/tes4_export_redguard.md#worlds
"""

import math
from dataclasses import dataclass
from typing import Callable

import numpy as np
from scipy import ndimage

from .morrowind_land import HEIGHT_SCALE, encode_vhgt
from .morrowind_world import cell_editor_id
from .record_types.common import escape_value
from .redguard_cover import covered_vertices
from .redguard_detail import BARE as GRASSLESS, SLOPES, TWINS, Details, is_green, rim_quadrants, slope
from .redguard_drift import drift, lay_trail, lift_trails
from .redguard_formats import WLD_CELL, WLD_SIZE
from .redguard_materials import ground_lines
from .redguard_ground import MAX_GROUNDS, QUAD, WATER_TILES, Crowding, TileMix, ground_shares, whole_shares
from .redguard_scene import HALF, skyrim_angles, skyrim_matrix, to_skyrim_dir, to_skyrim_point, transform
from .redguard_shore import SEA_FLOOR, sea_share, shape_shore, vertex_heights
from .redguard_streams import INLAND, Streams, ground_grid
from .redguard_water import WaterExport, lay_bed

#: TamrielMerge's names for the worlds (RgPluginBuilder.Names).
WORLD_NAMES = {'ISLAND': "Stros M'Kai", 'EXTPALAC': "Stros M'Kai Palace Grounds", 'NECRISLE': "Isle of N'Gasta",
               'HIDEINT': 'The Hideout', 'START': 'Iliac Bay'}
#: Models a water square's land is never raised for (TamrielMerge's Scenery).
SCENERY = ('PALMTR', 'PLANT', 'ROCK', 'WATROCK', 'DOLPHIN', 'DR_FLWR')
CELL_UNITS = 4096
VERTS = 33
#: LAND DATA flags: normals, layers, unknown 4, auto-calc (as the Morrowind export).
LAND_FLAGS = 29
#: Climate for every Redguard world: SkyrimClimate, as Morrowind's fallback.
CLIMATE = '00000812'
#: Bank of the terrain ground pictures.
TERRAIN_BANK = 302
#: Skyrim's land below anything Redguard authored.
DEFAULT_LAND = -2048
#: Record flag of a persistent reference, and of the world's persistent cell that holds them.
PERSISTENT = 0x400
#: Added to an opacity's 255ths, so that truncating and rounding to a byte both give them back.
BYTE_MIDDLE = 0.25


def _normals(h, ix0: int, iy0: int) -> bytes:
    """33 x 33 signed-byte normals from the slope of the heights `h` over 128 units each way."""
    n = h.shape[0] - 1
    out = bytearray()
    for y in range(VERTS):
        for x in range(VERTS):
            iy, ix = iy0 + y, ix0 + x
            dx = (h[iy, min(ix + 1, n)] - h[iy, max(ix - 1, 0)]) / 256.0
            dy = (h[min(iy + 1, n), ix] - h[max(iy - 1, 0), ix]) / 256.0
            length = math.sqrt(dx * dx + dy * dy + 1)
            out += bytes((int(round(-dx / length * 127)) & 0xFF, int(round(-dy / length * 127)) & 0xFF,
                          int(round(127 / length)) & 0xFF))
    return bytes(out)


@dataclass
class Site:
    """Where a scene's placements go: `cell_at(point)` gives the cell FormID; points move by `offset`, held in `reach`;
    `land` a world's vertex heights (vertex_heights), None indoors; `world` its WRLD FormID, '' indoors; `ground` writes
    a terrain cell's LAND anew (WorldExport.land_lines)."""
    cell_at: Callable
    offset: tuple = (0.0, 0.0, 0.0)
    reach: float = 0.0
    land: object = None
    world: str = ''
    ground: Callable = None


def place_point(position: tuple, site: Site) -> tuple:
    """A scene position in Skyrim: moved by the site's offset and, with a reach, held within it on x and y."""
    return site_point(to_skyrim_point(position), site)


def site_point(point: tuple, site: Site) -> tuple:
    """A point already in Skyrim's axes (scene coordinates), moved by the site's offset and held within its reach."""
    p = [a + b for a, b in zip(point, site.offset)]
    if site.reach:
        p[0], p[1] = (min(max(v, -site.reach), site.reach) for v in p[:2])
    return tuple(p)


def ref_lines(base: str, site: Site, position: tuple, rotation=None) -> list:
    """A placed reference's keys in its site's cell, at a scene position and (row-vector) rotation."""
    pos = place_point(position, site)
    rot = skyrim_angles(skyrim_matrix(rotation)) if rotation else (0.0, 0.0, 0.0)
    return [f'NAME={base}', f'ParentCELL={site.cell_at(pos)}', f'PosX={pos[0]}', f'PosY={pos[1]}',
            f'PosZ={pos[2]}', f'RotX={rot[0]}', f'RotY={rot[1]}', f'RotZ={rot[2]}']


def grid_heights(world, stood: set) -> np.ndarray:
    """Height at every (gz, gx) grid point, 257 x 257, with the sea's squares sunk to the floor (GridHeight)."""
    h, water, inland = ground_grid(world)
    n = WLD_SIZE + 1
    return np.array([[_grid_point(h, water, inland, stood, gx, gz) for gx in range(n)] for gz in range(n)])


def _grid_point(h, water, inland, stood: set, gx: int, gz: int) -> float:
    """One grid point's land height: Redguard's, or the sea floor/shoal where all four squares round it are sea."""
    sq = [(min(max(x, 0), WLD_SIZE - 1), min(max(z, 0), WLD_SIZE - 1)) for z in (gz - 1, gz) for x in (gx - 1, gx)]
    height = float(h[gz, gx])
    if not all(water[z, x] for x, z in sq):
        return height
    rim = gx <= 0 or gz <= 0 or gx >= WLD_SIZE - 1 or gz >= WLD_SIZE - 1
    if not rim and any(inland[z, x] for x, z in sq):
        return height
    if rim or height >= INLAND:
        return SEA_FLOOR
    return min(height, -24.0) if (gx, gz) in stood else SEA_FLOOR


def stood_on_water(library, scene: str) -> set:
    """Grid points under big models standing on Redguard's water: their land keeps its height (StoodOnWater)."""
    stood = set()
    for _, origin, local in rigid_models(library, scene):
        mn, mx = [min(axis) for axis in zip(*local)], [max(axis) for axis in zip(*local)]
        if -160 <= origin[2] + mn[2] <= 96:
            stood |= _footprint(origin, mn, mx)
    return stood


def rigid_models(library, scene: str):
    """(model, origin, turned points round it) of each big model a scene stands on its land, in Skyrim's axes; no boats
    or scenery."""
    data = library.scene(scene)
    for item in data.statics + [o for o in data.objects if o.kind == 1 and o.model]:
        name = item.model.split('.')[0].strip().upper()
        model = None if name.startswith('BOAT') else library.model(scene, name)
        if model is None or not model.vertices:
            continue
        origin = to_skyrim_point(item.position)
        local = [to_skyrim_dir(transform(v, item.rotation)) for v in model.vertices]
        mn, mx = [min(axis) for axis in zip(*local)], [max(axis) for axis in zip(*local)]
        if not name.startswith(SCENERY) and (max(mx[0] - mn[0], mx[1] - mn[1]) >= 200 or mx[2] - mn[2] >= 300):
            yield model, origin, local


def _footprint(origin: tuple, mn: list, mx: list) -> set:
    """The grid points under a model's footprint, 96 units around."""
    gx0, gx1 = ((origin[0] + mn[0] - 96 + HALF) / WLD_CELL, (origin[0] + mx[0] + 96 + HALF) / WLD_CELL)
    gz0, gz1 = ((HALF - (origin[1] + mx[1] + 96)) / WLD_CELL, (HALF - (origin[1] + mn[1] - 96)) / WLD_CELL)
    return {(gx, gz) for gz in range(math.floor(gz0), math.ceil(gz1) + 1)
            for gx in range(math.floor(gx0), math.ceil(gx1) + 1)}


class WorldExport:
    """One terrain scene's worldspace: its cells, land and grounds, made as references need them."""

    def __init__(self, run, scene: str, entry, climate: str = None):
        """Write the WRLD and every terrain cell of `scene`, whose WORLD.INI map entry is `entry`, under `climate`."""
        self.run, self.scene, self.palette, self.climate = run, scene, entry.palette, climate
        self.world_id = run.form_id(f'wrld:{scene}')
        self.music = run.music.for_scene(scene, entry.settings)
        self.cells, self.ltex = {}, {}
        world = run.library.world(entry.world)
        self.streams = Streams(world)
        stood = stood_on_water(run.library, scene)
        sea = sea_share(self.streams.water & ~self.streams.inland)
        self.heights = self.streams.cut_bed(shape_shore(vertex_heights(grid_heights(world, stood)), sea, stood))
        mix = TileMix(world, run.library.bank(TERRAIN_BANK), run.library.palette(self.palette), self.usable)
        self.shares = ground_shares(mix, self.usable)
        self.grassy = {tile for palette, tile in run.grassy if palette == self.palette}
        under = self.streams.under_water(self.heights)
        lay_bed(self.shares, self.grassy, under)
        self.cover = covered_vertices(((model.faces, [[a + b for a, b in zip(origin, p)] for p in local])
                                       for model, origin, local in rigid_models(run.library, scene)
                                       if self.grassy), self.heights)
        trail = self._loosen(mix.mean, under)
        Crowding(self.shares, mix, rim_quadrants(self.shares, mix.mean), trail).run()
        self.details = Details(self.shares, mix.mean, self.heights, self.cover, self.grassy, trail)
        self.details.settle()
        run.out['WRLD'].append((self.world_id, self._world_lines()))
        run.out['CELL'].append((run.form_id(f'pcell:{scene}'),
                                [f'RecordFlags={PERSISTENT}', f'ParentWRLD={self.world_id}', 'DATA.Flags=2']))
        for cy in range(-HALF_CELLS, HALF_CELLS):
            for cx in range(-HALF_CELLS, HALF_CELLS):
                self.land(cx, cy)

    def _loosen(self, mean: dict, under: np.ndarray) -> tuple:
        """Let the grounds out of their squares, but `under` water, floors, pavings and cliffs; (tile, shares) of the
        trail they held."""
        greens = [t for t in np.flatnonzero(self.shares.any((1, 2))) if is_green(mean.get(t))]
        steep = slope(self.heights) > SLOPES[1]
        tile, trail = lift_trails(self.shares, greens, steep)
        drift(self.shares, under | self.cover | steep | self.shares[list(PAVED)].any(0))
        trail = np.where(under, 0, trail)
        lay_trail(self.shares, tile, trail)
        return tile, trail

    def _world_lines(self) -> list:
        """The WRLD's keys: name, climate, bounds of the 16 x 16 cells, sea level 0."""
        edge = HALF_CELLS * CELL_UNITS
        climate = f'CNAM.Climate={self.climate}' if self.climate else f'CNAM.Vanilla={CLIMATE}'
        music = [f'ZNAM.Music={self.music}'] if self.music else []
        return music + [f'EditorID=RG{self.scene}', f'FULL={escape_value(WORLD_NAMES.get(self.scene, self.scene))}',
                climate, 'DATA.Flags=0', f'NAM0.MinX={-edge}.0', f'NAM0.MinY={-edge}.0',
                f'NAM9.MaxX={edge}.0', f'NAM9.MaxY={edge}.0', 'DNAM.DefaultWaterHeight=0.0',
                f'DNAM.DefaultLandHeight={DEFAULT_LAND}.0']

    def cell(self, cx: int, cy: int) -> str:
        """The exterior cell at grid (cx, cy), made the first time it is asked for."""
        if (cx, cy) not in self.cells:
            form_id = self.run.form_id(f'cell:{self.scene}:{cx}:{cy}')
            self.run.out['CELL'].append((form_id, [
                f'EditorID={cell_editor_id("RG" + self.scene, cx, cy)}', 'DATA.Flags=2',
                f'XCLC.X={cx}', f'XCLC.Y={cy}', f'ParentWRLD={self.world_id}']))
            self.cells[(cx, cy)] = form_id
        return self.cells[(cx, cy)]

    def cell_at(self, point: tuple) -> str:
        """The cell a Skyrim point stands in."""
        return self.cell(int(point[0] // CELL_UNITS), int(point[1] // CELL_UNITS))

    def land(self, cx: int, cy: int) -> None:
        """The LAND of terrain cell (cx, cy): heights, normals and ground layers."""
        bare = np.zeros(self.heights.shape, bool)
        self.run.out['LAND'].append((self.run.form_id(f'land:{self.scene}:{cx}:{cy}'), self.land_lines(self.heights, bare, cx, cy)))

    def land_lines(self, heights, bare, cx: int, cy: int) -> list:
        """The keys of the LAND of cell (cx, cy) with the `heights` of a whole world, and BARE ground at its vertices `bare`,
        round which nothing grows."""
        ix0, iy0 = (cx + HALF_CELLS) * 32, (cy + HALF_CELLS) * 32
        grid = [[heights[iy0 + y, ix0 + x] / HEIGHT_SCALE for x in range(VERTS)] for y in range(VERTS)]
        return [f'DATA.Flags={LAND_FLAGS}', 'VHGT=' + encode_vhgt(grid).hex().upper(),
                'VNML=' + _normals(heights, ix0, iy0).hex().upper(), *self._layers(ix0, iy0, bare),
                f'ParentWRLD={self.world_id}', f'ParentCELL={self.cell(cx, cy)}']

    def _layers(self, ix0: int, iy0: int, bare) -> list:
        """Each quadrant's grounds: the widest the BASE, up to five more as ALPHA layers at their vertex shares."""
        lines, count = [], 0
        beside = ndimage.binary_dilation(bare, np.ones((3, 3), bool)) & ~bare
        for q in range(4):
            vx, vy = ix0 + (q & 1) * 16, iy0 + (q >> 1) * 16
            held = self.details.grounds(self.details.shares[:, vy:vy + QUAD, vx:vx + QUAD])
            held = self._grassless(held, beside[vy:vy + QUAD, vx:vx + QUAD])
            covered = bare[vy:vy + QUAD, vx:vx + QUAD]
            if covered.any():
                held = {ground: np.where(covered, 0, shares) for ground, shares in ({BARE: 0 * covered} | held).items()}
                held[BARE] = held[BARE] + covered
            order = sorted(held, key=lambda g: (g != BARE or not covered.any(), -held[g].sum(), g))[:MAX_GROUNDS]
            order.sort(key=lambda g: (-held[g].sum(), g))
            whole = whole_shares(np.array([held[ground].ravel() for ground in order])) if order else ()
            for rank, (ground, shares) in enumerate(zip(order, whole)):
                layer = _layer_lines(count, q, self.ground(*ground), rank, shares)
                if layer:
                    lines.extend(layer)
                    count += 1
        return [f'LayerCount={count}'] + lines if count else []

    def _grassless(self, held: dict, where) -> dict:
        """A quadrant's grounds `held` ({ground: shares}) with the twins that look the same but grow nothing at the vertices `where`."""
        out = dict(held)
        for (tile, twin), shares in held.items():
            if tile in self.grassy and not twin and (shares * where).any():
                out[(tile, twin)] = shares * ~where
                out[(tile, GRASSLESS)] = out.get((tile, GRASSLESS), 0) + shares * where
        return out

    def usable(self, tile: int) -> bool:
        """Whether a ground tile can be laid: water, or a picture through this world's palette."""
        return tile in WATER_TILES or self.ground(tile) is not None

    def ground(self, tile: int, twin: str = ''):
        """The LTEX FormID for a ground tile through this world's palette, made once; None without its picture. Its twins
        grow no grass: the 'bare' one looks the same, the others (redguard_detail) have a texture file of their own."""
        key = (tile, twin)
        if key not in self.ltex:
            tex = self.run.textures.image(self.palette, TERRAIN_BANK, tile)
            self.ltex[key] = None
            if tex is not None:
                form_id = self.run.form_id(f'ltex:{self.palette}:{tile}' + (f':{twin}' if twin else ''))
                icon = self.run.textures.twin(self.palette, TERRAIN_BANK, tile, twin) if twin in TWINS else tex[0]
                self.run.out['LTEX'].append((form_id, [f'EditorID=RGLand{self.palette}{tile}{twin.title()}',
                                                       'ICON=' + escape_value('textures\\' + icon),
                                                       'SNAM.Specular=30', *ground_lines(TERRAIN_BANK, tile)]))
                self.ltex[key] = form_id
        return self.ltex[key]


#: Laid stone: gravel, pebbles and cobbles, whose borders people made.
PAVED = (43, 55, 59)
#: The ground that grows no grass: a steep face of sand.
BARE = (1, 'steep')
#: Half the side of a world in cells.
HALF_CELLS = WLD_SIZE * WLD_CELL // CELL_UNITS // 2


def _layer_lines(index: int, quadrant: int, form_id: str, rank: int, shares: np.ndarray) -> list:
    """One texture layer's export lines: rank 0 the BASE, later ranks ALPHA at each vertex's share; [] if empty."""
    pfx = f'Layer[{index}]'
    if rank == 0:
        return [f'{pfx}.Type=BASE', f'{pfx}.BTXT.Texture={form_id}', f'{pfx}.BTXT.Quadrant={quadrant}']
    grid = [(k, min((v + BYTE_MIDDLE) / 255, 1.0)) for k, v in enumerate(shares) if v]
    if not grid:
        return []
    lines = [f'{pfx}.Type=ALPHA', f'{pfx}.ATXT.Texture={form_id}', f'{pfx}.ATXT.Quadrant={quadrant}',
             f'{pfx}.ATXT.Layer={rank - 1}', f'{pfx}.VTXTCount={len(grid)}']
    for i, (pos, opacity) in enumerate(grid):
        lines += [f'{pfx}.VT[{i}].Pos={pos}', f'{pfx}.VT[{i}].Opacity={opacity:.6f}']
    return lines


def export_world(run, scene: str, entry, climate: str = None) -> Site:
    """Write `scene`'s worldspace (under its own `climate`, if any), terrain and water; the Site its placements go into."""
    world = WorldExport(run, scene, entry, climate)
    site = Site(world.cell_at, land=world.heights, world=world.world_id, ground=world.land_lines)
    WaterExport(run, scene, site, world.streams).export()
    return site
