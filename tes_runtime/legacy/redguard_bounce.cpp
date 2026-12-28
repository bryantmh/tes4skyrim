// See redguard_bounce.h.

#include "redguard_bounce.h"

#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <iterator>
#include <mutex>
#include <vector>

#include "game_calls_internal.h"

namespace tesruntime {
namespace redguard {

namespace {

constexpr const char* kBounceEvent = "RGBounceNear";
constexpr float kDegrees = 3.14159265f / 180.0f;
// SYSTEM.INI [game] fall_bounce_height: a shorter fall lands as on anything else.
constexpr float kLeastFall = 100.0f;
// The player's body round its middle, and how far under a box's top a rounded cap still lets the feet be.
constexpr float kBody = 22.0f;
constexpr float kCap = 60.0f;

struct Bouncer {
    std::uint32_t ref = 0;
    float at[3] = {};
    float heading = 0.0f;
    float center[2] = {};
    float top = 0.0f;
    float half[2] = {};
    float on = 0.0f;
    float height = 0.0f;
    int round = 0;  // the round of naming it was last named in
};

std::mutex g_lock;
std::vector<Bouncer> g_bouncers;

bool Over(const Bouncer& b, const float feet[3]) {
    const float dx = feet[0] - b.at[0], dy = feet[1] - b.at[1];
    const float s = std::sin(b.heading), c = std::cos(b.heading);
    return std::fabs(dx * c - dy * s - b.center[0]) <= b.half[0] + kBody &&
           std::fabs(dx * s + dy * c - b.center[1]) <= b.half[1] + kBody;
}

}  // namespace

bool NameBouncer(const ModEvent* event, int round) {
    if (_stricmp(event->eventName, kBounceEvent) != 0) return false;
    float v[10] = {};
    char* end = const_cast<char*>(event->strArg ? event->strArg : "");
    for (float& value : v) {
        value = std::strtof(end, &end);
        if (*end == '|') ++end;
    }
    Bouncer b;
    b.ref = event->sender ? mw::FormIdOf(event->sender) : 0;
    std::copy_n(v, 3, b.at);
    b.heading = v[3] * kDegrees;
    std::copy_n(v + 4, 2, b.center);
    b.top = v[6];
    std::copy_n(v + 7, 2, b.half);
    b.on = v[9];
    b.height = event->numArg;
    b.round = round;
    ForgetBouncer(b.ref);
    std::lock_guard<std::mutex> hold(g_lock);
    g_bouncers.push_back(b);
    return true;
}

void ForgetBouncer(std::uint32_t ref) {
    std::lock_guard<std::mutex> hold(g_lock);
    std::erase_if(g_bouncers, [ref](const Bouncer& b) { return b.ref == ref; });
}

void KeepBouncers(int round) {
    std::lock_guard<std::mutex> hold(g_lock);
    std::erase_if(g_bouncers, [round](const Bouncer& b) { return b.round != round; });
}

bool BounceAt(const float feet[3], float next, float fallen, Bounce* out) {
    if (fallen < kLeastFall) return false;
    std::lock_guard<std::mutex> hold(g_lock);
    const auto hit = std::find_if(g_bouncers.begin(), g_bouncers.end(), [&](const Bouncer& b) {
        const float top = b.at[2] + b.top;
        return next <= top && feet[2] >= top - kCap && Over(b, feet);
    });
    if (hit == g_bouncers.end()) return false;
    *out = Bounce{hit->height, hit->on};
    return true;
}

}  // namespace redguard
}  // namespace tesruntime
