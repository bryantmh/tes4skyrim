#include "condition.h"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <map>
#include <mutex>
#include <random>
#include <utility>

#include "addresses.h"
#include "condition_internal.h"
#include "condition_ui.h"
#include "engine.h"
#include "fire.h"
#include "game_calls_internal.h"
#include "hit_hook.h"
#include "hook.h"
#include "ids.h"
#include "log.h"
#include "main_thread.h"
#include "mod_event.h"
#include "part.h"
#include "peers.h"
#include "perk_powers.h"
#include "ref_handle.h"
#include "repair.h"
#include "script_tables.h"

namespace tesruntime::condition {

namespace {

namespace ids = mw::ids;
using mw::PostToMainThread;
using mw::gamecalls::PlayerRef;

constexpr std::uint32_t kSaveRecord = 'COND';
constexpr std::uint32_t kChargeRecord = 'CHRG';
constexpr std::uint32_t kPlainRecord = 'CHRF';
constexpr std::uint32_t kSaveVersion = 1;

// The player's hands are looked at this often: a broken weapon leaves them.
constexpr int kTickMs = 250;

// The engine's fists, a weapon record of their own.
constexpr std::uint32_t kUnarmedWeapon = 0x1F4;

// Oblivion's pick of the piece a blow lands on tries again this often while it finds a bare spot.
constexpr int kArmorTries = 7;

// The converter's index of the effects that raise New Vegas's damage threshold (magic_falloutnv.py).
constexpr int kThresholdEffect = 1001;

// Actor values of the two armor skills, by TESObjectARMO's weight class.
constexpr int kHeavyArmorSkill = 11, kLightArmorSkill = 12;
constexpr std::uint32_t kHeavyClass = 1;

// RemoveItem's reason for an item put into another inventory.
constexpr std::uint32_t kReasonStore = 4;

// An item's identity: its owner's FormID and the id the owner gave it. An item lying in the world is its own
// owner, under id 0.
using Identity = std::pair<std::uint32_t, std::uint16_t>;

// What is kept by identity: a condition from 0 to 1, or points of charge spent.
using Store = std::map<Identity, float>;

// TESUniqueIDChangeEvent.
struct UniqueIdChange {
    std::uint32_t oldOwner, newOwner, form;
    std::uint16_t oldId, newId;
};

// InventoryEntryData, and a node of its list of ExtraDataLists.
struct ListNode {
    void* list;
    ListNode* next;
};
struct Entry {
    void* form;
    ListNode* lists;
    std::int32_t count;
    std::uint32_t pad;
};

using GetIdentityFn = void (*)(void* list, std::uint16_t* id, std::uint32_t* owner);
using SetIdentityFn = void (*)(void* changes, void* list, void* from, void* form);
using HasTypeFn = bool (*)(void* list, std::uint8_t type);
using ChangesFn = void* (*)(void* extraList);
using ListCountFn = std::int32_t (*)(void* list);
using ListHealthFn = float (*)(void* list);
using SetHealthFn = void (*)(void* list, float health);
using EquippedFn = Entry* (*)(void* process, bool left);
using EntryDamageFn = float (*)(void* entry, void* owner, float mult, bool ammo);
using EntryHealthFn = float (*)(void* entry);
using EntryArmorFn = float (*)(void* entry, float perks, float skill);
using ActorEntryDamageFn = float (*)(void* actor, void* entry);
using ActorDamageFn = float (*)(void* actor, void* weapon, void* ammo, float health);
using EntryValueFn = std::int32_t (*)(void* entry);
using PickUpFn = void (*)(void* changes, void* ref, std::uint32_t count, bool told, bool worn);
using EntryNameFn = const char* (*)(void* entry);
using ProcessEventFn = int (*)(void* sink, const void* event, void* source);
using UnequipFn = void (*)(void* vm, std::uint32_t stack, void* actor, void* form, bool prevent, bool silent);
using ItemCountFn = std::int32_t (*)(void* vm, std::uint32_t stack, void* ref, void* form);
using RemoveItemFn = void* (*)(void* ref, std::uint32_t* handle, void* item, std::int32_t count, std::uint32_t reason,
                               void* list, void* moveTo, const float* dropAt, const float* rotation);

struct Engine {
    GetIdentityFn getIdentity = nullptr;
    SetIdentityFn setIdentity = nullptr;
    HasTypeFn hasType = nullptr;
    ChangesFn changes = nullptr;
    ListCountFn listCount = nullptr;
    ListHealthFn listHealth = nullptr;
    ListHealthFn listHealthPerc = nullptr;
    SetHealthFn setHealth = nullptr;
    EquippedFn equipped = nullptr;
    EntryDamageFn entryDamage = nullptr;
    EntryHealthFn entryHealth = nullptr;
    ActorEntryDamageFn actorEntryDamage = nullptr;
    ActorDamageFn actorDamage = nullptr;
    EntryValueFn entryValue = nullptr;
    EntryArmorFn entryArmor = nullptr;
    EntryNameFn entryName = nullptr;
    PickUpFn pickUp = nullptr;
    UnequipFn unequip = nullptr;
    ItemCountFn itemCount = nullptr;
    ProcessEventFn uniqueIdSink = nullptr;
};

Engine g_engine;
SKSEMessagingInterface* g_messaging = nullptr;
Store g_conditions;
Store g_spent;
// The charge spent by items without a list of their own, by {owner, form}.
std::map<std::pair<std::uint32_t, std::uint32_t>, float> g_spentPlain;
std::mutex g_lock;
// The factor of the bow or gun whose projectile this thread is setting up.
thread_local float t_launcherFactor = 1.0f;

// ------------------------------------------------------------ the store ----

// The condition its plugin gave an item, kept as an item health below whole.
// See: docs/commentary/tes_runtime_condition.md#authored-condition
float AuthoredCondition(void* list) {
    const float listed = g_engine.listHealth ? g_engine.listHealth(list) : 1.0f;
    return listed > 0.0f && listed < 1.0f ? listed : 1.0f;
}

float ListCondition(void* list) {
    std::uint16_t id = 0;
    std::uint32_t owner = 0;
    if (!list || !g_engine.getIdentity) return 1.0f;
    g_engine.getIdentity(list, &id, &owner);
    if (id) {
        std::lock_guard<std::mutex> lock(g_lock);
        const auto found = g_conditions.find({owner, id});
        if (found != g_conditions.end()) return found->second;
    }
    return AuthoredCondition(list);
}

void* ChangesOf(void* ref) {
    return ref && g_engine.changes ? g_engine.changes(static_cast<char*>(ref) + ids::kOffRefExtraList) : nullptr;
}

Entry* HeldEntry(void* actor, bool left) {
    void* process = actor ? At<void*>(actor, ActorField(ids::kOffActorProcess)) : nullptr;
    return process && g_engine.equipped ? g_engine.equipped(process, left) : nullptr;
}

// The hands' own list of a held entry: the one worn there.
void* WornList(const Entry* entry, bool left) {
    for (const ListNode* node = entry ? entry->lists : nullptr; node; node = node->next) {
        if (node->list && g_engine.hasType(node->list, left ? ids::kExtraWornLeft : ids::kExtraWorn)) return node->list;
    }
    return nullptr;
}

// How much of its damage the held weapon keeps.
float HeldFactor(void* actor, bool left) {
    const Entry* entry = HeldEntry(actor, left);
    const Kind* kind = entry ? KindOf(entry->form) : nullptr;
    return kind ? DamageFactor(*kind->rules, kind->weapon, ListCondition(WornList(entry, left))) : 1.0f;
}

// ------------------------------------------------------ damage and value ----

float EntryFactor(void* entry) {
    const Kind* kind = entry ? KindOf(static_cast<Entry*>(entry)->form) : nullptr;
    return kind ? DamageFactor(*kind->rules, kind->weapon, EntryCondition(entry)) : 1.0f;
}

float EntryDamageHook(void* entry, void* owner, float mult, bool ammo) {
    return g_engine.entryDamage(entry, owner, mult, ammo) * EntryFactor(entry);
}

float ActorEntryDamageHook(void* actor, void* entry) {
    return g_engine.actorEntryDamage(actor, entry) * EntryFactor(entry);
}

// A placed item's health is its form's health, 0 for every form in Skyrim, times its percent: the percent alone
// is its condition.
void PlacedHealthHook(void* list, float) { g_engine.setHealth(list, g_engine.listHealthPerc(list)); }

// The engine gives an item picked up from the world an id only when the reference or its form is flagged as
// scripted, so one the store knows is flagged first.
// See: docs/commentary/tes_runtime_condition.md#one-condition-per-item
void PickUpHook(void* changes, void* ref, std::uint32_t count, bool told, bool worn) {
    bool known = false;
    if (ref) {
        std::lock_guard<std::mutex> lock(g_lock);
        const Identity lying{mw::FormIdOf(ref), 0};
        known = g_conditions.count(lying) > 0 || g_spent.count(lying) > 0;
    }
    if (known) At<std::uint32_t>(ref, kFormFlags) |= kFormFlagScripted;
    g_engine.pickUp(changes, ref, count, told, worn);
}

// The right hand's share of the damage the menus total up.
float RightHandDamageHook(void* actor, void* weapon, void* ammo, float health) {
    return g_engine.actorDamage(actor, weapon, ammo, health) * (weapon ? HeldFactor(actor, false) : 1.0f);
}

// A projectile's setup asks for its launcher's tempering, then for its damage (TakeLauncherFactor).
float LauncherHealthHook(void* entry) {
    t_launcherFactor = EntryFactor(entry);
    return g_engine.entryHealth(entry);
}


float EntryArmorHook(void* entry, float perks, float skill) {
    const float rating = g_engine.entryArmor(entry, perks, skill);
    const Kind* kind = entry ? KindOf(static_cast<Entry*>(entry)->form) : nullptr;
    return kind ? rating * ArmorFactor(*kind->rules, EntryCondition(entry)) : rating;
}

std::int32_t EntryValueHook(void* entry) {
    const std::int32_t value = g_engine.entryValue(entry);
    const Kind* kind = entry ? KindOf(static_cast<Entry*>(entry)->form) : nullptr;
    if (!kind) return value;
    return static_cast<std::int32_t>(static_cast<float>(value) * ValueFactor(*kind->rules, EntryCondition(entry)));
}

// ----------------------------------------------------------------- wear ----

void Notify(const char* gmst, const char* fallback, const std::string& name) {
    const std::string format = mw::GmstText(gmst, fallback);
    const std::size_t at = format.find("%s");
    mw::gamecalls::Notify(at == std::string::npos ? format : format.substr(0, at) + name + format.substr(at + 2));
}

// Wears one item of `actor` by `points`. Only the player's can break:
// an NPC's stops at its last point, since nobody would mend it.
void WearItem(void* actor, const Carried& item, float points) {
    if (points <= 0.0f || !item.list) return;
    const float health = item.kind->weapon.health;
    const float least = actor == PlayerRef() ? 0.0f : std::min(1.0f, item.condition * health);
    const float after = std::max(least, item.condition * health - points);
    SetCondition(actor, item, after / health);
    if (actor == PlayerRef()) {
        Log("condition: %s wears %.2f, %.1f of %.0f left", ItemName(item).c_str(), points, after, health);
    }
}

void Wear(std::uint32_t actorId, std::uint32_t weaponId, bool left, float points) {
    void* actor = mw::gamecalls::RefByRuntimeId(actorId);
    const Carried held = HeldWeapon(actor, left);
    if (held.kind && mw::FormIdOf(held.form) == weaponId) WearItem(actor, held, points);
}

// OpenMW's turns for Disintegrate Armor as Skyrim slots, by ArmorPart.
constexpr std::uint32_t kPartSlots[kArmorParts] = {1u << 9, 1u << 2,  1u << 27,          1u << 28, 1u << 3,
                                                   1u << 29, 0x1003, 1u << 19 | 1u << 8, 1u << 7};

int PartOf(void* armor) {
    const std::uint32_t slots = At<std::uint32_t>(armor, ids::kOffArmorSlots);
    int part = 0;
    while (part < kArmorParts && !(slots & kPartSlots[part])) ++part;
    return part;
}

std::vector<Carried> WornArmor(void* ref) {
    std::vector<Carried> worn = CarriedItems(ref);
    worn.erase(std::remove_if(worn.begin(), worn.end(), [](const Carried& item) {
        return !item.kind->armor || !item.worn || item.condition <= 0.0f || PartOf(item.form) == kArmorParts;
    }), worn.end());
    return worn;
}

// The worn piece a blow lands on, or null for a bare spot, which Morrowind's rules leave at that.
const Carried* StruckPiece(const std::vector<Carried>& worn) {
    static std::mt19937 engine{std::random_device{}()};
    for (int tries = 0; tries < kArmorTries; ++tries) {
        int roll = std::uniform_int_distribution<int>(0, 99)(engine);
        bool once = false;
        for (const Carried& item : worn) {
            const Rules& rules = *item.kind->rules;
            roll -= ArmorChance(rules, static_cast<ArmorPart>(PartOf(item.form)));
            if (roll < 0) return &item;
            once = once || rules.game == Game::kMorrowind;
        }
        if (once) break;
    }
    return nullptr;
}

float ArmorSkill(void* actor, void* armor) {
    const bool heavy = At<std::uint32_t>(armor, ids::kOffArmorWeight) == kHeavyClass;
    void* values = static_cast<char*>(actor) + ActorField(ids::kOffActorValueOwner);
    return VCall<float (*)(void*, int)>(values, 1)(values, heavy ? kHeavyArmorSkill : kLightArmorSkill);
}

// One blow on `actorId`: what armor `stopped` wears the piece it lands on, and what a block kept off wears a
// Morrowind shield. `armed` false is a creature's claws, which do not wear Morrowind's armor (OpenMW applyArmor).
void WearArmor(std::uint32_t actorId, float stopped, float blocked, bool armed) {
    void* actor = mw::gamecalls::RefByRuntimeId(actorId);
    if (!actor || !Enabled()) return;
    const std::vector<Carried> worn = WornArmor(actor);
    for (const Carried& item : worn) {
        if (blocked <= 0.0f || PartOf(item.form) != kShield || item.kind->rules->game != Game::kMorrowind) continue;
        WearItem(actor, item, std::floor(blocked));
        return;
    }
    const Carried* piece = stopped > 0.0f ? StruckPiece(worn) : nullptr;
    if (!piece || (!armed && piece->kind->rules->game == Game::kMorrowind)) return;
    WearItem(actor, *piece, ArmorWear(*piece->kind->rules, stopped, ArmorSkill(actor, piece->form)));
}

void PostWear(void* actor, void* weapon, bool left, float points) {
    if (points <= 0.0f) return;
    const std::uint32_t actorId = mw::FormIdOf(actor), weaponId = mw::FormIdOf(weapon);
    PostToMainThread([=] { Wear(actorId, weaponId, left, points); });
}

// Which hand struck: the left only when the right holds something else.
bool StruckLeft(void* actor, void* weapon) {
    const Entry* right = HeldEntry(actor, false);
    const Entry* left = HeldEntry(actor, true);
    return left && left->form == weapon && !(right && right->form == weapon);
}

// The round in the gun that hit, which New Vegas too reads as the hit lands; plain for any other weapon.
const Ammo& HitAmmo(void* hitData, const Kind* kind) {
    void* attacker = kind && kind->weapon.gun ? RefFromHandle(At<std::uint32_t>(hitData, kHitAggressor)) : nullptr;
    if (!attacker) return AmmoOf(nullptr);
    const bool actor = At<std::uint8_t>(attacker, kFormType) == kFormTypeActor;
    const Ammo& ammo = AmmoOf(actor ? CurrentAmmo(attacker) : nullptr);
    ReleaseRef(attacker);
    return ammo;
}

// What perks make of `threshold` for a hit by `attacker` with `weapon`, in New Vegas's order.
float PerkThreshold(float threshold, void* target, void* attacker, void* weapon) {
    return std::max(0.0f, threshold - mw::ThresholdIgnored(attacker, weapon) + mw::ThresholdAdded(target, weapon));
}

// The damage threshold of what `actor` wears and has on them; `rules`, when given, those of the armor. None while
// weapon condition is off.
float OwnThreshold(void* actor, const Rules** rules) {
    if (!Enabled()) return 0.0f;
    float threshold = mw::gamecalls::ActiveMagnitude(actor, kThresholdEffect);
    for (const Carried& item : WornArmor(actor)) {
        if (item.kind->threshold <= 0.0f) continue;
        if (rules) *rules = item.kind->rules;
        threshold += item.kind->threshold * ArmorFactor(*item.kind->rules, item.condition);
    }
    return threshold;
}

// New Vegas's damage threshold, which Skyrim has no place for: every worn piece's, by its condition, and what
// effects add to it come off the hit before it lands, by the round's rules. The part of it that wears the armor.
// See: docs/commentary/tes_runtime_condition.md#ammunition
float TakeThreshold(void* actor, void* hitData) {
    void* weapon = At<void*>(hitData, kHitWeapon);
    const Kind* kind = KindOf(weapon);
    const Rules* rules = kind && kind->rules->game == Game::kFallout ? kind->rules : nullptr;
    void* attacker = RefFromHandle(At<std::uint32_t>(hitData, kHitAggressor));
    const float threshold = PerkThreshold(OwnThreshold(actor, &rules), actor, attacker, weapon);
    if (attacker) ReleaseRef(attacker);
    float stopped = 0.0f;
    float& damage = At<float>(hitData, kHitTotalDamage);
    if ((!rules && threshold <= 0.0f) || damage <= 0.0f) return 0.0f;
    const Ammo& ammo = HitAmmo(hitData, kind);
    const float before = damage;
    damage = PastThreshold(rules ? *rules : Rules{}, ammo, kind ? kind->clip : 0, damage, threshold, &stopped);
    if (damage != before) Log("condition: a hit of %.1f lands as %.1f, threshold %.1f", before, damage, threshold);
    const float fatigue = ammo.fatigue(0.0f);
    if (fatigue > 0.0f) {
        PostToMainThread([id = mw::FormIdOf(actor), fatigue] { mw::gamecalls::TakeStamina(id, fatigue); });
    }
    return stopped;
}

void PostArmorWear(void* actor, void* hitData) {
    const float ofThreshold = TakeThreshold(actor, hitData);
    const float stopped = At<float>(hitData, kHitResisted) + ofThreshold;
    const float share = At<float>(hitData, kHitBlocked);
    const float landed = stopped + At<float>(hitData, kHitTotalDamage);
    const float blocked = share > 0.0f && share < 1.0f ? landed * share / (1.0f - share) : 0.0f;
    if (stopped <= 0.0f && blocked <= 0.0f) return;
    void* weapon = At<void*>(hitData, kHitWeapon);
    const bool armed = weapon && mw::FormIdOf(weapon) != kUnarmedWeapon;
    const std::uint32_t actorId = mw::FormIdOf(actor);
    PostToMainThread([=] { WearArmor(actorId, stopped, blocked, armed); });
}

// With weapon condition off no armor has a threshold, but the player's perks still give theirs.
void OnHit(void* actor, void* hitData) {
    if (!Enabled()) {
        if (actor == PlayerRef()) TakeThreshold(actor, hitData);
        return;
    }
    if (actor && At<std::uint8_t>(actor, kFormType) == kFormTypeActor) PostArmorWear(actor, hitData);
    void* weapon = At<void*>(hitData, kHitWeapon);
    const Kind* kind = KindOf(weapon);
    if (!kind || kind->armor) return;
    void* attacker = RefFromHandle(At<std::uint32_t>(hitData, kHitAggressor));
    if (!attacker) return;
    if (At<std::uint8_t>(attacker, kFormType) == kFormTypeActor && !kind->weapon.gun) {
        PostWear(attacker, weapon, StruckLeft(attacker, weapon),
                 HitWear(*kind->rules, kind->weapon, At<float>(hitData, kHitTotalDamage)));
    }
    ReleaseRef(attacker);
}

// ----------------------------------------------------------- the engine ----

void Move(Store& store, const UniqueIdChange& change, const char* what) {
    const auto found = store.find({change.oldOwner, change.oldId});
    if (found == store.end()) return;
    const float kept = found->second;
    store.erase(found);
    if (change.newOwner) store[{change.newOwner, change.newId}] = kept;
    Log("condition: item %08X moves from %08X #%u to %08X #%u, %s %.3f", change.form, change.oldOwner, change.oldId,
        change.newOwner, change.newId, what, kept);
}

int UniqueIdHook(void* sink, const void* event, void* source) {
    const auto* change = static_cast<const UniqueIdChange*>(event);
    if (change) {
        std::lock_guard<std::mutex> lock(g_lock);
        Move(g_conditions, *change, "condition");
        Move(g_spent, *change, "charge spent");
    }
    return g_engine.uniqueIdSink(sink, event, source);
}

template <typename Fn>
void Bind(Fn& slot, const char* name, std::uint64_t id) {
    slot = reinterpret_cast<Fn>(Resolve(name, id, nullptr));
}

// Repoints the one call of `target` inside the function `owner`.
bool PatchInside(const char* what, std::uint64_t owner, std::size_t scan, std::uint64_t target, void* hook) {
    const std::uintptr_t fn = Resolve(what, owner, nullptr);
    const std::uintptr_t callee = Resolve(what, target, nullptr);
    const std::uintptr_t site = fn && callee ? FindCallTo(fn, scan, callee) : 0;
    return site && PatchCall(site, hook, what);
}

template <typename Fn>
bool PatchEvery(const char* what, Fn original, Fn hook) {
    return original && PatchAllCalls(reinterpret_cast<std::uintptr_t>(original), reinterpret_cast<void*>(hook), what) > 0;
}

void BindEngine() {
    Bind(g_engine.getIdentity, "ExtraDataList::GetUniqueID", ids::kExtraListGetUniqueId);
    Bind(g_engine.setIdentity, "InventoryChanges::SetUniqueID", ids::kInventorySetUniqueId);
    Bind(g_engine.hasType, "ExtraDataList::HasType", ids::kExtraListHasType);
    Bind(g_engine.changes, "ExtraDataList::GetInventoryChanges", ids::kExtraListInventoryChanges);
    Bind(g_engine.listCount, "ExtraDataList::GetCount", ids::kExtraListCount);
    Bind(g_engine.listHealth, "ExtraDataList::GetHealth", ids::kExtraListHealth);
    Bind(g_engine.listHealthPerc, "ExtraDataList::GetHealthPerc", ids::kExtraListHealthPerc);
    Bind(g_engine.setHealth, "ExtraDataList::SetHealth", ids::kExtraListSetHealth);
    Bind(g_engine.equipped, "AIProcess::GetEquippedObject", ids::kProcessEquipped);
    Bind(g_engine.entryDamage, "InventoryEntryData::GetDamage", ids::kEntryDamage);
    Bind(g_engine.entryHealth, "InventoryEntryData::GetHealth", ids::kEntryHealth);
    Bind(g_engine.actorEntryDamage, "Actor entry damage", ids::kActorEntryDamage);
    Bind(g_engine.actorDamage, "Actor weapon damage", ids::kActorDamage);
    Bind(g_engine.entryArmor, "InventoryEntryData armor rating", ids::kEntryArmorRating);
    Bind(g_engine.entryValue, "InventoryEntryData::GetValue", ids::kEntryValue);
    Bind(g_engine.entryName, "InventoryEntryData::GenerateName", ids::kEntryName);
    Bind(g_engine.pickUp, "InventoryChanges::AddReference", ids::kInventoryAddReference);
    Bind(g_engine.unequip, "Actor.UnequipItem", ids::kActorUnequipItem);
    Bind(g_engine.itemCount, "ObjectReference.GetItemCount", ids::kRefGetItemCount);
}

bool InstallIdentity() {
    if (!g_engine.getIdentity || !g_engine.setIdentity || !g_engine.hasType || !g_engine.changes ||
        !g_engine.equipped) {
        return false;
    }
    g_engine.uniqueIdSink = reinterpret_cast<ProcessEventFn>(SwapVtableSlot(
        "SkyrimVM OnUniqueIDChange sink", Resolve("SkyrimVM OnUniqueIDChange sink", ids::kVmUniqueIdSink, nullptr),
        ids::kProcessEventSlot,
        Resolve("SkyrimVM::ProcessEvent(unique id)", ids::kVmUniqueIdProcess, nullptr),
        reinterpret_cast<void*>(&UniqueIdHook)));
    return g_engine.uniqueIdSink != nullptr;
}

void InstallDamage() {
    const bool melee = PatchEvery<EntryDamageFn>("weapon condition: melee damage", g_engine.entryDamage, EntryDamageHook);
    const bool menus = PatchEvery<ActorEntryDamageFn>("weapon condition: menu damage", g_engine.actorEntryDamage,
                                                      ActorEntryDamageHook);
    const bool hands = PatchInside("weapon condition: right hand damage", ids::kActorHandsDamage,
                                   ids::kActorHandsDamageScan, ids::kActorDamage,
                                   reinterpret_cast<void*>(&RightHandDamageHook));
    const bool shot = PatchInside("weapon condition: launcher", ids::kProjectileSetup, ids::kProjectileSetupScan,
                                  ids::kEntryHealth, reinterpret_cast<void*>(&LauncherHealthHook));
    const bool placed = g_engine.listHealthPerc && g_engine.setHealth &&
                        PatchInside("weapon condition: placed items", ids::kRefSetup, ids::kRefSetupScan,
                                    ids::kExtraListSetHealth, reinterpret_cast<void*>(&PlacedHealthHook));
    const bool taken = PatchEvery<PickUpFn>("weapon condition: pick-up", g_engine.pickUp, PickUpHook);
    const bool value = PatchEvery<EntryValueFn>("weapon condition: value", g_engine.entryValue, EntryValueHook);
    const bool armor = PatchEvery<EntryArmorFn>("armor condition: rating", g_engine.entryArmor, EntryArmorHook);
    Log("condition: armor rating %s", armor ? "scaled" : "NOT scaled");
    Log("condition: melee damage %s, projectiles %s, menus %s and %s, value %s, placed items %s, pick-ups %s", melee ? "scaled" : "NOT scaled",
        shot ? "scaled" : "NOT scaled", menus ? "scaled" : "NOT scaled", hands ? "scaled" : "NOT scaled",
        value ? "scaled" : "NOT scaled", placed ? "worn as authored" : "NOT worn", taken ? "followed" : "NOT followed");
}

// `forGood`: an NPC does not put it on again by itself.
void PutAway(void* actor, const Carried& item, bool forGood) {
    if (!g_engine.unequip) return;
    Log("condition: %s of %08X is broken and put away", ItemName(item).c_str(), mw::FormIdOf(actor));
    g_engine.unequip(g_api.vm, 0, actor, item.form, forGood, true);
}

void PutAwayOfPlayer(void* player, const Carried& item) {
    PutAway(player, item, false);
    Notify("sNotifyWeaponBroken", "%s is broken.", ItemName(item));
}

// Whether anything of the player's is worn out: the inventory is only walked for its armor then.
bool PlayerOwnsBroken(void* player) {
    const std::uint32_t id = mw::FormIdOf(player);
    std::lock_guard<std::mutex> lock(g_lock);
    return std::any_of(g_conditions.begin(), g_conditions.end(),
                       [id](const auto& row) { return row.first.first == id && row.second <= 0.0f; });
}

// Armor worn out on the player comes off, and a weapon worn out in the player's hand is put away, and cannot be drawn again
// before it is mended; Fallout's scripts read the held one's condition.
void Tick() {
    void* player = PlayerRef();
    if (!Enabled() || !player) return;
    for (const bool left : {false, true}) {
        const Carried held = HeldWeapon(player, left);
        if (!left) PublishHeldCondition(held.condition);
        if (held.kind && held.condition <= 0.0f) PutAwayOfPlayer(player, held);
    }
    if (!PlayerOwnsBroken(player)) return;
    for (const Carried& item : CarriedItems(player)) {
        if (item.kind->armor && item.worn && item.condition <= 0.0f) PutAwayOfPlayer(player, item);
    }
}

// The player keeps the round's case or drained cell by its own chance, as New Vegas rolls it: 0 to 99, once a shot.
// See: docs/commentary/tes_runtime_condition.md#cases
void SaveCase(void* weapon, const Ammo& ammo) {
    if (!ammo.spent || ammo.spentChance <= 0.0f) return;
    static std::mt19937 engine{std::random_device{}()};
    const float chance = ammo.spentChance * mw::CaseChanceScale(weapon);
    if (static_cast<float>(std::uniform_int_distribution<int>(0, 99)(engine)) > chance) return;
    PostToMainThread([form = ammo.spent] { mw::gamecalls::GiveQuietly(form); });
}

void OnShot(void* actor, void* weapon, bool left) {
    if (actor == PlayerRef()) SaveCase(weapon, AmmoOf(CurrentAmmo(actor)));
    const Kind* kind = KindOf(weapon);
    if (kind) PostWear(actor, weapon, left, AmmoOf(CurrentAmmo(actor)).wear(kind->weapon.use));
}

float ConditionInHand(void* actor, void* weapon) {
    return Enabled() ? HeldWeapon(actor, StruckLeft(actor, weapon)).condition : 1.0f;
}

// See: docs/commentary/tes_runtime_guns.md#jams
float JamChance(void* actor, void* weapon, bool afterReload) {
    const Kind* kind = Enabled() ? KindOf(weapon) : nullptr;
    if (!kind) return 0.0f;
    const int step = ConditionStep(ConditionInHand(actor, weapon));
    return afterReload ? kind->rules->reloadJam[step] : kind->rules->jam[step];
}

// The condition as a fraction from a script's percent.
float Fraction(float percent) { return std::clamp(percent / 100.0f, 0.0f, 1.0f); }

// Sets, or with `add` moves, the condition of the weapon in an actor's right hand, or of a weapon lying in the
// world. Game thread.
void SetFromScript(std::uint32_t refId, float percent, bool add) {
    void* ref = mw::gamecalls::RefByRuntimeId(refId);
    if (!ref || !Enabled()) return;
    if (At<std::uint8_t>(ref, kFormType) == kFormTypeActor) {
        const Carried held = HeldWeapon(ref, false);
        if (held.kind && held.list) SetCondition(ref, held, Fraction(percent + (add ? held.condition * 100.0f : 0.0f)));
        return;
    }
    if (!KindOf(At<void*>(ref, ids::kOffRefBase))) return;
    std::lock_guard<std::mutex> lock(g_lock);
    g_conditions[{refId, 0}] = Fraction(percent);
}

// Papyrus: SetWeaponHealthPerc, ModWeaponHealthPerc and AddItemHealthPercent, sent from the actor or the item's
// reference with the percent.
class ConditionSink : public ModEventSink {
public:
    int ReceiveEvent(const ModEvent* event, void*) override {
        if (!event || !event->eventName || !event->sender) return 0;
        const bool add = _stricmp(event->eventName, "LegacyRuntimeModCondition") == 0;
        if (!add && _stricmp(event->eventName, "LegacyRuntimeSetCondition") != 0) return 0;
        const std::uint32_t ref = mw::FormIdOf(event->sender);
        const float percent = event->numArg;
        if (At<std::uint8_t>(event->sender, kFormType) == kFormTypeActor) {
            PostToMainThread([=] { SetFromScript(ref, percent, add); });
        } else {
            SetFromScript(ref, percent, add);
        }
        return 0;
    }
};

ConditionSink g_sink;

}  // namespace

float TakeLauncherFactor() { return std::exchange(t_launcherFactor, 1.0f); }

float EntryCondition(void* entry) {
    const ListNode* lists = entry ? static_cast<Entry*>(entry)->lists : nullptr;
    float worst = 1.0f;
    for (const ListNode* node = lists; node; node = node->next) worst = std::min(worst, ListCondition(node->list));
    return worst;
}

int CountOf(void* ref, void* form) {
    return ref && form && g_engine.itemCount ? g_engine.itemCount(g_api.vm, 0, ref, form) : 0;
}

void ForEachStack(void* ref, const std::function<bool(void*)>& wanted, const std::function<void(const Stack&)>& fn) {
    void* changes = ChangesOf(ref);
    for (auto* node = changes ? At<ListNode*>(changes, 0) : nullptr; node; node = node->next) {
        const auto* entry = static_cast<const Entry*>(node->list);
        // The entry's own count is relative to the base record.
        int plain = entry && entry->form && wanted(entry->form) ? CountOf(ref, entry->form) : 0;
        if (plain <= 0) continue;
        for (const ListNode* item = entry->lists; item; item = item->next) {
            if (!item->list) continue;
            const int count = g_engine.listCount ? std::max(1, g_engine.listCount(item->list)) : 1;
            const bool worn = g_engine.hasType(item->list, ids::kExtraWorn) ||
                              g_engine.hasType(item->list, ids::kExtraWornLeft);
            fn({entry->form, item->list, count, worn});
            plain -= count;
        }
        if (plain > 0) fn({entry->form, nullptr, plain, false});
    }
}

std::vector<Carried> CarriedItems(void* ref) {
    std::vector<Carried> found;
    ForEachStack(ref, [](void* form) { return KindOf(form) != nullptr; }, [&found](const Stack& item) {
        found.push_back({item.form, item.list, KindOf(item.form), item.count, item.worn,
                         item.list ? ListCondition(item.list) : 1.0f});
    });
    return found;
}

std::string ItemName(const Carried& item) {
    ListNode node{item.list, nullptr};
    Entry entry{item.form, item.list ? &node : nullptr, 1, 0};
    return EntryName(&entry);
}

std::string EntryName(void* entry) {
    const char* name = At<void*>(entry, 0) && g_engine.entryName ? g_engine.entryName(entry) : nullptr;
    return name ? name : "";
}

int ItemValue(const Carried& item) {
    ListNode node{item.list, nullptr};
    Entry entry{item.form, item.list ? &node : nullptr, 1, 0};
    return item.form && g_engine.entryValue ? g_engine.entryValue(&entry) : 0;
}

// The id a carried item goes by in the engine and to its script; an item without one gets one. False when it cannot.
static bool Identify(void* ref, void* form, void* list, std::uint32_t* owner, std::uint16_t* id) {
    *id = 0;
    void* changes = ref ? ChangesOf(ref) : nullptr;
    if (!changes || !list || !g_engine.getIdentity) return false;
    g_engine.getIdentity(list, id, owner);
    if (*id || !g_engine.setIdentity) return *id != 0;
    g_engine.setIdentity(changes, list, nullptr, form);
    g_engine.getIdentity(list, id, owner);
    Log("condition: %s of %08X is now item #%u of %08X", ItemName({form, list}).c_str(), mw::FormIdOf(ref), *id, *owner);
    return *id != 0;
}

float ShownThreshold(void* actor, void* weapon) {
    return PerkThreshold(OwnThreshold(actor, nullptr), actor, PlayerRef(), weapon);
}

void SetCondition(void* ref, const Carried& item, float condition) {
    std::uint16_t id = 0;
    std::uint32_t owner = 0;
    if (!item.kind || !Identify(ref, item.form, item.list, &owner, &id)) return;
    {
        std::lock_guard<std::mutex> lock(g_lock);
        g_conditions[{owner, id}] = std::clamp(condition, 0.0f, 1.0f);
    }
    const bool actor = At<std::uint8_t>(ref, kFormType) == kFormTypeActor;
    if (item.kind->armor && actor) At<float>(ref, ActorField(ids::kOffActorArmorRating)) = ids::kArmorRatingUnknown;
}

float SpentCharge(void* ref, const Stack& item) {
    std::uint16_t id = 0;
    std::uint32_t owner = 0;
    if (item.list && g_engine.getIdentity) g_engine.getIdentity(item.list, &id, &owner);
    std::lock_guard<std::mutex> lock(g_lock);
    if (id) {
        const auto found = g_spent.find({owner, id});
        if (found != g_spent.end()) return found->second;
    }
    const auto plain = g_spentPlain.find({mw::FormIdOf(ref), mw::FormIdOf(item.form)});
    return plain != g_spentPlain.end() ? plain->second : 0.0f;
}

void SpendCharge(void* ref, const Stack& item, float points) {
    const float spent = SpentCharge(ref, item) + points;
    std::uint16_t id = 0;
    std::uint32_t owner = 0;
    const bool own = Identify(ref, item.form, item.list, &owner, &id);
    std::lock_guard<std::mutex> lock(g_lock);
    const std::pair plain{mw::FormIdOf(ref), mw::FormIdOf(item.form)};
    if (own) {
        g_spentPlain.erase(plain);
        g_spent[{owner, id}] = spent;
    } else {
        g_spentPlain[plain] = spent;
    }
}

template <typename Map>
static void Reduce(Map& spent, float points) {
    for (auto it = spent.begin(); it != spent.end();) {
        it->second -= points;
        it = it->second <= 0.0f ? spent.erase(it) : std::next(it);
    }
}

void Recharge(float points) {
    std::lock_guard<std::mutex> lock(g_lock);
    Reduce(g_spent, points);
    Reduce(g_spentPlain, points);
}

static Carried FirstWornArmor(void* ref) {
    const std::vector<Carried> worn = WornArmor(ref);
    const auto first = std::min_element(worn.begin(), worn.end(), [](const Carried& a, const Carried& b) {
        return PartOf(a.form) < PartOf(b.form);
    });
    return first != worn.end() ? *first : Carried{};
}

void Disintegrate(void* ref, bool armor, float points) {
    if (!ref || !Enabled()) return;
    const Carried item = armor ? FirstWornArmor(ref) : HeldWeapon(ref, false);
    if (!item.kind || !item.list || item.condition <= 0.0f) return;
    const float left = std::max(0.0f, item.condition - points / item.kind->weapon.health);
    SetCondition(ref, item, left);
    if (left <= 0.0f && ref != PlayerRef()) PutAway(ref, item, true);
}

void Remove(void* ref, void* form, void* list, int count, void* to) {
    std::uint32_t handle = 0;
    VCall<RemoveItemFn>(ref, ids::kRefRemoveItemSlot)(ref, &handle, form, count, to ? kReasonStore : 0, list, to,
                                                      nullptr, nullptr);
}

bool HeldIdentity(void* actor, bool left, std::uint32_t* owner, std::uint16_t* id) {
    const Entry* entry = HeldEntry(actor, left);
    return entry && Identify(actor, entry->form, WornList(entry, left), owner, id);
}

Carried HeldWeapon(void* ref, bool left) {
    const Entry* entry = HeldEntry(ref, left);
    Carried held;
    held.kind = entry ? KindOf(entry->form) : nullptr;
    if (held.kind && held.kind->armor) held.kind = nullptr;
    if (!held.kind) return held;
    held.form = entry->form;
    held.list = WornList(entry, left);
    held.worn = true;
    held.condition = ListCondition(held.list);
    return held;
}

// ----------------------------------------------------------------- life ----

namespace {

void Revert() {
    std::lock_guard<std::mutex> lock(g_lock);
    g_conditions.clear();
    g_spent.clear();
    g_spentPlain.clear();
}

void Load(const PartStart& start) {
    g_messaging = start.messaging;
    ReadSidecars();
    Log("condition: item menus %s", InstallItemMenus(start.skse) ? "listening" : "NOT listening");
}

void OnMessage(SKSEMessagingInterface::Message* msg) {
    if (msg->type == SKSEMessagingInterface::kMessage_NewGame) Revert();
    if (msg->type == SKSEMessagingInterface::kMessage_DataLoaded ||
        msg->type == SKSEMessagingInterface::kMessage_PostLoadGame) {
        AskForItemRows();
    }
    if (msg->type == SKSEMessagingInterface::kMessage_NewGame ||
        msg->type == SKSEMessagingInterface::kMessage_PostLoadGame) {
        PublishSellers();
    }
    if (msg->type != SKSEMessagingInterface::kMessage_DataLoaded) return;
    BindEngine();
    if (!InstallIdentity()) {
        Log("condition: an address is unresolved; weapons do not wear");
        return;
    }
    ResolveRules();
    InstallDamage();
    ListenForHits(OnHit);
    AddModEventSink(g_messaging, &g_sink, "weapon condition");
    repair::InstallMenu(g_messaging);
    PeerCalls().gunShot = OnShot;
    PeerCalls().heldCondition = ConditionInHand;
    PeerCalls().jamChance = JamChance;
    const bool hits = InstallHitHook();
    const bool tick = StartMainThreadTick(kTickMs, Tick);
    Log("condition: hits %s, tick %s", hits ? "heard" : "NOT heard", tick ? "started" : "NOT started");
}

// Whether a row's owner is a spawned actor or container that is gone. A placed owner, or an item lying in the
// world, may only be in a cell that is not loaded.
bool OwnerGone(const Identity& identity) {
    return identity.second && (identity.first >> 24) == 0xff && g_api.lookupForm && !g_api.lookupForm(identity.first);
}

void WriteRow(SKSESerializationInterface* intfc, std::uint32_t owner, std::uint32_t id, float value) {
    const std::uint32_t row[2] = {owner, id};
    intfc->WriteRecordData(row, sizeof(row));
    intfc->WriteRecordData(&value, sizeof(value));
}

void SaveStore(SKSESerializationInterface* intfc, std::uint32_t type, Store& store) {
    for (auto it = store.begin(); it != store.end();) it = OwnerGone(it->first) ? store.erase(it) : std::next(it);
    if (store.empty() || !intfc->OpenRecord(type, kSaveVersion)) return;
    for (const auto& kv : store) WriteRow(intfc, kv.first.first, kv.first.second, kv.second);
    Log("condition: saved %zu items as %.4s", store.size(), reinterpret_cast<const char*>(&type));
}

// Both stores as {owner, id, value} rows, and the spent charge kept by form as {owner, form, points}.
void Save(SKSESerializationInterface* intfc) {
    std::lock_guard<std::mutex> lock(g_lock);
    SaveStore(intfc, kSaveRecord, g_conditions);
    SaveStore(intfc, kChargeRecord, g_spent);
    if (g_spentPlain.empty() || !intfc->OpenRecord(kPlainRecord, kSaveVersion)) return;
    for (const auto& kv : g_spentPlain) WriteRow(intfc, kv.first.first, kv.first.second, kv.second);
}

bool LoadRecord(SKSESerializationInterface* intfc, std::uint32_t type, std::uint32_t version,
                const std::string& body) {
    if (type != kSaveRecord && type != kChargeRecord && type != kPlainRecord) return false;
    constexpr std::size_t kRow = 2 * sizeof(std::uint32_t) + sizeof(float);
    std::lock_guard<std::mutex> lock(g_lock);
    for (std::size_t at = 0; version == kSaveVersion && at + kRow <= body.size(); at += kRow) {
        std::uint32_t row[2];
        float condition = 1.0f;
        std::memcpy(row, body.data() + at, sizeof(row));
        std::memcpy(&condition, body.data() + at + sizeof(row), sizeof(condition));
        std::uint32_t owner = 0, form = 0;
        if (!intfc->ResolveFormId(row[0], &owner)) continue;
        if (type != kPlainRecord) {
            (type == kSaveRecord ? g_conditions : g_spent)[{owner, static_cast<std::uint16_t>(row[1])}] = condition;
        } else if (intfc->ResolveFormId(row[1], &form)) {
            g_spentPlain[{owner, form}] = condition;
        }
    }
    Log("condition: loaded %zu worn items, %zu with charge spent", g_conditions.size(),
        g_spent.size() + g_spentPlain.size());
    return true;
}

}  // namespace

}  // namespace tesruntime::condition

namespace tesruntime {

const Part& ConditionPart() {
    static const Part part = {"Condition", nullptr, condition::Load, condition::OnMessage, nullptr,
                              [](SKSESerializationInterface* intfc) {
                                  condition::Save(intfc);
                                  repair::Save(intfc);
                              },
                              [](SKSESerializationInterface* intfc, std::uint32_t type, std::uint32_t version,
                                 const std::string& body) {
                                  return condition::LoadRecord(intfc, type, version, body) ||
                                         repair::LoadRecord(intfc, type, version, body);
                              },
                              nullptr,
                              [] {
                                  condition::Revert();
                                  repair::Revert();
                              }};
    return part;
}

}  // namespace tesruntime
