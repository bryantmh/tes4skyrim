// Weapon condition's rules, with no engine in them: what a hit wears, what a
// worn weapon deals and is worth, and what a repair restores and costs, each as
// the weapon's own game works it out. Conditions are fractions, 0 to 1.
// See: docs/commentary/tes_runtime_condition.md#source-rules

#pragma once

#include <cstdint>

namespace tesruntime::condition {

enum class Game { kMorrowind, kOblivion, kFallout };

// What can mend a weapon, a bit mask (weapon_condition.py).
constexpr int kHammer = 1;
constexpr int kSpare = 2;
constexpr int kMetal = 4;
constexpr int kElectronics = 8;

// A game's settings, at their source values until a sidecar or GMST says otherwise.
struct Rules {
    Game game = Game::kOblivion;
    float damageBase = 0.5f, damageMult = 0.5f;  // melee, and every TES weapon
    float gunBase = 0.66f, gunMult = 0.34f;
    float valueBase = 0.0f, valueMult = 1.0f, valueExp = 1.0f;  // valueMult is for a fraction, not tenths
    float hammerSkill = 1.0f, hammerBase = 0.0f, hammerStrength = 0.1f;
    float breakBase = 30.0f, breakSkill = -0.2f;
    float repairAmount = 3.0f;  // Morrowind's fRepairAmountMult
    float sellerMult = 0.9f;    // fRepairMult, fRepairCostMult, fItemRepairCostMult
    float spareMin = 0.5f, spareMax = 2.0f;
    float capBase = 4.0f, capMax = 10.0f;  // the tenths a Fallout seller's skill reaches
    float reloadJam[10] = {1, .75f, .5f, .25f, .1f, 0, 0, 0, 0, 0};
    float jam[10] = {};
    float rateOfFire[10] = {.82f, .84f, .86f, .88f, .9f, .92f, .94f, .96f, .98f, 1};
    float armorWear = 9.0f;  // fDamageToArmorPercentage: points a piece loses for each point of damage armor stopped
    float leastDamage = 0.2f;  // fMinDamMultiplier: the share of a hit New Vegas's damage threshold never takes
};

// The parts of the body armor covers, in the order OpenMW's Disintegrate Armor takes them.
enum ArmorPart {
    kShield, kCuirass, kLeftPauldron, kRightPauldron, kLeftGauntlet, kRightGauntlet, kHelmet, kGreaves, kBoots,
    kArmorParts
};

// One weapon as its plugin wrote it. Wear is in points of `health`: `use` a
// shot, `hit` times a blow's damage, `flat` a blow.
struct Weapon {
    float health = 0.0f;
    float use = 0.0f, hit = 0.0f, flat = 0.0f;
    int means = kHammer;
    bool gun = false;
};

// One change a round makes: New Vegas multiplies first, then adds or takes away.
struct Change {
    float multiply = 1.0f, add = 0.0f;
    float operator()(float value) const { return value * multiply + add; }
};

// A round's effects on its shot: the damage left after armor, the threshold it meets, its cone, the gun's wear, and
// the fatigue it deals; then the case it may leave behind when fired (runtime FormID), and the percent chance of it.
struct Ammo {
    Change damage, threshold, spread, wear, fatigue;
    std::uint32_t spent = 0;
    float spentChance = 0.0f;
};

// Who is repairing: skill 0-100, Strength, Luck, and stamina's share of full.
struct Repairer {
    float skill = 15.0f, strength = 50.0f, luck = 50.0f, stamina = 1.0f;
};

// Points a blow of `damage` costs the weapon that struck it.
float HitWear(const Rules& rules, const Weapon& weapon, float damage);

// Points a blow costs the piece of armor it lands on, when armor `stopped` that much of it. `skill` is the wearer's
// in that weight of armor.
float ArmorWear(const Rules& rules, float stopped, float skill);

// What a hit keeps against a New Vegas damage threshold, and in `stopped` the part of it that wears the armor. `clip`
// is an automatic melee weapon's magazine, which its blows share the threshold among; 0 for any other.
float PastThreshold(const Rules& rules, const Ammo& ammo, int clip, float damage, float threshold, float* stopped);

// The share of its rating a worn piece gives.
float ArmorFactor(const Rules& rules, float condition);

// The percent chance that a blow lands on what covers `part`.
int ArmorChance(const Rules& rules, ArmorPart part);

// What the weapon's damage is multiplied by.
float DamageFactor(const Rules& rules, const Weapon& weapon, float condition);

// What the weapon's value is multiplied by.
float ValueFactor(const Rules& rules, float condition);

// Fallout's ten condition steps, 0 (worst) to 9, that jams and rate of fire read.
int ConditionStep(float condition);

// Points one use of a hammer restores; 0 is a failed try. `quality` is a
// Morrowind hammer's and `roll` 0-99; Oblivion's, which never fails, reads neither.
float HammerPoints(const Rules& rules, const Repairer& who, float quality, int roll);

// The percent chance that use breaks an Oblivion hammer.
float HammerBreakChance(const Rules& rules, float skill);

// The condition after spending a weapon at `spare` (0 for loose parts) on one at `condition`.
float SpareResult(const Rules& rules, float condition, float spare, float skill);

// The condition a seller of `skill` repairs up to.
float SellerCap(const Rules& rules, float skill);

// A seller's price for that, 0 when there is nothing left to repair.
int SellerPrice(const Rules& rules, float value, float health, float condition, float skill);

}  // namespace tesruntime::condition
