#include "gun_npc_aim.h"

#include <algorithm>
#include <mutex>
#include <unordered_map>

#include "addresses.h"
#include "engine.h"
#include "fire.h"
#include "guns.h"
#include "peers.h"

namespace tesruntime {

namespace {

// fCombatIronSightsRangeMult's default (GECK.exe); neither master sets it.
constexpr float kRangeMult = 5.0f;
// fAnimationDefaultBlend: the pose crossfade, as the player's zoom takes.
constexpr float kBlendSeconds = 0.2f;
constexpr float kMaxStepSeconds = 0.25f;
constexpr std::size_t kRefPosition = 0x54;
constexpr float kBlendEdge = 0.001f;  // never exactly on a blender child's anchor

struct Aim {
    bool aimed = false;
    float blend = 0.0f;
};
// By runtime FormID: a pointer kept between ticks may be gone.
std::unordered_map<std::uint32_t, Aim> g_aims;
std::mutex g_lock;

bool Wants(void* actor, const GunTraits& gun) {
    const auto targetOf = PeerCalls().combatTarget;
    void* target = targetOf ? targetOf(actor) : nullptr;
    if (!target || gun.thrown) return false;
    const float* a = &At<float>(actor, kRefPosition);
    const float* b = &At<float>(target, kRefPosition);
    const float range = gun.sightUsage * kRangeMult;
    float squared = 0.0f;
    for (int i = 0; i < 3; ++i) squared += (a[i] - b[i]) * (a[i] - b[i]);
    return squared > range * range;
}

// One actor's step; false once it is back at the hip with nothing to aim at.
bool Step(void* actor, Aim& aim, float step) {
    const GunTraits* gun = HeldGun(actor);
    if (!gun) return false;
    aim.aimed = Wants(actor, *gun);
    const float goal = aim.aimed ? 1.0f : 0.0f;
    aim.blend = aim.blend < goal ? std::min(goal, aim.blend + step) : std::max(goal, aim.blend - step);
    SetActorAim(actor, *gun, aim.blend <= 0.0f ? 0.0f : std::clamp(aim.blend, kBlendEdge, 1.0f - kBlendEdge));
    return aim.aimed || aim.blend > 0.0f;
}

}  // namespace

void NpcAimNote(void* actor) {
    const GunTraits* gun = HeldGun(actor);
    if (!gun) return;
    const bool aimed = Wants(actor, *gun);
    {
        std::lock_guard<std::mutex> lock(g_lock);
        g_aims[At<std::uint32_t>(actor, kFormID)].aimed = aimed;
    }
    SetActorAimClips(actor, *gun, aimed);
}

void NpcAimTick() {
    static long long last = 0;
    const float step = SecondsSince(&last, kMaxStepSeconds) / kBlendSeconds;
    std::lock_guard<std::mutex> lock(g_lock);
    for (auto it = g_aims.begin(); it != g_aims.end();) {
        void* actor = g_api.lookupForm ? g_api.lookupForm(it->first) : nullptr;
        it = actor && Step(actor, it->second, step) ? std::next(it) : g_aims.erase(it);
    }
}

bool NpcAims(void* actor) {
    std::lock_guard<std::mutex> lock(g_lock);
    const auto found = g_aims.find(At<std::uint32_t>(actor, kFormID));
    return found != g_aims.end() && found->second.aimed;
}

}  // namespace tesruntime
