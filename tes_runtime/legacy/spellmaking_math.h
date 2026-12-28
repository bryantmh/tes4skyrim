// What a made spell costs, by the rules of the game each effect comes from.
// See: docs/commentary/tes_runtime_spellmaking.md#costs

#pragma once

namespace tesruntime::spellmaking {

enum class Rules { kSkyrim, kOblivion, kMorrowind };

// The numbers of one effect in a spell; an effect that does not take one ignores it.
struct Numbers {
    float magnitude = 1.0f;
    int duration = 0;
    int area = 0;
};

// Which numbers an effect takes, and its base cost in its own game.
struct Pricing {
    Rules rules = Rules::kSkyrim;
    float baseCost = 0.0f;
    bool magnitude = true, duration = true, area = true;
};

// The most each number goes to.
Numbers Limits(Rules rules);

// One effect's magicka before the caster's skill; `target` when it flies at its target.
float EffectCost(const Pricing& pricing, const Numbers& numbers, bool target);

// One Morrowind effect's cost in an enchantment, OpenMW's Enchanting::getEffectCosts; `worn` is a constant effect.
float MorrowindEnchantCost(const Pricing& pricing, const Numbers& numbers, bool worn);

// The school skill a spell of that cost needs, and its gold before bartering.
int SkillNeeded(float cost);
int GoldPrice(float cost);

}  // namespace tesruntime::spellmaking
