#include "gun_pair.h"

#include <cstddef>
#include <mutex>
#include <unordered_map>
#include <unordered_set>

#include "addresses.h"
#include "engine.h"
#include "fire.h"
#include "guns.h"
#include "hook.h"
#include "ids.h"
#include "log.h"

namespace tesruntime {

namespace {

constexpr std::size_t kWeaponEquipSlot = 0xe8;  // TESObjectWEAP's BGSEquipType::equipSlot, every build alike
constexpr std::uint32_t kEitherHand = 0x13f44;  // Skyrim.esm's EQUP EitherHand
constexpr std::uint32_t kBothHands = 0x13f45;   // Skyrim.esm's EQUP BothHands, a crossbow's own
constexpr std::size_t kRangedItemScan = 0x1c0;  // the ranged-item factory's length
constexpr int kPairClass = 8;                   // '2gr' in GUN_CLASSES; '2gl' and '2gb' follow

constexpr std::int32_t kLeftSource = 0;         // Actor.UnequipSpell's casting source
constexpr std::uint8_t kFormTypeSpell = 0x16;

using EquipSlotFn = void* (*)(void* form);
using UnequipSpellFn = void (*)(void* vm, std::uint32_t stack, void* actor, void* spell, std::int32_t source);

std::unordered_set<void*> g_pistols;
std::unordered_map<void*, int> g_firing;
std::mutex g_lock;
UnequipSpellFn g_unequipSpell = nullptr;
EquipSlotFn g_equipSlotOf = nullptr;
void* g_bothHands = nullptr;

bool IsPistol(void* form) { return form && g_pistols.count(form) > 0; }

// Empties the left hand of whatever it holds.
void ClearLeft(void* actor, void* form) {
    if (At<std::uint8_t>(form, kFormType) != kFormTypeSpell) return UnequipForm(actor, form);
    if (g_unequipSpell) g_unequipSpell(g_api.vm, 0, actor, form, kLeftSource);
}

// The combat AI draws no ranged weapon filed under one hand, so to it a pistol takes both.
// See: docs/commentary/tes_runtime_guns.md#pair-equip
void* CombatSlotHook(void* form) { return IsPistol(form) ? g_bothHands : g_equipSlotOf(form); }

bool KeepNpcPistols() {
    g_bothHands = FormFromFile(kBothHands, "Skyrim.esm");
    const std::uintptr_t factory = Resolve("combat ranged item", ids::kCombatRangedItem, nullptr);
    const std::uintptr_t slotOf = Resolve("equip slot of a form", ids::kEquipSlotOf, nullptr);
    const std::uintptr_t site = factory && slotOf ? FindCallTo(factory, kRangedItemScan, slotOf) : 0;
    g_equipSlotOf = reinterpret_cast<EquipSlotFn>(slotOf);
    return g_bothHands && site && PatchCall(site, reinterpret_cast<void*>(&CombatSlotHook), "combat pistol slot");
}

}  // namespace

void RegisterPairGun(void* weapon) { g_pistols.insert(weapon); }

bool HoldsPair(void* actor) { return actor && IsPistol(HeldForm(actor, true)) && IsPistol(HeldForm(actor, false)); }

int FiringHands(void* actor) {
    if (!HoldsPair(actor)) return kRightHand;
    std::lock_guard<std::mutex> lock(g_lock);
    const auto it = g_firing.find(actor);
    return it == g_firing.end() ? kRightHand : it->second;
}

void SetFiringHands(void* actor, int hands) {
    std::lock_guard<std::mutex> lock(g_lock);
    g_firing[actor] = hands;
}

int PairClass(int hands) { return kPairClass + hands - kRightHand; }

void KeepPair(void* player) {
    static void* was[2] = {nullptr, nullptr};
    static void* toRight = nullptr;  // taken out of the left hand; an equip in the same tick is lost with it
    void* right = HeldForm(player, false);
    void* left = HeldForm(player, true);
    if (HoldsPair(player)) ApplyGunHand(player, right);
    if (toRight && !left && !right) {
        EquipForm(player, toRight);
        toRight = nullptr;
    }
    if (right == was[0] && left == was[1]) return;
    const bool leftIsNew = left && left != was[1];
    was[0] = right;
    was[1] = left;
    if (IsPistol(right) && IsPistol(left)) {
        SetFiringHands(player, kRightHand);
        Log("pair: a pistol in each hand");
    } else if (IsPistol(right) && left) {
        leftIsNew ? UnequipForm(player, right) : ClearLeft(player, left);
    } else if (IsPistol(left)) {
        UnequipForm(player, left);
        if (right && leftIsNew) UnequipForm(player, right);
        toRight = !right || leftIsNew ? left : nullptr;
    }
}

bool InstallGunPair() {
    void* either = FormFromFile(kEitherHand, "Skyrim.esm");
    g_unequipSpell = reinterpret_cast<UnequipSpellFn>(Resolve("Actor.UnequipSpell", ids::kUnequipSpellNative, nullptr));
    if (!either || !g_unequipSpell || !KeepNpcPistols()) {
        Log("pair: an address or an equip slot is missing; one pistol at a time");
        return false;
    }
    for (void* pistol : g_pistols) At<void*>(pistol, kWeaponEquipSlot) = either;
    Log("pair: %zu pistols fit either hand", g_pistols.size());
    return true;
}

}  // namespace tesruntime
