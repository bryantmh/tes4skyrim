#include "condition.h"

#include <algorithm>
#include <cstring>
#include <map>
#include <mutex>
#include <utility>

#include "addresses.h"
#include "condition_internal.h"
#include "condition_ui.h"
#include "engine.h"
#include "game_calls_internal.h"
#include "hit_hook.h"
#include "hook.h"
#include "ids.h"
#include "log.h"
#include "main_thread.h"
#include "mod_event.h"
#include "part.h"
#include "peers.h"
#include "ref_handle.h"
#include "repair.h"
#include "script_tables.h"

namespace tesruntime::condition {

namespace {

namespace ids = mw::ids;
using mw::PostToMainThread;
using mw::gamecalls::PlayerRef;

constexpr std::uint32_t kSaveRecord = 'COND';
constexpr std::uint32_t kSaveVersion = 1;

// The player's hands are looked at this often: a broken weapon leaves them.
constexpr int kTickMs = 250;

// RemoveItem's reason for an item put into another inventory.
constexpr std::uint32_t kReasonStore = 4;

// An item's identity: its owner's FormID and the id the owner gave it. An item lying in the world is its own
// owner, under id 0.
using Identity = std::pair<std::uint32_t, std::uint16_t>;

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
std::map<Identity, float> g_conditions;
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
        known = g_conditions.count({mw::FormIdOf(ref), 0}) > 0;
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


// Every TES game's own rule: a piece at half its health protects half as well.
float EntryArmorHook(void* entry, float perks, float skill) {
    const float rating = g_engine.entryArmor(entry, perks, skill);
    return entry && KindOf(static_cast<Entry*>(entry)->form) ? rating * EntryCondition(entry) : rating;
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

// Wears the weapon in `actor`'s hand by `points`. Only the player's can break:
// an NPC's stops at its last point, since nobody would mend it.
void Wear(std::uint32_t actorId, std::uint32_t weaponId, bool left, float points) {
    void* actor = mw::gamecalls::RefByRuntimeId(actorId);
    Carried held = HeldWeapon(actor, left);
    if (!held.kind || !held.list || mw::FormIdOf(held.form) != weaponId) return;
    const float health = held.kind->weapon.health;
    const float least = actor == PlayerRef() ? 0.0f : 1.0f;
    const float after = std::max(least, held.condition * health - points);
    SetCondition(actor, held, after / health);
    if (actor == PlayerRef()) {
        Log("condition: %s wears %.2f, %.1f of %.0f left", ItemName(held).c_str(), points, after, health);
    }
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

void OnHit(void*, void* hitData) {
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

int UniqueIdHook(void* sink, const void* event, void* source) {
    const auto* change = static_cast<const UniqueIdChange*>(event);
    if (change) {
        std::lock_guard<std::mutex> lock(g_lock);
        const auto found = g_conditions.find({change->oldOwner, change->oldId});
        if (found != g_conditions.end()) {
            const float condition = found->second;
            g_conditions.erase(found);
            if (change->newOwner) g_conditions[{change->newOwner, change->newId}] = condition;
            Log("condition: item %08X moves from %08X #%u to %08X #%u at %.3f", change->form, change->oldOwner,
                change->oldId, change->newOwner, change->newId, condition);
        }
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

void OnShot(void* actor, void* weapon, bool left) {
    const Kind* kind = KindOf(weapon);
    if (kind) PostWear(actor, weapon, left, kind->weapon.use);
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

std::vector<Carried> CarriedItems(void* ref) {
    std::vector<Carried> found;
    void* changes = ChangesOf(ref);
    for (auto* node = changes ? At<ListNode*>(changes, 0) : nullptr; node; node = node->next) {
        const auto* entry = static_cast<const Entry*>(node->list);
        const Kind* kind = entry ? KindOf(entry->form) : nullptr;
        int plain = kind ? CountOf(ref, entry->form) : 0;  // the entry's own count is relative to the base record
        if (plain <= 0) continue;
        for (const ListNode* item = entry->lists; item; item = item->next) {
            if (!item->list) continue;
            const int count = g_engine.listCount ? std::max(1, g_engine.listCount(item->list)) : 1;
            const bool worn = g_engine.hasType(item->list, ids::kExtraWorn) ||
                              g_engine.hasType(item->list, ids::kExtraWornLeft);
            found.push_back({entry->form, item->list, kind, count, worn, ListCondition(item->list)});
            plain -= count;
        }
        if (plain > 0) found.push_back({entry->form, nullptr, kind, plain, false, 1.0f});
    }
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

// OpenMW's turns for Disintegrate Armor as Skyrim slots: shield, cuirass, left and right pauldron, left and right
// gauntlet, helmet, greaves, boots.
constexpr std::uint32_t kArmorTurns[] = {1u << 9, 1u << 2,  1u << 27,          1u << 28, 1u << 3,
                                         1u << 29, 0x1003, 1u << 19 | 1u << 8, 1u << 7};

static std::size_t ArmorTurn(void* armor) {
    const std::uint32_t slots = At<std::uint32_t>(armor, ids::kOffArmorSlots);
    std::size_t turn = 0;
    while (turn < std::size(kArmorTurns) && !(slots & kArmorTurns[turn])) ++turn;
    return turn;
}

static Carried FirstWornArmor(void* ref) {
    Carried first;
    for (const Carried& item : CarriedItems(ref)) {
        if (!item.kind->armor || !item.worn || item.condition <= 0.0f) continue;
        if (!first.form || ArmorTurn(item.form) < ArmorTurn(first.form)) first = item;
    }
    return first;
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

// The conditions as {owner, id, condition} rows.
void Save(SKSESerializationInterface* intfc) {
    std::lock_guard<std::mutex> lock(g_lock);
    for (auto it = g_conditions.begin(); it != g_conditions.end();) {
        it = OwnerGone(it->first) ? g_conditions.erase(it) : std::next(it);
    }
    if (g_conditions.empty() || !intfc->OpenRecord(kSaveRecord, kSaveVersion)) return;
    for (const auto& kv : g_conditions) {
        const std::uint32_t row[2] = {kv.first.first, kv.first.second};
        intfc->WriteRecordData(row, sizeof(row));
        intfc->WriteRecordData(&kv.second, sizeof(kv.second));
    }
    Log("condition: saved %zu worn items", g_conditions.size());
}

bool LoadRecord(SKSESerializationInterface* intfc, std::uint32_t type, std::uint32_t version,
                const std::string& body) {
    if (type != kSaveRecord) return false;
    constexpr std::size_t kRow = 2 * sizeof(std::uint32_t) + sizeof(float);
    std::lock_guard<std::mutex> lock(g_lock);
    for (std::size_t at = 0; version == kSaveVersion && at + kRow <= body.size(); at += kRow) {
        std::uint32_t row[2];
        float condition = 1.0f;
        std::memcpy(row, body.data() + at, sizeof(row));
        std::memcpy(&condition, body.data() + at + sizeof(row), sizeof(condition));
        std::uint32_t owner = 0;
        if (intfc->ResolveFormId(row[0], &owner)) g_conditions[{owner, static_cast<std::uint16_t>(row[1])}] = condition;
    }
    Log("condition: loaded %zu worn items", g_conditions.size());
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
