"""The textures of a baked face: each source head's skin in Skyrim's layout, and each NPC's FaceTint.

See: docs/commentary/asset_convert_facegen.md#face-skin
"""

import hashlib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

from asset_convert.character import face_heads, face_light, face_paint_kept, face_skin
from asset_convert.game_paths import current_namespace
from asset_convert.sources import output_files
from asset_convert.texture.image_transcode import encode_dds

#: Sides of a shared texture and of an NPC's FaceTint, in texels.
_SHARED, _TINT = 1024, 256

#: Texture slots of a Skyrim head: diffuse, normal, detail, specular.
DIFFUSE, NORMAL, DETAIL, SPECULAR = 0, 1, 3, 7

#: Name ending of a normal map in the head's own space; any other follows the surface.
_MODEL_SPACE = '_msn.dds'

#: Skyrim's detail map without lines, as an NPC's texture set names it.
_BLANK = 'actors/character/male/blankdetailmap.dds'

#: Where the shared textures go, under the source game's texture folder.
_FOLDER = 'characters/faces'

#: Center and radius of the iris in what an Oblivion or Fallout eyeball shows of its texture; Skyrim's in the whole.
_IRIS = {False: (0.5046, 0.477, 0.2194), True: (0.491, 0.330, 0.217)}
_SKYRIM_IRIS = (0.5, 0.75, 0.155)

#: Brightness of an iris in Skyrim: Oblivion's default averages 95 where Skyrim's lightest has 57; Fallout's fit.
_IRIS_LIGHT = {False: 0.6, True: 1.0}

#: How much of the iris radius fades into the eye around it.
_RIM = 0.12


def shared_folder() -> str:
    """The folder of the textures faces share, under `textures`."""
    return f'{current_namespace()}/{_FOLDER}'


@dataclass(frozen=True)
class Skin:
    """One source head's skin on one Skyrim head.

    `head` is `head_transfer`'s arguments, `texture` the source's, `age` the face's in decades (-1: none), `diffuse`,
    `normal` and `specular` Skyrim's, `tone` and `body` the usual FGTS and body tint of its wearers.
    """

    head: tuple
    texture: str
    age: int
    diffuse: str
    normal: str
    specular: str
    tone: tuple = ()
    body: tuple = ()

    @property
    def stem(self) -> str:
        """The shared textures' path without extension: readable, and one for each different skin."""
        key = '|'.join((*map(str, self.head[1:4]), self.texture, str(self.age), self.diffuse, self.normal, *self.head[5:], *map(str, self.tone + self.body))).lower()
        name = f'{Path(self.head[1]).stem}_{hashlib.sha1(key.encode()).hexdigest()[:10]}'.lower()
        return f'{shared_folder()}/{name}'

    def textures(self) -> dict:
        """{texture slot: path} the baked head shows."""
        return {DIFFUSE: self.stem + '.dds', NORMAL: self.stem + '_n.dds', DETAIL: _BLANK, SPECULAR: ''}


@lru_cache(maxsize=None)
def hair_textures(texture: str, out_dir: str) -> dict:
    """{texture slot: path} of a hair record's own converted `texture`; hairs that share a mesh differ in it alone."""
    stem = f"{current_namespace()}/{texture.lower().rsplit('.', 1)[0]}"
    found = {DIFFUSE: stem + '.dds', NORMAL: stem + '_n.dds'} if texture else {}
    return {slot: path for slot, path in found.items() if face_heads.converted_file('textures', path, out_dir)}


@lru_cache(maxsize=1)
def _layout(head: tuple, size: int):
    """The head's texels matched to its source texture."""
    return face_skin.lay_out(face_heads.head_transfer(*head), size)


def source_maps(skin: Skin) -> tuple:
    """(color, age map or None) images and the normal map file of a skin as the source game shipped them."""
    find = lambda stem: face_heads.shipped_file(skin.head[0], 'textures', stem + '.dds')
    own = face_heads.gendered(skin.head[0], 'textures', skin.texture.rsplit('.', 1)[0], skin.head[2], '.dds')
    detail, bumps = face_skin.age_maps(find, skin.texture, skin.head[2], skin.age * 10)
    color, bumps = face_skin.image(find(own)), bumps or find(own + '_n')
    return color, detail and face_skin.image(detail), bumps


def _skyrim_image(skin: Skin, path: str) -> np.ndarray:
    """One of the Skyrim head's own textures."""
    return face_skin.image(face_heads.converted_file('textures', path, skin.head[4]))


def skin_planes(skin: Skin) -> list:
    """The FaceGen color shifts of a skin's head."""
    stem = face_heads.gendered(skin.head[0], 'meshes', skin.head[1].rsplit('.', 1)[0], skin.head[2], '.egt')
    return face_skin.color_planes(face_heads.shipped_file(skin.head[0], 'meshes', stem + '.egt'))


def _encoded(pixels: np.ndarray) -> bytes:
    """A DDS of an (H,W,C) image 0..1."""
    return encode_dds(Image.fromarray((pixels.clip(0, 1) * 255).round().astype(np.uint8)).convert('RGBA'), coverage=False)


@lru_cache(maxsize=1)
def _skyrim_surface(head: tuple, normal: str, out_dir: str) -> tuple:
    """(tilt, pores, folds, how plain the skin is) of a Skyrim head's own normal map, texel by texel."""
    layout = _layout(head, _SHARED)
    pixels = face_skin.image(face_heads.converted_file('textures', normal, out_dir))
    own = face_skin.surface_tilt(layout, pixels, normal.lower().endswith(_MODEL_SPACE))
    fine, smooth = face_skin.pores(layout, own)
    return own, fine, face_skin.folds(layout, own, fine, smooth), smooth


def make_shared(job: tuple) -> list:
    """Write the textures of `job`'s skins, all of one head, under a mod folder; their paths."""
    skins, dest = job
    return [_make_skin(skin, dest) for skin in skins]


def _make_skin(skin: Skin, dest: str) -> str:
    """Write the textures every face with a skin shares; the skin's path."""
    color, detail, bumps = source_maps(skin)
    layout = _layout(skin.head, _SHARED)
    bumps = face_skin.image(bumps) if bumps else np.full((8, 8, 3), (0.5, 0.5, 1.0))
    shine = _skyrim_image(skin, skin.specular)[..., :1] if skin.specular else np.zeros((8, 8, 1))
    own, fine, folds, smooth = _skyrim_surface(skin.head, skin.normal, skin.head[4])
    paint, (_soft, relief, steepest) = face_paint_kept.kept_paint(layout, layout.repaint(color)), face_paint_kept.aged(skin.age)
    much, fine = relief + (1 - relief) * paint, fine + folds * (1 - paint)
    made, skyrim = {'_n': face_skin.bump_map(layout, bumps, shine, own, fine, much, steepest)}, _skyrim_image(skin, skin.diffuse)
    plain = face_skin.drawn_face(color, skin_planes(skin), np.array(skin.tone), detail)
    shown = face_skin.shared_diffuse(layout, plain, skyrim, np.array(skin.body) / 255.0)
    made[''] = face_skin.mixed(layout, face_skin.pored(layout, shown, skyrim, smooth), skyrim, paint)
    for suffix, pixels in made.items():
        output_files.write_output(Path(dest) / 'textures' / f'{skin.stem}{suffix}.dds', _encoded(pixels))
    return skin.stem


@dataclass(frozen=True)
class Eyes:
    """The iris of the source eye `texture` (in an export `folder`; `fallout` by layout) worn on the mesh `ball`, set in Skyrim's `eye` texture."""

    folder: str
    texture: str
    fallout: bool
    ball: str
    eye: str

    @property
    def stem(self) -> str:
        """The made texture's path without extension."""
        key = hashlib.sha1(f'{self.texture}|{self.ball}|{self.eye}'.lower().encode()).hexdigest()[:10]
        return f'{shared_folder()}/{Path(self.texture).stem}_{key}'.lower()


def make_eyes(job: tuple) -> list:
    """Write the texture of `job`'s Eyes under a mod folder; its path."""
    eyes, dest = job
    white = face_skin.image(face_heads.converted_file('textures', eyes.eye, ''), 'RGBA')
    source = face_skin.image(face_heads.shipped_file(eyes.folder, 'textures', eyes.texture))
    high, wide = white.shape[:2]
    (x, y, size), (across, down, share) = _SKYRIM_IRIS, _IRIS[eyes.fallout]
    low, box = map(np.array, face_heads.uv_box(eyes.folder, eyes.ball))
    middle, from_size = low + box * (across, down), share * box[0]
    rows, columns = np.mgrid[:high, :wide]
    out = np.stack([((columns + 0.5) / wide - x).ravel(), ((rows + 0.5) / high - y).ravel()], axis=1) / size
    cover = ((1 - np.linalg.norm(out, axis=1)) / _RIM).clip(0, 1).reshape(high, wide, 1)
    iris = face_skin.sampled(source, out * from_size + middle).reshape(high, wide, 3) * _IRIS_LIGHT[eyes.fallout]
    white[..., :3] = white[..., :3] * (1 - cover) + iris * cover
    data = encode_dds(Image.fromarray((white * 255).round().astype(np.uint8), 'RGBA'), coverage=False)
    output_files.write_output(Path(dest) / 'textures' / f'{eyes.stem}.dds', data)
    return [eyes.stem]


@lru_cache(maxsize=1)
def _tint_parts(skin: Skin) -> tuple:
    """(layout, color, age map, color shifts, bare unevenness, texels shown, Skyrim's, paint kept) of a skin at the FaceTint's size."""
    color, detail, _bumps = source_maps(skin)
    layout = _layout(skin.head, _TINT)
    color = face_skin.resized(color, _TINT, _TINT)
    detail = None if detail is None else face_skin.resized(detail, _TINT, _TINT)
    skyrim = _skyrim_image(skin, skin.diffuse)
    planes = skin_planes(skin)
    shown = face_skin.shared_diffuse(layout, face_skin.drawn_face(color, planes, np.array(skin.tone), detail), skyrim, np.array(skin.body) / 255.0)
    paint = face_paint_kept.kept_paint(layout, layout.repaint(color))
    shown = layout.own(face_skin.mixed(layout, shown, skyrim, paint))
    bare = face_paint_kept.unevenness(layout, layout.repaint(face_skin.drawn_face(color, [], (), detail)))
    return layout, color, detail, planes, bare, shown, layout.own(skyrim), paint


def face_tint(skin: Skin, tone: np.ndarray, body: tuple) -> bytes:
    """The FaceTint DDS of an NPC with FGTS `tone` whose body wears the tint `body` (0..255)."""
    layout, color, detail, planes, bare, shown, skyrim, paint = _tint_parts(skin)
    drawn = layout.repaint(face_skin.drawn_face(color, planes, tone, detail))
    worn = np.array(body) / 255.0
    wanted = face_skin.toned(layout, face_paint_kept.evened(layout, drawn, bare), skyrim, worn)
    if not face_paint_kept.patterned(layout, drawn):
        wanted = face_light.unlit(layout, wanted)
    return _encoded(face_skin.solve_tint(layout, wanted, shown, worn, paint, face_paint_kept.aged(skin.age)[0]))
