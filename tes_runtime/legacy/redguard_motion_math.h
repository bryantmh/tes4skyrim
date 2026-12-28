// How Redguard's scripts move and turn an object, without the engine: each
// move or turn is a task that adds its share while it runs, so a climb, a
// flight along the object's own axis and a turn started together all count.
// See: docs/commentary/tes4_export_redguard.md#moves-and-turns

#pragma once

#include <vector>

namespace tesruntime::redguard {

// Degrees about Redguard's own x, y (down) and z (north), as its scenes hold them.
struct Angles {
    double at[3] = {0.0, 0.0, 0.0};
};

enum class TaskKind { kMove, kMoveOwnAxis, kTurn };

struct Task {
    TaskKind kind = TaskKind::kMove;
    int axis = 0;                          // kMoveOwnAxis, kTurn: Redguard's x, y, z
    double amount[3] = {0.0, 0.0, 0.0};    // kMove: Skyrim units; the others: [0], units or degrees
    double start = 0.0;                    // seconds
    double seconds = 0.0;
};

struct Motion {
    double at[3] = {0.0, 0.0, 0.0};        // Skyrim's world
    Angles angles;
    std::vector<Task> tasks;
};

// Where the object's own Redguard axis points in Skyrim's world: Redguard
// rolls, then pitches, then turns to the heading.
void OwnAxis(const Angles& angles, int axis, double out[3]);

// A place in Skyrim's world, and the rows of Redguard's rotation there.
struct Frame {
    double at[3] = {0.0, 0.0, 0.0};
    double rows[3][3] = {{1.0, 0.0, 0.0}, {0.0, 1.0, 0.0}, {0.0, 0.0, 1.0}};
};

Frame FrameOf(const double at[3], const Angles& angles);

// Where `own`, placed while its master stood at `rest`, is once the master is at `now`: gone and turned with it.
Frame Carried(const Frame& own, const Frame& rest, const Frame& now);

// Skyrim's reference angles, in degrees, for a rotation of Redguard's; of the
// two triples that give one orientation, the one nearer `near`, so a pitch
// through the vertical does not flip the other two.
void SkyrimAngles(const double rows[3][3], const double near[3], double out[3]);
void SkyrimAngles(const Angles& angles, const double near[3], double out[3]);

// The degrees RotateToAxis turns by, from one angle to another: the shorter way. A half turn goes up to the larger of
// the two angles and down to the smaller (RGFX.EXE 0x2b057, in 2048ths).
double WayTo(double from, double to);

// `motion` carried from time `from` to `to`; tasks over by then are dropped.
void Advance(Motion& motion, double from, double to);

// One glide to the end matches the way there: a single move. A turn is never
// one: Skyrim ends a turn when its place is reached, at once when only turning.
bool IsPlain(const Motion& motion);

}  // namespace tesruntime::redguard
