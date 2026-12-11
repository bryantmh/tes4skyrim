// Iron sights for the player's gun. The zoom key ramps a blend (0 hip, 1
// iron) over kZoomSeconds, every frame: the graph's REAL `fGunZoom` (the
// aim poses crossfade on it), the camera FOV towards the gun's Sight FOV,
// (one tick per key-thread poll, posted to the main thread; a task that
// re-posted itself looped inside the task queue and froze the game). While
// the key is held and no reload plays, each camera update puts the weapon's
// `##SightingNode` on the camera, as FNV does
// (docs/commentary/tes_runtime_guns.md#sight-alignment). The attack selector's INT
// `iGunZoom` follows the blend's target only while no fire clip plays,
// since a selector change restarts the clip and its shot trigger. A scoped
// gun's scope comes up once the blend is full (gun_scope.h).
// (docs/commentary/tes_runtime_guns.md#zoom)

#pragma once

namespace tesruntime {

// Resolves the camera. False when an address is unresolved.
bool InstallZoom();

// The zoom key's state, from the key thread's task on the main thread.
void ZoomSet(bool zoomed);

// The player's fire clip is running (true from the fire press to its end).
void ZoomNoteFiring(bool firing);

// The player's reload clip is running (true from its request to its end tag).
void ZoomNoteReloading(bool reloading);

// The zoom key is held: the player aims down the sights.
bool ZoomAimed();

// One frame of the blend; the key thread posts it while ZoomActive().
void ZoomTick();
bool ZoomActive();

}  // namespace tesruntime
