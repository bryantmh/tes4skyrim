"""Groundcover for Stros M'Kai, planted on the ground pictures that show growth.

Redguard drew its grass into the ground, so its own models show none: the plugin names the grasses of
redguard_grass.json on each ground's LTEX, each a model that shows nothing until the visual overhaul replaces it.
See: docs/commentary/tes4_export_redguard.md#grass
"""

import json
import re
from pathlib import Path

import numpy as np

from asset_convert.texture.image_transcode import encode_mips

from .morrowind_grass import POSITION_RANGE, VANILLA_COLOR_RANGE, VANILLA_WAVE_PERIOD
from .record_types.common import escape_value
from .redguard_nif import nif_bytes, textured_shape

#: Which plants grow on which ground tiles, and how densely.
PLAN = Path(__file__).with_name('redguard_grass.json')
#: The transparent picture a grass is drawn with where the overhaul is not installed, and the sides of its mip levels.
CLEAR, CLEAR_SIDES = 'none', (4, 2, 1)
#: The one triangle such a grass has.
CLEAR_FACE = [(0, 0, 0), (1, 0, 0), (0, 0, 1)]
#: Uniform Scaling and Fit to Slope, as every vanilla GRAS.
GRASS_FLAGS = 6
MAX_SLOPE = 45
HEIGHT_RANGE = 0.35
_LAND_EDID = re.compile(r'EditorID=RGLand([A-Z]+)(\d+)$')


def load_grounds() -> list:
    """The grounds of redguard_grass.json."""
    return json.loads(PLAN.read_text('utf-8'))['grounds']


def write_clear_grass(assets: Path) -> list:
    """Put a model that shows nothing into `assets` for every plant, where the overhaul has the grown one; the grounds."""
    grounds = load_grounds()
    textures, models = assets / 'textures' / 'grass', assets / 'meshes' / 'grass'
    textures.mkdir(parents=True, exist_ok=True)
    models.mkdir(parents=True, exist_ok=True)
    (textures / f'{CLEAR}.dds').write_bytes(encode_mips([np.zeros((side, side, 4), np.uint8) for side in CLEAR_SIDES]))
    for plant in {plant for ground in grounds for plant in ground['plants']}:
        shape = textured_shape(plant, f'grass{chr(92)}{CLEAR}.dds', True, CLEAR_FACE, [(0, 0, 1)] * 3, [(0, 0)] * 3,
                               [(0, 1, 2)])
        (models / f'{plant}.nif').write_bytes(nif_bytes([shape], collide=False))
    return grounds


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


def grassy_tiles(grounds: list) -> frozenset:
    """The (palette, tile) grounds anything grows on."""
    return frozenset((palette, tile) for ground in grounds for palette in ground['palettes'] for tile in ground['tiles'])
