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

The shared menus -- the dialogue window, the character sheet, the level-up dialog
and the rest -- are composed here in every look and icon set the registered
installs supply, and go straight into the mod folder: the art is Bethesda's, so
the repo never holds a built copy. The player switches between them in the MCM;
the config's `menuStyle` and `menuIcons` (`--menu-style`, `--menu-icons`) are
what they start with.
So is the ONE class and birthsign table every game's menus share, from the
set the config's `chargenSource` names.
See: docs/commentary/morrowind_runtime.md#menu-variants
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

from asset_convert.ui.menu_art import (CHARGEN_MENUS_KEY, CHARGEN_OFF, ICON_SETS, MENU_ICONS_KEY, MENU_STYLE_KEY,
                                       STYLE_SKYRIM, STYLES, buildable, effect_icons, fallout_tint, menu_art, resolve)
from asset_convert.ui.menu_art_fallout import TINTS
from asset_convert.ui.morrowind_menu_art import MissingArtError
from asset_convert.ui.item_glyphs import glyphs
from asset_convert.ui.item_icons import (GLYPH_MOVIE, SCRIPT_MOVIE, icon_movie,
                                         icon_movie_path, script_movie)
from asset_convert.ui import journal_script
from asset_convert.ui.scope_falloutnv import HOST_MOVIE as SCOPE_HOST_MOVIE, host_movie as scope_host_movie
from asset_convert.ui.skyrim_skills import SKILL_TABLE, skill_table_text
from output_layout import DATA_ROOT, FINISHED_DIR_NAME, write_mod_folder
from core import settings_file
from core.chargen_races import race_rows
from core.chargen_source import CHARGEN_SOURCE_KEY, SETS, SHARED_CHARGEN, chosen_set, shared_lines, shared_plan
from tools.generators.gen_morrowind_chargen_swf import (BIRTH_MOVIE, CLASS_MOVIE,
                                                        birth_window, class_window)
from tools.generators.gen_fallout_karma_swf import MOVIE as KARMA_MOVIE, karma_images, karma_notice_movie
from tools.generators.gen_fallout_rads_swf import MOVIE as RADS_MOVIE, rads_art, rads_meter_movie
from tools.generators.gen_fallout_terminal_swf import MOVIE as TERMINAL_MOVIE, terminal_movie
from tools.generators.gen_morrowind_menu_swf import dialogue_window, persuasion_window
from tools.generators.gen_morrowind_repair_swf import REPAIR_MOVIE, repair_window
from tools.generators.gen_morrowind_spellmaking_swf import SPELLMAKING_MOVIE, spellmaking_window
from tools.generators.gen_rope_prompt_swf import MOVIE as ROPE_MOVIE, rope_prompt_movie
from tools.generators.gen_sheet_swf import HERO_LOOK, MOVIE as SHEET_MOVIE, hero_sheet_movie, sheet_movie
from tools.release.make_runtime_mcm import mcm_files
from tools.release.sign_spells import sign_spells
from tools.release.more_perks import config_files
from tools.release.runtime_files import DIALOGUE_MENU, DIST_DIR, MENU_DEFAULT, MOD_NAME, MODS, PERSUASION_MENU, menu_defaults, variant
from tools.generators.gen_morrowind_stats_swf import (BUTTON_MOVIE,
                                                      LEVELUP_MOVIE,
                                                      levelup_dialog,
                                                      perks_button)

#: Where the pipeline's exports and the source registry live.
EXPORT_ROOT = DATA_ROOT / "export"

#: The per-install settings the GUI writes; its `menuStyle` picks the menus' look.
CONFIG_FILE = settings_file.SETTINGS_FILE

#: The menus that show no icons, shipped once per look, each with the function that composes it.
LOOK_MENUS = ((DIALOGUE_MENU, dialogue_window),
              (PERSUASION_MENU, persuasion_window),
              (Path("Interface") / REPAIR_MOVIE, repair_window),
              (Path("Interface") / SPELLMAKING_MOVIE, spellmaking_window))

#: The menus that show icons, shipped once per look and icon set.
ICON_MENUS = ((Path("Interface") / SHEET_MOVIE, sheet_movie),
              (Path("Interface") / LEVELUP_MOVIE, levelup_dialog),
              (Path("Interface") / CLASS_MOVIE, class_window))

#: The birthsign menu, an icon menu which also carries the shared table's effect icons.
BIRTH_MENU = Path("Interface") / BIRTH_MOVIE

#: The perks menu's button, the same in every look.
BUTTON_MENU = Path("Interface") / BUTTON_MOVIE


def configured(key: str):
    """The config's value for `key`; None when unset or unreadable."""
    return settings_file.load(CONFIG_FILE).get(key)


def configured_choice() -> tuple:
    """The config's `(menuStyle, menuIcons)`; None for either left unset."""
    return configured(MENU_STYLE_KEY), configured(MENU_ICONS_KEY)


def chargen_table(export_root: Path, chosen=None, spell_rows=()) -> list:
    """The shared class, birthsign and race start table as `[(archive path, bytes)]`, of the set `chosen`
    (the config's when None), with sign_spells.py's `spell_rows`.

    See: docs/commentary/morrowind_runtime.md#chargen-menus
    """
    chosen = chosen or configured(CHARGEN_SOURCE_KEY)
    source, lines, _icons = shared_lines(export_root, chosen)
    print(f"  classes and birthsigns: {source}")
    races = race_rows(export_root, *shared_plan(export_root, chosen)[2])
    return [(SHARED_CHARGEN, ('\n'.join([*lines, *races, *spell_rows]) + '\n').encode('utf-8'))]


def chargen_files(export_root: Path, chosen=None) -> list:
    """The shared table and the plugin holding its signs' spells, as `[(archive path, bytes or file)]`."""
    signs, spell_rows = sign_spells(export_root, chosen or configured(CHARGEN_SOURCE_KEY))
    page = mcm_files(signs)
    print(f"  MCM page: {'built' if page else 'the script did not compile, skipped'}")
    return chargen_table(export_root, chosen, spell_rows) + (page or [])


def menus_in(export_root: Path, style: str, icon_sets: tuple, effects: dict) -> list:
    """Every shared menu in look `style`, those with icons once per icon set, as `[(archive path, bytes)]`."""
    arts = {icons: menu_art(str(export_root), style, icons) for icons in icon_sets or (None,)}
    menus = [(variant(arc, style), build(next(iter(arts.values())))) for arc, build in LOOK_MENUS]
    for icons, art in arts.items():
        menus += [(variant(arc, style, icons), build(art)) for arc, build in ICON_MENUS]
        menus.append((variant(BIRTH_MENU, style, icons), birth_window(art, effects)))
        if style == STYLE_SKYRIM:
            menus.append((variant(Path("Interface") / SHEET_MOVIE, HERO_LOOK, icons), hero_sheet_movie(art)))
    return [(arc, movie.serialize(compress=True)) for arc, movie in menus]


def shared_menus(export_root: Path, choice: tuple = (None, None), chargen=None) -> list:
    """Every shared menu as `[(archive path, bytes)]`, in each look and icon set the installs supply, with `choice`
    as the default, and the Skyrim skill table the character sheet names them by. The birthsign icons come from
    the game `chargen` (as `chargen_table`). A look whose install lacks some of its art is left out.

    See: docs/commentary/morrowind_runtime.md#menu-variants
    """
    effects = effect_icons(export_root, shared_lines(export_root, chargen or configured(CHARGEN_SOURCE_KEY))[2])
    styles, icon_sets = buildable(str(export_root))
    menus = [(BUTTON_MENU, perks_button(menu_art(str(export_root))).serialize(compress=True))]
    for style in styles:
        try:
            menus += menus_in(export_root, style, icon_sets, effects)
        except MissingArtError as missing:
            print(f"  - {style} look ({missing}, skipped)")
    style, icons = resolve(str(export_root), *choice)
    print(f"  menus: {len(styles)} looks, {len(icon_sets)} icon sets; {style} look and {icons or 'no'} icons by default")
    asks = configured(CHARGEN_MENUS_KEY) != CHARGEN_OFF
    default = menu_defaults(style, icons, asks, chosen_set(chargen or configured(CHARGEN_SOURCE_KEY)), configured)
    menus.append((MENU_DEFAULT, default.encode("ascii")))
    table = skill_table_text()
    return menus + ([(SKILL_TABLE, table.encode("utf-8"))] if table else [])


def fallout_menus(export_root: Path = EXPORT_ROOT) -> list:
    """The Fallout part's movies as `[(archive path, bytes)]`: the terminal screen and the scope host (no game art),
    and the karma notice and rad meter composed from the Fallout install's own art, once per look in its Fallout color
    (white for a non-Fallout look), when an exported game's install has it.

    See: docs/commentary/tes_runtime_terminals.md#what-the-screen-does
    See: docs/commentary/tes_runtime_guns.md#scope-overlay
    See: docs/commentary/tes_runtime_karma.md#notice
    See: docs/commentary/tes_runtime_radiation.md#meter
    """
    tints = {style: TINTS[fallout_tint(style)] for style in buildable(str(export_root))[0]}
    menus = [(Path("Interface") / TERMINAL_MOVIE, terminal_movie().serialize(compress=True)),
             (Path("Interface") / SCOPE_HOST_MOVIE, scope_host_movie())]
    icons = karma_images(export_root)
    print(f"  karma notice: {'composed' if icons else 'no Fallout install with its icons, skipped'}")
    if icons:
        menus += [(variant(Path("Interface") / KARMA_MOVIE, style),
                   karma_notice_movie(icons, rgb).serialize(compress=True)) for style, rgb in tints.items()]
    meter = rads_art(export_root)
    print(f"  rad meter: {'composed' if meter else 'no Fallout install with its HUD art, skipped'}")
    if meter:
        menus += [(variant(Path("Interface") / RADS_MOVIE, style),
                   rads_meter_movie(*meter, rgb).serialize(compress=True)) for style, rgb in tints.items()]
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


def journal_movie() -> list:
    """The script that makes the journal's objectives clickable, as `[(archive path, bytes)]`.

    See: docs/commentary/tes_runtime_journal.md#journal-stage-text
    """
    return [(Path("Interface") / journal_script.SCRIPT_MOVIE, journal_script.script_movie())]


#: Mods older builds made that the runtime replaced, and the files each held.
RETIRED_MODS = {
    "Quest Markers": ("Quest Markers.esp",),
    "Quest Journal Stage Text": ("Interface/quest_journal.swf", "Interface/questjournal.swf"),
}


def remove_retired_mods(out_root: Path) -> None:
    """Delete the mods the runtime replaced, zips included; a folder the user put something in keeps it.

    See: docs/commentary/tes_runtime_quest_markers.md#old-mod
    """
    for name, files in RETIRED_MODS.items():
        folder = Path(out_root) / name
        for file in files:
            (folder / file).unlink(missing_ok=True)
        (Path(out_root) / FINISHED_DIR_NAME / f"{name}.zip").unlink(missing_ok=True)
        for left in (folder / "Interface", folder):
            if left.is_dir() and not any(left.iterdir()):
                left.rmdir()


def composed_files(export_root, choice: tuple = (None, None), chargen=None) -> list:
    """The files the runtime mod composes, as `[(archive path, data)]`."""
    return (shared_menus(export_root, choice, chargen) + chargen_files(export_root, chargen)
            + fallout_menus(export_root) + item_icon_movies() + journal_movie() + redguard_menus()
            + more_perks_files(export_root))


def package(out_root: Path, mod_name: str = MOD_NAME,
            export_root: Path = EXPORT_ROOT, choice: tuple = (None, None), chargen=None) -> int:
    """Write `mod_name`'s files as the mod folder <out_root>/<mod_name>,
    with the chargen menus of the game `chargen` (the config's when None).

    Every runtime is its own DLL, so a fault in one cannot take the others
    down; MorrowindRuntime links GPL-3.0 OpenMW, which stays out of the MIT
    runtimes' binaries. Missing optional files are skipped. `choice` is the
    menus' default look and icons (`shared_menus`).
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
        members += [(str(arc), data) for arc, data in composed_files(export_root, choice, chargen)]
        remove_retired_mods(out_root)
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
                    help="The look the menus start in (default: the config's menuStyle)")
    ap.add_argument("--menu-icons", choices=ICON_SETS, default=None,
                    help="The icons the menus start with (default: the config's menuIcons)")
    ap.add_argument("--chargen-source", default=None,
                    choices=sorted(SETS), help="whose classes and birthsigns the menus show "
                         "(default: the config's chargenSource, else oblivion)")
    args = ap.parse_args()
    out_root = (Path(args.output_dir) if args.output_dir
                else DATA_ROOT / "output")
    style, icons = configured_choice()
    return package(out_root, args.mod, Path(args.export_root),
                   (args.menu_style or style, args.menu_icons or icons), args.chargen_source)


if __name__ == "__main__":
    sys.exit(main())
