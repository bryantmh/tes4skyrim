"""The mods Install & play lists: every mod folder in output/.

A mod is a folder holding a plugin at its root (a game, an added mod, the start mod), or a folder a
Load order action writes, named in `ROLES` (the runtime DLLs, distant LOD, the UI, the body and journal
patches). Each is installed from its folder and zipped from it on demand for a manual install.
The files of a mod leave out what only the converter reads (`SIDECAR_SUFFIXES`, `SIDECAR_NAMES`).
See: docs/commentary/core_gui.md#mod-managers
"""

import hashlib
import json
import os
import zipfile
from dataclasses import dataclass
from pathlib import Path

from asset_convert.lod.bake_record import BAKE_RECORD_NAME
from asset_convert.remaster.install import MOD_NAMES as REMASTERED_ITEMS
from asset_convert.sources.hybrid_assets import MOD_NAME as HYBRID_MOD
from asset_convert.sources.stage_stamp import STAMP_NAME
from core.gui.destinations import ENDERAL, SKYRIM
from tes4_export.morrowind_patch import PATCH_NAME as MORROBLIVION_PATCH
from tes4_export.redguard_pack import MOD_NAME as REDGUARD_OVERHAUL

from output_layout import FINISHED_DIR_NAME, SUMMARY_NAME, finished_dir, ledger_file, write_mod_zip

#: Plugin file extensions, masters first when a mod's plugins are listed.
PLUGIN_EXTS = (".esm", ".esl", ".esp")
#: Files beside a plugin that only the converter reads.
SIDECAR_SUFFIXES = (".manifest.json", ".liptext.txt", ".voicemap.txt", ".voicecopies.txt")
#: Converter-only files (packer records, LOD bake record, stage stamps), and the dev patch.
SIDECAR_NAMES = frozenset({SUMMARY_NAME.lower(), "music_tracks.json", "tesgameselect_nonehrimstart.esp",
                           ".bsa_pack_manifest.json", ".bsa_pack_discarded.txt", BAKE_RECORD_NAME,
                           STAMP_NAME})
#: Mods that install first and last; every other sits between, in name order.
FIRST, LAST = ("TESRuntime",), ("AutoConvertLOD",)
#: The files that play the converted Nehrim by Enderal's leveling: part of its mod there, never one of their own.
NEHRIM_IN_ENDERAL = "Nehrim Enderal Progression"
#: Folders in output/ that are not mods (Finished Mods, and `sibling_lod.MERGED_DIR_NAME` lowercase).
NOT_MODS = frozenset({FINISHED_DIR_NAME.lower(), "zzz merged sibling lod", NEHRIM_IN_ENDERAL.lower()})
#: What each load-order mod is, shown beside its name; these folders are mods without a plugin at their root.
ROLES = {"TESRuntime": "SKSE runtime", "CreatureRuntime": "Creature runtime", "HavokWorldSize": "Havok world size",
         "TESGameSelect": "Start mod", "EnderalGameSelect": "Enderal start mod",
         "AutoConvertLOD": "Distant LOD", "Oblivion UI": "Oblivion UI",
         SKYRIM.body_patch: "Body patch", ENDERAL.body_patch: "Enderal body patch", "Quest Journal Stage Text": "Journal patch",
         HYBRID_MOD: "Morroblivion assets", REDGUARD_OVERHAUL: "Redguard models",
         **dict.fromkeys(REMASTERED_ITEMS.values(), "Item models")}
#: A mod made for one converted game -> that game's plugin.
COMPANION_OF = {**{mod: plugin for plugin, mod in REMASTERED_ITEMS.items()},
                HYBRID_MOD: "Morrowind.esm", MORROBLIVION_PATCH: "Morrowind_ob.esm", REDGUARD_OVERHAUL: "Redguard.esm"}
#: The fields of a `summarize` result, and the saved summary's key for those of a mod with parts left out.
SUMMARY_FIELDS, SHARES = frozenset({"count", "size", "mtime", "digest"}), "shares"
#: Seconds of slack when a zip's time is compared with its files' (the two clocks differ by under 2 s).
SLACK = 2


@dataclass(frozen=True)
class Mod:
    """One installable mod: its output folder, the zip a manual install makes of it, the paths left out of it, and a
    second folder whose files install with it."""

    name: str
    folder: Path
    zip: Path
    skip: frozenset = frozenset()
    extra: Path | None = None

    def folders(self) -> list:
        """The folders its files come from."""
        return [self.folder, *([self.extra] if self.extra and self.extra.is_dir() else [])]

    def share(self) -> str:
        """What tells this share of the mod from the whole one, or ""."""
        parts = [*self.skip, *([self.extra.name] if self.extra else [])]
        return digest(parts) if parts else ""


def _has_plugin(folder) -> bool:
    """Whether `folder` holds a plugin file at its root."""
    return any(e.is_file() and e.name.lower().endswith(PLUGIN_EXTS) for e in os.scandir(folder))


def list_mods(out_root) -> list:
    """Every mod in `out_root` in install order: the runtime first, LOD last."""
    out_root = Path(out_root)
    zips = out_root / FINISHED_DIR_NAME
    found = {}
    for entry in os.scandir(out_root) if out_root.is_dir() else []:
        wanted = entry.is_dir() and entry.name.lower() not in NOT_MODS
        if wanted and (entry.name in ROLES or _has_plugin(entry.path)):
            found[entry.name] = Mod(entry.name, Path(entry.path), zips / f"{entry.name}.zip")
    middle = sorted((n for n in found if n not in FIRST + LAST), key=str.lower)
    return [found[n] for n in [*(n for n in FIRST if n in found), *middle, *(n for n in LAST if n in found)]]


def is_ours(rel: str) -> bool:
    """Whether a file of a mod folder belongs in the installed mod."""
    name = rel.rsplit("/", 1)[-1].lower()
    return name not in SIDECAR_NAMES and not name.endswith(SIDECAR_SUFFIXES)


def games_in(mod: Mod) -> list:
    """The plugins that tell which game a mod belongs to: the one it was made for, else those at its root."""
    if mod.name in COMPANION_OF:
        return [COMPANION_OF[mod.name]]
    return [e.name for e in os.scandir(mod.folder) if e.is_file() and e.name.lower().endswith(PLUGIN_EXTS)]


def _tree_files(root, skip=frozenset()) -> list:
    """[(relative path with /, path, size, mtime_ns)] for every shipped file under `root` but those in `skip`.

    A folder or file that vanishes while it is read (a pack deleting loose copies) is skipped.
    """
    out, stack = [], [(str(root), "")]
    while stack:
        folder, prefix = stack.pop()
        try:
            with os.scandir(folder) as it:
                entries = [e for e in it if f"{prefix}{e.name}".lower() not in skip]
        except FileNotFoundError:
            continue
        stack += [(e.path, f"{prefix}{e.name}/") for e in entries if e.is_dir(follow_symlinks=False)]
        for e in entries:
            if e.is_file() and is_ours(f"{prefix}{e.name}"):
                try:
                    st = e.stat()
                except FileNotFoundError:
                    continue
                out.append((f"{prefix}{e.name}", Path(e.path), st.st_size, st.st_mtime_ns))
    return out


def _zip_names(path: Path) -> list:
    """Every file name in the zip at `path`."""
    with zipfile.ZipFile(path) as zf:
        return [i.filename for i in zf.infolist() if not i.is_dir()]


def files(mod: Mod) -> list:
    """The mod's files as (relative path, source path, size, mtime_ns), sorted by path."""
    return sorted(entry for folder in mod.folders() for entry in _tree_files(folder, mod.skip))


def digest(names) -> str:
    """A fingerprint of a set of file names."""
    return hashlib.sha1("|".join(sorted(names)).encode("utf-8")).hexdigest()


def summarize(entries: list) -> dict:
    """What identifies one state of a mod's files: how many, how big, the newest time and a fingerprint of the names."""
    return {"count": len(entries), "size": sum(e[2] for e in entries), "mtime": max((e[3] for e in entries), default=0),
            "digest": digest(e[0] for e in entries)}


def _plugin_newer(folder: Path, saved: Path) -> bool:
    """Whether a plugin at `folder`'s root changed after `saved` was written (a tool edited it in place)."""
    since = saved.stat().st_mtime
    return any(e.is_file() and e.name.lower().endswith(PLUGIN_EXTS) and e.stat().st_mtime > since
               for e in os.scandir(folder))


def _saved_summary(path: Path) -> dict:
    """The summary file at `path`, or {} when it cannot be read."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def summary(mod: Mod) -> dict:
    """The mod's `summarize` result: its saved one when the folder has it, else read from the files and saved.

    See: docs/commentary/core_gui.md#install-summaries
    """
    path = ledger_file(mod.folder, SUMMARY_NAME)
    saved = _saved_summary(path)
    shares = saved.pop(SHARES, {})
    found = shares.get(mod.share(), {}) if mod.share() else saved
    if set(found) == SUMMARY_FIELDS and not any(_plugin_newer(folder, path) for folder in mod.folders()):
        return found
    return save_summary(mod, files(mod))


def save_summary(mod: Mod, entries: list) -> dict:
    """Summarize `entries` (the mod's files, freshly read) and save that as the mod's summary; returns it.

    A share of the mod (`Mod.share`) is saved beside the whole mod's summary.
    """
    found = summarize(entries)
    try:
        path = ledger_file(mod.folder, SUMMARY_NAME)
        saved = _saved_summary(path)
        shares = saved.pop(SHARES, {})
        saved = {**saved, SHARES: {**shares, mod.share(): found}} if mod.share() else {**found, SHARES: shares}
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(saved), encoding="utf-8")
    except OSError:
        pass
    return found


def plugins(rels) -> list:
    """The plugins at the root of a mod, masters first."""
    roots = [r for r in rels if "/" not in r and r.lower().endswith(PLUGIN_EXTS)]
    return sorted(roots, key=lambda r: (not r.lower().endswith(PLUGIN_EXTS[:2]), r.lower()))


def zip_state(mod: Mod, summary: dict) -> str:
    """"ready" when the zip holds exactly the mod's files and is newer than them, else "missing" or "stale"."""
    if not mod.zip.is_file():
        return "missing"
    if mod.zip.stat().st_mtime + SLACK < summary["mtime"] / 1e9:
        return "stale"
    return "ready" if digest(_zip_names(mod.zip)) == summary["digest"] else "stale"


def build_zip(mod: Mod, entries: list, out_root, log) -> Path:
    """Zip a folder mod's files into Finished Mods; returns the zip."""
    target = finished_dir(out_root) / mod.zip.name
    log(f"Zipping {mod.name}: {len(entries):,} files")

    def _progress(count, _name):
        """Thousands of files: report every 2000th."""
        if count % 2000 == 0:
            log(f"  {count:,} of {len(entries):,}")

    write_mod_zip(target, [(rel, src) for rel, src, _s, _m in entries], _progress)
    return target
