// Test runs only: wanderers' path requests keep to Skyrim's own limit, so that every other walk is served in time.
// See: docs/commentary/headless_testing.md#wanderers-in-the-path-queue

#pragma once

namespace tesruntime {

// Repoints the one call that queues a path. Logs whether it took.
void InstallPathQueueLimit();

// Keeps a path job from deleting itself while the thread pool still holds its lock. Logs whether it took.
// See: docs/commentary/headless_testing.md#a-path-job-deletes-itself
void InstallPathJobGuard();

}  // namespace tesruntime
