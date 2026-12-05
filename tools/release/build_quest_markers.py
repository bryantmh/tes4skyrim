"""Build the optional Quest Markers mod: compass markers for converted Morrowind journals.

A journal page's objective points at each NPC with a dialogue line that the page opens up
(its condition on the journal holds at the page and fails at the page before) and that
moves the same journal on to a later page. One shared `Quest Markers.esp` masters every
converted plugin with TES3 dialogue and overrides each marked journal QUST, copied from
the plugin that wins it, with a forced-reference alias per NPC.

Usage:
  python tools/release/build_quest_markers.py [--output-dir output] [--plugins A.esm B.esm ...]
See: docs/commentary/morrowind_runtime.md#quest-markers
"""
import argparse
import operator
import os
import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from asset_convert.lod.sibling_lod import converted_plugin_files
from core.plugin_masters import get_masters_from_binary, masters_first
from output_layout import write_mod_folder
from tes5_import.base.tes5_reader import decompress, subrecords
from tes5_import.base.writer import (count_records_and_groups, pack_record, pack_string_subrecord,
                                     pack_subrecord, pack_tes4_header, pack_top_group)
from tes5_import.dialogue.morrowind_sidecar import DIALOGUE_FILES, REFS_TABLE, sidecar_dir
from tes5_import.dialogue.quest_morrowind import journal_quests, owned_quests
from tes5_import.overrides.master_index import MasterIndex
from tools.dialog.morrowind_quest_trace import records, unescape

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MOD_NAME = 'Quest Markers'
#: The mod's one plugin, mastering every converted plugin it marks quests of.
PLUGIN_NAME = 'Quest Markers.esp'
#: Reference-alias FNAM "Optional": a reference that cannot fill never stops its journal quest starting.
ALIAS_OPTIONAL = 0x2
#: TES3 condition comparisons, by their Comparison code.
_COMPARE = (operator.eq, operator.ne, operator.gt, operator.ge, operator.lt, operator.le)
#: A condition on a journal's index.
_JOURNAL_VARTYPE = 'J'
#: `Journal Q N` / `SetJournalIndex Q N` in a result script line, the id quoted or bare.
_WRITE = re.compile(r'\b(?:journal|setjournalindex)\b[, \t]+(?:"([^"]+)"|([\w\-]+))[, \t]+(\d+)',
                    re.IGNORECASE)
_RECORD_HEADER = 24
_NOT_IDENTIFIER = re.compile(r'[^A-Za-z0-9_]')


# ---------------------------------------------------------------------------
#  Reading the converted plugins, each once
# ---------------------------------------------------------------------------

class Plugin:
    """One converted plugin with TES3 dialogue: its file, masters and staged sidecar tables."""

    def __init__(self, name: str, path: Path, side: str):
        """Read the file's masters and the sidecar's INFOs, pages and references."""
        self.name, self.path, self.side = name, path, side
        self.masters = get_masters_from_binary(str(path))
        self.infos = {rec.get('FormID'): rec for rec in records(os.path.join(side, DIALOGUE_FILES[1]))}
        self.pages = {key: set(quest['stages']) for key, quest in journal_quests(side).items()}
        self.refs = _refs_table(os.path.join(side, REFS_TABLE))
        self.quests = {}

    def read_quests(self, owners: dict) -> None:
        """`self.quests`: `{journal: (owner, local FormID, QUST body)}` for each journal it writes."""
        index = MasterIndex(str(self.path))
        own = index.masters + [self.name.lower()]
        for key, (owner, local) in owners.items():
            if owner.lower() not in own:
                continue
            raw = index.record((own.index(owner.lower()) << 24) | local)
            if raw[:4] == b'QUST':
                flags = struct.unpack_from('<I', raw, 8)[0]
                self.quests[key] = (owner, local, decompress(raw[_RECORD_HEADER:], flags))


def _refs_table(path: str) -> dict:
    """`{lower TES3 id: (plugin, local FormID)}` from a sidecar's placed-reference table."""
    refs = {}
    if not os.path.isfile(path):
        return refs
    with open(path, encoding='utf-8') as handle:
        for line in handle.read().splitlines():
            ref_id, _, value = line.partition('=')
            plugin, _, formid = value.partition('|')
            if formid:
                refs[ref_id.lower()] = (plugin, int(formid, 16) & 0xFFFFFF)
    return refs


def tes3_plugin_files(out_root: Path, names: list = None) -> list:
    """`[(name, converted file, sidecar dir)]` for each plugin with TES3 dialogue, masters first.

    `names` keeps only those plugins and the ones they inherit, in that order apart from masters
    going first; None keeps every one, sorted.
    """
    found = {}
    for name, path in converted_plugin_files(out_root).items():
        side = sidecar_dir(str(path), name)
        if os.path.isfile(os.path.join(side, DIALOGUE_FILES[1])):
            found[name] = (path, side)
    masters = {name: get_masters_from_binary(str(path)) for name, (path, _side) in found.items()}
    wanted = sorted(found, key=str.lower) if names is None else [n for n in names if n in found]
    todo = list(wanted)
    while todo:
        new = [m for m in masters[todo.pop()] if m in found and m not in wanted]
        wanted += new
        todo += new
    return [(name, *found[name]) for name in masters_first(wanted, masters.get)]


def tes3_plugins(out_root: Path, names: list = None) -> list:
    """The converted plugins with TES3 dialogue (`names` only, when given), as `Plugin`, masters first."""
    return [Plugin(*row) for row in tes3_plugin_files(out_root, names)]


def built_state(out_root: Path, names: list = None) -> list:
    """`[(plugin, built after it was converted)]` for each plugin read, then `('plugins', same choice)`.

    `names` is the chosen plugins (None: every one); the choice is the same when the built
    plugin masters exactly the plugins with TES3 dialogue that the build reads for them.
    """
    path = Path(out_root) / MOD_NAME / PLUGIN_NAME
    built = path.stat().st_mtime if path.is_file() else None
    every = tes3_plugin_files(out_root)
    rows = every if names is None else tes3_plugin_files(out_root, names)
    masters = {m.lower() for m in get_masters_from_binary(str(path))} if built is not None else set()
    same = masters & {n.lower() for n, *_r in every} == {n.lower() for n, *_r in rows}
    return [(name, built is not None and max(file.stat().st_mtime, os.path.getmtime(
                os.path.join(side, DIALOGUE_FILES[1]))) <= built)
            for name, file, side in rows] + [('plugins', same)]


def chain_of(plugin: Plugin, plugins: list) -> list:
    """`plugin` and every plugin of `plugins` it inherits, transitively, in load order."""
    by_name = {p.name.lower(): p for p in plugins}
    wanted, todo = {plugin.name.lower()}, list(plugin.masters)
    while todo:
        name = todo.pop().lower()
        if name in by_name and name not in wanted:
            wanted.add(name)
            todo.extend(by_name[name].masters)
    return [p for p in plugins if p.name.lower() in wanted]


# ---------------------------------------------------------------------------
#  Who each page sends the player to
# ---------------------------------------------------------------------------

def journal_gates(rec: dict) -> dict:
    """`{lower journal id: [(comparison code, value)]}` from an INFO's journal conditions."""
    gates = {}
    for i in range(int(rec.get('ConditionCount', '0') or 0)):
        field = lambda key: rec.get(f'Condition[{i}].{key}', '')
        if field('VarType') == _JOURNAL_VARTYPE and field('Variable'):
            gates.setdefault(field('Variable').lower(), []).append(
                (int(field('Comparison') or 0), float(field('Value') or 0)))
    return gates


def journal_writes(script: str) -> dict:
    """`{lower journal id: {index}}` a result script writes, comments skipped."""
    out = {}
    for line in unescape(script or '').splitlines():
        for quoted, bare, index in _WRITE.findall(line.split(';', 1)[0]):
            out.setdefault((quoted or bare).lower(), set()).add(int(index))
    return out


def _holds(tests: list, value: int) -> bool:
    """Whether every journal test passes with the journal at `value`."""
    return all(_COMPARE[op](value, limit) for op, limit in tests)


def next_steps(infos: dict, pages: dict) -> dict:
    """`{(journal, page): {lower actor id}}`: whose line `page` opens up and moves the journal on."""
    out = {}
    for rec in infos.values():
        actor = rec.get('Actor', '').lower()
        if not actor or rec.get('InfoType') == 'Journal' or rec.get('Deleted') == '1':
            continue
        writes = journal_writes(rec.get('ResultScript', ''))
        for journal, tests in journal_gates(rec).items():
            order = sorted(pages.get(journal, ()))
            for before, page in zip([0] + order, order):
                if (page > 0 and any(w > page for w in writes.get(journal, ()))
                        and _holds(tests, page) and not _holds(tests, before)):
                    out.setdefault(journal, {}).setdefault(page, set()).add(actor)
    return out


def chain_steps(chain: list) -> dict:
    """`next_steps` over a chain's merged INFOs and pages, as `{journal: {page: (actors)}}`."""
    infos, pages = {}, {}
    for plugin in chain:
        infos.update(plugin.infos)
        for key, found in plugin.pages.items():
            pages.setdefault(key, set()).update(found)
    return {journal: {page: tuple(sorted(actors)) for page, actors in by_page.items()}
            for journal, by_page in next_steps(infos, pages).items()}


# ---------------------------------------------------------------------------
#  Writing the quests
# ---------------------------------------------------------------------------

def _alias(alias_id: int, actor: str, ref: int) -> bytes:
    """One forced-reference alias holding `ref`, laid out as vanilla's are."""
    return (pack_subrecord('ALST', struct.pack('<I', alias_id))
            + pack_string_subrecord('ALID', 'Marker_' + _NOT_IDENTIFIER.sub('_', actor))
            + pack_subrecord('FNAM', struct.pack('<I', ALIAS_OPTIONAL))
            + pack_subrecord('ALFR', struct.pack('<I', ref))
            + pack_subrecord('VTCK', struct.pack('<I', 0))
            + pack_subrecord('ALED', b''))


def with_markers(body: bytes, steps: dict, refs: dict) -> bytes:
    """`body` with an alias per actor and a target on each objective that actor is the next step of.

    `steps` is `{objective index: [actor]}`, `refs` `{actor: reference FormID}`; an actor
    with no reference is left out. None when nothing is left, or the quest already has
    aliases, which only another mod's copy could.
    """
    steps = {page: [a for a in actors if a in refs] for page, actors in steps.items()}
    actors = sorted({actor for found in steps.values() for actor in found})
    subs = subrecords(body)
    if not actors or any(tag == b'ALST' for tag, _data in subs):
        return None
    alias_of = {actor: i for i, actor in enumerate(actors)}
    out, objective = [], None
    for tag, data in subs:
        if tag == b'ANAM':
            out.append(pack_subrecord('ANAM', struct.pack('<I', len(actors))))
            out += [_alias(alias_of[actor], actor, refs[actor]) for actor in actors]
            continue
        out.append(pack_subrecord(tag.decode('ascii'), data))
        if tag == b'QOBJ':
            objective = struct.unpack_from('<H', data)[0]
        elif tag == b'NNAM' and objective is not None:
            out += [pack_subrecord('QSTA', struct.pack('<iB3x', alias_of[actor], 0))
                    for actor in steps.get(objective, ())]
    return b''.join(out)


def _slots(plugins: list) -> list:
    """The marker plugin's masters: every plugin's masters, then the plugin, in load order."""
    out = []
    for plugin in plugins:
        for master in plugin.masters + [plugin.name]:
            if master.lower() not in (m.lower() for m in out):
                out.append(master)
    return out


def _resolved_refs(chain: list, slots: list) -> dict:
    """`{actor: reference FormID in slots}` over the chain, a later plugin's row winning."""
    lowered = [slot.lower() for slot in slots]
    out = {}
    for plugin in chain:
        for actor, (owner, local) in plugin.refs.items():
            if owner.lower() in lowered:
                out[actor] = (lowered.index(owner.lower()) << 24) | local
    return out


def loaders(owner: str, plugins: list) -> list:
    """Every plugin of `plugins` that loads `owner`, itself included, in load order."""
    return [p for p in plugins if owner.lower() in (c.name.lower() for c in chain_of(p, plugins))]


def marker_quests(plugins: list, owners: dict, slots: list) -> list:
    """Every journal QUST with a marker, copied from the plugin that wins it, with its aliases added."""
    lowered = [slot.lower() for slot in slots]
    families, out = {}, []
    for journal, (owner, local) in sorted(owners.items()):
        if owner.lower() not in families:
            family = loaders(owner, plugins)
            families[owner.lower()] = (family, chain_steps(family), _resolved_refs(family, slots))
        family, steps, refs = families[owner.lower()]
        found = next((p.quests[journal] for p in reversed(family) if journal in p.quests), None)
        if journal not in steps or found is None:
            continue
        marked = with_markers(found[2], steps[journal], refs)
        if marked is not None:
            out.append(pack_record('QUST', (lowered.index(owner.lower()) << 24) | local, 0, marked))
    return out


def _stamp(path) -> tuple:
    """A file's (mtime, size): it changes whenever the file is rewritten."""
    stat = os.stat(path)
    return stat.st_mtime_ns, stat.st_size


def _marked_owners(rows: list) -> set:
    """The lower names of the plugins in `rows` (`tes3_plugin_files` rows) owning a journal with a marker."""
    plugins = [Plugin(*row) for row in rows]
    owners = owned_quests([(p.name, p.side) for p in plugins])
    marked = set()
    for owner in {o.lower() for o, _l in owners.values()}:
        steps = chain_steps(loaders(owner, plugins))
        if any(owners[journal][0].lower() == owner for journal in steps if journal in owners):
            marked.add(owner)
    return marked


#: `_marked_owners` answers by the stamps of the files read, so the GUI reads each conversion once.
_MARKED = {}


def quest_plugins(out_root: Path, names: list) -> list:
    """The plugins of `names` that own a journal with a marker, in `names` order."""
    rows = tes3_plugin_files(out_root, names)
    key = tuple((n, _stamp(path), _stamp(os.path.join(side, DIALOGUE_FILES[1]))) for n, path, side in rows)
    if key not in _MARKED:
        _MARKED[key] = _marked_owners(rows)
    return [n for n in names if n.lower() in _MARKED[key]]


def build(out_root: Path, names: list = None) -> int:
    """Write the mod folder with its one plugin over `names` (None: every plugin); how many quests it marks."""
    plugins = tes3_plugins(out_root, names)
    owners = owned_quests([(p.name, p.side) for p in plugins])
    for plugin in plugins:
        plugin.read_quests(owners)
    slots = _slots(plugins)
    quests = marker_quests(plugins, owners, slots)
    if not quests:
        print('  No converted Morrowind journal has a marker to add')
        return 0
    group = pack_top_group('QUST', b''.join(quests))
    data = pack_tes4_header(
        slots, num_records=count_records_and_groups(group), author='TESConversion', is_esm=False,
        description='Compass markers on the journal objectives of every converted Morrowind-format plugin') + group
    folder = write_mod_folder(out_root, MOD_NAME, [(PLUGIN_NAME, data)])
    print(f'Wrote {folder / PLUGIN_NAME}: {len(quests)} quest(s) marked, masters {", ".join(slots)}')
    return len(quests)


def main() -> int:
    """CLI entry point; 0 when the mod was written."""
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--output-dir', default=os.path.join(ROOT, 'output'),
                    help='The converted output folder (default: output)')
    ap.add_argument('--plugins', nargs='+', help='Only these converted plugins, in this order (default: all)')
    args = ap.parse_args()
    return 0 if build(Path(args.output_dir), args.plugins) else 1


if __name__ == '__main__':
    sys.exit(main())
