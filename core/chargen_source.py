"""The one class menu and one birthsign menu every converted game shares.

MorrowindRuntime shows a single class list and a single birthsign list, the
shared `chargen.txt` the packaged runtime carries. Its rows are Oblivion's or
Morrowind's (SETS), as `chargenSource` in conversion_config.json says: from
that game's export when there is one, which keeps a translation's words, else
from the copy in script_convert/data/chargen. Each plugin's own sidecar names
only its globals and its own entries, so the runtime answers a converted script
with that plugin's index of the pick.

See: docs/commentary/morrowind_runtime.md#chargen-menus
"""

import functools
import os
from pathlib import Path

from asset_convert.sources import source_registry
from asset_convert.sources.tes3_chain import source_chain
from core.runtime_paths import SIDECAR_DIR
from core.birthsign_text import (EFFECT, WORDS, icon_key, sign_lines, tes3_spell, tes3_tables,
                                 tes3_words, tes4_spell)
from output_layout import record_dir
from script_convert.chargen_plan import chargen_menu_plan, chargen_records
from script_convert.message_menus import class_line, own_sign_line, sign_line

#: The config key naming the set the menus show, one of SETS.
CHARGEN_SOURCE_KEY = 'chargenSource'

#: Where the shared table sits in the packaged runtime.
SHARED_CHARGEN = Path(SIDECAR_DIR) / 'chargen.txt'

#: The sets, the default first, each with the plugin its records belong to.
SETS = {'oblivion': 'Oblivion.esm', 'morrowind': 'Morrowind.esm'}

#: A copy of each set in the export's own format (docs/commentary/morrowind_runtime.md#built-in-chargen).
BUILT_IN = Path(__file__).resolve().parents[1] / 'script_convert' / 'data' / 'chargen'

#: The plugin file extensions an export folder can be named for.
_PLUGIN_EXTS = ('.esm', '.esp')


def exported_plugins(export_root) -> dict:
    """{plugin: record folder} for every exported plugin: the game-data ones
    named for their folder, then every imported mod's."""
    root = str(export_root)
    found = {name: os.path.join(root, name) for name in sorted(os.listdir(root))
             if name.lower().endswith(_PLUGIN_EXTS)
             and os.path.isfile(os.path.join(root, name, '_HEADER.txt'))} \
        if os.path.isdir(root) else {}
    for name in source_registry.plugins(root):
        folder = str(record_dir(root, name))
        if os.path.isfile(os.path.join(folder, '_HEADER.txt')):
            found.setdefault(name, folder)
    return found


def chosen_set(chosen) -> str:
    """The set the config names; an older config names its game's plugin. Oblivion's for anything else."""
    return 'morrowind' if str(chosen or '').lower().startswith('morrowind') else next(iter(SETS))


def _complete(plan: dict) -> bool:
    """Whether a plan has signs, and classes all naming favored attributes."""
    rows = plan.get('class', {}).get('rows', ())
    return bool(rows) and 'birthsign' in plan and all(-1 not in row['attributes'] for row in rows)


def _tes4_spells(folder: str, plugin: str) -> tuple:
    """({(owner plugin, local FormID): SPEL}, {effect code: MGEF}) of an export and its masters."""
    records = chargen_records(folder, plugin, ('SPEL', 'MGEF'))
    spells = {}
    for rec in records['SPEL']:
        fid = int(rec.get('FormID') or '0', 16)
        masters, slot = rec.get('_masters') or [], fid >> 24
        owner = masters[slot] if slot < len(masters) else rec.get('_plugin', '')
        spells[(owner.lower(), fid & 0xFFFFFF)] = rec
    return spells, {rec.get('EditorID'): rec for rec in records['MGEF']}


def _spell(spell_id: str, tes4: tuple, tes3: 'dict | None') -> 'dict | None':
    """One sign spell, `Owner.esm@FormID` from the export, a TES3 id from the binaries."""
    owner, at, local = spell_id.partition('@')
    if at:
        rec = tes4[0].get((owner.lower(), int(local or '0', 16)))
        return tes4_spell(rec, tes4[1]) if rec else None
    return tes3_spell(spell_id, tes3) if tes3 and spell_id else None


def sign_display(export_root, folder: str, plugin: str, rows: list) -> dict:
    """Each sign row's `display` lines, OpenMW's (core.birthsign_text), set on the
    row; returns `{icon key: icon path}` for every effect icon they show. The TES3
    binaries are read only when a sign names a TES3 spell and its record does not hold the lines."""
    tes4 = _tes4_spells(folder, plugin)
    needs_tes3 = any('@' not in spell for row in rows if not row['written'] for spell in row['ids'])
    tes3 = tes3_tables(source_chain(str(export_root), plugin)) if needs_tes3 else None
    words = tes3_words(tes3) if tes3 else WORDS
    icons = {}
    for row in rows:
        lines = row['written'] or sign_lines(
            [s for s in (_spell(i, tes4, tes3) for i in row['ids']) if s], words)
        row['display'] = [(kind, icon_key(path) if path else '', text)
                          for kind, path, text in lines]
        icons.update({icon_key(path): path for _kind, path, _text in lines if path})
    return icons


@functools.lru_cache(maxsize=4)
def shared_plan(export_root, chosen=None) -> tuple:
    """(the set's name, {menu: its plan}, (record folder, plugin) it is read from). Read once per run."""
    name = chosen_set(chosen)
    plugin = SETS[name]
    folder = exported_plugins(export_root).get(plugin)
    plan = chargen_menu_plan(folder, plugin) if folder else {}
    if not _complete(plan):
        folder = str(BUILT_IN / name)
        plan = chargen_menu_plan(folder, plugin)
    return name, plan, (folder, plugin)


@functools.lru_cache(maxsize=None)
def built_in_signs(name: str) -> tuple:
    """(the sign rows of built-in set `name`, each with its `display` lines, `{icon key: icon path}`)."""
    folder, plugin = str(BUILT_IN / name), SETS[name]
    rows = chargen_menu_plan(folder, plugin)['birthsign']['rows']
    return rows, sign_display('', folder, plugin, rows)


def sign_comparison() -> list:
    """`[(sign, {set: its effects as one text})]` for every sign, from the built-in sets."""
    found = {}
    for name in SETS:
        for row in built_in_signs(name)[0]:
            effects = [text for kind, _icon, text in row['display'] if kind == EFFECT]
            found.setdefault(row['name'], {})[name] = '\n'.join(effects)
    return sorted(found.items())


@functools.lru_cache(maxsize=4)
def shared_lines(export_root, chosen=None) -> tuple:
    """(the set's name, the shared table's lines, `{icon key: path}`
    of the birthsign menu's effect icons). Read once per run."""
    source, plan, home = shared_plan(export_root, chosen)
    signs = plan['birthsign']['rows']
    icons = sign_display(export_root, *home, signs)
    lines = [class_line(i, row) for i, row in enumerate(plan['class']['rows'])]
    lines += [sign_line(i, row) for i, row in enumerate(signs)]
    return source, lines, icons


@functools.lru_cache(maxsize=None)
def _shared_sign_ids() -> frozenset:
    """The lowercase EditorID of every sign in the built-in sets."""
    return frozenset(rec['EditorID'].lower() for name, plugin in SETS.items()
                     for rec in chargen_records(str(BUILT_IN / name), plugin, ('BSGN',))['BSGN'])


def own_sign_lines(folder: str, plugin: str) -> list:
    """The `own_sign.<i>` rows, each listing its powers by name, of a plugin none of whose signs is one of the sets'
    (Nehrim's four fighting styles); [] for any other.

    See: docs/commentary/morrowind_runtime.md#own-signs
    """
    signs = chargen_records(folder, plugin, ('BSGN',))['BSGN']
    if not signs or any(rec.get('EditorID', '').lower() in _shared_sign_ids() for rec in signs):
        return []
    rows = chargen_menu_plan(folder, plugin)['birthsign']['rows']
    sign_display('', folder, plugin, rows)
    for row in rows:
        row['display'] = [line for line in row['display'] if line[0] != EFFECT]
    return [own_sign_line(i, row) for i, row in enumerate(rows)]
