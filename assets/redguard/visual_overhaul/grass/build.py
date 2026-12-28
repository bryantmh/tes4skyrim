"""Build the overhaul's grass: photograph scanned plants onto cards, and write each as a finished grass model and its texture.

`cards.json` holds each plant's three crossed cards, `plants.json` the scan it is made of. The scans (Poly Haven, CC0) are
downloaded once. The conversion plants a model that shows nothing at the same paths.
See: docs/commentary/tes4_export_redguard.md#grass
"""
import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[3]), str(SOURCE.parent), str(SOURCE)]

from asset_convert.game_paths import set_namespace
from asset_convert.nif.grass_profile import apply_grass_profile, grass_model_dest
from asset_convert.nif.nif_converter import convert_nif
from asset_convert.texture.image_transcode import encode_mips
from core.heavy_lock import hold_heavy_lock
from core.subprocess_flags import POPEN_FLAGS
from overhaul_build import OUTPUT, publish
from remodel import BLENDER
from scans import haven_model
from tes4_export.redguard_nif import nif_bytes, textured_shape

from bake import atlas

#: Skyrim units in a meter.
UNITS_PER_METER = 70.0
#: Turn between a model's clumps, radians.
GOLDEN_ANGLE = 2.39996
#: Side of its own bottom edge each of a plant's three cards leans to, so the three fan out evenly.
LEAN_SIDES = np.array([1, -1, 1])
#: How much smaller than a model's first clump its last one would be.
SHRINK = 0.3
#: Pixels along each of the four pictures of an atlas.
PICTURE = 1024
#: The folder the converted game has its models in.
NAMESPACE = 'redguard'


def photographed(folder: Path, plants: dict, blender: Path) -> dict:
    """{plant: its four views, foot first}, rendered into `folder` from the scans that `plants` names."""
    job = {'side': PICTURE, 'out': str(folder), 'plants': {}}
    for key, settings in plants.items():
        points = np.array(cards()[key]['points']).reshape(-1, 3)
        box = {'half': points[:, 0].max(), 'foot': points[:, 1].min(), 'top': points[:, 1].max()}
        job['plants'][key] = {'dryness': 0, **settings['scan'], **haven_model(settings['scan']['model']), **box}
    (folder / 'job.json').write_text(json.dumps(job), 'utf-8')
    subprocess.run([str(blender), '--background', '--factory-startup', '--python-exit-code', '1', '--python',
                    str(SOURCE / 'render_blender.py'), '--', str(folder / 'job.json')],
                   check=True, stdout=subprocess.DEVNULL, **POPEN_FLAGS)
    return {key: [np.load(folder / f'{key}_{view}.npy') for view in range(4)] for key in plants}


def cards() -> dict:
    """{plant: the points, normals, uvs (three crossed cards of four corners, Y up) and triangles}."""
    return json.loads((SOURCE / 'cards.json').read_text('utf-8'))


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


def finished(folder: Path, key: str, raw: bytes) -> bytes:
    """A plant's NIF as the conversion makes it: Skyrim's format, with its grass shader and wind weights."""
    source, made = folder / 'grass' / f'{key}.nif', folder / 'made' / f'{key}.nif'
    source.parent.mkdir(exist_ok=True)
    source.write_bytes(raw)
    result = convert_nif(str(source), str(made), src_meshes_dir=str(folder))
    if not result['converted']:
        raise RuntimeError(f'{key} did not convert: {result}')
    apply_grass_profile(made)
    return made.read_bytes()


def main() -> None:
    """Photograph, convert and publish."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--only', nargs='*', help='Only these plants')
    parser.add_argument('--blender', default=BLENDER, type=Path, help='Blender executable')
    parser.add_argument('--output', default=OUTPUT, type=Path, help='Loose mod directory')
    args = parser.parse_args()
    plants, files = json.loads((SOURCE / 'plants.json').read_text('utf-8'))['plants'], {}
    plants = {key: settings for key, settings in plants.items() if not args.only or key in args.only}
    set_namespace(NAMESPACE)
    hold_heavy_lock('Redguard grass')
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        for key, views in photographed(folder, plants, args.blender).items():
            path = grass_model_dest(f'{key}.nif').replace(chr(92), '/')
            files[f'meshes/{path}'] = finished(folder, key, plant_nif(key, cards()[key], plants[key]))
            files[f'textures/{NAMESPACE}/grass/{key}.dds'] = encode_mips(atlas(views, plants[key]['color']))
    publish(args.output, files, ())
    print(f'{len(plants)} grasses in {args.output}')


if __name__ == '__main__':
    main()
