#include "thrown.h"

#include <cstdint>
#include <mutex>
#include <vector>

#include "addresses.h"
#include "engine.h"
#include "fire.h"
#include "ids.h"
#include "log.h"
#include "peers.h"
#include "ref_handle.h"

namespace tesruntime {

namespace {

using InitHavokFn = void (*)(void* ref);
using NodeFlagFn = void (*)(void* node, bool a, bool b);
using MotionFn = void (*)(void* node, std::uint32_t type, bool a, bool b, bool allowActivate);
using EnableFn = void (*)(void* node, bool a, bool b, bool c);
using VelocityFn = void (*)(void* node, const float* velocity, bool a);

// How often flights are stepped, and how many steps a round may wait for its 3D.
constexpr int kTickMs = 16;
constexpr int kMaxWaitTicks = 120;

// What a flight does on its next step.
enum class Stage { Load, Launch, Ride };

// A thrown round from launch until it is gone; its fuse is set on the first step.
struct Flight {
    std::uint32_t handle;
    float fuse;
    Stage stage;
    int waited;
};

InitHavokFn g_refInitHavok = nullptr;
NodeFlagFn g_nodeFlag = nullptr;
MotionFn g_setMotion = nullptr;
EnableFn g_enable = nullptr;
VelocityFn g_setVelocity = nullptr;
std::mutex g_lock;
std::vector<Flight> g_flights;

// Load: the round's 3D joins the cell's Havok world as a dynamic body.
void Load(void* round, void* node) {
    g_refInitHavok(round);
    g_nodeFlag(node, true, true);
    g_setMotion(node, ids::kMotionDynamic, true, true, true);
    g_enable(node, true, true, false);
}

// The Heave, Ho! perk (perk_stars.py's text gives the same number).
constexpr float kHeaveHo = 1.5f;

// How much faster the round's thrower throws.
float ThrowerScale(void* round) {
    void* thrower = RefFromHandle(At<std::uint32_t>(round, ActorField(ids::kOffProjectileShooter)));
    if (!thrower) return 1.0f;
    const bool player = IsPlayerActor(thrower);
    ReleaseRef(thrower);
    return player && PerkHeld("heaveho") ? kHeaveHo : 1.0f;
}

// Launch: the body takes the round's launch velocity, in game units (the call scales it).
void Launch(void* round, void* node) {
    const float* vel = &At<float>(round, ActorField(ids::kOffProjectileVelocity));
    const float scale = ThrowerScale(round);
    alignas(16) const float v[4] = {vel[0] * scale, vel[1] * scale, vel[2] * scale, 0.0f};
    g_setVelocity(node, v, true);
    Log("thrown: round %p flies at (%.0f, %.0f, %.0f)", round, v[0], v[1], v[2]);
}

// Ride: the round stands where its body is, so its explosion and its mine check are there.
void Ride(void* round, void* node) {
    for (int i = 0; i < 3; ++i) {
        At<float>(round, ids::kOffRefPosition + 4 * i) = At<float>(node, kWorldTranslate + 4 * i);
    }
}

// One step of a flight; true once the round is gone or never loaded.
bool Step(Flight& f) {
    void* round = RefFromHandle(f.handle);
    if (!round) return true;
    if (f.fuse > 0.0f) {
        At<float>(round, ActorField(ids::kOffProjectileCountdown)) = f.fuse;
        At<float>(round, ActorField(ids::kOffProjectileBeep)) = f.fuse;
        Log("thrown: fuse %.2f s on round %08X", f.fuse, f.handle);
        f.fuse = 0.0f;
    }
    void* node = g_setVelocity ? VCall<void* (*)(void*)>(round, kVtGet3D)(round) : nullptr;
    bool done = !g_setVelocity;
    if (!node) {
        done = done || ++f.waited >= kMaxWaitTicks;
    } else if (f.stage == Stage::Load) {
        Load(round, node);
        f.stage = Stage::Launch;
    } else if (f.stage == Stage::Launch) {
        Launch(round, node);
        f.stage = Stage::Ride;
    } else {
        Ride(round, node);
    }
    ReleaseRef(round);
    return done;
}

void Tick() {
    std::lock_guard<std::mutex> hold(g_lock);
    for (std::size_t i = 0; i < g_flights.size();) {
        if (Step(g_flights[i])) {
            g_flights[i] = g_flights.back();
            g_flights.pop_back();
        } else {
            ++i;
        }
    }
}

}  // namespace

bool InstallThrown() {
    g_refInitHavok = reinterpret_cast<InitHavokFn>(Resolve("TESObjectREFR::InitHavok", ids::kRefInitHavok, nullptr));
    g_nodeFlag = reinterpret_cast<NodeFlagFn>(Resolve("NiAVObject havok flag", ids::kNodeHavokFlag, nullptr));
    g_setMotion = reinterpret_cast<MotionFn>(Resolve("NiAVObject::SetMotionType", ids::kNodeSetMotionType, nullptr));
    g_enable = reinterpret_cast<EnableFn>(Resolve("NiAVObject havok enable", ids::kNodeHavokEnable, nullptr));
    g_setVelocity =
        reinterpret_cast<VelocityFn>(Resolve("NiAVObject::SetLinearVelocity", ids::kNodeSetLinearVelocity, nullptr));
    const bool ok = g_refInitHavok && g_nodeFlag && g_setMotion && g_enable && g_setVelocity;
    if (!ok) {
        g_setVelocity = nullptr;
        Log("thrown: an address is unresolved; thrown rounds hang where they leave the hand");
    }
    if (!StartMainThreadTick(kTickMs, Tick)) Log("thrown: no main-thread tick; fuses and flight are off");
    return ok;
}

void ReleaseThrownRound(std::uint32_t handle, float fuse) {
    std::lock_guard<std::mutex> hold(g_lock);
    g_flights.push_back({handle, fuse, Stage::Load, 0});
}

}  // namespace tesruntime
