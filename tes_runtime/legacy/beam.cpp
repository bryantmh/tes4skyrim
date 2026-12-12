#include "beam.h"

#include <cstdint>

#include "addresses.h"
#include "hook.h"
#include "ids.h"
#include "log.h"

namespace tesruntime {

namespace {

using OnLoadedFn = void (*)(void* beam);

OnLoadedFn g_origOnLoaded = nullptr;

// The engine's own setup, then the fade a fire-and-forget spell beam gets for one no spell cast.
void OnLoadedHook(void* beam) {
    g_origOnLoaded(beam);
    if (!At<void*>(beam, ActorField(ids::kOffProjectileSpell))) {
        At<std::uint32_t>(beam, ActorField(ids::kOffProjectileFlags)) |= ids::kProjectileFading;
    }
}

}  // namespace

bool InstallBeams() {
    auto* vt = reinterpret_cast<void**>(Resolve("BeamProjectile vtable", ids::kBeamProjectileVtable, nullptr));
    if (!vt) {
        Log("beams: the BeamProjectile vtable is unresolved; gun beams keep Skyrim's no-fade");
        return false;
    }
    g_origOnLoaded = reinterpret_cast<OnLoadedFn>(
        PatchVtableSlot(vt, IsVr() ? ids::kBeamOnLoadedSlotVr : ids::kBeamOnLoadedSlot, reinterpret_cast<void*>(&OnLoadedHook), "BeamProjectile on-loaded"));
    return g_origOnLoaded != nullptr;
}

}  // namespace tesruntime
