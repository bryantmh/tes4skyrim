"""Picture converted faces as Skyrim draws them, beside the same people as the source game draws them.

Usage:
    python -m tools.nif.face_render <plugin> <EditorID>... --out faces.png [--original]
        [--views 0,35] [--size 450] [--folder DIR]

One row per person: the converted head's views, then with `--original` the source game's.
`--folder` is a mod folder searched before the plugin's output, for faces baked elsewhere.
Yaw 0 looks at the face.

See: docs/commentary/asset_convert_facegen.md#drawing-faces
"""

import argparse
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from asset_convert.character import face_bake, face_paint, face_skin
from asset_convert.character.face_heads import converted_file, drawn, gendered, shipped_file, source_file, textured, worn_shapes
from asset_convert.character.face_stage import slashed, source_faces
from asset_convert.character.facegen_shape import read_egm, vertex_normals
from asset_convert.character.hair_plan import iter_records
from asset_convert.nif.nifcore import NifFormat
from asset_convert.nif.sse_nif import read_nif
from core.plugin_masters import master_dirs
from core.worker_budget import worker_count
from tools.nif.nif_render import is_drawn, shape_properties, shape_texture

#: (direction to the light, strength) of the lights, and the light everywhere; the viewer is along +y.
_LIGHTS, _AMBIENT = (((-0.436, 0.728, 0.485), 0.80), ((0.843, 0.527, 0.105), 0.22)), 0.34

#: How much brighter Skyrim's dark skin textures are shown, so that both games' faces compare.
_SKIN_LIFT = 1.9

#: Shine of an eyeball, and its sharpness.
_EYE_SHINE, _SHARP = 0.5, 60

#: Half the height a picture covers, in units; the background's gray; and how much larger it is drawn before shrinking.
_EXTENT, _GRAY, _OVER = 13.0, 0.32, 2

#: How far behind the nearest solid surface a blended one still shows.
_SLACK = 0.02

#: BSLightingShaderProperty types: environment map, hair tint, eye.
_ENVIRONMENT, _HAIR, _EYE = 1, 6, 16

#: Texture slots of a head beside its color and normal map.
_DETAIL, _TINT = 3, 6

#: RACE part numbers of the ears (male, female), the eyes, and all but the head; Oblivion's, then Fallout's (`paired`).
_PARTS = {False: ((1, 2), (7, 8), range(1, 9)), True: ((1, 1), (6, 7), range(1, 8))}


# ---------------------------------------------------------------------------
# Drawing
# ---------------------------------------------------------------------------

@dataclass
class Drawn:
    """One shape to picture: its geometry, RGBA texture, normal map (in the head's own space with `own_space`), whether it
    is skin, its shine, the alpha under which it is cut, and whether it is blended."""

    verts: np.ndarray
    tris: np.ndarray
    normals: np.ndarray
    uvs: np.ndarray
    texture: np.ndarray
    bumps: np.ndarray = None
    own_space: bool = False
    skin: bool = False
    shine: float = 0.0
    cut: float = 0.0
    blend: bool = False


def _fragments(points: np.ndarray, depths: np.ndarray, nearest: np.ndarray, slack: float) -> tuple:
    """(pixel, depth, triangle, corner weights) of every pixel that triangles (T,3,2) cover in front of `nearest`."""
    size, found = len(nearest), []
    low = np.floor(points.min(axis=1)).astype(int).clip(0, size - 1)
    high = np.ceil(points.max(axis=1)).astype(int).clip(0, size - 1)
    for i, (a, b, c) in enumerate(points):
        area = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(area) < 1e-9:
            continue
        (x0, y0), (x1, y1) = low[i], high[i]
        ys, xs = np.mgrid[y0:y1 + 1, x0:x1 + 1]
        first = ((b[1] - c[1]) * (xs - c[0]) + (c[0] - b[0]) * (ys - c[1])) / area
        second = ((c[1] - a[1]) * (xs - c[0]) + (a[0] - c[0]) * (ys - c[1])) / area
        weights = np.stack([first, second, 1 - first - second], axis=-1)
        depth = weights @ depths[i]
        hit = (weights.min(axis=-1) >= -1e-6) & (depth > nearest[y0:y1 + 1, x0:x1 + 1] - slack)
        found.append((ys[hit] * size + xs[hit], depth[hit], np.full(int(hit.sum()), i), weights[hit]))
    if not found:
        return (np.zeros(0, int),) * 3 + (np.zeros((0, 3)),)
    return tuple(np.concatenate(part) for part in zip(*found))


def _lit(shape: Drawn, turn: np.ndarray, corners: np.ndarray, weights: np.ndarray) -> tuple:
    """(colors, alphas) of a shape at pixels given by their triangles' vertex ids and weights."""
    at = lambda values: np.einsum('nk,nkc->nc', weights, values[corners])
    uvs, normals = at(shape.uvs), face_skin.unit(at(shape.normals))
    texels = face_skin.sampled(shape.texture, uvs)
    if shape.bumps is not None:
        tilt = face_skin.sampled(shape.bumps, uvs)[:, :3] * 2 - 1
        along = [face_skin.unit(at(axis)) for axis in face_skin.tangents(shape.verts, shape.tris, shape.uvs)]
        normals = face_skin.unit(tilt[:, [0, 2, 1]] if shape.own_space else along[0] * tilt[:, :1] + along[1] * tilt[:, 1:2] + normals * tilt[:, 2:])
    normals = normals @ turn.T
    if not shape.skin:
        normals = np.where(normals[:, 1:2] < 0, -normals, normals)
    light = np.full(len(normals), _AMBIENT)
    for direction, strength in _LIGHTS:
        light += strength * np.clip(normals @ np.array(direction), 0, 1)
    colors = texels[:, :3] * light[:, None]
    if shape.shine:
        half = face_skin.unit(np.array(_LIGHTS[0][0]) + (0, 1, 0))
        colors = colors + shape.shine * np.clip(normals @ half, 0, 1)[:, None] ** _SHARP
    return colors.clip(0, 1), texels[:, 3]


def _blend(canvas: np.ndarray, pixels: np.ndarray, colors: np.ndarray, alphas: np.ndarray) -> None:
    """Lay see-through colors, sorted back to front, over the canvas."""
    order = np.argsort(pixels, kind='stable')
    starts = np.nonzero(np.r_[True, np.diff(pixels[order]) > 0])[0]
    layer = np.arange(len(order)) - np.repeat(starts, np.diff(np.r_[starts, len(order)]))
    for depth in range(layer.max() + 1):
        now = order[layer == depth]
        canvas[pixels[now]] += (colors[now] - canvas[pixels[now]]) * alphas[now, None]


def draw(shapes: list, yaw: float = 0.0, size: int = 450) -> Image.Image:
    """A square picture of a head's shapes, the first being the head itself."""
    angle, side = np.radians(yaw), size * _OVER
    turn = np.array([[np.cos(angle), np.sin(angle), 0], [-np.sin(angle), np.cos(angle), 0], [0, 0, 1]])
    center = np.array([0, 0, (shapes[0].verts[:, 2].max() + shapes[0].verts[:, 2].min()) / 2 + 1])
    canvas, nearest = np.full((side * side, 3), _GRAY), np.full((side, side), -1e9)
    for shape in sorted(shapes, key=lambda s: s.blend):
        placed = (shape.verts - center) @ turn.T
        points = side / 2 * (1 - placed[:, [0, 2]] / _EXTENT)
        pixels, depth, owner, weights = _fragments(points[shape.tris], placed[shape.tris, 1], nearest, _SLACK if shape.blend else 0)
        if not len(pixels):
            continue
        order = np.argsort(depth, kind='stable')
        colors, alphas = _lit(shape, turn, shape.tris[owner[order]], weights[order])
        kept = alphas > shape.cut if shape.cut else np.ones(len(order), bool)
        pixels, colors, alphas = pixels[order][kept], colors[kept], alphas[kept]
        if shape.blend and len(pixels):
            _blend(canvas, pixels, colors, alphas)
        else:
            canvas[pixels], nearest.reshape(-1)[pixels] = colors, depth[order][kept]
    return Image.fromarray((canvas.reshape(side, side, 3) * 255).astype(np.uint8)).resize((size, size), Image.LANCZOS)


# ---------------------------------------------------------------------------
# A converted head
# ---------------------------------------------------------------------------

def reader(folders: str):
    """A function giving a texture's RGBA pixels by the path a NIF names it, from `folders` (joined by |), else Skyrim's."""
    def read(path: str):
        """The pixels, or None without the file."""
        data = converted_file('textures', path.lower().replace(chr(92), '/').removeprefix('data/'), folders)
        return face_skin.image(data, 'RGBA') if data else None
    return read


def _geometry(shape) -> dict:
    """The vertices, triangles, normals and UVs of a NIF shape."""
    data = shape.data
    verts = np.array([(p.x, p.y, p.z) for p in data.vertices])
    tris = np.array([t for t in data.get_triangles() if len(set(t)) == 3], dtype=np.int64)
    normals = np.array([(n.x, n.y, n.z) for n in data.normals]) if data.has_normals else vertex_normals(verts, tris)
    return {'verts': verts, 'tris': tris, 'normals': normals, 'uvs': np.array([(t.u, t.v) for t in data.uv_sets[0]])}


def _alpha(shape) -> dict:
    """How a NIF shape is cut and blended."""
    prop = next((p for p in shape_properties(shape) if isinstance(p, NifFormat.NiAlphaProperty)), None)
    return {'blend': bool(prop.flags & 1), 'cut': prop.threshold / 255 if prop.flags & 0x200 else 0.0} if prop else {}


def skin_shown(color: np.ndarray, tint: np.ndarray, detail=None) -> np.ndarray:
    """The RGBA skin Skyrim shows of a head's color texture under a FaceTint and an age map, lifted by `_SKIN_LIFT`."""
    high, wide = color.shape[:2]
    shown = face_skin.blended(color[..., :3], face_skin.resized(tint[..., :3], wide, high))
    if detail is not None:
        shown = shown * 4 * face_skin.resized(detail[..., :3], wide, high)
    return np.dstack([(shown * _SKIN_LIFT).clip(0, 1), np.ones((high, wide))])


def head_shapes(nif: bytes, read) -> list:
    """The `Drawn` shapes of a FaceGeom NIF, the head first; `read` gives a texture's pixels by its path."""
    out = []
    for shape in read_nif(nif).roots[0].tree():
        if not isinstance(shape, NifFormat.NiTriBasedGeom) or not is_drawn(shape):
            continue
        shader = next(p for p in shape.bs_properties if isinstance(p, NifFormat.BSLightingShaderProperty))
        paths, look = [p.decode('latin-1') for p in shader.texture_set.textures], _alpha(shape)
        texture = read(paths[0])
        if texture is None:
            raise FileNotFoundError(paths[0])
        if paths[_TINT]:
            texture = skin_shown(texture, read(paths[_TINT]), read(paths[_DETAIL]) if paths[_DETAIL] else None)
            look = {'skin': True, 'bumps': read(paths[1]), 'own_space': paths[1].lower().endswith('_msn.dds')}
        elif shader.skyrim_shader_type == _HAIR:
            tint = shader.hair_tint_color
            texture = (texture * np.array([tint.r, tint.g, tint.b, 1])).clip(0, 1)
        elif shader.skyrim_shader_type in (_ENVIRONMENT, _EYE):
            look['shine'] = _EYE_SHINE
        out.append(Drawn(**_geometry(shape), texture=texture, **look))
    return sorted(out, key=lambda s: not s.skin)


# ---------------------------------------------------------------------------
# The source game's head
# ---------------------------------------------------------------------------

def _pixels(folder: str, path: str):
    """RGBA pixels of a source texture, or None."""
    data = path and shipped_file(folder, 'textures', slashed(path).lower().removeprefix('textures/'))
    return face_skin.image(data, 'RGBA') if data else None


def _strands(folder: str, path: str):
    """The hair texture `path` with its `_hl` highlights laid over it, or None."""
    color, shine = _pixels(folder, path), _pixels(folder, path[:-4] + '_hl' + path[-4:])
    if color is not None and shine is not None:
        shine = face_skin.resized(shine, color.shape[1], color.shape[0])
        color[..., :3] += (shine[..., :3] - color[..., :3]) * shine[..., 3:]
    return color


def _source_skin(folder: str, model: str, texture: str, female: int, tone: np.ndarray, age: int) -> dict:
    """The color and normal map the source engine draws on a skin part, for FGTS `tone` and an `age` in decades."""
    skin = face_paint.Skin((folder, model, female), texture.lower(), age, '', '', '')
    color, detail, bumps = face_paint.source_maps(skin)
    shown = face_skin.drawn_face(color, face_paint.skin_planes(skin), tone, detail)
    return {'texture': np.dstack([shown, np.ones(shown.shape[:2])]), 'bumps': face_skin.image(bumps) if bumps else None, 'skin': True}


def _source_part(folder: str, model: str, face: tuple, head: tuple, **look) -> list:
    """The shapes of a source part worn on `head`, bent by `face` (coefficients, hair length); `look` as in `Drawn`."""
    meshes, out = textured(folder, model), []
    for uvs, verts in worn_shapes(folder, model, *face, head):
        shape = next(s for s in meshes if s.data.num_vertices == len(verts))
        own = {'texture': look.get('texture'), **_alpha(shape), **look}
        if own['texture'] is None:
            own['texture'] = _pixels(folder, shape_texture(shape))
        if own['texture'] is not None:
            geometry = _geometry(shape)
            out.append(Drawn(**{**geometry, 'verts': verts, 'uvs': uvs, 'normals': vertex_normals(verts, geometry['tris'])}, **own))
    return out


def original_shapes(face: tuple, race: dict, hair_rgb: np.ndarray) -> list:
    """The `Drawn` shapes of a person as the source game draws them, the head first.

    `face` is a `source_faces` value, `race` its RACE record.
    """
    entry, female, (whole, _apart), tone, age, worn = face
    folder, sexed, decade = entry['dir'], ('MalePart', 'FemalePart')[female], int(min(max(age, -1), 100) // 10)
    part = lambda k, field: race.get(f'FacePart[{k}].{field}') or race.get(f'{sexed}[{k}].{field}') or ''
    model, head = entry['heads'][female], (entry['heads'][female], female)
    stem = gendered(folder, 'meshes', model.rsplit('.', 1)[0], female, '.nif')
    base = drawn(folder, stem)
    verts = base.verts + np.tensordot(whole, read_egm(source_file(folder, stem, '.egm'))[:, :len(base.verts)], 1)
    out = [Drawn(verts, base.faces, vertex_normals(verts, base.faces), base.uvs,
                 **_source_skin(folder, model, entry['faces'][female], female, tone, decade))]
    ears, eyes, others = _PARTS[entry['paired']]
    for k in others:
        path, texture = slashed(part(k, 'Model')), slashed(part(k, 'Texture'))
        if not path or k in ears and k != ears[female]:
            continue
        if k in ears and texture:
            look = _source_skin(folder, path, texture, female, tone, -1)
        else:
            look = {'texture': _pixels(folder, worn['eyes'] if k in eyes else texture), 'shine': _EYE_SHINE * (k in eyes)}
        out += _source_part(folder, path, (whole, 0.0), head, **look)
    dye = np.array([*(2 * hair_rgb), 1])
    for name, path in worn['parts'].items():
        strands = _strands(folder, worn['strands']) if name == face_bake.HAIR else None
        for shape in _source_part(folder, path, (whole, worn['length']), head, texture=strands) if path else ():
            shape.texture = (shape.texture * dye).clip(0, 1)
            out.append(shape)
    return out


# ---------------------------------------------------------------------------
# The tool
# ---------------------------------------------------------------------------

def people(export: Path, names: list) -> list:
    """[(EditorID, `source_faces` key, its value, RACE record, hair RGB 0..1)] of a plugin's people, in the order of `names`."""
    low = lambda text: int(text or '0', 16) & 0x00FFFFFF
    faces, records = source_faces(export), {r.get('EditorID', '').lower(): r for r in iter_records(str(export / 'NPC_.txt'))}
    races = {low(r['FormID']): r for folder in [*master_dirs(export), export] for r in iter_records(str(Path(folder) / 'RACE.txt'))}
    out = []
    for name in names:
        rec = records[name.lower()]
        key = next(k for k in faces if k[1] == low(rec['FormID']))
        out.append((name, key, faces[key], races[low(rec['RNAM.Race'])], np.array([float(rec.get(f'HCLR.{c}') or 128) for c in 'RGB']) / 255))
    return out


def labeled(tiles: list, wide: int) -> Image.Image:
    """A sheet of (label, picture) tiles, `wide` to a row."""
    size = tiles[0][1].width
    sheet = Image.new('RGB', (size * wide, size * -(-len(tiles) // wide)))
    for i, (label, picture) in enumerate(tiles):
        ImageDraw.Draw(picture).text((8, 6), label, fill='yellow', font=ImageFont.load_default(20))
        sheet.paste(picture, (i % wide * size, i // wide * size))
    return sheet


def _row(job: tuple) -> list:
    """One person's (label, picture) tiles."""
    (name, (owner, fid), face, race, hair), plugin, folders, yaws, size, original = job
    nif = converted_file('meshes', f'actors/character/facegendata/facegeom/{owner or plugin.lower()}/{fid:08x}.nif', folders)
    if nif is None:
        raise FileNotFoundError(f'{name} has no baked face in {folders}')
    heads = [(name, head_shapes(nif, reader(folders)))]
    if original:
        heads.append((f'{name}, source game', original_shapes(face, race, hair)))
    return [(label, draw(shapes, yaw, size)) for label, shapes in heads for yaw in yaws]


def main():
    """Draw the named people to one sheet."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('plugin')
    ap.add_argument('names', nargs='+', help='EditorIDs of NPCs')
    ap.add_argument('--out', required=True)
    ap.add_argument('--original', action='store_true', help="add the source game's own drawing")
    ap.add_argument('--views', default='0,35', help='comma-separated yaw angles')
    ap.add_argument('--size', type=int, default=450)
    ap.add_argument('--folder', help="a mod folder searched before the plugin's output")
    args = ap.parse_args()
    folders = '|'.join(filter(None, (args.folder, f'output/{args.plugin}')))
    yaws = [float(y) for y in args.views.split(',')]
    jobs = [(who, args.plugin, folders, yaws, args.size, args.original) for who in people(Path('export') / args.plugin, args.names)]
    with ProcessPoolExecutor(min(worker_count(), len(jobs))) as pool:
        tiles = [tile for row in pool.map(_row, jobs) for tile in row]
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    labeled(tiles, len(yaws) * (1 + args.original)).save(args.out)
    print(args.out)


if __name__ == '__main__':
    main()
