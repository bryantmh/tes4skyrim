// See test_list_locks.h.

#include "test_list_locks.h"

#include <windows.h>

#include <cstddef>
#include <cstdint>

#include "addresses.h"
#include "engine.h"
#include "hook.h"
#include "ids.h"
#include "log.h"
#include "ref_handle.h"

namespace tesruntime {

namespace {

using AddToListFn = void (*)(void* lists, std::uint32_t* handle, std::int32_t level);
using QueueActorFn = void (*)(void* lists, void* actor);

// The engine's recursive lock: its owner's thread id, then its count (a writer adds the high bit).
struct EngineLock {
    volatile LONG owner;
    volatile LONG state;
};

constexpr LONG kWriteHeld = static_cast<LONG>(0x80000001);
// The bytes of the actor process set-up that hold the call.
constexpr std::size_t kSetUpBytes = 0x300;
// Milliseconds the array lock is waited for; a frame's list pass holds it for a few.
constexpr ULONGLONG kPatienceMs = 200;

AddToListFn g_addToList = nullptr;
QueueActorFn g_queueActor = nullptr;
EngineLock* g_pendingLock = nullptr;
EngineLock* g_arrayLock = nullptr;

bool Mine(const EngineLock* lock) { return static_cast<DWORD>(lock->owner) == GetCurrentThreadId(); }

// Write-locks the arrays as the engine does; false when `kPatienceMs` pass with another thread inside.
bool LockArrays() {
    const ULONGLONG until = GetTickCount64() + kPatienceMs;
    while (InterlockedCompareExchange(&g_arrayLock->state, kWriteHeld, 0) != 0) {
        if (GetTickCount64() >= until) return false;
        Sleep(0);
    }
    InterlockedExchange(&g_arrayLock->owner, static_cast<LONG>(GetCurrentThreadId()));
    return true;
}

void UnlockArrays() {
    InterlockedExchange(&g_arrayLock->owner, 0);
    InterlockedExchange(&g_arrayLock->state, 0);
}

// Hands the actor to the pending list, as the engine does itself when an AI job creates one.
void QueueInstead(void* lists, std::uint32_t handle) {
    void* actor = RefFromHandle(handle);
    if (!actor) return;
    g_queueActor(lists, actor);
    ReleaseRef(actor);
    Log("test: list locks crossed; actor handle %08x queued for the main thread", handle);
}

void AddToListGuarded(void* lists, std::uint32_t* handle, std::int32_t level) {
    if (!Mine(g_pendingLock) || Mine(g_arrayLock)) {
        g_addToList(lists, handle, level);
        return;
    }
    if (!LockArrays()) {
        QueueInstead(lists, *handle);
        return;
    }
    g_addToList(lists, handle, level);
    UnlockArrays();
}

}  // namespace

void InstallListLockGuard() {
    const std::uintptr_t add = Resolve("ProcessLists add", ids::kListsAddActor, nullptr);
    const std::uintptr_t setUp = Resolve("Actor process set-up", ids::kActorProcessSetUp, nullptr);
    g_addToList = reinterpret_cast<AddToListFn>(add);
    g_queueActor = reinterpret_cast<QueueActorFn>(Resolve("ProcessLists queue", ids::kListsQueueActor, nullptr));
    g_pendingLock = reinterpret_cast<EngineLock*>(Resolve("pending list lock", ids::kListsPendingLock, nullptr));
    g_arrayLock = reinterpret_cast<EngineLock*>(Resolve("list array lock", ids::kListsArrayLock, nullptr));
    const bool found = add && setUp && g_queueActor && g_pendingLock && g_arrayLock;
    const std::uintptr_t site = found ? FindCallTo(setUp, kSetUpBytes, add) : 0;
    const bool on = site && PatchCall(site, reinterpret_cast<void*>(&AddToListGuarded), "ProcessLists add");
    Log("test: list lock guard %s", on ? "on" : "NOT on");
}

}  // namespace tesruntime
