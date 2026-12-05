// Headless gate for karma.cpp: RewardKarma's clamp and minor/major notice,
// a script's change adopted from any game's global and written back to all,
// the notice text and sound, and the cap. Run by leveling_test.exe on the
// same fixture (testdata/scripts).
// See: docs/commentary/tes_runtime_karma.md

#include <cstdint>
#include <cstdio>
#include <map>
#include <string>
#include <vector>

#include "dialogue_state.h"
#include "karma.h"

using namespace tesruntime::mw;

namespace {

int g_failed = 0;

void Check(bool ok, const char* what) {
    std::printf("  %s  %s\n", ok ? "ok  " : "FAIL", what);
    if (!ok) ++g_failed;
}

std::map<std::string, float> g_globals;
std::vector<std::string> g_notices;
std::vector<std::uint32_t> g_sounds;

float* FakeSlot(const std::string& plugin, std::uint32_t formId) {
    return &g_globals[plugin + '|' + std::to_string(formId)];
}

void FakeNotify(const std::string& text) { g_notices.push_back(text); }

void FakeSound(const std::string&, std::uint32_t formId) { g_sounds.push_back(formId); }

float& Fo3() { return *FakeSlot("Test.esp", 0x803); }
float& Fnv() { return *FakeSlot("Other.esp", 0x900); }

void RuleCases() {
    const KarmaSettings s = LoadKarmaSettings();
    Check(s.min == -1000.0f && s.max == 1000.0f && s.threshold == 250.0f, "the settings come from the rows");
    KarmaChange c = ApplyKarmaChange(0.0f, 50.0f, s);
    Check(c.value == 50.0f && std::string(c.notice) == "sKarmaMinorGained" && c.up, "a small gain is minor");
    c = ApplyKarmaChange(0.0f, 250.0f, s);
    Check(std::string(c.notice) == "sKarmaMajorGained", "a gain of the threshold is major");
    c = ApplyKarmaChange(0.0f, -250.0f, s);
    Check(std::string(c.notice) == "sKarmaMinorLost", "a loss of exactly the threshold is minor");
    Check(c.kind == 2 && ApplyKarmaChange(0.0f, -600.0f, s).kind == 3 && ApplyKarmaChange(0.0f, 600.0f, s).kind == 1,
          "each notice has its icon: minor and major, gained and lost");
    c = ApplyKarmaChange(900.0f, 500.0f, s);
    Check(c.value == 1000.0f && std::string(c.notice) == "sKarmaMinorGained",
          "a gain stops at the cap, and the clamped change picks the notice");
    c = ApplyKarmaChange(1000.0f, 100.0f, s);
    Check(c.value == 1000.0f && c.up, "at the cap a gain moves nothing but still notices");
}

void SyncCases() {
    Fo3() = 0.0f;
    Fnv() = 0.0f;
    SyncKarma();
    Check(KarmaValue() == 0.0f && g_notices.empty(), "the first settle adopts the global, with no notice");
    Fo3() += 100.0f;
    SyncKarma();
    Check(KarmaValue() == 100.0f && Fnv() == 100.0f, "a script's change on one game reaches every game");
    Check(g_notices.size() == 1 && g_notices[0] == "You've gained Karma!", "it shows the game's own notice");
    Check(g_sounds.size() == 1 && g_sounds[0] == 0x805, "and plays the karma-up sound");
    Fnv() -= 600.0f;
    SyncKarma();
    Check(KarmaValue() == -500.0f && Fo3() == -500.0f, "a loss on the other game is adopted too");
    Check(g_notices.size() == 2 && g_notices[1] == "You've lost Karma!", "a big loss is the major notice");
    Check(g_sounds.size() == 1, "a sound no row names is not played");
    Fo3() -= 900.0f;
    SyncKarma();
    Check(KarmaValue() == -1000.0f && Fnv() == -1000.0f, "the clamp holds every global at the floor");
    SyncKarma();
    Check(g_notices.size() == 3, "an unmoved global notices nothing");
}

}  // namespace

int KarmaCases() {
    std::printf("karma\n");
    Hooks().globalSlot = FakeSlot;
    Hooks().notify = FakeNotify;
    Hooks().playSoundForm = FakeSound;
    Check(KarmaActive(), "a karma.global row makes karma active");
    RuleCases();
    SyncCases();
    Hooks().globalSlot = nullptr;
    Hooks().notify = nullptr;
    Hooks().playSoundForm = nullptr;
    return g_failed;
}
