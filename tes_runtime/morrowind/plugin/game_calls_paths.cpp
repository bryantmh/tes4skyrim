// A sped-up game asks its background pathfinder for routes faster than the
// path workers, which run in real time, can serve them. Past
// iMaxQueuedPathingRequests the engine REFUSES a request instead of queueing
// it, the actor's path arbiter is left "failed" with the request still held,
// and a Must Complete package never asks again: the actor stands for good on
// a valid package. The pace tick hands such an
// arbiter the engine's own "build the path" message again, so the request is
// queued as it would have been. Nothing here runs in an unclamped game.
// See: docs/commentary/tes5_import_package.md#the-pathing-queue-cap

#include "game_calls_internal.h"

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <iterator>
#include <unordered_map>

#include "ids.h"
#include "log.h"

namespace tesruntime::mw {
namespace gamecalls {

namespace {

using Clock = std::chrono::steady_clock;

// Real time a refusal is left to the package's own retry before the first
// ask, doubling with each ask that did not take, to this many doublings.
constexpr std::chrono::milliseconds kFirstAsk{250};
constexpr int kMaxDoublings = 5;

using ControllerSlotFn = void** (*)(void* actor);
using InterfaceFn = void* (*)(void* controller, const void* name);
using ArbiterMessageFn = void (*)(void* arbiter, int code, bool* handled);
using SpinLockFn = void (*)(void* lock);

ControllerSlotFn g_controllerSlot = nullptr;
const void* g_pathingStateName = nullptr;
void* g_arbiterVtable = nullptr;
void* g_plainRequestVtable = nullptr;
ArbiterMessageFn g_arbiterMessage = nullptr;
SpinLockFn g_lock = nullptr;
SpinLockFn g_unlock = nullptr;

// An actor's refusals: when the current wait began, the asks that were queued since, and when it was last
// seen failed. The asks outlive a queued-then-failed build, so a route that does not exist backs off.
struct Refusal {
    Clock::time_point since;
    Clock::time_point lastSeen;
    int asks = 0;
    bool known = false;
};
constexpr std::chrono::seconds kForgetAfter{30};
// The asks since the last log line, and when that was.
constexpr std::chrono::seconds kReportEvery{10};
int g_asked = 0;
Clock::time_point g_reported;

// The actors seen refused in the last kForgetAfter, by FormID.
std::unordered_map<std::uint32_t, Refusal> g_refused;

// The actor's path arbiter, or null when its pathing state is not one.
void* ArbiterOf(void* actor) {
    void** slot = g_controllerSlot(actor);
    void* controller = slot ? *slot : nullptr;
    if (!controller) return nullptr;
    void* state = VCall<InterfaceFn>(controller, ids::kMovementInterfaceSlot)(controller, g_pathingStateName);
    if (!state) return nullptr;
    void* arbiter = static_cast<char*>(state) - ids::kOffArbiterPathingState;
    return At<void*>(arbiter, 0) == g_arbiterVtable ? arbiter : nullptr;
}

// The plain request an arbiter holds failed, or null. A combat request (or any other subclass) is left alone:
// it points into combat data that can be gone once it has failed, and building it again crashed a path worker.
void* RefusedRequest(void* arbiter) {
    if (At<std::uint32_t>(arbiter, ids::kOffArbiterState) != ids::kArbiterFailed) return nullptr;
    void* request = At<void*>(arbiter, ids::kOffArbiterRequest);
    return request && At<void*>(request, 0) == g_plainRequestVtable ? request : nullptr;
}

// Sends the build message under the arbiter's own lock, as its update does.
void AskAgain(void* arbiter, void* request) {
    void* lock = &At<char>(arbiter, ids::kOffArbiterLock);
    g_lock(lock);
    if (RefusedRequest(arbiter) == request) {
        bool handled = false;
        g_arbiterMessage(arbiter, ids::kArbiterBuildPath, &handled);
    }
    g_unlock(lock);
}

// Whether this actor's refusal has waited out its delay; a first sighting starts the wait.
bool Due(Refusal& refusal, Clock::time_point now) {
    refusal.lastSeen = now;
    if (!refusal.known) {
        refusal.known = true;
        refusal.since = now;
        return false;
    }
    return now - refusal.since >= kFirstAsk * (1 << std::min(refusal.asks, kMaxDoublings));
}

}  // namespace

void RetryRefusedPaths() {
    if (!g_arbiterMessage) return;
    const Clock::time_point now = Clock::now();
    ForEachHighActor([&](void* actor) {
        void* arbiter = ArbiterOf(actor);
        void* request = arbiter ? RefusedRequest(arbiter) : nullptr;
        if (!request) return;
        const std::uint32_t formId = FormIdOf(actor);
        Refusal& refusal = g_refused[formId];
        if (!Due(refusal, now)) return;
        AskAgain(arbiter, request);
        // Still failed at once = the queue was full again: the next pass asks anew, at no cost in delay.
        if (RefusedRequest(arbiter) == request) return;
        if (refusal.asks == 0) LogVerbose("paths: %08X's refused route is asked for again", formId);
        ++g_asked;
        refusal.since = now;
        ++refusal.asks;
    });
    if (g_asked && now - g_reported > kReportEvery) {
        Log("paths: %d refused route(s) asked for again", g_asked);
        g_asked = 0;
        g_reported = now;
    }
    for (auto it = g_refused.begin(); it != g_refused.end();) {
        it = now - it->second.lastSeen > kForgetAfter ? g_refused.erase(it) : std::next(it);
    }
}

void InstallPathCalls() {
    g_controllerSlot = Native<ControllerSlotFn>("Actor movement controller", ids::kActorMovementController);
    g_pathingStateName =
        reinterpret_cast<const void*>(Resolve("IMovementQueryPathingState name", ids::kPathingStateName, nullptr));
    g_arbiterVtable =
        reinterpret_cast<void*>(Resolve("MovementPathManagerArbiter vtable", ids::kPathArbiterVtable, nullptr));
    g_lock = Native<SpinLockFn>("BSSpinLock lock", ids::kSpinLockLock);
    g_unlock = Native<SpinLockFn>("BSSpinLock unlock", ids::kSpinLockUnlock);
    g_plainRequestVtable =
        reinterpret_cast<void*>(Resolve("PathingRequest vtable", ids::kPathingRequestVtable, nullptr));
    const bool all = g_plainRequestVtable && g_controllerSlot && g_pathingStateName && g_arbiterVtable && g_lock && g_unlock;
    if (all) g_arbiterMessage = Native<ArbiterMessageFn>("path arbiter message", ids::kPathArbiterMessage);
    Log("paths: refused routes %s", g_arbiterMessage ? "are asked for again in a paced game" : "NOT retried");
}

}  // namespace gamecalls
}  // namespace tesruntime::mw
