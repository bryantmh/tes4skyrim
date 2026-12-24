"""Redraw a converted game's items and clutter with Oblivion Remastered's models, as a loose mod over its archives.

Only what is drawn changes: a model keeps its converted collision, inventory marker and flags, and stays as it is when
it moves, burns or glows, or its remade mesh has another size or a material this cannot carry over.
See: docs/commentary/asset_convert_remaster.md#items
"""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from multiprocessing import cpu_count
from pathlib import Path

import numpy as np
from PIL import Image

from asset_convert.game_paths import namespace_for
from asset_convert.nif.render_shapes import collision_blocks, points_of, shapes_of
from asset_convert.nif.shape_export import build_shape, cut_out, lighting
from asset_convert.nif.sse_nif import NifFormat, read_nif
from asset_convert.remaster import install
from asset_convert.remaster.assembly import PICKED, frames_of, moved, onto, rebuilt, resting, world
from asset_convert.remaster.bake import page_layout, page_of, painted
from asset_convert.remaster.game_files import Remaster, static_mesh, texture_pixels
from asset_convert.remaster.layers import textures_of
from asset_convert.remaster.materials import PLAIN, Look, Materials, texture_key
from asset_convert.remaster.plans import Plans, item_models
from asset_convert.remaster.virtual_texture import VirtualTexture, is_virtual
from asset_convert.sources import output_files
from asset_convert.texture.image_transcode import encode_dds
from output_layout import plugin_out_root, record_dir

#: All a model may hold to be redrawn, besides one Havok body: anything else moves, burns, or faces the camera.
STILL = {'BSFadeNode', 'NiNode', 'NiTriShape', 'NiTriShapeData', 'BSLightingShaderProperty', 'BSShaderTextureSet',
         'NiAlphaProperty', 'BSInvMarker', 'BSXFlags', 'NiStringExtraData', 'BSFurnitureMarkerNode'}
#: Why such a model keeps its original.
MOVES = 'it moves, burns or glows'
#: Vanilla Skyrim's reflection for metal.
METAL_CUBEMAP = 'textures/cubemaps/shinydull_e.dds'.replace('/', chr(92))
#: The share of a model's diagonal a side of its box may move, and what a tiny one's may in units.
FIT_SHARE, FIT_UNITS = 0.15, 0.75
#: Pixels a side for the part of a texture a model uses.
TEXTURE_SIDE = 1024
#: Points of each model that decide which of its nodes a remade mesh was saved in the space of.
SAMPLE = 400


# ----------------------------------------------------------------------------
#  What stays as it is
# ----------------------------------------------------------------------------

def still(root) -> bool:
    """Whether the model under `root` is only lit shapes that never move: no flame, animation, hinge or second body."""
    blocks = list(root.tree())
    havok = [type(b).__name__ for b in blocks if type(b).__name__.startswith('bhk')]
    if {type(b).__name__ for b in blocks} - STILL - set(havok) or any('Constraint' in name for name in havok):
        return False
    return sum(name.startswith('bhkRigidBody') for name in havok) <= 1


def glow_of(root) -> tuple:
    """(red, green, blue, strength) every shape under `root` glows with, None when none glows; raises ValueError when they
    differ or glow by a texture."""
    shaders = [b for b in root.tree() if isinstance(b, NifFormat.BSLightingShaderProperty)]
    glows = {(b.emissive_color.r, b.emissive_color.g, b.emissive_color.b, b.emissive_multiple)
             if b.shader_flags_1.slsf_1_own_emit and b.emissive_multiple else None for b in shaders}
    if len(glows) > 1 or (glows != {None} and any(b.shader_flags_2.slsf_2_glow_map for b in shaders)):
        raise ValueError(MOVES)
    return glows.pop() if glows else None


def two_sided(root) -> bool:
    """Whether any shape under `root` shows its back, as cloth does."""
    return any(b.shader_flags_2.slsf_2_double_sided for b in root.tree() if isinstance(b, NifFormat.BSLightingShaderProperty))


def placed(data, parts: list, meshes: list) -> tuple:
    """The frame of `data` that the `meshes` of `parts` were saved in: that of the node where they lie nearest its shapes.

    Raises ValueError when their box is another size there; a plant's picked look is not measured.
    """
    shapes = shapes_of(data)
    if not shapes:
        raise ValueError('it has no drawn shape')
    ours = np.vstack([points_of(s) for s in shapes])
    own = [(world(parts, part), rows[np.unique(np.vstack([tris for *_, tris in sections]))])
           for part, sections in zip(parts, meshes) if part.role != PICKED for rows in [sections[0][1]]]
    choices = [(frame, np.vstack([moved(rows, onto(frame, pose))[:, :3] for pose, rows in own]))
               for frame in frames_of(data.roots[0])]
    frame, theirs = min(choices, key=lambda choice: strayed(ours, choice[1])) if len(choices) > 1 else choices[0]
    gap = max(np.abs(ours.min(0) - theirs.min(0)).max(), np.abs(ours.max(0) - theirs.max(0)).max())
    if gap > max(FIT_UNITS, FIT_SHARE * np.linalg.norm(np.ptp(ours, axis=0))):
        raise ValueError('another size')
    return frame


def strayed(ours: np.ndarray, theirs: np.ndarray) -> float:
    """How far points of `ours` lie from the nearest of `theirs`, on average."""
    few, many = (points[::max(1, len(points) // count)] for points, count in ((ours, SAMPLE), (theirs, 10 * SAMPLE)))
    return round(float(np.linalg.norm(few[:, None] - many[None], axis=2).min(1).mean()), 3)


# ----------------------------------------------------------------------------
#  Materials and textures
# ----------------------------------------------------------------------------

def looks_of(remaster: Remaster, parts: list) -> tuple:
    """({material: Look or tuple of Coats}, {material: why it cannot be read}) of every material that `parts` and their meshes name."""
    names = {n for mesh in {p.mesh for p in parts} for n in remaster.references(mesh) if '/M' in n and '/SM_' not in n}
    names |= {n for part in parts for n in part.materials if n}
    materials = Materials(remaster)
    materials.unpack(names)
    looks, bad = {}, {}
    for name in sorted(n.lower() for n in names):
        try:
            looks[name] = materials.coats(name) or materials.look(name)
            if isinstance(looks[name], tuple) and any(t.lower() not in remaster.packages for t in textures_of(looks[name])):
                raise ValueError(PLAIN)
        except (ValueError, KeyError) as error:
            looks.pop(name, None)
            bad[name] = str(error) if isinstance(error, ValueError) else PLAIN
    remaster.unpack({texture for look in looks.values()
                     for texture in (textures_of(look) if isinstance(look, tuple) else (look.color, look.normal))})
    for name in [n for n, look in looks.items() if isinstance(look, tuple)]:
        if not all(readable(remaster.path(texture)) for texture in textures_of(looks[name])):
            del looks[name]
            bad[name] = PLAIN
    for name, look in looks.items():
        if isinstance(look, Look) and look.kind == 'NNRM' and texture_pixels(remaster.path(look.normal), 64)[..., 3].mean() > 25:
            looks[name] = replace(look, metal=True)
    return looks, bad


def readable(file: Path) -> bool:
    """Whether the texture package `file` is saved in a way that can be read."""
    try:
        return VirtualTexture(file).mips > 0 if is_virtual(file) else texture_pixels(file, 16).size > 0
    except ValueError:
        return False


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
    """Write one material's textures, no side over `side`."""
    key, look, color_file, normal_file, folder, side = job
    color, normal = (texture_pixels(file, side).astype(np.float32) for file in (color_file, normal_file))
    if look.recolored:
        color[..., :3] = look.recolor(color[..., :3])
    if not look.leaf:
        color[..., 3] = 255
    x, y = (normal[..., i] / 127.5 - 1 for i in range(2))
    bumps = np.dstack([normal[..., 0], normal[..., 1], (np.sqrt(np.clip(1 - x * x - y * y, 0, 1)) + 1) * 127.5])
    save(folder / key, color, bumps, normal[..., 2] / 255, normal[..., 3] / 255 if look.metal else None, side)


def write_page(job: tuple) -> None:
    """Paint and write the textures of one mesh section drawn with Coats."""
    key, mesh, materials, number, coats, files, folder = job
    _, rows, triangles = static_mesh(mesh, materials)[number]
    size, places = page_layout(rows, triangles)
    color, bumps, rough, metal = painted(coats, page_of(rows, triangles, size, places), files)
    save(folder / key, np.dstack([color, np.full(rough.shape, 255)]), bumps, rough, metal if shows_metal(coats) else None, max(size))


def save(stem: Path, color: np.ndarray, bumps: np.ndarray, rough: np.ndarray, metal, side: int) -> None:
    """Write a color, normal and, with `metal`, reflection mask texture beginning with `stem`, no side over `side`."""
    shine = np.minimum((1 - rough) ** 1.5 * 255, 249)
    files = {'': color, '_n': np.dstack([bumps, shine])}
    if metal is not None:
        mask = metal * 255 * np.clip(1.15 - rough, 0, 1)
        files['_m'] = np.dstack([mask] * 3 + [np.full_like(mask, 255)])
    for suffix, pixels in files.items():
        image = Image.fromarray(pixels.astype(np.uint8), 'RGBA')
        image.thumbnail((side, side), Image.LANCZOS)
        stem.with_name(f'{stem.name}{suffix}.dds').write_bytes(encode_dds(image))


# ----------------------------------------------------------------------------
#  Models
# ----------------------------------------------------------------------------

def shows_metal(coats: tuple) -> bool:
    """Whether any of `coats` is metal."""
    return any(max(coat.metal) > 0 for coat in coats)


def page_key(mesh: str, number: int, materials: list) -> str:
    """The file stem of the textures painted for one section of `mesh`, with other materials than its own or without."""
    other = '_' + Path(materials[number]).name.lower().removeprefix('mic_') if number < len(materials) and materials[number] else ''
    return f"{Path(mesh).name.lower().removeprefix('sm_')}_{number}{other}"


def shape_of(name: str, key: str, look, rows: np.ndarray, triangles: np.ndarray, textures: Path, backs: bool):
    """The render shape of one mesh section with the textures `key`, drawn from behind too with `backs`."""
    leaf, metal = (False, shows_metal(look)) if isinstance(look, tuple) else (look.leaf, look.metal)
    a, b, c = (rows[triangles[:, i], :3] for i in range(3))
    triangles = triangles[np.linalg.norm(np.cross(b - a, c - a), axis=1) > 2e-5]
    used, index = np.unique(triangles, return_inverse=True)
    payload = {'verts': rows[used, :8].tolist(), 'tris': index.reshape(-1, 3).tolist()}
    shader = lighting(textures, key, leaf or backs, 60.0, 1.0,
                      cubemap=METAL_CUBEMAP if metal else None)
    shape = build_shape(name, payload, shader)
    if leaf:
        cut_out(shape)
    return shape


def lit_by(shape, glow: tuple):
    """`shape`, glowing evenly as `glow_of` says."""
    if glow:
        shader = shape.bs_properties[0]
        shader.shader_flags_1.slsf_1_own_emit, shader.emissive_multiple = 1, glow[3]
        shader.emissive_color.r, shader.emissive_color.g, shader.emissive_color.b = glow[:3]
    return shape


def redraw(job: tuple) -> dict:
    """Build one model; what became of it as {model, covers, pages and built, or kept: why it keeps its original}."""
    model, raw, parts, files, looks, bad, folder, textures = job
    row = {'model': model}
    try:
        data = read_nif(raw)
        root = data.roots[0]
        if not still(root):
            raise ValueError(MOVES)
        glow, backs = glow_of(root), two_sided(root)
        meshes = [static_mesh(files[part.mesh], part.materials) for part in parts]
        frame = placed(data, parts, meshes)
        sections = [section for mesh in meshes for section in mesh]
        unread = [bad.get(name.lower(), PLAIN) for name, *_ in sections if name.lower() not in looks]
        if unread:
            raise ValueError(unread[0])
        shapes, pages = [], {}
        for part, mesh in zip(parts, meshes):
            drawn, own_pages = part_shapes(Path(model).stem, part, mesh, looks, textures, backs)
            pages |= own_pages
            rest = resting(root, parts, part, frame)
            shapes.append([lit_by(shape_of(*shape[:3], moved(shape[3], rest), *shape[4:]), glow) for shape in drawn])
        redrawn = rebuilt(data, collision_blocks(raw), parts, shapes, frame)
        target = folder / model
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(redrawn)
        row.update(built=True, pages=pages, covers={
            name.lower(): covered(rows, tris) for name, rows, tris in sections if isinstance(looks[name.lower()], Look)})
    except ValueError as error:
        row['kept'] = str(error)
    return row


def part_shapes(stem: str, part, mesh: list, looks: dict, textures: Path, backs: bool) -> tuple:
    """([what `shape_of` is given for each section of `part`'s `mesh`], {texture file stem: what `write_page` paints it
    from})."""
    out, pages = [], {}
    for number, (name, rows, triangles) in enumerate(mesh):
        look = looks[name.lower()]
        if isinstance(look, tuple):
            key = page_key(part.mesh, number, part.materials)
            pages[key] = (part.mesh, part.materials, number, name.lower())
            size, places = page_layout(rows, triangles)
            rows = np.hstack([rows[:, :6], places / size[::-1]])
        else:
            key = texture_key(look)
        out.append((f'{stem}{part.name}{part.role}:{number}', key, look, rows, triangles, textures, backs))
    return out, pages


def build(remaster: Remaster, source: Path, folder: Path, models: dict) -> list:
    """Redraw `models` ({model: Users}) of the converted meshes `source` into the mod `folder`; the report rows."""
    found = Plans(remaster).of(models)
    drawn = [part for parts in found.values() for part in parts]
    remaster.unpack({part.mesh for part in drawn})
    looks, bad = looks_of(remaster, drawn)
    textures = Path('textures') / source.name / 'remaster'
    jobs = [(m, output_files.read_bytes(source / m), parts, {p.mesh: remaster.path(p.mesh) for p in parts}, looks, bad,
             folder / 'meshes' / source.name, textures) for m, parts in found.items()]
    (folder / textures).mkdir(parents=True)
    with ProcessPoolExecutor(max(1, cpu_count() - 1)) as pool:
        rows = list(pool.map(redraw, jobs))
        plain = pool.map(write_textures, (
            (key, look, remaster.path(look.color), remaster.path(look.normal), folder / textures, side)
            for key, (look, side) in texture_sides(rows, looks).items()))
        pages = {key: page for row in rows for key, page in row.get('pages', {}).items()}
        list(pool.map(write_page, (
            (key, remaster.path(mesh), materials, number, looks[name],
             {t.lower(): remaster.path(t) for t in textures_of(looks[name])}, folder / textures)
            for key, (mesh, materials, number, name) in pages.items())))
        list(plain)
    return rows + [{'model': m, 'kept': 'its items are not drawn with one set of remade meshes'} for m in models if m not in found]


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
    models = {m: users for m, users in item_models(root / install.DATA / 'Oblivion.esm').items()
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
