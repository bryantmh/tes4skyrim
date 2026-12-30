"""Rock shelves the conversion adds where Cyrus hung along a slit too low to stand in, which no leap surely passes.

See: docs/commentary/tes4_export_redguard.md#shelves
"""

import math
from dataclasses import dataclass

from .record_types.common import escape_value
from .redguard_nif import nif_bytes, textured_shape

#: How far a shelf's front face drops, how far its foot reaches down the wall, and how far the foot draws in.
LIP, FOOT, DRAWN_IN = 18.0, 70.0, 12.0
#: Units one repeat of a wall's texture covers.
TEXTURE_SPAN = 256.0


@dataclass(frozen=True)
class Shelf:
    """A shelf's model name, where it is placed, its wall's texture (bank, image), and its top: (wall x, y, z, how far
    out x, y) in order."""
    name: str
    at: tuple
    texture: tuple
    line: tuple


#: {scene: shelves}, in the converted cell's space; each line follows the lip of the slit it stands under.
SHELVES = {'CAVERNS': (Shelf('CV_SHELF', (-4965.0, -1962.0, 809.0), (164, 1), (
    (-4650.0, -2345.0, 777.0, 96.0, 6.0), (-4668.0, -2262.0, 780.0, 94.0, 16.0), (-4688.0, -2182.0, 785.0, 88.0, 30.0),
    (-4728.0, -2095.0, 790.0, 72.0, 58.0), (-4772.0, -2045.0, 794.0, 66.0, 76.0),
    (-4828.0, -2000.0, 798.0, 48.0, 88.0), (-4880.0, -1972.0, 802.0, 24.0, 96.0), (-4965.0, -1962.0, 809.0, 0.0, 104.0),
    (-5052.0, -1974.0, 813.0, -28.0, 98.0), (-5108.0, -2012.0, 815.0, -56.0, 88.0), (-5158.0, -2064.0, 817.0, -62.0, 74.0),
    (-5196.0, -2125.0, 820.0, -40.0, 62.0))), Shelf('CV_LEDGE', (1160.0, 4592.0, -97.0), (160, 1), (
    (1036.0, 4712.0, -95.0, -30.0, -34.0), (1090.0, 4660.0, -96.0, -62.0, -66.0),
    (1160.0, 4592.0, -97.0, -66.0, -70.0), (1231.0, 4523.0, -99.0, -64.0, -68.0),
    (1277.0, 4478.0, -100.0, -62.0, -66.0), (1326.0, 4430.0, -102.0, -12.0, -12.0))))}


def place_shelves(run, scene: str, palette: str, site) -> None:
    """Every shelf of a scene, as a static in `site`."""
    for shelf in SHELVES.get(scene, ()):
        rel = run.write_mesh(f'{palette.lower()}\\{shelf.name.lower()}.nif', _shelf_nif(run, palette, shelf))
        stat = run.form_id(f'added:shelf:{shelf.name}')
        run.out['STAT'].append((stat, [f'EditorID=RG{shelf.name}', f'Model.MODL={escape_value(rel)}']))
        run.out['REFR'].append((run.form_id(f'added:shelf:{shelf.name}:placed'), [
            f'NAME={stat}', f'ParentCELL={site.cell_at(shelf.at)}', *(f'Pos{a}={v}' for a, v in zip('XYZ', shelf.at)),
            'RotX=0.0', 'RotY=0.0', 'RotZ=0.0']))


def _section(point: tuple, origin: tuple) -> list:
    """The corners of a shelf's cut at one point of its line: wall, edge, lip and foot."""
    x, y, z = (a - b for a, b in zip(point, origin))
    out_x, out_y = point[3:]
    draw = 1 - DRAWN_IN / math.hypot(out_x, out_y)
    return [(x, y, z), (x + out_x, y + out_y, z), (x + out_x * draw, y + out_y * draw, z - LIP), (x, y, z - FOOT)]


def _shelf_nif(run, palette: str, shelf: Shelf) -> bytes:
    """A shelf as one NIF: the strips between its sections, and a cap at each end."""
    sections = [_section(point, shelf.at) for point in shelf.line]
    quads = [(a[k], a[(k + 1) % 4], b[(k + 1) % 4], b[k]) for a, b in zip(sections, sections[1:]) for k in range(4)]
    quads += [tuple(sections[0][::-1]), tuple(sections[-1])]
    points, normals, uvs, triangles = [], [], [], []
    for quad in quads:
        normal = _normal(quad)
        flat = max(range(3), key=lambda k: abs(normal[k]))
        first = len(points)
        points += quad
        normals += [normal] * 4
        uvs += [tuple(p[k] / TEXTURE_SPAN for k in range(3) if k != flat) for p in quad]
        triangles += [(first, first + 1, first + 2), (first, first + 2, first + 3)]
    texture = run.textures.image_or_plain(palette, *shelf.texture)[0]
    return nif_bytes([textured_shape('RGShelf', texture, False, points, normals, uvs, triangles)])


def _normal(quad: tuple) -> tuple:
    """The unit normal of a four-cornered face, from its diagonals."""
    (ax, ay, az), (bx, by, bz) = (tuple(q - p for p, q in zip(quad[k], quad[k + 2])) for k in (0, 1))
    n = (ay * bz - az * by, az * bx - ax * bz, ax * by - ay * bx)
    return tuple(c / math.hypot(*n) for c in n)
