"""
Where a TES3 plugin's binary and its masters' binaries are, in load order.

Kept apart from the sidecar reader so a caller that only needs the chain (the
chargen menus, apparatus, spell tomes) does not load the whole TES3 exporter.
"""
import os

from asset_convert.nif.morroblivion_textures import PATCH_NAME
from asset_convert.sources import source_registry
from core.plugin_masters import get_masters_from_binary

#: The vanilla TES3 plugins; in Morroblivion mode their data is the compat patch's.
VANILLA_PLUGINS = ('Morrowind.esm', 'Tribunal.esm', 'Bloodmoon.esm')


def source_binary(root: str, plugin: str):
    """Where `plugin`'s binary is: an imported mod's copy, else a game dir."""
    found = source_registry.plugin_binary(root, plugin)
    if found:
        return str(found)
    folder = source_registry.directory_for(root, plugin)
    return os.path.join(folder, plugin) if folder else None


def vanilla_chain(root: str) -> list:
    """`(name, path)` for each vanilla TES3 plugin that can be found."""
    found = [(name, source_binary(root, name)) for name in VANILLA_PLUGINS]
    return [(name, path) for name, path in found if path]


def source_chain(root: str, plugin: str) -> list:
    """`plugin_chain`, or the vanilla plugins for the patch that stages them."""
    if os.path.basename(plugin) == PATCH_NAME:
        return vanilla_chain(root)
    return plugin_chain(root, plugin)


def plugin_chain(root: str, plugin: str) -> list:
    """`(name, path)` for each TES3 master that can be found, then `plugin`,
    in load order. A master that is not installed is reported and skipped."""
    own = source_binary(root, plugin)
    if not own:
        return []
    chain = []
    for master in get_masters_from_binary(own):
        path = source_binary(root, master)
        if path:
            chain.append((master, path))
        else:
            print(f'    sidecar: master {master} not found -- its dialogue '
                  f'and actors are left out')
    return chain + [(plugin, own)]
