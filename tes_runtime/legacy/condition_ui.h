// A weapon's condition in the item menus: a number on every row SKSE builds,
// which the script movie shows as SkyUI's CND column, and after the name in a
// menu without SkyUI's list.
// See: docs/commentary/tes_runtime_condition.md#item-menus

#pragma once

#include "skse_abi.h"

namespace tesruntime::condition {

// At plugin load: SKSE takes its Scaleform callbacks only then.
bool InstallItemMenus(const SKSEInterface* skse);

// Has SKSE hand over the rows of Skyrim's own menus too. With a menu open, once data is loaded.
void AskForItemRows();

}  // namespace tesruntime::condition
