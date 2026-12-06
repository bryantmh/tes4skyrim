# Fallout quest-run worklog archive 1

Superseded detail moved out of [fallout_quest_runs.md](fallout_quest_runs.md).

## The Wasteland-load hang, before its cause was found (fo3 r60-r85, 2026-12-05)

- GAME HUNG once (fo3 r60, 1 of 2: the r61 replay passed) at `player.moveto MQ05ScientistExteriorWaitMarker`, the
  first Wasteland load after the water fix, while another session's mesh build loaded the CPU. Main thread waits
  on an event (SkyrimSE+0x19408c via 0x6523dd / 0x628ac7 / 0xcc3d34); two threads wait on one critical section
  entered at 0xa8833b (via 0xad6d60 .. 0xbb0517 .. 0x94dc5f and 0xaac7d8 .. 0xbb0916 .. 0x18f35c). Dump:
  temp/crash/hang_1205_123409.dmp (6.8 GB), stacks hang_1205_123409.txt. RECURRED in fo3 r83 at the same moveto
  (2 of the 4 runs that reached that load; temp/crash/hang_1205_152725.*), same stacks. Measured in the dump
  (`!locks`): a DEADLOCK on Havok's global reference lock (the critical section at +0x28 of a
  `hkReferencedObjectLock`). The main thread OWNS it and waits on an event (AE ids 19742 -> 37308 -> 37171 -> 38281
  .. 70209 -> 68106 -> 36093 -> 36815, wait at 0x19408c: a load path waiting on a job); a job-queue worker (13034 ->
  32893 -> 63585 -> 63952 -> 58285 -> 57010, entering the lock at 0xa8833b) waits for it. r84 hung there again (3
  of 5; temp/crash/hang_1205_153353.*). Objects on the two stacks (RTTI of each pointed-to vtable): the MAIN thread
  is building character controllers (QueuedCharacter, bhkCapsuleShape, hkpCharacterStateManager, bhkWorldM) for
  Garza (0501E764) and the leveled super mutant ACRE 0502A5B2 (LvlSupermutantAllWithCentaur) in the Wasteland cell;
  the WORKER is attaching Dad's 3D (Character 05019D09, NPC 05019CEF: weapon 0500080A, armor 05025B83, bhkRigidBody
  and bhkCollisionObject blocks). r85 hung the same way at `player.moveto MQ05TaftTunnelExitMarker` (the Citadel
  exterior; temp/crash/hang_1205_154106.*): 4 hangs in 8 runs that loaded a Wasteland cell with Dad, Li or the
  scientists. Disassembly (1.6.1170): the lock is Havok lock-all (0xa88720), taken with a recursive spin lock by
  0xebcfc0 (AE 78664), which 0xec2750 calls before a virtual call `[rax+0x190]` on the object being cloned, here
  the `bhkSPCollisionObject` of the skeleton's `CharacterBumper` node (vanilla skeleton structure). Inside that
  call the main thread reaches a load and waits for it (0xcc3cb0 AE 68106 -> 0x628a03 AE 36093 -> 0x652390 AE
  36815). The worker is `hkReferencedObject::addReference` (AE 57010: lock-all, then `++refcount`) while attaching
  another actor's 3D. NOT PROVEN: what the main thread waits for (reading: the skeleton model the worker is still
  loading for the other actor, i.e. two converted actors sharing a skeleton that Skyrim does not keep preloaded,
  as it does its own). Next step: name the waited-on load from the dump (0x628a03's arguments). Only
  temp/crash/hang_1205_153353.dmp is kept (the other three dumps showed the same lock and stacks; their .txt
  stack files remain).
