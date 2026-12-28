"""Copies of a load order's sleeved models whose right forearm lies in the right arm's own slot.

Skyrim's forearm slot is both arms', so one gauntlet would hide the sleeves of both or of neither.

See: docs/commentary/asset_convert_armor.md#forearm-slots
"""

import os
from concurrent.futures import ProcessPoolExecutor

from asset_convert.character.body_slots import SLOT_MESH_DIR, split_sleeves
from asset_convert.character.gauntlet_files import UNREADABLE
from asset_convert.sources.source_view import read_source
from core.worker_budget import worker_count
from tools.creature.patch_models import WORN, loaded_models, models, weighted
from tools.creature.patch_records import biped_flags

#: BOD2 bits of the hands, which no sleeve claims, and the forearms.
_HAND, _FOREARM = 1 << 3, 1 << 4


def _copy(model: str) -> str:
    """Path of a model's copy below meshes."""
    return chr(92).join((SLOT_MESH_DIR, 'sleeves', model))


def _split(job: tuple) -> tuple:
    """(the model, whether its copies were written) for a (model, {weight ending: file}, meshes folder) job."""
    model, row, root = job
    try:
        files = {end: split_sleeves(read_source(source)) for end, source in row.items()}
    except UNREADABLE as exc:
        print(f'  {model}: could not be read ({exc!r:.80})')
        return model, False
    if not all(files.values()):
        return model, False
    for end, raw in files.items():
        path = os.path.join(root, _copy(weighted(model)[0]) + end + '.nif')
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'wb') as fh:
            fh.write(raw)
    return model, True


def split_sleeve_models(resolved: dict, skip: set, data_dir, plugins: list, root) -> dict:
    """{merged FormID of an addon: {model subrecord: its copy's path}} for every sleeved addon but those in `skip`.

    `resolved`: merged FormID -> Source; `plugins`: the active plugins in load order; `root`: the meshes folder written to.
    """
    addons = {fid: models(src.rec, WORN) for fid, src in resolved.items()
              if src.rec.type == 'ARMA' and fid not in skip and (biped_flags(src.rec)[0] or 0) & (_HAND | _FOREARM) == _FOREARM}
    files = loaded_models({model for row in addons.values() for model in row.values()}, (), data_dir, plugins)[0]
    with ProcessPoolExecutor(worker_count()) as pool:
        done = dict(pool.map(_split, [(model, row, str(root)) for model, row in files.items()], chunksize=4))
    print(f'Sleeves: {sum(done.values())} of {len(files)} models copied with the forearms apart')
    out = {fid: {sig: _copy(model) for sig, model in row.items() if done.get(model)} for fid, row in addons.items()}
    return {fid: row for fid, row in out.items() if row}
