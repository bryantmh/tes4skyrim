# Bugs I tried repeatedly to fix and failed (2026-11-29)

Source: [oblivion_quest_runs.md](oblivion_quest_runs.md) (row numbers below are its ledger rows).
Each entry: what the player sees, what is measured, every attempt that failed, and where it stands.

---

## 1. "Package current, procedure -1": an NPC freezes on a valid package (refused routes: a runtime retry in place, see the warning; Ocato OPEN)

ðŸ›‘ **The retry below is a test-speed workaround in the shipped runtime, judged subpar by the user (2026-11-30) and to be replaced by a conversion-side fix; it is left in place for now.** **In place 2026-11-29 for the refused-route shape** (MorrowindRuntime `RetryRefusedPaths`,
[tes5_import_package.md](../commentary/tes5_import_package.md#the-pathing-queue-cap)): in a paced game
the runtime hands the engine's own build message again to any actor near the player whose path arbiter sits
"failed" with its request held. Secret wall with the cap forced to 1: frozen 3 of 3 before, open 2 of 2
after; default cap 9 of 9. **Ocato, state at the end of 2026-11-30 (OPEN, about 16 failures in about 45 pair runs that night):** TRACED with cdb breakpoints (temp/ocato/trace.sh: 0x660410 = the engine's open-conversation call, filtered to his FormID, and its refusal exits). Passing run: the call arrives once with (1, 1, topic) and once with zeros. FAILING run: the call NEVER arrives and no refusal exit is hit -> his package's ForceGreet procedure never starts after the walk-up ends; the gates read on a kept game (temp/ocato/gates.py: no speaker held, player gate open, actor +E8 bit 12 clear, process timer <= 0) are all open and are downstream of the fault. Three theories tested live and WRONG (do not retry): a refused route (his arbiter reads complete), Must Complete (cleared live, no change), the walk-up distance (see tes5_import_package.md#forcegreet-walks-up-to-300: with 350 he stopped at 348, with the authored 150 he stops at 148.8 and is still silent). Holds: only when mq16_to_temple_district ran in the same session (finale alone 14 of 14); same rate on the pre-session runtime. NEXT: break on the ForceGreet procedure itself (BGSProcedureForceGreet vtable 0x1852880, slot 12 = 0x46b900 -> 0x45bca0 -> 0x45c350 / 0x45ac00) for his actor in a failing run, to see whether the procedure is created and which branch it leaves by (process level via 0x69c6d0: 2..3 "just finishes").

**Ocato in the finale is NOT this shape and stays OPEN.** Measured on kept games (11-29 night): frozen, his arbiter reads state 3 (path COMPLETE) with a plain request; he stands 348.2-348.5 from the player every time (four catches) on MQ16OcatoToTempleEND (authored: Find the player, Count 150, Must Complete, no location -> ForceGreet template, whose own forcegreet distance is `near player, 300`). Stepping the player toward him: nothing at 340 or 320, the greeting starts at 300. Clearing Must Complete on his running package did not make him walk. The Temple's mesh between them is clean and the predictor reaches (temp/ocato/temple_walk.png). So he arrives about 48 short of the distance his greeting needs and never closes it. It happens only when mq16_to_temple_district ran in the same session (final case alone: 14 of 14 pass; both cases: about half fail, the same on the pre-session runtime). Not yet known: what makes the arrival 348 and not 300, and why passing runs differ. A converter edit carrying the authored 150 into the forcegreet distance was started and reverted unbuilt (unproven: the greeting's threshold may be that same input). Baurus at the cellar door (mq05_astav) froze once more in a full run on the final build and did not reproduce from its checkpoint (6 of 6): also OPEN, shape not read.

**Cause found 2026-11-29; no shipped fix.** Skyrim's background pathfinder refuses a path
request once `iMaxQueuedPathingRequests:Pathfinding` (50) are queued, and a Must Complete package never
asks again. The queue only fills at test speed: on the Bruma battlefield it peaks at 20 at 1x and at
757 at `--fast` ([tes5_import_package.md](../commentary/tes5_import_package.md#the-pathing-queue-cap)). Measured on the secret wall: cap forced to 1 -> frozen
3 of 3 (stage 18, CGRenoteOpenSecretDoor current, procedure -1); cap 1000 -> the wall opened 6 of 6.
The saved repro `temp/si/wall_repro2/` was freed live by two single interventions (the arbiter's build
message sent by hand; the package's Must Complete bit cleared). A shipped ini (cap 1000, then inline
pathing) was tried and removed: the first led to a pathfinder deadlock, the second stranded Jauffre at
Cloud Ruler. What `--fast` should do about it is not decided. The attempts below are kept as the record of what it was not.

**Seen on:** Renault at the chargen secret wall (rows 557, 792-802, 826, 850, today's mq_evp), Baurus at
the Luther Broad's cellar door (58a, 60a-27th, 799, 861-862, today's mq_evp2), Baurus's sewer escort
(42a-44a, 54b, 60a-11th), the chargen party at marker G (826, 865, 871), Kaneh at the Cylarne border
(815), Ocato's finale walk-up (856, 864), Jayred at the Gatekeeper platform and the Gardens gate (847,
853, 857, 873), Herdir at the House of Dementia landing (859), Martin's walk to Cloud Ruler (41c, 56b,
60a-16th), the Countess (513), Orthe (854). Rate: roughly 1 new game in 3 hits one somewhere.

**Measured, every time:** the right package is current (GetIsCurrentPackage 1), its conditions pass,
GetCurrentAIProcedure reads -1, the NPC never moves. `evp` does nothing (the same package is already
current, so nothing restarts). Anything that re-places or resets the actor frees it at once: `moveto`
itself, `resetai`, disable + enable, or the player coming within fAIMinGreetingDistance (150), whose
Hello starts an engine package that ends in a fresh pick. **New today:** it survives an ordinary,
engine-queued save, so `temp/si/wall_repro2/mwtest_chargen_emperor_in_cell.ess` freezes Renault every
time it is loaded. That is the first deterministic repro.

**Attempts that failed (wrong theories, in order):**
- Escort-specific runtime restart (RestartStalledEscorts, hold faction, 5 s hold): masked the escort
  cases, never touched the others; removed (546).
- Escort -> Travel root (497-498): Travel waits for a player on its path too; reverted.
- Door triangle on the far side of the cellar door (463-464): a real fix of its own, not this stall.
- Follow distance (465): fixed one cause of one Baurus stall, not the class.
- Secret wall: an End fragment latching an interrupted package; a blocking actor; the exit hold topping
  up the wrong speaker; the case walk's player state; stale walk data (middle-high +0x88); AIProcess
  +0x40; actor +0x100 / +0x174..+0x17C; an NPC-to-NPC exchange with the Emperor; a timer expiring in the
  long held conversation; the stage re-check's double evaluation (802, 839). All measured false.
- Checkpoints written from SKSE job threads (871-872): real harness bug, fixed (saves are now
  engine-queued), but today's freeze reproduces from an engine-queued save, so it was not the cause.

**Why it is still open:** I treated each NPC as its own bug, case-worked several, and tested theories
on 1-in-4 odds without a repro. Next: use the repro save to diff the frozen actor's process / package
instance against a good pick and trace in the exe why the procedure is never started; fix that once
for every converted NPC; prove it on the repro, then the other saved freezes, then the main quest.

## 2. Engine job-list hang (spell-load shape bounded 2026-11-29; path-manager deadlock OPEN)

**2026-11-29, the QueuedMagicItem shape: bounded** (MorrowindRuntime game_calls_preload.cpp,
[morrowind_runtime.md](../commentary/morrowind_runtime.md#a-spell-load-cancelled-in-flight)). The release
of a spell's preload waits at most 1 s for a load in flight and then leaves it to finish. It fired once
in the first full run on the build (mq_fix1, 20:31:20) and the game ran on for 20 minutes. The
path-manager deadlock shape is not fixed.

**Seen:** 24i, 31b, 533/535, 822, 843, 863 (7 times, all after a cross-cell player move or a fight).
**Measured:** the main thread waits forever on the job list; one AI job spins on a `QueuedMagicItem`
(a spell's assets, e.g. Flare's fireball NIFs) that the idle IO thread never completes (843), or on a
tasklet lock nobody releases (535). Not in our DLLs. **Attempts:** none beyond diagnosis. **Reading,
not proven:** at test pace a freshly loaded creature casts before its spell assets finish loading.

**The tasklet-lock shape: cause found 2026-12-27, one thread waiting for itself** ([a path job that deletes itself](../commentary/headless_testing.md#a-path-job-deletes-itself)); test runs guard against it. The reading below was wrong.

**The tasklet-lock shape (row 535) is a deadlock in the background path manager:** the
per-frame collector destroys finished jobs while holding the results lock, and the workers need that
lock to finish ([tes5_import_package.md](../commentary/tes5_import_package.md#the-pathing-queue-cap)). Caught again on 2026-11-29 right after
`player.moveto MQ16MartinElderCouncilMarker`, on a run with the path queue cap raised to 1000. It is
the engine's own lock order; not fixed.

**The QueuedMagicItem shape, second look 2026-11-29 (still OPEN, cause not proven).** Read from the three surviving stack
listings (temp/crash/hang_1128_134254, hang_1128_202349, hang_1129_080600) and the 1.6.1170 exe:
- The spinning job is the engine's own task-pool pass (`0x654a70 -> 0x6575ea -> 0x69789d -> 0x6c75e9`)
  releasing a spell's preloaded assets: `0x14b860` drops the use count and, at zero, cancels the queued
  task through `0xdfda30`. That loop cancels a task in state 0, 1 or 5 and SPINS while it reads 2, 3
  or 4 (`0xe00090` in the loop only sends an event; it runs nothing).
- State 4 is written in one place, `0xdfd9e0`: `state = 4; task->Run(); state = 5`. So a task stuck at
  4 is one whose Run never came back, yet in all three listings no thread is inside it: the IO thread
  idles at `0xdfe68f`, every job worker idles at `0xcf61c5`.
- "The main thread waits on the job list" is this build's normal state (see
  [headless_testing.md](../commentary/headless_testing.md#checkpoint-saves-are-engine-queued)); the
  hang is the one job that never ends.
- Every hang with a surviving run log came while a bridge console command was in flight
  (ms48_plaza_battle's `kill` block twice, `player.moveto` once). Tried: the bridge's requests moved
  to SKSE's UI queue. They still ran on worker threads (60 of 60), ms48_plaza_battle passed 8 of 8
  either way, so this proved nothing and was reverted.
- Not yet read from a dump, and what the next capture must record before it is deleted: the stuck
  task's second state (+0x30, the `0xe026d0` run machine), its child counter (+0x28) and whether it
  is still in the IO queue.

## 3. Chargen line drop: "You ... I've seen you" never spoken (INCORRECT FIX in place 2026-11-29, to be replaced)

ðŸ›‘ **INCORRECT FIX, TO BE REPLACED (user, 2026-11-30).** It breaks two recorded rules: it SLOWS the test game (the frame step is forced to its minimum on every scripted line), and it puts harness-only code in shipped scripts (the two SendModEvent calls in TES4Polyfill.SayLine do nothing for a player). Left in place only so no more time is spent; the replacement must fix the line start on the conversion side, without touching speed and without harness signalling. Its cost was never measured properly (speed log 23.4x / 22.8x mean over two full runs against a 25x target, no same-night baseline). What was built ([headless_testing.md](../commentary/headless_testing.md#a-line-starts-in-real-time)):
the wait for a line to begin counted game time (eight frames at test speed) while a line starts in real
time. SayLine now brackets the wait with `TES4LineAsked` / `TES4LineSettled` and the runtime runs a paced
game at real speed between them. Before: dropped in 2 of 6 section runs that day; after: 9 of 9 spoke it.

**Seen:** rows 561, 797, 841, 875; ~1 new game in 5-25 depending on load.
**Measured:** TES4Polyfill.SayLine waits SAY_ACCEPT_WAIT 0.4 s of paced time for the line to begin;
the engine starts a voiced line 0.15-0.31 s of real time after Say, so under `--fast` an accepted line
can begin after SayLine gave up, convTimer reads 0 and the stage-17 greeting cuts it.
**Attempts that failed:** the slow-pass elapsed-time change (797, reverted: it broke this line);
"two games at once" (842: necessary condition disproved by full24, 875); a real-clock hook (794-797,
reverted: wrong reading of the clock). Fix not built (static-script change = broad).

## 4. SE03A chamber pick window (OPEN again)

**Seen:** chamber one (869) and chamber two (full27: Grommok's Mania package needs Keys == 1, Syndelius
sets 2 before the pick). **Measured:** Oblivion's `evp` picks at once; Skyrim's EvaluatePackage only
flags a later AI update. **Attempts:** the general `TES4Polyfill.EvaluateNow` rewrite of every `evp`
(today) -- REVERTED at the user's direction: it changed every evp in three games to fix one quest, with
no blast-radius count. Before that, row 768-770's player-trigger loop and watched-write wake: both
REVERTED as main-quest regressions. Needs a fix scoped to the scripts that change a just-evaluated
package's condition.

## 5. SE05 Herdir / Anya torture race (FIXED 12-22: a script lock never released; script_convert.md#a-call-reads-its-callee-twice)

**A second cause, 2026-12-28** (with both victims questioned in one session): the quest's own poll cleared `TargetRef` that
Herdir's result had just set. A poll now stands aside for its quest's results
([doc](../commentary/script_convert.md#a-quest-poll-stands-aside-for-its-results)).

**Seen:** full23 (874). SE05QuestScript clears Herdir's TargetRef from a stale HerdirTarget when its poll
lands between the dialogue fragment's write and Herdir's own poll. **Attempts:** the generic "wake the
reading script" fix (768) was reverted as a main-quest regression; nothing since.

## 6. Jayred stalls on the Gardens climb (FIXED 12-21: pin on SETheFringe -12 0 and TES4LeadWhenNear; oblivion_quest_runs.md, SI)

**Seen:** full13, full22, full14 (a 4-minute dance). **Attempts:** a navmesh pin on the climb (848),
harness StepBack / StepAside changes (848; one variant reverted). Replays from checkpoints pass 5/5, so
it is the same frozen-package shape as entry 1 or the player-on-path wait.

## 7. Player drifts thousands of units after `moveto` in Xedilian (explained 2026-12-22)

**Seen:** full15, full25 (858, 876). After `coc` / `moveto` the player falls and slides 2,600-8,800
away. What moves the player is not found. Cases switched to `approach` (which checks the landing) --
that hides it from the case; a player is not affected the same way, but the cause is unknown.

**Cause:** the `moveto` target was a live actor, so the player landed inside it and was pushed through the
floor. The harness now lands in front of an actor
([measurements](../commentary/headless_testing.md#never-land-inside-an-actor)).

---

## Fixed only after many failed attempts (for the record)

- **Chargen Baurus 86/87 force greets** (2j-4c): ~30 runs of pace / timing / evp theories, all wrong;
  fixed by the dialogue-open gate on force-greet packages.
- **Ocato's finale greeting** (59d-545): a lone-speaker cap, a spectator hook, a movie hold -- all
  runtime masks, all removed; real causes were PlayBink's position in the fragment, the stage-settle
  latch and Once Per Day on an armed force greet.
- **Waterworks ramp-top stall** (29c-40): two pins and four generator trials failed; fixed by the
  stairs-material tag on the first step.
- **SE03A Gnarl race** (767-870): trigger loop, watched-write wake (both regressions, reverted), speed
  theories; fixed by Oblivion.exe's SetScale clamp (the 8.5x Gnarl stalled the game) plus a ramp pin
  and the frame-counter settle.
