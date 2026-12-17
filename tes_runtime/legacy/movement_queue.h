// Keeps a low-process actor's movement update out of the low list's read lock
// when the engine's 1024-node movement job pool runs dry. Skyrim then runs the
// update inline, inside ProcessLists' low-list read lock; an actor it moves
// into an attached cell takes the same lock for write and the game freezes.
// A converted world's scheduled NPCs (Oblivion: 3,518 low actors, Better
// Cities: 4,653) empty the pool. The overflow is queued here and drained right
// after the engine drains its own queue, on the main thread with no lock held.
// (docs/commentary/tes_runtime_movement_queue.md#pool-overflow-deadlock)

#pragma once

namespace tesruntime {

// Redirects the two calls to the queue and the two to UpdateNonHighActors.
// False, with nothing patched, when an address is unresolved.
bool InstallMovementQueue();

}  // namespace tesruntime
