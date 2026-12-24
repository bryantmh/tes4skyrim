// A save made before LegacyRuntime: what an old runtime wrote into its
// co-save under its own id. SKSE hands a plugin only the records saved under
// the one id it registers, so LegacyRuntime (which kept MorrowindRuntime's
// 'MWRT') reads TESRuntime's 'TES4' records out of the .skse file itself.
// See: docs/reference/tes_runtime_fragments.md#old-co-saves

#pragma once

#include <cstdint>
#include <string>
#include <vector>

namespace tesruntime {

// The co-save id LegacyRuntime saves under: MorrowindRuntime's, kept so the state of every save made with it
// loads as before.
constexpr std::uint32_t kRuntimeCoSaveId = 'MWRT';

struct CoSaveRecord {
    std::uint32_t type = 0;
    std::uint32_t version = 0;
    std::string body;
};

// The records plugin `id` wrote into the co-save of the save named `saveName`
// (kMessage_PreLoadGame's name, with or without ".ess"). Empty when that
// co-save cannot be found or holds nothing under `id`.
std::vector<CoSaveRecord> ReadOldCoSave(const std::string& saveName, std::uint32_t id);

// The same, from a co-save file's bytes. Exposed for the tests.
std::vector<CoSaveRecord> CoSaveRecords(const std::string& file, std::uint32_t id);

}  // namespace tesruntime
