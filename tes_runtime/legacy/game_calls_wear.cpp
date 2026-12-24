// Disintegrate Weapon, Disintegrate Armor and ExtraSpell: the TES3 effects that
// act on what an actor has on. Each lasts, so the tick reads it off the actor's
// active effects. The disintegrates take their magnitude in condition every
// second (condition.h); ExtraSpell strips an NPC and dresses it again after.
// See: docs/commentary/morrowind_runtime.md#disintegrate-and-extraspell

#include "game_calls_internal.h"

#include <cstdint>
#include <set>
#include <string>
#include <vector>

#include "condition.h"
#include "ids.h"
#include "log.h"
#include "object_tick.h"

namespace tesruntime::mw {
namespace gamecalls {

namespace {

// Actors near the player are looked over once in this many ticks, a second of play: a save can carry an effect the
// apply sink never saw.
constexpr int kSweepTicks = 30;

// What ExtraSpell took off an actor is kept under this and the actor's FormID, by the item's, so a save carries it.
constexpr const char* kStrippedOwner = "extraspell|";

// TESObjectARMO's weight class for clothing, and the slot trousers and greaves share.
constexpr std::uint32_t kClothing = 2;
constexpr std::uint32_t kLegsSlot = 1u << 19;

using EquipFn = void (*)(void* vm, std::uint32_t stack, void* actor, void* form, bool prevent, bool silent);
using IsEquippedFn = bool (*)(void* vm, std::uint32_t stack, void* actor, void* form);

std::set<std::uint32_t> g_watched;

bool IsPants(void* armor) {
    return At<std::uint32_t>(armor, ids::kOffArmorWeight) == kClothing &&
           At<std::uint32_t>(armor, ids::kOffArmorSlots) == kLegsSlot;
}

// OpenMW leaves weapons, torches, ammunition and pants on; everything else an actor wears is an ARMO here.
void Strip(void* actor, const std::string& owner) {
    static const auto worn = Native<IsEquippedFn>("Actor.IsEquipped", ids::kActorIsEquipped);
    static const auto unequip = Native<EquipFn>("Actor.UnequipItem", ids::kActorUnequipItem);
    if (!worn || !unequip) return;
    std::vector<void*> taken;
    ForEachCarried(actor, [&](void* form) {
        if (At<std::uint8_t>(form, ids::kOffFormType) != ids::kFormTypeArmor || IsPants(form)) return;
        if (worn(PapyrusVm(), 0, actor, form)) taken.push_back(form);
    });
    for (void* form : taken) {
        unequip(PapyrusVm(), 0, actor, form, true, true);
        State().SetVar(owner, std::to_string(FormIdOf(form)), 1.0f);
    }
    if (!taken.empty()) Log("wear: ExtraSpell takes %zu item(s) off %08X", taken.size(), FormIdOf(actor));
}

void Dress(void* actor, const std::string& owner) {
    static const auto equip = Native<EquipFn>("Actor.EquipItem", ids::kActorEquipItem);
    int back = 0;
    for (const std::string& name : State().VarNames(owner)) {
        void* form = State().Var(owner, name) != 0.0f ? RefByRuntimeId(std::stoul(name)) : nullptr;
        if (!form) continue;
        State().SetVar(owner, name, 0.0f);
        if (equip) equip(PapyrusVm(), 0, actor, form, false, true);
        ++back;
    }
    if (back) Log("wear: ExtraSpell ends on %08X, %d item(s) back on", FormIdOf(actor), back);
}

// Runs what is on `actor` for one tick; false once nothing is.
bool TickActor(void* actor, bool player) {
    const float weapon = ActiveMagnitude(actor, kDisintegrateWeaponEffect);
    const float armor = ActiveMagnitude(actor, kDisintegrateArmorEffect);
    if (weapon > 0.0f) condition::Disintegrate(actor, false, weapon * TickDelta());
    if (armor > 0.0f) condition::Disintegrate(actor, true, armor * TickDelta());
    if (player) return true;
    const std::string owner = kStrippedOwner + std::to_string(FormIdOf(actor));
    bool extra = false;  // it has no magnitude, so its presence counts
    ForEachActiveEffect(actor, [&extra](const RuntimeEffect& row, float) { extra = extra || row.index == kExtraSpellEffect; });
    if (extra) {
        Strip(actor, owner);
    } else {
        Dress(actor, owner);
    }
    return weapon > 0.0f || armor > 0.0f || extra;
}

}  // namespace

bool IsWearEffect(int index) {
    return index == kDisintegrateWeaponEffect || index == kDisintegrateArmorEffect || index == kExtraSpellEffect;
}

void WatchWear(std::uint32_t actorId) {
    if (actorId) g_watched.insert(actorId);
}

void TickWearEffects(void* player) {
    static int ticks = 0;
    if (!player) return;
    if (++ticks % kSweepTicks == 0) {
        ForEachHighActor([](void* actor) { WatchWear(FormIdOf(actor)); });
    }
    TickActor(player, true);
    for (auto it = g_watched.begin(); it != g_watched.end();) {
        void* actor = RefByRuntimeId(*it);
        const bool live = IsActorRef(actor) && actor != player && TickActor(actor, false);
        it = live ? std::next(it) : g_watched.erase(it);
    }
}

}  // namespace gamecalls
}  // namespace tesruntime::mw
