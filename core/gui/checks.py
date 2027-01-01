"""What Dependencies shows: Skyrim and its version, SKSE and the Address Library, the tools each step
needs, the output folder and the mod managers. Every check reads the disk; none runs anything.

Every Skyrim build is supported: 1.6 and 1.7, and SE 1.5.97 and VR 1.4.15 with the ESL-support mod
that loads converted plugins.
See: docs/commentary/core_gui.md#dependencies
"""

import shutil
import subprocess
import tempfile
from pathlib import Path

import preflight
from asset_convert.paths import XWMAENCODE
from asset_convert.sources.archive import SEVENZIP_EXE
from core.gui import disk, install
from core.gui.destinations import ENDERAL
from core.gui.exe_update import download
from core.subprocess_flags import POPEN_FLAGS
from core.setup_check import (ADDRESS_LIBRARY_URL, CK_URL, ENGINE_FIXES_URL, ESL_SUPPORT, SKSE_URL,
                              address_library_name, esl_support, exe_version)
from papyrus_compile import find_skse_source_scripts
from core.morrowind_options import MORROWIND_SOURCE_KEY

#: The SDK installer itself, its size, and xWMAEncode's path inside it (as TES Auto-Convert.cmd).
DXSDK_DOWNLOAD = ("https://download.microsoft.com/download/A/E/7/AE743F1F-632B-4809-87A9-AA1BB3458E31/"
                  "DXSDK_Jun10.exe")
DXSDK_SIZE = 599455936
DXSDK_MEMBER = r"DXSDK\Utilities\bin\x86\xWMAEncode.exe"
#: Where a located xWMAEncode.exe is copied, so every step finds it.
XWMA_TARGET = XWMAENCODE
#: The phases whose tools Dependencies reports, in run order.
PHASES = ("export", "meshes", "speedtrees", "creatures", "import", "sounds", "scripts", "lod",
          "pack_bsa", "remaster", "pack_zip")
#: Face Discoloration Fix: converted NPCs ship no FaceGen, and without it the engine draws their faces dark.
FACE_FIX_URL = "https://www.nexusmods.com/skyrimspecialedition/mods/42441"
#: (line key, title, SKSE plugin glob, why) of each recommended SKSE plugin, in display order.
RECOMMENDED = (
    ("enginefixes", "SSE Engine Fixes", "EngineFixes*.dll", "Stops big games freezing on loading screens"),
    ("facefix", "Face Discoloration Fix", "FaceGenFixes.dll", "Stops faces turning dark"),
)


# ---------------------------------------------------------------------------
#  Lines
# ---------------------------------------------------------------------------

def item(key, title, detail="", status="", tone="idle", action="", action2="", highlight=False, why="") -> dict:
    """One CheckItem of the window: `detail` is what was found, `why` what a missing one is for."""
    return {"key": key, "title": title, "detail": detail, "status": status, "tone": tone, "action": action,
            "action2": action2, "highlight": highlight, "why": why}


# ---------------------------------------------------------------------------
#  Skyrim
# ---------------------------------------------------------------------------

def skyrim_folders(data_path: str) -> tuple:
    """(game folder, Data folder) from the Skyrim Data path, or (None, None)."""
    if not data_path:
        return None, None
    data = Path(data_path)
    if data.name.lower() != "data":
        return data, data / "Data"
    return data.parent, data


def skyrim_version(game) -> tuple:
    """The game's version as a tuple, () when unreadable."""
    if game is None:
        return ()
    return exe_version(game / "SkyrimSE.exe") or exe_version(game / "SkyrimVR.exe")


def skse_version(game) -> str:
    """The installed SKSE's version as its page names it ("2.2.6": its files say 0.2.2.6), "" without SKSE."""
    return ".".join(str(n) for n in exe_version(game / "skse64_loader.exe")).removeprefix("0.") if game else ""


def _store(game: Path) -> str:
    """Which store the install came from, judged by its folder."""
    text = str(game).lower()
    return "Steam" if "steamapps" in text else "GOG" if "gog" in text else ""


def _skse_plugin_file(data: Path, pattern: str, mo2) -> bool:
    """True when a file matching `pattern` is in SKSE/Plugins of Data or of an MO2 mod."""
    if any((data / "SKSE" / "Plugins").glob(pattern)):
        return True
    return mo2 is not None and mo2.mods.is_dir() and any(mo2.mods.glob(f"*/SKSE/Plugins/{pattern}"))


def _recommended_items(data: Path, mo2) -> list:
    """The recommended SKSE plugin lines (SSE Engine Fixes, Face Discoloration Fix), never blockers.

    See: docs/commentary/core_gui.md#recommended-plugins
    """
    out = []
    for key, title, pattern, why in RECOMMENDED:
        found = _skse_plugin_file(data, pattern, mo2)
        out.append(item(key, title, "", "Found" if found else "Recommended", "good" if found else "warn",
                        "" if found else "Download page", why="" if found else why))
    return out


def _esl_items(data: Path, mo2, version: tuple) -> list:
    """The ESL-support mod line SE 1.5.97 and VR need to load converted plugins; none for 1.6+.

    See: docs/commentary/core_setup_check.md#older-skyrim
    """
    esl = esl_support(version)
    if not esl:
        return []
    found = _skse_plugin_file(data, esl[1], mo2)
    return [item(esl[1], esl[0], "", "Found" if found else "Missing", "good" if found else "bad",
                 "" if found else "Download page", highlight=not found,
                 why="" if found else "Required on this Skyrim version: lets it load converted plugins.")]


def skyrim_items(session, mo2) -> list:
    """Skyrim, its version, SKSE and the Address Library."""
    game, data = skyrim_folders(session.tes5)
    if game is None or not game.is_dir():
        return [item("skyrim", "Skyrim Special Edition", "", "Not found", "bad", "Locate…", highlight=True,
                     why="Install it from Steam and start it once.")]
    version = skyrim_version(game)
    shown = ".".join(str(n) for n in version[:3]) or "unknown"
    out = [item("skyrim", "Skyrim Special Edition", str(game), "Found", "good", "Change")]
    out.append(item("version", "Game version", " · ".join(p for p in (shown, _store(game)) if p),
                    "Full support", "good", "Supported versions"))
    skse = game / "skse64_loader.exe"
    scripts = bool(find_skse_source_scripts(session.cfg))
    if not skse.is_file():
        out.append(item("skse", "SKSE64", "", "Missing", "bad", "Download page", highlight=True,
                        why="Copy all of its files into your Skyrim folder."))
    else:
        shown = skse_version(game)
        out.append(item("skse", "SKSE64", shown + " · script sources installed", "Found", "good") if scripts else
                   item("skse", "SKSE64", shown, "Incomplete", "warn", "Download page", highlight=True,
                        why="Its script files are missing: copy ALL of SKSE's files, the Data folder included."))
    if version:
        found = _skse_plugin_file(data, address_library_name(version), mo2)
        out.append(item("addresslib", "Address Library", address_library_name(version),
                        "Found" if found else "Missing", "good" if found else "bad",
                        "" if found else "Download page", highlight=not found,
                        why="" if found else "Lets SKSE plugins run on your version"))
    out += _esl_items(data, mo2, version)
    out += _recommended_items(data, mo2)
    ck = (game / "CreationKit.exe").is_file()
    out.append(item("ck", "Creation Kit", "", "Found" if ck else "Missing", "good" if ck else "warn",
                    "" if ck else "Store page", highlight=not ck, why="" if ck else "For lip sync and scripts"))
    return out


#: Line key -> the page its download button opens.
PAGES = {"skse": SKSE_URL, "addresslib": ADDRESS_LIBRARY_URL, "enginefixes": ENGINE_FIXES_URL,
         "facefix": FACE_FIX_URL, "ck": CK_URL, **{dll: url for _name, dll, url in ESL_SUPPORT.values()}}


# ---------------------------------------------------------------------------
#  Tools the steps use
# ---------------------------------------------------------------------------

def missing_tools() -> dict:
    """{tool name: (purpose, how to install, [steps that need it])} for every unmet dependency."""
    out = {}
    for phase in PHASES:
        for miss in preflight.check_phase(phase):
            entry = out.setdefault(miss.name, (miss.purpose, miss.install, []))
            entry[2].append(preflight.PHASE_LABELS.get(phase, phase))
    return out


def tool_items(missing: dict) -> list:
    """The lines of `missing_tools`: xWMAEncode first (it can't be bundled), then the rest, else "all found"."""
    missing = dict(missing)
    xwma = missing.pop(XWMA_TARGET.name, None)
    out = [item("xwma", "xWMAEncode", "", "Missing", "warn", "Download", "Locate xWMAEncode.exe", highlight=True,
                why="Converts voice lines") if xwma else item("xwma", "xWMAEncode", "", "Found", "good")]
    for name, (purpose, how, steps) in sorted(missing.items()):
        out.append(item("tool:" + name, name, "", "Missing", "warn", highlight=True,
                        why=f"Needed by {', '.join(steps)}: {purpose}. {how.splitlines()[0]}"))
    if not missing:
        out.append(item("bundled", "Bundled tools", "", "Ready", "good"))
    return out


def fetch_xwma(log) -> None:
    """Download the DirectX SDK installer, extract only xWMAEncode.exe, and delete the installer."""
    installer = Path(tempfile.gettempdir()) / "DXSDK_Jun10.exe"
    try:
        log("Downloading the DirectX SDK (June 2010) from Microsoft")
        download(DXSDK_DOWNLOAD, DXSDK_SIZE, installer, log)
        log("Taking out xWMAEncode.exe")
        subprocess.run([str(SEVENZIP_EXE), "e", "-y", str(installer), DXSDK_MEMBER, f"-o{XWMA_TARGET.parent}"],
                       check=True, capture_output=True, **POPEN_FLAGS)
    finally:
        installer.unlink(missing_ok=True)
    if not XWMA_TARGET.is_file():
        raise RuntimeError("The SDK installer did not contain xWMAEncode.exe.")
    log(f"xWMAEncode.exe is in {XWMA_TARGET.parent}")


def place_xwma(path: str) -> bool:
    """Copy a located xWMAEncode.exe where every step looks for it."""
    if not path or Path(path).name.lower() != "xwmaencode.exe":
        return False
    XWMA_TARGET.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, XWMA_TARGET)
    return True


# ---------------------------------------------------------------------------
#  Enderal
# ---------------------------------------------------------------------------

def enderal_item(data: str, mo2) -> dict:
    """Enderal Special Edition's line: never a blocker, since converted games play in Skyrim without it."""
    title = "Enderal Special Edition (optional)"
    if not data:
        return item("enderal", title, "", "Not found", "idle", "Locate…")
    game, folder = skyrim_folders(data)
    library = address_library_name(skyrim_version(game))
    missing = [name for name, there in (("SKSE64", (game / "skse64_loader.exe").is_file()),
                                        ("Address Library", _skse_plugin_file(folder, library, mo2))) if not there]
    if missing:
        return item("enderal", title, str(game), "Incomplete", "warn", "Change", why=f"Needs {' and '.join(missing)}")
    return item("enderal", title, str(game), "Found", "good", "Change")


def enderal_places(session, mo2, vortex: str) -> list:
    """Enderal's own MO2 instance and Vortex staging folder."""
    out = [item("mo2-enderal", "Mod Organizer 2 for Enderal", mo2.describe() if mo2 else "",
                "Found" if mo2 else "Not found", "good" if mo2 else "idle", "Change" if mo2 else "Locate…")]
    if vortex:
        folder = install.vortex_staging(session.cfg.get(ENDERAL.staging_key, ""), ENDERAL.vortex)
        out.append(item("staging-enderal", "Vortex folder for Enderal mods", folder, "" if folder else "Not set", "idle",
                        "Change", "Open" if folder else ""))
    return out


# ---------------------------------------------------------------------------
#  Output and mod managers
# ---------------------------------------------------------------------------

def place_items(session, mo2, vortex: str) -> list:
    """The output folder, Mod Organizer 2 and Vortex with its staging folder."""
    out = [item("output", "Output folder", f"{session.out_root()} · {disk.free_gb(session.out_root()):.0f} GB free", "",
                "idle", "Change", "Open")]
    out.append(item("mo2", "Mod Organizer 2", mo2.describe() if mo2 else "", "Found" if mo2 else "Not found",
                    "good" if mo2 else "idle", "Change" if mo2 else "Locate…"))
    if not vortex:
        return out + [item("vortex", "Vortex", "", "Not found", "idle")]
    out.append(item("vortex", "Vortex", vortex, "Found", "good"))
    folder = install.vortex_staging(session.cfg.get("vortex.staging", ""))
    out.append(item("staging", "Vortex folder for Skyrim mods", folder, "" if folder else "Not set",
                    "idle" if folder else "warn", "Change", "Open" if folder else ""))
    return out


def morrowind_mode_saved(cfg: dict) -> bool:
    """True once the user has picked a Morrowind mode."""
    return bool(cfg.get(MORROWIND_SOURCE_KEY))
