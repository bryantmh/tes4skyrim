// Headless gate for radiation_math.cpp: New Vegas's exposure falloff, the
// resistance multiplier, the rads a second of exposure adds, the stage a rad
// level is in, and the health-penalty percent beside Survival Mode's.
// See: docs/commentary/tes_runtime_radiation.md

#include <cmath>
#include <cstdio>

#include "radiation.h"

using namespace tesruntime::mw;

namespace {

int g_failed = 0;

void Check(bool ok, const char* what) {
    std::printf("  %s  %s\n", ok ? "ok  " : "FAIL", what);
    if (!ok) ++g_failed;
}

bool Near(float a, float b) { return std::fabs(a - b) < 0.001f; }

}  // namespace

int main() {
    std::printf("radiation\n");
    Check(Near(SourceExposure(10.0f, 1000.0f, 0.0f), 10.0f), "a source's centre gives its whole level");
    Check(Near(SourceExposure(10.0f, 1000.0f, 750.0f), 2.5f), "a quarter of the radius left gives a quarter");
    Check(SourceExposure(10.0f, 1000.0f, 1200.0f) == 0.0f, "outside the radius gives nothing");
    Check(Near(ResistanceMultiplier(40.0f, 85.0f), 0.6f), "40% resistance leaves 60%");
    Check(Near(ResistanceMultiplier(120.0f, 85.0f), 0.15f) && ResistanceMultiplier(-5.0f, 85.0f) == 1.0f,
          "resistance is held to 0 .. fPlayerMaxResistance");
    Check(Near(RadsGained(5.0f, 1.0f, 0.01f, 1.0f), 4.99f), "New Vegas: 5 rads/s at a source, less the decay");
    Check(RadsGained(0.0f, 1.0f, 0.01f, 1.0f) == 0.0f, "no decay while nothing reaches the player");
    const float thresholds[] = {200.0f, 400.0f, 600.0f, 800.0f, 1000.0f};
    Check(StageFor(199.0f, thresholds, 5) == -1 && StageFor(200.0f, thresholds, 5) == 0, "a stage starts at its threshold");
    Check(StageFor(650.0f, thresholds, 5) == 2 && StageFor(5000.0f, thresholds, 5) == 4, "the highest reached stage wins");
    Check(Near(CombinedPenaltyPercent(80.0f, 0.0f, 20.0f), 20.0f), "a 20 cut of 100 health is a 20% penalty");
    Check(Near(CombinedPenaltyPercent(80.0f, 25.0f, 20.0f), 40.0f),
          "Survival's 25% of the 80 it saw and the 20 cut together are 40% of 100");
    Check(Near(CombinedPenaltyPercent(60.0f, 54.0f, 40.0f), 72.4f),
          "in game: Survival's 54% of 60 and stage 1's 40 together are 72.4% of 100");
    Check(Near(CombinedPenaltyPercent(100.0f, 54.0f, 0.0f), 54.0f), "Survival alone stays Survival's");
    Check(Near(CombinedPenaltyPercent(100.0f, 0.0f, 0.0f), 0.0f), "no cut, no penalty");
    std::printf(g_failed ? "%d FAILED\n" : "all passed\n", g_failed);
    return g_failed ? 1 : 0;
}
