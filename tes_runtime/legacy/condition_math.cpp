#include "condition_math.h"

#include <algorithm>
#include <cmath>

namespace tesruntime::condition {

namespace {

constexpr float kTenths = 10.0f;
constexpr float kPercent = 100.0f;

// Fallout's bonus of 5% of the worse of the two weapons (GetRepairedCondition).
constexpr float kWorseShare = 0.05f;

// Oblivion's mastery steps: Apprentice halves the break chance (fRepairBreakApprenticeMult), a Master never breaks one.
constexpr float kApprentice = 25.0f;
constexpr float kApprenticeMult = 0.5f;
constexpr float kMaster = 100.0f;

// Oblivion's armor skill: a Novice's wears faster, a Journeyman's slower (fPerkHeavyArmorNoviceDamageMult and
// fPerkHeavyArmorJourneymanDamageMult, and the same two for light armor).
constexpr float kNoviceWear = 1.5f;
constexpr float kJourneyman = 50.0f;
constexpr float kJourneymanWear = 0.5f;

// Fallout's armor protects in full down to half its health (GetArmorConditionFactor).
constexpr float kFalloutFull = 0.5f;

// Where a blow lands, by ArmorPart: OpenMW's pickRandomArmor, and the iArmorDamage*Chance settings Oblivion and both
// Fallouts start with.
constexpr int kMorrowindChance[kArmorParts] = {10, 30, 10, 10, 5, 5, 10, 10, 10};
constexpr int kChance[kArmorParts] = {30, 25, 0, 0, 10, 0, 10, 15, 10};

// Morrowind's fatigue term: fFatigueBase 1.25 - fFatigueMult 0.5 * (1 - stamina).
constexpr float kFatigueBase = 1.25f;
constexpr float kFatigueMult = 0.5f;

float Clamp01(float value) { return std::clamp(value, 0.0f, 1.0f); }

}  // namespace

float HitWear(const Rules& rules, const Weapon& weapon, float damage) {
    const float wear = weapon.flat + weapon.hit * std::max(0.0f, damage);
    return rules.game == Game::kMorrowind ? std::floor(std::max(1.0f, wear)) : wear;
}

float ArmorWear(const Rules& rules, float stopped, float skill) {
    const float wear = rules.armorWear * std::max(0.0f, stopped);
    if (rules.game == Game::kMorrowind) return std::ceil(wear);
    if (rules.game == Game::kFallout) return wear;
    return wear * (skill < kApprentice ? kNoviceWear : skill >= kJourneyman ? kJourneymanWear : 1.0f);
}

// HitData::ReduceDamage.
float PastThreshold(const Rules& rules, const Ammo& ammo, int clip, float damage, float threshold, float* stopped) {
    threshold = std::max(0.0f, ammo.threshold(threshold));
    const float least = damage * rules.leastDamage;
    const float kept = clip > 0 ? damage * std::max(0.0f, 1.0f - threshold / static_cast<float>(clip))
                                : damage - threshold;
    const float past = ammo.damage(kept);
    *stopped = std::max(0.0f, std::min(threshold, past - least));
    return std::max(past, least);
}

float ArmorFactor(const Rules& rules, float condition) {
    const float c = Clamp01(condition);
    return rules.game == Game::kFallout ? std::min(1.0f, 1.0f - kFalloutFull + c) : c;
}

int ArmorChance(const Rules& rules, ArmorPart part) {
    return rules.game == Game::kMorrowind ? kMorrowindChance[part] : kChance[part];
}

float DamageFactor(const Rules& rules, const Weapon& weapon, float condition) {
    const float c = Clamp01(condition);
    return weapon.gun ? rules.gunBase + rules.gunMult * c : rules.damageBase + rules.damageMult * c;
}

float ValueFactor(const Rules& rules, float condition) {
    const float worn = rules.valueMult * std::pow(Clamp01(condition), rules.valueExp);
    return rules.valueBase + (1.0f - rules.valueBase) * worn;
}

int ConditionStep(float condition) {
    const int tenths = static_cast<int>(std::lround(Clamp01(condition) * kTenths));
    return tenths > 1 ? tenths - 1 : tenths;
}

float HammerPoints(const Rules& rules, const Repairer& who, float quality, int roll) {
    if (rules.game == Game::kMorrowind) {
        const float fatigue = kFatigueBase - kFatigueMult * (1.0f - Clamp01(who.stamina));
        const float chance = (0.1f * who.strength + 0.1f * who.luck + who.skill) * fatigue;
        if (static_cast<float>(roll) > chance) return 0.0f;
        return std::max(1.0f, std::floor(rules.repairAmount * quality * static_cast<float>(roll)));
    }
    const float points = who.skill * rules.hammerSkill + rules.hammerBase + who.strength * rules.hammerStrength;
    return std::max(1.0f, std::floor(points));
}

float HammerBreakChance(const Rules& rules, float skill) {
    if (skill >= kMaster) return 0.0f;
    const float chance = std::max(0.0f, rules.breakBase + rules.breakSkill * skill);
    return skill >= kApprentice ? chance * kApprenticeMult : chance;
}

float SpareResult(const Rules& rules, float condition, float spare, float skill) {
    const float a = Clamp01(condition) * kTenths;
    const float b = Clamp01(spare) * kTenths;
    const float gain = rules.spareMin + (rules.spareMax - rules.spareMin) * std::clamp(skill, 0.0f, kPercent) / kPercent;
    return Clamp01((std::max(a, b) + gain + kWorseShare * std::min(a, b)) / kTenths);
}

float SellerCap(const Rules& rules, float skill) {
    if (rules.game != Game::kFallout) return 1.0f;
    const float share = std::clamp(skill, 0.0f, kPercent) / kPercent;
    return Clamp01((rules.capBase + (rules.capMax - rules.capBase) * share) / kTenths);
}

int SellerPrice(const Rules& rules, float value, float health, float condition, float skill) {
    const float missing = SellerCap(rules, skill) - Clamp01(condition);
    if (missing <= 0.0f || health <= 0.0f) return 0;
    float price = 0.0f;
    if (rules.game == Game::kMorrowind) {
        const float worth = std::max(1.0f, std::floor(value));
        const float perCoin = std::max(1.0f, std::floor(health / worth));
        price = std::floor(rules.sellerMult * std::floor(missing * health / perCoin));
    } else {
        price = std::floor(rules.sellerMult * value * missing);
    }
    return std::max(1, static_cast<int>(price));
}

}  // namespace tesruntime::condition
