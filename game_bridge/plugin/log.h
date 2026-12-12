// Plugin log, TESGameBridge.log in the SKSE log folder (tesruntime::LogDir),
// beside the Papyrus logs the project already reads for diagnosis.

#pragma once

namespace bridge {

void OpenLog();
void Log(const char* fmt, ...);
void CloseLog();

}  // namespace bridge
