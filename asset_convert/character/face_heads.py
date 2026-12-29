"""The heads a face is carried between: the source game's, read as it shipped, and Skyrim's.

See: docs/commentary/asset_convert_facegen.md#shipped-faces
"""

import io
from functools import lru_cache
from pathlib import Path

import numpy as np

from asset_convert.character.facegen_shape import HeadTransfer, Tri, expressive, nearest_on, read_egm
from asset_convert.game_paths import find_nocase
from asset_convert.nif.nifcore import NifFormat
from asset_convert.sources import output_files, source_files
from asset_convert.sources.skyrim_assets import get_asset_bytes
from core.plugin_masters import master_dirs
from output_layout import assets_for

#: Heads a Fallout variant (old, ghoul) shares its triangles with, by gender.
_PLAIN_HEADS = ('headhuman', 'headfemale')

#: In the name of a child's head, which has the adult's triangles but its own size.
_CHILD = 'child'


def converted_file(kind: str, rel: str, out_dir: str):
    """Bytes of a file under `kind` (meshes, textures) in the output folders `out_dir`, else Skyrim's; None if missing."""
    path = Path(rel.lower().replace('\\', '/')).as_posix()
    path = path if path.startswith(kind + '/') else f'{kind}/{path}'
    for root in filter(None, out_dir.split('|')):
        if output_files.exists(Path(root) / path):
            return output_files.read_bytes(Path(root) / path)
    return get_asset_bytes(path)


@lru_cache(maxsize=32)
def converted_mesh(rel: str, out_dir: str):
    """`converted_file` of a mesh, kept for the next NPC."""
    return converted_file('meshes', rel, out_dir)


def shipped_file(folder: str, kind: str, rel: str):
    """Bytes of a face file as the game shipped it, in the export `folder` or its masters; None if absent."""
    for root in (folder, *map(str, master_dirs(folder))):
        path = find_nocase(str(assets_for(root)), kind, rel, kind=source_files.exists)
        if path:
            return source_files.shipped(path) or source_files.read_bytes(path)
    return None


@lru_cache(maxsize=None)
def gendered(folder: str, kind: str, stem: str, female: int, ext: str) -> str:
    """`stem`, or its `_M`/`_F` variant when the game itself ships one, as Nehrim does.

    See: docs/commentary/asset_convert_facegen.md#gendered-heads
    """
    own = stem + ('_m', '_f')[female]
    held = any(source_files.archived(Path(str(assets_for(root))) / kind / (own + ext)) for root in (folder, *map(str, master_dirs(folder))))
    return own if held else stem


@lru_cache(maxsize=None)
def ships(folder: str, kind: str, rel: str) -> bool:
    """Whether `shipped_file` finds anything."""
    return shipped_file(folder, kind, rel) is not None


@lru_cache(maxsize=16)
def source_file(folder: str, stem: str, ext: str):
    """Bytes of a source head's companion file, searched in its race's export and that export's masters."""
    return shipped_file(folder, 'meshes', stem + ext)


@lru_cache(maxsize=4)
def target_head(rel: str, out_dir: str) -> Tri:
    """A Skyrim head's expression file."""
    return Tri(converted_mesh(rel, out_dir))


def drawn(folder: str, stem: str):
    """The `.tri` of a source head standing as its mesh does, which is what the engine bends; None without a .tri.

    See: docs/commentary/asset_convert_facegen.md#shipped-faces
    """
    tri, mesh = source_file(folder, stem, '.tri'), source_file(folder, stem, '.nif')
    if not tri:
        return None
    head, data = Tri(tri), NifFormat.Data()
    if mesh:
        data.read(io.BytesIO(mesh))
    for shape in data.roots[0].tree() if mesh else ():
        if isinstance(shape, NifFormat.NiTriBasedGeom) and shape.data and shape.data.num_vertices == len(head.verts):
            apart = np.array([(p.x, p.y, p.z) for p in shape.data.vertices]) - head.verts
            head.verts = head.verts + apart - np.median(apart, axis=0)
    return head


#: Shapes of a Fallout hair mesh with FaceGen files of their own, and the .tri morph that lengthens a hair.
_HAIR_SHAPES, _LENGTHEN = ('hat', 'nohat'), 'hairmorph'


def _skin_modes(folder: str, stem: str, verts: np.ndarray) -> np.ndarray:
    """The FaceGen modes of points that follow the skin of the source head `stem` under them; none without a head."""
    head, egm = (drawn(folder, stem), source_file(folder, stem, '.egm')) if stem else (None, None)
    if head is None or not egm:
        return np.zeros((0, 0, 3))
    ids, weights = nearest_on(verts, head.verts, head.faces)
    return np.einsum('vk,mvkc->mvc', weights, read_egm(egm)[:, ids])


def textured(folder: str, model: str) -> list:
    """The shapes with UVs of a source mesh; none when the game does not ship it."""
    mesh, data = source_file(folder, model.rsplit('.', 1)[0], '.nif'), NifFormat.Data()
    if not mesh:
        return []
    data.read(io.BytesIO(mesh))
    return [s for s in data.roots[0].tree() if isinstance(s, NifFormat.NiTriBasedGeom) and s.data and s.data.uv_sets]


def _uvs(shape) -> np.ndarray:
    """(V,2) image coordinates of a shape."""
    return np.array([(t.u, t.v) for t in shape.data.uv_sets[0]])


@lru_cache(maxsize=None)
def uv_box(folder: str, model: str):
    """(low corner, size) of the part of its texture a source mesh shows; None without the mesh."""
    shapes = textured(folder, model)
    if not shapes:
        return None
    low, high = _uvs(shapes[0]).min(axis=0), _uvs(shapes[0]).max(axis=0)
    return tuple(low), tuple(high - low)


@lru_cache(maxsize=16)
def _worn(folder: str, model: str, head: str = '') -> list:
    """[(UVs, vertices, FaceGen modes, lengthening offsets)] of each shape of a source hair, beard or brow.

    One that ships no FaceGen modes takes those of the skin of the head `head` (a path without extension) under it.
    """
    stem, out = model.rsplit('.', 1)[0], []
    for shape in textured(folder, model):
        name = shape.name.decode('latin-1').split(':')[0].lower()
        own = stem + (name if name in _HAIR_SHAPES else '')
        egm = source_file(folder, own, '.egm') or source_file(folder, stem, '.egm')
        tri = source_file(folder, own, '.tri') or source_file(folder, stem, '.tri')
        verts = np.array([(p.x, p.y, p.z) for p in shape.data.vertices])
        modes = read_egm(egm) if egm else _skin_modes(folder, head, verts)
        if modes.shape[1] < len(verts):
            continue
        longer = Tri(tri).moved.get(_LENGTHEN) if tri else None
        longer = longer if longer is not None and len(longer) == len(verts) else np.zeros_like(verts)
        out.append((_uvs(shape), verts, modes[:, :len(verts)], longer))
    return out


def worn_shapes(folder: str, model: str, coefficients: np.ndarray, length: float, head: tuple) -> list:
    """[(UVs, vertices)] of a part worn on `head` (mesh, female), bent by a face, a hair at its `length`.

    See: docs/commentary/asset_convert_facegen.md#worn-parts
    """
    skin = gendered(folder, 'meshes', head[0].rsplit('.', 1)[0], head[1], '.nif')
    return [(uvs, verts + np.tensordot(coefficients, modes, 1) + longer * length)
            for uvs, verts, modes, longer in _worn(folder, model, skin)]


@lru_cache(maxsize=None)
def has_face(folder: str, head: str, female: int) -> bool:
    """Whether a source head has FaceGen files and expressions, so that a face can be mapped from it."""
    stem = gendered(folder, 'meshes', head.rsplit('.', 1)[0], female, '.nif')
    tri = source_file(folder, stem, '.tri')
    return bool(tri and source_file(folder, stem, '.egm') and expressive(Tri(tri)))


@lru_cache(maxsize=2)
def head_transfer(folder: str, head: str, female: int, target: str, out_dir: str, ears: str = ''):
    """The mapping from a source head, its `ears` mesh beside it, onto a Skyrim head; None without a face (has_face)."""
    if not has_face(folder, head, female):
        return None
    stem = gendered(folder, 'meshes', head.rsplit('.', 1)[0], female, '.nif')
    source, egm = drawn(folder, stem), source_file(folder, stem, '.egm')
    base = None if _CHILD in stem.lower() else drawn(folder, stem.rsplit('/', 1)[0] + '/' + _PLAIN_HEADS[female])
    if base is not None and not np.array_equal(base.faces, source.faces):
        base = None
    beside = next(((verts, modes) for _uvs, verts, modes, _longer in _worn(folder, ears)), None) if ears else None
    return HeadTransfer(source, read_egm(egm), target_head(target, out_dir), base, beside)
