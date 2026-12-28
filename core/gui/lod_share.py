"""Which files of the one distant LOD mod a game gets: the worldspaces of the mods that go into it.

One LOD mod is baked for every converted game, so what belongs only to games kept out of this one is left out.
See: docs/commentary/core_gui.md#lod-per-game
"""

import os
from dataclasses import replace
from pathlib import Path

from asset_convert.game_paths import namespace_for
from asset_convert.lod.bake_record import read_bakes
from asset_convert.lod.sibling_lod import LOD_DIR_NAME, defined_edids
from core.gui.config import EXPORT_DIR
from core.gui.destinations import ENDERAL
from core.gui.install_mods import PLUGIN_EXTS, Mod
from output_layout import record_dir


def _plugins(listed: list) -> list:
    """The plugin files at the root of each mod."""
    return [Path(e.path) for mod in listed for e in os.scandir(mod.folder)
            if e.is_file() and e.name.lower().endswith(PLUGIN_EXTS)]


def _claims(plugins: list) -> tuple:
    """(worldspaces the plugins define, asset namespaces they use), lowercased."""
    return ({world.lower() for p in plugins for world in defined_edids(p)},
            {namespace_for(record_dir(EXPORT_DIR, p.name)) for p in plugins})


def left_out(lod: Mod, listed: list, here: set) -> frozenset:
    """The files and folders of `lod` (lowercase, /) that only mods of `listed` not named in `here` use.

    A worldspace no plugin defines goes by the plugin its bake record names; what nobody claims stays in.
    """
    mine = _plugins([m for m in listed if m.name in here])
    kept, spaces = _claims(mine)
    others, other_spaces = _claims(_plugins([m for m in listed if m.name not in here]))
    names = {p.name.lower() for p in mine}
    for world, bake in read_bakes(lod.folder).items():
        used = bake.get("used")
        if used and world.lower() not in others and used[0].lower() not in names:
            others.add(world.lower())
    paths = [f"{root}/{space}" for space in other_spaces - spaces for root in ("meshes", "textures")]
    for world in others - kept:
        paths += [f"meshes/terrain/{world}", f"textures/terrain/{world}", f"lodsettings/{world}.lod",
                  *(f"meshes/{space}/worldmapclouds/{world}.nif" for space in spaces)]
    return frozenset(p for p in paths if (lod.folder / p).exists())


def for_game(lod: Mod, listed: list, here: set, game) -> Mod:
    """`lod` with only what the mods named in `here` need; a share for Enderal gets a zip of its own."""
    skip = left_out(lod, listed, here)
    name = f"{lod.name} ({game.label}).zip" if skip and game is ENDERAL else f"{lod.name}.zip"
    return replace(lod, skip=skip, zip=lod.zip.with_name(name))


def share(listed: list, here: set, game) -> list:
    """`listed` with its LOD mod, when it has one, cut to what the mods named in `here` need."""
    return [for_game(m, listed, here, game) if m.name == LOD_DIR_NAME else m for m in listed]
