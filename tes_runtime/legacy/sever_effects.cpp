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
// BGSDecalEmitter::Update: a spray throws its decals fSprayDecalsDistance (64) along it, each up to 20 units aside,
// and falling up to fSprayDecalsGravity (128) over the second it lasts.
constexpr float kDecalDistance = 64.0f;
constexpr int kDecalAside = 20;
constexpr float kDecalFall = 128.0f;
constexpr int kSprayTicks = 1000 / kWaitTickMs;
constexpr float kSprayLifetime = 1.0f;
constexpr std::uint32_t kSprayFlags = 7;       // as Actor::DismemberLimb spawns it
constexpr std::size_t kParentCell = 0x60;      // TESObjectREFR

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
// BSTempEffectParticle::Spawn facing along a normal (the engine adds a random spin).
using SprayFn = void* (*)(void* cell, float lifetime, const char* model, const float* normal, const float* pos,
                          float scale, std::uint32_t flags, void* node);

struct Natives {
    PlaceAtMeFn placeAtMe = nullptr;
    SetPositionFn setPosition = nullptr;
    SetScaleFn setScale = nullptr;
    ImpulseFn applyImpulse = nullptr;
    PlayImpactFn playImpact = nullptr;
    GetMassFn getMass = nullptr;
    SetAngleFn setAngle = nullptr;
    SprayFn spray = nullptr;
};

Natives g_natives;

// A placed piece waiting for its 3D, which loads in the background some frames after PlaceAtMe: then it is thrown
// along `dir`.
struct Waiting {
    void* ref = nullptr;
    float dir[3] = {};
    int ticksLeft = kWaitTicks;
};

// The decals a blood spray still has to throw, from the actor's bone it left by.
struct Spray {
    void* actor = nullptr;
    std::string node;
    float dir[3] = {};
    void* splatter = nullptr;
    int decals = 0;
    int age = 0;
};

std::mutex g_waitMutex;
std::vector<Waiting> g_waiting;
std::vector<Spray> g_sprays;

// Throws a loaded piece along its `dir` at the limb's speed.
void Throw(const Waiting& w) {
    if (!g_natives.applyImpulse || !g_natives.getMass) return;
    const float magnitude = g_natives.getMass(g_api.vm, 0, w.ref) * kLimbSpeed;
    g_natives.applyImpulse(g_api.vm, 0, w.ref, w.dir[0], w.dir[1], w.dir[2], magnitude);
}

// BGSDecalEmitter::Update: one decal a tick, until the spray has thrown them all or is over.
bool ThrowDecal(Spray& s) {
    const float fall = kDecalFall * s.age / kSprayTicks;
    float to[3];
    for (int i = 0; i < 3; ++i) to[i] = s.dir[i] * kDecalDistance + RandomBelow(2 * kDecalAside + 1) - kDecalAside;
    to[2] -= fall;
    const float length = std::sqrt(to[0] * to[0] + to[1] * to[1] + to[2] * to[2]);
    FixedString node(s.node.c_str());
    if (length > 0.001f && g_natives.playImpact(g_api.vm, 0, s.actor, s.splatter, &node.ptr, to[0] / length,
                                                to[1] / length, to[2] / length, length, false, false)) {
        --s.decals;
    }
    return s.decals > 0 && ++s.age <= kSprayTicks;
}

// Main-thread tick: throws each piece whose 3D has loaded (given up after kWaitTicks) and each spray's next decal.
void WaitTick() {
    std::lock_guard<std::mutex> lk(g_waitMutex);
    for (std::size_t i = 0; i < g_waiting.size();) {
        Waiting& w = g_waiting[i];
        const bool loaded = VCall<Get3DFn>(w.ref, kVtGet3D)(w.ref) != nullptr;
        if (loaded) Throw(w);
        if (!loaded && --w.ticksLeft > 0) {
            ++i;
            continue;
        }
        if (!loaded) Log("sever: a placed piece never loaded its 3D; it was not thrown");
        g_waiting.erase(g_waiting.begin() + i);
    }
    for (std::size_t i = 0; i < g_sprays.size();) {
        if (ThrowDecal(g_sprays[i])) ++i;
        else g_sprays.erase(g_sprays.begin() + i);
    }
}

void Wait(void* ref, const float* dir) {
    Waiting w;
    w.ref = ref;
    std::memcpy(w.dir, dir, sizeof(w.dir));
    std::lock_guard<std::mutex> lk(g_waitMutex);
    g_waiting.push_back(w);
}

// Actor::DismemberLimb's blood: the spray model at the wound, riding `node`, and the decals it throws.
void SprayBlood(const GoreSite& site, const GoreEffects& fx, void* node, float way) {
    const float dir[3] = {site.out[0] * way, site.out[1] * way, site.out[2] * way};
    void* cell = At<void*>(site.actor, kParentCell);
    if (cell && g_natives.spray) {
        g_natives.spray(cell, kSprayLifetime, fx.spray.c_str(), dir, site.pos, 1.0f, kSprayFlags, node);
    }
    if (!fx.splatter || fx.decals <= 0 || !g_natives.playImpact) return;
    Spray s;
    s.actor = site.actor;
    s.node = site.nodeName;
    std::memcpy(s.dir, dir, sizeof(dir));
    s.splatter = fx.splatter;
    s.decals = fx.decals;
    std::lock_guard<std::mutex> lk(g_waitMutex);
    g_sprays.push_back(s);
}

// Places `form` at the cut, scaled; thrown along `dir` once its 3D loads when
// `dir` is given. The new reference or null.
void* Place(const GoreSite& site, void* form, float scale, const float* dir) {
    void* ref = g_natives.placeAtMe(g_api.vm, 0, site.actor, form, 1, false, false);
    if (!ref) return nullptr;
    g_natives.setPosition(g_api.vm, 0, ref, site.pos[0], site.pos[1], site.pos[2] + kLift);
    if (scale != 1.0f && scale > 0.0f && g_natives.setScale) g_natives.setScale(g_api.vm, 0, ref, scale);
    if (dir) Wait(ref, dir);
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
    g_natives.spray = reinterpret_cast<SprayFn>(Resolve("BSTempEffectParticle::Spawn", ids::kSpawnParticle, nullptr));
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
    if (!fx.spray.empty()) {
        SprayBlood(site, fx, site.node, 1.0f);
        if (site.piece) SprayBlood(site, fx, site.piece, -1.0f);
    }
    char buf[160];
    std::snprintf(buf, sizeof(buf), "limb %s, %d debris, explosion %s, spray %s, %d decals", limb ? "dropped" : "none",
                  debris, fx.explosion ? "placed" : "none", fx.spray.empty() ? "none" : "spawned", fx.decals);
    return buf;
}

}  // namespace tesruntime
