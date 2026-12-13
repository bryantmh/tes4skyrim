#include "sever_effects.h"

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <mutex>
#include <random>

#include "addresses.h"
#include "engine.h"
#include "engine_ids.h"
#include "ids.h"
#include "log.h"

namespace tesruntime {

int RandomBelow(int n) {
    thread_local std::mt19937 engine{std::random_device{}()};
    return std::uniform_int_distribution<int>(0, n - 1)(engine);
}

namespace {

// The limb replacement leaves at fCombatDismemberedLimbVelocity (10, FalloutNV.exe's default; no ESM
// sets it) in game units per second: TESHavokUtilities::AddVelocity converts it to havok units.
// ApplyHavokImpulse's magnitude is mass * game-units-per-second: it scales it by
// fGameplayImpulseMultClutter (1.0) and 1/69.99.
constexpr float kLimbSpeed = 10.0f;
// How often waiting pieces are checked for their 3D, and for how long (10 s).
constexpr int kWaitTickMs = 50;
constexpr int kWaitTicks = 200;
// Placed pieces start this far above the cut, so they never spawn inside the floor.
constexpr float kLift = 5.0f;
// The impact pick runs this far past the body's center, so it always reaches the body.
constexpr float kPickBeyond = 32.0f;
constexpr float kNoThrow[3] = {0.0f, 0.0f, 0.0f};

using PlaceAtMeFn = void* (*)(void* vm, std::uint32_t stack, void* self, void* form,
                              std::int32_t count, bool persist, bool disabled);
using SetPositionFn = void (*)(void* vm, std::uint32_t stack, void* self, float x, float y, float z);
using SetScaleFn = void (*)(void* vm, std::uint32_t stack, void* self, float scale);
using ImpulseFn = void (*)(void* vm, std::uint32_t stack, void* self,
                           float x, float y, float z, float magnitude);
using SetAngleFn = void (*)(void* vm, std::uint32_t stack, void* self, float x, float y, float z);
using GetMassFn = float (*)(void* vm, std::uint32_t stack, void* self);
using PlayImpactFn = bool (*)(void* vm, std::uint32_t stack, void* self, void* impactSet, void* node,
                              float pickX, float pickY, float pickZ, float pickLength, bool applyNodeRotation,
                              bool useNodeLocalRotation);
using Get3DFn = void* (*)(void* self);

struct Natives {
    PlaceAtMeFn placeAtMe = nullptr;
    SetPositionFn setPosition = nullptr;
    SetScaleFn setScale = nullptr;
    ImpulseFn applyImpulse = nullptr;
    PlayImpactFn playImpact = nullptr;
    GetMassFn getMass = nullptr;
    SetAngleFn setAngle = nullptr;
};

Natives g_natives;

// A placed piece waiting for its 3D, which loads in the background some
// frames after PlaceAtMe: then it is thrown along `dir`, and when it carries
// an impact set, that is played from it toward the body. The pick skips the
// reference it is cast from, so cast from the body it would land on the
// floor; cast from the loose piece it lands on the body's own material, the
// one FNV picks the impact by. The piece starts inside the body's collision,
// which a pick from there passes through, so the pick is cast again each tick
// as the throw carries the piece clear.
struct Waiting {
    void* ref = nullptr;
    float dir[3] = {};
    void* impact = nullptr;
    float body[3] = {};
    int ticksLeft = kWaitTicks;
    bool thrown = false;
};

std::mutex g_waitMutex;
std::vector<Waiting> g_waiting;

// Casts the impact set from the piece toward the body; true once it landed.
bool PlayImpactToward(const Waiting& w) {
    float from[3];
    if (!RefPosition(w.ref, from)) return false;
    const float d[3] = {w.body[0] - from[0], w.body[1] - from[1], w.body[2] - from[2]};
    const float len = std::sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2]);
    if (len < 0.001f) return false;
    FixedString root("");
    return g_natives.playImpact(g_api.vm, 0, w.ref, w.impact, &root.ptr, d[0] / len, d[1] / len, d[2] / len,
                                len + kPickBeyond, false, false);
}

// Throws a loaded piece along its `dir` (once) at the limb's speed.
void Throw(Waiting& w) {
    w.thrown = true;
    if ((w.dir[0] == 0 && w.dir[1] == 0 && w.dir[2] == 0) || !g_natives.applyImpulse || !g_natives.getMass) return;
    const float magnitude = g_natives.getMass(g_api.vm, 0, w.ref) * kLimbSpeed;
    g_natives.applyImpulse(g_api.vm, 0, w.ref, w.dir[0], w.dir[1], w.dir[2], magnitude);
}

// Main-thread tick: throws each piece whose 3D has loaded and casts its impact
// set until it lands; gives up on a piece after kWaitTicks.
void WaitTick() {
    std::lock_guard<std::mutex> lk(g_waitMutex);
    for (std::size_t i = 0; i < g_waiting.size();) {
        Waiting& w = g_waiting[i];
        const bool loaded = VCall<Get3DFn>(w.ref, kVtGet3D)(w.ref) != nullptr;
        if (loaded && !w.thrown) Throw(w);
        if (loaded && w.impact && g_natives.playImpact && PlayImpactToward(w)) {
            Log("sever: impact set played on the body");
            w.impact = nullptr;
        }
        const bool done = loaded && !w.impact;
        if (!done && --w.ticksLeft > 0) {
            ++i;
            continue;
        }
        if (!loaded) Log("sever: a placed piece never loaded its 3D; it was not thrown");
        else if (w.impact) Log("sever: impact set found nothing to land on");
        g_waiting.erase(g_waiting.begin() + i);
    }
}

void Wait(void* ref, const float* dir, void* impact, const float* body) {
    Waiting w;
    w.ref = ref;
    std::memcpy(w.dir, dir, sizeof(w.dir));
    w.impact = impact;
    if (body) std::memcpy(w.body, body, sizeof(w.body));
    std::lock_guard<std::mutex> lk(g_waitMutex);
    g_waiting.push_back(w);
}

// Places `form` at the cut, scaled; thrown along `dir` once its 3D loads when
// `dir` is given. The new reference or null.
void* Place(const GoreSite& site, void* form, float scale, const float* dir) {
    void* ref = g_natives.placeAtMe(g_api.vm, 0, site.actor, form, 1, false, false);
    if (!ref) return nullptr;
    g_natives.setPosition(g_api.vm, 0, ref, site.pos[0], site.pos[1], site.pos[2] + kLift);
    if (scale != 1.0f && scale > 0.0f && g_natives.setScale) g_natives.setScale(g_api.vm, 0, ref, scale);
    if (dir) Wait(ref, dir, nullptr, nullptr);
    return ref;
}

// A random angle in degrees.
float RandomDegrees() {
    return static_cast<float>(RandomBelow(360));
}

// BGSDebris::SpawnDebris: each model gets percent * count / 100 pieces, at
// least one while fewer than `count` are out, each at rest (NiPoint3::ZERO
// velocity) in a random orientation; the part's explosion scatters them.
// A model without collision is a short-lived particle in FNV; a placed static
// would hang in the air, so only physical pieces are spawned.
int SpawnDebris(const GoreSite& site, const GoreEffects& fx, void** first) {
    if (!fx.debris || fx.debrisCount <= 0) return 0;
    int spawned = 0;
    for (const DebrisModel& m : *fx.debris) {
        if (!m.form || !m.percent) continue;
        int n = m.percent * fx.debrisCount / 100;
        if (n == 0 && spawned < fx.debrisCount) n = 1;
        for (int i = 0; i < n; ++i, ++spawned) {
            if (!m.collision) continue;
            void* ref = Place(site, m.form, fx.debrisScale, nullptr);
            if (ref && g_natives.setAngle) {
                g_natives.setAngle(g_api.vm, 0, ref, RandomDegrees(), RandomDegrees(), RandomDegrees());
            }
            if (ref && !*first) *first = ref;
        }
    }
    return spawned;
}

}  // namespace

bool ResolveGoreNatives() {
    g_natives.placeAtMe = reinterpret_cast<PlaceAtMeFn>(
        Resolve("ObjectReference.PlaceAtMe", ids::kPlaceAtMe, nullptr));
    g_natives.setPosition = reinterpret_cast<SetPositionFn>(
        Resolve("ObjectReference.SetPosition", ids::kSetPosition, nullptr));
    g_natives.setScale = reinterpret_cast<SetScaleFn>(
        Resolve("ObjectReference.SetScale", ids::kSetScale, nullptr));
    g_natives.applyImpulse = reinterpret_cast<ImpulseFn>(
        Resolve("ObjectReference.ApplyHavokImpulse", ids::kApplyHavokImpulse, nullptr));
    g_natives.setAngle = reinterpret_cast<SetAngleFn>(
        Resolve("ObjectReference.SetAngle", ids::kRefSetAngle, nullptr));
    g_natives.getMass = reinterpret_cast<GetMassFn>(Resolve("ObjectReference.GetMass", ids::kGetMass, nullptr));
    g_natives.playImpact = reinterpret_cast<PlayImpactFn>(
        Resolve("ObjectReference.PlayImpactEffect", ids::kPlayImpactEffect, nullptr));
    if (!StartMainThreadTick(kWaitTickMs, WaitTick)) Log("sever: no main-thread tick; pieces fall but are not thrown");
    return g_natives.placeAtMe && g_natives.setPosition;
}

std::string SpawnGore(const GoreSite& site, const GoreEffects& fx) {
    if (!g_api.vm || !g_natives.placeAtMe || !g_natives.setPosition) return "no natives";
    // Actor::DismemberLimb sends the limb straight out from the body's center.
    float out[3] = {site.pos[0] - site.body[0], site.pos[1] - site.body[1], site.pos[2] - site.body[2]};
    if (out[0] == 0 && out[1] == 0 && out[2] == 0) out[2] = 1.0f;
    void* limb = site.limbForm ? Place(site, site.limbForm, site.limbScale, out) : nullptr;
    void* firstDebris = nullptr;
    const int debris = SpawnDebris(site, fx, &firstDebris);
    void* anchor = limb ? limb : firstDebris ? firstDebris : site.actor;
    if (fx.explosion) g_natives.placeAtMe(g_api.vm, 0, anchor, fx.explosion, 1, false, false);
    const bool impact = fx.impact && g_natives.playImpact && anchor != site.actor;
    if (impact) Wait(anchor, kNoThrow, fx.impact, site.body);
    char buf[160];
    std::snprintf(buf, sizeof(buf), "limb %s, %d debris, explosion %s, impact %s", limb ? "dropped" : "none",
                  debris, fx.explosion ? "placed" : "none", impact ? "queued" : fx.impact ? "no piece to cast from" : "none");
    return buf;
}

}  // namespace tesruntime
