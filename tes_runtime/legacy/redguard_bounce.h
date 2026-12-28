// Redguard's bouncing objects (attr_bounce_power): a player who falls onto one is thrown up again and on along his
// heading. Papyrus (RGBounce) names those near him ("RGBounceNear", strArg "x|y|z|heading|" and the box round it
// "center x|center y|top|half width|half depth|" and how far on a throw goes, numArg how high).
// See: docs/commentary/tes4_export_redguard.md#bouncing-objects

#pragma once

#include <cstdint>

#include "mod_event.h"

namespace tesruntime {
namespace redguard {

// How a landing is thrown: up, and on along the heading meanwhile.
struct Bounce {
    float height = 0.0f;
    float on = 0.0f;
};

// Takes an event naming a bouncing object in a round of naming; false when it is another event.
bool NameBouncer(const ModEvent* event, int round);
void ForgetBouncer(std::uint32_t ref);
// Forgets every bouncing object not named in `round`.
void KeepBouncers(int round);
// Whether feet at `feet`, `fallen` under their fall's start, sink onto a bouncing object in a step ending at `next`.
bool BounceAt(const float feet[3], float next, float fallen, Bounce* out);

}  // namespace redguard
}  // namespace tesruntime
