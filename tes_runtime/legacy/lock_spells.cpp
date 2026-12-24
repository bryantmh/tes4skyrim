#include "lock_spells.h"

#include <cstddef>
#include <cstdint>

#include "engine.h"
#include "ids.h"
#include "log.h"
#include "part.h"

namespace tesruntime {

namespace {

// What the engine hands a check: the MagicTarget first (1.6.1170 0x5c30c0).
struct TargetCheck {
    void* target;
};
using CheckFn = bool (*)(TargetCheck* check);
using TargetRefFn = void* (*)(void* target);

// MagicTarget's virtual that gives the reference it belongs to.
constexpr std::size_t kVtTargetRef = 2;
constexpr std::size_t kRefBase = 0x40;
constexpr std::uint8_t kContainer = 0x1c;
constexpr std::uint8_t kDoor = 0x1d;

// The archetypes' rows in the table, as MGEF DATA numbers them.
constexpr std::size_t kLockRow = 15;
constexpr std::size_t kOpenRow = 16;

bool HasLock(TargetCheck* check) {
    void* ref = check->target ? VCall<TargetRefFn>(check->target, kVtTargetRef)(check->target) : nullptr;
    void* base = ref ? At<void*>(ref, kRefBase) : nullptr;
    const std::uint8_t type = base ? At<std::uint8_t>(base, kFormType) : 0;
    return type == kDoor || type == kContainer;
}

bool g_engine = false;

void Load(const PartStart& start) { g_engine = start.engine; }

void OnMessage(SKSEMessagingInterface::Message* msg) {
    if (!g_engine || msg->type != SKSEMessagingInterface::kMessage_DataLoaded) return;
    Log("hooks: Open and Lock spells %s", InstallLockSpells() ? "installed" : "NOT installed");
}

}  // namespace

bool InstallLockSpells() {
    auto* table = reinterpret_cast<std::uintptr_t*>(Resolve("archetype checks", ids::kArchetypeChecks, nullptr));
    const std::uintptr_t lock = Resolve("Lock check", ids::kLockCheck, nullptr);
    const std::uintptr_t open = Resolve("Open check", ids::kOpenCheck, nullptr);
    if (!table || !lock || !open || table[kLockRow] != lock || table[kOpenRow] != open) return false;
    const CheckFn check = &HasLock;
    table[kLockRow] = table[kOpenRow] = reinterpret_cast<std::uintptr_t>(check);
    return true;
}

const Part& LockSpellsPart() {
    static const Part part = {"Lock spells", nullptr, Load, OnMessage};
    return part;
}

}  // namespace tesruntime
