// Weapon condition in the engine: which weapons wear and by whose rules, what
// condition each carried one is in, and the hooks that wear them and scale
// what they deal and are worth.
//
// A weapon's condition belongs to one item, so it is kept by the engine's own
// per-item identity, ExtraUniqueID (owner, id), given to a weapon the first
// time it wears; an item without one is whole. The engine renames the identity
// whenever the item changes hands and says so in an event, which moves the
// condition along. Skyrim's tempering is neither read nor written.
// See: docs/commentary/tes_runtime_condition.md#one-condition-per-item

#pragma once

#include <cstdint>
#include <functional>
#include <string>
#include <vector>

#include "condition_math.h"

namespace tesruntime::condition {

// A weapon or armor form that wears: its own numbers, its game's rules, and what else mends it.
struct Kind {
    Weapon weapon;
    const Rules* rules = nullptr;
    bool armor = false;                   // its condition scales its armor rating
    float threshold = 0.0f;               // New Vegas armor's damage threshold
    int clip = 0;                         // an automatic melee weapon's magazine, else 0
    bool crossbow = false;                // any other crossbow mends it too
    std::vector<std::uint32_t> spares;    // its Repair List's weapons, runtime FormIDs
};

// A carried item that repairs. `uses` 0: it breaks by chance, as Oblivion's hammer does.
struct Tool {
    int means = kHammer;
    float quality = 1.0f;
    int uses = 0;
};

// One weapon or piece of armor a reference carries. `list` is its ExtraDataList, null for the plain
// rest of a stack, which is whole.
struct Carried {
    void* form = nullptr;
    void* list = nullptr;
    const Kind* kind = nullptr;
    int count = 1;
    bool worn = false;
    float condition = 1.0f;
};

// One stack a reference carries: `list` as in Carried, and `worn` in a hand or on the body.
struct Stack {
    void* form = nullptr;
    void* list = nullptr;
    int count = 1;
    bool worn = false;
};

// Every stack `ref` carries of the forms `wanted` accepts. Game thread.
void ForEachStack(void* ref, const std::function<bool(void*)>& wanted, const std::function<void(const Stack&)>& fn);

// The points of its charge an item cast when used has spent (used_items.cpp), kept by the same identity as a
// condition whether or not anything wears. An item without a list of its own keeps it by owner and form.
float SpentCharge(void* ref, const Stack& item);
void SpendCharge(void* ref, const Stack& item, float points);

// `actor`'s damage threshold against the player's `weapon`, as New Vegas's Living Anatomy shows it.
float ShownThreshold(void* actor, void* weapon);

// Gives every such item in the game `points` of its charge back.
void Recharge(float points);

// [Condition] Enabled, and something that wears is loaded.
bool Enabled();

// How `form` wears, or null: neither weapon nor armor, or one that never does.
const Kind* KindOf(void* form);

// What a round does to its shot; nothing for one without effects.
const Ammo& AmmoOf(void* round);

// `form` as a repair tool, or null.
const Tool* ToolOf(void* form);

// Every tool form in the load order.
const std::vector<void*>& Tools();

// The condition of the item an InventoryEntryData shows: 1 for a whole one.
float EntryCondition(void* entry);

// What the launcher whose projectile this thread is setting up keeps of its damage, once: the weapon damage
// formula's hook (game_calls_skills.cpp), the next call of that setup, takes it.
float TakeLauncherFactor();

// The weapons and armor `ref` carries that wear, the plain rest of each stack last.
std::vector<Carried> CarriedItems(void* ref);

// The item's name as the menus show it, its tempering included.
std::string ItemName(const Carried& item);

std::string EntryName(void* entry);

// The item's gold value when whole.
int ItemValue(const Carried& item);

// Puts the item at `condition`; an item with no identity gets one. Game thread.
void SetCondition(void* ref, const Carried& item, float condition);

// Takes `points` of health off the weapon in `ref`'s right hand, or with `armor` off the first piece worn that has any
// left, in OpenMW's order: shield, cuirass, pauldrons, gauntlets, helmet, greaves, boots. What reaches 0 comes off.
// Game thread.
void Disintegrate(void* ref, bool armor, float points);

// Takes `count` of `form` (the one with `list`, null for any) out of `ref`'s inventory, into `to`'s when given.
// Game thread.
void Remove(void* ref, void* form, void* list, int count = 1, void* to = nullptr);

// How many of `form` `ref` carries.
int CountOf(void* ref, void* form);

// The engine's identity of the item in `actor`'s hand: its owner's FormID and its id there; false without one.
bool HeldIdentity(void* actor, bool left, std::uint32_t* owner, std::uint16_t* id);

// The weapon in `ref`'s hand, or a null form.
Carried HeldWeapon(void* ref, bool left);

}  // namespace tesruntime::condition
