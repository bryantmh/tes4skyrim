// Headless gate for custom_skills.cpp: which loaded plugins make a skill active, the
// start at 15, Skyrim's experience curve with the model skill's AVSK, the
// notice per point, the TES3 credit for Unarmored, and the cap at 100. Run by
// leveling_test.exe on the same fixture (testdata/scripts).
// See: docs/commentary/tes_runtime_custom_skills.md

#include <cmath>
#include <cstdio>
#include <string>
#include <vector>

#include "actor_stats.h"
#include "custom_skills.h"
#include "dialogue_state.h"
#include "leveling.h"

using namespace tesruntime::mw;

namespace {

int g_failed = 0;

void Check(bool ok, const char* what) {
    std::printf("  %s  %s\n", ok ? "ok  " : "FAIL", what);
    if (!ok) ++g_failed;
}

std::vector<std::pair<std::string, int>> g_notices;

void FakeNotice(const std::string& name, int level) { g_notices.push_back({name, level}); }

// Skyrim's threshold at `level` for improve multiplier `mult` and offset `offset`.
float Threshold(float mult, float offset, float level) { return mult * std::pow(level, 1.95f) + offset; }

void ActiveCases() {
    Check(CustomSkillActive(CustomSkill::Unarmored) && CustomSkillActive(CustomSkill::Guns) &&
              CustomSkillActive(CustomSkill::Science),
          "every skill a loaded plugin defines is active, Morrowind's and Fallout's together");
    Check(!CustomSkillActive(CustomSkill::Explosives), "a skill no plugin defines is not");
    Check(UseCustomSkill(CustomSkill::Explosives, 1000.0f) == 0, "an inactive skill gains nothing");
    Check(CustomSkillName(CustomSkill::Guns) == "Guns", "a Fallout skill takes its own name");
    Check(CustomSkillAttribute(CustomSkill::Unarmored) == 4, "Unarmored is governed as its SKIL row says");
}

void UnarmoredCases() {
    StartCustomSkill(CustomSkill::Unarmored);
    Check(CustomSkillLevel(CustomSkill::Unarmored) == 15.0f &&
              ActorSkill("player", 17) == 15.0f,
          "Unarmored starts at 15, in the stat store's skill 17");
    const int before = AttributeIncreases(4);
    const float need = Threshold(2.0f, 0.0f, 15.0f) / 4.0f;
    g_notices.clear();
    Check(UseCustomSkill(CustomSkill::Unarmored, need - 0.5f) == 0 && g_notices.empty(),
          "below Light Armor's threshold: no point");
    Check(UseCustomSkill(CustomSkill::Unarmored, 1.0f) == 1, "past it: one point");
    Check(g_notices.size() == 1 && g_notices[0].second == 16, "one notice, at 16");
    Check(ActorSkill("player", 17) == 16.0f, "the stat store reads 16");
    Check(AttributeIncreases(4) == before + 1, "the point is credited to its SKIL row's attribute");
}

void CurveCases() {
    StartCustomSkill(CustomSkill::Science);
    g_notices.clear();
    const float twoPoints = Threshold(0.25f, 300.0f, 15.0f) + Threshold(0.25f, 300.0f, 16.0f);
    // Science pays three times Lockpicking's AVSK (45 and 10) per hack.
    const float uses = (twoPoints - 2.0f * 30.0f) / 135.0f;
    Check(UseCustomSkill(CustomSkill::Science, uses - 0.5f) == 1, "Science: just short of two points' worth gives one");
    Check(UseCustomSkill(CustomSkill::Science, 1.0f) == 1 && g_notices.size() == 2,
          "the rest gives the second, and every point its notice");
    Check(CustomSkillLevel(CustomSkill::Science) == 17.0f, "Science reads 17");
    SetCustomSkillLevel(CustomSkill::Guns, 100.0f);
    g_notices.clear();
    Check(UseCustomSkill(CustomSkill::Guns, 1e6f) == 0 && g_notices.empty(), "a skill at 100 gains nothing");
    SetCustomSkillLevel(CustomSkill::Guns, 250.0f);
    Check(CustomSkillLevel(CustomSkill::Guns) == 100.0f, "a write past 100 holds 100");
    MakeCustomSkillLegendary(CustomSkill::Guns, 15.0f);
    Check(CustomSkillLevel(CustomSkill::Guns) == 15.0f && CustomSkillProgress(CustomSkill::Guns) == 0.0f &&
              CustomSkillLegendary(CustomSkill::Guns) == 1 && CustomSkillLegendary(CustomSkill::Science) == 0,
          "a legendary skill starts over with no progress and is counted, and no other is");
}

void BookAndBonusCases() {
    SetCustomSkillLevel(CustomSkill::Science, 20.0f);
    g_notices.clear();
    Check(TrainCustomSkill(CustomSkill::Science, 1) == 1 && g_notices.size() == 1 &&
              g_notices[0].second == 21,
          "a book gives one point and its notice");
    SetCustomSkillBonus(CustomSkill::Science, 10.0f);
    Check(CustomSkillLevel(CustomSkill::Science) == 21.0f && CustomSkillValue(CustomSkill::Science) == 31.0f,
          "a fortify adds to the value, not the level");
    SetCustomSkillBonus(CustomSkill::Science, -50.0f);
    Check(CustomSkillValue(CustomSkill::Science) == 0.0f, "a damage never takes the value below 0");
    SetCustomSkillLevel(CustomSkill::Guns, 95.0f);
    SetCustomSkillBonus(CustomSkill::Guns, 20.0f);
    Check(CustomSkillValue(CustomSkill::Guns) == 100.0f, "a fortify never lifts the value past 100");
    Check(TrainCustomSkill(CustomSkill::Guns, 10) == 5, "a book stops at 100");
    SetCustomSkillBonus(CustomSkill::Science, 0.0f);
    SetCustomSkillBonus(CustomSkill::Guns, 0.0f);
}

}  // namespace

int CustomSkillCases() {
    std::printf("custom skills\n");
    Hooks().customSkillIncreased = FakeNotice;
    ActiveCases();
    UnarmoredCases();
    CurveCases();
    BookAndBonusCases();
    ResetCustomSkillsForTest();
    Hooks().customSkillIncreased = nullptr;
    return g_failed;
}
