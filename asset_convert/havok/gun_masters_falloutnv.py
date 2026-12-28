"""The gun set of a plugin with masters: its masters' guns and clips joined with its own.

Only one plugin's gun set plays (the runtime keeps the highest claim), so a DLC's set has to hold every gun
before it. The clips a master already converted are named, not shipped again.
See: docs/commentary/asset_convert_falloutnv.md#gun-set-of-a-dlc
"""

import os
import zlib
from functools import lru_cache

from asset_convert.havok.gun_vocabulary_falloutnv import GUN_SET_PRECEDENCE
from core.official_plugins import FALLOUT3, NEW_VEGAS
from core.plugin_masters import export_root, master_dir, masters_from_export_header
from output_layout import assets_for, plugin_out_root

#: How far one step down a chain of masters raises a set's precedence; the plugin's own tie-break stays below it.
RANK_STEP = 1000


def _earlier_official(name: str, masters: list) -> list:
    """The official plugins before `name` in its root master's game that are not masters of it."""
    order = next((game for game in (NEW_VEGAS, FALLOUT3) if masters and game[0].lower() == masters[0].lower()), ())
    low = [p.lower() for p in order]
    if name.lower() not in low:
        return []
    have = {m.lower() for m in masters}
    return [p for p in order[:low.index(name.lower())] if p.lower() not in have]


@lru_cache(maxsize=None)
def gun_sources(export_dir: str) -> tuple:
    """((plugin, record folder, whether it is a master), ...) of the exported plugins whose guns this one's set holds.

    Masters in load order, then the official plugins before it that it does not master: New Vegas's DLCs
    master the game alone, and the last of them installed has to know the others.
    """
    masters = masters_from_export_header(export_dir)
    name = os.path.basename(os.path.normpath(export_dir)).split(' (')[0]
    rows = [(m, True) for m in masters] + [(m, False) for m in _earlier_official(name, masters)]
    found = [(m, master_dir(export_dir, m), is_master) for m, is_master in rows]
    return tuple(row for row in found if os.path.isfile(os.path.join(row[1], 'WEAP.txt')))


@lru_cache(maxsize=None)
def _rank(export_dir: str) -> int:
    """0 for a plugin with no gun source, else one more than the highest of its sources."""
    return max((_rank(folder) + 1 for _name, folder, _m in gun_sources(export_dir)), default=0)


def set_precedence(export_dir: str, namespace: str) -> int:
    """The claim of this plugin's gun set: over every source's, and never equal to another plugin's by rank alone."""
    base, rank = GUN_SET_PRECEDENCE.get(namespace.lower(), 0), _rank(export_dir)
    name = os.path.basename(os.path.normpath(export_dir)).lower()
    return base + rank * RANK_STEP + (zlib.crc32(name.encode('utf-8')) % RANK_STEP if rank else 0)


def characters_dir(export_dir: str) -> str:
    """The `meshes/characters` folder of a plugin's assets."""
    return os.path.join(str(assets_for(export_dir) / 'meshes'), 'characters')


def source_meshes(export_dir: str, out_meshes_dir: str, plugin: str) -> str:
    """The converted meshes folder of `plugin`, beside this plugin's own."""
    out_root = os.path.dirname(os.path.dirname(os.path.normpath(out_meshes_dir)))
    return str(plugin_out_root(out_root, plugin, export_root(export_dir)) / 'meshes')


def converted_clips(sections: list) -> dict:
    """{stem: manifest entry} of the clips the masters' own builds wrote, the later master's winning."""
    out = {}
    for section in sections:
        wrote = section.get('converted')
        out.update({c['stem']: c for c in section['clips'] if wrote is None or c['stem'] in wrote})
    return out


def _names_any(value, paths: set) -> bool:
    """Whether a plan entry's (nested) values name one of `paths`."""
    if isinstance(value, str):
        return value in paths
    if isinstance(value, dict):
        value = list(value.values())
    return isinstance(value, (list, tuple)) and any(_names_any(v, paths) for v in value)


def split_plan(plan: list, shipped: dict, unshipped: set) -> tuple:
    """(entries to convert, manifest entries kept): an entry naming a kf in `unshipped` is always converted."""
    todo = [p for p in plan if p[0] not in shipped or _names_any(p[1:], unshipped)]
    names = {p[0] for p in todo}
    return todo, [shipped[p[0]] for p in plan if p[0] not in names]
