"""Install rebuilt output/ mods into Vortex, exactly as Install & play's Vortex button does.

After a build, every rebuilt mod goes into Vortex's staging folder (hardlinked, or copied across drives)
and Vortex then deploys it. A runtime DLL newer than output/TESRuntime's copy is packaged into
output/TESRuntime first (tools/release/package_runtime_dll.py) and installed with the rest. An update
to a mod Vortex already lists installs with Vortex open; only a mod new to Vortex needs it closed.

Usage:
    python -m tools.release.vortex_install EnderalGameSelect --game enderal   # into Enderal's staging folder
    python -m tools.release.vortex_install FalloutNV.esm Fallout3.esm   # those mods (+ TESRuntime if stale)
    python -m tools.release.vortex_install --updates                   # every mod Install & play marks "update"

See: docs/commentary/core_gui.md#vortex-staging
"""

import argparse
import filecmp
import subprocess
import sys
from pathlib import Path

from core.gui import enderal_nehrim, install, lod_share
from core.gui import install_mods as mods
from core.gui.config import load_config
from core.gui.destinations import DESTINATIONS, SKYRIM, by_key, enderal_data, installs_into
from core.gui.install_view import status_of
from core.subprocess_flags import POPEN_FLAGS
from output_layout import configured_output

REPO = Path(__file__).resolve().parents[2]
#: The runtime DLL a build writes, and the mod folder it ships in.
BUILT_DLL = REPO / "tes_runtime" / "dist" / "LegacyRuntime.dll"
RUNTIME_MOD = "TESRuntime"


def runtime_stale(out_root: Path) -> bool:
    """Whether the built LegacyRuntime.dll differs from the one output/TESRuntime ships."""
    shipped = out_root / RUNTIME_MOD / "SKSE" / "Plugins" / BUILT_DLL.name
    return BUILT_DLL.is_file() and not (shipped.is_file() and filecmp.cmp(BUILT_DLL, shipped, shallow=False))


def package_runtime() -> None:
    """Run the runtime packager into output/TESRuntime; stops on its failure."""
    done = subprocess.run([sys.executable, str(REPO / "tools" / "release" / "package_runtime_dll.py")],
                          cwd=REPO, **POPEN_FLAGS)
    if done.returncode:
        sys.exit(f"package_runtime_dll.py failed ({done.returncode})")


def chosen_mods(everything: list, names: list, updates: bool, staging: str) -> list:
    """The mods to install: those named, or every one whose staged copy is out of date."""
    if updates:
        return [m for m in everything if status_of(m, mods.summary(m), "vortex", staging) == "update"]
    unknown = set(names) - {m.name for m in everything}
    if unknown:
        sys.exit(f"not an output/ mod: {', '.join(sorted(unknown))}")
    return [m for m in everything if m.name in names]


def main() -> int:
    """Package a stale runtime, then stage the chosen mods and list new ones in Vortex."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mods", nargs="*", help="output/ mod folder names (FalloutNV.esm, TESRuntime, ...)")
    ap.add_argument("--updates", action="store_true", help="every mod Install & play marks as needing an update")
    ap.add_argument("--game", choices=[d.key for d in DESTINATIONS], default=SKYRIM.key, help="the game to install into")
    args = ap.parse_args()
    game = by_key(args.game)
    if not args.mods and not args.updates:
        ap.error("name the mods, or pass --updates")
    cfg = load_config()
    out_root = configured_output(cfg.get("outputDir", ""))
    staging = install.vortex_staging(cfg.get(game.staging_key, ""), game.vortex)
    if not staging:
        sys.exit(f"Vortex's staging folder for {game.label} was not found")
    names = list(args.mods)
    if runtime_stale(out_root):
        package_runtime()
        names.append(RUNTIME_MOD)
    everything = [enderal_nehrim.for_game(m, game) for m in mods.list_mods(out_root) if installs_into(m.name, game)]
    here = {m.name for m in everything if m.name in names or Path(staging, m.name).is_dir()}
    everything = lod_share.share(everything, here, game)
    chosen = chosen_mods(everything, names, args.updates, staging)
    for mod in chosen:
        enderal_nehrim.refresh(mod, print)
        if mod.extra and install.read_marker(staging, mod.extra.name):
            print(f"DEPRECATED: {mod.extra.name} was a mod of its own; it is part of {mod.name} now")
            data = install.vortex_data_dir(enderal_data(cfg), game.vortex)
            print(install.vortex_uninstall(install.find_vortex(), staging, data, mod.extra.name, print, game.vortex))
    wanted = [(m, mods.files(m)) for m in chosen]
    for mod, entries in wanted:
        mods.save_summary(mod, entries)
    new = install.vortex_install(install.find_vortex(), staging, wanted, [m.name for m in everything], out_root, print,
                                 game.vortex)
    print(f"Installed {', '.join(m.name for m in chosen) or 'nothing'} into {staging}"
          + (f"; listed new in Vortex: {', '.join(new)}" if new else ""))
    print("Open Vortex and deploy to put the new files in the game.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
