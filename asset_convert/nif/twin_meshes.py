"""Find the twin meshes a built plugin names but does not ship, and convert just those.

An import can name a twin (`_actorzone`, `_idletrap`, `_moved`, `_flight`) that only the meshes stage writes; without its mesh
a trigger box is dead, a shot arrow invisible. The import stage calls `build_new_twins`; `--build` does the same by hand. Pack the loose
result with `python -m asset_convert.sources.bsa_pack <plugin>`.

Usage:
    python -m asset_convert.nif.twin_meshes Oblivion.esm [--build]

See: docs/commentary/asset_convert_collision.md#twins-ship-with-the-import
"""

import argparse
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

from asset_convert.asset_pipeline import mesh_plan
from asset_convert.game_paths import current_namespace
from asset_convert.nif import nif_batch
from asset_convert.nif.nif_converter import convert_nif
from asset_convert.sources import output_files, source_files
from output_layout import assets_for, plugin_out_root, record_dir

#: A MODL subrecord naming a twin.
_NAMED = re.compile(rb'MODL..([ -~]{4,200}?_(?:actorzone|idletrap|moved|flight)[.]nif)\x00', re.I | re.S)

_SUFFIX = re.compile(r'_(?:actorzone|idletrap|moved|flight)(?=[.]nif$)', re.I)

_CHUNK = 1 << 26


def named_twins(esm: Path) -> set:
    """Every twin model path (lower case, forward slashes) the plugin's records name."""
    names, tail = set(), b''
    with open(esm, 'rb') as f:
        while chunk := f.read(_CHUNK):
            names |= {m.decode('latin1').lower().replace('\\', '/') for m in _NAMED.findall(tail + chunk)}
            tail = chunk[-300:]
    return names


def missing_twins(plugin: str, out: Path) -> list:
    """The twins the built plugin names that its output folder `out` lacks although it ships the mesh they copy."""
    def ships(name: str) -> bool:
        return output_files.exists(str(out / 'meshes' / name))
    return sorted(n for n in named_twins(out / plugin) if not ships(n) and ships(_SUFFIX.sub('', n)))


def build_new_twins(plugin: str, export_dir: str, out_root: str) -> bool:
    """Convert, loose, the twins a fresh import names and the shipped meshes lack; True when none is left missing."""
    out = Path(plugin_out_root(out_root, plugin, export_dir))
    twins = missing_twins(plugin, out)
    if not twins:
        return True
    print('  %d twin mesh(es) not shipped yet, converting them' % len(twins))
    rec = record_dir(export_dir, plugin)
    nif_batch.activate_plugin(str(rec / 'x.nif'))
    src = Path(assets_for(rec)) / 'meshes'
    plan = mesh_plan(export_dir, plugin)
    failed = 0
    with tempfile.TemporaryDirectory() as work:
        for twin in twins:
            key = twin.removeprefix(current_namespace().lower() + '/')
            error = _convert_twin(src, _SUFFIX.sub('', key), Path(work) / key, plan)
            if not error:
                dest = out / 'meshes' / twin
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(Path(work) / key, dest)
            failed += bool(error)
            print('    %s %s' % ('FAILED (%s)' % error if error else 'built', twin))
    return not failed


def _convert_twin(src: Path, source: str, twin: Path, plan: dict) -> str:
    """Convert `source` beside `twin`; the reason the twin does not exist afterwards, or ''."""
    if not source_files.exists(str(src / source)):
        return 'no source mesh'
    result = convert_nif(str(src / source), str(twin.parent / os.path.basename(source)),
                         src_meshes_dir=str(src), wearable_plan=plan)
    if result.get('error'):
        return str(result['error'])
    return '' if twin.exists() else 'the converter wrote no twin'


def main() -> int:
    """List, and with --build convert, the missing twins of one plugin."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('plugin', help='plugin filename under output/ (e.g. Oblivion.esm)')
    parser.add_argument('--build', action='store_true', help='convert the missing twins into output/')
    args = parser.parse_args()
    if args.build:
        return 0 if build_new_twins(args.plugin, 'export', 'output') else 1
    twins = missing_twins(args.plugin, Path(plugin_out_root('output', args.plugin, 'export')))
    print('%s: %d missing twin mesh(es)' % (args.plugin, len(twins)))
    print('\n'.join('  ' + t for t in twins))
    return 1 if twins else 0


if __name__ == '__main__':
    sys.exit(main())
