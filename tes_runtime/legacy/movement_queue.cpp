#include "movement_queue.h"

#include <windows.h>

#include <atomic>
#include <cstdint>
#include <mutex>
#include <vector>

#include "addresses.h"
#include "hook.h"
#include "ids.h"
#include "log.h"
#include "ref_handle.h"
#include "settings.h"

namespace tesruntime {

namespace {

using QueueFn = void (*)(void* lists, void* actor);
using GetHandleFn = std::uint32_t* (*)(void* actor, std::uint32_t* out);
using PoolPopFn = std::uint32_t* (*)(void* pool);
using QueuePushFn = void (*)(void* queue, std::uint32_t* node);
using ControllerOfFn = void** (*)(void* actor);
using DrainFn = void (*)(void* controller);
using JobFn = void (*)(void* arg);
using UpdateNonHighFn = void (*)(void* lists, float delta, std::uint64_t arg3, std::uint64_t arg4);

QueueFn g_engineQueue = nullptr;
GetHandleFn g_getHandle = nullptr;
PoolPopFn g_poolPop = nullptr;
QueuePushFn g_queuePush = nullptr;
ControllerOfFn g_controllerOf = nullptr;
DrainFn g_drain = nullptr;
UpdateNonHighFn g_updateNonHigh = nullptr;
JobFn g_lowMessages = nullptr;
void* g_pool = nullptr;
void* g_queue = nullptr;

std::atomic<bool> g_enabled{true};
std::mutex g_mutex;
std::vector<std::uint32_t> g_overflow;
// Overflowing passes since the last log line, the most actors one of them deferred, and that line's tick.
int g_passes = 0;
std::size_t g_most = 0;
ULONGLONG g_loggedAt = 0;

// The engine's QueueMovementUpdate, except that an actor the empty pool turns
// away waits in g_overflow instead of running inline under the read lock.
// With [Stability] DeferredMovement=0 it is the engine's own function.
void QueueMovementUpdate(void* lists, void* actor) {
    if (!g_enabled.load(std::memory_order_relaxed)) {
        g_engineQueue(lists, actor);
        return;
    }
    std::uint32_t scratch = 0;
    const std::uint32_t handle = *g_getHandle(actor, &scratch);
    if (std::uint32_t* node = g_poolPop(g_pool)) {
        *node = handle;
        g_queuePush(g_queue, node);
        return;
    }
    std::lock_guard<std::mutex> guard(g_mutex);
    g_overflow.push_back(handle);
}

// Drains each deferred actor's movement controller as the engine drains its queue.
void DrainOverflow() {
    std::vector<std::uint32_t> handles;
    {
        std::lock_guard<std::mutex> guard(g_mutex);
        handles.swap(g_overflow);
        if (!handles.empty()) {
            ++g_passes;
            if (handles.size() > g_most) g_most = handles.size();
        }
        if (g_passes && GetTickCount64() - g_loggedAt >= 1000) {
            Log("movement queue: pool empty in %d pass(es), at most %zu actors deferred past the low-list lock",
                g_passes, g_most);
            g_passes = 0;
            g_most = 0;
            g_loggedAt = GetTickCount64();
        }
    }
    for (const std::uint32_t handle : handles) {
        void* actor = RefFromHandle(handle);
        if (!actor) continue;
        if (void* controller = *g_controllerOf(actor)) g_drain(controller);
        ReleaseRef(actor);
    }
}

void UpdateNonHighActors(void* lists, float delta, std::uint64_t arg3, std::uint64_t arg4) {
    g_updateNonHigh(lists, delta, arg3, arg4);
    DrainOverflow();
}

// The per-frame "Low messages" job: the engine drains its queue, then the overflow.
void LowMessagesJob(void* arg) {
    g_lowMessages(arg);
    DrainOverflow();
}

template <class Fn>
Fn ResolveAs(const char* name, std::uint64_t id) {
    return reinterpret_cast<Fn>(Resolve(name, id, nullptr));
}

}  // namespace

bool InstallMovementQueue() {
    const std::uintptr_t queue = Resolve("QueueMovementUpdate", ids::kQueueMovementUpdate, nullptr);
    const std::uintptr_t update = Resolve("UpdateNonHighActors", ids::kUpdateNonHighActors, nullptr);
    const std::uintptr_t job = Resolve("Low messages job", ids::kLowMessagesJob, nullptr);
    g_getHandle = ResolveAs<GetHandleFn>("Actor::GetHandle", ids::kActorGetHandle);
    g_poolPop = ResolveAs<PoolPopFn>("movement pool pop", ids::kMovementPoolPop);
    g_queuePush = ResolveAs<QueuePushFn>("movement queue push", ids::kMovementQueuePush);
    g_controllerOf = ResolveAs<ControllerOfFn>("Actor movement controller", ids::kActorMovementController);
    g_drain = ResolveAs<DrainFn>("movement controller drain", ids::kMovementControllerDrain);
    g_pool = reinterpret_cast<void*>(Resolve("movement pool", ids::kMovementPool, nullptr));
    g_queue = reinterpret_cast<void*>(Resolve("movement queue", ids::kMovementQueue, nullptr));
    g_updateNonHigh = reinterpret_cast<UpdateNonHighFn>(update);
    g_engineQueue = reinterpret_cast<QueueFn>(queue);
    if (!queue || !update || !job || !g_getHandle || !g_poolPop || !g_queuePush || !g_controllerOf || !g_drain || !g_pool ||
        !g_queue) {
        Log("movement queue: an address is unresolved -- NOT hooked");
        return false;
    }
    g_lowMessages = reinterpret_cast<JobFn>(PatchVtableSlot(reinterpret_cast<void**>(job), 0,
                                                            reinterpret_cast<void*>(&LowMessagesJob), "Low messages"));
    const int drains = g_lowMessages ? PatchAllCalls(update, reinterpret_cast<void*>(&UpdateNonHighActors),
                                                     "UpdateNonHighActors") : 0;
    const int queues = drains ? PatchAllCalls(queue, reinterpret_cast<void*>(&QueueMovementUpdate),
                                              "QueueMovementUpdate") : 0;
    Log("movement queue: job %s, %d drain and %d queue call(s) patched", g_lowMessages ? "wrapped" : "NOT wrapped",
        drains, queues);
    WatchSetting(kDeferredMovement, [](int on) {
        g_enabled.store(on != 0);
        Log("movement queue: overflow %s", on ? "deferred past the low-list lock" : "run inline, as the engine does");
    });
    return drains && queues;
}

}  // namespace tesruntime
