// The player's animation on a Redguard rope: the graph state the converter
// adds to the humanoid graphs (rope_graph_redguard.py), the rope's own model
// turned with the swing and drawn in the first-person hands, and the weapon put away while both hands hold on.
// The physics step tells it what the rope does (ShowRope); a main-thread tick
// plays it.
// See: docs/commentary/tes4_export_redguard.md#rope-animation

#pragma once

#include <cstdint>

namespace tesruntime::redguard {

// The hands' height over the feet, and how far the body hangs behind the rope, in third and
// first person (rope_clips_redguard.py GRIP_HEIGHT, THIRD.ahead and FIRST.ahead).
constexpr float kHandHeight = 120.0f;
constexpr float kBodyBehind = 17.0f;
constexpr float kBodyBehindFirst = 32.0f;

// A rope as the physics step leaves it: the angle from vertical (radians,
// positive toward `yaw`) and its speed, its length, the hands' distance below the top,
// the climb under way (1 up, -1 down, 0 still), the share of the way to the rope a catch has
// left, and the rope's top.
struct RopeShow {
    bool held = false;
    std::uint32_t ref = 0;
    float angle = 0.0f;
    float speed = 0.0f;
    float length = 0.0f;
    float hold = 0.0f;
    float yaw = 0.0f;
    int climb = 0;
    float settle = 0.0f;
    float top[3] = {};
};

// The player's first-person model while it is the one shown, or null.
void* FirstPersonShown(void* player);

// False when there is no main-thread tick to play it from.
bool InstallRopeAnim();
// Any thread: the rope held now, or just let go.
void ShowRope(const RopeShow& show);
// A load or a new game: nothing held, no rope left swinging.
void ForgetRope();

}  // namespace tesruntime::redguard
