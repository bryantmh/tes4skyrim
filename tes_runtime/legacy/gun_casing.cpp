#include "gun_casing.h"

#include <cmath>
#include <cstdint>
#include <random>

#include "addresses.h"
#include "engine.h"
#include "ids.h"
#include "log.h"

namespace tesruntime {

namespace {

constexpr std::size_t kNodeWorldRotate = 0x7c;     // NiAVObject, row by row
constexpr std::size_t kNodeWorldTranslate = 0xa0;
constexpr std::size_t kRefParentCell = 0x60;       // TESObjectREFR
constexpr std::size_t kCameraRoot = 0x20;          // TESCamera
constexpr std::size_t kDebrisSize = 0x48;          // sizeof(BSTempEffectDebris)

// TESObjectWEAP::ExpelShellCasing (@fnv 0x00524db0): the settings as the masters set them, else the exe's own.
constexpr float kDirectionRandomize = 0.45f;  // fGunShellDirectionRandomize
constexpr float kEjectSpeed = 160.0f;         // fGunShellEjectSpeed
constexpr float kRotateSpeed = 300.0f;        // fGunShellRotateSpeed
constexpr float kLifetime = 5.0f;             // fGunShellLifetime
constexpr float kLifetimeFirst = 2.0f;        // the most it is in first person
constexpr float kCameraDistance = 512.0f;     // fGunShellCameraDistance
// Both engines divide a spin by their havok scale, 7 game units there and 70 here.
constexpr float kSpinScale = 10.0f;

using ObjectByNameFn = void* (*)(void* root, void** name, bool);
using SingletonFn = void* (*)();
using AllocateFn = void* (*)(void* heap, std::size_t size, std::uint32_t align, bool aligned);
using DebrisFn = void* (*)(void* memory, void* cell, float lifetime, const char* model, void* source,
                           const float* position, const float* rotation, const float* linear, const float* angular,
                           float scale, bool cached, bool counted);

struct Engine {
    ObjectByNameFn objectByName = nullptr;
    SingletonFn heap = nullptr;
    AllocateFn allocate = nullptr;
    DebrisFn debris = nullptr;
    void** camera = nullptr;
};
Engine g_engine;
FixedString* g_casingNode = nullptr;
FixedString* g_hands[2] = {nullptr, nullptr};  // the bones a right and a left gun hang on

template <class Fn>
bool Need(Fn* slot, const char* name, std::uint64_t id) {
    *slot = reinterpret_cast<Fn>(Resolve(name, id, nullptr));
    return *slot != nullptr;
}

float Jitter() {
    static std::minstd_rand rng(std::random_device{}());
    return std::uniform_real_distribution<float>(-kDirectionRandomize, kDirectionRandomize)(rng);
}

bool NearCamera(const float* at) {
    void* camera = g_engine.camera ? *g_engine.camera : nullptr;
    void* root = camera ? At<void*>(camera, kCameraRoot) : nullptr;
    if (!root) return false;
    const float* eye = &At<float>(root, kNodeWorldTranslate);
    const float d[3] = {at[0] - eye[0], at[1] - eye[1], at[2] - eye[2]};
    return d[0] * d[0] + d[1] * d[1] + d[2] * d[2] <= kCameraDistance * kCameraDistance;
}

struct CasingTask : TaskDelegate {
    void* actor;
    const char* model;
    bool left;
    CasingTask(void* a, const char* m, bool l) : actor(a), model(m), left(l) {}
    void Run() override {
        using ViewFn = void* (*)(void*);
        using RootFn = void* (*)(void*, bool);
        void* view = VCall<ViewFn>(actor, kVtGet3D)(actor);
        void* cell = At<void*>(actor, kRefParentCell);
        void* hand = view && cell ? g_engine.objectByName(view, &g_hands[left]->ptr, true) : nullptr;
        void* node = hand ? g_engine.objectByName(hand, &g_casingNode->ptr, true) : nullptr;
        if (!node || !NearCamera(&At<float>(node, kNodeWorldTranslate))) return;
        const bool first = view == VCall<RootFn>(actor, kVtGet3DFirstPerson)(actor, true);
        const float* turn = &At<float>(node, kNodeWorldRotate);
        float linear[3], angular[3];
        for (int i = 0; i < 3; ++i) {
            linear[i] = (turn[i * 3 + 2] + Jitter()) * kEjectSpeed;
            angular[i] = turn[i * 3] * kRotateSpeed * kSpinScale;
        }
        void* memory = g_engine.allocate(g_engine.heap(), kDebrisSize, 0, false);
        if (!memory) return;
        g_engine.debris(memory, cell, first ? kLifetimeFirst : kLifetime, model, actor,
                        &At<float>(node, kNodeWorldTranslate), turn, linear, angular, 1.0f, false, true);
        static bool logged = false;
        if (!logged) Log("casing: the first one is out (%s)", model);
        logged = true;
    }
    void Dispose() override { delete this; }
};

}  // namespace

bool InstallGunCasings() {
    Engine e;
    const bool ok = Need(&e.objectByName, "BSUtilities::GetObjectByName", ids::kObjectByName)
        & Need(&e.heap, "MemoryManager::GetSingleton", ids::kMemoryManager)
        & Need(&e.allocate, "MemoryManager::Allocate", ids::kMemoryAllocate)
        & Need(&e.debris, "BSTempEffectDebris::BSTempEffectDebris", ids::kDebrisCtor)
        & Need(&e.camera, "PlayerCamera singleton", ids::kPlayerCamera);
    if (!ok) return false;
    g_engine = e;
    g_casingNode = new FixedString("ShellCasingNode");
    g_hands[0] = new FixedString("WEAPON");
    g_hands[1] = new FixedString("SHIELD");
    return true;
}

void EjectCasing(void* actor, const std::string& model, bool left) {
    if (g_casingNode && !model.empty()) RunOnMainThread(new CasingTask(actor, model.c_str(), left));
}

}  // namespace tesruntime
