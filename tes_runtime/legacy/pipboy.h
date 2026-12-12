// FO3/FNV armor the biped needs help with, from each `<plugin>.armor.json`:
//
// - Addon slots: an outfit's `BIPL` addons are Skyrim ARMAs on its MODL list,
//   but an addon whose slot the ARMO does not claim is filed under the bare
//   addon, like skin, and never draws as gear. Power armor leaves its left
//   gauntlet's slot (33) unclaimed so the Pip-Boy glove or any left gauntlet
//   equips beside it; the hooked slot test counts those listed slots as the
//   outfit's. (docs/commentary/tes4_export_falloutnv.md#biped-addons)
// - Pip-Boy sleeves: an outfit carries `PipBoyOn*` and `PipBoyOff*` shapes for
//   its left forearm; Fallout keeps one as it attaches the outfit, keyed on
//   the PipBoy slot being filled (FNV 0x004ad4a0). Right after the biped
//   attaches worn models, an actor wearing a listed Pip-Boy shows the On
//   shapes and hides the Off ones, and the reverse.
//   (docs/commentary/asset_convert_falloutnv.md#pipboy-sleeves)
// - Worn items over outfit parts: the engine lets whichever armature was
//   placed last take a slot another ARMO claims itself; the patched slot test
//   refuses an outfit's addon or coverage a slot a worn piece (Pip-Boy, glove)
//   claims, unless the outfit's armature has the higher priority.
//   (docs/commentary/asset_convert_falloutnv.md#worn-item-wins)

#pragma once

namespace tesruntime {

// Loads the sidecars and installs both hooks. False when no plugin lists
// either or no hook installed.
bool InstallPipBoySleeves();

// After DataLoaded: resolves every listed Pip-Boy and outfit to its form.
void ResolvePipBoyForms();

}  // namespace tesruntime
