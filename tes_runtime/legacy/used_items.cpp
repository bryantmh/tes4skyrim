// Items cast when used. Morrowind lists every such item its bearer carries in
// the magic menu, puts it on when it is chosen, and pays for a cast from the
// item's own charge. Skyrim drops the enchantment, so the import gives each
// item a free spell of its name (`<plugin>.enchanted.json`): whoever carries
// the item knows the spell, and the engine's own cast check asks the charge.
// See: docs/commentary/morrowind_runtime.md#items-cast-when-used

#include "game_calls_internal.h"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <map>
#include <mutex>
#include <set>
#include <string>
#include <unordered_map>
#include <utility>

#include "addresses.h"
#include "condition.h"
#include "engine.h"
#include "ids.h"
#include "json.h"
#include "log.h"
#include "main_thread.h"
#include "object_tick.h"
#include "script_tables.h"
#include "spellmaking_forms.h"

namespace tesruntime::mw {
namespace gamecalls {

namespace {

// The player's items are looked at once in this many ticks, everyone else's once in the longer one, a second of play.
constexpr int kPlayerTicks = 8;
constexpr int kSweepTicks = 30;

// OpenMW getEffectiveEnchantmentCastCost: a point of Enchant over 10 takes 1% off the cost.
constexpr float kPlainSkill = 10.0f;
constexpr int kEnchanting = 23;

// Skyrim.esm's GameDaysPassed, and the hours a single look may see pass before they count as waited or slept.
constexpr std::uint32_t kGameDaysPassed = 0x39;
constexpr float kHoursADay = 24.0f;
constexpr float kSkippedHours = 0.25f;
constexpr float kSecondsAnHour = 3600.0f;

// CannotCastReason: the item's charge is too low, which the engine tells the player.
constexpr std::uint32_t kReasonItemCharge = 5;

using AddSpellFn = bool (*)(void* vm, std::uint32_t stack, void* actor, void* spell, bool verbose);
using SpellQueryFn = bool (*)(void* vm, std::uint32_t stack, void* actor, void* spell);
using HandSpellFn = void* (*)(void* vm, std::uint32_t stack, void* actor, std::int32_t hand);
using EquipFn = void (*)(void* vm, std::uint32_t stack, void* actor, void* form, bool prevent, bool silent);
using CheckCastFn = bool (*)(void* caster, void* item, bool dual, float* strength, std::uint32_t* reason, bool base);
using SpellCastFn = void (*)(void* caster, bool cast, std::uint32_t count, void* item);

struct Used {
    void* spell = nullptr;
    float cost = 0.0f, charge = 0.0f;
    std::string name;
};

// What one actor's copy of an item can still pay, read by the cast hooks on any thread.
struct Purse {
    float left = 0.0f, cost = 1.0f;
};

// The stack of an item that pays for a cast, and the charge it has left.
using Stacks = std::map<void*, std::pair<condition::Stack, float>>;

// Written once, then only read: each listed item, and the item of each spell.
std::unordered_map<void*, Used> g_used;
std::unordered_map<void*, void*> g_itemOf;

std::mutex g_lock;
std::map<std::pair<std::uint32_t, void*>, Purse> g_purses;  // by actor and spell

CheckCastFn g_checkCast = nullptr;
SpellCastFn g_spellCast = nullptr;

// The player's spells of this kind, whether they were compared with what a save brought, and the items in hand at
// the last look.
std::set<void*> g_known;
bool g_compared = false;
std::set<void*> g_chosen;

// Everyone else: who was looked through, and who carries such an item.
std::set<std::uint32_t> g_seen, g_bearers;
float g_lastDays = -1.0f;

bool Listed(void* form) { return g_used.count(form) > 0; }

float CostTo(void* actor, const Used& used) {
    void* values = static_cast<char*>(actor) + ActorField(ids::kOffActorValueOwner);
    const float skill = VCall<float (*)(void*, int)>(values, 1)(values, kEnchanting);
    return std::max(1.0f, std::floor(used.cost - used.cost / 100.0f * (skill - kPlainSkill)));
}

// The stack of each listed item that pays for a cast: the one worn, else the fullest.
Stacks PayingStacks(void* actor) {
    Stacks found;
    condition::ForEachStack(actor, Listed, [&](const condition::Stack& item) {
        const float left = std::max(0.0f, g_used[item.form].charge - condition::SpentCharge(actor, item));
        const auto kept = found.find(item.form);
        const bool better = kept == found.end() || (item.worn && !kept->second.first.worn) ||
                            (item.worn == kept->second.first.worn && left > kept->second.second);
        if (better) found[item.form] = {item, left};
    });
    return found;
}

// Main thread, after a cast.
void Pay(std::uint32_t actorId, void* form) {
    void* actor = RefByRuntimeId(actorId);
    if (!IsActorRef(actor)) return;
    const Stacks stacks = PayingStacks(actor);
    const auto found = stacks.find(form);
    if (found == stacks.end()) return;
    const Used& used = g_used[form];
    const float left = found->second.second, cost = std::min(CostTo(actor, used), left);
    condition::SpendCharge(actor, found->second.first, cost);
    Log("used items: %08X casts %s for %.0f, %.0f of %.0f left", actorId, used.name.c_str(), cost, left - cost,
        used.charge);
}

// ---------------------------------------------------------- the cast hooks ----

// The listed item behind what `caster` casts, `item` when it is named, or null.
void* ItemBehind(void* caster, void* item) {
    const auto found = g_itemOf.find(item ? item : At<void*>(caster, ids::kOffCasterSpell));
    return found != g_itemOf.end() ? found->second : nullptr;
}

std::uint32_t CasterId(void* caster) {
    void* actor = At<void*>(caster, ids::kOffCasterActor);
    return actor ? FormIdOf(actor) : 0;
}

bool CheckCastHook(void* caster, void* item, bool dual, float* strength, std::uint32_t* reason, bool base) {
    if (void* used = ItemBehind(caster, item)) {
        std::lock_guard<std::mutex> lock(g_lock);
        const auto purse = g_purses.find({CasterId(caster), g_used[used].spell});
        if (purse == g_purses.end() || purse->second.left < purse->second.cost) {
            if (reason) *reason = kReasonItemCharge;
            return false;
        }
    }
    return g_checkCast(caster, item, dual, strength, reason, base);
}

void SpellCastHook(void* caster, bool cast, std::uint32_t count, void* item) {
    if (void* used = cast ? ItemBehind(caster, item) : nullptr) {
        const std::uint32_t actor = CasterId(caster);
        {
            std::lock_guard<std::mutex> lock(g_lock);
            const auto purse = g_purses.find({actor, g_used[used].spell});
            if (purse != g_purses.end()) purse->second.left -= purse->second.cost;
        }
        PostToMainThread([actor, used] { Pay(actor, used); });
    }
    g_spellCast(caster, cast, count, item);
}

template <typename Fn>
Fn HookCaster(const char* what, std::size_t slot, std::uint64_t original, Fn hook) {
    return reinterpret_cast<Fn>(SwapVtableSlot(what, Resolve("ActorMagicCaster vtable", ids::kActorCasterVtable, nullptr),
                                               slot * sizeof(void*), Resolve(what, original, nullptr),
                                               reinterpret_cast<void*>(hook)));
}

// ------------------------------------------------------------- who knows it ----

void ReadUsed() {
    ForEachSidecar("enchanted.json", [](const std::string&, const Json& doc) {
        for (const auto& row : doc["items"].fields()) {
            void* item = FormFromRef(row.first);
            void* spell = FormFromRef(row.second["spell"].asString());
            if (!item || !spell) continue;
            g_used[item] = {spell, static_cast<float>(row.second["cost"].asNumber()),
                            static_cast<float>(row.second["charge"].asNumber()),
                            spellmaking::TextAt(spell, spellmaking::kSpellName)};
            g_itemOf[spell] = item;
        }
    });
    if (g_used.empty()) return;
    g_checkCast = HookCaster<CheckCastFn>("ActorMagicCaster::CheckCast", ids::kCasterCheckCastSlot,
                                          ids::kActorCasterCheckCast, CheckCastHook);
    g_spellCast = HookCaster<SpellCastFn>("ActorMagicCaster::SpellCast", ids::kCasterSpellCastSlot,
                                          ids::kActorCasterSpellCast, SpellCastHook);
    Log("used items: %zu, their charge %s and %s", g_used.size(), g_checkCast ? "asked" : "NOT asked",
        g_spellCast ? "spent" : "NOT spent");
}

void Learn(void* actor, void* spell) {
    static const auto add = Native<AddSpellFn>("Actor.AddSpell", ids::kActorAddSpell);
    static const auto has = Native<SpellQueryFn>("Actor.HasSpell", ids::kActorHasSpell);
    if (add && has && !has(PapyrusVm(), 0, actor, spell)) add(PapyrusVm(), 0, actor, spell, false);
}

void Forget(void* actor, void* spell) {
    static const auto remove = Native<SpellQueryFn>("Actor.RemoveSpell", ids::kActorRemoveSpell);
    if (remove) remove(PapyrusVm(), 0, actor, spell);
    std::lock_guard<std::mutex> lock(g_lock);
    g_purses.erase({FormIdOf(actor), spell});
}

void FillPurse(void* actor, const Used& used, float left) {
    const float cost = CostTo(actor, used);
    std::lock_guard<std::mutex> lock(g_lock);
    g_purses[{FormIdOf(actor), used.spell}] = {left, cost};
}

// Morrowind's magic menu shows an item's charge beside its name.
void ShowCharge(const Used& used, float left) {
    const std::string name = used.name + " (" + std::to_string(static_cast<int>(left)) + "/" +
                             std::to_string(static_cast<int>(used.charge)) + ")";
    if (spellmaking::TextAt(used.spell, spellmaking::kSpellName) != name) spellmaking::SetName(used.spell, name);
}

// OpenMW onEnchantedItemSelected: choosing an item that can be worn puts it on. A weapon stays where it is: Skyrim's
// hand holds the spell.
void WearChosen(void* player, const Stacks& stacks) {
    static const auto inHand = Native<HandSpellFn>("Actor.GetEquippedSpell", ids::kActorEquippedSpell);
    static const auto equip = Native<EquipFn>("Actor.EquipItem", ids::kActorEquipItem);
    std::set<void*> chosen;
    for (const std::int32_t hand : {0, 1}) {
        const auto found = g_itemOf.find(inHand ? inHand(PapyrusVm(), 0, player, hand) : nullptr);
        if (found != g_itemOf.end()) chosen.insert(found->second);
    }
    for (void* item : chosen) {
        const auto stack = stacks.find(item);
        const bool wearable = At<std::uint8_t>(item, ids::kOffFormType) == ids::kFormTypeArmor;
        if (stack == stacks.end() || !wearable || stack->second.first.worn || g_chosen.count(item)) continue;
        if (equip) equip(PapyrusVm(), 0, player, item, false, false);
    }
    g_chosen = chosen;
}

void LookAtPlayer(void* player) {
    const Stacks stacks = PayingStacks(player);
    if (!g_compared) {
        for (const auto& row : g_used) g_known.insert(row.second.spell);
        g_compared = true;
    }
    std::set<void*> known;
    for (const auto& row : stacks) {
        const Used& used = g_used[row.first];
        known.insert(used.spell);
        FillPurse(player, used, row.second.second);
        ShowCharge(used, row.second.second);
        Learn(player, used.spell);
    }
    for (void* spell : g_known) {
        if (!known.count(spell)) Forget(player, spell);
    }
    g_known = known;
    WearChosen(player, stacks);
}

void LookAtOthers() {
    ForEachHighActor([](void* actor) {
        const std::uint32_t id = FormIdOf(actor);
        if (actor == PlayerRef() || (!g_seen.insert(id).second && !g_bearers.count(id))) return;
        for (const auto& row : PayingStacks(actor)) {
            const Used& used = g_used[row.first];
            FillPurse(actor, used, row.second.second);
            Learn(actor, used.spell);
            g_bearers.insert(id);
        }
    });
}

// Seconds of recharging since the last look: those played, or any waited, slept or traveled.
float SecondsPassed(float played) {
    void* clock = RefByRuntimeId(kGameDaysPassed);
    const float days = clock ? At<float>(clock, ids::kOffGlobalValue) : 0.0f;
    const float hours = g_lastDays < 0.0f ? 0.0f : (days - g_lastDays) * kHoursADay;
    g_lastDays = days;
    return hours > kSkippedHours ? hours * kSecondsAnHour : played;
}

}  // namespace

void TickUsedItems(void* player) {
    static std::once_flag read;
    static int ticks = 0;
    static float played = 0.0f;
    std::call_once(read, ReadUsed);
    if (g_used.empty() || !player) return;
    played += TickDelta();
    if (++ticks % kPlayerTicks == 0) {
        condition::Recharge(SecondsPassed(played) * GmstNumber("fMagicItemRechargePerSecond", 0.05f));
        played = 0.0f;
        LookAtPlayer(player);
    }
    if (ticks % kSweepTicks == 0) LookAtOthers();
}

void ForgetUsedItems() {
    g_known.clear();
    g_chosen.clear();
    g_seen.clear();
    g_bearers.clear();
    g_compared = false;
    g_lastDays = -1.0f;
    std::lock_guard<std::mutex> lock(g_lock);
    g_purses.clear();
}

}  // namespace gamecalls
}  // namespace tesruntime::mw
