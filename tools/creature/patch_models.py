"""The models a load order's armor names, and the files the game loads for them.

See: docs/commentary/asset_convert_armor.md#body-slot-layout
"""

import os

from asset_convert.sources.load_order_files import loaded_sources
from tools.creature.patch_records import zstring

#: Model subrecord -> its texture hash and alternate textures: an addon's worn models, an item's ground models.
WORN = {f'MOD{n}': (f'MO{n}T', f'MO{n}S') for n in (2, 3, 4, 5)}
GROUND = {f'MOD{n}': (f'MO{n}T', f'MO{n}S') for n in (2, 4)}

#: Folder of every model, in the form Data-relative paths take.
MESHES = 'meshes' + chr(92)


def models(rec, kinds: dict) -> dict:
    """{model subrecord: its meshes-relative path} of a record's nonempty models."""
    paths = {s.type: zstring(s.data).replace('/', chr(92)).lower().lstrip(chr(92)) for s in rec.subrecords if s.type in kinds}
    return {sig: path.removeprefix(MESHES) for sig, path in paths.items() if path}


def weighted(model: str) -> tuple:
    """(a model's path without weight and extension, its weight ending: '_0', '_1' or '')."""
    stem = os.path.splitext(model)[0]
    return (stem[:-2], stem[-2:]) if stem[-2:] in ('_0', '_1') else (stem, '')


def _in_data(model: str) -> dict:
    """{weight ending: Data-relative path} of the files a worn model may have."""
    stem, weight = weighted(model)
    return {end: MESHES + stem + end + '.nif' for end in (('_0', '_1') if weight else ('',))}


def loaded_models(worn: set, others, data_dir, plugins: list) -> tuple:
    """({worn model: {weight ending: its loaded file}}, {each of the models `others`: its loaded file}).

    A model whose named weight file the load order lacks has no row.
    """
    rels = {rel for model in worn for rel in _in_data(model).values()} | {MESHES + model for model in others}
    found = loaded_sources(data_dir, plugins, sorted(rels))
    rows = {model: {end: found[rel] for end, rel in _in_data(model).items() if rel in found} for model in worn}
    return ({model: row for model, row in rows.items() if weighted(model)[1] in row},
            {model: found[MESHES + model] for model in others if MESHES + model in found})
