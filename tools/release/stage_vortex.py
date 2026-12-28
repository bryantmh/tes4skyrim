"""Stage rebuilt output mods into Vortex's staging folder, as Install & play does.

    python -m tools.release.stage_vortex "Tamriel Rebuilt 25.08.12" TESRuntime

Each name is an output/ mod folder. Files are hardlinked (or copied across drives) and each mod's summary is
saved, so Install & play sees it as installed. Vortex is told about the mods only while it is closed (its
command line refuses otherwise); with Vortex open the files are staged and Vortex still has to deploy them.
See: docs/reference/python_tools.md#stage-vortex
"""

import argparse
import sys
from pathlib import Path

from core.gui import install, install_mods as mods, lod_share
from core.gui.destinations import SKYRIM
from output_layout import DEFAULT_OUTPUT


def main() -> int:
    """Stages each named mod; 1 when a name is not an output mod or Vortex has no staging folder."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('mods', nargs='+', help='output/ mod folder names')
    ap.add_argument('--output-dir', default=str(DEFAULT_OUTPUT), help='the output root')
    args = ap.parse_args()
    known = {m.name.lower(): m for m in mods.list_mods(args.output_dir)}
    missing = [n for n in args.mods if n.lower() not in known]
    staging = install.vortex_staging('')
    if missing or not staging:
        print('not an output mod: %s' % missing if missing else 'Vortex has no staging folder')
        return 1
    here = {m.name for n, m in known.items() if n in map(str.lower, args.mods) or Path(staging, m.name).is_dir()}
    known = {m.name.lower(): m for m in lod_share.share(list(known.values()), here, SKYRIM)}
    wanted = [(known[n.lower()], mods.files(known[n.lower()])) for n in args.mods]
    for mod, entries in wanted:
        mods.save_summary(mod, entries)
    install.install_all(staging, wanted, args.output_dir, print)
    exe = install.find_vortex()
    if install.running('Vortex.exe'):
        print('Vortex is open: the files are staged; Vortex must deploy them')
    elif exe and install.vortex_owns(staging):
        install.vortex_register(exe, [m.name for m, _e in wanted], print)
    return 0


if __name__ == '__main__':
    sys.exit(main())
