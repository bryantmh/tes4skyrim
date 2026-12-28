// Loose things that appear together in a Fallout place sleep one by one, as New Vegas has them: a shot at one bottle
// of a row leaves the rest standing. Skyrim puts the whole batch to sleep as one group, and one touch wakes it all.
// See: docs/commentary/tes_runtime_guns.md#sleeping-items

#pragma once

namespace tesruntime {

// Splits each batch of bodies as it is added in a Fallout cell. False when an address is unresolved.
bool InstallSleepingItems();

}  // namespace tesruntime
