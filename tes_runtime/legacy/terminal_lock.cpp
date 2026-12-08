#include "terminal_lock.h"

#include <cstdint>

#include "addresses.h"
#include "ids.h"
#include "log.h"
#include "terminal.h"

namespace tesruntime::fallout {

namespace {

using ActivateTextFn = bool (*)(void* base, void* ref, void* text);
using GetLockFn = void* (*)(void* ref);

ActivateTextFn g_activatorText = nullptr;
ActivateTextFn g_doorText = nullptr;
GetLockFn g_getLock = nullptr;

bool Locked(void* ref) {
    void* lock = g_getLock(ref);
    return lock && (At<std::uint8_t>(lock, ids::kOffLockFlags) & ids::kLockLocked);
}

// A locked terminal placement takes the door's text; every other activator keeps its own.
bool ActivateTextHook(void* base, void* ref, void* text) {
    if (ref && IsTerminal(base) && Locked(ref)) return g_doorText(base, ref, text);
    return g_activatorText(base, ref, text);
}

}  // namespace

bool InstallTerminalLocks() {
    g_getLock = reinterpret_cast<GetLockFn>(Resolve("TESObjectREFR::GetLock", ids::kRefGetLock, nullptr));
    g_doorText = reinterpret_cast<ActivateTextFn>(
        Resolve("TESObjectDOOR::GetActivateText", ids::kDoorActivateText, nullptr));
    const std::uintptr_t vtable = Resolve("TESObjectACTI vtable", ids::kActivatorVtable, nullptr);
    const std::uintptr_t doorVtable = Resolve("TESObjectDOOR vtable", ids::kDoorVtable, nullptr);
    const bool doorSlot = doorVtable && g_doorText &&
                          At<void*>(reinterpret_cast<void*>(doorVtable), ids::kActivateTextSlot) ==
                              reinterpret_cast<void*>(g_doorText);
    if (!g_getLock || !doorSlot) {
        Log("terminals: the door's activate text or GetLock is unresolved; no lock on the HUD");
        return false;
    }
    g_activatorText = reinterpret_cast<ActivateTextFn>(SwapVtableSlot(
        "TESObjectACTI::GetActivateText", vtable, ids::kActivateTextSlot,
        Resolve("TESObjectACTI::GetActivateText", ids::kActivatorActivateText, nullptr),
        reinterpret_cast<void*>(&ActivateTextHook)));
    Log("terminals: a locked terminal's lock %s on the HUD", g_activatorText ? "shows" : "does NOT show");
    return g_activatorText != nullptr;
}

}  // namespace tesruntime::fallout
