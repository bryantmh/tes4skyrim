// Detect Key and Detect Enchantment. Morrowind marks what they find on its
// minimap; Skyrim has none, so each found reference glows through walls, as
// Skyrim's Detect Life shows the living. Range and what counts are OpenMW's
// (listDetectedReferences): a key, or an enchanted thing, lying loose or
// carried by an actor or a container.
// See: docs/commentary/morrowind_runtime.md#detect-key-and-enchantment

#include "game_calls_internal.h"

#include <atomic>
#include <cstdint>
#include <cstring>
#include <mutex>
#include <set>
#include <string>
#include <unordered_set>
#include <vector>

#include "cell_refs.h"
#include "engine.h"
#include "ids.h"
#include "json.h"
#include "log.h"
#include "sever_limb.h"

namespace tesruntime::mw {
namespace gamecalls {

namespace {

// OpenMW: a magnitude is in feet of 22 units.
constexpr float kUnitsPerFoot = 22.0f;

// The surroundings are searched once in this many ticks, half a second of play.
constexpr int kScanTicks = 15;

constexpr std::uint8_t kFormTypeScroll = 0x17;
constexpr std::uint8_t kFormTypeContainer = 0x1C;
constexpr std::uint8_t kFormTypeNpc = 0x2B;
constexpr std::uint8_t kFormTypeKey = 0x2D;

// EffectShader.Play takes a negative duration as "until stopped".
constexpr float kUntilStopped = -1.0f;

constexpr std::size_t kNodeParent = 0x30;
constexpr std::size_t kLocalTranslate = 0x6c;

using PlayFn = void (*)(void* vm, std::uint32_t stack, void* shader, void* ref, float seconds);
using StopFn = void (*)(void* vm, std::uint32_t stack, void* shader, void* ref);
using CountFn = std::int32_t (*)(void* vm, std::uint32_t stack, void* ref, void* form);

bool IsKey(void* form) { return At<std::uint8_t>(form, ids::kOffFormType) == kFormTypeKey; }

// The items of `<plugin>.enchanted.json`, whose enchantment the engine dropped.
std::unordered_set<void*> g_dropped;

void ReadDropped() {
    ForEachSidecar("enchanted.json", [](const std::string&, const Json& doc) {
        for (const Json& item : doc["items"].items()) {
            if (void* form = FormFromRef(item.asString())) g_dropped.insert(form);
        }
    });
    Log("detect: %zu enchanted items the engine keeps no enchantment on", g_dropped.size());
}

bool IsEnchanted(void* form) {
    static std::once_flag read;
    std::call_once(read, ReadDropped);
    if (g_dropped.count(form)) return true;
    const std::uint8_t type = At<std::uint8_t>(form, ids::kOffFormType);
    if (type == ids::kFormTypeWeapon) return At<void*>(form, ids::kOffWeaponEnchantment) != nullptr;
    if (type == ids::kFormTypeArmor) return At<void*>(form, ids::kOffArmorEnchantment) != nullptr;
    return type == kFormTypeScroll;
}

// One of the two effects: what it looks for, its shader in LegacyRuntime.esp, its light
// (tools/release/detect_glows.py makes both), and what glows now.
struct Detector {
    const char* name;
    int effect;
    bool (*wanted)(void* form);
    const char* glow;
    const char* light;
    std::set<std::uint32_t> lit;
};

Detector g_detectors[] = {
    {"key", kDetectKeyEffect, IsKey, "LegacyRuntime.esp:000A00",
     R"(meshes\LegacyRuntime\DetectKey.nif)", {}},
    {"enchantment", kDetectEnchantmentEffect, IsEnchanted, "LegacyRuntime.esp:000A01",
     R"(meshes\LegacyRuntime\DetectEnchantment.nif)", {}},
};

// The plugin's own list of `base`'s contents: {count, form} entries.
template <typename Fn>
void ForEachListed(void* base, std::uint8_t type, Fn fn) {
    const std::size_t list = type == kFormTypeContainer ? ids::kOffContainerItems : ids::kOffNpcItems;
    void* const* entries = At<void* const*>(base, list);
    const std::uint32_t count = At<std::uint32_t>(base, list + sizeof(void*));
    for (std::uint32_t i = 0; entries && i < count; ++i) {
        if (entries[i] && At<void*>(entries[i], ids::kOffContainerItemForm)) {
            fn(At<void*>(entries[i], ids::kOffContainerItemForm));
        }
    }
}

// Whether `ref`, an actor or a container, carries a thing `wanted` accepts now.
bool Carries(void* ref, void* base, std::uint8_t type, bool (*wanted)(void*)) {
    static const auto count = Native<CountFn>("ObjectReference.GetItemCount", ids::kRefGetItemCount);
    std::set<void*> candidates;
    const auto note = [&](void* form) {
        if (wanted(form)) candidates.insert(form);
    };
    ForEachCarried(ref, note);
    ForEachListed(base, type, note);
    for (void* form : candidates) {
        if (count && count(PapyrusVm(), 0, ref, form) > 0) return true;
    }
    return false;
}

bool Detected(void* ref, bool (*wanted)(void*)) {
    void* base = At<void*>(ref, ids::kOffRefBase);
    if (!base) return false;
    const std::uint8_t type = At<std::uint8_t>(base, ids::kOffFormType);
    const bool holder = type == kFormTypeContainer || type == kFormTypeNpc;
    return holder ? Carries(ref, base, type, wanted) : wanted(base);
}

bool Within(void* ref, void* player, float range) {
    const float* a = &At<float>(ref, ids::kOffRefPosition);
    const float* b = &At<float>(player, ids::kOffRefPosition);
    const float x = a[0] - b[0], y = a[1] - b[1], z = a[2] - b[2];
    return x * x + y * y + z * z <= range * range;
}

std::set<std::uint32_t> Search(void* player, const std::vector<void*>& refs, const Detector& detector, float range) {
    std::set<std::uint32_t> found;
    for (void* ref : refs) {
        if (ref != player && Within(ref, player, range) && Has3D(ref) && Detected(ref, detector.wanted)) {
            found.insert(FormIdOf(ref));
        }
    }
    return found;
}

// Lights what is newly found and puts out what is found no more.
void Light(Detector& detector, std::set<std::uint32_t> found) {
    static const auto play = Native<PlayFn>("EffectShader.Play", ids::kEffectShaderPlay);
    static const auto stop = Native<StopFn>("EffectShader.Stop", ids::kEffectShaderStop);
    void* glow = found == detector.lit ? nullptr : FormFromRef(detector.glow);
    if (!glow || !play || !stop) return;
    for (const std::uint32_t id : found) {
        void* ref = detector.lit.count(id) ? nullptr : RefByRuntimeId(id);
        if (ref) play(PapyrusVm(), 0, glow, ref, kUntilStopped);
    }
    for (const std::uint32_t id : detector.lit) {
        void* ref = found.count(id) ? nullptr : RefByRuntimeId(id);
        if (ref) stop(PapyrusVm(), 0, glow, ref);
    }
    Log("detect: %s: %zu reference(s) glow, %zu before", detector.name, found.size(), detector.lit.size());
    detector.lit = std::move(found);
}

// ---------------------------------------------------------------- the lights ----

void* SceneNode(void* ref) { return VCall<void* (*)(void*)>(ref, kVtGet3D)(ref); }

// The lights shown now, each held by a count of its own: a cell that unloads drops its nodes.
std::vector<void*> g_lights;

void TakeLightsAway() {
    for (void* light : g_lights) {
        if (void* group = At<void*>(light, kNodeParent)) DetachNode(group, light);
        ReleaseObject(light);
    }
    g_lights.clear();
}

// A spot of light beside each found thing. It never hangs on the thing: the engine builds a new reference by copying a
// loaded one of the same model, light and all. An actor's shader shows through walls by itself.
void PlaceLights(const Detector& detector) {
    void* model = detector.lit.empty() ? nullptr : LoadedModel(detector.light);
    for (const std::uint32_t id : detector.lit) {
        void* ref = model ? RefByRuntimeId(id) : nullptr;
        void* node = ref && !IsActorRef(ref) ? SceneNode(ref) : nullptr;
        void* group = node ? At<void*>(node, kNodeParent) : nullptr;
        void* light = group ? CloneNode(model) : nullptr;
        if (!light) continue;
        std::memcpy(&At<float>(light, kLocalTranslate), &At<float>(ref, ids::kOffRefPosition), 3 * sizeof(float));
        HoldObject(light);
        g_lights.push_back(light);
        AttachNode(group, light);
        UpdateNode(light);
    }
}

// Lights last from one search to the next.
void ShowLights() {
    static const bool ready = ResolveNodeUpdate() & ResolveNodeClone() & ResolveModelLoad();
    if (!ready) return;
    TakeLightsAway();
    for (const Detector& detector : g_detectors) PlaceLights(detector);
}

// A save brings its shaders back, even when the spell ended as it was made: none is ours to end, so all go.
std::atomic<bool> g_loaded{false};

void StopSavedShaders() {
    static const auto stop = Native<StopFn>("EffectShader.Stop", ids::kEffectShaderStop);
    for (Detector& detector : g_detectors) {
        void* glow = stop ? FormFromRef(detector.glow) : nullptr;
        for (void* ref : glow ? LoadedRefs() : std::vector<void*>{}) stop(PapyrusVm(), 0, glow, ref);
        detector.lit.clear();
    }
}

}  // namespace

void ForgetDetected() { g_loaded = true; }

void TickDetection(void* player) {
    static int ticks = 0;
    if (!player || ++ticks % kScanTicks) return;
    if (g_loaded.exchange(false)) StopSavedShaders();
    std::vector<void*> refs;
    for (Detector& detector : g_detectors) {
        const float range = ActiveMagnitude(player, detector.effect) * kUnitsPerFoot;
        if (range > 0.0f && refs.empty()) refs = LoadedRefs();
        Light(detector, range > 0.0f ? Search(player, refs, detector, range) : std::set<std::uint32_t>{});
    }
    ShowLights();
}

}  // namespace gamecalls
}  // namespace tesruntime::mw
