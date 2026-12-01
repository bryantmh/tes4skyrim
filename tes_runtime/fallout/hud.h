// The HUD ammo counter for guns, as New Vegas shows it: "loaded/reserve", the
// reserve being the carried rounds less the loaded ones. The engine updates
// its counter through HUDMenu's `ShowArrowCount(count, hide, name)` Scaleform
// call, which writes "name (count)"; that call is hooked, left as the engine
// made it, and while the player holds a gun the counter's text field is then
// overwritten through the movie's SetVariable, again from a UI task whenever
// the magazine changes (a shot, a reload, an equip).
// See: docs/commentary/tes_runtime_guns.md#hud

#pragma once

namespace tesruntime {

// Installs the Invoke hook. False when an address is unresolved.
bool InstallHud();

// The rounds left in the player's magazine as the DLL tracks it and the rounds
// carried (`gun` false: no gun in hand, the counter is left to the engine).
void HudSetMagazine(bool gun, int rounds, int carried);

}  // namespace tesruntime
