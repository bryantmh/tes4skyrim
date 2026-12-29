"""A Fallout race's own skin (the Ghoul's) repainted onto Skyrim's head, body and hands.

Fallout's textures follow Fallout's UV layout, so each texel of Skyrim's
layout is filled from the nearest point of the source mesh once that mesh
stands where Skyrim's does. The bumps of the source normal map are added to
Skyrim's model-space one.

See: docs/commentary/asset_convert_facegen.md#own-skin
"""

import io
import os
from collections import namedtuple
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path, PureWindowsPath

import numpy as np
from PIL import Image

from asset_convert.character import face_bake, face_heads, face_stage
from asset_convert.character.body_wrap_build_falloutnv import read_body
from asset_convert.character.face_skin import sampled, tangents, texels, unit
from asset_convert.character.facegen_shape import nearest_on
from asset_convert.character.hair_plan import iter_records
from asset_convert.character.skin_retarget import SKYRIM, retarget_skin
from asset_convert.character.wrap_mesh import geom_triangles, geom_world, iter_skinned_geoms
from asset_convert.game_paths import current_namespace, find_nocase
from asset_convert.nif.nifcore import NifFormat
from asset_convert.nif.sse_nif import read_nif
from asset_convert.sources import output_files, source_files
from asset_convert.sources.skyrim_assets import get_asset_bytes
from asset_convert.texture.dds_rgb import open_image
from asset_convert.texture.image_transcode import encode_dds
from output_layout import assets_for

#: Skyrim textures a race's own skin is repainted into; feet share the body's.
MADE_PARTS = ('head', 'body', 'hands')

#: Head meshes that are only a shape of the plain human.
_HUMAN_HEADS = {'headhuman', 'headfemale', 'headold', 'headoldfemale'}

_CHILD_FLAG = 4

#: Side of a repainted texture's longer edge, and the points matched at once.
_SIZE, _CHUNK = 1024, 40000

#: Fallout's body texture over the torso at the hips, ribs and neck: U per x, front V; half the chart's width.
_TORSO_Z, _TORSO_U, _TORSO_V, _TORSO_SIDE = (65.0, 84.0, 108.0), (-0.0136, -0.0118, -0.0100), (0.80, 0.614, 0.505), 0.14

#: Twice the V of the neck hole, which the back mirrors about.
_TORSO_FOLD = 0.94

_VANILLA = 'actors/character/'

#: A textured mesh: vertices, triangles, UVs.
Skin = namedtuple('Skin', 'verts faces uvs')


# ---------------------------------------------------------------------------
# Which races, and what the files are called
# ---------------------------------------------------------------------------

def own_skin_folder(rec: dict, female: bool) -> str:
    """The texture folder of a grown race with a head mesh and body textures of its own, else ''."""
    sex = 'Female' if female else 'Male'
    model, face, body = (PureWindowsPath(face_stage.slashed(rec.get(sex + k) or ''))
                         for k in ('Part[0].Model', 'Part[0].Texture', 'Body[0].Texture'))
    child = int(rec.get('DATA.Flags') or 0) & _CHILD_FLAG
    if child or not model.stem or model.stem.lower() in _HUMAN_HEADS or face.parent != body.parent:
        return ''
    return str(face.parent)


def made_texture(folder: str, part: str, female: bool, suffix: str = '') -> str:
    """The repainted texture's path under the source game's texture tree."""
    return str(PureWindowsPath(folder) / f"skyrim_{part}{'_f' if female else ''}{suffix}.dds")


# ---------------------------------------------------------------------------
# The two meshes, standing in one place
# ---------------------------------------------------------------------------

def _joined(skins: list) -> Skin:
    """Several skins as one."""
    starts = np.cumsum([0] + [len(s.verts) for s in skins])
    return Skin(np.vstack([s.verts for s in skins]), np.vstack([s.faces + at for s, at in zip(skins, starts)]),
                np.vstack([s.uvs for s in skins]))


def _uvs(shape) -> np.ndarray:
    """(V,2) texture coordinates of a shape."""
    return np.array([(t.u, t.v) for t in shape.data.uv_sets[0]], dtype=np.float64)


def _skyrim_skin(names: list) -> Skin:
    """Skyrim's own body part meshes; a head stays in head space, where its `.tri` is."""
    skins = []
    for name in names:
        data = read_nif(get_asset_bytes(f'meshes/{_VANILLA}character assets/{name}.nif'))
        for block, root in iter_skinned_geoms(data):
            verts = face_bake.positions(block) if name.endswith('head') else geom_world(block, root)[0]
            skins.append(Skin(verts, np.asarray(geom_triangles(block)), _uvs(block)))
    return _joined(skins)


def _shows_skin(shape) -> bool:
    """Whether a shape's diffuse is a character's skin, not the underwear of Fallout's bare body."""
    sets = [q.texture_set for q in [*shape.properties, *shape.bs_properties] if getattr(q, 'texture_set', None)]
    return any(b'characters' in textures.textures[0].lower() for textures in sets)


def _torso_uvs(corners: np.ndarray) -> np.ndarray:
    """(T,3,2) places in Fallout's body texture of (T,3,3) torso triangles, the back its own side of the chart.

    See: docs/commentary/asset_convert_facegen.md#own-skin
    """
    out = np.empty(corners.shape[:2] + (2,))
    out[..., 0] = 0.5 + (np.interp(corners[..., 2], _TORSO_Z, _TORSO_U) * corners[..., 0]).clip(-_TORSO_SIDE, _TORSO_SIDE)
    front = np.interp(corners[..., 2], _TORSO_Z, _TORSO_V)
    behind = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])[:, 1:2] < 0
    out[..., 1] = np.where(behind, _TORSO_FOLD - front, front)
    return out


def _source_body(root: str, models: list, female: bool) -> Skin:
    """Fallout body part meshes posed and fitted onto Skyrim's body, the clothed torso read as bare."""
    skins = []
    for model in models:
        data = read_body(find_nocase(root, 'meshes', face_stage.slashed(model), kind=source_files.exists))
        plain = [(b, r, np.asarray(geom_triangles(b)), geom_world(b, r)[0]) for b, r in iter_skinned_geoms(data)]
        retarget_skin(data, SKYRIM, female)
        for block, skeleton, faces, stood in plain:
            verts, uvs = geom_world(block, skeleton)[0], _uvs(block)
            if not _shows_skin(block):
                uvs = _torso_uvs(stood[faces]).reshape(-1, 2)
                verts, faces = verts[faces].reshape(-1, 3), np.arange(faces.size).reshape(-1, 3)
            skins.append(Skin(verts, faces, uvs))
    return _joined(skins)


def _source_head(root: str, model: str, female: bool) -> Skin:
    """Fallout's head lined up with Skyrim's; its variants share the plain head's layout."""
    target = f"{_VANILLA}character assets/{'female' if female else 'male'}head.tri"
    transfer = face_heads.head_transfer(root, model, int(female), target, '')
    data = read_nif(source_files.read_bytes(find_nocase(root, 'meshes', model, kind=source_files.exists)))
    shape = next(b for b in data.roots[0].tree() if isinstance(b, NifFormat.NiTriBasedGeom)
                 and b.data.num_vertices == len(transfer.plain))
    return Skin(transfer.plain, transfer.source.faces, _uvs(shape))


# ---------------------------------------------------------------------------
# Repainting
# ---------------------------------------------------------------------------

def _image(data: bytes) -> np.ndarray:
    """An (H,W,3) float image."""
    return np.asarray(open_image(io.BytesIO(data)).convert('RGB'), dtype=np.float64)


def _repaint(skin: Skin, source: Skin, color: np.ndarray, bumps: np.ndarray, normals: np.ndarray) -> tuple:
    """(diffuse, model-space normal) images of `skin`'s layout from `source`'s textures; `normals` is Skyrim's own map."""
    height, width = normals.shape[:2]
    diffuse, shape = np.zeros_like(normals), normals / 127.5 - 1.0
    along_u, along_v = tangents(source.verts, source.faces, source.uvs)
    cells, owner, shares = texels(skin.uvs, skin.faces, width, height)
    points = np.einsum('nk,nkc->nc', shares, skin.verts[skin.faces[owner]])
    for at in range(0, len(cells), _CHUNK):
        ids, weights = nearest_on(points[at:at + _CHUNK], source.verts, source.faces, 12)
        read = partial(np.einsum, 'vk,vkc->vc', weights)
        uvs, (column, row) = read(source.uvs[ids]), cells[at:at + _CHUNK].T
        diffuse[row, column] = sampled(color, uvs)
        tilt = sampled(bumps, uvs) / 127.5 - 1.0
        shape[row, column] += (tilt[:, :1] * read(along_u[ids]) + tilt[:, 1:2] * read(along_v[ids]))[:, [0, 2, 1]]
    blank = ~diffuse.any(axis=2)
    diffuse[blank] = diffuse[~blank].mean(axis=0)
    return diffuse, (unit(shape) + 1.0) * 127.5


def _part_meshes(rec: dict, root: str, part: str, female: bool) -> tuple:
    """(source texture path, source skin, Skyrim mesh names) of one part of a race's skin."""
    sex = 'Female' if female else 'Male'
    if part == 'head':
        model = face_stage.slashed(rec[sex + 'Part[0].Model'])
        return rec[sex + 'Part[0].Texture'], _source_head(root, model, female), [sex.lower() + 'head']
    slots, names = ((0,), ('body', 'feet')) if part == 'body' else ((1, 2), ('hands',))
    source = _source_body(root, [rec[f'{sex}Body[{i}].Model'] for i in slots], female)
    return rec[f'{sex}Body[{slots[0]}].Texture'], source, [f'{sex.lower()}{name}_1' for name in names]


def _repaint_part(job: tuple) -> str:
    """Repaint and write one part of one gender's skin; what it was."""
    rec_dir, rec, part, female, out_dir = job
    root, folder = str(assets_for(rec_dir)), own_skin_folder(rec, female)
    texture, source, meshes = _part_meshes(rec, root, part, female)
    stem = os.path.splitext(face_stage.slashed(texture))[0]
    color, bumps = (_image(source_files.read_bytes(find_nocase(root, 'textures', stem + end + '.dds', kind=source_files.exists)))
                    for end in ('', '_n'))
    plain = f"textures/{_VANILLA}{'female' if female else 'male'}/{meshes[0]}_msn.dds"
    plain = open_image(io.BytesIO(get_asset_bytes(plain))).convert('RGB')
    plain.thumbnail((_SIZE, _SIZE))
    images = _repaint(_skyrim_skin(meshes), source, color, bumps, np.asarray(plain, dtype=np.float64))
    for image, suffix in zip(images, ('', '_msn')):
        data = encode_dds(Image.fromarray(image.clip(0, 255).round().astype(np.uint8)).convert('RGBA'))
        rel = face_stage.slashed(made_texture(folder, part, female, suffix)).lower()
        output_files.write_output(Path(out_dir) / 'textures' / current_namespace() / rel, data)
    return f'{folder} {part}'


def run(rec_dir, out_dir) -> int:
    """Repaint the skins of this plugin's own races that have one; how many parts were written."""
    jobs = [(str(rec_dir), rec, part, female, str(out_dir))
            for rec in iter_records(os.path.join(str(rec_dir), 'RACE.txt')) for female in (False, True)
            if own_skin_folder(rec, female) for part in MADE_PARTS]
    if not jobs:
        return 0
    with ProcessPoolExecutor(len(jobs)) as pool:
        done = list(pool.map(_repaint_part, jobs))
    print(f"  Race skins repainted for Skyrim: {', '.join(done)}")
    return len(done)
