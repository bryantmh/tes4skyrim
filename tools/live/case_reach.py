"""Which E2E cases a rebuilt plugin's changes reach, from authored links only.

`snapshot -f P` keeps P's output plugin and its scripts' models before a change; after the build, `map -f P`
diffs the output against them and lists every case the change reaches, each with the command that proves it, in
`temp/case_reach/<P>.json`. Each case folder names the plugin it plays in `plugin.txt`.

A TES4-format case drives the quests its own steps read or set. A quest reaches its QUST, the topics and infos
under it, every record whose conditions name it, the scripts on all of those (alias scripts included), the records
those scripts' properties bind and their scripts. Scripts are compared function by function (`psc_units`): a
changed function reaches the scripts that call it, transitively, and the children that inherit it.
A Morrowind-format plugin has no QUST (journal and dialogue run in the runtime): all its folders' cases are reached.

The output is shared: the list holds what every session changed since the snapshot. Each case comes with the quest,
records and scripts that put it there; a session runs only those its own change can affect.

See: docs/plans/e2e_blast_radius_and_proof.md#3-run-exactly-the-cases-a-change-reaches
"""
import argparse
import datetime
import json
import os
import re
import shutil
import struct
from collections import defaultdict
from functools import lru_cache
from dataclasses import dataclass, field
from pathlib import Path

from output_layout import DEFAULT_EXPORT, DEFAULT_OUTPUT, plugin_esm, plugin_out_root
from tes5_import.base.tes5_reader import header_end, masters, subrecords, walk, zstr
from tools.dialog.quest_walkthrough import parse_qust_alias_scripts, parse_vmad
from tools.esm import esm_diff
from tools.live import case_ledger
from tools.script import psc_semantic_diff, psc_units

#: Where snapshots and reach lists are kept.
REACH_DIR = os.path.join(case_ledger.REPO, 'temp', 'case_reach')
#: A case step naming a quest: the stage and journal functions of both script languages.
QUEST_WORD = re.compile(r'\b(?:GetStageDone|GetStage|SetStage|GetQuestRunning|GetQuestCompleted|StartQuest|'
                        r'StopQuest|CompleteQuest|Journal|GetJournalIndex|SetJournalIndex)\s+"?(\w+)', re.I)
#: How many records and scripts a reached case names as its reason.
NAMED = 4
#: GRUP type holding a topic's INFOs; its label is the DIAL's FormID.
GRP_TOPIC_CHILDREN = 7
#: The snapshot's script units, beside its copy of the plugin.
UNITS_FILE = 'script_units.json.zip'


@dataclass
class Links:
    """The authored links of one converted plugin."""

    names: list
    quests: dict = field(default_factory=dict)
    members: dict = field(default_factory=lambda: defaultdict(set))
    conditioned: dict = field(default_factory=lambda: defaultdict(set))
    scripts: dict = field(default_factory=lambda: defaultdict(set))
    bound: dict = field(default_factory=lambda: defaultdict(set))


def output_plugin(plugin: str) -> str:
    """The converted file of `plugin` in output/."""
    return str(plugin_esm(DEFAULT_OUTPUT, plugin, DEFAULT_EXPORT))


def file_list(path: str, plugin: str) -> list:
    """The files a plugin's FormIDs name by index byte: its masters, then itself, lowercase."""
    with open(path, 'rb') as f:
        head = f.read(24)
        size = struct.unpack_from('<I', head, 4)[0] if len(head) == 24 else 0
        return masters(head + f.read(size)) + [plugin.lower()]


def snapshot_dir(plugin: str) -> str:
    """The folder holding `plugin`'s snapshot."""
    return os.path.join(REACH_DIR, plugin)


def reach_path(plugin: str) -> str:
    """The reach list of `plugin`'s last `map`."""
    return os.path.join(REACH_DIR, plugin + '.json')


def script_units(plugin: str) -> dict:
    """`psc_units.scan` of `plugin`'s converted scripts; {} when it has none."""
    return psc_units.scan(plugin_out_root(DEFAULT_OUTPUT, plugin, DEFAULT_EXPORT) / 'scripts' / 'source')


def snapshot(plugin: str) -> None:
    """Keeps `plugin`'s output plugin and script units as the before of the next `map`."""
    folder = snapshot_dir(plugin)
    os.makedirs(folder, exist_ok=True)
    shutil.copyfile(output_plugin(plugin), os.path.join(folder, plugin))
    psc_semantic_diff.write_models(Path(folder) / UNITS_FILE, {'plugin': plugin, 'units': script_units(plugin)})
    print('snapshot of %s in %s' % (plugin, folder))


def changes(plugin: str) -> tuple:
    """(FormIDs changed, functions changed, scripts that run changed code) of rebuilt `plugin` against its snapshot."""
    folder = snapshot_dir(plugin)
    before = os.path.join(folder, plugin)
    if not os.path.isfile(before) or not os.path.isfile(os.path.join(folder, UNITS_FILE)):
        raise SystemExit('no snapshot of %s: run `case_reach snapshot -f %s` before the change' % (plugin, plugin))
    fids = esm_diff.changed_records(before, str(output_plugin(plugin)))
    old, new = psc_semantic_diff.read_models(Path(folder) / UNITS_FILE)['units'], script_units(plugin)
    changed = psc_units.changed_units(old, new)
    missing = missing_scripts(read_links(before), old, new)
    if missing:
        print('The snapshot was taken while its scripts were being built (%d its records use are missing): only the %d '
              'scripts it holds are compared.' % (len(missing), len(old)))
        changed = {(script, unit) for script, unit in changed if script in old}
    return fids, changed, psc_units.reached_scripts(new, changed)


def missing_scripts(links: Links, old: dict, new: dict) -> set:
    """Scripts the snapshot's records use (`links`) that its units `old` lack and the rebuilt ones `new` have."""
    return {name for names in links.scripts.values() for name in names if name not in old and name in new}


def vmad_links(links: Links, fid: int, sig: bytes, data: bytes) -> None:
    """Notes the scripts one VMAD attaches to `fid` (a quest's alias scripts too) and the records they bind."""
    try:
        scripts, tail = parse_vmad(data)
        if sig == b'QUST':
            scripts = scripts + parse_qust_alias_scripts(tail)
    except (ValueError, struct.error, IndexError):
        return
    for name, props in scripts:
        links.scripts[fid].add(name.lower())
        for kind, value in props.values():
            links.bound[fid].update(value if kind == 'obj[]' else [value] if kind == 'obj' else [])


def record_links(links: Links, record, stack) -> None:
    """Notes one record's quest, topic, condition and script links."""
    subs = subrecords(record.body)
    for tag, data in subs:
        if tag == b'VMAD':
            vmad_links(links, record.form_id, record.sig, data)
        elif tag == b'CTDA' and len(data) >= 20:
            for target in struct.unpack_from('<II', data, 12):
                links.conditioned[target].add(record.form_id)
    if record.sig == b'QUST':
        edid = zstr(dict(subs).get(b'EDID', b''))
        links.quests[edid.lower()] = record.form_id
    elif record.sig == b'DIAL' and len(dict(subs).get(b'QNAM', b'')) == 4:
        links.members[struct.unpack('<I', dict(subs)[b'QNAM'])[0]].add(record.form_id)
    elif record.sig == b'INFO':
        topic = stack.of_type(GRP_TOPIC_CHILDREN)
        if topic is not None:
            links.members[topic.label_fid].add(record.form_id)


@lru_cache(maxsize=None)
def read_links(path: str) -> Links:
    """The authored links of the converted plugin at `path`, read once per run."""
    with open(path, 'rb') as f:
        raw = f.read()
    links = Links(names=masters(raw[:header_end(raw)]) + [os.path.basename(path).lower()])
    for record, stack in walk(raw):
        if record.sig in (b'QUST', b'DIAL', b'INFO') or b'VMAD' in record.body or b'CTDA' in record.body:
            record_links(links, record, stack)
    return links


def closure(links: Links, quest: int) -> tuple:
    """(FormIDs, script names) one quest reaches."""
    fids = {quest} | links.conditioned.get(quest, set())
    for member in list(links.members.get(quest, ())):
        fids |= {member} | links.members.get(member, set())
    fids |= {b for fid in list(fids) for b in links.bound.get(fid, ())}
    return fids, {s for fid in fids for s in links.scripts.get(fid, ())}


def translated(fids: set, source: list, target: list) -> set:
    """`fids` of a plugin whose file list (masters, then itself) is `source`, as FormIDs of one listing `target`."""
    out = set()
    for fid in fids:
        owner = source[min(fid >> 24, len(source) - 1)]
        if owner in target:
            out.add(target.index(owner) << 24 | fid & 0xFFFFFF)
    return out


def folder_plugin(folder: str) -> str:
    """The plugin a case folder plays, from its `plugin.txt`."""
    with open(os.path.join(folder, 'plugin.txt'), encoding='utf-8') as f:
        return f.read().strip()


def reason(quest: str, fids: set, scripts: set) -> str:
    """Why a case is reached: its `quest` and the first changed records and scripts the quest reaches."""
    named = ['%08X' % fid for fid in sorted(fids)[:NAMED]] + sorted(scripts)[:NAMED]
    return '%s: %d changed records, %d scripts running changed code (%s)' % (quest, len(fids), len(scripts), ', '.join(named))


def folder_reach(folder: str, plugin: str, fids: set, scripts: set, source: list) -> list:
    """(case, why) of `folder` for each a change of `plugin` (`fids` named in file list `source`, `scripts`) reaches.

    None for a folder playing a plugin that is not built (Skyrim.esm).
    """
    played = folder_plugin(folder)
    if not os.path.isfile(output_plugin(played)) or plugin.lower() not in file_list(output_plugin(played), played):
        return []
    links = read_links(output_plugin(played))
    cases = case_ledger.case_texts(folder)
    if not links.quests:
        return [(name, 'a Morrowind-format plugin: every case of its folders') for name, _file, _text in cases]
    mine = translated(fids, source, links.names)
    reached = []
    for name, _file, text in cases:
        for quest in {m.group(1).lower() for m in QUEST_WORD.finditer(text)} & links.quests.keys():
            got, names = closure(links, links.quests[quest])
            if got & mine or names & scripts:
                reached.append((name, reason(quest, got & mine, names & scripts)))
                break
    return reached


def command(folder: str, case: str) -> str:
    """The run that proves one reached case."""
    return ('python -m tools.live.test_instance --instance N --token T %s --cases %s --from %s --to %s --fast'
            % (case_ledger.case_tool(os.path.join(case_ledger.REPO, folder)), folder, case, case))


def map_reach(plugin: str) -> dict:
    """Diffs `plugin` against its snapshot, writes and returns the cases the change reaches."""
    fids, functions, scripts = changes(plugin)
    before = os.path.join(snapshot_dir(plugin), plugin)
    source = file_list(before, plugin)
    found = []
    for folder in case_ledger.case_folders():
        rel = os.path.relpath(folder, case_ledger.REPO).replace('\\', '/')
        found += [{'folder': rel, 'case': case, 'why': why, 'run': command(rel, case)}
                  for case, why in folder_reach(folder, plugin, fids, scripts, source)]
    reach = {'plugin': plugin, 'at': datetime.datetime.now().isoformat(timespec='seconds'),
             'since': datetime.datetime.fromtimestamp(os.path.getmtime(before)).isoformat(' ', 'minutes'),
             'new_masters': file_list(output_plugin(plugin), plugin) != source, 'changed_records': len(fids), 'changed_functions': sorted('%s.%s' % pair for pair in functions),
             'scripts_running_changed_code': len(scripts), 'cases': found}
    with open(reach_path(plugin), 'w', encoding='utf-8') as f:
        json.dump(reach, f, indent=1)
    return reach


def main() -> int:
    """Command-line entry point."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('cmd', choices=('snapshot', 'map'))
    parser.add_argument('-f', '--plugin', required=True, help='the plugin file name, e.g. Oblivion.esm')
    args = parser.parse_args()
    if args.cmd == 'snapshot':
        snapshot(args.plugin)
        return 0
    reach = map_reach(args.plugin)
    print('%s: %d records and %d functions changed, %d scripts run changed code; %d cases reached (%s)'
          % (args.plugin, reach['changed_records'], len(reach['changed_functions']),
             reach['scripts_running_changed_code'], len(reach['cases']), reach_path(args.plugin)))
    print('This is what EVERY session changed since %s. Run only the cases your own change can affect; for the rest your '
          'reply says "UNRELATED CASES: %s -- <why>".' % (reach['since'], args.plugin))
    if reach['new_masters']:
        print('The plugin has other masters than then, so its FormIDs moved and nearly every record counts as changed.')
    for item in reach['cases']:
        print('  %s\n    why: %s' % (item['run'], item['why']))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
