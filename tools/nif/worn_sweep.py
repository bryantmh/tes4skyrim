"""
Sweep every wearable of built plugins for see-through holes, skin poking through, and parts that never draw.

For each ARMO's armor addon the scene the engine draws is put together from
the shipped files: the worn mesh less the partitions whose slot the addon does
not claim, and the body sections its slots leave visible. It is skinned on
Skyrim's skeleton at rest, crouched and reaching, and viewed from all sides.

    python -m tools.nif.worn_sweep scan <plugin>... --out DIR [--pairs N] [--workers N]
    python -m tools.nif.worn_sweep report --out DIR [--top N]
    python -m tools.nif.worn_sweep sheet --out DIR --png FILE [--top N] [--by hole|poke|undrawn]

`scan` appends each result to DIR/results.jsonl and skips what is there.
See: docs/reference/python_tools.md
"""

import argparse
import collections
import json
import random
import struct
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

from asset_convert import paths
from asset_convert.character import skin_retarget
from asset_convert.character.body_slots import is_skin_shape, triangle_parts
from asset_convert.character.morrowind_coverage import hidden_skin
from asset_convert.character.wrap_mesh import geom_triangles, iter_skinned_geoms, read_nif
from asset_convert.sources import output_files, skyrim_assets
from tes5_import.base import tes5_reader
from tools.nif import head_fit_metrics
from tools.nif.head_fit_metrics import rasterize, view_basis

# ---------------------------------------------------------------------------
# What is measured
# ---------------------------------------------------------------------------

#: Pose name -> [(bones by name part, direction they turn toward, degrees)], parents first.
POSES = {'rest': [],
         'crouch': [(('Spine1 ',), (0, 1, 0), 25), (('L Thigh', 'R Thigh'), (0, 1, 0), 70),
                    (('L Calf ', 'R Calf '), (0, -1, 0), 85)],
         'reach': [(('L UpperArm', 'R UpperArm'), (0, 0, 1), 70), (('L Forearm ', 'R Forearm '), (0, 1, 0), 70)]}

#: Bone name part -> the name part of the bone it points at.
_POINTS_AT = {'Spine1 ': 'Neck ', 'Thigh': 'Calf ', 'Calf ': 'Foot', 'UpperArm': 'Forearm ', 'Forearm ': 'Hand '}

#: (elevation, azimuth) of the views, at rest and in the moving poses.
VIEWS = {True: [(0, a) for a in range(0, 360, 45)] + [(40, 0), (40, 180), (-40, 0), (-40, 180)],
         False: [(0, 0), (0, 90), (0, 180), (0, 270)]}

#: A body pixel whose drawn surface lies this far behind the middle of the bare body is a hole.
_HOLE_DEPTH = 0.5

#: Pixels inside the bare body's outline where a slimmer garment is no hole.
_OUTLINE = 4

#: A gap open to the space around the figure is a slimmer garment, not a hole, below this area.
_OPEN_AREA = 40.0

#: Skin this close over an armor face, nearer the camera, has come through it.
_POKE_DEPTH = 1.5

#: Units per pixel of the views.
PIXEL = 0.5

#: Pixels a hole or poke must be thick to count; thinner is a seam.
_SEAM = 1

#: Skin file stem -> the body partitions it holds, as the body patch splits them.
BODY_FILES = {'malebody': (32, 34, 60), 'malebodylegs': (49,), 'malebodycalves': (38,), 'malehands': (33,),
              'malehandsright': (59,), 'malefeet': (37,), 'malehead': (30,)}

#: Output folders searched for a plugin's meshes after its own.
_SHARED = ('Morroblivion Hybrid Assets', 'Morrowind_ob.esm', 'Oblivion.esm')

#: Slot pairs whose pieces meet on the body: torso-legs, legs-feet, torso-hands, torso-head.
_MEETING = ((32, 49), (49, 37), (32, 33), (32, 59), (32, 31))


class Piece(NamedTuple):
    """One armor addon of a wearable: its plugin, item, gender, slots and worn mesh."""

    plugin: str
    item: str
    female: bool
    slots: tuple
    model: str


class Shape(NamedTuple):
    """A drawn shape: posed vertices per pose, triangles, whether it is skin, and whether both sides draw."""

    verts: dict
    tris: np.ndarray
    skin: bool
    two_sided: bool


# ---------------------------------------------------------------------------
# Records
# ---------------------------------------------------------------------------

def _slots(rec) -> tuple:
    """The biped slots of a record's BOD2 (or BODT)."""
    data = rec.sub(b'BOD2') or rec.sub(b'BODT')
    flags = struct.unpack_from('<I', data)[0] if data else 0
    return tuple(30 + bit for bit in range(32) if flags >> bit & 1)


def pieces(plugin: str) -> list:
    """Every distinct worn mesh of `plugin`'s wearables that people wear, as `Piece`s."""
    raw = (paths.OUTPUT / plugin / plugin).read_bytes()
    addons, items = {}, []
    for rec in tes5_reader.records(raw, b'ARMO', b'ARMA'):
        if rec.sig == b'ARMA':
            addons[rec.form_id] = rec
        else:
            items.append(rec)
    found = {}
    for item in items:
        for link in (struct.unpack('<I', d)[0] for tag, d in item.subs() if tag == b'MODL' and len(d) == 4):
            addon = addons.get(link)
            for female, tag in ((False, b'MOD2'), (True, b'MOD3')):
                model = addon.string(tag).lower() if addon is not None else ''
                if model and not model.startswith('actors'):
                    key = (female, _slots(addon), model)
                    found.setdefault(key, Piece(plugin, item.string(b'EDID'), *key))
    return list(found.values())


def pairs(found: list, count: int) -> list:
    """`count` seeded pairs of `found` whose pieces meet on the body, those of one set (shared name start) first."""
    rng, out = random.Random(7), []
    by_slot = collections.defaultdict(list)
    for p in found:
        for slot in p.slots:
            by_slot[p.female, slot].append(p)
    for female in (False, True):
        for one, other in _MEETING:
            made = [(a, b) for a in by_slot[female, one] for b in by_slot[female, other]
                    if not set(a.slots) & set(b.slots)]
            rng.shuffle(made)
            made.sort(key=lambda ab: _kinship(*ab), reverse=True)
            half = count // (4 * len(_MEETING))
            out += made[:half] + rng.sample(made[half:], min(half, len(made[half:])))
    return out


def _kinship(a: Piece, b: Piece) -> int:
    """How long a start the two item names share, up to 12."""
    return next((i for i, (x, y) in enumerate(zip(a.item[:12], b.item[:12])) if x != y), 12)


# ---------------------------------------------------------------------------
# The scene
# ---------------------------------------------------------------------------

@lru_cache(maxsize=None)
def _mesh_index(plugin: str) -> dict:
    """Lower-case path under meshes -> the file, over the plugin's folder and the shared ones."""
    out = {}
    for name in (*reversed(_SHARED), plugin):
        root = paths.OUTPUT / name / 'meshes'
        if (paths.OUTPUT / name).is_dir():
            out.update({str(k).replace(chr(92), '/').lower(): root / k
                        for k in output_files.files_under(str(root), '.nif')})
    return out


def _mesh_bytes(piece: Piece):
    """The weight-0 worn mesh's bytes, or None when nothing ships it."""
    model = piece.model.replace(chr(92), '/')
    index = _mesh_index(piece.plugin)
    thin = model[:-6] + '_0.nif' if model.endswith('_1.nif') else model
    path = index.get(thin) or index.get(model)
    if path is not None:
        return output_files.read_bytes(str(path))
    return skyrim_assets.get_asset_bytes(chr(92).join(('meshes', piece.model)))


@lru_cache(maxsize=2)
def _parents(female: bool) -> dict:
    """Bone -> its parent on Skyrim's skeleton, parents before children."""
    name = 'skeleton_female.nif' if female else 'skeleton.nif'
    folder = 'character assets female' if female else 'character assets'
    raw = skyrim_assets.get_asset_bytes(chr(92).join(('meshes', 'actors', 'character', folder, name)))
    out = {}

    def visit(node, parent):
        """Record `node` under `parent`, then its children."""
        name = skin_retarget.get_block_name(node)
        out[name] = parent
        for child in getattr(node, 'children', ()):
            if child is not None:
                visit(child, name)
    for root in read_nif(raw).roots:
        visit(root, None)
    return out


def _turn(direction, toward, degrees: float) -> np.ndarray:
    """Row-vector rotation turning `direction` toward `toward` by `degrees`."""
    axis = np.cross(direction, toward)
    axis /= max(np.linalg.norm(axis), 1e-9)
    k = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
    a = np.radians(degrees)
    return (np.eye(3) + np.sin(a) * k + (1 - np.cos(a)) * k @ k).T


@lru_cache(maxsize=None)
def pose_bones(female: bool, pose: str) -> dict:
    """Bone -> world matrix (row vectors) of Skyrim's skeleton in `pose`."""
    world = {k: v.copy() for k, v in skin_retarget.load_skeleton(skin_retarget.SKYRIM.skeletons[female]).items()}
    parents = _parents(female)

    def under(bone, top):
        """Whether `bone` is `top` or hangs below it."""
        while bone is not None and bone != top:
            bone = parents.get(bone)
        return bone == top
    for names, toward, degrees in POSES[pose]:
        for name in names:
            bone = next(b for b in world if name in b)
            side = name[:2] if name[:2] in ('L ', 'R ') else ''
            tip = next(side + t for part, t in _POINTS_AT.items() if part.strip() in name)
            at = world[bone][3, :3].copy()
            m = np.eye(4)
            m[:3, :3] = _turn(world[next(b for b in world if tip in b)][3, :3] - at, toward, degrees)
            m[3, :3] = at - at @ m[:3, :3]
            for b in world:
                if under(b, bone):
                    world[b] = world[b] @ m
    return world


def _posed(shape, root, female: bool) -> dict:
    """The shape's vertices in every pose, skinned as the engine does it."""
    skin = shape.skin_instance
    base = np.array([[v.x, v.y, v.z, 1.0] for v in shape.data.vertices])
    total, out = np.zeros(len(base)), {p: np.zeros((len(base), 3)) for p in POSES}
    for bone, bind in zip(skin.bones, skin.data.bone_list):
        rows = np.array([w.index for w in bind.vertex_weights], dtype=int)
        if bone is None or not len(rows):
            continue
        weight = np.array([w.weight for w in bind.vertex_weights])
        local = base[rows] @ skin_retarget.skin_transform_to_np(bind.skin_transform)
        np.add.at(total, rows, weight)
        for pose in POSES:
            world = pose_bones(female, pose).get(skin_retarget.get_block_name(bone))
            if world is None:
                world = skin_retarget.m44_to_np(bone.get_transform(root))
            np.add.at(out[pose], rows, weight[:, None] * (local @ world)[:, :3])
    return {p: v / np.maximum(total, 1e-9)[:, None] for p, v in out.items()}


def _two_sided(shape) -> bool:
    """Whether the shape's shader draws back faces."""
    return any(getattr(getattr(p, 'shader_flags_2', None), 'slsf_2_double_sided', 0)
               for p in getattr(shape, 'bs_properties', ()) if p is not None)


def _slot(part: int) -> int:
    """The biped slot a skin partition's body part draws on."""
    return part - 100 if 130 <= part < 162 else part


def shapes_of(raw, female: bool, claimed=None) -> tuple:
    """(drawn `Shape`s of a worn mesh, triangles lost to partitions outside the `claimed` slots, all triangles)."""
    drawn, lost, total = [], 0, 0
    for shape, root in iter_skinned_geoms(read_nif(raw)):
        tris = geom_triangles(shape)
        total += len(tris)
        if claimed is not None and hasattr(shape.skin_instance, 'partitions'):
            keep = np.isin([_slot(p) for p in triangle_parts(shape, tris)], claimed)
            lost += int((~keep).sum())
            tris = tris[keep]
        if len(tris):
            drawn.append(Shape(_posed(shape, root, female), tris, is_skin_shape(shape), _two_sided(shape)))
    return drawn, lost, total


@lru_cache(maxsize=2)
def _body(female: bool) -> dict:
    """Skin file partitions -> its drawn shapes, for the body the patch splits."""
    out = {}
    folder = paths.OUTPUT / 'Body Slots Patch' / 'meshes' / 'actors' / 'character' / 'character assets' / 'tes4'
    for stem, parts in BODY_FILES.items():
        name = ('fe' if female else '') + stem + ('.nif' if stem == 'malehead' else '_0.nif')
        path = folder / name
        raw = path.read_bytes() if path.exists() else skyrim_assets.get_body_nif_bytes(name)
        out[parts] = [s._replace(skin=True) for s in shapes_of(raw, female)[0]]
    return out


def visible_body(female: bool, slots) -> list:
    """The body shapes still drawn beside items claiming `slots`."""
    hidden = hidden_skin(frozenset(slots)) | ({30} & set(slots))
    return [s for parts, shapes in _body(female).items() if not set(parts) <= hidden for s in shapes]


# ---------------------------------------------------------------------------
# Measuring
# ---------------------------------------------------------------------------

#: Screen window (right, up) in units, wide enough for a reaching figure.
_WINDOW = ((-62.0, -40.0), (62.0, 135.0))


def depth_of(shapes: list, pose: str, basis, far: bool = False) -> np.ndarray:
    """Depth toward the camera of the nearest face drawn at each pixel, back faces culled; -inf where none.

    `far` gives the farthest back face instead, inf where none.
    """
    side = -1.0 if far else 1.0
    low, high = np.array(_WINDOW[0]), np.array(_WINDOW[1])
    size = tuple(int(n) for n in ((high - low) / PIXEL)[::-1])
    fine = head_fit_metrics.PIXEL / PIXEL
    verts, tris, offset = [], [], 0
    for s in shapes:
        v = s.verts[pose] @ basis.T * (fine, fine, side)
        t = s.tris
        if not s.two_sided:
            a, b, c = (v[t[:, i], :2] for i in range(3))
            t = t[side * ((b - a)[:, 0] * (c - a)[:, 1] - (b - a)[:, 1] * (c - a)[:, 0]) > 0]
        verts.append(v)
        tris.append(t + offset)
        offset += len(v)
    if not verts or not sum(map(len, tris)):
        return np.full(size, -side * np.inf)
    return side * rasterize(np.vstack(verts), np.vstack(tris), low * fine, size)[0]


@lru_cache(maxsize=None)
def _bare(female: bool, pose: str, view: tuple) -> np.ndarray:
    """Depth of the middle of the whole naked body, NaN off it."""
    body, basis = [s for shapes in _body(female).values() for s in shapes], view_basis(*view)
    with np.errstate(invalid='ignore'):
        return (depth_of(body, pose, basis) + depth_of(body, pose, basis, far=True)) / 2.0


def _enclosed(hole, empty) -> np.ndarray:
    """`hole` without its small parts that open onto the `empty` space around the figure."""
    around = ndimage.label(empty)[0]
    parts, count = ndimage.label(hole)
    for i in range(1, count + 1):
        part = parts == i
        if part.sum() * PIXEL ** 2 < _OPEN_AREA and (around[part] == around[0, 0]).any():
            hole = hole & ~part
    return hole


def flaws(shapes: list, female: bool, pose: str, view: tuple) -> tuple:
    """(hole mask, poke mask) of a dressed figure seen from `view`, seams thinner than `_SEAM` pixels dropped."""
    basis, bare = view_basis(*view), _bare(female, pose, view)
    skin = depth_of([s for s in shapes if s.skin], pose, basis)
    gear = depth_of([s for s in shapes if not s.skin], pose, basis)
    ball = ndimage.generate_binary_structure(2, 1)
    seen = np.maximum(skin, gear)
    with np.errstate(invalid='ignore'):
        hole = ndimage.binary_erosion(np.isfinite(bare), ball, iterations=_OUTLINE) & (seen < bare - _HOLE_DEPTH)
        poke = np.isfinite(gear) & (skin > gear) & (skin - gear < _POKE_DEPTH)
    hole, poke = (ndimage.binary_opening(m, ball, iterations=_SEAM) for m in (hole, poke))
    return _enclosed(hole, ~np.isfinite(seen)), poke


def dressed(worn: list) -> tuple:
    """(every shape drawn on a figure wearing `worn`, lost triangles, all gear triangles, missing meshes)."""
    female, shapes, lost, total, missing = worn[0].female, [], 0, 0, []
    for piece in worn:
        raw = _mesh_bytes(piece)
        if raw is None:
            missing.append(piece.model)
            continue
        drawn, gone, count = shapes_of(raw, female, piece.slots)
        shapes, lost, total = shapes + drawn, lost + gone, total + count
    slots = {slot for piece in worn for slot in piece.slots}
    return shapes + visible_body(female, slots), lost, total, missing


def measure(worn: list) -> dict:
    """The worst hole and poke areas (square units, with pose and view) of a figure wearing `worn`."""
    shapes, lost, total, missing = dressed(worn)
    row = {'worn': [list(p) for p in worn], 'missing': missing, 'lost': lost, 'tris': total}
    worst = {'hole': [0.0, '', None], 'poke': [0.0, '', None]}
    for pose in POSES if not missing else ():
        for view in VIEWS[pose == 'rest']:
            for kind, mask in zip(worst, flaws(shapes, worn[0].female, pose, view)):
                area = float(mask.sum()) * PIXEL ** 2
                row[f'{kind}_{pose}'] = max(row.get(f'{kind}_{pose}', 0.0), round(area, 1))
                if area > worst[kind][0]:
                    worst[kind] = [round(area, 1), pose, view]
    return {**row, **worst}


def _job(worn: list) -> dict:
    """`measure`, with a failure reported in its row."""
    try:
        return measure(worn)
    except Exception as e:
        return {'worn': [list(p) for p in worn], 'error': repr(e)}


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

def _key(worn) -> str:
    """Identity of a set of worn pieces."""
    return json.dumps([list(p) for p in worn])


def _rows(out: Path) -> list:
    """The results saved in `out`."""
    path = out / 'results.jsonl'
    return [json.loads(line) for line in path.read_text('utf8').splitlines()] if path.exists() else []


def scan(plugins: list, out: Path, pair_count: int, workers: int) -> None:
    """Measure every piece of `plugins`, or `pair_count` pairs each, saving each result as it comes."""
    out.mkdir(parents=True, exist_ok=True)
    done = {_key(r['worn']) for r in _rows(out)}
    jobs = []
    for plugin in plugins:
        found = pieces(plugin)
        sets = pairs(found, pair_count) if pair_count else [(p,) for p in found]
        left = [list(s) for s in sets if _key(s) not in done]
        print(f'{plugin}: {len(sets)} to measure, {len(left)} left', flush=True)
        jobs += left
    with ProcessPoolExecutor(workers) as pool, open(out / 'results.jsonl', 'a', encoding='utf8') as f:
        for row in pool.map(_job, jobs, chunksize=2):
            f.write(json.dumps(row) + '\n')
            f.flush()


def _score(row: dict, kind: str) -> float:
    """How bad a result is by `kind`: a flaw's area, or the share of triangles never drawn."""
    if kind == 'undrawn':
        return row.get('lost', 0) / max(row.get('tris', 0), 1)
    return row.get(kind, [0.0])[0]


def report(out: Path, top: int) -> None:
    """Print, per plugin, how many results show each flaw, and the worst of each."""
    rows = _rows(out)
    by = collections.defaultdict(list)
    for r in rows:
        by[r['worn'][0][0]].append(r)
    for plugin, rs in by.items():
        print(f"{plugin}: {len(rs)} measured, {sum('error' in r for r in rs)} failed, "
              f"{sum(bool(r.get('missing')) for r in rs)} mesh missing, "
              f"{sum(_score(r, 'undrawn') > 0.02 for r in rs)} with parts undrawn, "
              + ', '.join(f"{sum(_score(r, k) > 6 for r in rs)} {k}" for k in ('hole', 'poke')))
        for kind in ('hole', 'poke', 'undrawn'):
            for r in sorted(rs, key=lambda r: -_score(r, kind))[:top]:
                if _score(r, kind) > 0.02:
                    print(f"  {kind:8}{_score(r, kind):8.2f}  {r.get(kind, '')}  "
                          + ' + '.join(f"{w[1]}{'(f)' if w[2] else ''} {w[3]} {w[4]}" for w in r['worn']))
        for r in [r for r in rs if 'error' in r or r.get('missing')][:top]:
            print('  ', r.get('error') or r['missing'], r['worn'][0][1])


def _tile(row: dict, kind: str, size: int) -> Image.Image:
    """The worst view of a result: skin tan, gear gray, holes red, pokes yellow."""
    worn = [Piece(p[0], p[1], p[2], tuple(p[3]), p[4]) for p in row['worn']]
    flaw = row[kind] if row.get(kind, [0])[0] else [0, 'rest', (0, 0)]
    pose, view = flaw[1], tuple(flaw[2])
    shapes, basis = dressed(worn)[0], view_basis(*view)
    skin, gear = (depth_of([s for s in shapes if s.skin is want], pose, basis) for want in (True, False))
    depth = np.maximum(skin, gear)
    slope = np.nan_to_num(np.gradient(np.where(np.isfinite(depth), depth, 0.0), axis=1))
    shade = np.clip(0.75 - 0.25 * slope, 0.25, 1.0)[..., None]
    rgb = np.where((skin > gear)[..., None], (230, 175, 140), (150, 165, 190)) * shade
    rgb[~np.isfinite(depth)] = (25, 25, 30)
    hole, poke = flaws(shapes, worn[0].female, pose, view)
    rgb[hole], rgb[poke] = (255, 0, 0), (255, 255, 0)
    img = Image.fromarray(rgb[::-1].astype('uint8')).resize((size * 5 // 7, size))
    ImageDraw.Draw(img).multiline_text((2, 2), f'{_score(row, kind):.1f} {pose} {view}\n' + '\n'.join(
        f"{p.plugin[:9]} {p.item[:26]}{'(f)' if p.female else ''}" for p in worn), fill='white')
    return img


def sheet(out: Path, png: Path, top: int, kind: str, size: int = 420, cols: int = 7) -> None:
    """Draw the `top` worst results of each plugin by `kind`, one per worn mesh."""
    best = {}
    for r in sorted(_rows(out), key=lambda r: _score(r, kind)):
        if not r.get('missing') and 'error' not in r and _score(r, kind) > 0.02:
            best[tuple(w[4] for w in r['worn'])] = r
    chosen = collections.defaultdict(list)
    for r in sorted(best.values(), key=lambda r: -_score(r, kind)):
        if len(chosen[r['worn'][0][0]]) < top:
            chosen[r['worn'][0][0]].append(r)
    tiles = [_tile(r, kind, size) for rs in chosen.values() for r in rs]
    width = size * 5 // 7
    page = Image.new('RGB', (cols * width, -(-len(tiles) // cols) * size))
    for i, tile in enumerate(tiles):
        page.paste(tile, (i % cols * width, i // cols * size))
    page.save(png)
    print(png, len(tiles), 'tiles')


def main() -> None:
    """Command line."""
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('command', choices=('scan', 'report', 'sheet'))
    parser.add_argument('plugins', nargs='*')
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--pairs', type=int, default=0)
    parser.add_argument('--workers', type=int, default=12)
    parser.add_argument('--top', type=int, default=8)
    parser.add_argument('--by', choices=('hole', 'poke', 'undrawn'), default='hole')
    parser.add_argument('--png', type=Path)
    a = parser.parse_args()
    if a.command == 'scan':
        scan(a.plugins, a.out, a.pairs, a.workers)
    elif a.command == 'report':
        report(a.out, a.top)
    else:
        sheet(a.out, a.png, a.top, a.by)


if __name__ == '__main__':
    main()
