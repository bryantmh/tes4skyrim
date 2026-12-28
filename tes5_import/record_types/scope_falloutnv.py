"""FO3/FNV scoped guns: which WEAPs have a scope, and the picture movie of each Scope Model, read from the install.

See: docs/commentary/tes_runtime_guns.md#scope-overlay
"""

import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from asset_convert.sources import source_registry
from asset_convert.sources.bsa_extract import read_install_files
from asset_convert.ui.scope_falloutnv import (model_key, render_scope, scope_movie, scope_movie_path,
                                              scope_textures)
from asset_convert.ui.ui_menus import to_image
from core.plugin_masters import export_root
from core.worker_budget import worker_count

from .common import get_int, get_str

#: DNAM Flags1 bit of a gun that has a scope (wbDefinitionsFNV "Has Scope").
HAS_SCOPE = 0x04
#: DNAM Flags2 bit of a gun whose scope only a weapon mod puts on it ("Scope from Mod").
SCOPE_FROM_MOD = 0x2000


def scope_model(rec: dict) -> str:
    """The Scope Model (MOD3) of a WEAP that has its scope without a weapon mod, or ''."""
    owned = get_int(rec, 'DNAM.Flags1', 0) & HAS_SCOPE and not get_int(rec, 'DNAM.Flags2', 0) & SCOPE_FROM_MOD
    return get_str(rec, 'MOD3') if owned else ''


def _picture(nif: bytes, data_dir, plugins: list) -> bytes:
    """One scope model's picture movie, its textures read from the install."""
    found = read_install_files(data_dir, plugins, scope_textures(nif))
    return scope_movie(render_scope(nif, {path: to_image(dds) for path, dds in found.items()}))


def _pictures(nifs: list, data_dir, plugins: list) -> list:
    """The picture movie of each scope model, one to a worker process when there are several."""
    given = nifs, [data_dir] * len(nifs), [plugins] * len(nifs)
    if len(nifs) < 2:
        return list(map(_picture, *given))
    with ProcessPoolExecutor(min(worker_count(), len(nifs))) as pool:
        return list(pool.map(_picture, *given))


def write_scope_movies(weapons: list, export_dir: str, output_path: str, masters: list) -> dict:
    """Write the picture movie of every scope the plugin's guns name into its output; {model: movie under Interface/}."""
    models = sorted({m for m in map(scope_model, weapons) if m})
    plugin = os.path.basename(output_path)
    data_dir = source_registry.directory_for(export_root(export_dir), plugin) if models else None
    if not data_dir:
        return {}
    plugins = [plugin] + list(masters)
    meshes = read_install_files(data_dir, plugins, map(model_key, models))
    for model in models:
        if model_key(model) not in meshes:
            print(f"  Scope: {model} is not in the install; that gun zooms without its scope")
    held = [model for model in models if model_key(model) in meshes]
    written = {}
    for model, movie in zip(held, _pictures([meshes[model_key(m)] for m in held], data_dir, plugins)):
        written[model] = scope_movie_path(plugin, model)
        out = Path(os.path.dirname(output_path)) / 'Interface' / written[model]
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(movie)
    print(f"  Scopes: {len(written)} of {len(models)} scope pictures drawn")
    return written
