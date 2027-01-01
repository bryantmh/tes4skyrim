"""Runs every script block of a source plugin in the source engine's script runner and beside it the converted script.

Lists the blocks whose effects or variables differ. Nothing in the game runs, so the same seeds give the same answer.
See: docs/plans/converter_confidence.md#commands
"""
import argparse
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from asset_convert.sources import output_files
from core.worker_budget import worker_count
from script_convert.constants import papyrus_script_name
from tools.engine_compare.build import HOSTS, ROOT
from tools.engine_compare.command_rules import NotModeled
from tools.engine_compare.commands import EVENTS, Comparer, Converted
from tools.engine_compare.games import game_of
from tools.engine_compare.papyrus import Stuck, read_pex
from tools.engine_compare.people import SCRIPTED, Source, number
from tools.engine_compare.scripts import FORM_TYPES, Library, blocks_of

#: The form and the EditorID of a record of an export.
_NAMED = re.compile(r'^FormID=([0-9A-Fa-f]+)\nEditorID=(.+)$', re.M)


def script_loader(scripts: Path):
    """A function that gives a compiled script of a folder by its lower-case name, None when there is none."""
    files = {name.rpartition('\\')[2][:-4]: source for name, source in output_files.files_under(scripts, '.pex').items()}
    read = {}

    def load(name: str):
        """Read a script the first time it is asked for."""
        if name not in read:
            read[name] = read_pex(output_files.read_source(files[name])) if name in files else None
        return read[name]
    return load


def form_ids(export: Path) -> dict:
    """{EditorID: FormID} of every record of an export."""
    found = {}
    for path in export.glob('*.txt'):
        found |= {name.strip(): int(form, 16) for form, name in _NAMED.findall(path.read_text('utf-8', 'replace'))}
    return found


def converted_scripts(library: Library, source: Source, scripts: Path) -> Converted:
    """The converted scripts, with what the comparison has to know about the plugin's forms."""
    kinds = {value: sig for sig, value in FORM_TYPES.items()}
    called = {fid: papyrus_script_name(script.edid).lower() for fid, script in library.scripts.items()}
    bases = {called[number(record, 'SCRI')]: kind for kind in SCRIPTED for record in source.records(kind)
             if number(record, 'SCRI') in called}
    return Converted(script_loader(scripts), form_ids(source.folder), {form: kinds[kind] for form, kind in library.types.items()},
                     {form: called[script] for form, script in library.owners.items() if script in called}, bases)


def compare_block(comparer: Comparer, script, block: int, seeds: int) -> list:
    """What each situation showed for one block: a Result, or why the run is not modeled."""
    found = []
    for seed in range(seeds):
        try:
            found.append(comparer.compare(script, block, seed))
        except (NotModeled, Stuck, RuntimeError) as error:
            found.append(f'{type(error).__name__}: {error}'[:120])
    return found


def main() -> None:
    """Compare a plugin's scripts and print the totals, the unmodeled commands and each block that differs."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('-f', '--file', required=True, help='plugin name, e.g. Oblivion.esm')
    parser.add_argument('--source', type=Path, required=True, help='the source game\'s own copy of that plugin')
    parser.add_argument('--seeds', type=int, default=5, help='situations tried for each block')
    parser.add_argument('--script', nargs='+', help='only these source scripts')
    args = parser.parse_args()
    export = ROOT / 'export' / args.file
    if game_of(export).host != 'oblivion' or not all(path.exists() for path in HOSTS['oblivion_scripts'][3]):
        print(f'{args.file} is not compared: only Oblivion\'s script runner is built, from the decomps in references/')
        return
    source = Source(export)
    library = Library(args.source, source)
    converted = converted_scripts(library, source, ROOT / 'output' / args.file / 'scripts')
    comparer = Comparer(library, converted, game_of(export).names)
    jobs = [(script, block) for script in library.scripts.values() if not args.script or script.edid in args.script
            for block in sorted(blocks_of(script) & EVENTS.keys()) if converted.has(script.edid, EVENTS[block])]
    with ThreadPoolExecutor(worker_count()) as pool:
        rows = list(pool.map(lambda job: (*job, compare_block(comparer, *job, args.seeds)), jobs))
    ran = [result for _, _, results in rows for result in results if not isinstance(result, str)]
    skipped = Counter(result for _, _, results in rows for result in results if isinstance(result, str))
    print(f'blocks {len(rows)}, runs {len(ran)}, the same {sum(not any(r) for r in ran)}, not modeled {skipped.total()}')
    for why, count in skipped.most_common(20):
        print(f'    {count} {why}')
    for script, block, results in rows:
        wrong = [r for r in results if not isinstance(r, str) and any(r)]
        if wrong:
            print(f'{script.edid} {EVENTS[block]} x{len(wrong)}: lost {list(wrong[0].lost)}, added {list(wrong[0].added)}, '
                  f'variables {wrong[0].variables}')


if __name__ == '__main__':
    main()
