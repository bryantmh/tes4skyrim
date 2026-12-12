// Where a plugin's files live: its name, its data folder under
// Data\SKSE\Plugins, and the SKSE log folder.

#pragma once

#include <string>

namespace tesruntime {

// Names the plugin ("LegacyRuntime", "CreatureRuntime", ...). The log file and
// the sidecar folder both take it, so it is set first thing in
// SKSEPlugin_Load, before OpenLog.
void SetPluginName(const char* name);
const std::string& PluginName();

// Data\SKSE\Plugins\<plugin name>\, with the trailing backslash: where the
// converter puts this plugin's sidecars. "" when the game path is unknown.
std::string SidecarDir();

// <game folder>\Data\SKSE\Plugins\, with the trailing backslash, "" when
// unknown. Built from the game exe, never this DLL's own path: a mod manager
// merges mods only under the game's Data folder.
// See: docs/commentary/morrowind_runtime.md#sidecar
std::string PluginsDir();

// The runtimes LegacyRuntime replaced, newest sidecars first. Each had its own
// DLL and its own folder under Data\SKSE\Plugins, where an older build of the
// converter still has sidecars and an old install may still have the DLL.
// See: docs/reference/tes_runtime_fragments.md#legacy-sidecar-paths
constexpr const char* kOldRuntimes[] = {"FalloutRuntime", "MorrowindRuntime", "TESRuntime"};

// `relative` (a file, or a folder with no trailing backslash) under `root`,
// a folder in Data\SKSE\Plugins\. When root lacks it, the same path in the
// old runtime folder `old` beside root -- every one of kOldRuntimes when
// `old` is null -- logged as DEPRECATED. root + relative when none has it.
std::string FindSidecar(const std::string& root, const std::string& relative,
                        const char* old = nullptr);

// FindSidecar under SidecarDir().
std::string SidecarFile(const std::string& name);

// The old runtime folder `old` beside `root` (trailing backslash), or "" when
// root is that folder or has no parent.
std::string OldFolderBeside(const std::string& root, const char* old);

// An integer setting from <plugin name>.ini in SidecarDir(), else
// (DEPRECATED) from the old runtimes' own ini files, else `fallback`.
int IniInt(const char* section, const char* key, int fallback);

// The SKSE log folder with a trailing backslash (My Games\Skyrim VR under
// SkyrimVR.exe, where SKSEVR and Papyrus log, else Skyrim Special Edition), or
// "" when Documents is unknown; every file a plugin writes for a human goes here.
std::wstring LogDir();

}  // namespace tesruntime
