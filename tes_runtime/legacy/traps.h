// Morrowind's trapped doors and containers, and the probes that disarm them.
// See: docs/commentary/morrowind_runtime.md#traps

#pragma once

#include "skse_abi.h"

namespace tesruntime::mw {

// Whether the trap on `ref` took this activation: the player set it off, so the
// object stays shut. A key the player carries disarms it instead, and a locked
// object or an NPC's activation leaves it alone; both answer false.
bool TrapTakesActivation(void* ref, void* activator);

// The probe's swing and crosshair listeners, and the Trapped line of the
// crosshair text. False, logged, when nothing is trapped or a part is missing.
bool InstallTraps(SKSEMessagingInterface* messaging);

}  // namespace tesruntime::mw
