// One part of LegacyRuntime (tes/, fallout/, morrowind/): what the entry
// point (legacy/plugin.cpp) calls on it. SKSE gives a plugin one message
// listener and one set of co-save callbacks, so the entry point owns both and
// hands each part its share. Every hook but `load` may be null.
// See: tes_runtime/README.md#for-developers

#pragma once

#include <cstdint>
#include <string>

#include "skse_abi.h"

namespace tesruntime {

// What the entry point resolved before any part loads.
struct PartStart {
    const SKSEInterface* skse = nullptr;
    SKSEMessagingInterface* messaging = nullptr;
    // ResolveEngine() succeeded: the shared engine services are bound.
    bool engine = false;
};

struct Part {
    // For the log: "TES", "Fallout", "Morrowind".
    const char* name = "";
    // On a pre-AE runtime (SE 1.5.97, VR), adds the part's proven addresses to
    // g_versionDb. Before ResolveEngine and every load.
    void (*addPreAe)(std::uint32_t runtime) = nullptr;
    // SKSEPlugin_Load: install what needs no loaded game data.
    void (*load)(const PartStart& start) = nullptr;
    // Every SKSE message (kMessage_DataLoaded, kMessage_NewGame, ...).
    void (*message)(SKSEMessagingInterface::Message* msg) = nullptr;
    // Papyrus hands the VM over.
    void (*vm)(void* vm) = nullptr;
    // The co-save: write the part's records; take a record of a type the
    // part owns (true when taken); after every record of a load, whether this
    // part took one; a revert (a load about to happen, or a new game).
    void (*save)(SKSESerializationInterface* intfc) = nullptr;
    bool (*loadRecord)(SKSESerializationInterface* intfc, std::uint32_t type, std::uint32_t version,
                       const std::string& body) = nullptr;
    void (*loaded)(bool tookRecord) = nullptr;
    void (*revert)() = nullptr;
};

// The parts, each defined in its own folder's <part>_part.cpp; weapon condition's in legacy/condition.cpp.
const Part& TesPart();
const Part& FalloutPart();
const Part& MorrowindPart();
const Part& ConditionPart();
const Part& SpellmakingPart();
const Part& LockSpellsPart();
const Part& QuestMarkersPart();
const Part& PlayerVoicePart();
const Part& BattleMusicPart();
const Part& WorldMapPart();

}  // namespace tesruntime
