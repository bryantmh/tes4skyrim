"""Run the data audits on a converted plugin and fail on anything its saved baseline does not have.

The baseline holds each audit's findings per kind, so known faults stay visible and a new one fails.
See: docs/plans/converter_confidence.md#audits

Usage:
  python -m tools.validate.import_gate Oblivion.esm [Nehrim.esm ...]            # exit 1 on anything new
  python -m tools.validate.import_gate Oblivion.esm --accept                    # save today's findings
  python -m tools.validate.import_gate Oblivion.esm --output-dir <folder>       # a copy, as <folder>/<plugin>/<plugin>
"""
import argparse
import json
import re
import subprocess
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from core.subprocess_flags import POPEN_FLAGS

ROOT = Path(__file__).resolve().parents[2]
BASELINE = Path(__file__).with_name('import_baseline.json')

#: audit -> (module, arguments before the plugin, whether it reads --output-dir, regex of (kind, count) in its report)
AUDITS = {
    'load': ('tools.validate.plugin_load_audit', [], True, r'^    ([\w-]+): (\d+)   e\.g\.'),
    'reference': ('tools.validate.dangling_ref_check', [], True, r'^    (\w+\.\w+) -> .*? x(\d+)'),
    'mesh': ('tools.audit.missing_mesh_refs', ['--plugin'], False, r'^placements whose (MESH FILE IS ABSENT) *: (\d+)'),
    'dialogue': ('tools.engine_compare.compare', ['-f'], False, r'^    (.+?) x(\d+)   e\.g\.'),
    'script': ('tools.validate.wiring_audit', ['--no-coverage', '-f'], False, r'^\| `([\w-]+)` \| (\d+) \| \d+ \|$'),
}


#: The finding of an audit that did not finish; never part of a baseline.
CRASHED = 'DID NOT RUN'


def run(audit: str, plugin: str, output_dir: str) -> Counter:
    """{'audit kind': findings} of one audit on one plugin; an audit that crashed is a finding itself."""
    module, before, takes_dir, pattern = AUDITS[audit]
    if output_dir and not takes_dir:
        return Counter()
    command = [sys.executable, '-m', module, *before, plugin, *(['--output-dir', output_dir] if output_dir else [])]
    done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='replace',
                          **POPEN_FLAGS)
    if 'Traceback' in done.stderr or 'NOT BUILT' in done.stdout or not done.stdout.strip():
        print(f'{plugin}: the {audit} audit did not run:', (done.stderr or done.stdout)[-1500:], sep='\n')
        return Counter({f'{audit} {CRASHED}': 1})
    found = Counter()
    for kind, count in re.findall(pattern, done.stdout, re.M):
        found[f'{audit} {kind}'] += int(count)
    return +found


def findings(plugin: str, output_dir: str = '') -> Counter:
    """Every audit's findings on one plugin, the audits run side by side."""
    with ThreadPoolExecutor(len(AUDITS)) as pool:
        return sum(pool.map(lambda audit: run(audit, plugin, output_dir), AUDITS), Counter())


def new_findings(found: dict, known: dict) -> dict:
    """{kind: (known, found)} of each kind that grew."""
    return {kind: (known.get(kind, 0), n) for kind, n in sorted(found.items()) if n > known.get(kind, 0)}


def main() -> int:
    """Check each plugin against the baseline, or save its findings as the baseline."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('plugins', nargs='+', help='plugin names, e.g. Oblivion.esm')
    parser.add_argument('--accept', action='store_true', help='save what is found as the baseline')
    parser.add_argument('--output-dir', default='', help='read the plugin here; only the file audits run')
    args = parser.parse_args()
    baseline = json.loads(BASELINE.read_text('utf-8')) if BASELINE.exists() else {}
    failed = False
    for plugin in args.plugins:
        found = findings(plugin, args.output_dir)
        grown = new_findings(found, baseline.get(plugin, {}))
        for kind, (known, count) in grown.items():
            print(f'{plugin}: {"accepted" if args.accept else "NEW"}: {kind}: {known} -> {count}')
        if not grown:
            print(f'{plugin}: nothing new ({sum(found.values())} known findings)')
        failed |= bool(grown)
        baseline[plugin] = dict(sorted(found.items()))
        if any(CRASHED in kind for kind in found):
            return 1
    if args.accept:
        BASELINE.write_text(json.dumps(baseline, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    return int(failed and not args.accept)


if __name__ == '__main__':
    sys.exit(main())
