// Headless gate for redguard_motion_math.cpp, on Redguard's own scripts: the
// bridge rope's sway, the dolphin's leap, a full turn, moves that add up, and
// the angles the exporter places the same rotation with.
// See: docs/commentary/tes4_export_redguard.md#moves-and-turns

#include <cmath>
#include <cstdio>
#include <initializer_list>

#include "redguard_motion_math.h"

using namespace tesruntime::redguard;

namespace {

int g_failed = 0;

void Check(bool ok, const char* what) {
    std::printf("  %s  %s\n", ok ? "ok  " : "FAIL", what);
    if (!ok) ++g_failed;
}

bool Near(double a, double b, double by = 0.01) { return std::fabs(a - b) < by; }

Task Make(TaskKind kind, int axis, double amount, double seconds) {
    Task task;
    task.kind = kind;
    task.axis = axis;
    task.amount[0] = amount;
    task.seconds = seconds;
    return task;
}

// Where Skyrim draws the model-space point `p` for reference angles `sky`:
// RotZ, then RotY, then RotX, each turned the other way.
void Drawn(const double sky[3], const double p[3], double out[3]) {
    const double d = 3.14159265358979323846 / 180.0;
    const double a = -sky[0] * d, b = -sky[1] * d, c = -sky[2] * d;
    const double x = p[0] * std::cos(c) - p[1] * std::sin(c);
    const double y = p[0] * std::sin(c) + p[1] * std::cos(c);
    const double leaned = -x * std::sin(b) + p[2] * std::cos(b);
    out[0] = x * std::cos(b) + p[2] * std::sin(b);
    out[1] = y * std::cos(a) - leaned * std::sin(a);
    out[2] = y * std::sin(a) + leaned * std::cos(a);
}

// Redguard's x, z (north) and -y (up) are Skyrim's x, y and z.
bool SameAxes(const Angles& rg, const double sky[3]) {
    const double unit[3][3] = {{1, 0, 0}, {0, 1, 0}, {0, 0, 1}};
    const int axis[3] = {0, 2, 1};
    const double sign[3] = {1, 1, -1};
    for (int i = 0; i < 3; ++i) {
        double drawn[3], own[3];
        Drawn(sky, unit[i], drawn);
        OwnAxis(rg, axis[i], own);
        for (int k = 0; k < 3; ++k) {
            if (!Near(drawn[k], own[k] * sign[i], 1e-6)) return false;
        }
    }
    return true;
}

void TestAngles() {
    const double zero[3] = {0, 0, 0};
    double sky[3];
    SkyrimAngles(Angles{{10, 0, 0}}, zero, sky);
    Check(Near(sky[0], 10) && Near(sky[1], 0) && Near(sky[2], 0), "a pitch is placed as Skyrim's X, the same way");
    SkyrimAngles(Angles{{0, 10, 0}}, zero, sky);
    Check(Near(sky[2], -10), "a heading is placed as Skyrim's Z, turned the other way");
    SkyrimAngles(Angles{{0, 0, 10}}, zero, sky);
    Check(Near(sky[1], 10), "a roll is placed as Skyrim's Y, the same way");
    bool same = true;
    for (double x : {0.0, 33.0, 90.0, 100.0, 180.0, 271.0}) {
        for (double y : {0.0, 45.0, 90.0, 200.0}) {
            for (double z : {0.0, 90.0, 123.0}) {
                SkyrimAngles(Angles{{x, y, z}}, zero, sky);
                same = same && SameAxes(Angles{{x, y, z}}, sky);
            }
        }
    }
    Check(same, "72 triples, upright ones among them, are drawn as Redguard turns them");
}

void TestSway() {
    double end[3];
    OwnAxis(Angles{{2.64, -33.75, 0}}, 0, end);
    Check(Near(end[2] * 600.0, 0.0), "a swaying rope's end stays at its post, whatever way the bridge runs");
}

void TestDolphin() {
    Motion m;
    m.angles.at[0] = -90.0;
    m.angles.at[1] = 225.0;
    m.tasks = {Make(TaskKind::kTurn, 0, 960 * 360.0 / 2048.0, 1.0), Make(TaskKind::kMoveOwnAxis, 2, 1224.0, 1.8)};
    double top = 0.0;
    for (int i = 0; i < 54; ++i) {
        Advance(m, i / 30.0, (i + 1) / 30.0);
        top = std::fmax(top, m.at[2]);
    }
    std::printf("        (leap %.0f high, ends at %.0f)\n", top, m.at[2]);
    Check(top > 200.0 && top < 260.0, "the dolphin leaps its turning radius, 231 units, out of the sea");
    Check(m.at[2] < 0.0 && m.tasks.empty(), "and dives back under");
}

void TestSums() {
    Motion m;
    m.tasks = {Make(TaskKind::kTurn, 0, 360.0, 2.0)};
    Advance(m, 0.0, 1.0);
    Check(Near(m.angles.at[0], 180.0), "a full turn is halfway round at half its time");
    m = Motion{};
    m.tasks = {Make(TaskKind::kMoveOwnAxis, 2, 100.0, 1.0), Make(TaskKind::kMove, 0, 0.0, 2.0)};
    m.tasks[1].amount[2] = 50.0;
    Advance(m, 0.0, 0.7);
    Advance(m, 0.7, 5.0);
    Check(Near(m.at[1], 100.0) && Near(m.at[2], 50.0) && m.tasks.empty(), "a climb and a flight together add up");
    m = Motion{};
    m.tasks = {Make(TaskKind::kMoveOwnAxis, 2, 100.0, 1.0)};
    const double target[3] = {30.0, 400.0, 5.0};
    Task onward;
    WayToPlace(m, 0.0, 3.0, target, onward.amount);
    onward.start = 1.0;
    onward.seconds = 2.0;
    m.tasks.push_back(onward);
    Advance(m, 0.0, 3.0);
    Check(Near(m.at[0], 30.0) && Near(m.at[1], 400.0) && Near(m.at[2], 5.0), "a move to a place, sent ahead, ends there");
}

void TestHalfTurns() {
    Check(Near(WayTo(90.001, 270.0), 179.999), "a half turn goes up to the larger angle");
    Check(Near(WayTo(89.999, 270.0), 180.001) && Near(WayTo(-270.001, 270.0), 180.001), "whichever side of it he starts");
    Check(Near(WayTo(269.999, 90.0), -179.999) && Near(WayTo(270.001, 90.0), -180.001), "and down to the smaller");
    Check(Near(WayTo(350.0, 10.0), 20.0) && Near(WayTo(10.0, 350.0), -20.0), "any other goes the shorter way");
}

void TestThroughUpright() {
    double near[3] = {0, 0, 0}, sky[3];
    SkyrimAngles(Angles{{0, 90, 0}}, near, near);
    double most = 0.0;
    for (int i = 1; i <= 180; ++i) {
        SkyrimAngles(Angles{{i * 2.0, 90, 0}}, near, sky);
        for (int k = 0; k < 3; ++k) {
            most = std::fmax(most, std::fabs(sky[k] - near[k]));
            near[k] = sky[k];
        }
    }
    Check(most < 2.1, "a pitch through the vertical never flips the other angles");
}

}  // namespace

int main() {
    std::printf("redguard motion\n");
    TestAngles();
    TestSway();
    TestDolphin();
    TestSums();
    TestHalfTurns();
    TestThroughUpright();
    std::printf("%d failed\n", g_failed);
    return g_failed ? 1 : 0;
}
