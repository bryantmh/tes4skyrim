// An actor that puts a spell away releases the spell's preload, and the
// engine then cancels the spell's queued load (QueuedMagicItem) by spinning
// until the load is no longer in flight. That release runs inside an AI job,
// and a load in flight can need a step only the main thread runs, while the
// main thread waits for that very job: the game hangs for good, one worker at
// 100 %. Seen when an actor readies and drops a spell within one real-time
// load, which a sped-up game does often and normal play almost never.
//
// The release's cancel is therefore bounded: after kMostWait of a load still
// in flight the cancel is given up. The load then finishes by itself and is
// freed by its last holder, as the release drops its own hold either way.
// See: docs/commentary/morrowind_runtime.md#a-spell-load-cancelled-in-flight

#include "game_calls_internal.h"

#include <chrono>
#include <cstdint>
#include <immintrin.h>

#include "hook.h"
#include "ids.h"
#include "log.h"

namespace tesruntime::mw {
namespace gamecalls {

namespace {

constexpr std::chrono::milliseconds kMostWait{1000};

using CancelFn = void (*)(void* manager, void* task, void* argument);
using PumpFn = void (*)(void* source, int* event);

CancelFn g_cancel = nullptr;
PumpFn g_pump = nullptr;

bool InFlight(void* task) {
    const std::int32_t state = At<std::int32_t>(task, ids::kOffIoTaskState);
    return state >= ids::kIoTaskClaimed && state <= ids::kIoTaskRunning;
}

// Waits as the engine's cancel does, pumping the manager, but not for ever.
void CancelPreloadHook(void* manager, void* task, void* argument) {
    const auto start = std::chrono::steady_clock::now();
    while (InFlight(task)) {
        if (std::chrono::steady_clock::now() - start > kMostWait) {
            Log("preload: a spell's load was still in flight after %lld ms -- left to finish by itself",
                static_cast<long long>(kMostWait.count()));
            return;
        }
        int event = 0;
        g_pump(&At<char>(manager, ids::kOffIoManagerEvents), &event);
        _mm_pause();
    }
    g_cancel(manager, task, argument);
}

}  // namespace

void InstallPreloadCalls() {
    const std::uintptr_t release = Resolve("MagicItem preload release", ids::kMagicItemReleasePreload, nullptr);
    const std::uintptr_t cancel = Resolve("IOManager cancel", ids::kIoManagerCancel, nullptr);
    g_pump = Native<PumpFn>("IOManager event pump", ids::kIoManagerPump);
    const std::uintptr_t site =
        release && cancel && g_pump ? FindCallTo(release, ids::kReleasePreloadScan, cancel) : 0;
    g_cancel = reinterpret_cast<CancelFn>(cancel);
    const bool patched =
        site && PatchCall(site, reinterpret_cast<void*>(&CancelPreloadHook), "spell preload cancel");
    Log("preload: a spell load cancelled in flight %s", patched ? "is waited for at most a second" : "NOT bounded");
}

}  // namespace gamecalls
}  // namespace tesruntime::mw
