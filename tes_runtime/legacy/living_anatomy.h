// Living Anatomy: the Health and Damage Threshold of the target, on a line under its name in the HUD, as New Vegas's
// HUDMainMenu::UpdateEnemyHealth writes them.
// See: docs/plans/more_perks.md#living-anatomy

#pragma once

namespace tesruntime::mw {

// Hooks the HUD's enemy health meter.
void InstallLivingAnatomy();

}  // namespace tesruntime::mw
