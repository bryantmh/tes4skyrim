#include "pipboy.h"

#include <cstdlib>
#include <cstring>
#include <string>
#include <unordered_map>
#include <unordered_set>
#include <vector>

#include "addresses.h"
#include "engine.h"
#include "fire.h"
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
constexpr std::size_t kEntryAddon = 0x08;
constexpr std::size_t kEntryObject = 0x20;

// The body slots an armature can be placed in (the placement loops over 32),
// and how far into the placement its armature slot test is searched for.
constexpr std::size_t kBodySlots = 32;
constexpr std::size_t kPlaceScan = 0x400;

// NiObjectNET's name; the flags and children go through engine.h, which knows VR's larger NiAVObject.
constexpr std::size_t kNodeName = 0x10;
constexpr int kMaxDepth = 8;

// TESObjectARMO's BGSBipedObjectForm, the `this` of the slot test hooked below,
// and the slot mask it holds (SKSE BGSBipedObjectForm::Data::parts).
constexpr std::uint8_t kFormTypeArmor = 0x1a;
constexpr std::size_t kArmoBipedObject = 0x1b0;
constexpr std::size_t kBipedObjectSlots = 0x08;

// TESObjectARMA's BGSBipedObjectForm and its draw priorities (a byte per sex).
constexpr std::size_t kArmaBipedObject = 0x30;
constexpr std::size_t kArmaPriority = 0x40;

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
using AttachAmmoFn = void (*)(void* biped, void* ammo);
using HasSlotFn = bool (*)(void* bipedObject, int slot);
using PlaceFn = void (*)(void* biped, void* armo, void* arma, void* model, void* skin);
using AsNodeFn = void* (*)(void* self);

UpdateFn g_origUpdate = nullptr;
AttachFn g_origAttach = nullptr;
AttachAmmoFn g_origAttachAmmo = nullptr;
HasSlotFn g_origHasSlot = nullptr;
PlaceFn g_origPlace = nullptr;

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

// Whether `form` is an ARMO that claims `slot` itself (not through an addon).
bool OwnsSlot(void* form, std::size_t slot) {
    return form && At<std::uint8_t>(form, kFormType) == kFormTypeArmor &&
           (At<std::uint32_t>(form, kArmoBipedObject + kBipedObjectSlots) >> slot & 1u);
}

// The biped and ARMO the engine is placing on this thread, for ArmaSlotHook.
thread_local void* t_placeBiped = nullptr;
thread_local void* t_placeArmo = nullptr;

// Biped::PlaceAddon (id 15677): records which biped and ARMO it places for the
// armature slot test below.
void PlaceHook(void* biped, void* armo, void* arma, void* model, void* skin) {
    void* const biped0 = t_placeBiped;
    void* const armo0 = t_placeArmo;
    t_placeBiped = biped;
    t_placeArmo = armo;
    g_origPlace(biped, armo, arma, model, skin);
    t_placeBiped = biped0;
    t_placeArmo = armo0;
}

// Whether armature `held` draws at least as high as `incoming` for both sexes
// (TESObjectARMA priorities: a byte per sex at +0x40, read so by the placement).
bool Outranks(void* held, void* incoming) {
    return held && At<std::uint8_t>(held, kArmaPriority) >= At<std::uint8_t>(incoming, kArmaPriority) &&
           At<std::uint8_t>(held, kArmaPriority + 1) >= At<std::uint8_t>(incoming, kArmaPriority + 1);
}

// The placement's per-slot test of the armature. The engine compares priorities
// only against an entry holding a bare armature (coverage); an entry an ARMO
// holds by its own slot it overwrites whatever the priorities, so whichever went
// on last won (power armor's forearm coverage took slot 34 from the Pip-Boy, its
// left gauntlet took 33 from a glove). As in New Vegas a worn piece keeps its own
// slot over an outfit's addon or coverage that does not outrank it: such a slot
// reads as not the armature's, so the engine leaves the entry alone.
bool ArmaSlotHook(void* bipedObject, int slot) {
    const bool has = g_origHasSlot(bipedObject, slot);
    if (!has || !t_placeBiped || slot < 0 || static_cast<std::size_t>(slot) >= kBodySlots) return has;
    const std::size_t s = static_cast<std::size_t>(slot);
    void* entry = Entry(t_placeBiped, s);
    void* held = At<void*>(entry, kEntryItem);
    void* incoming = static_cast<char*>(bipedObject) - kArmaBipedObject;
    return !(held && held != t_placeArmo && OwnsSlot(held, s) && !OwnsSlot(t_placeArmo, s) &&
             Outranks(At<void*>(entry, kEntryAddon), incoming));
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

// Shows one sleeve set and hides the other under `node`.
void ApplySleeves(void* node, bool pipboy, int depth) {
    if (!node || depth > kMaxDepth) return;
    if (void* asNode = VCall<AsNodeFn>(node, kVtAsNode)(node)) {
        const std::uint16_t n = NodeChildCount(asNode);
        void** children = NodeChildren(asNode);
        for (std::uint16_t i = 0; children && i < n; ++i) ApplySleeves(children[i], pipboy, depth + 1);
        return;
    }
    const int kind = SleeveKind(node);
    if (kind) SetNodeHidden(node, (kind == 1) != pipboy);
}

// Fallout never shows equipped ammo: a gun round's model is its box on the ground and in the menus.
// See: docs/commentary/tes_runtime_guns.md#quiver
void ApplyEntry(void* biped, std::size_t slot, bool pipboy) {
    void* model = At<void*>(Entry(biped, slot), kEntryObject);
    if (model && IsGunRound(At<void*>(Entry(biped, slot), kEntryItem))) return SetNodeHidden(model, true);
    if (!g_pipboys.empty()) ApplySleeves(model, pipboy, 0);
}

// Biped::Update (id 15678): every worn model attached or refreshed.
void UpdateHook(void* biped, float scale, bool reset) {
    g_origUpdate(biped, scale, reset);
    if (!biped) return;
    const bool pipboy = WearsPipBoy(biped);
    for (std::size_t i = 0; i < kBipedEntries; ++i) ApplyEntry(biped, i, pipboy);
}

// Biped::AttachObject (id 15701): one slot's model, once its file has loaded.
std::uintptr_t AttachHook(void* biped, void* model, void* part, int slot) {
    const std::uintptr_t r = g_origAttach(biped, model, part, slot);
    if (biped && slot >= 0 && static_cast<std::size_t>(slot) < kBipedEntries) {
        ApplyEntry(biped, static_cast<std::size_t>(slot), WearsPipBoy(biped));
    }
    return r;
}

// Biped::AttachAmmo (id 15688): the equipped ammo, filed in the last entry.
void AttachAmmoHook(void* biped, void* ammo) {
    g_origAttachAmmo(biped, ammo);
    if (biped) ApplyEntry(biped, kBipedEntries - 1, false);
}

// The placement's first `lea rcx, [reg+0x30]` (the armature's slot form)
// followed by a call to the slot test: the per-slot armature test (1.6.1170
// 0x213437, 1.5.97 0x1c6de6, VR 0x1d728c, 1.6.659 0x1d3d57, 1.7.104 0x218d07).
std::uintptr_t FindArmaSlotCall(std::uintptr_t place, std::uintptr_t hasSlot) {
    const auto* code = reinterpret_cast<const std::uint8_t*>(place);
    for (std::size_t i = 0; i + 9 < kPlaceScan; ++i) {
        if ((code[i] & 0xfe) != 0x48 || code[i + 1] != 0x8d || (code[i + 2] & 0xf8) != 0x48 ||
            code[i + 3] != 0x30 || code[i + 4] != 0xe8) continue;
        const std::uintptr_t call = place + i + 4;
        if (call + 5 + *reinterpret_cast<const std::int32_t*>(call + 1) == hasSlot) return call;
    }
    return 0;
}

// The placement's ARMO slot test call, found by its bytes; it also names the
// slot test itself (g_origHasSlot). 0 when this build lacks it.
std::uintptr_t FindAddonSlotCall() {
    const std::uintptr_t match = ScanSignature(kAddonSlotCall);
    if (!match) return 0;
    const std::uintptr_t call = match + kAddonSlotCallOffset;
    g_origHasSlot = reinterpret_cast<HasSlotFn>(call + 5 + *reinterpret_cast<const std::int32_t*>(call + 1));
    return call;
}

bool InstallAddonSlots() {
    const std::uintptr_t call = FindAddonSlotCall();
    if (!call) {
        Log("armor: the addon slot test is not in this build; addon slots not installed");
        return false;
    }
    return PatchCall(call, reinterpret_cast<void*>(&HasSlotHook), "addon slot test");
}

bool InstallWornItemRule() {
    const std::uintptr_t place = Resolve("Biped::PlaceAddon", ids::kBipedPlaceAddon, nullptr);
    if (!g_origHasSlot) FindAddonSlotCall();
    const std::uintptr_t call = place && g_origHasSlot
        ? FindArmaSlotCall(place, reinterpret_cast<std::uintptr_t>(g_origHasSlot)) : 0;
    if (!call) {
        Log("armor: the placement's armature slot test was not found; worn items do not outrank outfit parts");
        return false;
    }
    g_origPlace = reinterpret_cast<PlaceFn>(place);
    const int n = PatchAllCalls(place, reinterpret_cast<void*>(&PlaceHook), "Biped::PlaceAddon");
    const bool test = PatchCall(call, reinterpret_cast<void*>(&ArmaSlotHook), "armature slot test");
    Log("armor: patched %d Biped::PlaceAddon calls and the armature slot test at +0x%zx", n,
        static_cast<std::size_t>(call - place));
    return n > 0 && test;
}

bool InstallSleeves() {
    const std::uintptr_t update = Resolve("Biped::Update", ids::kBipedUpdate, nullptr);
    const std::uintptr_t attach = Resolve("Biped::AttachObject", ids::kBipedAttachObject, nullptr);
    const std::uintptr_t ammo = Resolve("Biped::AttachAmmo", ids::kBipedAttachAmmo, nullptr);
    if (!update || !attach || !ammo) {
        Log("armor: a biped address is unresolved; Pip-Boy sleeves not installed");
        return false;
    }
    g_origUpdate = reinterpret_cast<UpdateFn>(update);
    g_origAttach = reinterpret_cast<AttachFn>(attach);
    g_origAttachAmmo = reinterpret_cast<AttachAmmoFn>(ammo);
    const int a = PatchAllCalls(update, reinterpret_cast<void*>(&UpdateHook), "Biped::Update");
    const int b = PatchAllCalls(attach, reinterpret_cast<void*>(&AttachHook), "Biped::AttachObject");
    const int c = PatchAllCalls(ammo, reinterpret_cast<void*>(&AttachAmmoHook), "Biped::AttachAmmo");
    Log("armor: patched %d Biped::Update, %d Biped::AttachObject and %d Biped::AttachAmmo calls", a, b, c);
    return a > 0 && b > 0 && c > 0;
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
    const bool addons = g_pendingAddons.empty() || InstallAddonSlots();
    const bool sleeves = InstallSleeves();
    const bool worn = InstallWornItemRule();
    Log("armor: addon slots %s, Pip-Boy sleeves %s, worn-item rule %s", addons ? "installed" : "NOT installed",
        sleeves ? "installed" : "NOT installed", worn ? "installed" : "NOT installed");
    return addons || sleeves || worn;
}

void ResolvePipBoyForms() {
    ResolveList(g_pendingPipBoys, "Pip-Boys", [](void* form, std::uint32_t) { g_pipboys.insert(form); });
    ResolveList(g_pendingAddons, "outfits with addon slots",
            [](void* form, std::uint32_t slots) { g_addonSlots[form] = slots; });
}

}  // namespace tesruntime
