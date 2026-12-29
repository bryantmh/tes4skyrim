#include "redguard_motion_math.h"

#include <algorithm>
#include <cmath>

namespace tesruntime::redguard {

namespace {

constexpr double kPi = 3.14159265358979323846;
constexpr double kDegree = kPi / 180.0;
// The longest step a move along a turning axis is summed over.
constexpr double kLongestStep = 1.0 / 60.0;
constexpr double kUpright = 0.999999;

// The rows of Redguard's rotation for row vectors: Rz(-z) Rx(-x) Ry(-y).
void Rows(const Angles& angles, double m[3][3]) {
    const double a = -angles.at[0] * kDegree, b = -angles.at[1] * kDegree, c = -angles.at[2] * kDegree;
    const double ca = std::cos(a), sa = std::sin(a), cb = std::cos(b), sb = std::sin(b);
    const double cc = std::cos(c), sc = std::sin(c);
    const double tilted[3][3] = {{cc, sc * ca, sc * sa}, {-sc, cc * ca, cc * sa}, {0.0, -sa, ca}};
    for (int i = 0; i < 3; ++i) {
        m[i][0] = tilted[i][0] * cb + tilted[i][2] * sb;
        m[i][1] = tilted[i][1];
        m[i][2] = -tilted[i][0] * sb + tilted[i][2] * cb;
    }
}

double Overlap(const Task& task, double from, double to) {
    const double end = task.start + task.seconds;
    return (std::max)(0.0, (std::min)(to, end) - (std::max)(from, task.start));
}

double Share(const Task& task, double from, double to) {
    return task.seconds > 0.0 ? Overlap(task, from, to) / task.seconds : 0.0;
}

void Turn(Motion& motion, double from, double to) {
    for (const Task& task : motion.tasks) {
        if (task.kind == TaskKind::kTurn) motion.angles.at[task.axis] += task.amount[0] * Share(task, from, to);
    }
}

void Move(Motion& motion, double from, double to) {
    for (const Task& task : motion.tasks) {
        const double share = Share(task, from, to);
        if (task.kind == TaskKind::kTurn || share <= 0.0) continue;
        double way[3] = {task.amount[0], task.amount[1], task.amount[2]};
        if (task.kind == TaskKind::kMoveOwnAxis) {
            OwnAxis(motion.angles, task.axis, way);
            for (double& part : way) part *= task.amount[0];
        }
        for (int i = 0; i < 3; ++i) motion.at[i] += way[i] * share;
    }
}

double Distance(const double a[3], const double b[3]) {
    double sum = 0.0;
    for (int i = 0; i < 3; ++i) sum += std::fabs(std::remainder(a[i] - b[i], 360.0));
    return sum;
}

bool Has(const Motion& motion, TaskKind kind) {
    return std::any_of(motion.tasks.begin(), motion.tasks.end(), [kind](const Task& t) { return t.kind == kind; });
}

}  // namespace

double WayTo(double from, double to) {
    const double way = std::remainder(to - from, 360.0);
    const auto units = [](double degrees) { return std::lround(degrees * 2048.0 / 360.0) & 2047; };
    const double sign = static_cast<double>(units(to) - units(from));
    if (std::fabs(sign) != 1024.0 || way * sign > 0.0) return way;
    return way + std::copysign(360.0, sign);
}

void OwnAxis(const Angles& angles, int axis, double out[3]) {
    double m[3][3];
    Rows(angles, m);
    out[0] = m[axis][0];
    out[1] = m[axis][2];
    out[2] = -m[axis][1];
}

Frame FrameOf(const double at[3], const Angles& angles) {
    Frame frame;
    std::copy(at, at + 3, frame.at);
    Rows(angles, frame.rows);
    return frame;
}

Frame Carried(const Frame& own, const Frame& rest, const Frame& now) {
    // The master's turn since `rest`, for row vectors.
    double turn[3][3] = {};
    for (int i = 0; i < 3; ++i) {
        for (int j = 0; j < 3; ++j) {
            for (int k = 0; k < 3; ++k) turn[i][j] += rest.rows[k][i] * now.rows[k][j];
        }
    }
    // Redguard's x, y (down), z (north) are Skyrim's x, -z, y.
    const double arm[3] = {own.at[0] - rest.at[0], rest.at[2] - own.at[2], own.at[1] - rest.at[1]};
    double turned[3] = {};
    Frame out;
    for (int j = 0; j < 3; ++j) {
        for (int k = 0; k < 3; ++k) turned[j] += arm[k] * turn[k][j];
        for (int i = 0; i < 3; ++i) {
            out.rows[i][j] = 0.0;
            for (int k = 0; k < 3; ++k) out.rows[i][j] += own.rows[i][k] * turn[k][j];
        }
    }
    out.at[0] = now.at[0] + turned[0];
    out.at[1] = now.at[1] + turned[2];
    out.at[2] = now.at[2] - turned[1];
    return out;
}

void SkyrimAngles(const Angles& angles, const double near[3], double out[3]) {
    double m[3][3];
    Rows(angles, m);
    SkyrimAngles(m, near, out);
}

void SkyrimAngles(const double m[3][3], const double near[3], double out[3]) {
    const double lean = std::clamp(-m[1][0], -1.0, 1.0);
    double a, b = std::asin(lean), c;
    if (std::fabs(lean) < kUpright) {
        a = std::atan2(m[1][2], m[1][1]);
        c = std::atan2(-m[2][0], m[0][0]);
    } else {
        // Upright: only a and c together count, so a stays where it was.
        a = -near[0] * kDegree;
        const double together = std::atan2(m[0][2], m[2][2]);
        c = lean > 0.0 ? together - a : together + a;
    }
    const double one[3] = {-a / kDegree, -b / kDegree, -c / kDegree};
    const double other[3] = {one[0] + 180.0, 180.0 - one[1], one[2] + 180.0};
    const double* best = Distance(other, near) < Distance(one, near) ? other : one;
    for (int i = 0; i < 3; ++i) out[i] = near[i] + std::remainder(best[i] - near[i], 360.0);
}

void Advance(Motion& motion, double from, double to) {
    if (to > from) {
        const bool curved = Has(motion, TaskKind::kMoveOwnAxis) && Has(motion, TaskKind::kTurn);
        const int steps = curved ? static_cast<int>(std::ceil((to - from) / kLongestStep)) : 1;
        for (int i = 0; i < steps; ++i) {
            const double at = from + (to - from) * i / steps, next = from + (to - from) * (i + 1) / steps;
            const double middle = (at + next) / 2.0;
            Turn(motion, at, middle);
            Move(motion, at, next);
            Turn(motion, middle, next);
        }
    }
    motion.tasks.erase(std::remove_if(motion.tasks.begin(), motion.tasks.end(),
                                      [to](const Task& t) { return t.start + t.seconds <= to; }),
                       motion.tasks.end());
}

void WayToPlace(const Motion& motion, double from, double end, const double target[3], double way[3]) {
    Motion ahead = motion;
    Advance(ahead, from, end);
    for (int i = 0; i < 3; ++i) way[i] = target[i] - ahead.at[i];
}

}  // namespace tesruntime::redguard
