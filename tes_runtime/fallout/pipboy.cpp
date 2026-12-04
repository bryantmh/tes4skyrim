#include "pipboy.h"

#include <cstdlib>
#include <cstring>
#include <string>
#include <unordered_map>
#include <unordered_set>
#include <vector>

#include "addresses.h"
#include "engine.h"
#include "hook.h"
#include "ids.h"
#include "json.h"
#include "log.h"

namespace tesruntime {

namespace {

// Biped layout (SKSE's Biped; the same stride and handle offset on SE 1.5.97,
// AE and VR 1.4.15): 42 entries of 0x78 bytes from +0x10, each the worn form
// at +0 and its attached model at +0x20.
constexpr std::size_t kBipedEntries = 42;
constexpr std::size_t kBipedFirst = 0x10;
constexpr std::size_t kBipedStride = 0x78;
constexpr std::size_t kEntryItem = 0x00;
constexpr std::size_t kEntryObject = 0x20;

// NiAVObject / NiNode fields: VR's NiAVObject is larger, so its flags and a
// node's children sit further on (read off each build's own code: the bit-0
// clears and the child walks of the partition refresh).
constexpr std::size_t kNodeName = 0x10;
constexpr std::size_t kFlagsSe = 0xf4, kFlagsVr = 0x10c;
constexpr std::size_t kChildrenSe = 0x118, kChildrenVr = 0x140;
constexpr std::size_t kChildCountSe = 0x122, kChildCountVr = 0x14a;
constexpr std::uint32_t kNodeHidden = 1;
constexpr int kMaxDepth = 8;

// TESObjectARMO's BGSBipedObjectForm, the `this` of the slot test hooked below.
constexpr std::size_t kArmoBipedObject = 0x1b0;

// The one call in the addon placement (Biped 15677, 0x213210 on 1.6.1170) that
// asks whether the ARMO itself claims the slot an addon fills: on "no" the
// entry records the bare addon as its form, as for skin. Unique in every
// build's .text (1.5.97 0x1c6e7e, 1.6.659 0x1d3ded, 1.6.1170 0x2134cd,
// 1.7.104 0x218d9d, VR 0x1d732c); the call is 4 bytes in.
constexpr const char* kAddonSlotCall =
    "B0 01 00 00 E8 ?? ?? ?? ?? 84 C0 75 06 ?? 89 ?? F8 EB 04 ?? 89 ?? F8";
constexpr std::size_t kAddonSlotCallOffset = 4;

using UpdateFn = void (*)(void* biped, float scale, bool reset);
using AttachFn = std::uintptr_t (*)(void* biped, void* model, void* part, int slot);
using HasSlotFn = bool (*)(void* bipedObject, int slot);
using AsNodeFn = void* (*)(void* self);

UpdateFn g_origUpdate = nullptr;
AttachFn g_origAttach = nullptr;
HasSlotFn g_origHasSlot = nullptr;
std::size_t g_flags = kFlagsSe, g_children = kChildrenSe, g_childCount = kChildCountSe;

struct PendingForm {
    std::uint32_t local = 0;
    std::string file;
    std::uint32_t slots = 0;
};

std::vector<PendingForm> g_pendingPipBoys, g_pendingAddons;
std::unordered_set<void*> g_pipboys;
std::unordered_map<void*, std::uint32_t> g_addonSlots;

PendingForm ReadForm(const Json& p) {
    PendingForm f;
    f.local = static_cast<std::uint32_t>(std::strtoul(p["id"].asString().c_str(), nullptr, 16));
    f.file = p["file"].asString();
    f.slots = static_cast<std::uint32_t>(p["slots"].asNumber());
    return f;
}

void LoadSidecar(const std::string& name, const Json& doc) {
    if (doc["version"].asInt() != 1) {
        Log("armor: %s has version %d, want 1", name.c_str(), doc["version"].asInt());
        return;
    }
    for (const Json& p : doc["pipboys"].items()) g_pendingPipBoys.push_back(ReadForm(p));
    for (const Json& p : doc["addon_slots"].items()) g_pendingAddons.push_back(ReadForm(p));
    Log("armor: %s: %zu Pip-Boys, %zu outfits with unclaimed addon slots so far", name.c_str(),
        g_pendingPipBoys.size(), g_pendingAddons.size());
}

// The slot test at the addon placement: an outfit's listed addon slots count
// as its own, so the entry holds the outfit and its addon draws as worn gear.
bool HasSlotHook(void* bipedObject, int slot) {
    if (g_origHasSlot(bipedObject, slot)) return true;
    if (!bipedObject || slot < 0 || slot >= 32 || g_addonSlots.empty()) return false;
    auto it = g_addonSlots.find(static_cast<char*>(bipedObject) - kArmoBipedObject);
    return it != g_addonSlots.end() && (it->second >> slot & 1u);
}

void* Entry(void* biped, std::size_t slot) {
    return static_cast<char*>(biped) + kBipedFirst + slot * kBipedStride;
}

bool WearsPipBoy(void* biped) {
    for (std::size_t i = 0; i < kBipedEntries; ++i) {
        void* item = At<void*>(Entry(biped, i), kEntryItem);
        if (item && g_pipboys.count(item)) return true;
    }
    return false;
}

// 1 for a `PipBoyOn*` shape, 2 for a `PipBoyOff*` one, else 0.
int SleeveKind(void* node) {
    const char* name = At<const char*>(node, kNodeName);
    if (!name) return 0;
    if (_strnicmp(name, "pipboyon", 8) == 0) return 1;
    if (_strnicmp(name, "pipboyoff", 9) == 0) return 2;
    return 0;
}

void SetHidden(void* node, bool hidden) {
    std::uint32_t& flags = At<std::uint32_t>(node, g_flags);
    flags = hidden ? (flags | kNodeHidden) : (flags & ~kNodeHidden);
}

// Shows one sleeve set and hides the other under `node`.
void ApplySleeves(void* node, bool pipboy, int depth) {
    if (!node || depth > kMaxDepth) return;
    if (void* asNode = VCall<AsNodeFn>(node, kVtAsNode)(node)) {
        const std::uint16_t n = At<std::uint16_t>(asNode, g_childCount);
        void** children = At<void**>(asNode, g_children);
        for (std::uint16_t i = 0; children && i < n; ++i) ApplySleeves(children[i], pipboy, depth + 1);
        return;
    }
    const int kind = SleeveKind(node);
    if (kind) SetHidden(node, (kind == 1) != pipboy);
}

void ApplyEntry(void* biped, std::size_t slot, bool pipboy) {
    ApplySleeves(At<void*>(Entry(biped, slot), kEntryObject), pipboy, 0);
}

// Biped::Update (id 15678): every worn model attached or refreshed.
void UpdateHook(void* biped, float scale, bool reset) {
    g_origUpdate(biped, scale, reset);
    if (!biped || g_pipboys.empty()) return;
    const bool pipboy = WearsPipBoy(biped);
    for (std::size_t i = 0; i < kBipedEntries; ++i) ApplyEntry(biped, i, pipboy);
}

// Biped::AttachObject (id 15701): one slot's model, once its file has loaded.
std::uintptr_t AttachHook(void* biped, void* model, void* part, int slot) {
    const std::uintptr_t r = g_origAttach(biped, model, part, slot);
    if (biped && !g_pipboys.empty() && slot >= 0 && static_cast<std::size_t>(slot) < kBipedEntries) {
        ApplyEntry(biped, static_cast<std::size_t>(slot), WearsPipBoy(biped));
    }
    return r;
}

bool InstallAddonSlots() {
    const std::uintptr_t match = ScanSignature(kAddonSlotCall);
    if (!match) {
        Log("armor: the addon slot test is not in this build; addon slots not installed");
        return false;
    }
    const std::uintptr_t call = match + kAddonSlotCallOffset;
    g_origHasSlot = reinterpret_cast<HasSlotFn>(call + 5 + *reinterpret_cast<const std::int32_t*>(call + 1));
    return PatchCall(call, reinterpret_cast<void*>(&HasSlotHook), "addon slot test");
}

bool InstallSleeves() {
    const std::uintptr_t update = Resolve("Biped::Update", ids::kBipedUpdate, nullptr);
    const std::uintptr_t attach = Resolve("Biped::AttachObject", ids::kBipedAttachObject, nullptr);
    if (!update || !attach) {
        Log("armor: a biped address is unresolved; Pip-Boy sleeves not installed");
        return false;
    }
    g_origUpdate = reinterpret_cast<UpdateFn>(update);
    g_origAttach = reinterpret_cast<AttachFn>(attach);
    const int a = PatchAllCalls(update, reinterpret_cast<void*>(&UpdateHook), "Biped::Update");
    const int b = PatchAllCalls(attach, reinterpret_cast<void*>(&AttachHook), "Biped::AttachObject");
    Log("armor: patched %d Biped::Update and %d Biped::AttachObject calls", a, b);
    return a > 0 && b > 0;
}

void ResolveList(std::vector<PendingForm>& pending, const char* what, void (*keep)(void*, std::uint32_t)) {
    int n = 0;
    for (const PendingForm& f : pending) {
        if (void* form = FormFromFile(f.local, f.file)) {
            keep(form, f.slots);
            ++n;
        }
    }
    Log("armor: %d of %zu %s resolved", n, pending.size(), what);
}

}  // namespace

bool InstallPipBoySleeves() {
    ForEachSidecar("armor.json", LoadSidecar);
    if (g_pendingPipBoys.empty() && g_pendingAddons.empty()) {
        Log("armor: no armor sidecars; Pip-Boy sleeves and addon slots not installed");
        return false;
    }
    if (IsVr()) {
        g_flags = kFlagsVr;
        g_children = kChildrenVr;
        g_childCount = kChildCountVr;
    }
    const bool addons = g_pendingAddons.empty() || InstallAddonSlots();
    const bool sleeves = g_pendingPipBoys.empty() || InstallSleeves();
    Log("armor: addon slots %s, Pip-Boy sleeves %s", addons ? "installed" : "NOT installed",
        sleeves ? "installed" : "NOT installed");
    return addons || sleeves;
}

void ResolvePipBoyForms() {
    ResolveList(g_pendingPipBoys, "Pip-Boys", [](void* form, std::uint32_t) { g_pipboys.insert(form); });
    ResolveList(g_pendingAddons, "outfits with addon slots",
            [](void* form, std::uint32_t slots) { g_addonSlots[form] = slots; });
}

}  // namespace tesruntime
