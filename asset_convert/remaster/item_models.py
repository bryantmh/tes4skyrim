"""Redraw a converted game's items and clutter with Oblivion Remastered's models, as a loose mod over its archives.

Only what is drawn changes: a model keeps its converted collision, inventory marker and flags, and stays as it is when
it moves, burns or glows, or its remade mesh has another size or a material this cannot carry over.
See: docs/commentary/asset_convert_remaster.md#items
"""
import mmap
import re
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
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
from asset_convert.remaster.materials import PLAIN, Look, Materials, texture_key
from asset_convert.sources import output_files
from asset_convert.texture.image_transcode import encode_dds
from output_layout import plugin_out_root, record_dir
from tes4_export.tes4_reader import detect_header_size, get_string, get_subrecord, read_group_records

#: The record types redrawn, and what a model's path must hold: of the statics, only clutter.
TYPES = {b'INGR': '', b'MISC': '', b'ALCH': '', b'STAT': 'clutter/'}
#: All a model may hold to be redrawn, besides one Havok body: anything else moves, burns, or faces the camera.
STILL = {'BSFadeNode', 'NiNode', 'NiTriShape', 'NiTriShapeData', 'BSLightingShaderProperty', 'BSShaderTextureSet',
         'NiAlphaProperty', 'BSInvMarker', 'BSXFlags', 'NiStringExtraData'}
#: Vanilla Skyrim's reflection for metal.
METAL_CUBEMAP = 'textures/cubemaps/shinydull_e.dds'.replace('/', chr(92))
#: The share of a model's diagonal a side of its box may move, and what a tiny one's may in units.
FIT_SHARE, FIT_UNITS = 0.15, 0.75
#: Pixels a side for the part of a texture a model uses.
TEXTURE_SIDE = 1024


# ----------------------------------------------------------------------------
#  Which mesh each model gets
# ----------------------------------------------------------------------------

def item_models(master: Path) -> dict:
    """{model path (lower case, below meshes): EditorIDs, lower case, of the items of the plugin `master` it draws}."""
    found = {}
    with open(master, 'rb') as handle, mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ) as data:
        for kind, folder in TYPES.items():
            for record in read_group_records(data, len(data), detect_header_size(data), kind):
                path = re.sub(r'[\\/]+', '/', get_string(get_subrecord(record, 'MODL'))).lower()
                if path.endswith('.nif') and folder in path:
                    found.setdefault(path, []).append(get_string(get_subrecord(record, 'EDID')).lower())
    return dict(sorted(found.items()))


def drawn_mesh(drawn: list) -> str:
    """The mesh more than half of the forms use, and use alone, by their sets of meshes `drawn`; '' without one."""
    meshes, count = Counter(drawn).most_common(1)[0]
    return min(meshes) if len(meshes) == 1 and count * 2 > len(drawn) else ''


def remade_meshes(remaster: Remaster, models: dict) -> dict:
    """{model: the mesh the game's own forms draw most of its items with, or without such forms the remade mesh of its
    name}; a model that forms put together from several meshes is left out.
    """
    forms = {name.rsplit('/bp_', 1)[1]: name for name in remaster.packages if name.startswith('forms/') and '/bp_' in name}
    remaster.unpack(forms[e] for editors in models.values() for e in editors if e in forms)
    out = {}
    for model, editors in models.items():
        drawn = [frozenset(n for n in remaster.references(forms[e]) if '/SM_' in n) for e in editors if e in forms]
        mesh = drawn_mesh([d for d in drawn if d]) if any(drawn) else remaster.remade.get(Path(model).stem)
        if mesh:
            out[model] = mesh
    return out


def still(root) -> bool:
    """Whether the model under `root` is only lit shapes that never move: no flame, animation, glow, hinge or second body."""
    blocks = list(root.tree())
    havok = [type(b).__name__ for b in blocks if type(b).__name__.startswith('bhk')]
    if {type(b).__name__ for b in blocks} - STILL - set(havok) or any('Constraint' in name for name in havok):
        return False
    glows = any(b.shader_flags_1.slsf_1_own_emit and b.emissive_multiple for b in blocks
                if isinstance(b, NifFormat.BSLightingShaderProperty))
    return not glows and sum(name.startswith('bhkRigidBody') for name in havok) <= 1


def two_sided(root) -> bool:
    """Whether any shape under `root` shows its back, as cloth does."""
    return any(b.shader_flags_2.slsf_2_double_sided for b in root.tree() if isinstance(b, NifFormat.BSLightingShaderProperty))


def apart(data, parts: list) -> tuple:
    """(units the farthest side of the remade mesh's box lies from the converted model's, that model's diagonal)."""
    shapes = shapes_of(data)
    if not shapes:
        raise ValueError('it has no drawn shape')
    ours = np.vstack([points_of(s) for s in shapes])
    theirs = np.vstack([rows[np.unique(tris), :3] for _, rows, tris in parts])
    gap = max(np.abs(ours.min(0) - theirs.min(0)).max(), np.abs(ours.max(0) - theirs.max(0)).max())
    return float(gap), float(np.linalg.norm(np.ptp(ours, axis=0)))


# ----------------------------------------------------------------------------
#  Materials and textures
# ----------------------------------------------------------------------------

def looks_of(remaster: Remaster, meshes: list) -> tuple:
    """({material: Look}, {material: why it cannot be read}) of every material the unpacked `meshes` name."""
    names = {n for mesh in meshes for n in remaster.references(mesh) if '/M' in n and '/SM_' not in n}
    materials = Materials(remaster)
    materials.unpack(names)
    looks, bad = {}, {}
    for name in sorted(n.lower() for n in names):
        try:
            looks[name] = materials.look(name)
        except (ValueError, KeyError) as error:
            bad[name] = str(error) if isinstance(error, ValueError) else PLAIN
    remaster.unpack({texture for look in looks.values() for texture in (look.color, look.normal)})
    for name, look in looks.items():
        if look.kind == 'NNRM' and texture_pixels(remaster.path(look.normal), 64)[..., 3].mean() > 25:
            looks[name] = replace(look, metal=True)
    return looks, bad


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
    if look.recolored:
        color[..., :3] = look.recolor(color[..., :3])
    if not look.leaf:
        color[..., 3] = 255
    files = {'': color, '_n': np.dstack([normal[..., 0], normal[..., 1], (z + 1) * 127.5, shine])}
    if look.metal:
        mask = normal[..., 3] * np.clip(1.15 - normal[..., 2] / 255, 0, 1)
        files['_m'] = np.dstack([mask] * 3 + [np.full_like(mask, 255)])
    for suffix, pixels in files.items():
        image = Image.fromarray(pixels.astype(np.uint8), 'RGBA')
        image.thumbnail((side, side), Image.LANCZOS)
        (folder / f'{key}{suffix}.dds').write_bytes(encode_dds(image))


# ----------------------------------------------------------------------------
#  Models
# ----------------------------------------------------------------------------

def shape_of(name: str, look: Look, rows: np.ndarray, triangles: np.ndarray, textures: Path, backs: bool):
    """The render shape of one mesh section, drawn from behind too with `backs`."""
    a, b, c = (rows[triangles[:, i], :3] for i in range(3))
    triangles = triangles[np.linalg.norm(np.cross(b - a, c - a), axis=1) > 2e-5]
    used, index = np.unique(triangles, return_inverse=True)
    payload = {'verts': rows[used].tolist(), 'tris': index.reshape(-1, 3).tolist()}
    shader = lighting(textures, texture_key(look), look.leaf or backs, 60.0, 1.0,
                      cubemap=METAL_CUBEMAP if look.metal else None)
    shape = build_shape(name, payload, shader)
    if look.leaf:
        cut_out(shape)
    return shape


def redraw(job: tuple) -> dict:
    """Build one model; what became of it as {model, covers and built, or kept: why it keeps its original}."""
    model, raw, mesh, looks, bad, folder, textures = job
    row = {'model': model}
    try:
        data = read_nif(raw)
        root = data.roots[0]
        if not still(root):
            raise ValueError('it moves, burns or glows')
        backs = two_sided(root)
        nodes = [c.name.decode('latin1') for c in root.children if not isinstance(c, NifFormat.NiTriShape)]
        parts = static_mesh(mesh)
        gap, size = apart(data, parts)
        if gap > max(FIT_UNITS, FIT_SHARE * size):
            raise ValueError('another size')
        unread = [bad.get(name.lower(), PLAIN) for name, *_ in parts if name.lower() not in looks]
        if unread:
            raise ValueError(unread[0])
        shapes = [shape_of(f'{Path(model).stem}:{i}', looks[name.lower()], rows, tris, textures, backs)
                  for i, (name, rows, tris) in enumerate(parts)]
        redrawn = replace_geometry(raw, {'': shapes, **{node: [] for node in nodes}})
        target = folder / model
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(redrawn)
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
            (key, look, remaster.path(look.color), remaster.path(look.normal), folder / textures, side)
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
