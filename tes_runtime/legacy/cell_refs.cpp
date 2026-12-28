#include "cell_refs.h"

#include <windows.h>

#include <cstdint>

#include "addresses.h"
#include "engine.h"
#include "ids.h"

namespace tesruntime::mw {

namespace {

using LockFn = void (*)(void* lock, std::uint32_t unused);
using PersistentCellFn = void* (*)(void* world);

// A slot of a cell's reference set; an empty one has no `next`.
struct Slot {
    void* ref;
    void* next;
};

// BSSpinLock: the owning thread, and how often it holds the lock.
struct SpinLock {
    volatile LONG owner;
    volatile LONG held;
};

// What the engine's own callers inline to let go of a BSSpinLock.
void Unlock(SpinLock* lock) {
    if (lock->owner != static_cast<LONG>(GetCurrentThreadId())) return;
    if (lock->held != 1) {
        InterlockedDecrement(&lock->held);
        return;
    }
    lock->owner = 0;
    InterlockedCompareExchange(&lock->held, 0, 1);
}

void AddCell(void* cell, std::vector<void*>* out) {
    static const auto lock = reinterpret_cast<LockFn>(Resolve("BSSpinLock::Lock", ids::kSpinLock, nullptr));
    if (!cell || !lock) return;
    auto* guard = &At<SpinLock>(cell, ActorField(ids::kOffCellLock));
    lock(guard, 0);
    const auto* slots = At<const Slot*>(cell, ActorField(ids::kOffCellRefs));
    const std::uint32_t capacity = slots ? At<std::uint32_t>(cell, ActorField(ids::kOffCellRefCapacity)) : 0;
    for (std::uint32_t i = 0; i < capacity; ++i) {
        if (slots[i].next && slots[i].ref) out->push_back(slots[i].ref);
    }
    Unlock(guard);
}

void AddGrid(void* grid, std::vector<void*>* out) {
    const std::uint32_t side = grid ? At<std::uint32_t>(grid, ids::kOffGridLength) : 0;
    void* const* cells = side ? At<void* const*>(grid, ids::kOffGridCells) : nullptr;
    for (std::uint32_t i = 0; cells && i < side * side; ++i) {
        if (cells[i] && At<std::uint8_t>(cells[i], ids::kOffCellState) == ids::kCellAttached) AddCell(cells[i], out);
    }
}

}  // namespace

std::vector<void*> LoadedRefs() {
    static void* const* singleton = reinterpret_cast<void* const*>(Resolve("TES", ids::kTesSingleton, nullptr));
    static const auto persistent = reinterpret_cast<PersistentCellFn>(
        Resolve("TESWorldSpace::GetPersistentCell", ids::kWorldPersistentCell, nullptr));
    std::vector<void*> out;
    void* tes = singleton ? *singleton : nullptr;
    if (!tes) return out;
    if (void* interior = At<void*>(tes, ids::kOffTesInterior)) {
        AddCell(interior, &out);
        return out;
    }
    AddGrid(At<void*>(tes, ids::kOffTesGrid), &out);
    void* world = At<void*>(tes, ActorField(ids::kOffTesWorld));
    if (world && persistent) AddCell(persistent(world), &out);
    return out;
}

}  // namespace tesruntime::mw
