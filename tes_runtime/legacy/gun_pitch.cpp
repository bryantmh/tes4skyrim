#include "gun_pitch.h"

#include <cmath>
#include <cstdint>

#include "addresses.h"
#include "engine.h"
#include "engine_ids.h"
#include "fire.h"
#include "guns.h"
#include "zoom.h"

namespace tesruntime {

namespace {

// FalloutNV.exe 1.4.0.525 defaults; no FO3/FNV master overrides them.
constexpr float kHandFollowMult = 0.85f;        // fFirstPersonHandFollowMult
constexpr float kChaseSeconds = 2.0f;           // fFirstPersonHandChaseSeconds, back to the mult
constexpr float kChaseSecondsAttack = 0.05f;    // fFirstPersonHandChaseSecondsAttack, up to 1
constexpr float kMaxFrameSeconds = 0.1f;
constexpr float kDegrees = 57.29578f;
// ActorState's second word on 1.6.x (ActorField): the weapon state in bits 5-7,
// read by Actor.IsWeaponDrawn; 2 drawing, 5 sheathing.
constexpr std::size_t kActorState2 = 0xcc;
constexpr std::uint32_t kWeaponStateMask = 0xe0;
constexpr std::uint32_t kDrawing = 2u << 5, kSheathing = 5u << 5;

struct Follow {
    bool acting = false;   // a fire or reload clip
    bool on = false;       // bTES4GunHandFollow as last written
    float blend = kHandFollowMult;
    long long last = 0;
};

Follow g_follow;

bool Moving(void* player) {
    const std::uint32_t state = At<std::uint32_t>(player, ActorField(kActorState2)) & kWeaponStateMask;
    return state == kDrawing || state == kSheathing;
}

// FNV's chase: the blend moves by its distance to the target times dt over
// the chase time, never past the target.
void Chase(float target, float dt) {
    if (g_follow.blend == target) return;
    const float step = (target - g_follow.blend) * dt / (target == 1.0f ? kChaseSecondsAttack : kChaseSeconds);
    g_follow.blend += step;
    if ((step < 0.0f && g_follow.blend < target) || (step > 0.0f && g_follow.blend > target)) {
        g_follow.blend = target;
    }
}

// The arm pitch FNV gives a look pitch (radians, down positive): the look,
// less the angle between the look and the level times (1 - blend). The graph's
// PitchOffset is down negative, so the tick writes it negated.
float ArmPitch(float look) {
    const float c = std::cos(look);
    const float level = std::acos(c * c < 1.0f ? c * c : 1.0f) * (1.0f - g_follow.blend);
    return look - (look < 0.0f ? -level : level);
}

}  // namespace

void GunPitchNoteAction(bool acting) {
    g_follow.acting = acting;
}

void GunPitchTick(void* player) {
    void* gun = player ? PlayerGun() : nullptr;
    const bool on = gun && IsFalloutGun(gun);
    if (!on) {
        if (g_follow.on && player) SetActorGraphInt(player, "bTES4GunHandFollow", 0);
        g_follow = Follow();
        return;
    }
    const float dt = SecondsSince(&g_follow.last, kMaxFrameSeconds);
    Chase(g_follow.acting || ZoomAimed() || Moving(player) ? 1.0f : kHandFollowMult, dt);
    SetActorGraphFloat(player, "fTES4GunHandPitch", -ArmPitch(At<float>(player, ids::kOffRefRotX)) * kDegrees);
    SetActorGraphInt(player, "bTES4GunHandFollow", 1);
    g_follow.on = true;
}

}  // namespace tesruntime
