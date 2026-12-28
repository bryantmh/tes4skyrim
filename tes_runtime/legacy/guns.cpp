#include "guns.h"

#include <intrin.h>

#include <cstdlib>
#include <memory>
#include <string>
#include <unordered_map>
#include <vector>

#include "addresses.h"
#include "beam.h"
#include "engine.h"
#include "fire.h"
#include "gun_holster.h"
#include "gun_mods.h"
#include "gun_pair.h"
#include "gun_scope.h"
#include "gun_npc_fire.h"
#include "gun_spread.h"
#include "hook.h"
#include "ids.h"
#include "json.h"
#include "log.h"
#include "mines.h"
#include "thrown.h"

namespace tesruntime {

namespace {

// The hand type a sidecar gun reports when its entry names none (FO3/FNV
// guns); Morrowind thrown weapons carry their own ("hand_type": 14).
// See: docs/commentary/tes_runtime_guns.md#thrown
constexpr int kGunHandType = 13;
// The engine's interned animation string table (id 11437): iRightHandType
// sits at +0x390, iLeftHandType at +0x388 (0x1dfc20 on 1.6.659).
constexpr std::size_t kTableRightHandType = 0x390;

struct GunProfile {
    int cls = 0, reload = 0, attack = 0, clipSize = 0, automatic = 0;
    int handType = kGunHandType;
};

struct PendingForm {
    std::uint32_t local = 0;
    std::string file;
};

struct PendingGun {
    bool pairs = true;  // a player may hold it; false for one built into a creature
    std::uint32_t local = 0;
    std::string file;
    GunProfile profile;
    std::vector<PendingForm> ammo;
    PendingForm projectile;
    GunTraits traits;
    std::string scope;
    std::string holster;
    float minSpread = 0.0f;
    float spread = 0.0f;
    std::string skill;
};

// The actor's active BShkbAnimationGraph, read the way tools/live/graph_vars.py
// reads it: AIProcess +8 MiddleHighProcess, +0x1a8 BSAnimationGraphManager,
// whose BSTSmallArray of graphs sits at +0x40 (capacity|local flag), +0x48
// (inline element or heap pointer), +0x50 (size).
constexpr std::size_t kActorProcessOffset = 0xf8;
constexpr std::size_t kMiddleHighOffset = 0x8;
constexpr std::size_t kGraphManagerOffset = 0x1a8;
constexpr std::size_t kGraphsCapacityOffset = 0x40;
constexpr std::size_t kGraphsDataOffset = 0x48;
constexpr std::size_t kGraphsSizeOffset = 0x50;

using HandTypeFn = int (*)(void* form);
using SetVarIntFn = bool (*)(void* graph, void* name, int value);
using SetVarFloatFn = bool (*)(void* graph, void* name, float value);
using TableFn = void* (*)();

HandTypeFn  g_origHandType = nullptr;
SetVarIntFn g_origSetVar = nullptr;
SetVarFloatFn g_setVarFloat = nullptr;
TableFn     g_table = nullptr;

std::vector<PendingGun> g_pending;
std::unordered_map<void*, GunProfile> g_guns;
void* g_lastGun = nullptr;
// Callers that keep the vanilla answer: the attack IDLE tree conditions on
// GetEquippedItemType == 12 to send crossbowAttackStart, and scripts expect
// the vanilla range.
std::uintptr_t g_vanillaCallers[2] = {0, 0};

thread_local ItemTypes t_types = ItemTypes::kOwn;
constexpr int kOneHandedType = 1;
constexpr int kCrossbowType = 12;

bool WantsVanillaType(std::uintptr_t ret) {
    for (std::uintptr_t fn : g_vanillaCallers) {
        if (fn && ret > fn && ret < fn + ids::kEquippedItemTypeSpan) return true;
    }
    return false;
}

// The gun's graph values the hand-type write carries. Not iGunAuto: that is
// the button, which only the press and the release write; every action
// rewrites these, and a release followed by any action restarted the fire.
// See: docs/commentary/tes_runtime_guns.md#held-fire
constexpr int kVarCount = 4;
// Interned once; the graph setter takes the BSFixedString by reference.
std::unique_ptr<FixedString> g_varNames[kVarCount];
const char* const kVarNames[kVarCount] = {"iGunClass", "iGunReload", "iGunAttack", "iGunClipSize"};

// A sidecar form reference: {"id": local hex FormID, "file": owning plugin}.
PendingForm ParseForm(const Json& j) {
    PendingForm f;
    f.local = static_cast<std::uint32_t>(std::strtoul(j["id"].asString().c_str(), nullptr, 16));
    f.file = j["file"].asString();
    return f;
}

// A sidecar entry's traits; an entry of an older build lacks the later ones.
GunTraits ParseTraits(const Json& entry) {
    GunTraits t;
    t.drySound = entry["dry_sound"].asString();
    t.sightFov = static_cast<float>(entry["sight_fov"].asNumber());
    t.sightUsage = static_cast<float>(entry["sight_usage"].asNumber());
    t.rangeMin = static_cast<float>(entry["range"].at(0).asNumber());
    t.rangeMax = static_cast<float>(entry["range"].at(1).asNumber());
    t.fireDelayMin = static_cast<float>(entry["fire_delay"].at(0).asNumber());
    t.fireDelayMax = static_cast<float>(entry["fire_delay"].at(1).asNumber());
    t.clipSize = entry["clip_size"].asInt();
    t.ammoUse = entry["ammo_use"].asInt(1);
    t.automatic = entry["auto"].asInt() != 0;
    t.thrown = entry["thrown"].asInt() != 0;
    t.flight = entry["flight"].asInt(t.thrown) != 0;
    t.fuse = static_cast<float>(entry["fuse"].asNumber());
    t.hopper = entry["hopper"].asInt() != 0;
    t.casing = entry["casing"].asString();
    t.noReloadJam = entry["no_reload_jam"].asInt() != 0;
    t.aimsThird = entry["aims_third"].asInt(1) != 0;
    t.aimsFirst = entry["aims_first"].asInt(1) != 0;
    return t;
}

void LoadSidecar(const std::string& name, const Json& doc) {
    if (doc["version"].asInt() != 1) {
        Log("guns: %s has version %d, want 1", name.c_str(), doc["version"].asInt());
        return;
    }
    int n = 0;
    for (const auto& kv : doc["guns"].fields()) {
        PendingGun g;
        g.local = static_cast<std::uint32_t>(std::strtoul(kv.first.c_str(), nullptr, 16));
        g.file = kv.second["file"].asString();
        g.profile.cls = kv.second["class"].asInt();
        g.pairs = kv.second["pairs"].asInt(1) != 0;
        g.profile.reload = kv.second["reload"].asInt();
        g.profile.attack = kv.second["attack"].asInt(-1);
        g.profile.clipSize = kv.second["clip_size"].asInt();
        g.profile.automatic = kv.second["auto"].asInt();
        g.profile.handType = kv.second["hand_type"].asInt(kGunHandType);
        g.traits = ParseTraits(kv.second);
        if (g.profile.attack < 0) g.profile.attack = 0;
        g.minSpread = static_cast<float>(kv.second["min_spread"].asNumber());
        g.spread = static_cast<float>(kv.second["spread"].asNumber());
        g.skill = kv.second["skill"].asString();
        g.scope = kv.second["scope"].asString();
        g.holster = kv.second["holster"].asString();
        for (const Json& a : kv.second["ammo"].items()) g.ammo.push_back(ParseForm(a));
        if (kv.second["projectile"].isObject()) g.projectile = ParseForm(kv.second["projectile"]);
        g_pending.push_back(std::move(g));
        ++n;
    }
    LoadMineSidecar(doc["mines"]);
    for (const Json& m : doc["mods"].items()) {
        const PendingForm kit = ParseForm(m["kit"]), gun = ParseForm(m["gun"]), modded = ParseForm(m["modded"]);
        AddGunModRow({kit.local, gun.local, modded.local, kit.file, gun.file, modded.file});
    }
    Log("guns: %s: %d guns", name.c_str(), n);
}

int HandTypeHook(void* form) {
    const int v = g_origHandType(form);
    if (!form && t_types == ItemTypes::kBothHands) return kCrossbowType;
    if (!form || g_guns.empty()) return v;
    if (At<std::uint8_t>(form, kFormType) != kFormTypeWeapon) return v;
    auto it = g_guns.find(form);
    if (it == g_guns.end()) return v;
    if (WantsVanillaType(reinterpret_cast<std::uintptr_t>(_ReturnAddress()))) {
        return t_types == ItemTypes::kOneHanded ? kOneHandedType : v;
    }
    g_lastGun = form;
    return it->second.handType;
}

// The gun's graph values in kVarNames order.
void GunValues(const GunProfile& p, int (&out)[kVarCount]) {
    const int values[kVarCount] = {p.cls, p.reload, p.attack, p.clipSize};
    for (int i = 0; i < kVarCount; ++i) out[i] = values[i];
}

bool SetVarHook(void* graph, void* name, int value) {
    const bool r = g_origSetVar(graph, name, value);
    if (!g_lastGun || !name) return r;
    auto it = g_guns.find(g_lastGun);
    if (it == g_guns.end() || value != it->second.handType) return r;
    void* table = g_table();
    if (!table || At<void*>(name, 0) != At<void*>(table, kTableRightHandType)) return r;
    int values[kVarCount];
    GunValues(it->second, values);
    for (int i = 0; i < kVarCount; ++i) {
        if (!g_varNames[i]) g_varNames[i].reset(new FixedString(kVarNames[i]));
        g_origSetVar(graph, &g_varNames[i]->ptr, values[i]);
    }
    return r;
}

}  // namespace

void AnswerItemTypes(ItemTypes types) { t_types = types; }

bool ResolveGraphSetters() {
    g_origSetVar = reinterpret_cast<SetVarIntFn>(
        Resolve("BShkbAnimationGraph::SetVariableInt", ids::kGraphSetVariableInt, nullptr));
    g_setVarFloat = reinterpret_cast<SetVarFloatFn>(
        Resolve("BShkbAnimationGraph::SetVariableFloat", ids::kGraphSetVariableFloat, nullptr));
    return g_origSetVar && g_setVarFloat;
}

bool InstallGuns() {
    ForEachSidecar("guns.json", LoadSidecar);
    if (g_pending.empty()) {
        Log("guns: no gun sidecars; routing not installed");
        return false;
    }
    const std::uintptr_t handType = Resolve("GetHandAnimType", ids::kHandAnimType, nullptr);
    const std::uintptr_t table = Resolve("AnimStringTable", ids::kAnimStringTable, nullptr);
    if (!handType || !ResolveGraphSetters() || !table) {
        Log("guns: an address is unresolved; routing not installed");
        return false;
    }
    g_origHandType = reinterpret_cast<HandTypeFn>(handType);
    g_table = reinterpret_cast<TableFn>(table);
    g_vanillaCallers[0] = Resolve("GetEquippedItemType(condition)", ids::kEquippedItemTypeCondition, nullptr);
    g_vanillaCallers[1] = Resolve("GetEquippedItemType(papyrus)", ids::kEquippedItemTypeNative, nullptr);
    if (!g_vanillaCallers[0]) {
        Log("guns: the GetEquippedItemType condition is unresolved; routing not installed");
        return false;
    }
    const int a = PatchAllCalls(handType, reinterpret_cast<void*>(&HandTypeHook), "GetHandAnimType");
    const int b = PatchAllCalls(reinterpret_cast<std::uintptr_t>(g_origSetVar), reinterpret_cast<void*>(&SetVarHook), "SetVariableInt");
    InstallMines();
    InstallThrown();
    InstallBeams();
    InstallGunSpread();
    if (!InstallNpcFire()) Log("npc fire: an address is missing; NPCs fire by their combat style");
    InstallGunHolster();
    return a > 0 && b > 0 && InstallFire();
}

// Whether gun class `cls` (gun_vocabulary_falloutnv.py's GUN_CLASSES: 1hp, 2hr, 2ha, 2hh, 2hl...) takes both hands.
static bool TwoHandedClass(int cls) { return cls >= 1 && cls <= 4; }

void ResolveGunForms() {
    int n = 0;
    for (const PendingGun& g : g_pending) {
        void* form = FormFromFile(g.local, g.file);
        if (!form) continue;
        g_guns[form] = g.profile;
        std::vector<void*> ammo;
        for (const PendingForm& a : g.ammo) {
            if (void* f = FormFromFile(a.local, a.file)) ammo.push_back(f);
        }
        void* projectile = g.projectile.local ? FormFromFile(g.projectile.local, g.projectile.file) : nullptr;
        RegisterGunAmmo(form, std::move(ammo), projectile, g.traits);
        RegisterGunSpread(form, g.minSpread, g.spread, g.skill, TwoHandedClass(g.profile.cls));
        if (!g.scope.empty()) RegisterGunScope(form, g.scope);
        RegisterGunHolster(form, g.holster);
        if (g.pairs && g.profile.cls == 0 && g.profile.handType == kGunHandType) RegisterPairGun(form);
        ++n;
    }
    Log("guns: %d of %zu guns resolved", n, g_pending.size());
    InstallGunScope();
    ResolveMines();
    InstallGunMods();
    InstallGunPair();
}

// Applies `set(graph, name)` to every graph of the actor (`only` >= 0: that one alone); the successes.
template <class Set>
int ForEachGraph(void* actor, const char* name, Set set, int only = -1) {
    void* process = At<void*>(actor, ActorField(kActorProcessOffset));
    void* middleHigh = process ? At<void*>(process, kMiddleHighOffset) : nullptr;
    void* manager = middleHigh ? At<void*>(middleHigh, kGraphManagerOffset) : nullptr;
    if (!manager) return 0;
    const std::int32_t size = At<std::int32_t>(manager, kGraphsSizeOffset);
    const bool local = (At<std::uint32_t>(manager, kGraphsCapacityOffset) & 0x80000000u) != 0;
    void* slot = static_cast<char*>(manager) + kGraphsDataOffset;
    void* graphs = local ? slot : At<void*>(slot, 0);
    FixedString var(name);
    int n = 0;
    for (std::int32_t i = 0; graphs && i < size; ++i) {
        void* graph = At<void*>(graphs, i * sizeof(void*));
        if (graph && (only < 0 || i == only) && set(graph, &var.ptr)) ++n;
    }
    return n;
}

int SetActorGraphInt(void* actor, const char* name, int value) {
    return ForEachGraph(actor, name, [value](void* g, void** n) { return g_origSetVar(g, n, value); });
}

int SetActorGraphFloat(void* actor, const char* name, float value) {
    return ForEachGraph(actor, name, [value](void* g, void** n) { return g_setVarFloat(g, n, value); });
}

void SetActorAim(void* actor, const GunTraits& gun, float blend) {
    const bool plays[] = {gun.aimsThird, gun.aimsFirst};
    for (int view = 0; view < 2; ++view) {
        const float value = plays[view] ? blend : 0.0f;
        ForEachGraph(actor, "fGunZoom", [value](void* g, void** n) { return g_setVarFloat(g, n, value); }, view);
    }
}

void SetActorAimClips(void* actor, const GunTraits& gun, bool aimed) {
    const bool plays[] = {gun.aimsThird, gun.aimsFirst};
    for (int view = 0; view < 2; ++view) {
        const int value = aimed && plays[view] ? 1 : 0;
        ForEachGraph(actor, "iGunZoom", [value](void* g, void** n) { return g_origSetVar(g, n, value); }, view);
    }
}

bool IsFalloutGun(void* weapon) {
    auto it = g_guns.find(weapon);
    return it != g_guns.end() && it->second.handType == kGunHandType;
}

// The engine queues a new hand type behind the animation-set load and, for a
// gun, never applies it, so the graph keeps the last weapon's pose. See:
// docs/commentary/tes_runtime_guns.md#hand-type-write
bool ApplyGunHand(void* actor, void* weapon) {
    const bool pair = HoldsPair(actor);
    const int hands = FiringHands(actor);
    auto it = g_guns.find(pair && hands == kLeftHand ? HeldForm(actor, true) : weapon);
    if (!actor || it == g_guns.end()) return false;
    SetActorGraphInt(actor, "iRightHandType", it->second.handType);
    SetActorGraphInt(actor, "iLeftHandType", it->second.handType);
    int values[kVarCount];
    GunValues(it->second, values);
    if (pair) {
        values[0] = PairClass(hands);
        values[1] = 0;
    }
    // A pair's clip size is its emptier magazine's, which fire.cpp writes with the shots.
    for (int i = 0; i < (pair ? kVarCount - 1 : kVarCount); ++i) SetActorGraphInt(actor, kVarNames[i], values[i]);
    return true;
}

}  // namespace tesruntime
