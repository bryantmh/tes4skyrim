"""Package the converter's SKSE DLLs as one distributable mod.

A DLL is not a plugin asset: one copy serves every converted mod, so they
ship together rather than beside any plugin's meshes. Each converted mod
contributes only its own data -- the animation cache fragment under
SKSE/Plugins/CreatureRuntime/animation, the FO3/FNV guns/bodyparts sidecars
under SKSE/Plugins/FalloutRuntime, the crime sidecar under
SKSE/Plugins/TESRuntime, and a Morrowind plugin's dialogue under
SKSE/Plugins/MorrowindRuntime -- which these DLLs read at load.

TESRuntime also carries the MCM page for LegacyRuntime.ini, LegacyRuntime.esp
(make_runtime_mcm.py); a Skyrim without SkyUI runs on the ini alone.

It is written as a mod folder, output/<name>/, rooted as a Data folder, so
Install & play installs it exactly like any converted plugin (and zips it on
demand for a manual install).

MorrowindRuntime's menus -- the dialogue window, the stats window and the
level-up dialog -- are composed here in the `menuStyle` the config chooses
(`--menu-style` overrides it) and go straight into the mod folder: Morrowind's
art is Bethesda's, so the repo never holds a built copy. A forced Morrowind
style with no registered install skips the menus and the rest still packages.
So is the ONE class and birthsign table every game's menus share, from the
exported game the config's `chargenSource` names.
See: docs/commentary/morrowind_runtime.md#menu-styles
See: docs/commentary/morrowind_runtime.md#chargen-menus

Usage:
  python tools/release/package_runtime_dll.py   # -> output/TESRuntime/
  python tools/release/package_runtime_dll.py --output-dir PATH
  python tools/release/package_runtime_dll.py --mod HavokWorldSize   # standalone
  python tools/release/package_runtime_dll.py --mod CreatureRuntime  # standalone
"""

import argparse
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(SCRIPT_DIR))

from asset_convert.ui.menu_art import (ICON_SETS, MENU_ICONS_KEY, MENU_STYLE_KEY,
                                       STYLES, effect_icons, fallout_tint, menu_art, resolve)
from asset_convert.ui.menu_art_fallout import TINTS
from asset_convert.ui.morrowind_menu_art import MissingArtError
from asset_convert.ui.item_glyphs import glyphs
from asset_convert.ui.item_icons import (GLYPH_MOVIE, SCRIPT_MOVIE, icon_movie,
                                         icon_movie_path, script_movie)
from asset_convert.ui.scope_falloutnv import HOST_MOVIE as SCOPE_HOST_MOVIE, host_movie as scope_host_movie
from asset_convert.ui.skyrim_skills import SKILL_TABLE, skill_table_text
from output_layout import DATA_ROOT, FINISHED_DIR_NAME, write_mod_folder
from core import settings_file
from core.chargen_source import CHARGEN_SOURCE_KEY, SHARED_CHARGEN, shared_lines
from tools.generators.gen_morrowind_chargen_swf import (BIRTH_MOVIE, CLASS_MOVIE,
                                                        birth_window, class_window)
from tools.generators.gen_fallout_karma_swf import MOVIE as KARMA_MOVIE, karma_images, karma_notice_movie
from tools.generators.gen_fallout_rads_swf import MOVIE as RADS_MOVIE, rads_art, rads_meter_movie
from tools.generators.gen_fallout_terminal_swf import MOVIE as TERMINAL_MOVIE, terminal_movie
from tools.generators.gen_morrowind_menu_swf import dialogue_window, persuasion_window
from tools.generators.gen_morrowind_repair_swf import REPAIR_MOVIE, repair_window
from tools.generators.gen_morrowind_spellmaking_swf import SPELLMAKING_MOVIE, spellmaking_window
from tools.generators.gen_rope_prompt_swf import MOVIE as ROPE_MOVIE, rope_prompt_movie
from tools.release.make_runtime_mcm import mcm_files
from tools.release.more_perks import config_files
from tools.release.runtime_files import DIALOGUE_MENU, DIST_DIR, MOD_NAME, MODS, PERSUASION_MENU
from tools.generators.gen_morrowind_stats_swf import (BUTTON_MOVIE,
                                                      LEVELUP_MOVIE,
                                                      STATS_MOVIE,
                                                      levelup_dialog,
                                                      perks_button,
                                                      stats_window)

#: Where the pipeline's exports and the source registry live.
EXPORT_ROOT = DATA_ROOT / "export"

#: The per-install settings the GUI writes; its `menuStyle` picks the menus' look.
CONFIG_FILE = settings_file.SETTINGS_FILE

#: MorrowindRuntime's menus as the game loads them, each with the function that composes it.
MENUS = ((DIALOGUE_MENU, dialogue_window),
         (PERSUASION_MENU, persuasion_window),
         (Path("Interface") / STATS_MOVIE, stats_window),
         (Path("Interface") / LEVELUP_MOVIE, levelup_dialog),
         (Path("Interface") / BUTTON_MOVIE, perks_button),
         (Path("Interface") / REPAIR_MOVIE, repair_window),
         (Path("Interface") / SPELLMAKING_MOVIE, spellmaking_window),
         (Path("Interface") / CLASS_MOVIE, class_window))

#: The birthsign menu, which also carries the shared table's effect icons.
BIRTH_MENU = Path("Interface") / BIRTH_MOVIE


def configured(key: str):
    """The config's value for `key`; None when unset or unreadable."""
    return settings_file.load(CONFIG_FILE).get(key)


def configured_choice() -> tuple:
    """The config's `(menuStyle, menuIcons)`; None for either left unset."""
    return configured(MENU_STYLE_KEY), configured(MENU_ICONS_KEY)


def chargen_table(export_root: Path, chosen=None) -> list:
    """The shared class and birthsign table as `[(archive path, bytes)]`, from
    the game `chosen` (the config's chargenSource when None); [] with no game.

    See: docs/commentary/morrowind_runtime.md#chargen-menus
    """
    source, lines, _icons = shared_lines(export_root, chosen or configured(CHARGEN_SOURCE_KEY))
    if not lines:
        print("  - class and birthsign table (no exported game has either, skipped)")
        return []
    print(f"  classes and birthsigns: {source}")
    return [(SHARED_CHARGEN, ('\n'.join(lines) + '\n').encode('utf-8'))]


def morrowind_menus(export_root: Path, choice: tuple = (None, None), chargen=None) -> "list | None":
    """Every Morrowind menu movie as `(archive path, bytes)`, in `choice`'s
    look and icons, and the Skyrim skill table the stats window names them by.
    The birthsign icons come from the game `chargen` (as `chargen_table`).

    None when a Morrowind look finds no install holding its art, so the
    caller skips the menus instead of failing.
    See: docs/commentary/morrowind_runtime.md#menu-styles
    """
    icons = effect_icons(export_root, shared_lines(export_root, chargen or configured(CHARGEN_SOURCE_KEY))[2])
    try:
        art = menu_art(str(export_root), *choice)
        menus = [(arc, build(art).serialize(compress=True)) for arc, build in MENUS]
        menus.append((BIRTH_MENU, birth_window(art, icons).serialize(compress=True)))
    except MissingArtError:
        return None
    table = skill_table_text()
    return menus + ([(SKILL_TABLE, table.encode("utf-8"))] if table else [])


def fallout_menus(export_root: Path = EXPORT_ROOT, choice: tuple = (None, None)) -> list:
    """The Fallout part's movies as `[(archive path, bytes)]`: the terminal screen and the scope host (no game art),
    and the karma notice and rad meter composed from the Fallout install's own art, in the Fallout colour of the look
    `choice` resolves to (white for a non-Fallout look), when an exported game's install has it.

    See: docs/commentary/tes_runtime_terminals.md#what-the-screen-does
    See: docs/commentary/tes_runtime_guns.md#scope-overlay
    See: docs/commentary/tes_runtime_karma.md#notice
    See: docs/commentary/tes_runtime_radiation.md#meter
    """
    rgb = TINTS[fallout_tint(resolve(str(export_root), *choice)[0])]
    menus = [(Path("Interface") / TERMINAL_MOVIE, terminal_movie().serialize(compress=True)),
             (Path("Interface") / SCOPE_HOST_MOVIE, scope_host_movie())]
    icons = karma_images(export_root)
    print(f"  karma notice: {'composed' if icons else 'no Fallout install with its icons, skipped'}")
    if icons:
        menus.append((Path("Interface") / KARMA_MOVIE, karma_notice_movie(icons, rgb).serialize(compress=True)))
    meter = rads_art(export_root)
    print(f"  rad meter: {'composed' if meter else 'no Fallout install with its HUD art, skipped'}")
    if meter:
        menus.append((Path("Interface") / RADS_MOVIE, rads_meter_movie(*meter, rgb).serialize(compress=True)))
    return menus


def more_perks_files(export_root: Path = EXPORT_ROOT) -> list:
    """The More Perks trees and skies, as `[(archive path, bytes)]`.

    See: docs/plans/more_perks.md#menu
    """
    return [(Path(path), data) for path, data in config_files(str(export_root))]


def redguard_menus() -> list:
    """The key hints at Redguard's ropes, as `[(archive path, bytes)]`; drawn, so it needs no game art.

    See: docs/commentary/tes4_export_redguard.md#rope-prompt
    """
    return [(Path("Interface") / ROPE_MOVIE, rope_prompt_movie().serialize(compress=True))]


def item_icon_movies() -> list:
    """SkyUI's item-icon hook script and our drawn armor symbols, as `[(archive path, bytes)]`.

    See: docs/commentary/asset_convert_ui_item_icons.md#skyui-item-icons
    """
    return [(Path("Interface") / SCRIPT_MOVIE, script_movie()),
            (Path(icon_movie_path(GLYPH_MOVIE)), icon_movie(glyphs()))]


def remove_quest_markers_mod(out_root: Path) -> None:
    """Delete the Quest Markers mod an older build made: its copies of the quests hide the built-in markers.

    See: docs/commentary/tes_runtime_quest_markers.md#old-mod
    """
    folder = Path(out_root) / "Quest Markers"
    (folder / "Quest Markers.esp").unlink(missing_ok=True)
    (Path(out_root) / FINISHED_DIR_NAME / "Quest Markers.zip").unlink(missing_ok=True)
    if folder.is_dir() and not any(folder.iterdir()):
        folder.rmdir()


def package(out_root: Path, mod_name: str = MOD_NAME,
            export_root: Path = EXPORT_ROOT, choice: tuple = (None, None), chargen=None) -> int:
    """Write `mod_name`'s files as the mod folder <out_root>/<mod_name>,
    with the chargen menus of the game `chargen` (the config's when None).

    Every runtime is its own DLL, so a fault in one cannot take the others
    down; MorrowindRuntime links GPL-3.0 OpenMW, which stays out of the MIT
    runtimes' binaries. Missing optional files are skipped, and so are the
    menus when a Morrowind look (`choice`, see `morrowind_menus`) finds no install.
    See: docs/commentary/morrowind_runtime.md#licensing
    """
    required, optional = MODS[mod_name]
    missing = [src for src, _ in required if not src.is_file()]
    if missing:
        print(f"ERROR: {missing[0]} not found — build it first with "
              f"tes_runtime\\build.bat.")
        return 1

    print("=" * 54)
    print("  PACKAGE RUNTIME DLL")
    print("=" * 54)
    print(f"  Source: {DIST_DIR}")
    print(f"  Output: {Path(out_root) / mod_name}")
    print()

    members = [(str(arc), src) for src, arc in required]
    for src, arc in optional:
        if src.is_file():
            members.append((str(arc), src))
        else:
            print(f"  - {arc} (not built, skipped)")
    if mod_name == MOD_NAME:
        menus = morrowind_menus(export_root, choice, chargen)
        if menus is None:
            print("  - Morrowind menus (no Morrowind install registered, skipped)")
        else:
            style, icons = resolve(str(export_root), *choice)
            print(f"  menus: {style} look, {icons or 'no'} icons")
            members += [(str(arc), data) for arc, data in menus]
        members += [(str(arc), data) for arc, data in chargen_table(export_root, chargen)
                    + fallout_menus(export_root, choice) + item_icon_movies() + redguard_menus()
                    + more_perks_files(export_root)]
        mcm = mcm_files()
        print(f"  MCM page: {'built' if mcm else 'the script did not compile, skipped'}")
        members += [(str(arc), data) for arc, data in mcm or []]
        remove_quest_markers_mod(out_root)
    folder = write_mod_folder(out_root, mod_name, members, lambda _i, arc: print(f"  + {arc}"))

    print()
    print(f"Packaged {len(members)} file(s) -> {folder}")
    print("Install it on Install & play like any other converted mod: the folder "
          "is rooted at the Data folder.")
    return 0


def main() -> int:
    """CLI entry point."""
    ap = argparse.ArgumentParser(
        description="Package the runtime DLLs as one standalone SKSE mod.")
    ap.add_argument("--output-dir", metavar="PATH",
                    help="Output directory (default: output/ in project root)")
    ap.add_argument("--mod", choices=sorted(MODS), default=MOD_NAME,
                    help=f"Which mod to build (default: {MOD_NAME})")
    ap.add_argument("--export-root", metavar="PATH", default=str(EXPORT_ROOT),
                    help="Where the Morrowind install is registered "
                         "(default: export/ in project root)")
    ap.add_argument("--menu-style", choices=STYLES, default=None,
                    help="The menus' look (default: the config's menuStyle)")
    ap.add_argument("--menu-icons", choices=ICON_SETS, default=None,
                    help="The menus' icons (default: the config's menuIcons)")
    ap.add_argument("--chargen-source", metavar="PLUGIN", default=None,
                    help="The exported game whose classes and birthsigns the "
                         "chargen menus show (default: the config's chargenSource)")
    args = ap.parse_args()
    out_root = (Path(args.output_dir) if args.output_dir
                else DATA_ROOT / "output")
    style, icons = configured_choice()
    return package(out_root, args.mod, Path(args.export_root),
                   (args.menu_style or style, args.menu_icons or icons), args.chargen_source)


if __name__ == "__main__":
    sys.exit(main())
