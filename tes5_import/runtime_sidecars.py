"""The runtime sidecars an import writes for one plugin: whatever the run did
not rewrite is deleted once it has written everything.

A plugin's sidecars are its `SKSE/Plugins/LegacyRuntime/<plugin>/` folder and
its `<plugin>.<kind>.json` files beside it; the same under the folders of the
runtimes LegacyRuntime replaced, which a rebuild never writes, so they always
go. They are swept after the write rather than cleared first, so an import
that fails partway deletes nothing.

See: docs/commentary/tes5_import_pipeline.md#stale-runtime-sidecars
"""

import os
import time

from core.runtime_paths import OLD_SIDECAR_DIRS, SIDECAR_DIR
from .dialogue.morrowind_sidecar import plugin_stem

#: Output ESM path -> when its import began; a sidecar older than that was not rewritten.
_RUNS = {}

#: Extensions of a plugin's `<plugin>.<kind><ext>` table beside its sidecar folder.
_TABLE_EXTS = ('.json', '.txt')

#: Seconds of slack for the filesystem's timestamp granularity.
_SLACK = 2.0


def begin_sidecar_run(output_path: str) -> None:
    """Note that an import of `output_path` starts now."""
    _RUNS[os.path.abspath(output_path)] = time.time()


def _plugin_folders(output_path: str) -> list:
    """The plugin's sidecar folder under LegacyRuntime's folder and each old runtime's."""
    root = os.path.dirname(output_path)
    stem = plugin_stem(os.path.basename(output_path))
    return [os.path.join(root, folder, stem) for folder in (SIDECAR_DIR, *OLD_SIDECAR_DIRS)]


def owned_sidecars(output_path: str) -> list:
    """Every runtime sidecar file belonging to the plugin at `output_path`."""
    stem = os.path.splitext(os.path.basename(output_path))[0]
    files = []
    for plugin_folder in _plugin_folders(output_path):
        files += [os.path.join(folder, name) for folder, _dirs, names in os.walk(plugin_folder)
                  for name in names]
        folder = os.path.dirname(plugin_folder)
        names = os.listdir(folder) if os.path.isdir(folder) else []
        files += [os.path.join(folder, name) for name in names
                  if name.startswith(stem + '.') and os.path.splitext(name)[1] in _TABLE_EXTS
                  and '.' not in os.path.splitext(name)[0][len(stem) + 1:]]
    return files


def sweep_stale_sidecars(output_path: str) -> int:
    """Delete the plugin's sidecars this run did not write, and the Morrowind
    folders that leaves empty. Nothing without `begin_sidecar_run`. Returns
    files deleted."""
    start = _RUNS.pop(os.path.abspath(output_path), None)
    if start is None:
        return 0
    stale = [path for path in owned_sidecars(output_path)
             if os.path.getmtime(path) < start - _SLACK]
    for path in stale:
        os.remove(path)
    for folder in _plugin_folders(output_path):
        for path in (folder, os.path.dirname(folder)):
            if os.path.isdir(path) and not os.listdir(path):
                os.rmdir(path)
    return len(stale)
