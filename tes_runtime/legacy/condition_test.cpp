// Headless gate for condition_math.cpp: each source game's wear, damage, value,
// repair and price rules, with numbers worked out from their formulas by hand.
// See: docs/commentary/tes_runtime_condition.md#source-rules

#include "condition_math.h"

#include <cmath>
#include <cstdio>
#include <initializer_list>

using namespace tesruntime::condition;

namespace {

int g_failed = 0;

void Check(bool ok, const char* what) {
    std::printf("  %s  %s\n", ok ? "ok  " : "FAIL", what);
    if (!ok) ++g_failed;
}

bool Near(float a, float b) { return std::fabs(a - b) < 0.001f; }

Rules Morrowind() {
    Rules rules;
    rules.game = Game::kMorrowind;
    rules.damageBase = 0.0f;
    rules.damageMult = 1.0f;
    rules.sellerMult = 1.0f;
    return rules;
}

Rules Fallout() {
    Rules rules;
    rules.game = Game::kFallout;
    rules.valueExp = 1.5f;
    rules.sellerMult = 2.0f;
    return rules;
}

void TestWear() {
    const Weapon sword{700.0f, 0.0f, 0.1f};
    Check(Near(HitWear(Morrowind(), sword, 27.0f), 2.0f), "Morrowind: a tenth of the damage, in whole points");
    Check(Near(HitWear(Morrowind(), sword, 0.0f), 1.0f), "Morrowind: at least one point");
    const Weapon oblivion{140.0f, 0.0f, 0.06f};
    Check(Near(HitWear(Rules{}, oblivion, 10.0f), 0.6f), "Oblivion: 6% of the damage");
    const Weapon bat{100.0f, 0.0f, 0.0f, 0.2f};
    Check(Near(HitWear(Fallout(), bat, 500.0f), 0.2f), "New Vegas: 0.2 a blow whatever it dealt");
}

void TestArmor() {
    Rules morrowind = Morrowind();
    morrowind.armorWear = 1.0f;
    Rules fallout = Fallout();
    fallout.armorWear = 0.35f;
    Check(Near(ArmorWear(morrowind, 7.2f, 30.0f), 8.0f), "Morrowind: what the armor stopped, in whole points");
    Check(Near(ArmorWear(Rules{}, 2.0f, 30.0f), 18.0f), "Oblivion: 9 points for each stopped");
    Check(Near(ArmorWear(Rules{}, 2.0f, 5.0f), 27.0f), "Oblivion: half again for a Novice");
    Check(Near(ArmorWear(Rules{}, 2.0f, 50.0f), 9.0f), "Oblivion: half from Journeyman");
    Check(Near(ArmorWear(fallout, 10.0f, 5.0f), 3.5f), "Fallout: 0.35 of what was stopped, whatever the skill");
    Check(Near(ArmorFactor(Rules{}, 0.5f), 0.5f), "TES: half condition protects half");
    Check(Near(ArmorFactor(fallout, 0.5f), 1.0f), "Fallout: full protection down to half");
    Check(Near(ArmorFactor(fallout, 0.1f), 0.6f), "Fallout: 60% at a tenth");
    float stopped = 0.0f;
    Check(Near(PastThreshold(fallout, {}, 0, 40.0f, 12.0f, &stopped), 28.0f) && Near(stopped, 12.0f),
          "New Vegas: the threshold comes off the hit and wears the armor");
    Check(Near(PastThreshold(fallout, {}, 0, 10.0f, 12.0f, &stopped), 2.0f) && Near(stopped, 0.0f),
          "New Vegas: a hit keeps a fifth, and one the armor turned away does not wear it");
    Ammo hollow, piercing;
    hollow.damage.multiply = 1.75f;
    hollow.threshold.multiply = 3.0f;
    piercing.damage.multiply = 0.95f;
    piercing.threshold.add = -15.0f;
    Check(Near(PastThreshold(fallout, hollow, 0, 40.0f, 0.0f, &stopped), 70.0f), "hollow point on bare skin");
    Check(Near(PastThreshold(fallout, hollow, 0, 40.0f, 12.0f, &stopped), 8.0f), "hollow point on armor");
    Check(Near(PastThreshold(fallout, piercing, 0, 40.0f, 12.0f, &stopped), 38.0f), "armor piercing on armor");
    Check(Near(PastThreshold(fallout, {}, 60, 40.0f, 12.0f, &stopped), 32.0f), "a chainsaw's blow shares it");
    for (const Rules& rules : {morrowind, Rules{}}) {
        int total = 0;
        for (int part = 0; part < kArmorParts; ++part) total += ArmorChance(rules, static_cast<ArmorPart>(part));
        Check(total == 100, "every blow lands somewhere");
    }
}

void TestDamage() {
    const Weapon sword{100.0f};
    Weapon gun{100.0f};
    gun.gun = true;
    Check(Near(DamageFactor(Morrowind(), sword, 0.25f), 0.25f), "Morrowind: damage is the condition");
    Check(Near(DamageFactor(Rules{}, sword, 0.5f), 0.75f), "Oblivion: half condition deals 75%");
    Check(Near(DamageFactor(Fallout(), gun, 0.0f), 0.66f), "Fallout: a gun at 0 deals 66%");
    Check(Near(DamageFactor(Fallout(), gun, 1.0f), 1.0f), "Fallout: a whole gun deals all of it");
}

void TestValue() {
    Check(Near(ValueFactor(Rules{}, 0.4f), 0.4f), "TES: the value is the condition's share");
    Check(Near(ValueFactor(Fallout(), 0.25f), 0.125f), "Fallout: the share to the power 1.5");
}

void TestSteps() {
    Check(ConditionStep(1.0f) == 9 && ConditionStep(0.0f) == 0, "Fallout: ten steps, 0 to 9");
    Check(ConditionStep(0.1f) == 1 && ConditionStep(0.2f) == 1, "Fallout: 10% and 20% share a step");
}

void TestHammer() {
    const Repairer smith{40.0f, 50.0f, 50.0f, 1.0f};
    Check(Near(HammerPoints(Morrowind(), smith, 1.0f, 30), 90.0f), "Morrowind: 3 x quality x roll");
    Check(HammerPoints(Morrowind(), smith, 1.0f, 63) == 0.0f, "Morrowind: a roll over 62.5 fails");
    Check(Near(HammerPoints(Rules{}, smith, 0.0f, 99), 45.0f), "Oblivion: skill + a tenth of Strength, never fails");
    Check(Near(HammerBreakChance(Rules{}, 5.0f), 29.0f), "Oblivion: a Novice breaks 29%");
    Check(Near(HammerBreakChance(Rules{}, 50.0f), 10.0f), "Oblivion: half the chance from Apprentice");
    Check(HammerBreakChance(Rules{}, 100.0f) == 0.0f, "Oblivion: a Master never breaks one");
}

void TestSpare() {
    Check(Near(SpareResult(Fallout(), 0.5f, 0.3f, 100.0f), 0.715f), "Fallout: the better, +20%, +5% of the worse");
    Check(Near(SpareResult(Fallout(), 0.5f, 0.0f, 0.0f), 0.55f), "Fallout: loose parts at no skill add 5%");
    Check(Near(SpareResult(Fallout(), 0.95f, 0.9f, 100.0f), 1.0f), "Fallout: never past whole");
}

void TestSeller() {
    Check(SellerPrice(Morrowind(), 20.0f, 700.0f, 0.5f, 0.0f) == 10, "Morrowind: a coin per health/value points");
    Check(SellerPrice(Rules{}, 100.0f, 140.0f, 0.5f, 0.0f) == 45, "Oblivion: 0.9 of the lost value");
    Check(SellerPrice(Rules{}, 100.0f, 140.0f, 1.0f, 0.0f) == 0, "nothing to repair costs nothing");
    Check(Near(SellerCap(Fallout(), 50.0f), 0.7f), "Fallout: Repair 50 reaches 70%");
    Check(SellerPrice(Fallout(), 100.0f, 150.0f, 0.2f, 50.0f) == 100, "Fallout: twice the value restored");
    Check(SellerPrice(Fallout(), 100.0f, 150.0f, 0.8f, 50.0f) == 0, "Fallout: past the seller's skill, nothing");
}

}  // namespace

int main() {
    std::printf("weapon condition\n");
    TestWear();
    TestArmor();
    TestDamage();
    TestValue();
    TestSteps();
    TestHammer();
    TestSpare();
    TestSeller();
    std::printf(g_failed ? "%d FAILED\n" : "all passed\n", g_failed);
    return g_failed ? 1 : 0;
}
