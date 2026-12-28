// The spell costs against values published or stored by each game.
// See: docs/commentary/tes_runtime_spellmaking.md#costs

#include <cmath>
#include <cstdio>

#include "spellmaking_math.h"

using namespace tesruntime::spellmaking;

static int g_failed = 0;

static void Near(const char* what, float got, float want) {
    const bool ok = std::fabs(got - want) < 0.06f;
    if (!ok) ++g_failed;
    std::printf("%s %s: %.3f (want %.3f)\n", ok ? "ok  " : "FAIL", what, got, want);
}

int main() {
    const Pricing oblivionFire{Rules::kOblivion, 7.5f}, morrowindFire{Rules::kMorrowind, 5.0f};
    // UESP, Oblivion:Spell Making: 3 fire for 12 s costs 36.7, 6 for 6 s costs 44.6.
    Near("Oblivion fire 3 for 12 s", EffectCost(oblivionFire, {3, 12, 0}, false), 36.7f);
    Near("Oblivion fire 6 for 6 s", EffectCost(oblivionFire, {6, 6, 0}, false), 44.6f);
    Near("Oblivion fire at a target", EffectCost(oblivionFire, {6, 6, 0}, true), 66.9f);
    // OpenMW calcEffectCost: 0.5 x (10 x 0.1 x 5 x (1 + 1) + 0.05 x 1 x 5).
    Near("Morrowind fire 10 for 1 s", EffectCost(morrowindFire, {10, 1, 0}, false), 5.125f);
    // OpenMW Enchanting::getEffectCosts: ((10 + 10) x 1 + 1) x 5 x 0.5 x 0.05, and 100 seconds when worn.
    Near("Morrowind strike of fire 10", MorrowindEnchantCost(morrowindFire, {10, 1, 0}, false), 2.625f);
    Near("Morrowind worn fortify 10", MorrowindEnchantCost({Rules::kMorrowind, 1.0f}, {10, 0, 0}, true), 50.025f);
    // Skyrim.esm: Firebolt, FireDamageFFAimed (base 1.2) at 25, is stored at 41.
    Near("Skyrim Firebolt", std::floor(EffectCost({Rules::kSkyrim, 1.2f, true, false, false}, {25, 0, 0}, true)),
         41.0f);
    Near("skill tiers", static_cast<float>(SkillNeeded(25.9f) + SkillNeeded(26) + SkillNeeded(63) +
                                           SkillNeeded(150) + SkillNeeded(400)), 250.0f);
    std::printf(g_failed ? "%d FAILED\n" : "all passed\n", g_failed);
    return g_failed;
}
