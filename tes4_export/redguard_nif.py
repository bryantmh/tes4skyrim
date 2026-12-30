"""Redguard models as Morrowind-version (4.0.0.2) NIFs, and their textures as DDS sources.

The meshes stage then converts them like any Morrowind mesh (collision from the
render geometry, shaders, two-sided faces). Ported from TamrielMerge's
RgMeshConverter.cs and RgArt.cs (permission granted), minus their upscaling and
generated normal maps. See: docs/commentary/tes4_export_redguard.md#nif-writer
"""

import hashlib
import io
import math
from dataclasses import replace
from pathlib import Path

import numpy as np
from PIL import Image

from asset_convert.nif.nifcore import NifFormat
from asset_convert.nif.nif_converter_morrowind import ANIMATED_OBJECT_EXTRA
from asset_convert.nif.trigger_volume import LIVING_ONLY_EXTRA
from asset_convert.texture.image_transcode import encode_dds

from .redguard_groups import FRAME_RATE
from .redguard_model import unwrap
from .redguard_scene import to_skyrim_dir

#: cos 45 degrees: faces closer than this share a smoothed normal, as Redguard's Gouraud shading.
SMOOTH_COS = math.cos(math.radians(45))
MORROWIND_VERSION = 0x04000002
#: NiAlphaProperty: alpha test (greater than the threshold) with the usual blend factors, blending off.
ALPHA_TEST_FLAGS = 0x12EC
ALPHA_THRESHOLD = 128
#: NiStencilProperty draw mode: both faces.
DRAW_BOTH = 3
#: TexDesc clamp mode: wrap both axes, as Redguard's texel coordinates tile past the image.
WRAP_S_WRAP_T = 3
#: NiTexturingProperty apply mode, TexDesc filter and NiSourceTexture formats as Morrowind's own meshes carry them.
APPLY_MODULATE = 2
FILTER_TRILERP = 2
PIXEL_LAYOUT = 5
USE_MIPMAPS = 1
ALPHA_DEFAULT = 3
#: A chest lid's text keys: (group and event, seconds, degrees about Y); Redguard turns it 400/2048 in 8 steps.
LID_KEYS = ((b'Open: Start', 0.0, 0.0), (b'Open: Stop', 0.8, -70.3), (b'Close: Start', 1.0, -70.3),
            (b'Close: Stop', 1.8, 0.0))
#: NiKeyframeData rotation type (linear quaternions) and NiTimeController flags (active, clamped).
LINEAR_KEY, CLAMPED = 1, 0x0C
#: Passes that spread visible colors into transparent pixels, so filtering keeps edges clean.
BLEED_PASSES = 4
_NIF_FLAGS = 0x0C


def texture_rel(palette: str, bank: int, image: int) -> str:
    """A bank image's texture path below `textures\\`."""
    return f'{palette.lower()}\\{bank}_{image}.dds'


def solid_rel(rgb: tuple) -> str:
    """A flat palette color's texture path below `textures\\`."""
    return 'solid\\%02x%02x%02x.dds' % tuple(rgb)


def _bleed(rgba: np.ndarray) -> np.ndarray:
    """Copy neighbors' colors into fully transparent pixels (alpha untouched)."""
    out = rgba.copy()
    for _ in range(BLEED_PASSES):
        empty = out[:, :, 3] == 0
        if not empty.any():
            break
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            shifted = np.roll(np.roll(out, dy, axis=0), dx, axis=1)
            take = empty & (shifted[:, :, 3] > 0) & (out[:, :, :3].sum(axis=2) == 0)
            out[:, :, :3][take] = shifted[:, :, :3][take]
    return out


class TextureWriter:
    """Writes each texture a model needs into `<export>/textures/`, pixel-identical images once; remembers sizes
    and alpha."""

    def __init__(self, library, textures_root: Path):
        """`library` is a RedguardLibrary; files go under `textures_root`."""
        self.library, self.root = library, Path(textures_root)
        self.known, self.written, self.missing = {}, {}, set()

    def image(self, palette: str, bank: int, image: int):
        """(rel path, width, height, has alpha) of a bank image, written on first use; None if absent."""
        rel = texture_rel(palette, bank, image)
        if rel not in self.known:
            found = self.library.image_rgba(bank, image, palette)
            if found is None:
                self.known[rel] = None
            else:
                w, h, raw = found
                rgba = np.frombuffer(raw, dtype=np.uint8).reshape(h, w, 4)
                alpha = bool((rgba[:, :, 3] == 0).any())
                self.known[rel] = (self._write(rel, _bleed(rgba) if alpha else rgba), w, h, alpha)
        return self.known[rel]

    def image_or_plain(self, palette: str, bank: int, image: int):
        """`image`, or the palette's first color, flat, when the copy of the game lacks the image; the lack is printed."""
        found = self.image(palette, bank, image)
        if found is None:
            if (bank, image) not in self.missing:
                print(f'  WARNING: texture {bank}, image {image} is missing from this copy of Redguard; a plain color is used')
            self.missing.add((bank, image))
            found = self.solid(self.library.palette(palette)[0])
        return found

    def twin(self, palette: str, bank: int, image: int, name: str) -> str:
        """The rel path of a copy of a bank image under a name of its own, so a texture pack can give it another look."""
        rel = texture_rel(palette, bank, image).replace('.dds', f'{name}.dds')
        path = self.root / rel.replace(chr(92), '/')
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes((self.root / self.image_or_plain(palette, bank, image)[0].replace(chr(92), '/')).read_bytes())
        return rel

    def solid(self, rgb: tuple):
        """(rel path, 4, 4, False) of a flat color, written on first use."""
        rel = solid_rel(rgb)
        if rel not in self.known:
            self.known[rel] = (self._write(rel, np.tile(np.array(list(rgb) + [255], dtype=np.uint8), (4, 4, 1))),
                               4, 4, False)
        return self.known[rel]

    def _write(self, rel: str, rgba: np.ndarray) -> str:
        """Encode one RGBA array as DDS at `rel`; the path of an identical DDS already written instead, if any."""
        dds = encode_dds(Image.fromarray(rgba, 'RGBA'))
        digest = hashlib.sha256(dds).digest()
        if digest not in self.written:
            path = self.root / rel.replace('\\', '/')
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(dds)
            self.written[digest] = rel
        return self.written[digest]


def _face_normal(pts: list) -> tuple:
    """The unit normal of a polygon (sum of its fan's cross products); +Z when degenerate."""
    n = [0.0, 0.0, 0.0]
    for t in range(1, len(pts) - 1):
        a = [pts[t][k] - pts[0][k] for k in range(3)]
        b = [pts[t + 1][k] - pts[0][k] for k in range(3)]
        n[0] += a[1] * b[2] - a[2] * b[1]
        n[1] += a[2] * b[0] - a[0] * b[2]
        n[2] += a[0] * b[1] - a[1] * b[0]
    length = math.sqrt(sum(c * c for c in n))
    return tuple(c / length for c in n) if length > 1e-9 else (0.0, 0.0, 1.0)


def _smoothed_normals(model, verts: list) -> dict:
    """{(face index, vertex): normal} smoothing each corner over faces within 45 degrees."""
    normals = [_face_normal([verts[i] for i in f.vertices]) for f in model.faces]
    faces_of = {}
    for fi, face in enumerate(model.faces):
        for v in set(face.vertices):
            faces_of.setdefault(v, []).append(fi)
    out = {}
    for fi, face in enumerate(model.faces):
        for v in face.vertices:
            near = [normals[g] for g in faces_of[v] if sum(a * b for a, b in zip(normals[g], normals[fi])) >= SMOOTH_COS]
            s = [sum(n[k] for n in near) for k in range(3)]
            length = math.sqrt(sum(c * c for c in s))
            out[(fi, v)] = tuple(c / length for c in s) if length > 1e-9 else normals[fi]
    return out


def _group_faces(model, palette: str, textures: TextureWriter) -> dict:
    """{(piece, texture tuple): [face index]}, polygons only; unwraps faces against their texture's size."""
    colors = textures.library.palette(palette)
    groups = {}
    for fi, face in enumerate(model.faces):
        if len(face.vertices) < 3:
            continue
        if face.solid:
            tex = textures.solid(colors[face.color & 0xFF])
        else:
            tex = textures.image_or_plain(palette, face.bank, face.image)
            unwrap(model, face, tex[1], tex[2])
        groups.setdefault((fi // model.piece if model.piece else 0, tex), []).append(fi)
    return groups


def _shape(name: str, model, verts: list, normals: dict, tex: tuple, faces: list):
    """One NiTriShape for the faces drawn with one texture."""
    rel, width, height, alpha = tex
    points, norms, uvs, tris = [], [], [], []
    for fi in faces:
        face = model.faces[fi]
        start = len(points)
        for k, v in enumerate(face.vertices):
            points.append(verts[v])
            norms.append(normals[(fi, v)])
            uvs.append((face.uv[k][0] / width, face.uv[k][1] / height) if width > 4 else (0.5, 0.5))
        tris.extend((start, start + k, start + k + 1) for k in range(1, len(face.vertices) - 1))
    return textured_shape(name, rel, alpha, points, norms, uvs, tris)


def textured_shape(name: str, rel: str, alpha: bool, points, norms, uvs, tris):
    """One NiTriShape drawn with the texture `rel` below `textures\\`, cut out by its alpha if `alpha`."""
    shape = NifFormat.NiTriShape()
    shape.name = name.encode('latin1')
    shape.flags = _NIF_FLAGS
    shape.data = _shape_data(points, norms, uvs, tris)
    props = _properties(rel, alpha)
    shape.num_properties = len(props)
    shape.properties.update_size()
    for i, prop in enumerate(props):
        shape.properties[i] = prop
    return shape


def _shape_data(points, norms, uvs, tris):
    """NiTriShapeData from per-corner points, normals, UVs and triangles."""
    data = NifFormat.NiTriShapeData()
    data.num_vertices = len(points)
    data.has_vertices = data.has_normals = True
    data.vertices.update_size()
    data.normals.update_size()
    for i, (p, n) in enumerate(zip(points, norms)):
        data.vertices[i].x, data.vertices[i].y, data.vertices[i].z = p
        data.normals[i].x, data.normals[i].y, data.normals[i].z = n
    data.num_uv_sets = 1
    data.uv_sets.update_size()
    for i, (u, v) in enumerate(uvs):
        data.uv_sets[0][i].u, data.uv_sets[0][i].v = u, v
    data.num_triangles = len(tris)
    data.num_triangle_points = len(tris) * 3
    data.has_triangles = True
    data.triangles.update_size()
    for i, (a, b, c) in enumerate(tris):
        data.triangles[i].v_1, data.triangles[i].v_2, data.triangles[i].v_3 = a, b, c
    data.update_center_radius()
    return data


def _properties(rel: str, alpha: bool) -> list:
    """Texturing, material, two-sided stencil and (for cutouts) alpha-test properties."""
    source = NifFormat.NiSourceTexture()
    source.use_external = 1
    source.file_name = ('textures\\' + rel).encode('latin1')
    source.pixel_layout, source.use_mipmaps, source.alpha_format = PIXEL_LAYOUT, USE_MIPMAPS, ALPHA_DEFAULT
    texturing = NifFormat.NiTexturingProperty()
    texturing.apply_mode = APPLY_MODULATE
    texturing.has_base_texture = True
    texturing.base_texture.source = source
    texturing.base_texture.clamp_mode = WRAP_S_WRAP_T
    texturing.base_texture.filter_mode = FILTER_TRILERP
    material = NifFormat.NiMaterialProperty()
    material.alpha = 1.0
    for color in (material.ambient_color, material.diffuse_color):
        color.r = color.g = color.b = 1.0
    material.glossiness = 10.0
    stencil = NifFormat.NiStencilProperty()
    stencil.draw_mode = DRAW_BOTH
    props = [texturing, material, stencil]
    if alpha:
        alpha_prop = NifFormat.NiAlphaProperty()
        alpha_prop.flags = ALPHA_TEST_FLAGS
        alpha_prop.threshold = ALPHA_THRESHOLD
        props.append(alpha_prop)
    return props


def model_nif(model, palette: str, textures: TextureWriter, collide: bool = True, extra=None) -> bytes:
    """A model's first frame as NIF bytes, its textures written; models that draw alike give equal bytes.

    See: docs/commentary/tes4_export_redguard.md#movement
    """
    return nif_bytes(model_shapes(model, palette, textures), collide, extra)


def waving_nif(model, frames, palette: str, textures: TextureWriter, collide: bool = True, extra=None) -> bytes:
    """NIF bytes of a model that shows its `frames` (0 is its rest pose) in turn, for ever.

    See: docs/commentary/tes4_export_redguard.md#waving
    """
    turns = NifFormat.NiFltAnimationNode()
    turns.name, turns.flags = b'RGFrames', _NIF_FLAGS
    turns.duration, turns.num_children = len(frames) / FRAME_RATE, len(frames)
    turns.children.update_size()
    posed = {frame: posed_node(model, frame, palette, textures) for frame in dict.fromkeys(frames)}
    for i, frame in enumerate(frames):
        turns.children[i] = posed[frame]
    return nif_bytes([turns], collide, extra)


def posed_node(model, frame: int, palette: str, textures: TextureWriter):
    """A node holding the model in the pose of its `frame`."""
    node = NifFormat.NiNode()
    node.name, node.flags = b'RGFrame%d' % frame, _NIF_FLAGS
    pose = model.frames[frame - 1] if frame else model.vertices
    for shape in model_shapes(replace(model, vertices=pose), palette, textures, f'RGFrame{frame}Shape'):
        node.add_child(shape)
    return node


def performing_nif(model, clips: dict, palette: str, textures: TextureWriter, collide: bool = True) -> bytes:
    """NIF bytes of a model at rest whose `clips` ({name: redguard_groups.Clip}) a script plays.

    See: docs/commentary/tes4_export_redguard.md#waving
    """
    shown, marks = [0], []
    for name, clip in clips.items():
        start, stop = len(shown) / FRAME_RATE, (len(shown) + len(clip.frames)) / FRAME_RATE
        marks += [(f'{name}: {mark}', time) for mark, time in (('Start', start), ('Stop', stop))]
        marks += [(f'{name}: {mark}', time) for mark, time in (('Loop Start', start), ('Loop Stop', stop)) if clip.loops]
        shown += clip.frames
    return waving_nif(model, shown, palette, textures, collide, text_keys(marks))


def text_keys(marks):
    """The text keys of `marks`, (text, seconds) each, in the order of their times."""
    keys = NifFormat.NiTextKeyExtraData()
    keys.num_text_keys = len(marks)
    keys.text_keys.update_size()
    for key, (text, time) in zip(keys.text_keys, sorted(marks, key=lambda mark: mark[1])):
        key.time, key.value = time, text
    return keys


def living_only():
    """The root extra of a model that stops the living and lets the dead hang through it."""
    note = NifFormat.NiStringExtraData()
    note.string_data = LIVING_ONLY_EXTRA.encode()
    return note


def animated_object(bone: str):
    """The root extra of a model that is only in an animation, on `bone`."""
    note = NifFormat.NiStringExtraData()
    note.string_data = (ANIMATED_OBJECT_EXTRA + bone).encode()
    return note


def model_shapes(model, palette: str, textures: TextureWriter, name: str = 'RGShape') -> list:
    """The model's first frame as one NiTriShape per texture."""
    verts = [to_skyrim_dir(v) for v in model.vertices]
    normals = _smoothed_normals(model, verts)
    groups = _group_faces(model, palette, textures).items()
    return [_shape(f'{name}{index}', model, verts, normals, tex, faces) for index, ((_, tex), faces) in enumerate(groups)]


def lidded_nif(body, lid, hinge: tuple, palette: str, textures: TextureWriter) -> bytes:
    """NIF bytes of a chest `body` whose `lid` turns about Y at `hinge`, with the groups Open and Close."""
    node = NifFormat.NiNode()
    node.name, node.flags = b'RGLid', _NIF_FLAGS
    node.translation.x, node.translation.y, node.translation.z = hinge
    for shape in model_shapes(lid, palette, textures, 'RGLidShape'):
        node.add_child(shape)
    node.controller = _lid_controller(node)
    return nif_bytes([*model_shapes(body, palette, textures), node], extra=text_keys([key[:2] for key in LID_KEYS]))


def _lid_controller(node):
    """The keyframe controller turning the lid `node` as LID_KEYS says."""
    data = NifFormat.NiKeyframeData()
    data.num_rotation_keys, data.rotation_type = len(LID_KEYS), LINEAR_KEY
    data.quaternion_keys.update_size()
    for key, (_, time, degrees) in zip(data.quaternion_keys, LID_KEYS):
        half = math.radians(degrees) / 2
        key.time = time
        key.value.w, key.value.x, key.value.y, key.value.z = math.cos(half), 0.0, math.sin(half), 0.0
    controller = NifFormat.NiKeyframeController()
    controller.flags, controller.frequency = CLAMPED, 1.0
    controller.start_time, controller.stop_time = LID_KEYS[0][1], LID_KEYS[-1][1]
    controller.target, controller.data = node, data
    return controller


def nif_bytes(shapes: list, collide: bool = True, extra=None) -> bytes:
    """4.0.0.2 NIF bytes of `shapes` under one root carrying the `extra` data block; without `collide`, an empty
    RootCollisionNode beside them."""
    root = NifFormat.NiNode()
    root.name = b'RGModel'
    root.flags = _NIF_FLAGS
    root.extra_data = extra
    for shape in shapes:
        root.add_child(shape)
    if not collide:
        root.add_child(NifFormat.RootCollisionNode())
    data = NifFormat.Data(version=MORROWIND_VERSION)
    data.roots = [root]
    buffer = io.BytesIO()
    data.write(buffer)
    return buffer.getvalue()
