// The HUD ammo counter for guns, as New Vegas shows it: "loaded/reserve", the
// reserve being the carried rounds less the loaded ones. The engine updates
// its counter through HUDMenu's `ShowArrowCount(count, hide, name)` Scaleform
// call, which writes "name (count)"; that call is hooked, left as the engine
// made it, and while the player holds a gun the counter's text field is then
// overwritten through the movie's SetVariable, again from a UI task whenever
// the magazine changes (a shot, a reload, an equip). A pair's left gun has a
// counter of its own on the left of the screen, a mirrored copy of the engine's.
// See: docs/commentary/tes_runtime_guns.md#hud

#pragma once

#include <string>

namespace tesruntime {

// Installs the Invoke hook. False when an address is unresolved.
bool InstallHud();

// What the counters show: the gun in the right hand (empty: no gun in hand, the
// counter is left to the engine) and the left gun of a pair (empty: no pair).
void HudSetMagazines(const std::string& right, const std::string& left = "");

}  // namespace tesruntime
