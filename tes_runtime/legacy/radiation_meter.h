// Fallout's rad meter on the HUD: an overlay menu of its own (no pause, no
// input), Interface/fallout_rads.swf, that New Vegas's HUDMainMenu::
// UpdateRadMeter (FNV 0x00774090) drives -- the needle over 0 .. 1000 rads and
// "+N" for the rads just taken -- shown while a source reaches the player or
// rads were just taken, then faded out. The movie is composed when the runtime
// mod is packaged (tools/generators/gen_fallout_rads_swf.py).
// See: docs/commentary/tes_runtime_radiation.md#meter

#pragma once

namespace tesruntime::mw {

// One UI-time step: `rads` now, `change` since the last step, whether a placed
// source reaches the player, and the meter's label (sHUDRads).
void TickRadiationMeter(float rads, float change, bool exposed, const char* label);

}  // namespace tesruntime::mw
