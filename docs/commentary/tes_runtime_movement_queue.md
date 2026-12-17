# Far-away actors' movement queue: the pool-overflow deadlock

**Code:** `tes_runtime/legacy/movement_queue.{h,cpp}`, ids in `tes_runtime/tes/ids.h` (low-process movement queue),
setting `[Stability] DeferredMovement` (`tes_runtime/legacy/settings.h`, `LegacyRuntime.ini`, the MCM page).
Off by default: it is tested only with Oblivion, so other games keep the engine's own behavior until each is tested
with it on.

## <a id="pool-overflow-deadlock"></a>The deadlock

Found 2026-12-16 with Better Cities (cities closed): `cow TES4Tamriel -17 1` at timescale 1000 froze the game in
30-60 s, every time, with no crash log. All addresses are 1.6.1170.

Skyrim updates every non-high actor in `UpdateNonHighActors` jobs ("Update low list helper 1-3", 41301 and the
per-frame job table). Each actor's update (37347, 37351) runs under ProcessLists' low-list lock 404442, held for
READ by 41296. An actor whose MovementControllerNPC has pending messages is handed to `QueueMovementUpdate`
(41298, `0x768db0`):

- it pops a node from a pool of 1024 (ring of 2048, filled by 6350 at startup; pop 41507 on `0x31a12e0`), writes
  the actor's handle into it and pushes it on the queue `0x319d2d0` (41497). The "Low messages" job (table slot
  `0x2011bd0`, job `0x6d2c30` -> 41297) drains that queue once the helpers are done, with no lock held: lookup by
  handle, then 41717 on the actor's controller (`actor+0x150`, 37792);
- with the pool EMPTY it runs 41717 inline, still inside the read lock.

41717 handles the controller's queued `MovementMessageWarpToLocation`s (the virtual path follower, 92509, moves a
far-away actor by warps). The warp is a `MoveTo` (37313) whose move core (19799) takes the new cell from the
position. When that cell is attached (state 6/7) and the actor has no 3D, 19411 calls the actor's vfunc `0x788`
(37621), which takes lock 404442 for WRITE (41291). The same thread holds it for read: the game waits on itself.

The dump of every freeze showed that stack, with return address `0x768e1a` (the inline branch of 41298) under it.

Why converted games and not vanilla: the low list holds every persistent actor with AI. Oblivion makes every NPC
persistent and runs them all on schedules (authored, `RecordFlags=1024` on every ACHR), so the list holds 3,518
actors with Oblivion.esm alone and 4,653 with Better Cities (measured, `ProcessLists+0x58`). At timescale 1000
the pool hit 0 free nodes with Oblivion.esm alone too (93 of 10,062 samples); Better Cities adds 1,135 actors
and castle guards whose route from the courtyard (an interior in Better Cities) crosses into the attached cells
at (-16,-1), so the inline update lands on an actor entering an attached cell. At timescale 20 the pool never
went below 730 free (Better Cities) / 993 (Oblivion). SSE Engine Fixes has no fix for this.

The converter cannot remove the cause: dropping persistence would stop Oblivion's world from running while the
player is away, which is the source game's behavior.

## <a id="the-fix"></a>The fix

`movement_queue.cpp` repoints both `call`s of 41298 at a copy of it whose empty-pool branch appends the handle
to its own list instead of running inline. The list is drained the way the engine drains its queue, after it:
the "Low messages" job-table slot (380536) and both calls of 41301 are wrapped to run the original, then drain
the list (lookup by handle, skip a reference gone meanwhile, 41717 on the controller, release). With a free node
the copy does exactly what 41298 does. With `[Stability] DeferredMovement=0` it calls 41298 itself.

41301 alone is not enough: measured live, 41297 (the job) runs about 60 times a second, and a first build that
drained only after 41301 never drained at all.

Pre-AE: 41301 and the job slot are hand-proven
([address_library_formats.md](../reference/address_library_formats.md#hand-proven)); the rest map by anchor. Only
functions are called and the pool, queue and slot are only handed to them, so no field offset is read.

## <a id="verified"></a>Verified (2026-12-16, AE 1.6.1170, Oblivion.esm + Better Cities, timescale 1000)

`temp/better_cities/freeze_timeline.py` and `pool_starve.py`; proof `temp/better_cities_movement_deadlock/proof/`:

| Run | Engine's queue | Fix on |
|---|---|---|
| natural, `cow TES4Tamriel -17 1` | froze at ~45 s (dump: deadlock, `0x768e1a`) | alive 95 s; up to 342 actors deferred in one pass |
| pool held empty through the bridge | game gone in 17 s (`DeferredMovement=0` in the ini) | alive 119 s; ~1,400 deferred a frame, guards still walking, one across the freeze seam |

Not exercised in game: SE 1.5.97 and VR, and the MCM toggle (the ini toggle was).
