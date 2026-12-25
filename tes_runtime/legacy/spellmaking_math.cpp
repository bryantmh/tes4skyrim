#include "spellmaking_math.h"

#include <algorithm>
#include <cmath>

namespace tesruntime::spellmaking {

namespace {

constexpr float kTargetMult = 1.5f;
constexpr float kGoldPerMagicka = 3.0f;
// Morrowind's fEnchantmentConstantDurationMult: a constant effect costs as much as this many seconds.
constexpr float kWornDuration = 100.0f;

// Oblivion's: base / 10 x magnitude^1.28 x duration x area x 0.15, each at least 1.
float OblivionCost(const Pricing& p, const Numbers& n) {
    const float magnitude = p.magnitude ? std::pow(std::max(1.0f, n.magnitude), 1.28f) : 1.0f;
    const float duration = p.duration ? std::max(1.0f, static_cast<float>(n.duration)) : 1.0f;
    const float area = p.area ? std::max(1.0f, static_cast<float>(n.area) * 0.15f) : 1.0f;
    return p.baseCost / 10.0f * magnitude * duration * area;
}

// OpenMW calcEffectCost for a player's spell, with Morrowind's fEffectCostMult 0.5.
float MorrowindCost(const Pricing& p, const Numbers& n) {
    const float magnitude = p.magnitude ? std::max(1.0f, n.magnitude) : 1.0f;
    const float duration = static_cast<float>(p.duration ? std::max(1, n.duration) : 1);
    const float area = static_cast<float>(p.area ? std::max(1, n.area) : 1);
    return 0.5f * (magnitude * 0.1f * p.baseCost * (1.0f + duration) + 0.05f * area * p.baseCost);
}

// Skyrim's auto-calculated cost: a missing duration counts as 10 seconds.
float SkyrimCost(const Pricing& p, const Numbers& n) {
    const float magnitude = p.magnitude ? std::max(1.0f, n.magnitude) : 1.0f;
    const float duration = p.duration && n.duration > 0 ? static_cast<float>(n.duration) : 10.0f;
    return p.baseCost * std::pow(magnitude * duration / 10.0f, 1.1f);
}

}  // namespace

Numbers Limits(Rules rules) {
    return rules == Rules::kMorrowind ? Numbers{100.0f, 1440, 50} : Numbers{100.0f, 120, 100};
}

float EffectCost(const Pricing& pricing, const Numbers& numbers, bool target) {
    if (pricing.rules == Rules::kSkyrim) return SkyrimCost(pricing, numbers);
    const float cost = pricing.rules == Rules::kOblivion ? OblivionCost(pricing, numbers)
                                                         : MorrowindCost(pricing, numbers);
    return target ? cost * kTargetMult : cost;
}

float MorrowindEnchantCost(const Pricing& p, const Numbers& n, bool worn) {
    const float magnitude = std::max(1.0f, n.magnitude);
    const float duration = worn ? kWornDuration : static_cast<float>(n.duration);
    const float area = static_cast<float>(std::max(1, n.area));
    return std::max(1.0f, (2.0f * magnitude * duration + area) * p.baseCost * 0.5f * 0.05f);
}

int SkillNeeded(float cost) {
    if (cost < 26.0f) return 0;
    if (cost < 63.0f) return 25;
    if (cost < 150.0f) return 50;
    return cost < 400.0f ? 75 : 100;
}

int GoldPrice(float cost) { return std::max(1, static_cast<int>(cost * kGoldPerMagicka)); }

}  // namespace tesruntime::spellmaking
