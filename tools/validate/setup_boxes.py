"""The made-up user PCs `gui_setups` opens the window on: each builds one sandbox and says what the window must show.

A `Box` is a folder holding a data root (settings, export, output), a small Oblivion Data folder, a Mod Organizer 2
instance and the AppData folders. Its name has a space, an apostrophe, an ampersand and an accent on purpose.
See: docs/commentary/core_gui.md#odd-setups
"""

import ctypes
import datetime
import json
import os
import re
import shutil
import stat
import struct
import subprocess
import sys
import time
import zipfile
from ctypes import wintypes
from pathlib import Path

from asset_convert.sources import mod_ingest
from asset_convert.sources.archive import SEVENZIP_EXE
from asset_convert.sources.bsa_write import write_bsa
from core import heavy_lock
from core.gui.config import STEPS
from core.phase_info import PHASE_INFO
from core.subprocess_flags import POPEN_FLAGS
from core.user_files import DOCUMENTS_ENV
from version import current_version

#: The sandbox's own folder name: every character that has broken a path before.
ODD_NAME = "Zoë's Mods & Games (x86)"
#: The steps a plugin without trees, creatures or sounds never runs.
IDLE_ABLE = ("speedtrees", "creatures", "sounds")
#: A Skyrim plugin's header: 24 bytes with form version 44, then HEDR.
SKYRIM_PLUGIN = (b"TES4" + struct.pack("<IIIIHH", 18, 1, 0, 0, 44, 0)
                 + b"HEDR" + struct.pack("<HfII", 12, 1.71, 0, 0x800))
#: Characters in the path of the folder `deep_folder` puts TESRACT in: its settings and logs still fit.
DEEP = 170
#: The setups that run on `limited_python`.
LIMITED = ("deep_folder",)
#: What the window's rail always shows.
RAIL = ("Settings", "Choose", "Install & play")

# ---------------------------------------------------------------------------
#  A sandbox
# ---------------------------------------------------------------------------


def plugin_bytes(groups=(), masters=()) -> bytes:
    """An Oblivion plugin: its header with `masters`, then one top group per (label, body size)."""
    body = b"HEDR" + struct.pack("<HfII", 12, 1.0, 0, 0x800)
    for name in masters:
        raw = name.encode("cp1252") + b"\0"
        body += b"MAST" + struct.pack("<H", len(raw)) + raw + b"DATA" + struct.pack("<HQ", 8, 0)
    head = b"TES4" + struct.pack("<IIII", len(body), 1 if not masters else 0, 0, 0) + body
    return head + b"".join(b"GRUP" + struct.pack("<I", 20 + size) + label + b"\0" * 8 + b"x" * size
                           for label, size in groups)


def converted_bytes() -> bytes:
    """An empty converted plugin: Skyrim's 24-byte record header around its HEDR."""
    body = b"HEDR" + struct.pack("<HfII", 12, 1.7, 0, 0x800)
    return b"TES4" + struct.pack("<IIIII", len(body), 0, 0, 0, 44) + body


class Box:
    """One sandboxed PC under `folder`, made fresh with a healthy small game and settings naming it."""

    def __init__(self, folder: Path):
        """Create the folders, two plugins and the settings a user past the first start has."""
        self.unlock_all(folder)
        shutil.rmtree(folder, ignore_errors=True)
        self.root = folder / ODD_NAME
        self.denied = False
        self.data = self.root / "TESRACT"
        self.game = self.root / "Oblivion" / "Data"
        self.mo2 = self.root / "MO2"
        self.roaming, self.local = self.root / "AppData" / "Roaming", self.root / "AppData" / "Local"
        self.documents = self.root / "Documents"
        for made in (self.data, self.game, self.roaming, self.local, self.documents):
            made.mkdir(parents=True)
        (self.game / "Oblivion.esm").write_bytes(plugin_bytes([(b"STAT", 40)]))
        (self.game / "Small Mod.esp").write_bytes(plugin_bytes([(b"WRLD", 40)], ["Oblivion.esm"]))
        self.settings = {"tes4DataPath": str(self.game), "gamesAsked": True, "itemModels": "original",
                         "mo2Path": str(self.mo2)}
        xwma = self.data / "external" / "xwmaencode" / "xWMAEncode.exe"
        xwma.parent.mkdir(parents=True)
        xwma.write_bytes(b"")
        self.save()

    def save(self, **changes) -> None:
        """Write the settings with `changes`."""
        self.settings.update(changes)
        self.config.write_text(json.dumps(self.settings, indent=2), encoding="utf-8")

    @property
    def config(self) -> Path:
        """The settings file."""
        return self.data / "conversion_config.json"

    def env(self) -> dict:
        """The environment that makes the window use this sandbox."""
        return {"TESRACT_DATA_ROOT": str(self.data), "APPDATA": str(self.roaming), "LOCALAPPDATA": str(self.local),
                DOCUMENTS_ENV: str(self.documents)}

    def make_mo2(self, ini: bytes = None) -> None:
        """A portable Mod Organizer 2 with one profile and `ini` (a healthy one when None)."""
        (self.mo2 / "profiles" / "Default").mkdir(parents=True)
        (self.mo2 / "mods").mkdir()
        (self.mo2 / "ModOrganizer.exe").write_bytes(b"")
        healthy = b"[General]\ngameName=Skyrim Special Edition\nselected_profile=@ByteArray(Default)\n"
        (self.mo2 / "ModOrganizer.ini").write_bytes(healthy if ini is None else ini)

    def convert(self, plugin: str, version: str = "0.500", steps=("export", "meshes", "import_", "scripts")) -> None:
        """Make `plugin` read as converted by `version`: its output folder, manifest and conversion records."""
        out = self.data / "output" / plugin
        out.mkdir(parents=True, exist_ok=True)
        (out / plugin).write_bytes(converted_bytes())
        ledger = self.data / "export" / "_output" / plugin
        ledger.mkdir(parents=True, exist_ok=True)
        (ledger / f"{plugin}.manifest.json").write_text(json.dumps({"source": plugin}), encoding="utf-8")
        path = self.data / ".conversion_state.json"
        state = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {"steps": {}, "sources": {}}
        state["steps"][plugin.lower()] = dict.fromkeys(steps, version)
        state["sources"][plugin.lower()] = str(self.game)
        path.write_text(json.dumps(state), encoding="utf-8")

    @staticmethod
    def unlock_all(folder: Path) -> None:
        """Make every file under `folder` writable, so it can be deleted."""
        for path in folder.rglob("*") if folder.is_dir() else ():
            if path.is_file():
                os.chmod(path, stat.S_IWRITE)

    def unlock(self) -> None:
        """Undo read-only files and a refused folder."""
        if self.denied:
            subprocess.run(["icacls", str(self.data), "/remove:d", os.environ["USERNAME"]], capture_output=True,
                           **POPEN_FLAGS)
        self.unlock_all(self.root)

# ---------------------------------------------------------------------------
#  Settings files
# ---------------------------------------------------------------------------


def healthy(box):
    """A PC past its first start with a small game."""
    box.make_mo2()


def first_start(box):
    """A brand new copy: no settings, export or output."""
    box.config.unlink()


def settings_cut_off(box):
    """The settings file ends in the middle: the PC lost power while it was written."""
    box.config.write_bytes(box.config.read_bytes()[:40])


def settings_empty(box):
    """The settings file is empty (0 bytes)."""
    box.config.write_bytes(b"")


def settings_zeroed(box):
    """The settings file is all zero bytes, as NTFS leaves one after a power cut."""
    box.config.write_bytes(b"\0" * 300)


def settings_list(box):
    """The settings file is valid JSON but a list."""
    box.config.write_text("[]", encoding="utf-8")


def settings_notepad(box):
    """The settings file was saved by Notepad as UTF-8 with a byte order mark."""
    box.config.write_bytes(b"\xef\xbb\xbf" + box.config.read_bytes())


def settings_wrong_types(box):
    """Every setting holds a value of the wrong type, as hand edits leave them."""
    box.save(outputDir=5, tes5DataPath=["x"], workers="lots", theme="purple", modManager="nmm", lastGame=7,
             modGames=["a"], lodChoice="all", masterPlugins="Oblivion.esm", logRunsKept="many", mo2Path=3,
             morrowindSource=1, navmeshPinsDir=4, remasterGroups="all")


def settings_read_only(box):
    """The settings file is marked read-only (copied from a disc or a backup)."""
    os.chmod(box.config, stat.S_IREAD)


# ---------------------------------------------------------------------------
#  Records, export and output
# ---------------------------------------------------------------------------


def records_corrupt(box):
    """The conversion records and the list of added mods are both garbage."""
    box.convert("Oblivion.esm")
    (box.data / ".conversion_state.json").write_text("{\"steps\": [1, 2", encoding="utf-8")
    (box.data / "export" / "sources.json").write_text("}{", encoding="utf-8")


def records_wrong_shape(box):
    """The records and the added-mods list are valid JSON with the wrong shapes inside."""
    box.convert("Oblivion.esm")
    (box.data / ".conversion_state.json").write_text('{"steps": [], "sources": 3}', encoding="utf-8")
    (box.data / "export" / "sources.json").write_text(
        '{"version": 2, "sources": {"A.esp": 4, "B.esp": {"group_id": "b"}}, "directories": {"x": 1}, "homes": []}',
        encoding="utf-8")


def folder_not_writable(box):
    """TESRACT sits where the user may not write, as in Program Files."""
    subprocess.run(["icacls", str(box.data), "/deny", f"{os.environ['USERNAME']}:(OI)(CI)(WD,AD,WEA,WA)"], check=True,
                   capture_output=True, **POPEN_FLAGS)
    box.denied = True


def output_deleted(box):
    """The converted output was deleted by hand; the records still list it."""
    box.convert("Oblivion.esm")
    shutil.rmtree(box.data / "output")


def masters_plugin_deleted(box):
    """The saved answers name two plugins, and one's converted output was deleted since."""
    box.convert("Small Mod.esp", current_version())
    box.save(masterPlugins=["Gone.esp", "Small Mod.esp"])


def records_left_behind(box):
    """The converted folders were copied from an older install without its records of what ran."""
    box.convert("Oblivion.esm")
    (box.data / ".conversion_state.json").unlink()


def nothing_to_convert_left(box):
    """Two plugins converted by this version; Small Mod.esp has no trees, creatures or sounds, so those never ran."""
    box.convert("Oblivion.esm", current_version(), [key for key, *_ in STEPS])
    box.convert("Small Mod.esp", current_version(), [key for key, *_ in STEPS if key not in IDLE_ABLE])


def output_drive_gone(box):
    """The output folder is on a drive that is no longer plugged in."""
    box.save(outputDir="Q:\\Converted")


def output_is_file(box):
    """The output folder's name belongs to a file."""
    (box.data / "output").write_text("oops", encoding="utf-8")


def added_zip_moved(box):
    """A mod added as a zip, which is read where it was, then moved to another folder."""
    zipped = box.root / "My Mod.zip"
    with zipfile.ZipFile(zipped, "w") as zf:
        zf.writestr("Moved.esp", plugin_bytes(masters=["Oblivion.esm"]))
        zf.writestr("textures/a.dds", b"DDS " + bytes(124))
    (box.data / "export").mkdir()
    mod_ingest.ingest(zipped, box.data / "export", log=lambda _line: None)
    zipped.rename(box.root / "Kept elsewhere.zip")


def added_mod_gone(box):
    """An added mod is still listed, but its folder in export and its download are both deleted."""
    entry = {"kind": "archive", "archive_original": str(box.root / "gone.7z"), "plugin": "Gone.esp",
             "plugin_member": "Gone.esp", "payload_root": [], "group_id": "gone-1", "group_plugins": ["Gone.esp"],
             "group_label": "Gone Mod", "ingested_utc": "2026-12-01T00:00:00"}
    (box.data / "export").mkdir()
    (box.data / "export" / "sources.json").write_text(
        json.dumps({"version": 2, "sources": {"Gone.esp": entry}}), encoding="utf-8")

# ---------------------------------------------------------------------------
#  The game folder
# ---------------------------------------------------------------------------


def game_gone(box):
    """The game was uninstalled after it was converted."""
    box.convert("Oblivion.esm")
    shutil.rmtree(box.game.parent)


def game_junk(box):
    """The Data folder holds an empty plugin, a cut-off one, a text file and a folder named like plugins."""
    (box.game / "Empty.esp").write_bytes(b"")
    (box.game / "Cut.esp").write_bytes(plugin_bytes([(b"STAT", 4000)])[:60])
    (box.game / "Notes.esp").write_text("not a plugin", encoding="utf-8")
    (box.game / "Folder.esp").mkdir()


def game_of_skyrim(box):
    """The user added Skyrim's own Data folder as a game to convert."""
    for path in list(box.game.iterdir()):
        path.unlink()
    (box.game / "Skyrim.esm").write_bytes(SKYRIM_PLUGIN)


def many_plugins(box):
    """A heavily modded game: 600 plugins, a third of them converted by an older version."""
    for i in range(600):
        name = f"Mod {i:03}.esp"
        (box.game / name).write_bytes(plugin_bytes([(b"STAT", 40)], ["Oblivion.esm"]))
        if i % 3 == 0:
            box.convert(name)

# ---------------------------------------------------------------------------
#  Mod managers
# ---------------------------------------------------------------------------


def mo2_garbage(box):
    """Mod Organizer 2's settings file is damaged."""
    box.make_mo2(b"\xff\xfe\0\0[General\n===\nselected_profile")


def mo2_other_codepage(box):
    """Mod Organizer 2's settings file has Windows-1252 text in it, not UTF-8."""
    box.make_mo2("[General]\ngameName=Skyrim Special Edition\nselected_profile=@ByteArray(Default)\n"
                 "[Settings]\nnote=caf\xe9\n".encode("cp1252"))


def mo2_drive_gone(box):
    """Mod Organizer 2 keeps its mods on a drive that is not plugged in."""
    box.make_mo2(b"[General]\ngameName=Skyrim Special Edition\nselected_profile=@ByteArray(Default)\n"
                 b"[Settings]\nbase_directory=Q:/MO2\n")


def qt_bytes(text: str) -> bytes:
    """`text` as Mod Organizer 2 writes it in its ini: UTF-8 bytes, with backslashes and accents escaped."""
    escaped = "".join("\\\\" if c == 92 else chr(c) if c < 128 else f"\\x{c:x}" for c in text.encode("utf-8"))
    return f"@ByteArray({escaped})".encode("ascii")


def mo2_plugins(box):
    """Every Skyrim mod is in Mod Organizer 2: the game's own Data folder and plugins.txt know none of them."""
    skyrim = box.root / "Skyrim" / "Data"
    skyrim.mkdir(parents=True)
    (skyrim / "Skyrim.esm").write_bytes(plugin_bytes())
    box.make_mo2(b"[General]\ngameName=Skyrim Special Edition\nselected_profile=" + qt_bytes("Default")
                 + b"\ngamePath=" + qt_bytes(str(skyrim.parent)) + b"\n")
    for mod, plugin in (("SkyUI", "SkyUI_SE.esp"), ("Armor Pack", "Armor Pack.esp"), ("Switched off", "Off.esp")):
        (box.mo2 / "mods" / mod).mkdir()
        (box.mo2 / "mods" / mod / plugin).write_bytes(plugin_bytes(masters=["Skyrim.esm"]))
    profile = box.mo2 / "profiles" / "Default"
    (profile / "modlist.txt").write_text("+SkyUI\n+Armor Pack\n-Switched off\n", encoding="utf-8")
    (profile / "plugins.txt").write_text("*Armor Pack.esp\n*SkyUI_SE.esp\n", encoding="utf-8")
    box.save(tes5DataPath=str(skyrim))


def mo2_scripts(box):
    """Mod Organizer 2 holds every script source: SKSE's in a mod, the Creation Kit's in Overwrite; the game has none."""
    skyrim = box.root / "Skyrim" / "Data"
    skyrim.mkdir(parents=True)
    (skyrim / "Skyrim.esm").write_bytes(plugin_bytes())
    (skyrim.parent / "skse64_loader.exe").write_bytes(b"")
    box.make_mo2(b"[General]\ngameName=Skyrim Special Edition\nselected_profile=" + qt_bytes("Default")
                 + b"\ngamePath=" + qt_bytes(str(skyrim.parent)) + b"\n")
    skse, kit = box.mo2 / "mods" / "SKSE64" / "Scripts" / "Source", box.mo2 / "overwrite" / "Source" / "Scripts"
    for folder, names in ((skse, ("SKSE", "StringUtil", "UI", "Actor")), (kit, ("Debug", "Actor", "ObjectReference"))):
        folder.mkdir(parents=True)
        for name in names:
            (folder / f"{name}.psc").write_text(f"Scriptname {name} Hidden\n", encoding="utf-8")
    (box.mo2 / "profiles" / "Default" / "modlist.txt").write_text("+SKSE64\n", encoding="utf-8")
    box.save(tes5DataPath=str(skyrim))


def vortex_garbage(box):
    """Vortex's state database is damaged."""
    state = box.roaming / "Vortex" / "state.v2"
    state.mkdir(parents=True)
    (state / "000005.ldb").write_bytes(os.urandom(4096))
    (state / "000006.ldb").write_bytes(b"")
    (state / "000007.log").write_bytes(os.urandom(4096))


# ---------------------------------------------------------------------------
#  Mods the user drops on the window
# ---------------------------------------------------------------------------


def pack_7z(box, name: str, *options) -> None:
    """A good small mod packed by 7-Zip as `name` in the sandbox."""
    mod = box.root / "mod"
    (mod / "textures").mkdir(parents=True)
    (mod / "Dropped.esp").write_bytes(plugin_bytes(masters=["Oblivion.esm"]))
    (mod / "textures" / "a.dds").write_bytes(os.urandom(4096))
    subprocess.run([str(SEVENZIP_EXE), "a", str(box.root / name), ".", "-t7z", "-bd", "-y", *options], cwd=mod,
                   capture_output=True, check=True, **POPEN_FLAGS)


def drop_password(box):
    """A mod archive that needs a password."""
    pack_7z(box, "Locked.7z", "-psecret")


def drop_cut_off(box):
    """A mod archive whose download stopped half way."""
    pack_7z(box, "Half.7z")
    raw = (box.root / "Half.7z").read_bytes()
    (box.root / "Half.7z").write_bytes(raw[:len(raw) // 2])


def drop_web_page(box):
    """A "download" that is really the site's log-in page."""
    (box.root / "Page.7z").write_bytes(b"<!DOCTYPE html><html>Please log in to download</html>")


def drop_misnamed(box):
    """A good 7z archive whose name says .zip."""
    pack_7z(box, "Really7z.zip")


def drop_nested(box):
    """An archive holding only another archive."""
    pack_7z(box, "Inner.7z")
    with zipfile.ZipFile(box.root / "Outer.zip", "w") as zf:
        zf.write(box.root / "Inner.7z", "Inner.7z")


def drop_skyrim_mod(box):
    """A mod made for Skyrim, not for a game that is converted."""
    with zipfile.ZipFile(box.root / "ForSkyrim.zip", "w") as zf:
        zf.writestr("ForSkyrim.esp", SKYRIM_PLUGIN)


def deep_folder(box):
    """TESRACT unpacked deep down, on a PC with Windows' normal limit of 259 characters for a full path."""
    long_name = "the ruined house by the western gate of the old imperial trading post"
    box.data = box.root / ("Downloads " + "x" * (DEEP - len(str(box.root / "Downloads " / "TESRACT")))) / "TESRACT"
    box.data.mkdir(parents=True)
    box.save()
    mesh = box.root / "mesh.nif"
    mesh.write_bytes(b"x" * 64)
    write_bsa(box.game / "Oblivion - Meshes.bsa",
              [(chr(92).join(("meshes", "architecture", long_name, f"{long_name}.nif")), (str(mesh), 0, 64, True), False)])


def limited_python(folder: Path) -> Path:
    """A copy of this Python in `folder` that has Windows' normal path limit, whatever this PC allows."""
    folder.mkdir(parents=True, exist_ok=True)
    base = Path(sys.base_prefix)
    for dll in base.glob("*.dll"):
        shutil.copy2(dll, folder)
    exe = (base / "python.exe").read_bytes()
    unaware = re.sub(rb"<(\w+:)?longPathAware.*?</(\w+:)?longPathAware>", lambda m: b" " * len(m[0]), exe)
    (folder / "python.exe").write_bytes(unaware)
    return folder / "python.exe"


def first_questions(box):
    """The first start on a PC with a game: which games to keep, the settings, then the item models."""
    del box.settings["gamesAsked"], box.settings["itemModels"]
    box.save()


def close_while_running(box):
    """The window's close button pressed during a conversion, which waits in the build queue this process holds."""
    kernel = ctypes.windll.kernel32
    kernel.WaitForSingleObject(wintypes.HANDLE(kernel.CreateMutexW(None, False, heavy_lock.MUTEX_NAME)), 0)


# ---------------------------------------------------------------------------
#  What a report draws on
# ---------------------------------------------------------------------------


def yesterday(clock: str) -> float:
    """Yesterday at `clock` ("21:14"), in seconds."""
    hour, minute = map(int, clock.split(":"))
    day = datetime.date.today() - datetime.timedelta(days=1)
    return datetime.datetime(day.year, day.month, day.day, hour, minute).timestamp()


def dated(path: Path, text: str, when: float) -> None:
    """Write `text` to `path` as a file last changed at `when`."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    os.utime(path, (when, when))


def run_log(box, when: float, header: dict, lines=(), ending: str = "EXIT: OK") -> None:
    """A run log of a run that began at `when`; no `ending` is one that was stopped."""
    stamp = time.localtime(when)
    named = header.get("File") or "global"
    head = {"Started": time.strftime("%Y-%m-%d %H:%M:%S", stamp), "Version": "0.699", **header}
    text = [f"# {key + ':':9} {value}" for key, value in head.items()]
    text += [f"[   0:01.0    +0.0 ] {line}" for line in lines]
    text += [f"# Finished: {head['Started']}  (1s)  {ending}"] if ending else []
    dated(box.data / "logs" / f"run-{time.strftime('%Y%m%d-%H%M%S', stamp)}-{named}.log", "\n".join(text) + "\n", when)


def report_failed_run(box):
    """A conversion that fails, on a PC whose logs hold the master's last run, an install and a stopped run."""
    box.convert("Oblivion.esm", current_version())
    exported = box.data / "export" / "Small Mod.esp"
    exported.mkdir(parents=True)
    (exported / "_HEADER.txt").write_text("Master[0]=Oblivion.esm\n", encoding="utf-8")
    steps = [title for title, _key, _scope in PHASE_INFO.values()][:7]
    run_log(box, yesterday("09:12"), {"Command": "Convert", "File": "Oblivion.esm"}, steps)
    run_log(box, yesterday("18:05"), {"Command": "Convert", "File": "Small Mod.esp"}, steps[:1], ending="")
    run_log(box, yesterday("19:40"), {"Command": "Installing with Vortex", "Kind": "job"})
    box.save(outputDir="Q:\\Converted")


def report_played(box):
    """Three crashes: two in sessions Skyrim still has the Papyrus log of, one in a session whose log is gone."""
    box.convert("Oblivion.esm", current_version())
    box.make_mo2()
    (box.mo2 / "profiles" / "Default" / "modlist.txt").write_text("+Oblivion.esm", encoding="utf-8")
    run_log(box, yesterday("09:12"), {"Command": "Convert", "File": "Oblivion.esm"}, [PHASE_INFO["import"][0]])
    run_log(box, yesterday("19:40"), {"Command": "Installing with Vortex", "Kind": "job"})
    game = box.documents / "My Games" / "Skyrim Special Edition"
    for number, (began, ended) in enumerate((("20:02", "21:14"), ("18:50", "19:30"))):
        opened = time.strftime("%m/%d/%Y - %I:%M:%S%p", time.localtime(yesterday(began)))
        dated(game / "Logs" / "Script" / f"Papyrus.{number}.log", f"[{opened}] Papyrus log opened (PC)\n"
              f"[{opened}] Error: Cannot call Enable() on a None object\n", yesterday(ended))
    dated(game / "SKSE" / "skse64.log", "SKSE64 runtime: initialize\n", yesterday("20:01"))
    dated(game / "SKSE" / "LegacyRuntime.log", "[20:02:00] loaded\n", yesterday("21:13"))
    for when, module in ((yesterday("21:14"), "LegacyRuntime.dll"), (yesterday("19:30"), "SkyrimSE.exe"),
                         (yesterday("22:10") - 5 * 86400, "hdtSMP64.dll")):
        name = time.strftime("crash-%Y-%m-%d-%H-%M-%S.log", time.localtime(when))
        dated(game / "SKSE" / name, f"Unhandled exception at 0x7FF612345678 {module}+0123ABC\n", when)


#: {name: (builder, labels the window must show, *(label to click, labels it must then show))}.
SETUPS = {f.__name__: (f, *rest) for f, *rest in (
    (healthy, (*RAIL, "Small Mod.esp")),
    (first_start, RAIL),
    (settings_cut_off, RAIL),
    (settings_empty, RAIL),
    (settings_zeroed, RAIL),
    (settings_list, RAIL),
    (settings_notepad, (*RAIL, "Small Mod.esp")),
    (settings_wrong_types, (*RAIL, "Small Mod.esp")),
    (settings_read_only, (*RAIL, "Small Mod.esp")),
    (records_corrupt, (*RAIL, "Small Mod.esp")),
    (records_wrong_shape, (*RAIL, "Oblivion.esm")),
    (folder_not_writable, (*RAIL, "TESRACT can't save files here")),
    (output_deleted, (*RAIL, "Oblivion.esm", "Not converted", "!1 out of date")),
    (masters_plugin_deleted, (*RAIL, "Small Mod.esp"), ("Advanced", ("Masters",)), ("Masters", ("Back to automatic",))),
    (records_left_behind, (*RAIL, "Oblivion.esm", "!Up to date")),
    (nothing_to_convert_left, (*RAIL, "Small Mod.esp", "Up to date", "!1 out of date")),
    (output_drive_gone, (*RAIL, "Small Mod.esp"), ("Convert 1", ("Finished with errors",))),
    (output_is_file, (*RAIL, "Small Mod.esp"), ("Convert 1", ("Finished with errors",))),
    (added_mod_gone, (*RAIL, "Gone")),
    (added_zip_moved, (*RAIL, "Moved.esp"), ("Moved.esp", ("Convert 2",)), ("Convert 2", ("My Mod.zip has moved",))),
    (game_gone, RAIL),
    (game_junk, (*RAIL, "Small Mod.esp")),
    (game_of_skyrim, RAIL),
    (many_plugins, (*RAIL, "Mod 000.esp")),
    (mo2_garbage, (*RAIL, "Small Mod.esp")),
    (mo2_other_codepage, (*RAIL, "Small Mod.esp")),
    (mo2_drive_gone, (*RAIL, "Small Mod.esp")),
    (mo2_plugins, RAIL, ("Shared mods", ("Distant LOD",)), ("Plugins", ("Body slot patch", "SkyUI_SE.esp", "Armor Pack.esp"))),
    (mo2_scripts, RAIL, ("Dependencies", ("script sources installed", "!Skyrim Papyrus source headers"))),
    (vortex_garbage, (*RAIL, "Small Mod.esp")),
    (deep_folder, (*RAIL, "Oblivion.esm"), ("Convert 1", ("Folder path too long", "Move TESRACT"))),
    (first_questions, (*RAIL, "Keep these", "!Pick a class and birthsign"),
     ("Keep these", ("!Keep these", "Weapon and armor degradation and repair", "Birthsigns from", "!Drawing the menus")),
     ("Compare", ("The Lady",)), ("Close", ("!The Lady",)), ("Continue", ("Which item models should Oblivion use?", "!PLUGIN")),
     ("Select", ("PLUGIN",)),
     ("Dependencies", ("OUTPUT AND MOD MANAGER",))),
    (close_while_running, RAIL, ("Convert 1", ("Converting Oblivion.esm",)),
     ("close", ("Stop the conversion?",)), ("Keep running", ("!Stop the conversion?", "Converting Oblivion.esm"))),
    (report_failed_run, (*RAIL, "Report a problem"), ("Small Mod.esp", ("Convert 2",)),
     ("Oblivion.esm", ("Convert 1",)),
     ("Convert 1", ("Finished with errors", "Report this")),
     ("Report this", ("Which run?", "Finished", "Stopped", "Last run, Small Mod.esp builds on it", "!Installing with Vortex")),
     ("Read it", ("Converted plugins", "First errors in the chosen logs")), ("Back", ("Which run?",)),
     ("Create report", ("Your report is ready", "TESRACT report ", "Open GitHub", "Show file"))),
    (report_played, RAIL, ("Report a problem", ("Which run?", "In the report", "Read it")),
     ("The game crashed", ("Which crash?", "hdtSMP64.dll", "Runtime logs", "!No longer on this PC")),
     ("hdtSMP64.dll", ("No longer on this PC",)),
     ("Something is wrong in the game", ("Which game?", "When did you last see it?", "Oblivion · last run yesterday")),
     ("TESRACT or installing", ("Install log", "Window log", "Mod list and its order", "!Which game?"))),
    (drop_password, RAIL, ("drop:Locked.7z", ("Can't add this mod", "needs a password"))),
    (drop_cut_off, RAIL, ("drop:Half.7z", ("Can't add this mod", "Download it again"))),
    (drop_web_page, RAIL, ("drop:Page.7z", ("Can't add this mod", "web page"))),
    (drop_misnamed, RAIL, ("drop:Really7z.zip", ("Add Really7z.zip", "Dropped.esp"))),
    (drop_nested, RAIL, ("drop:Outer.zip", ("Can't add this mod", "Inner.7z"))),
    (drop_skyrim_mod, RAIL, ("drop:ForSkyrim.zip", ("Can't add this mod", "Skyrim"))),
)}
