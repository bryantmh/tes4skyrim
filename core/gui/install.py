"""Installing the converted mods with a mod manager, without zips: each mod's files are hardlinked from
output/ into the manager's mods or staging folder (copied file by file when that folder is on another
drive).

A `tesract-<mod>.json` in each installed mod lists exactly the files placed, and the stamp of the source they
came from. Reinstalling places new files and removes the ones the source no longer has; uninstalling one
mod removes only its listed files (a hardlink removed leaves the output file alone). MO2 lists the mods in
the profile's modlist.txt and plugins.txt, in install order (the LAST installed has the highest
priority, so LOD wins); MO2 rewrites those when it exits, so it must be closed while we write them.
Vortex lists a mod only once it is in its state database, so the mods are registered through Vortex's
own `--set` command line, with Vortex closed; a deployed mod's files leave the Data folder first.
See: docs/commentary/core_gui.md#mod-managers
"""

import datetime
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from core.gui import install_mods as mods, vortex_deploy, vortex_state
from core.gui.destinations import SKYRIM
from core.mo2 import Mo2, nxm_handler
from core.subprocess_flags import POPEN_FLAGS
from core.user_files import ANSI, read_lines, write_lines

#: DEPRECATED marker name every mod shared, so they conflicted; read and removed until no install has it.
OLD_MARKER = "tesract.json"
#: Vortex's id for Skyrim SE, the game every Vortex function here means unless told another.
VORTEX_GAME = SKYRIM.vortex
#: An ini line naming a setting it leaves unset, with the setting's default.
UNSET_LINE = re.compile(r";(\w+)=(\d+)")
#: Files between progress lines while placing a big mod.
LOG_EVERY = 5000
#: Vortex's state key of a mod's staging folder, the field its start-up check requires.
VORTEX_MOD_PATH = "persistent###mods###{game}###{name}###installationPath"
#: Vortex's state key of a mod's display name.
VORTEX_MOD_NAME = "persistent###mods###{game}###{name}###attributes###name"
#: Vortex's state key of the folder it found a game in.
VORTEX_GAME_PATH = "settings###gameMode###discovered###{game}###path"
#: Vortex's state path of a game's "deployment needed" flag.
VORTEX_NEED_DEPLOY = "persistent.deployment.needToDeploy.{game}"

# ---------------------------------------------------------------------------
#  Placing files
# ---------------------------------------------------------------------------


def volume(path) -> int:
    """The volume id of the nearest existing folder at or above `path`, or -1 when none can be read."""
    path = Path(path).absolute()
    while not path.exists() and path != path.parent:
        path = path.parent
    try:
        return path.stat().st_dev
    except OSError:
        return -1


def same_volume(a, b) -> bool:
    """Whether two paths are on one drive, so hardlinks between them can work."""
    return volume(a) == volume(b) != -1


def drive_notice(out_root, targets: list) -> str:
    """Dependencies' warning for each (label, folder) of `targets` on another drive than `out_root`; "" when none."""
    out = Path(out_root)
    lines = []
    for label, folder in targets:
        if folder and not same_volume(out, folder):
            there = Path(folder).drive or str(folder)
            lines.append(f"The output folder is on {out.absolute().drive or out}, but {label} ({folder}) is on "
                         f"{there}. Installing will copy the files instead of hardlinking them; put the output "
                         f"folder on {there} to avoid that.")
    return " ".join(lines)


def _same_copy(src: Path, dst: Path) -> bool:
    """Whether `dst` is a copy of `src` by size and time."""
    a, b = src.stat(), dst.stat()
    return a.st_size == b.st_size and a.st_mtime_ns == b.st_mtime_ns


def is_settings(rel: str) -> bool:
    """Whether a mod's file is an SKSE plugin's settings, which the running game writes to."""
    rel = rel.lower()
    return rel.startswith("skse/plugins/") and rel.endswith(".ini")


def _unset_lines(text: str) -> set:
    """(section, key, value) of every `;key=number` line: a setting the ini names but leaves to the converter."""
    section, out = "", set()
    for line in text.splitlines():
        if line.startswith("["):
            section = line.strip()
        elif found := UNSET_LINE.fullmatch(line.strip()):
            out.add((section, *found.groups()))
    return out


def _free_defaults(src: Path, dst: Path) -> None:
    """Comment out the lines of the kept ini `dst` that only repeat the default of a setting `src` now leaves to the
    converter. A line below its own commented one is the player's and stays.

    See: docs/commentary/tes_runtime_settings.md#converter-choices
    """
    text = dst.read_bytes().decode("utf-8", "surrogateescape")
    named = {(section, key) for section, key, _value in _unset_lines(text)}
    free = {entry for entry in _unset_lines(src.read_bytes().decode("utf-8", "surrogateescape")) if entry[:2] not in named}
    section, lines = "", text.splitlines(keepends=True)
    for i, line in enumerate(lines):
        if line.startswith("["):
            section = line.strip()
        elif (section, *line.strip().partition("=")[::2]) in free:
            lines[i] = ";" + line
    if (freed := "".join(lines)) != text:
        dst.write_bytes(freed.encode("utf-8", "surrogateescape"))


def _place_settings(src: Path, dst: Path) -> None:
    """Give `dst` its own copy of settings file `src`, keeping one the player may have changed.

    See: docs/commentary/enderal.md#own-settings
    """
    if dst.exists() and not os.path.samefile(src, dst):
        _free_defaults(src, dst)
        return
    dst.unlink(missing_ok=True)
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)


def _place(src: Path, dst: Path, link: bool) -> bool:
    """Make `dst` a hardlink to `src` (a copy when `link` is false or linking fails); True when it is a hardlink."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        if os.path.samefile(src, dst):
            return True
        if not link and _same_copy(src, dst):
            return False
        dst.unlink()
    if link:
        try:
            os.link(src, dst)
            return True
        except OSError:
            pass
    shutil.copy2(src, dst)
    return False


def _place_tree(entries: list, dest: Path, link: bool, log) -> str:
    """Place every file of a folder mod under `dest`; returns "link" or "copy" for what was done."""
    for i, (rel, src, _size, _mtime) in enumerate(entries, 1):
        if is_settings(rel):
            _place_settings(src, dest / rel)
        elif link and not _place(src, dest / rel, True):
            link = False
            log("  Hardlinks are not possible here: copying the rest")
        elif not link:
            _place(src, dest / rel, False)
        if i % LOG_EVERY == 0:
            log(f"  {i:,} of {len(entries):,}")
    return "link" if link else "copy"


def marker_path(mods_dir, name: str) -> Path:
    """The file listing what we installed of mod `name`, named per mod so no two mods conflict over it."""
    return Path(mods_dir) / name / f"tesract-{name}.json"


def read_marker(mods_dir, name: str) -> dict:
    """The marker of an installed mod, or {} when it is not installed by us."""
    for path in (marker_path(mods_dir, name), Path(mods_dir) / name / OLD_MARKER):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
    return {}


def _inside(dest: Path, rel: str) -> Path:
    """`dest / rel`, refusing anything that would leave `dest`."""
    target = (dest / rel).resolve()
    if dest.resolve() not in target.parents:
        raise ValueError(f"{rel} is outside {dest}")
    return target


def _prune(dest: Path, rels) -> None:
    """Remove the folders `rels` left empty, deepest first, and `dest` itself when nothing else is in it."""
    folders = {dest / Path(rel).parent for rel in rels}
    for folder in sorted({p for f in folders for p in [f, *f.parents] if dest in p.parents or p == dest},
                         key=lambda p: len(p.parts), reverse=True):
        try:
            folder.rmdir()
        except OSError:
            pass


def _remove_files(dest: Path, rels) -> None:
    """Delete the listed files under `dest` (hardlinks: only the link goes), then the folders they emptied."""
    for rel in rels:
        _inside(dest, rel).unlink(missing_ok=True)
    _prune(dest, rels)


def install_mod(mods_dir, mod: mods.Mod, entries: list, link: bool, log) -> list:
    """Install one mod under `mods_dir`; returns its plugins (masters first)."""
    dest = Path(mods_dir) / mod.name
    old = read_marker(mods_dir, mod.name)
    if old and "files" not in old:
        shutil.rmtree(dest, ignore_errors=True)
    _remove_files(dest, set(old.get("files", ())) - {e[0] for e in entries})
    dest.mkdir(parents=True, exist_ok=True)
    log(f"Installing {mod.name}: {len(entries):,} files")
    how = _place_tree(entries, dest, link, log)
    rels = [e[0] for e in entries]
    marker_path(mods_dir, mod.name).write_text(
        json.dumps({"stamp": mods.summarize(entries), "files": rels, "mode": how}), encoding="utf-8")
    if (dest / OLD_MARKER).is_file():
        log(f"  DEPRECATED {OLD_MARKER} replaced by {marker_path(mods_dir, mod.name).name}")
        (dest / OLD_MARKER).unlink()
    return mods.plugins(rels)


def install_all(mods_dir, wanted: list, out_root, log) -> dict:
    """Install every (mod, entries) of `wanted` under `mods_dir`; returns {name: plugins}.

    Links when output and `mods_dir` share a drive; otherwise copies, and says so.
    """
    link = same_volume(out_root, mods_dir)
    if not link:
        log(f"{mods_dir} is on another drive than the output folder: copying instead of hardlinking")
    Path(mods_dir).mkdir(parents=True, exist_ok=True)
    return {mod.name: install_mod(mods_dir, mod, entries, link, log) for mod, entries in wanted}


def mod_status(mods_dir, mod: mods.Mod, summary: dict) -> str:
    """"new", "update" or "installed" for one mod in a mods folder."""
    marker = read_marker(mods_dir, mod.name)
    if not marker:
        return "new"
    return "installed" if marker.get("stamp") == summary else "update"


def uninstall_mod(mods_dir, name: str, log) -> list:
    """Remove mod `name` we installed under `mods_dir` (only its listed files); returns its plugins."""
    marker, dest = read_marker(mods_dir, name), Path(mods_dir) / name
    if not marker:
        return []
    log(f"Removing {name} from {mods_dir}")
    if "files" in marker:
        marker_path(mods_dir, name).unlink(missing_ok=True)
        (dest / OLD_MARKER).unlink(missing_ok=True)
        _remove_files(dest, marker["files"])
    else:
        shutil.rmtree(dest, ignore_errors=True)
    return mods.plugins(marker.get("files", ()))


# ---------------------------------------------------------------------------
#  Mod Organizer 2
# ---------------------------------------------------------------------------

def running(image: str) -> bool:
    """True while a program named `image` (for example ModOrganizer.exe) is running."""
    if sys.platform != "win32":
        return False
    out = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {image}", "/NH"], capture_output=True,
                         text=True, **POPEN_FLAGS).stdout
    return image in out


def mo2_running() -> bool:
    """True while ModOrganizer.exe is running."""
    return running("ModOrganizer.exe")


def _write_modlist(profile: Path, names: list, enable: set) -> None:
    """Put `names` at the top of modlist.txt, last name highest: those in `enable` on, the rest as the user left them."""
    path = profile / "modlist.txt"
    ours = {n.lower() for n in names}
    was_on = {ln[1:].strip().lower() for ln in read_lines(path) if ln.startswith("+")}
    lines = [ln for ln in read_lines(path) if ln[1:].strip().lower() not in ours]
    head = [ln for ln in lines if ln.startswith("#")]
    rest = [ln for ln in lines if not ln.startswith("#")]
    listed = ["+" + n if n in enable or n.lower() in was_on else "-" + n for n in reversed(names)]
    write_lines(path, head + listed + rest)


def _write_plugins(profile: Path, plugins: list, enable: set) -> None:
    """Put `plugins` at the end of plugins.txt and loadorder.txt, in order: those in `enable` on, the rest as left."""
    ours = {p.lower() for p in plugins}
    path = profile / "plugins.txt"
    was_on = {ln[1:].strip().lower() for ln in read_lines(path) if ln.startswith("*")}
    kept = [ln for ln in read_lines(path) if ln.lstrip("*").strip().lower() not in ours]
    listed = [f"*{p}" if p in enable or p.lower() in was_on else p for p in plugins]
    write_lines(path, kept + listed, ANSI)
    order = profile / "loadorder.txt"
    if order.exists():
        kept = [ln for ln in read_lines(order) if ln.strip().lower() not in ours]
        write_lines(order, kept + plugins)


def mo2_install(mo2: Mo2, wanted: list, order: list, out_root, log) -> None:
    """Install `wanted` (mod, entries) pairs in MO2 and list every mod of ours in install order.

    `order` is every mod in install order: the profile lists all of ours, so a later partial install
    keeps LOD above the rest. Only the installed mods and their plugins are switched on; the others keep
    the user's choice. Raises when MO2 is open.
    """
    if mo2_running():
        raise RuntimeError("Close Mod Organizer first: it rewrites its mod list when it exits.")
    installed = install_all(mo2.mods, wanted, out_root, log)
    ours = [m.name for m in order if read_marker(mo2.mods, m.name)]
    plugins = [p for name in ours for p in mods.plugins(read_marker(mo2.mods, name).get("files", ()))]
    profile = mo2.profile_dir()
    profile.mkdir(parents=True, exist_ok=True)
    _write_modlist(profile, ours, set(installed))
    _write_plugins(profile, plugins, {p for names in installed.values() for p in names})


def mo2_uninstall(mo2: Mo2, names: list, log) -> None:
    """Remove the mods `names` we installed from MO2, and their lines from the profile's lists.

    MO2's virtual Data folder deploys nothing into the game, so this is the whole uninstall. Raises when MO2 is open.
    """
    if mo2_running():
        raise RuntimeError("Close Mod Organizer first: it rewrites its mod list when it exits.")
    plugins = {p.lower() for name in names for p in uninstall_mod(mo2.mods, name, log)}
    names = {n.lower() for n in names}
    profile = mo2.profile_dir()
    for file_name, test in (("modlist.txt", lambda ln: ln[1:].strip().lower() in names),
                            ("plugins.txt", lambda ln: ln.lstrip("*").strip().lower() in plugins),
                            ("loadorder.txt", lambda ln: ln.strip().lower() in plugins)):
        path = profile / file_name
        if path.exists():
            write_lines(path, [ln for ln in read_lines(path) if not test(ln)],
                        ANSI if file_name == "plugins.txt" else "utf-8")


def mo2_launch(mo2: Mo2) -> bool:
    """Start the instance's game through SKSE in MO2; False when MO2's executable is unknown."""
    if mo2.exe is None or not mo2.exe.is_file():
        return False
    instance = "" if mo2.portable else mo2.dir.name
    subprocess.Popen([str(mo2.exe), f"moshortcut://{instance}:{mo2.skse_title()}"], cwd=str(mo2.exe.parent))
    return True


# ---------------------------------------------------------------------------
#  Vortex
# ---------------------------------------------------------------------------

def find_vortex() -> str:
    """Vortex.exe, from the nxm handler it registers or its default folder; "" when absent."""
    candidates = [Path(nxm_handler()),
                  Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Black Tree Gaming Ltd" / "Vortex"
                  / "Vortex.exe"]
    return next((str(p) for p in candidates if p.name.lower() == "vortex.exe" and p.is_file()), "")


def vortex_staging(saved: str, game: str = VORTEX_GAME) -> str:
    """The saved staging folder, else the one Vortex's own settings name, else ""."""
    return saved or vortex_state.staging_folder(game)


def vortex_owns(staging: str, game: str = VORTEX_GAME) -> bool:
    """Whether `staging` is the staging folder Vortex itself uses (so registering mods there makes sense)."""
    own = vortex_state.staging_folder(game)
    return bool(own) and os.path.normcase(os.path.normpath(own)) == os.path.normcase(os.path.normpath(staging))


def _vortex_key(game: str, name: str, *leaf: str) -> str:
    """Vortex's dotted state path of a mod's field (dots in the name escaped as Vortex's parser expects)."""
    return ".".join(["persistent", "mods", game, name.replace(".", r"\."), *leaf])


def vortex_fields(name: str, when: str, game: str = VORTEX_GAME) -> dict:
    """{state path: value} making Vortex list `name` (a folder in its staging) as an installed mod."""
    leaves = {("id",): name, ("installationPath",): name, ("state",): "installed", ("type",): "",
              ("attributes", "name"): name, ("attributes", "logicalFileName"): name,
              ("attributes", "installTime"): when}
    return {_vortex_key(game, name, *leaf): value for leaf, value in leaves.items()}


def vortex_set_args(names: list, when: str = "", game: str = VORTEX_GAME) -> list:
    """The `-s path=value` arguments registering each mod in Vortex (the values are JSON)."""
    when = when or datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    pairs = [f"{path}={json.dumps(value)}" for name in names
             for path, value in vortex_fields(name, when, game).items()]
    return [arg for pair in pairs for arg in ("-s", pair)]


def vortex_del_args(names: list, game: str = VORTEX_GAME) -> list:
    """The `--del path` arguments removing each mod's registration from Vortex."""
    return [arg for name in names for arg in ("--del", _vortex_key(game, name))]


def vortex_cli(exe: str, args: list, log) -> None:
    """Run Vortex's own command line (it edits its state and quits); Vortex must be closed."""
    if running("Vortex.exe"):
        raise RuntimeError("Close Vortex first: it holds its mod list open and rewrites it when it exits.")
    env = {k: v for k, v in os.environ.items() if k != "ELECTRON_RUN_AS_NODE"}
    done = subprocess.run([exe, *args], capture_output=True, text=True, timeout=120, env=env, **POPEN_FLAGS)
    if done.returncode:
        log(f"Vortex exited with {done.returncode}: {done.stderr.strip()[-300:]}")


def vortex_register(exe: str, names: list, log, game: str = VORTEX_GAME) -> None:
    """List the installed mods in Vortex, one start per mod, and check each was saved.

    See: docs/commentary/core_gui.md#vortex-staging
    """
    log("Registering the mods with Vortex")
    for name in names:
        vortex_cli(exe, vortex_set_args([name], game=game), log)
        if vortex_unlisted([name], game):
            raise RuntimeError(f"Vortex did not save {name}: close Vortex and install it again.")


def vortex_half_saved(names: list, game: str = VORTEX_GAME) -> list:
    """The mods of `names` Vortex has a name for but no `installationPath` (a start-up "state is invalid").

    See: docs/commentary/core_gui.md#vortex-staging
    """
    def field(key, name):
        """One of the mod's saved fields."""
        return vortex_state.read_setting(key.format(game=game, name=name))
    return [n for n in names if field(VORTEX_MOD_NAME, n) == n and field(VORTEX_MOD_PATH, n) != n]


def vortex_unlisted(names: list, game: str = VORTEX_GAME) -> list:
    """The mods of `names` Vortex does not list as installed (no saved `installationPath`)."""
    return [n for n in names if vortex_state.read_setting(VORTEX_MOD_PATH.format(game=game, name=n)) != n]


def vortex_install(exe: str, staging: str, wanted: list, everything: list, out_root, log,
                   game: str = VORTEX_GAME) -> list:
    """Stage each (mod, entries) of `wanted` in Vortex's `staging`; register the mods Vortex does not list yet.

    An update to a mod Vortex lists needs only its files, so it goes ahead with Vortex open; a new mod
    (or one Vortex holds half-saved, from `everything`'s names) needs Vortex's command line, which needs
    Vortex closed, so that alone refuses up front. Returns the names registered.
    See: docs/commentary/core_gui.md#vortex-staging
    """
    names = [m.name for m, _e in wanted]
    owned = bool(exe) and vortex_owns(staging, game)
    others = [n for n in everything if n not in names]
    new = vortex_unlisted(names, game) + vortex_half_saved(others, game) if owned else []
    if new and running("Vortex.exe"):
        raise RuntimeError(f"Close Vortex first to add new mods ({', '.join(new)}): it holds its mod list "
                           "open. Updates to mods it already lists install with it open.")
    install_all(staging, wanted, out_root, log)
    if new:
        vortex_register(exe, new, log, game)
    return new


def vortex_unregister(exe: str, names: list, log, game: str = VORTEX_GAME) -> None:
    """Take the uninstalled mods out of Vortex's list."""
    log("Removing the mods from Vortex")
    vortex_cli(exe, vortex_del_args(names, game), log)


def vortex_data_dir(fallback: str, game: str = VORTEX_GAME) -> str:
    """The Data folder Vortex deploys `game` into (its found game folder's), else `fallback`."""
    folder = vortex_state.read_setting(VORTEX_GAME_PATH.format(game=game))
    return str(Path(folder) / "Data") if isinstance(folder, str) and folder else fallback


def _vortex_notice(name: str, done) -> str:
    """What the user must still do in Vortex after `name` left Data, or ""."""
    lines = []
    if done.redeploy:
        lines.append(f"{len(done.redeploy):,} file(s) {name} replaced are also in other mods, for example "
                     f"{done.redeploy[0]}. Open Vortex and deploy to put them back.")
    if done.kept:
        lines.append(f"{len(done.kept):,} file(s) of {name} were changed in the Data folder after Vortex deployed "
                     f"them, so they were left there, for example {done.kept[0]}.")
    return " ".join(lines)


def vortex_uninstall(exe: str, staging: str, data_dir: str, name: str, log, game: str = VORTEX_GAME) -> str:
    """Uninstall mod `name` from Vortex's own staging: its deployed files out of `data_dir`, its folder, its entry.

    Vortex must be closed. Returns what the user must still do in Vortex, or "".
    See: docs/commentary/core_gui.md#vortex-deployed-uninstall
    """
    if running("Vortex.exe"):
        raise RuntimeError("Close Vortex first: it holds its mod list open and rewrites it when it exits.")
    done = vortex_deploy.undeploy(data_dir, staging, name, game) if data_dir else vortex_deploy.Undeployed()
    if done.removed:
        log(f"Took {done.removed:,} deployed file(s) of {name} out of {data_dir}")
    uninstall_mod(staging, name, log)
    if exe:
        vortex_unregister(exe, [name], log, game)
        if done.redeploy:
            vortex_cli(exe, ["-s", f"{VORTEX_NEED_DEPLOY.format(game=game)}=true"], log)
    return _vortex_notice(name, done)


def vortex_launch(vortex: str, game: str = VORTEX_GAME) -> None:
    """Open Vortex on `game`, where the mods are enabled, deployed and the game started."""
    subprocess.Popen([vortex, "--game", game])


