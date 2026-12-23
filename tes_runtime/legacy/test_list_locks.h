// Test runs only: breaks the engine's deadlock between its two process-list locks.
// See: docs/commentary/headless_testing.md#process-list-deadlock

#pragma once

namespace tesruntime {

// Repoints the one call the cell loader makes into the deadlock. Logs whether it took.
void InstallListLockGuard();

}  // namespace tesruntime
