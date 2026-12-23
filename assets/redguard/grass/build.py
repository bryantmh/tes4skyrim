"""Build the grass pack a Redguard export plants: grow the plants, write each as a NIF and a DDS, zip them.

Needs Node and `npm install` in this folder. Writes `redguard_grass/redguard_grass.zip` (the file the release
carries) and records its hash in `tes4_export/redguard_grass.json`, which is what an export accepts.
See: docs/commentary/tes4_export_redguard.md#grass
"""
import json
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path.insert(0, str(SOURCE.parents[2]))

from asset_convert.texture.image_transcode import encode_mips
from core.subprocess_flags import POPEN_FLAGS
from tes4_export.redguard_grass import PLAN_NAME, pack_path
from tes4_export.redguard_nif import nif_bytes, textured_shape
from tools.release.release_packs import record_pack

from bake import bake

#: Skyrim units in a meter.
UNITS_PER_METER = 70.0
#: Turn between a model's clumps, radians.
GOLDEN_ANGLE = 2.39996
#: Side of its own bottom edge each of a plant's three cards leans to, so the three fan out evenly.
LEAN_SIDES = np.array([1, -1, 1])
#: How much smaller than a model's first clump its last one would be.
SHRINK = 0.3
#: Triangles of the generator's own crossed cards; a plant with more is a full model to paint onto cards.
CARD_TRIANGLES = 6
#: Every member's date, so equal plants give an equal zip.
ZIP_DATE = (1998, 10, 31, 0, 0, 0)


def grown(folder: Path) -> None:
    """Run the generator into `folder`."""
    subprocess.run(['node', str(SOURCE / 'grow.mjs'), str(folder)], check=True, **POPEN_FLAGS)


def z_up(values: list, scale: float = 1.0) -> np.ndarray:
    """Flat Y-up triples as Z-up points."""
    x, y, z = (np.array(values, float).reshape(-1, 3) * scale).T
    return np.stack([x, -z, y], 1)


def shifted_uvs(uvs: np.ndarray, step: int) -> np.ndarray:
    """The cards' UVs moved on by `step` of the atlas's four pictures (four corners a card)."""
    cards = uvs.reshape(-1, 4, 2)
    corner = cards.min(1, keepdims=True)
    picture = (corner[..., 0] * 2 + corner[..., 1] * 4).round().astype(int) + step
    moved = np.stack([picture % 2, picture // 2 % 2], -1) / 2
    return (cards - corner + moved).reshape(-1, 2)


def leaned(points: list, degrees: float) -> np.ndarray:
    """A plant's three crossed cards (Y up), each tipped outward about its bottom edge to `degrees` from upright."""
    cards = np.array(points, float).reshape(3, 4, 3)
    foot, top = cards[:, :2], cards[:, 2:]
    along = foot[:, 1] - foot[:, 0]
    out = np.stack([along[:, 2], np.zeros(3), -along[:, 0]], 1) * LEAN_SIDES[:, None]
    out /= np.linalg.norm(out, axis=1, keepdims=True)
    tall = np.linalg.norm((top - foot).mean(1), axis=1, keepdims=True)
    lean = np.radians(degrees)
    rise = tall * (out * np.sin(lean) + np.array([0, np.cos(lean), 0]))
    return np.concatenate([foot, foot + rise[:, None]], 1).reshape(-1, 3)


def clump(plant: dict, step: int, settings: dict) -> tuple:
    """(points, normals, uvs) of one clump, leaned, turned and sized, its place in an even fill of the `spread` disc."""
    share = step / settings['clumps']
    turn, away = step * GOLDEN_ANGLE, settings.get('spread', 0) * np.sqrt(share)
    c, s = np.cos(turn), np.sin(turn)
    spin = np.array([[c, s, 0], [-s, c, 0], [0, 0, 1]])
    size = UNITS_PER_METER * settings['scale'] * (1 - SHRINK * share)
    points = z_up(leaned(plant['points'], settings['lean']), size) @ spin + (away * c, away * s, 0)
    return points, z_up(plant['normals']) @ spin, shifted_uvs(np.array(plant['uvs'], float).reshape(-1, 2), step)


def plant_nif(key: str, plant: dict, settings: dict) -> bytes:
    """One plant's fanned cards, `clumps` times over within `spread` units, with no collision."""
    count = settings['clumps']
    parts = [clump(plant, k, settings) for k in range(count)]
    points, normals, uvs = (np.concatenate(column) for column in zip(*parts))
    own = np.array(plant['triangles']).reshape(-1, 3)
    triangles = np.concatenate([own + k * len(parts[0][0]) for k in range(count)])
    shape = textured_shape(key, f'grass\\{key}.dds', True, points.tolist(), normals.tolist(), uvs.tolist(),
                           triangles.tolist())
    return nif_bytes([shape], collide=False)


def mip_levels(plant: dict, raw: bytes) -> list:
    """The generator's own mip levels of a plant's texture (RGBA bytes), largest first."""
    mips, start, side = [], 0, plant['size']
    for length in plant['mips']:
        mips.append(np.frombuffer(raw, np.uint8, length, start).reshape(side, side, 4))
        start, side = start + length, side // 2
    return mips


def on_cards(folder: Path, key: str) -> tuple:
    """(crossed-card plant, its atlas's mip levels) of a grown plant, a full model painted onto cards."""
    plant = json.loads((folder / f'{key}.json').read_text('utf-8'))
    mips = mip_levels(plant, (folder / f'{key}.rgba').read_bytes())
    if len(plant['triangles']) // 3 <= CARD_TRIANGLES:
        return plant, mips
    return bake(plant, mips[0])


def plant_dds(mips: list, tint: list) -> bytes:
    """One plant's atlas as a DDS, its colors multiplied by `tint`."""
    return encode_mips([(level * np.array([*tint, 1])).round().astype(np.uint8) for level in mips])


def main() -> None:
    """Grow, convert, zip and pin."""
    plan = json.loads((SOURCE / 'plants.json').read_text('utf-8'))
    members = {PLAN_NAME: json.dumps({'grounds': plan['grounds']}, indent=1).encode()}
    with tempfile.TemporaryDirectory() as folder:
        grown(Path(folder))
        for key, settings in sorted(plan['plants'].items()):
            plant, mips = on_cards(Path(folder), key)
            members[f'meshes/grass/{key}.nif'] = plant_nif(key, plant, settings)
            members[f'textures/grass/{key}.dds'] = plant_dds(mips, settings.get('tint', [1, 1, 1]))
    members['LICENSE.txt'] = (SOURCE / 'node_modules' / 'threejs-tree-gen' / 'LICENSE').read_bytes()
    target = pack_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as pack:
        for name, data in members.items():
            pack.writestr(zipfile.ZipInfo(name, ZIP_DATE), data, zipfile.ZIP_DEFLATED)
    record_pack(target.stem)


if __name__ == '__main__':
    main()
