"""Skyrim's water where a terrain scene of Redguard's shows a picture of it: running streams, waterfalls and pools.

See: docs/commentary/tes4_export_redguard.md#streams
"""

import math
from collections import Counter
from dataclasses import replace

import numpy as np
from scipy import ndimage

from asset_convert.nif.water_surface import Surface, volume_nif, water_nif
from asset_convert.nif.waterfall import grid_quads, waterfall_nif, whitewater_nif

from .record_types.common import escape_value
from .redguard_falls import Fall, Rows, fall_effects, falling_rows, foam_ribbon, model_fall
from .redguard_foam import Rock, stream_foam
from .redguard_formats import WLD_CELL
from .redguard_ground import WATER_KEY
from .redguard_scene import HALF, to_skyrim_dir, to_skyrim_point, transform
from .redguard_springs import ROCK_SCENE, spring
from .redguard_streams import ACROSS, ALONG, BED, DEEP, LIFT, falling_uvs, finer_land

#: Model pictures (bank, image) of falling water, and of standing water.
FALLING = frozenset(((3, 0), (3, 1)))
STANDING = frozenset(((134, 6), (302, 0), (267, 4), (165, 0), (47, 0)))
#: The foam painted on a flat ring round a stream rock's foot.
FOAM = frozenset(((311, 0),))
#: How far a pool's painted face sinks to be its floor.
BASIN = 32.0
#: Skyrim's CreekWaterFlow and DefaultIntWaterWaistHeightStill, and the sound its tundra streams make.
RUNNING_WATER, STILL_WATER, STREAM_SOUND = '00015429', '000CC7B4', '0003D0A7'
CELL_UNITS = 4096
#: Water this level is one surface to the game however many pieces it comes in; a slope in pieces shows its joints.
LEVEL = 2.0
#: A square this far or less under its mesh's origin is in the mesh's volume, whose water stands at the origin.
SAME_LEVEL = 4.0
#: Half the width and length of a square's water volume, and its depth.
SQUARE = (WLD_CELL / 2, WLD_CELL / 2, BED + LIFT)
#: A stream's fall this near a waterfall model is the one the model draws.
SAME_FALL = 1024.0


# ----------------------------------------------------------------------------
# Models
# ----------------------------------------------------------------------------

def _picture(face):
    """A face's (bank, image), None for a flat color."""
    return None if face.solid else (face.bank, face.image)


def _rooted(model):
    """`model` with its ring of FOAM made its rock's foot: the rock's picture, its outer edge down on the bed."""
    pictures = [_picture(face) for face in model.faces]
    rock = Counter(p for p in pictures if p and p not in FOAM)
    if not rock or not any(p in FOAM for p in pictures):
        return model
    held = {v for face, p in zip(model.faces, pictures) if p and p not in FOAM for v in face.vertices}
    outer = {v for face, p in zip(model.faces, pictures) if p in FOAM for v in face.vertices} - held
    bank, image = rock.most_common(1)[0][0]
    return replace(model, vertices=[(x, y + BED + LIFT, z) if i in outer else (x, y, z)
                                    for i, (x, y, z) in enumerate(model.vertices)],
                   faces=[replace(face, bank=bank, image=image) if p in FOAM else face
                          for face, p in zip(model.faces, pictures)])


def dry_model(model):
    """`model` without its falling water, its standing water sunk to a floor of its commonest other picture, and its
    painted foam a rock's foot.

    None when it was all water; the same model when it had none.
    """
    model = _rooted(model)
    pictures = [_picture(face) for face in model.faces]
    if not any(p in FALLING or p in STANDING for p in pictures):
        return model
    dry = Counter(p for p in pictures if p and p not in FALLING and p not in STANDING)
    vertices, faces = list(model.vertices), [f for f, p in zip(model.faces, pictures)
                                             if p not in FALLING and p not in STANDING]
    water = [f for f, p in zip(model.faces, pictures) if p in STANDING]
    if not faces and not water:
        return None
    bank, image = dry.most_common(1)[0][0] if dry else _picture(water[0])
    sunk = {}
    for v in sorted({v for f in water for v in f.vertices}):
        x, y, z = vertices[v]
        sunk[v] = len(vertices)
        vertices.append((x, y + BASIN, z))
    for face in water:
        faces.append(replace(face, bank=bank, image=image, vertices=[sunk[v] for v in face.vertices],
                             raw=list(face.raw), uv=list(face.uv)))
    return replace(model, vertices=vertices, faces=faces)


def _polygons(model, item, pictures) -> list:
    """The world points of a placed model's faces drawn with `pictures`."""
    origin = np.array(to_skyrim_point(item.position))
    return [np.array([to_skyrim_dir(transform(model.vertices[v], item.rotation)) for v in face.vertices]) + origin
            for face in model.faces if _picture(face) in pictures]


# ----------------------------------------------------------------------------
# The bed
# ----------------------------------------------------------------------------

def lay_bed(shares: np.ndarray, grassy, under: np.ndarray) -> None:
    """Lay all painted water, and the `grassy` ground of vertices `under` water, in place, as the commonest grassless
    ground (tile of `shares`) along the water's edge."""
    wet = shares[WATER_KEY] > 0
    edge = wet & ndimage.binary_dilation(~wet, np.ones((3, 3), bool))
    total = shares[:, edge].sum(1)
    total[[WATER_KEY, *sorted(grassy)]] = 0
    if total.any():
        for tile, where in ((WATER_KEY, wet), *((tile, under) for tile in sorted(grassy))):
            shares[int(total.argmax())][where] += shares[tile][where]
            shares[tile][where] = 0


# ----------------------------------------------------------------------------
# Placing
# ----------------------------------------------------------------------------

def stream_rocks(library, scene: str, placed: list) -> list:
    """The Rocks among `placed` things: those with FOAM painted round their foot."""
    out = []
    for item in placed:
        model = item.model and library.model(scene, item.model.split('.')[0])
        if model and _rooted(model) is not model:
            foot = np.array([model.vertices[v] for face in model.faces if _picture(face) not in FOAM for v in face.vertices])
            out.append(Rock(np.array(to_skyrim_point(item.position)[:2]), float(np.ptp(foot[:, [0, 2]], axis=0).mean() / 2)))
    return out


def _pieces(reach, nodes: np.ndarray) -> np.ndarray:
    """Which piece each square of a reach, given its middle node, is drawn in."""
    z = reach.points[nodes, 2]
    levels, count = np.unique(np.round(z / LEVEL), return_counts=True)
    level = np.abs(z - levels[count.argmax()] * LEVEL) <= LEVEL if count.max() > len(z) / 4 else np.zeros(len(z), bool)
    grid = np.array([square[:2] for square in reach.squares])
    sloping = np.zeros(grid.max(0) + 2, bool)
    sloping[tuple(grid[~level].T)] = True
    runs = ndimage.label(sloping, np.ones((3, 3), bool))[0][tuple(grid.T)]
    cells = np.unique(np.floor(reach.points[nodes, :2] / CELL_UNITS), axis=0, return_inverse=True)[1].reshape(-1)
    return np.where(level, -1 - cells, runs)


def _run_over(surface: Surface, rows: Rows, uvs: np.ndarray, middle: np.ndarray) -> None:
    """Run a pool's `surface`, whose points are about `middle`, on down the `rows` of its fall."""
    alpha = np.full(rows.across.shape, DEEP)
    alpha[1:, [0, -1]] *= rows.met[1:]
    quads = grid_quads(*rows.across.shape) + len(surface.points)
    surface.points = np.vstack([surface.points, rows.points.reshape(-1, 3) - middle])
    surface.uvs, surface.alpha = np.vstack([surface.uvs, uvs.reshape(-1, 2)]), np.r_[surface.alpha, alpha.ravel()]
    surface.triangles = np.concatenate([surface.triangles, quads[:, [0, 1, 2]], quads[:, [0, 2, 3]]])


class WaterExport:
    """Places one terrain scene's water."""

    def __init__(self, run, scene: str, site, streams):
        """`streams` is the scene's Streams, `site` where its placements go."""
        self.run, self.scene, self.site, self.streams = run, scene, site, streams
        self.ground = finer_land(site.land[::-1]) if site else None

    def export(self) -> None:
        """Write the scene's streams, pools and waterfalls."""
        pools, falls = [], []
        data = self.run.library.scene(self.scene)
        for kind, placed in (('mpso', data.statics), ('mpob', data.objects)):
            for index, item in enumerate(placed):
                model = item.model and self.run.library.model(self.scene, item.model.split('.')[0])
                falling, standing = (model and _polygons(model, item, p) for p in (FALLING, STANDING))
                if falling:
                    fall = model_fall(falling)
                    falls.append((fall, falling_rows(fall, self.ground)))
                if standing:
                    pools.append((f'{kind}:{index}', standing))
        for key, polygons in pools:
            self._pool(key, polygons, falls)
        reaches = self.streams.reaches(self.site.land)
        rocks = stream_rocks(self.run.library, self.scene, [*data.statics, *data.objects])
        for reach in reaches:
            self._stream(reach)
            self._whiten(reach, rocks)
            self._spring(reach)
        falls += [(f, rows) for reach in reaches for f, rows in reach.falls
                  if all(math.dist(f.lip[:2], m.lip[:2]) > SAME_FALL for m, _ in falls)]
        for i, (fall, rows) in enumerate(falls):
            self._fall(f'fall:{i}', fall, rows)

    def _fall(self, key: str, fall: Fall, rows: Rows) -> None:
        """A waterfall's foam, splashes and mist."""
        ribbon = foam_ribbon(fall, rows, self.ground)
        ribbon.points = ribbon.points - fall.lip
        self._place(f'{key}:foam', self._activator(key, waterfall_nif(ribbon), []), tuple(fall.lip.tolist()))
        self._effects(key, fall_effects(fall, rows))

    def _whiten(self, reach, rocks: list) -> None:
        """A reach's white water, an activator an exterior cell."""
        foam = stream_foam(reach, rocks)
        if foam is None:
            return
        cells = np.floor(foam.points[foam.quads[:, 0], :2] / CELL_UNITS).astype(int)
        z, x, _ = reach.squares[0]
        for cell in np.unique(cells, axis=0):
            used, quads = np.unique(foam.quads[(cells == cell).all(1)], return_inverse=True)
            points = foam.points[used]
            at = (points.min(0) + points.max(0)) / 2
            key = 'foam:{}:{}:{}:{}'.format(x, z, *cell)
            nif = whitewater_nif(points - at, foam.uvs[used] * (ACROSS, ALONG), foam.white[used], quads.reshape(-1, 4))
            self._place(key, self._activator(key, nif, []), tuple(at.tolist()))

    def _spring(self, reach) -> None:
        """The rocks a reach's spring runs out of, and its water."""
        if not reach.spring:
            return
        rocks, fall = spring(reach, self.ground)
        z, x = reach.spring
        palette = self.run.library.scene_palette(self.scene)
        for i, rock in enumerate(rocks):
            self._place(f'spring:{x}:{z}:rock:{i}', self.run.static_for(ROCK_SCENE, palette, rock.model), rock.point,
                        rock.angles, rock.scale)
        self._fall(f'spring:{x}:{z}', fall, falling_rows(fall, self.ground))

    def _activator(self, key: str, nif: bytes, lines: list) -> str:
        """The form id of an activator with the mesh `nif` and `lines`."""
        name = f'{self.scene}_{key}'.replace(':', '_').lower()
        base = self.run.form_id(f'acti:water:{self.scene}:{key}')
        rel = self.run.write_mesh(f'water\\{name}.nif', nif)
        self.run.out['ACTI'].append((base, [f'EditorID=RGWater_{name}', f'Model.MODL={escape_value(rel)}', *lines]))
        return base

    def _effects(self, key: str, effects: list) -> None:
        """Place each effect."""
        for i, effect in enumerate(effects):
            self._place(f'{key}:{i}', f'Skyrim:{effect.form}', effect.point, effect.angles, effect.scale)

    def _place(self, key: str, base: str, point: tuple, angles=(0.0, 0.0, 0.0), scale: float = 1.0) -> None:
        """One reference to `base` at a Skyrim point."""
        lines = [f'NAME={base}', f'ParentCELL={self.site.cell_at(point)}']
        lines += [f'Pos{axis}={value}' for axis, value in zip('XYZ', point)]
        lines += [f'Rot{axis}={value}' for axis, value in zip('XYZ', angles)]
        self.run.out['REFR'].append((self.run.form_id(f'{self.scene}:water:{key}'),
                                     lines + ([f'XSCL.Scale={scale:.4f}'] if scale != 1 else [])))

    def _surface(self, key: str, surface: Surface, point: np.ndarray) -> None:
        """A water surface, its points about `point`, as an activator placed there."""
        lines = [f'DNAM.Water=Skyrim:{RUNNING_WATER if surface.flowing else STILL_WATER}']
        base = self._activator(key, water_nif(surface), lines + [f'SNAM=Skyrim:{STREAM_SOUND}'] * surface.flowing)
        self._place(key, base, tuple(point.tolist()))

    def _square(self, z: int, x: int, level: float) -> None:
        """The water volume of the grid square (z, x), at `level`: one activator serves every square."""
        base = self.run.form_id('acti:water:square')
        if not any(form == base for form, _ in self.run.out['ACTI']):
            rel = self.run.write_mesh('water\\square.nif', volume_nif((0.0, 0.0, 0.0, *SQUARE)))
            self.run.out['ACTI'].append((base, ['EditorID=RGWater_square', f'Model.MODL={escape_value(rel)}',
                                                f'DNAM.Water=Skyrim:{RUNNING_WATER}']))
        self._place(f'square:{x}:{z}', base, ((x + 0.5) * WLD_CELL - HALF, HALF - (z + 0.5) * WLD_CELL, float(level)))

    def _pool(self, key: str, polygons: list, falls: list) -> None:
        """A model's standing water; it runs to a waterfall that starts at its edge."""
        points = np.concatenate(polygons)
        middle = (points.min(0) + points.max(0)) / 2
        reach = np.ptp(points[:, :2], axis=0).max() / 2 + WLD_CELL
        fall = next((f for f, _ in falls if math.dist(f.lip[:2], middle[:2]) < reach), None)
        heading = np.array(fall.heading if fall else (0.0, 1.0))
        local, triangles, start = points - middle, [], 0
        for polygon in polygons:
            fan = [(start, start + k, start + k + 1) for k in range(1, len(polygon) - 1)]
            up = np.cross(polygon[1] - polygon[0], polygon[2] - polygon[0])[2] >= 0
            triangles += fan if up else [(a, c, b) for a, b, c in fan]
            start += len(polygon)
        across = np.array([-heading[1], heading[0]])
        uvs = np.stack([points[:, :2] @ across / ACROSS, points[:, :2] @ heading / ALONG], 1)
        half = np.ptp(points, axis=0) / 2
        surface = Surface(local, uvs, np.full(len(local), DEEP), np.array(triangles),
                          [(0.0, 0.0, 0.0, half[0], half[1], BASIN)], fall is not None)
        for each, rows in falls:
            if each is fall:
                first = rows.points[0, :, :2]
                first = np.stack([first @ across / ACROSS, first @ heading / ALONG], 1)
                _run_over(surface, rows, falling_uvs(rows, first), middle)
        self._surface(f'pool:{key}', surface, middle)

    def _stream(self, reach) -> None:
        """A reach's surface: an activator each run of sloping squares, and one an exterior cell of its level water.

        Each stands at its highest water: the game measures the depth it tints water by from the mesh's origin. It takes
        how deep a swimmer is from there too, so each square lower down has a volume of its own.
        See: docs/commentary/tes4_export_redguard.md#water-level
        """
        nodes = np.array([node for _, _, node in reach.squares])
        pieces = _pieces(reach, nodes)
        middles = reach.points[reach.quads].mean(1)[:, None, :2]
        nearest = np.abs(middles - reach.points[nodes, :2]).max(2).argmin(1)
        lowest = reach.points[nodes, 2]
        np.minimum.at(lowest, nearest[:reach.level], reach.points[reach.quads[:reach.level], 2].min(1))
        for piece in np.unique(pieces):
            mine = np.flatnonzero(pieces == piece)
            held = [reach.squares[i] for i in mine]
            quads = reach.quads[pieces[nearest] == piece]
            used, index = np.unique(quads, return_inverse=True)
            index = index.reshape(-1, 4)
            z, x, node = held[len(held) // 2]
            at = np.array([*reach.points[node, :2], reach.points[used, 2].max()])
            level = lowest[mine] >= at[2] - SAME_LEVEL
            boxes = [((gx + 0.5) * WLD_CELL - HALF - at[0], HALF - (gz + 0.5) * WLD_CELL - at[1],
                      reach.points[n, 2] - at[2], *SQUARE) for (gz, gx, n), own in zip(held, level) if own]
            for i in mine[~level]:
                self._square(*reach.squares[i][:2], lowest[i])
            uvs = reach.uvs[used] - np.floor(reach.uvs[used].min(0))
            surface = Surface(reach.points[used] - at, uvs, reach.alpha[used],
                              np.concatenate([index[:, [0, 1, 2]], index[:, [0, 2, 3]]]), boxes)
            self._surface(f'stream:{x}:{z}', surface, at)
