"""Where LegacyRuntime reads what the converter writes for it: one folder under SKSE/Plugins.

LegacyRuntime replaced TESRuntime, FalloutRuntime and MorrowindRuntime, which each read their own folder. A
rebuild deletes a plugin's copies there (tes5_import.runtime_sidecars); until then the runtime still reads them.

See: docs/reference/tes_runtime_fragments.md#legacy-sidecar-paths
"""

import os

#: The runtime's name: its DLL, its log and its folder.
RUNTIME_NAME = 'LegacyRuntime'

#: Its folder, relative to a Data folder (a plugin's output root).
SIDECAR_DIR = os.path.join('SKSE', 'Plugins', RUNTIME_NAME)

#: The runtimes it replaced, whose folders hold an older build's sidecars.
OLD_RUNTIMES = ('FalloutRuntime', 'MorrowindRuntime', 'TESRuntime')

#: Their folders, relative to a Data folder.
OLD_SIDECAR_DIRS = tuple(os.path.join('SKSE', 'Plugins', name) for name in OLD_RUNTIMES)
