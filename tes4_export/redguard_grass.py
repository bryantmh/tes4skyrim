"""Groundcover for Stros M'Kai: a downloaded pack of grasses, planted on the ground pictures that show growth.

Redguard drew its grass into the ground. The pack (`assets/redguard/grass/`) holds the plants and which ground
tiles each grows on; an export copies its models in and names the grasses on each ground's LTEX.
See: docs/commentary/tes4_export_redguard.md#grass
"""

import json
import re
import zipfile
from pathlib import Path

from core.release_assets import download_allowed, pinned_pack
from output_layout import DATA_ROOT

from .morrowind_grass import POSITION_RANGE, VANILLA_COLOR_RANGE, VANILLA_WAVE_PERIOD
from .record_types.common import escape_value

#: The pack an export accepts: its release and SHA-256 (written by the pack's build.py).
PACK_PIN = Path(__file__).with_name('redguard_grass.json')
PACK_NAME = 'redguard_grass.zip'
#: The pack's member naming each ground's plants.
PLAN_NAME = 'grass.json'
#: Uniform Scaling and Fit to Slope, as every vanilla GRAS.
GRASS_FLAGS = 6
MAX_SLOPE = 45
HEIGHT_RANGE = 0.35
_LAND_EDID = re.compile(r'EditorID=RGLand([A-Z]+)(\d+)$')


def pack_path() -> Path:
    """Where the pack is kept once downloaded; a pack put there by hand serves offline."""
    return DATA_ROOT / 'redguard_grass' / PACK_NAME


def grass_pack(config: dict):
    """The pinned pack's path, downloaded when absent; None (with the reason printed) when it cannot be had."""
    path = pinned_pack(PACK_PIN, pack_path(), 'Grass', download_allowed(config))
    if path is None:
        print('  Grass: the island stays bare in this export.')
    return path


def _grass_lines(name: str, plant: str, density: int, ground: dict) -> list:
    """One GRAS record's keys."""
    model = escape_value(f'grass{chr(92)}{plant}.nif')
    return [f'EditorID={name}', f'Model.MODL={model}', f'DATA.Density={density}', 'DATA.MinSlope=0',
            f'DATA.MaxSlope={MAX_SLOPE}', f'DATA.UnitFromWaterAmount={ground.get("above_water", 0)}',
            'DATA.UnitFromWaterType=0', f'DATA.PositionRange={POSITION_RANGE}', f'DATA.HeightRange={HEIGHT_RANGE}',
            f'DATA.ColorRange={VANILLA_COLOR_RANGE:.6f}', f'DATA.WavePeriod={VANILLA_WAVE_PERIOD:.6f}',
            f'DATA.Flags={GRASS_FLAGS}']


def plant_grass(run, grounds: list) -> int:
    """Write a GRAS per plant of each ground and list them on the matching LTEX records (never a bare twin); the LTEX
    count."""
    planted = {}
    for ground in grounds:
        ids = []
        for plant, density in ground['plants'].items():
            form_id = run.form_id(f'gras:{ground["name"]}:{plant}')
            run.out['GRAS'].append((form_id, _grass_lines(f'RGGrass{ground["name"]}{plant.title()}', plant, density,
                                                          ground)))
            ids.append(form_id)
        planted.update({(palette, tile): ids for palette in ground['palettes'] for tile in ground['tiles']})
    count = 0
    for _, lines in run.out['LTEX']:
        named = _LAND_EDID.match(lines[0])
        ids = planted.get((named[1], int(named[2])), []) if named else []
        if ids:
            lines += [f'GrassCount={len(ids)}', *(f'Grass[{i}]={form_id}' for i, form_id in enumerate(ids))]
            count += 1
    print(f'  Grass: {len(run.out["GRAS"])} kinds on {count} grounds')
    return count


def unpack_grass(assets: Path, config: dict) -> list:
    """The pack's grounds, its models and textures put into `assets`; [] without the pack."""
    path = grass_pack(config)
    if path is None:
        return []
    with zipfile.ZipFile(path) as pack:
        pack.extractall(assets, [n for n in pack.namelist() if n.startswith(('meshes/', 'textures/'))])
        return json.loads(pack.read(PLAN_NAME))['grounds']


def grassy_tiles(grounds: list) -> frozenset:
    """The (palette, tile) grounds anything grows on."""
    return frozenset((palette, tile) for ground in grounds for palette in ground['palettes'] for tile in ground['tiles'])
