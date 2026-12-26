"""Static meshes, materials and textures read out of an installed Oblivion Remastered.

`Remaster` unpacks the packages a conversion names into a folder and reads what they refer to.
See: docs/commentary/asset_convert_remaster.md#files
"""
import io
import re
import shutil
import struct
import subprocess
from concurrent.futures import ThreadPoolExecutor
from itertools import zip_longest
from pathlib import Path

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

from asset_convert.remaster.package import Package, unversioned
from asset_convert.texture.dds_codec import dds_header
from asset_convert.texture.dds_rgb import open_image
from core.subprocess_flags import POPEN_FLAGS

#: Unreal centimeters in one TES unit.
UNIT_CM = 1.42875
#: Bytes of one saved mesh section, and of what lies between the last section and the position buffer.
SECTION, SECTION_TAIL = 40, 14
#: The most stray single triangles a mesh may have, and the most as a share of its pieces, before parts count as lost.
STRAY, STRAY_SHARE = 20, 0.1
#: Unreal's stand-in for a slot nobody filled, below Content.
UNSET_MATERIAL = '/Engine/EngineMaterials/WorldGridMaterial'
#: What a saved material slot starts with.
SLOT = bytes((0, 9))
#: The game's packages in an unpacked tree.
CONTENT = Path('OblivionRemastered/Content')
#: Unreal's block formats: (bytes a 4x4 block, DDS code or b'' for plain pixels, DXGI format of a DX10 header or None).
FORMATS = {'PF_DXT1': (8, b'DXT1', None), 'PF_DXT5': (16, b'DXT5', None), 'PF_BC5': (16, b'DX10', 83),
           'PF_BC4': (8, b'DX10', 80), 'PF_BC7': (16, b'DX10', 98),
           'PF_B8G8R8A8': (64, b'', None), 'PF_G8': (16, b'', None)}
#: The property a texture saves when its bytes are not sRGB colors.
LINEAR = 15
#: Unpacker runs at once (each reads the game's whole index), and the most packages one run is given.
RUNS, RUN_PACKAGES = 8, 120
#: The decompression library the unpacker downloads beside itself on its first run.
OODLE = 'oo2core_9_win64.dll'


# ----------------------------------------------------------------------------
#  Packages
# ----------------------------------------------------------------------------

class Remaster:
    """One installed game's package list, and the folder its packages are unpacked into."""

    def __init__(self, retoc: Path, index: Path, work: Path):
        """List the packages of the game whose main package index is `index`; `work` starts empty."""
        self.retoc, self.index, self.work = retoc, index, work
        self.clear()
        found = re.findall(r'Content/(\S+)\.uasset', self._run('list', '--path', str(index)))
        self.packages = {name.lower(): name for name in found}
        self.remade = {}
        for name in sorted(found):
            if name.startswith('Art/') and '/SM_' in name:
                self.remade.setdefault(name.rsplit('/SM_', 1)[1].lower(), name)

    def clear(self) -> None:
        """Delete every unpacked package."""
        if self.work.is_dir():
            shutil.rmtree(self.work)

    def _run(self, *args) -> str:
        """What the unpacker prints for `args`; raises with its message when it fails."""
        done = subprocess.run([str(self.retoc), *args], capture_output=True, encoding='utf-8', errors='replace',
                              check=False, **POPEN_FLAGS)
        if done.returncode:
            raise RuntimeError(f'retoc could not read Oblivion Remastered: {done.stderr.strip()[-400:]}')
        return done.stdout

    def path(self, name: str) -> Path:
        """Where the package `name` (below Content, any letter case) is unpacked."""
        return self.work / CONTENT / (self.packages[name.lower()] + '.uasset')

    def unpack(self, names) -> None:
        """Unpack every package of the game in `names` that is not on disk yet.

        The first run on a computer goes alone: runs started together would each download OODLE over the others' copy.
        """
        wanted = sorted({self.packages[n.lower()] for n in names if n.lower() in self.packages})
        wanted = [n for n in wanted if not self.path(n).exists()]
        size = min(RUN_PACKAGES, max(1, -(-len(wanted) // RUNS)))
        runs = [wanted[i:i + size] for i in range(0, len(wanted), size)]
        if runs and not self.retoc.with_name(OODLE).is_file():
            self._unpack_some(runs.pop(0))
        with ThreadPoolExecutor(RUNS) as pool:
            list(pool.map(self._unpack_some, runs))

    def _unpack_some(self, names: list) -> None:
        """One unpacker run over the packages `names`; raises when it leaves one out."""
        filters = [part for name in names for part in ('-f', f'Content/{name}.uasset')]
        self._run('to-legacy', '--no-shaders', '--no-script-objects', '--version', 'UE5_3', *filters,
                  str(self.index.parent), str(self.work))
        missing = [name for name in names if not self.path(name).is_file()]
        if missing:
            raise RuntimeError(f'retoc could not unpack {len(missing)} of {len(names)} packages, such as {missing[0]}')

    def references(self, name: str) -> list:
        """The game packages the package `name` imports, below Content."""
        return [n.removeprefix('/Game/') for n, _ in Package(self.path(name)).imports if n.startswith('/Game/')]


# ----------------------------------------------------------------------------
#  Textures
# ----------------------------------------------------------------------------

def texture_pixels(file: Path, side: int) -> np.ndarray:
    """RGBA bytes [h, w, 4] of the smallest shipped mip of the texture package `file` whose longer side is `side` or
    more, or of its largest when none is."""
    data = file.with_suffix('.uexp').read_bytes()
    mark = next(m for m in re.finditer(rb'PF_[A-Z0-9_]+\0', data)
                if struct.unpack_from('<i', data, m.start() - 4)[0] == m.end() - m.start())
    kind = mark.group()[:-1].decode()
    if kind not in FORMATS:
        raise ValueError(f'texture format {kind}')
    width, height = struct.unpack_from('<2i', data, mark.end() + 12)
    bulk = file.with_suffix('.ubulk')
    blocks = bulk.read_bytes() if bulk.exists() else b''
    at, size = 0, _mip_bytes(kind, width, height)
    if len(blocks) < size:
        raise ValueError(f'no {width}x{height} mip in bulk')
    while max(width, height) // 2 >= side and min(width, height) >= 8:
        following = _mip_bytes(kind, width // 2, height // 2)
        if at + size + following > len(blocks):
            break
        at, size, width, height = at + size, following, width // 2, height // 2
    return decoded(kind, width, height, blocks[at:at + size])


def is_linear(file: Path) -> bool:
    """Whether the texture package `file` holds plain numbers, not sRGB colors."""
    return LINEAR in unversioned(Package(file).body(), 0)[0]


def _mip_bytes(kind: str, width: int, height: int) -> int:
    """The bytes of a mip."""
    return max(1, width // 4) * max(1, height // 4) * FORMATS[kind][0]


def decoded(kind: str, width: int, height: int, blocks: bytes) -> np.ndarray:
    """RGBA bytes of one block-compressed mip."""
    _, fourcc, dxgi = FORMATS[kind]
    if kind == 'PF_G8':
        gray = np.frombuffer(blocks, np.uint8).reshape(height, width)
        return np.dstack([gray] * 3 + [np.full_like(gray, 255)])
    if not fourcc:
        return np.frombuffer(blocks, np.uint8).reshape(height, width, 4)[..., [2, 1, 0, 3]]
    header = bytearray(dds_header(height, len(blocks), fourcc))
    header[16:20] = struct.pack('<I', width)
    if dxgi:
        header += struct.pack('<5I', dxgi, 3, 0, 1, 0)
    return np.asarray(open_image(io.BytesIO(bytes(header) + blocks)).convert('RGBA'))


# ----------------------------------------------------------------------------
#  Meshes
# ----------------------------------------------------------------------------

def static_mesh(file: Path, materials=()) -> list:
    """[(material package, vertex rows [n, 10] of position, normal and two uv maps, triangles [m, 3])] of the plain
    first LOD of the static mesh `file`, one entry a section, in NIF units and axes; raises when that LOD lacks a whole part. `materials`
    replace the mesh's own, slot by slot, where not empty.
    """
    package = Package(file)
    body = package.body()
    at = _position_buffer(body)
    points, count, at_uv = _bulk(body, at + 8)
    points = np.frombuffer(points, '<f4').reshape(-1, 3)
    sets, _, full, precise = struct.unpack_from('<4I', body, at_uv + 2)
    if precise:
        raise ValueError('high precision tangents')
    tangents, _, after = _bulk(body, at_uv + 18)
    normals = np.frombuffer(tangents, 'i1').reshape(count, 2, 4)[:, 1, :3] / 127.0
    uvs, _, after = _bulk(body, after)
    uvs = np.frombuffer(uvs, '<f4' if full else '<f2').reshape(count, sets, 2)[:, [0, min(1, sets - 1)]].reshape(count, 4).astype(float)
    colors = struct.unpack_from('<2I', body, after + 2)[1]
    after = _bulk(body, after + 10)[2] if colors else after + 10
    wide = struct.unpack_from('<I', body, after)[0]
    index = np.frombuffer(_bulk(body, after + 4)[0], '<u4' if wide else '<u2').astype(int)
    rows = np.hstack([points * (1, -1, 1) / UNIT_CM, normals * (1, -1, 1), uvs])
    slots, sections = _materials(package, body), mesh_sections(body, at, len(index))
    if set(slots) - {slots[m] for m, *_ in sections} - {UNSET_MATERIAL} or lost_parts(points, index.reshape(-1, 3)):
        raise ValueError('its plain mesh leaves out a part')
    slots = [own or slot for own, slot in zip_longest(materials[:len(slots)], slots)]
    return [(slots[m], rows, _facing(rows, index[first:first + 3 * n].reshape(-1, 3))) for m, first, n in sections]


def lost_parts(points: np.ndarray, triangles: np.ndarray) -> bool:
    """Whether Unreal's reduction shrank many small parts, such as petals or tufts of fur, to one triangle each.
    See: docs/commentary/asset_convert_remaster.md#lost-parts
    """
    _, point = np.unique(points, axis=0, return_inverse=True)
    a, b, c = point.ravel()[triangles].T
    size = point.max() + 1
    links = coo_matrix((np.ones(2 * len(a)), (np.r_[a, b], np.r_[b, c])), shape=(size, size))
    pieces = np.bincount(connected_components(links, directed=False)[1][a])
    stray = np.count_nonzero(pieces == 1)
    return stray > max(STRAY, STRAY_SHARE * np.count_nonzero(pieces))


def mesh_sections(body: bytes, at: int, indices: int) -> list:
    """[(material index, first index, triangles)] of the sections saved, in any order, before the position buffer at
    `at`; together they draw all the `indices` of the mesh."""
    for count in range(1, 17):
        start = at - SECTION_TAIL - SECTION * count
        if start < 4:
            break
        rows = [struct.unpack_from('<5i', body, start + SECTION * i)[:3] for i in range(count)]
        spans = sorted((first, first + 3 * triangles) for _, first, triangles in rows)
        if struct.unpack_from('<i', body, start - 4)[0] == count and [s[0] for s in spans] + [indices] == [0] + [s[1] for s in spans]:
            return rows
    raise ValueError('no mesh sections')


def _bulk(body: bytes, at: int) -> tuple:
    """(bytes, element count, offset after) of the array saved at `at` as element size, count, data."""
    size, count = struct.unpack_from('<2I', body, at)
    return body[at + 8:at + 8 + size * count], count, at + 8 + size * count


def _position_buffer(body: bytes) -> int:
    """The offset of the first position buffer: stride 12, a count, element size 12, the same count."""
    for match in re.finditer(re.escape(struct.pack('<I', 12)), body):
        at = match.start()
        if at + 16 <= len(body):
            _, count, size, again = struct.unpack_from('<4I', body, at)
            if size == 12 and count == again > 3 and at + 16 + 12 * count <= len(body):
                return at
    raise ValueError('no position buffer')


def _facing(rows: np.ndarray, triangles: np.ndarray) -> np.ndarray:
    """`triangles` wound so that most face the way their points' normals do."""
    a, b, c = (rows[triangles[:, i], :3] for i in range(3))
    along = np.einsum('ij,ij->i', np.cross(b - a, c - a), rows[triangles[:, 0], 3:6])
    return triangles[:, ::-1] if along.sum() < 0 else triangles


def _materials(package: Package, body: bytes) -> list:
    """The material package of each of a static mesh's slots; a slot is saved as SLOT and its material's import."""
    first = body.index(SLOT)
    count, at = struct.unpack_from('<i', body, first - 4)[0], first
    out = []
    while len(out) < count:
        material = package.imported(struct.unpack_from('<i', body, at + 2)[0])
        if material:
            out.append(material)
        at = body.find(SLOT, at + 2)
        if at < 0 and len(out) < count:
            raise ValueError('a material slot without a material')
    return out
