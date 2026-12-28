// Test runs only: the third-person camera fades out no actor who stands in its way.
// See: docs/commentary/headless_testing.md#an-actor-in-the-cameras-way

#pragma once

namespace tesruntime {

// Takes the camera's fade-out of such an actor away. Once, when the runner starts.
void KeepActorsUnfaded();

}  // namespace tesruntime
