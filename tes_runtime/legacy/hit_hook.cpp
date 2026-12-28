#include "hit_hook.h"

#include <vector>

#include "addresses.h"
#include "hook.h"
#include "ids.h"
#include "log.h"

namespace tesruntime {

namespace {

using ShouldQueueFn = bool (*)();

ApplyHitFn g_apply = nullptr;
ShouldQueueFn g_shouldQueue = nullptr;
std::vector<void (*)(void*, void*)> g_listeners;
void (*g_around)(void*, void*, ApplyHitFn) = nullptr;

void ApplyHitHook(void* actor, void* hitData) {
    if (!actor || !hitData || (g_shouldQueue && g_shouldQueue())) {
        g_apply(actor, hitData);
        return;
    }
    for (const auto listener : g_listeners) listener(actor, hitData);
    if (g_around) {
        g_around(actor, hitData, g_apply);
    } else {
        g_apply(actor, hitData);
    }
}

}  // namespace

bool InstallHitHook() {
    if (g_apply) return true;
    const std::uintptr_t apply = Resolve("Actor::ApplyHit", ids::kApplyHit, nullptr);
    if (!apply) return false;
    g_shouldQueue = reinterpret_cast<ShouldQueueFn>(Resolve("ShouldQueue3DTask", ids::kShouldQueue3DTask, nullptr));
    g_apply = reinterpret_cast<ApplyHitFn>(apply);
    if (PatchAllCalls(apply, reinterpret_cast<void*>(&ApplyHitHook), "ApplyHit") > 0) return true;
    g_apply = nullptr;
    return false;
}

void ListenForHits(void (*listener)(void* actor, void* hitData)) { g_listeners.push_back(listener); }

void GoAroundHits(void (*around)(void* actor, void* hitData, ApplyHitFn apply)) { g_around = around; }

}  // namespace tesruntime
