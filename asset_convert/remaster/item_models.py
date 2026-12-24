"""Redraw a converted game's ingredients and misc items with Oblivion Remastered's models, as a loose mod over its archives.

Only what is drawn changes: a model keeps its converted collision, inventory marker and flags, and stays as it is when
its remade mesh has another size, or a material this cannot carry over.
See: docs/commentary/asset_convert_remaster.md#items
"""
import mmap
import re
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import cpu_count
from pathlib import Path

import numpy as np
from PIL import Image

from asset_convert.game_paths import namespace_for
from asset_convert.nif.render_shapes import points_of, replace_geometry, shapes_of
from asset_convert.nif.shape_export import build_shape, cut_out, lighting
from asset_convert.nif.sse_nif import NifFormat, read_nif
from asset_convert.remaster import install
from asset_convert.remaster.game_files import Remaster, static_mesh, texture_pixels
from asset_convert.sources import output_files
from asset_convert.texture.image_transcode import encode_dds
from output_layout import plugin_out_root, record_dir
from tes4_export.tes4_reader import detect_header_size, get_string, get_subrecord, read_group_records

#: The record types redrawn.
TYPES = (b'INGR', b'MISC')
#: The normal map kinds read: normal x, normal y and roughness, then nothing, metal, glow, translucency or scatter.
NORMAL_KINDS = ('NNR', 'NNRM', 'NNRE', 'NNRT', 'NNRS')
#: The game's stand-ins for a texture a material leaves out, below their folder and `T_`.
DEFAULTS = ('/NNRE', '/NNR', '/NNRM')
#: Vanilla Skyrim's reflection for metal.
METAL_CUBEMAP = 'textures/cubemaps/shinydull_e.dds'.replace('/', chr(92))
#: The share of a model's diagonal a side of its box may move, and what a tiny one's may in units.
FIT_SHARE, FIT_UNITS = 0.15, 0.75
#: Why a model with a layered, crystal or liquid material keeps its original.
PLAIN = 'its material is not one color and one normal texture'
#: Pixels a side for the part of a texture a model uses.
TEXTURE_SIDE = 1024


# ----------------------------------------------------------------------------
#  Which mesh each model gets
# ----------------------------------------------------------------------------

def item_models(master: Path) -> dict:
    """{model path (lower case, below meshes): EditorIDs, lower case, of the items of the plugin `master` it draws}."""
    found = {}
    with open(master, 'rb') as handle, mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ) as data:
        for kind in TYPES:
            for record in read_group_records(data, len(data), detect_header_size(data), kind):
                model = get_string(get_subrecord(record, 'MODL')).lower()
                if model.endswith('.nif'):
                    path = re.sub(r'[\\/]+', '/', model)
                    found.setdefault(path, []).append(get_string(get_subrecord(record, 'EDID')).lower())
    return dict(sorted(found.items()))


def remade_meshes(remaster: Remaster, models: dict) -> dict:
    """{model: the one mesh the game's own forms draw its items with, else the remade mesh of its name}; a model whose
    forms draw several is left out.
    """
    forms = {name.rsplit('/bp_', 1)[1]: name for name in remaster.packages if name.startswith('forms/items/') and '/bp_' in name}
    remaster.unpack(forms[e] for editors in models.values() for e in editors if e in forms)
    out = {}
    for model, editors in models.items():
        drawn = {n for e in editors if e in forms for n in remaster.references(forms[e]) if '/SM_' in n}
        named = remaster.remade.get(Path(model).stem)
        if len(drawn) == 1 or not drawn and named:
            out[model] = drawn.pop() if drawn else named
    return out


def apart(raw: bytes, parts: list) -> tuple:
    """(units the farthest side of the remade mesh's box lies from the converted model's, that model's diagonal)."""
    shapes = shapes_of(read_nif(raw))
    if not shapes:
        raise ValueError('it has no drawn shape')
    ours = np.vstack([points_of(s) for s in shapes])
    theirs = np.vstack([rows[np.unique(tris), :3] for _, rows, tris in parts])
    gap = max(np.abs(ours.min(0) - theirs.min(0)).max(), np.abs(ours.max(0) - theirs.max(0)).max())
    return float(gap), float(np.linalg.norm(np.ptp(ours, axis=0)))


# ----------------------------------------------------------------------------
#  Materials and textures
# ----------------------------------------------------------------------------

def material(remaster: Remaster, name: str) -> dict:
    """The textures of the material `name`: {'color', 'normal', 'kind', 'leaf'}; raises when it is not a plain one.

    A texture the material does not set is its parent's.
    """
    named = remaster.references(name)
    textures = [n for n in named if '/T_' in n and '/' + n.rsplit('/T_', 1)[1] not in DEFAULTS]
    color = [n for n in textures if n.endswith('_D')]
    normal = [n for n in textures if n.rsplit('_', 1)[-1] in NORMAL_KINDS]
    parent = [n for n in named if '/MIC_' in n and '/MIC_T_' not in n]
    if parent and not (color and normal):
        above = material(remaster, parent[0])
        color, normal = color or [above['color']], normal or [above['normal']]
    if remaster.recolored(name):
        raise ValueError('its material recolors the texture')
    if len(color) != 1 or len(normal) != 1 or set(textures) - {*color, *normal}:
        raise ValueError(PLAIN)
    return {'color': color[0], 'normal': normal[0], 'kind': normal[0].rsplit('_', 1)[1],
            'leaf': any('Foliage' in n or 'Bush' in n for n in named)}


def looks_of(remaster: Remaster, meshes: list) -> tuple:
    """({material: look}, {material: why it cannot be read}) of every material the unpacked `meshes` name."""
    names = {n for mesh in meshes for n in remaster.references(mesh) if '/M' in n and '/SM_' not in n}
    remaster.unpack(names)
    remaster.unpack({n for name in names for n in remaster.references(name) if '/MIC_' in n})
    looks, bad = {}, {}
    for name in sorted(names):
        try:
            looks[name.lower()] = material(remaster, name)
        except (ValueError, KeyError) as error:
            bad[name.lower()] = str(error)
    remaster.unpack({look[k] for look in looks.values() for k in ('color', 'normal')})
    for look in looks.values():
        look['metal'] = look['kind'] == 'NNRM' and bool(texture_pixels(remaster.path(look['normal']), 64)[..., 3].mean() > 25)
    return looks, bad


def texture_key(look: dict) -> str:
    """The file stem of a material's textures."""
    return look['color'].rsplit('/', 1)[1].lower().removeprefix('t_').removesuffix('_d')


def covered(rows: np.ndarray, triangles: np.ndarray) -> float:
    """The side of a square as large as the box a mesh section covers on its texture, at most the whole texture."""
    spans = np.ptp(rows[np.unique(triangles), 6:8], axis=0)
    return float(np.sqrt(np.prod(np.clip(spans, 0.05, 1))))


def texture_sides(rows: list, looks: dict) -> dict:
    """{texture key: (look, texture side, a power of two)} that leaves about TEXTURE_SIDE to the part each model uses."""
    out = {}
    for name, share in (pair for row in rows if 'built' in row for pair in row['covers'].items()):
        look = looks[name]
        side = 2 ** round(np.log2(TEXTURE_SIDE / share))
        out[texture_key(look)] = (look, max(side, out.get(texture_key(look), (None, 0))[1]))
    return out


def write_textures(job: tuple) -> None:
    """Write one material's color, normal and (metal) reflection mask textures, no side over `side`."""
    key, look, color_file, normal_file, folder, side = job
    color, normal = (texture_pixels(file, side).astype(np.float32) for file in (color_file, normal_file))
    x, y = (normal[..., i] / 127.5 - 1 for i in range(2))
    z = np.sqrt(np.clip(1 - x * x - y * y, 0, 1))
    shine = np.minimum((1 - normal[..., 2] / 255) ** 1.5 * 255, 249)
    if not look['leaf']:
        color[..., 3] = 255
    files = {'': color, '_n': np.dstack([normal[..., 0], normal[..., 1], (z + 1) * 127.5, shine])}
    if look['metal']:
        mask = normal[..., 3] * np.clip(1.15 - normal[..., 2] / 255, 0, 1)
        files['_m'] = np.dstack([mask] * 3 + [np.full_like(mask, 255)])
    for suffix, pixels in files.items():
        image = Image.fromarray(pixels.astype(np.uint8), 'RGBA')
        image.thumbnail((side, side), Image.LANCZOS)
        (folder / f'{key}{suffix}.dds').write_bytes(encode_dds(image))


# ----------------------------------------------------------------------------
#  Models
# ----------------------------------------------------------------------------

def shape_of(name: str, look: dict, rows: np.ndarray, triangles: np.ndarray, textures: Path):
    """The render shape of one mesh section."""
    a, b, c = (rows[triangles[:, i], :3] for i in range(3))
    triangles = triangles[np.linalg.norm(np.cross(b - a, c - a), axis=1) > 2e-5]
    used, index = np.unique(triangles, return_inverse=True)
    payload = {'verts': rows[used].tolist(), 'tris': index.reshape(-1, 3).tolist()}
    shader = lighting(textures, texture_key(look), look['leaf'], 60.0, 1.0,
                      cubemap=METAL_CUBEMAP if look['metal'] else None)
    shape = build_shape(name, payload, shader)
    if look['leaf']:
        cut_out(shape)
    return shape


def redraw(job: tuple) -> dict:
    """Build one model; what became of it as {model, covers and built, or kept: why it keeps its original}."""
    model, raw, mesh, looks, bad, folder, textures = job
    row = {'model': model}
    try:
        parts = static_mesh(mesh)
        gap, size = apart(raw, parts)
        if gap > max(FIT_UNITS, FIT_SHARE * size):
            raise ValueError('another size')
        unread = [bad.get(name.lower(), PLAIN) for name, *_ in parts if name.lower() not in looks]
        if unread:
            raise ValueError(unread[0])
        shapes = [shape_of(f'{Path(model).stem}:{i}', looks[name.lower()], rows, tris, textures)
                  for i, (name, rows, tris) in enumerate(parts)]
        nodes = [c.name.decode('latin1') for c in read_nif(raw).roots[0].children if not isinstance(c, NifFormat.NiTriShape)]
        data = replace_geometry(raw, {'': shapes, **{node: [] for node in nodes}})
        target = folder / model
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        row.update(built=True, covers={name.lower(): covered(rows, tris) for name, rows, tris in parts})
    except ValueError as error:
        row['kept'] = str(error)
    return row


def build(remaster: Remaster, source: Path, folder: Path, models: dict) -> list:
    """Redraw `models` ({model: EditorIDs}) of the converted meshes `source` into the mod `folder`; the report rows."""
    found = remade_meshes(remaster, models)
    remaster.unpack(found.values())
    looks, bad = looks_of(remaster, list(found.values()))
    textures = Path('textures') / source.name / 'remaster'
    jobs = [(m, output_files.read_bytes(source / m), remaster.path(mesh), looks, bad, folder / 'meshes' / source.name,
             textures) for m, mesh in found.items()]
    (folder / textures).mkdir(parents=True)
    with ProcessPoolExecutor(max(1, cpu_count() - 1)) as pool:
        rows = list(pool.map(redraw, jobs))
        list(pool.map(write_textures, (
            (key, look, remaster.path(look['color']), remaster.path(look['normal']), folder / textures, side)
            for key, (look, side) in texture_sides(rows, looks).items())))
    return rows + [{'model': m, 'kept': 'no single remade mesh'} for m in models if m not in found]


def convert_items(plugin: str, config: dict, export_dir, out_root) -> bool:
    """Give `plugin` the item models `config` chose: build its remastered items mod, or remove it for the originals.
    False (reason printed) when the remaster, its unpacker or the converted meshes are missing.
    """
    folder = install.mod_folder(plugin, out_root)
    install.remove_items(folder)
    if not install.wants_remaster(config):
        print(f'[{plugin}] Original item models: {folder.name} removed')
        return True
    root = install.find_install(config)
    if root is None:
        print(f'[{plugin}] ERROR: Oblivion Remastered was not found. Choose its install folder where you chose its items.')
        return False
    source = plugin_out_root(out_root, plugin, export_dir) / 'meshes' / namespace_for(record_dir(export_dir, plugin))
    models = {m: editors for m, editors in item_models(root / install.DATA / 'Oblivion.esm').items()
              if output_files.exists(source / m)}
    if not models:
        print(f'[{plugin}] ERROR: no converted item models in {source}. Run the Meshes step first.')
        return False
    retoc = install.retoc()
    if retoc is None:
        return False
    print(f'[{plugin}] Reading item models from {root}')
    remaster = Remaster(retoc, install.index_file(root), install.WORK / 'unpacked')
    try:
        print_report(plugin, build(remaster, source, folder, models))
    except BaseException:
        install.remove_items(folder)
        raise
    finally:
        remaster.clear()
    return True


def print_report(plugin: str, rows: list) -> None:
    """How many models were redrawn, and why the others keep their originals."""
    kept = Counter(row['kept'] for row in rows if 'kept' in row)
    print(f'[{plugin}] Remastered items: {len(rows) - kept.total()} of {len(rows)} models redrawn')
    for why, count in kept.most_common():
        print(f'  {count} keep the original: {why}')
