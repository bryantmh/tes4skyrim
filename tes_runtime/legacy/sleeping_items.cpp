#include "sleeping_items.h"

#include <cstdint>

#include "addresses.h"
#include "engine.h"
#include "hook.h"
#include "ids.h"
#include "log.h"
#include "peers.h"

namespace tesruntime {

namespace {

// hkpEntity: its simulation island, and its motion's type.
constexpr std::size_t kEntityIsland = 0x130;
constexpr std::size_t kEntityMotionType = 0x160;
constexpr std::uint8_t kMotionFixed = 5;
// hkpSimulationIsland: the size of its entity array, and its state bits (0 while asleep).
constexpr std::size_t kIslandEntities = 0x68;
constexpr std::size_t kIslandState = 0x32;
constexpr std::uint8_t kIslandActive = 3;

constexpr std::size_t kAddEntitiesLength = 0x100;

using AddBatchFn = void (*)(void* world, void* const* entities, int count, int activation);
using SplitIslandFn = void (*)(void* world, void* island);

AddBatchFn g_addBatch = nullptr;
SplitIslandFn g_splitIsland = nullptr;
void** g_player = nullptr;

bool InFallout() {
    void* player = *g_player;
    void* cell = player ? At<void*>(player, ids::kOffRefCell) : nullptr;
    const auto fallout = PeerCalls().falloutForm;
    return cell && fallout && fallout(At<std::uint32_t>(cell, kFormID));
}

// bhkWorld::AddEntities' own batch add, then the split New Vegas makes next (FalloutNV.exe 0x00c674d0). The bodies
// that move share one island; those that touch stay together.
void AddBatchHook(void* world, void* const* entities, int count, int activation) {
    g_addBatch(world, entities, count, activation);
    for (int i = 0; i < count; ++i) {
        if (At<std::uint8_t>(entities[i], kEntityMotionType) == kMotionFixed) continue;
        void* island = At<void*>(entities[i], kEntityIsland);
        const int together = island ? At<std::int32_t>(island, kIslandEntities) : 0;
        const bool asleep = island && !(At<std::uint8_t>(island, kIslandState) & kIslandActive);
        if (!asleep || together < 2 || !InFallout()) return;
        g_splitIsland(world, island);
        LogVerbose("items: %d loose bodies added together sleep apart", together);
        return;
    }
}

}  // namespace

bool InstallSleepingItems() {
    const std::uintptr_t add = Resolve("bhkWorld::AddEntities", ids::kWorldAddEntities, nullptr);
    const std::uintptr_t batch = Resolve("hkpWorld::addEntityBatch", ids::kAddEntityBatch, nullptr);
    g_splitIsland = reinterpret_cast<SplitIslandFn>(
        Resolve("hkpWorldOperationUtil::splitSimulationIsland", ids::kSplitIsland, nullptr));
    g_player = reinterpret_cast<void**>(Resolve("PlayerCharacter singleton", ids::kPlayerSingleton, nullptr));
    if (!add || !batch || !g_splitIsland || !g_player) return false;
    g_addBatch = reinterpret_cast<AddBatchFn>(batch);
    const std::uintptr_t call = FindCallTo(add, kAddEntitiesLength, batch);
    return call && PatchCall(call, reinterpret_cast<void*>(&AddBatchHook), "bhkWorld::AddEntities' batch add");
}

}  // namespace tesruntime
