# Redguard quest-run worklog (2026-12-15 ..), organized by quest

Companion to [oblivion_quest_runs.md](oblivion_quest_runs.md): the same `.tes4test` runner (Redguard.esm is a
converted TES4-format plugin) and every standing rule there and in [mwscript_full_runs.md](mwscript_full_runs.md).
Cases: `tes_runtime/tes/testdata/quests/redguard_main/`. Engine and conversion:
[tes4_export_redguard.md](../commentary/tes4_export_redguard.md); plan: [redguard_support.md](../plans/redguard_support.md).

## 🛑 Lessons specific to Redguard runs (read before touching a case)
- **Behave like Redguard, never like TamrielMerge.** Everything ported from TamrielMerge is suspect; its law
  quest, line-ups, flight and idles were made up and were removed 2026-12-16
  ([no acting](../commentary/tes4_export_redguard.md#no-acting)). A case asserts what Redguard's own scripts and
  UESP's walkthrough say happens.
- **Nothing moves the player's view, and only [a few people](../commentary/tes4_export_redguard.md#acts) play an animation** (user, 2026-12-16, 12-29). A case never waits on an
  animation or expects Cyrus to be turned or lined up.
- **A script names objects by RANM name** (`shrine2`, `rope_05`), not script name
  ([object names](../commentary/tes4_export_redguard.md#object-names)). A script acting on nothing: check its
  `Objects` property in `export/Redguard.esm/REFR.txt` first (a `0` entry is an unresolved name).
- **FormIDs: Redguard.esm loads at index 05** with TESGameSelect (an .esp) after it; the runner sorts masters first
  ([case load order](../commentary/headless_testing.md#case-load-order)). The export's FormIDs (`00xxxxxx`) are
  the ESM's (`01xxxxxx`); in game, `05xxxxxx`. A placed, non-persistent ref is only reachable from the console once
  its cell is loaded (`cow RGISLAND x y` first).
- **"Prisoner is in combat" in a failure's `state: player` line is the PLAYER** (Skyrim names an unnamed player
  Prisoner), not the catacomb prisoner.
- 🛑 **Anything not done the Skyrim way is a conversion bug: flag it, never write steps around it** (user,
  2026-12-18). The catacomb prisoner's talk came out as message boxes (no `PlayerLineUp` in his script, so no
  dialogue); runs went into `button` steps and his activation instead of the conversion.
- **A conversation that closes unsaid: check the player's controls first** (`GetPlayerControlsDisabled` in the
  console prints each). `lockoutPlayer` is a switch in Redguard, not a count (rg-13: N'Gasta's lock outlived his talk).
- **"Use which item?"**: a script comparing the selected item with several opens a menu on activation; the
  activation counts from the answer (fixed 2026-12-16; it used to lapse after 1 s).
- **Shoot a new room in third person before choosing its route** (rg-117..127): floor samples and ledge markers
  alone sent three engine builds after a ceiling slab; one picture showed the corridor.
- **Instance build order**: `build --mod Oblivion.esm --mod Redguard.esm` (TESGameSelect is added), always both: Oblivion.esm is its
  master, and without it the build says "built" but Redguard is not loaded (12-29).

- **A checkpoint keeps the script properties and variables of every cell entered before it.** After a script or property
  change, start before the cell was first entered; the soul gem's dragon could not die on an old save (his `AttrInit` was
  empty there), and the isle's boat lay at its pier. Players' saves do the same: a persistent reference that gains a property
  gets a new FormID ([new properties](../commentary/tes4_export_redguard.md#new-script-properties)).
- **No checkpoint on a moving floor** (the soul gem's rings, a boat): the save holds the place, not the ride.
- **`approach` stands Cyrus before an object's face.** A door whose lock is on its other side (`S_PlayerArc(256, 512)`: the
  lighthouse, Iszara's lodge) must be used from there; the wrong side passed until the arcs were fixed (12-24).
- **On a rope, let go of Forward as soon as he holds it** (`Forward!z>340`): held on, he climbs to the top, where there is
  no swing. **Stand 30 clear of the lip or wall over a jump**, or his head takes the height.
- 🛑 **No follower: place the player** (`setpos`, `approach`) at each trigger, lever or talk (user, 2026-12-25). By hand only
  the jumps, climbs, ropes, rides and swims whose passability is the question. After a placement check the height
  (`expect player.GetPos z`), and `wait 100` when a jump potion may still work.
- `cover`, `board` and `ride` ([steps](../commentary/headless_testing.md)): the ogre's columns, the turning rings.

- **A checkpoint made before 2026-12-28 23:06 crashes on load** unless the 17 scripts removed that night (sound scenery, torches,
  loose potions) stand empty in the instance's `Data/Scripts` ([why](../commentary/tes4_export_redguard.md#own-events)). One made since loads.
- **A shark kills through god mode**, and Skyrim then loads the newest save: a probe in the sea keeps the player above the water.

## Launch
- Build: `convert.py -f Redguard.esm` (export, import, scripts stages); install with
  `python -m tools.release.vortex_install Redguard.esm`.
- Instance: `test_instance build --mod Oblivion.esm --mod Redguard.esm`, then `questtest --cases
  tes_runtime/tes/testdata/quests/redguard_main --new-game 7 --sweep --fast --checkpoints --stop-on-fail` (button 7 =
  Redguard in TESGameSelect). One case: `--from X --to X` loads the checkpoint of the case before X.

## Run ledger
| Run | From | Passed | Stop |
|---|---|---|---|
| rg-1 (12-15) | `--cell RGTAVERN` | 2 | dialogue cases `0100_tobias`, `0200_nidal` pass 3/3 with the talker hold ([why](../commentary/tes4_export_redguard.md#talker-hold)) |
| rg-2 (12-15) | new game | 2 | `0000_opening` added: pirates, Brennan's scene, docks (shared-steps fix for `DEADPIRATES`) |
| rg-3 (12-15/16) | new game | 9 | `0050_siona`, `0300_ngasta`, `0400_delivery` added; all pass. Rope swing proven by hand in RGCATACOMB (temp drivers, no case) |
| rg-4 (12-16) | tobias_greeting | 0 | GAME EXITED at data load: another session's MCM compile error left LegacyRuntime.esp out -> rebuilt |
| rg-5 (12-16) | tobias_greeting | 0 | `'062B00D5' never loaded` -> HARNESS: load order read as listed, not masters first -> fixed (`tes4_cases.load_order`) |
| rg-6 (12-16) | tobias_greeting | 1 | PASS after the load-order fix (proof of the engine cleanup taken in the kept game) |
| rg-7 (12-16) | new game, engine cleanup | 8 | `delivery_gate`: conversation closed unsaid on arrival -> CASE: `wait 120` after `approach` |
| rg-8 (12-16) | ngasta_amulet..delivery_gate x3 | 6 | 3/3 with the wait |
| rg-9 (12-16) | delivery_gate --keep | 1 | palace `SCENE1` stuck at block 11 (`S_MoveMarker(2)`): Dram/Richton never walk -> NAVMESH, see below |
| rg-10 (12-17) | delivery_gate --keep, old build | 1 | proof "before" (`redguard_palace_walk`): Dram and Richton stand in their room a minute in |
| rg-11 (12-17) | delivery_gate --keep, WDNM pathgrids | 1 | scene runs on to the guard fight, but `PathToReference` returns within ~1 s: Dram/Richton never reach markers 1/2 |
| rg-12 (12-17) | delivery_gate, stand-still + shot programs | 1 | `palace_audience`: Richton/Dram walk in, lines 892-912 all heard; guards killed but RGFlagPALACEGUARDSDEAD 2: all three guard scripts ran `ModFlag(223,1)` (`sv`: `_pc = 7`), one add LOST (GlobalVariable.Mod read+write race) -> ENGINE: `RG.StepFlag` serializes it. Checkpoint chain stale (TMRgLaw, IdleFor stacks) -> full run from new game next |
| rg-13 (12-17) | new game, StepFlag | 8 | `delivery_gate`: conversation closed unsaid again (rg-7's symptom): controls still disabled (`GetPlayerControlsDisabled`: movement/fighting/menu off). N'Gasta locks out twice (B3 shows himself, B31 talk) and lets go once (B1030); our TamrielMerge-era Lockout COUNTED -> left 1 held. Redguard's is a switch (else no player leaves the isle) -> ENGINE fixed; the case's `wait 120` removed |
| rg-14 (12-17) | new game, lockout switch | 10 | ALL PASS incl. `palace_audience` (Cyrus wakes in RGCATACOMB); checkpoints fresh |
| rg-15/16 (12-17) | delivery_gate..palace_audience x3 | 6 | 3/3 (repeat_case `temp/redguard_cases/rc16`) |
| rg-17/18 (12-17) | catacomb_prisoner (draft) | 0 | prisoner DEAD at the checkpoint (talk opened his corpse): catacomb rats (EncSkeever, Aggressive) fight him as Cyrus wakes (resurrected: 50 -> 10 hp in 2 s, player 800 away); CreatureFaction tried, still fought -> FIX: one `RGActors` faction (self Ally) on every person and kind, kinds' shells drop Use Factions |
| rg-19..23 (12-17) | delivery_gate / catacomb_prisoner | 2 | RGActors as Ally: the prisoner helped the catacomb guard fight Cyrus (allies assist; people's Responsibility 50 = helps allies) -> Friend (export `Relation[0].Reaction=3`). In session the talk reaches his menu (Iszara / Who are you / Escape / [League] / Bye); from the checkpoint a Skyrim DialogueMenu with only `Persuasion` opened and held: Redguard actors were listed for Oblivion persuasion -> no persuasion tables for Redguard. Navmesh back to 10 s (RGNECRTOWR slowdown gone) |
| rg-24..26 (12-17) | catacomb_prisoner | 2 | Persuasion topic still offered (it is TES4DispositionFaction's) -> no disposition system for Redguard. `talk` walked Cyrus onto the prisoner 5x ("Get off!") and wants a Skyrim conversation -> CASE: `activate`. From the checkpoint nothing answered: `RG.ActivateHold` 2726 s saved, real time restarts at launch -> ENGINE: one clock (`Now()`) carried across relaunch |
| rg-27 (12-17) | new game | 6 | `ngasta_boat`: boatman never took the fare: his task due 58,195,824 s -- `Now()` checked in every caller RACED (clockBase +1100 s per s) -> only TMRgState's 1 s tick moves the clock |
| rg-28 (12-17) | new game, single-writer clock | 7 | `ngasta_boat` PASS (clock fix holds). `ngasta_amulet`: menu open on N'Gasta's one-choice "Have we met?", never clicked. The case only ever passed by a RACE: NGASTA's own script runs the same conversation silently (`Line(-1)` no-ops, sets `RGVarNGASTA7`, logs 48130, gives the amulet); before, it finished before `talk` opened the menu. Here Cyrus talked first and the talker hold paused the script at block 277 -> CASE: `ask` each of Cyrus's lines like a player |
| rg-29 (12-17) | ngasta_amulet | 1 | PASS with the asks; after it, N'Gasta's script loops in its menu and activation stays disabled (Open: player blocker) |
| rg-30 (12-17) | ngasta_amulet.. (same checkpoint) | 0 | the OTHER side of the race: his silent talk finished first (post-job topics listed, no "Have we met?") -> blocked on the proposed fix; no case-side hardening can remove a conversion race |
| rg-31..33 (12-18) | ngasta_amulet | 1 | speaker-started talk built: N'Gasta greets by himself (31: case's `IsInDialogueWithPlayer` judges -1 -> `hear` his line); 32: after the job his code went back to its main menu and Tab picked nothing -> a menu's leaving item when the player has left; 33 PASS: he hides, one amulet, controls back (proof `redguard_speaker_starts`) |
| rg-34 (12-18) | new game | 10 | all to `palace_audience` pass. `catacomb_prisoner`: his talk ran (log 48100) but no line heard. Papyrus: VM dumped suspended stacks every 2-3 s all run (124x, 23,294 in `TMRgState.Now()`) -> my rg-27 clock made every time read a call into the one quest -> ENGINE: offset in global `RGClockBase`, each script reads it |
| rg-35 (12-18) | new game, clock global | 10 | suspended-stack dumps 124 -> 4, `palace_audience` 2.5 min -> 11 s. Prisoner's talk (message boxes then) reached "Iszara in League" |
| rg-36..38 (12-18) | catacomb_prisoner | 0 | from the checkpoint he answered "Get off!" and the player kept landing back at RGPlace2_1 (not LoadWorld by a trace, no shell found then). User: his talk in message boxes is a conversion bug -> every person with a menu talks through Skyrim dialogue ([talk starts](../commentary/tes4_export_redguard.md#talk-starts)) |
| rg-39 (12-18) | new game, talk starts | 10 | tavern thugs, Rollo as talkers: no regression. Prisoner: Skyrim topics answered ("Where am I?", "Who are you"), then the player snapped to RGPlace2_1 again and the talk closed. Snap timed ~10 s, lands exactly on RGPlace2_1; `dps` shows Dram's palace script and a live `TMRgJAILINT_LOADBALL` shell FF000CBA. First theory (Dram re-shooting through an overflowed `S_PlayerDistance`, `GetDistance` 3.4e38 x256 cast to Int = negative) was WRONG for this bug (rg-40: same shell, no Dram), though the overflow is real and fixed. PROVEN (`sv` FF000CBA): `Who` = player, `killed` False, pc 9: the shell `ActsOnPlayer`, so its `S_KillMe()` acted on the player (never killed) and the shell looped B2..B9, `LoadWorld(0)` each round -> ENGINE: KillMe in a shell whose Who is the player ends the shell (20 shells call it) |
| rg-40 (12-18) | catacomb_prisoner, distance fix only | 0 | same snap; led to the KillMe cause above |
| rg-41..43 (12-18) | catacomb_prisoner (+block) | 1 | KillMe fix holds: no snap, the talk stays open (proof `redguard_far_distance`, `redguard_talk_starts`). Case fixes: topics show Cyrus's whole line ("young woman", "How do I find them?" opens only after "We've got to escape"). rg-43 PASS; `catacomb_block`: no "Use which item?" box with one use item owned (ChooseItem uses it at once) |
| rg-44..45 (12-18) | catacomb_block | 1 | `approach` put Cyrus onto the block (inside the wall) -> CASE: stand in the cell facing it. Only the first of three uses counted: a use is busy ~3 s and an activation meanwhile lapses -> CASE: each use waits for the block to move. Prisoner checkpoint NOT SAVED: his conversation was left open |
| rg-46 (12-18) | catacomb_prisoner | 0 | key never arrived though its INFO ran (its globals set). PROVEN on the checkpoint: ITEMLIST (takes Cyrus's things on waking) was mid-B0 in the save, and B0 took ~20 s after load: 41 `S_HaveItem` + 87 `ItemForm`, each a call into RG -> it took the key given meanwhile (a player talking within 20 s loses it too) -> ENGINE: item list read once per script, like the flag list. CASE: talk finished to its goodbye (log 48090) |
| rg-47 (12-18) | catacomb_prisoner..block, item-list fix | 2 | both PASS, both checkpoints saved |
| rg-48 (12-18) | repeat_case | - | `catacomb_prisoner` 3/3; `catacomb_block` 2/3: run 3's first use never counted, Cyrus 170 off his spot (rats bit him 38x) -> CASE: `defend` first |
| rg-49 (12-18) | repeat_case | - | `catacomb_block` 3/3 with `defend`. HARNESS: `press <ticks> <control>[+<control>]` (ButtonEvent to every input sink, vtable by RTTI name) for the rope climbs |
| rg-50..64 (12-18) | catacomb_rope_climb (draft) | - | jump to rope 2 never caught at test speed -> ENGINE: TMRgMove checks the rope at the jump's top (`fJumpHeightMin` rise) the moment JumpUp is heard. Forward via a ButtonEvent climbed 6 units in 8 s (only ticked frames) -> HARNESS: Forward = PlayerControls Auto-Move. Leap off a still rope dropped back -> RUNTIME: `Release` keeps the faster of the swing and the jump velocity (UESP: jump into the hallway). `setpos` onto the block unreliable -> `run player.moveto` the block. Rats alive at the jump -> case waits for both dead. `press` while a menu holds the game -> waits like `walk` |
| rg-65..70 (12-18) | catacomb_rope_climb | - | passes 4 of 7. Trace off on instances (`bEnableTrace=0`: earlier "0 calls" trace readings were invalid; `--ini Skyrim.ini:Papyrus:bEnableTrace=1`). Failing runs: no JumpUp at all in Papyrus, the runtime logged the press. HARNESS cause: the held time was read after the first send's ButtonEvent vtable scan; past a 15.6 ms clock tick the first Jump went out held > 0, which is no new press -> held read once before sending |
| rg-71..72 (12-18) | catacomb_rope_climb | - | 3/3 with the held-time fix (proof `redguard_rope_jump`); `[RGTEMP]` traces removed |
| rg-73..77 (12-18) | catacomb_rope_up | - | rope 1 never caught: `RopeInReach` tested only the rope whose ORIGIN (its top) was nearest, and rope 2's top (z 232) beat rope 1's (z 726) -> ENGINE: every rope of the player's cell is tested (TMRgMove gathers them on a cell change via SKSE `Cell.GetNthRef`; OnCellAttach/OnLoad alone left the list empty from a loaded save, rg-74); FLST `RGRopes` dropped. CASE: rope 1 is caught at its end (z 86) with the feet on the floor, so no lift is expected. Both rope cases 3/3 (proof `redguard_rope_up`) |
| rg-78..83 (12-18) | catacomb_equipment | - | `walk` C -> E stalled at the dead-end door CTDOORC1: D's north stairs carry no navmesh (Open). Timed presses up the bent 82-wide flight hit its wall (rg-81) -> CASE: placed on the landing. CT_STUFF gives line 473, flag 165, the sabre back. 3/3 |
| rg-84..89 (12-18) | great_hall_plates, great_hall_door_a | - | no walk leaves D (south flight unmeshed too; gate CTRAKDOR opens on flag 165, RotZ 270 -> 360) -> placed past the gate. A walk across pad 04 cleared pad 01 seconds later (its clear runs after its sinking task) -> CASE: walk ends east of the plates. Door AL's GetAngle reads 389, not 29 (no wrap). Doors split the navmesh (Open); Cyrus walks through opened door A with Forward: PASS |
| rg-90..108 (12-18) | rune_two_lines (right rune, L) | 1 | `run` lines are console commands (`player->Position` invalid); a `walk` left running AI-drives the player; per-axis `console setpos` steps throw him (physics between steps), one `run` block of setpos lines holds. Distance-only touch (S_PlayerCollide) killed Cyrus on the raised center -> ENGINE: touch needs height overlap too ([touch](../commentary/tes4_export_redguard.md#touch)); a local `z` shadowed property `Z` (Papyrus is case-blind: 282 setter errors) -> renamed. Steps left after an `end` ran in the case -> HARNESS: `check_inside_cases` refuses them; `until` takes ` && ` inside ` \|\| `. Passed once (rg-105); then deaths from the claw desync (Open) -> case moved to `0730_rune_right` |
| rg-109..112 (12-18) | great_hall_door_b (0710) | 1 | setpos from beyond door A threw Cyrus to (-28000, -28000) -> `run player.moveto <plate>`; both leaves open (BR 70, BL 430). Forward stopped in the doorway (-7915, -1395): the floor past it is a LEDGE (RGLedgeMarker z -272, 210 up) -> `press 5 Forward+Jump`, climbed to z -240: PASS. 104 `None array` errors in `RopeInReach`: the checkpoint chain predates the rope cache (rg-97; same cell, so `GatherRopes` never rebuilt) -> fresh chain from new game (rg-113) |
| rg-113..114 (12-18) | new game `--to great_hall_door_b` | 12 | all pass to `catacomb_block`; `catacomb_rope_climb` waited 1800 ticks for rat 05CC52CB: it fell through the floor during `catacomb_prisoner` (last seen fighting at (-5453, 2038, -526), then (-5584, 2094) at z -2.4e6; the prisoner checkpoint already holds it falling, rg-114, so not the block). Exported collision there is an intact flight of 24-unit steps -> Open; CASE: a rat below z -1000 counts as gone |
| rg-115..116 (12-18) | catacomb_rope_climb..great_hall_door_b | 6 | fresh chain: the leap off rope 2 into hallway B caught rope 1's end on the way (it is aimed at it), so `catacomb_rope_up`'s Jump let go of it -> CASE: stood down the hallway first (moving off a rope lets go). All pass, 0 rope-cache errors |
| rg-117..127 (12-18) | rope_five (0720, M) | 0 | no walk from door B's ledge into M (no navmesh) -> placed on M's floor (z -496). Standing Forward+Jump at rope 5 from 120 off missed 2 of 4 (rose straight up, walked past) -> CASE: `activate` the rope (Activate takes hold, TMRgMove). WRONG ROUTE, 3 builds: I read the slab over the rope (top 272, marker 006A3637) as the way on and changed TMRgMove/runtime to catch a ledge from a rope (check at the jump, then before the release, then a no-flight let-go); every try ended at z -48. A third-person shot showed the rope comes up through the -48 floor, whose corridor runs west to the red-lit lava room: that floor is the way on; the marker is the stair's. All three changes reverted (unproven) |
| rg-128..129 (12-18) | rope_five | 1 | PASS: rope 5 activated from M's floor, climbed, leap west lands on the -48 corridor floor (carried 660 to the lava room's door) |
| rg-130..161 (12-18) | lava_ropes (0725, N) | 0 | placed on the small ledge CTLEDG02 and waiting, Cyrus dropped into the lava: it slides away (to its location 1, x -9440) once stood on, as UESP says -> case runs from the corridor. HARNESS: a runner tick is ~0.8 s of a --fast game (~300 units of running), so `press` gained `Jump@2` (a control from the step's Nth tick, Forward held) and `Jump@x<-9690` (sent the frame the player passes it, a 1 ms main-thread tick); Sprint tried, no gain, dropped. Rope 6 then caught only when Jump went down at x -9693..-9699 (4/4), never past -9706 (0/4), always at the rope's very end -> OPEN blocker below. A save holds no rope (a checkpoint on one loads falling) -> one case for all ropes. Pumps: 1 of 8 strafe presses registered (the input sink zeroes the axis each frame; one event a tick) -> HARNESS: a held strafe is written to PlayerControls' MoveX each ms, as rg-3 pumped by hand: 6 of 8, 0.48 rad. RUNTIME: each pump logged |
| rg-162..176 (12-18) | catacomb_rope_climb..rope_five (regression for the `press` changes) | 7 | `catacomb_rope_up` failed whenever the leap off rope 2 had caught rope 1: ENGINE BUG, TMRgMove's `Holding()` counted the player on a rope anywhere within its LENGTH (640) while the runtime lets go past 400, and a load drops the runtime's hold but not Papyrus's `onRope`; his next Jump then let go of nothing (no rope line in the log, rg-165) -> `Holding` uses the runtime's 400, and the Loading Menu's close lets go (proof `redguard_rope_sync`, rope_up 3/3). CASES: rope_climb accepts the leap ending on rope 1 (the held Forward climbs it); rope_up steps off by `moveto` the hallway's ledge marker 00409ABB, then `moveto` rope 1 (its top over the hole: he drops under it); per-axis setpos threw him to (-1439, -10735), rg-163. rope_five: the Jump is heard up to a second late (OnKeyDown), so Forward is held 12 ticks: 3/3. One launch exited during data load with no log or event (rg-167); the next launched |
| rg-177..178 (12-18) | great_hall_door_b | 1 | USER: remove ledge climbing entirely (ropes and hanging stay; recommend SkyParkour where a ledge is needed). Before (ledge build): Forward+Jump past door B climbed to z -240. Removed RGLedgeMarker (9,297 refs), `Surfaces`, TMRgMove's `LedgeAhead`/`Climb`; case ends in the doorway |
| rg-14 (12-17) | new game `--to delivery_gate`, inst. 1 | 9 | regression for the v2.x frame-directory reader + `RemovesItself` obstacles (69 bases, 320 placements): all pass; N'Gasta's tower navmesh back (690 tris); `NGASDEAD` column checked in game |
| rope animation (12-21) | catacomb_rope_climb, catacomb_rope_up, rope_five | 3 | the player hangs, climbs and swings in poses of his own and the rope swings with him ([rope animation](../commentary/tes4_export_redguard.md#rope-animation)); he now hangs 17 units behind the rope (32 in first person). Each case `--from X --to X --fast`: PASS. USER: first person showed the insides of the fingers, not the rope -> fist closed on the 4-unit rope and the rope at the hands drawn with the first-person model; the three cases PASS again. `lava_ropes` not rerun (open failure). Proof `redguard_rope_anim` |
| containers + leap potion (12-22) | catacomb_rope_climb, catacomb_rope_up, rope_five; gerrick_barter, falicia_barter | 5 | rope leap now scales with the jump potion. All PASS (rope_up 3 of 3). CASE rope_up, two faults: `moveto` the rope put his feet 10 under the room's ceiling face (736) and physics now pushed him out on top, every time -> set on its line at z 400; five ticks of Forward were ~0.5 s of game on a loaded machine -> held 25, the hallway's wall stops him. Two launches exited at the script VM's creation with ~6 GB of commit free, no crash log, before the jump hook installs. Falicia hid the added mortar until she had the `apparatus` service. Proofs `redguard_containers`, `redguard_leap_potion`, `redguard_shop_stock` |
| Oblivion master (12-22) | tobias_greeting, tobias_iszara_temple, catacomb_prisoner, nidal_iszara_kithral, ngasta_amulet | 5 | PASS with the master, on checkpoints made without it. `catacomb_prisoner` runs `--from palace_audience`: the 12-18 checkpoint it loaded, `mwtest_palace_audience` (deleted 12-23; `--checkpoints` makes a new one), crashed on load in `TMRgSoup.Tick`, whose code was rewritten 12-22 while the save holds it mid-run (Papyrus copies a broken array). HARNESS: a case's `00` id is always Redguard's own (`tes4_cases.index_plugin`) |
| rope key hints (12-26) | rope_five 3/3; catacomb_rope_climb, catacomb_rope_up, lava_ropes, tall_room_rope, gem_ropes | 6 | USER: the rope controls had to be guessed. RUNTIME: key hints at a rope and on it ([key hints](../commentary/tes4_export_redguard.md#rope-prompt)); VR's Jump hook moved to its own slot (untried in VR). CASE rope_five: started 122 from the rope, out of the hands' reach of 100 -> 60. All PASS |
| rope grab (12-26) | rope_five, ngasta_boat, ngasta_back, delivery_gate, palace_audience, smugglers_den, tower_boat, vile_riddle, catacomb_exit | 9 | USER: Activate took no rope at the foot of the caverns' rope. The docks' arrival (`BOATSTAR`) had locked him by the falls and an ordinary door never released it. ENGINE: a script's hold ends when he leaves its place; ropes and objects ask the game whether he may activate ([lockout](../commentary/tes4_export_redguard.md#lockout)); Activate is heard as soon as a rope is known (it was dead for the first seconds). `caverns_arrive` FAILED on this build: its door 01B1D833 is now a hidden one the script opens (another session's change of the entrance, which changes the case). `caverns_out` passed on the build before that change and FAILED after it from its old checkpoint, which keeps the way out's old properties; in a fresh game the rope's top leads out. Both need fresh checkpoints |
| shop, doors and the falls (12-26) | caverns_arrive, caverns_out, ruins_door, smugglers_den, gerrick_parrot | 5 | USER: the cave behind the falls took him below at its mouth. The walk-in door is now hidden and its trigger's script opens it at the hole. Failed first on older checkpoints, for two reasons: the trigger's new `Exit` was empty on them (now 14 new references), then `caverns_out`, saved inside the caverns, never started the new one (`TMRgSoup.OnInit` begins it). 3/3 each, from the older checkpoints. CASES: `caverns_arrive` walks into the hole, `caverns_kithral` (3/3) picks the word in the dialogue, `smugglers_den` names the door's new id |
| rope motion (12-26) | rope_five 3/3, tall_room_rope 3/3, catacomb_rope_climb, catacomb_rope_up, lava_ropes, gem_ropes, ngasta_boat, catacomb_exit | 8 | USER: two ropes while swinging, rough getting on and off, Skyrim's own key icons. RUNTIME: one rope, placed after the camera's update; clips for taking hold and letting go; a pose begins on one lean clip (its neighbor showed alone while clips were read); Activate read at the key ([rope animation](../commentary/tes4_export_redguard.md#rope-animation), [key hints](../commentary/tes4_export_redguard.md#rope-prompt)). All PASS on the final build. OPEN: `tall_room_rope` FAILED once in 35 runs of this work, on the build before: his leap passed 36 from the rope and did not take it. Ruled out: his path (the same to the unit), ropes dropped or missed by the naming (13 of 13 in 40 reloads). The log now names how many ropes a jump could catch and any dropped |
| race menu (12-28) | opening_start, opening_pirates, opening_character 3/3, saban_soulgem | 4 | USER: a new game never asked who the player is. The race menu opens at the docks on Redguard, Cyrus an added eleventh preset (Skyrim's ten unchanged) ([the new character](../commentary/tes4_export_redguard.md#new-character)); first person only until then (camera key pressed on the boat: nothing; at the docks: third person). FAILED ATTEMPTS: `SetRace` before the menu (a passing race: stock head, no preset); Cyrus added to the race's own list (`Body Slots Patch.esp` overwrites it). Also fixed: 6ce36def looked for the stream rocks' models in the palace scene, which has none, and the import dropped the whole palace grounds |
| Cyrus from the start (12-29) | opening_start, opening_pirates, opening_character | 3/3 from a new game | USER: a kill move on the boat could show the player, still the default Nord. He is Cyrus as `RGStart` begins ([the new character](../commentary/tes4_export_redguard.md#new-character)). FAILED ATTEMPTS: the face set right after `SetRace` (the late change wiped it); SKSE alone (no tint layers to color, default head parts drawn, no beard); the menu opened on the `SetRace` race (a Nord's skills) |
| visitors (12-28) | opening_start, opening_pirates, opening_character 3/3 | 3 | USER: `cow RGISLAND` began Redguard and took the controls. The docks' arrival (`BOATSTAR`) had no condition; it now waits while `RGStart` is not running ([visitors](../commentary/tes4_export_redguard.md#visitors)). The first run FAILED on a build without `TMRgState.pex`: f9ba83a3 gave `ReplacePackage` a fifth argument its call lacked |
| letter voice (12-28) | opening_start, opening_pirates, opening_character 3/3 | 3 | USER: Tobias's letter was read under the race, class and birthsign menus. `BOATSTAR` speaks right after the flag that opens them; the letter now waits for the last menu ([the new character](../commentary/tes4_export_redguard.md#new-character), proof `redguard_letter_voice`) |
| fighter balance (12-28) | opening_start..catacomb_block, tower_top, vander_duel, palace_dram, palace_richton, drawn_weapon, assault_bounty | 14 in a row, then each | USER: the opening pirates are too strong. Fighters now take their level from health x blow and their stats from Skyrim's bandits ([fighters](../commentary/tes4_export_redguard.md#fighters)). Two pirates on a player who stands still: 12.7 damage a game second before, 9.1 after (3 readings of 300 s each). **Every checkpoint of 12-23 to 12-26 crashes the game as it loads** (0xC0000005 at 1.6.1170 0x1469bf8, Papyrus array access): it holds a running `TMRgSoup.RunThread` of an older script (`Failed to find variable glideRefs`); the old plugin crashes the same, new saves do not. `--from` beats `--load`. `drawn_weapon`'s punch landed (CASE: `press 5 Ready Weapon`), 3/3. OPEN: `catacomb_rope_climb` missed its leap once, while the ropes' motion was being changed by another session; nobody fights there, and `catacomb_equipment` behind it was not reached |
| class and birthsign (12-29) | opening_character, with Morrowind.esm loaded | 4 in a row | USER: a new Redguard game showed neither menu. `Morrowind.esm` (built 12-26, loaded after Oblivion.esm) shipped a `TES4_Chargen.pex` without `AskOnce` and an old `TES4Polyfill.pex` (no `GetItemCount`, `InThirdPerson`, `DialogueStopsClock`), and the last loaded copy wins. Rebuilt its scripts and `MA_RoK_Eng v0001.esm`'s. An instance with `--mod Redguard.esm` alone cannot show this: build it with the other masterless plugins (proof `redguard_chargen_menus`) |
| camera holds (12-29) | opening_start..opening_pirates 3/3; opening_character, nidal_iszara_kithral, prnell_flag, caverns_arrive, palace_dirigible, saban_soulgem, vile_riddle; yaeli_proof..joto; catacomb_prisoner..catacomb_exit | all passed | USER: long waits where a camera shot used to be, cut on one clock for every script of the scene ([camera holds](../commentary/tes4_export_redguard.md#camera-holds)). First build cut nothing: the opening's 15 sharks counted as something to see. "Look! Over there!" to Brennan's next line: 63.9 s before, 54.3 to 56.6 after, at test speed |
| repair (12-29) | tall_room_lever..palace_richton; redguard_crime, redguard_inn, redguard_merchants | 141; 5, 4, 6 | USER: some saves were corrupted, a test or two failing. New saves from `tall_room_lever` on; the goblins' door fixed, five cases corrected (Open) |
| full run (12-29) | new game to the ending, 5 stops, each carried on from the save before it | 173 of 173 | USER: one more full run; NOT a clean one. GAME HUNG entering `ngasta_amulet` (cause found in the next run: the case). `great_hall_door_b`: both plates' flags were seen at 1, the door never swung; passed on the replay, cause not proven (plate 04's late clear suspected). `gem_first_ring` died in the drop, `palace_chimney` missed the swing. `gem_entry`: teleported into the door and wedged -> CASE: placed before it. No checkpoint after `caverns_out` either |
| hardened full run (12-29) | new game to the ending, 5 stops, each carried on from the save before it | 173 of 173 (14, 3, 58, 10, 86, 2) | USER: harden the five stops, then run again; NOT a clean one. The five held. New stops, each a CASE hardened and replayed: `catacomb_rope_climb` 5/5, `great_hall_plates` 8/8 placements, `ruins_mine` 5/5, `ruins_way_out` 5/5, `palace_dirigible` 5/5 (Open) |
| third full run (12-29) | new game to the ending, 3 stops, each carried on from the save before it | 173 of 173 (23, 50, 10, 90) | USER: one more full run; NOT a clean one. The ten cases hardened before all held. New stops: `lava_ropes_back` 7/7, `ruins_door` 5/5 (HARNESS), `ruins_scarab_door` 6/6 (Open) |

## Starting Out -- 🟢 COMPLETE (`0000_opening`, `0050_siona`, `0100_tobias`, `0200_nidal`)
Brennan's boat, the two pirates, Brennan's scene, docks; Siona's directions; Tobias's reunion, Iszara and the temple
(log 47510, 48240); Nidal on Kithral (47950, 47940).

## N'Gasta's Amulet -- 🟢 COMPLETE to the palace (`0300_ngasta`, `0400_delivery`)
Boatman (3 gold) to RGNECRISLE, N'Gasta at his gate (amulet, log 48130), the gate guard talked round into RGPALACE.
Not yet a case: Richton's audience (PALACE `SCENE1`, lines 892-915), the fight with three guards
(`GUARDPL1-3`, flag 223 counts them down to 3), Dram's spell (flag 224), waking in the catacombs.
- Palace -> catacombs: Dram's `loadball` shot (below, 12-17).

- 🔴 BLOCKER (rg-9): RGPALACE's round rooms (audience level, z 144) have only the per-actor discs, so
  `PathToReference` never ends and `SCENE1` waits forever. Proven: a pit in the east corridor (x -1164..-1036,
  floor drops to z -368/-624) cuts the audience level off from every door, so the door flood never reaches it.
  The audience level is reached in Redguard by CLIMBING: `RGLedgeMarker`s at x -1216/-1344/-1386, y 526 rise from
  the pit; the scene places Cyrus there. A door-grown navmesh can never reach it.
  - REJECTED by the user (12-16): growing navmesh from placed actors. Never propose it again.
  - FIXED (12-17, rg-11): Redguard's own walk node maps (RGM `WDNM`) exported as PGRD, routes reduced to the
    relative neighborhood graph ([walk maps](../commentary/tes4_export_redguard.md#walk-maps)); navmesh 12 s for
    102 cells (was >25 min with every in-sight route), doors bound 66 -> 71. The round rooms are meshed and the
    predictor plans Dram -> marker 2 through the `pi_dor2a/2b` doorway (y -1248).
  - 🔴 NEXT (rg-11): the walk task ends at once. Obj(1) Richton -> marker 1, Obj(2) Dram -> marker 2 (Objects
    prop). Measured: flag 214 (`RGFlagpidoor2`) is 1 for ~1 s real, the doors open (z 180 -> 100.9; they also open
    from the console), Dram moves <10 units, then block 13 clears the flag. Not the doors (open in run 2), not
    `Pace` (1.0). Leading cause, UNPROVEN: Dram/Richton have no package, so Skyrim's DefaultMasterPackage (a
    sandbox, 512-768 around the editor spot; Dram starts at a different place each run) issues path requests,
    and the CK wiki says another path request fails `PathToReference`. Redguard's people stand until a script
    moves them.
  - 12-17 BUILT (unproven in game): every Redguard person gets `StandsStill=1` -> the import's TES4StandStillList
    (HoldPosition r64, the Morrowind packageless path) instead of DefaultMasterPackageList's sandbox.
- 12-17 FOUND: the palace -> catacombs move is Dram's SHOT. `shootPlayer(name, ...)` names a projectile PROGRAM of
  the scene; PALACE's DRAM block 27 (flag 224) shoots `loadball`, whose program does `LoadWorld(2, 1, 0)`
  (catacombs, marker 1); block 19 shoots `dramball` (kills). The translator dropped the name and cast a firebolt.
  Fix (built 12-17): a shootPlayer whose program exists opens it as a shell at the player
  ([projectile programs](../commentary/tes4_export_redguard.md#projectile-programs)). Case `0500_audience` drafted.
  - Side finding, not shipped: the 3000-node flood cap truncates 4 Redguard (incl. RGCATACOMB), 6 Nehrim,
    12 Arktwend, 2 MA_RoK interiors (`temp/redguard_cases/flood_sweep.txt`); lifting it adds mesh with defects
    (Nehrim GameplayFallen steep 1->27).

## Escape the Catacombs -- 🟢 every case passes (`0600`)
`0600_catacomb_cell`: `catacomb_prisoner` (his topics, the rusty key, log 48090) 3/3, `catacomb_block` (the key used three times, the block falls under rope 2) 3/3; `catacomb_rope_climb` (jump to rope 2, climb, jump into hallway B) 3/3, `catacomb_rope_up` (rope 1 to the upper hallway C) 3/3; `catacomb_equipment` (E: CT_STUFF, flag 165, the sabre back) 3/3. `0700_great_hall`: `great_hall_plates` (pads 01+03 open door A), `great_hall_door_a` pass. `0710_center_door`: `great_hall_door_b` (pads 01+02, door B; ends in its doorway: the 210-high step past it needs a climbing mod such as SkyParkour since ledge climbing was removed, USER 12-18) pass. `0720_rope_five` (M: rope 5 up to the corridor to the lava room) pass. `0725_lava_ropes` (N: rope 6, pumping, rope 7) blocked (Open: jump reach). `0730_rune_right` fails (claw desync, Open).
UESP order: cell (prisoner, rusty key, stone block, climb the rope) -> hallways -> equipment room (E) -> Great Hall
buttons (F: 1 clears, 2+3 right, 3+4 center, 4+2 left) -> three runes (G right, M center, P left) -> rune door ->
ropes at R, swing to the balcony, lever at S -> exit V.

## Catacombs to the exit -- 🟢 every case passes (`0600` to `0760`)
- Ropes need no potion. Fixed 12-23: a leap off a rope or a run-up looks for a rope until it lands (it stopped 1 s after
  take-off), and catches it also when his hands would sink under its end in the next step. The swing stays required.
- 12-23: the climbing block failed again once jumps rose as high as in play (he ran over its top). CASE: up first,
  forward from the top (`Jump+Forward@z>-475!x<-5325`).
- A Potion of Leaping is needed at rune L's platform (140 up), room R's archway (208) and the ring rune (192).

## The Silver Locket, League and Flask -- 🟢 every case passes (`0800`, `0900`)
- `jail_window` 3/3 (12-23). `PlayerDistance` is the axes added up, less 23 for Skyrim's wider body and lower jump
  ([why](../commentary/tes4_export_redguard.md#player-distance)). Failed first: 16 off, 60 jumps without an entry.
- `jail_roof` 3/3: straight up before the tower's door and in over the top; its lintel (z 2514) caught a run-up.

## Rescue Iszara -- 🟢 every case passes (`0950`)
- `tower_blast` 3/3 from (55, 302): the pit throws within 256 added up, so not from its corners.
- `vile_riddle` 3/3 on a new game: Vile's `LoadWorld` had no destination on saves made before the fix. The door's sigil
  is in reach only right at the door.

## Bouncing objects -- 🟡 seen in game 12-23 (`caverns_mushroom`)
Mushrooms (23), awnings (4) and a wagon throw up whoever falls 100 onto them
([bounce](../commentary/tes4_export_redguard.md#bouncing-objects)). Proof task `rgmq_bounce` has its before.

## Investigate the Ruins -- 🟢 every case passes (`1000_ruins`)
`lore_book`, `ruins_door` and `ruins_gem_room` pass. `ruins_mine`: in the air he runs 440 a second, so from the pillar he
struck the wall over the tunnel's arch; he now goes up first. The lava gap (384, low roof) is a fall onto the shelf under
its far edge and a second leap.
- The scarab hall (12-24), UESP's solution: pad twice, off the middle walk onto the pincers' left arm (they are an open
  arch, the north chain over its middle), pad, the legs, pad, both levers, pad, legs back, pad, pad, legs, pad.
  - `S_PlayerStand` measured an object as it was placed: the scarab's tipped legs never knew Cyrus stood on them. Now
    tested in the placed pose (`AtTipped`; proof `rgmq_scarab_legs`).
  - `PlayerArc` and `PlayerFacing` were read as left..right; the exe says center and half width
    ([arcs](../commentary/tes4_export_redguard.md#arcs); 64 scripts: every guard, lever, pipe, chandelier). The pad's
    spikes killed him 230 behind it (proof `rgmq_player_arc`).
  - The legs drop him, he catches the north chain, and his feet inside their box counted as standing: they folded out
    again. The runtime now tells scripts he hangs on a rope ([rope](../commentary/tes4_export_redguard.md#rope-held)).
  - Case rules: at test speed the group's scripts take ~10 real seconds after the levers; the pad fires spikes until
    then, so the case waits 300 ticks.
- Giant's doors DR_DORB1/2 want `RGFlagDRSTEAM` 2: boiler on, both slides set, all flowers as they stand (`DR_ST`).

## Voa's Ring (Goblin Caverns) -- 🟢 every case passes once (`1200_voas_ring`)
- `nidal_journal`: `RGFlagafteriszara` (5) is set by no script of the original either, so Nidal always gives the "treason, or
  hubris" version (47150); the case expected the dead one.
- Arrival: Cyrus drops through the hole onto a rope. FIXED 12-23: he fell past it. After a door out of a rope the
  controller's fall start follows him down (logged each step), so no fall was ever counted. The runtime counts the fall
  itself (`TrackFall`) and holds him until TMRgMove has named the place's ropes. Failed first: a wait measured from the
  controller's fall start.
- Way out (12-28, USER): up the rope he hung with his head in the hole's ceiling, under water for good. FIXED: a door under a low
  ceiling sets him on the floor ([arrival height](../commentary/tes4_export_redguard.md#arrival-height)). `caverns_out` 3/3; it had
  let go of Forward only far across the island, as its height is never reached, and now stops outside the hole and checks for swimming.
- `caverns_mushroom`: the mushroom throws him (166 up) onto the lower ledge.
- Goblins' door ("Ubula"): it rose, its collision stayed. FIXED: a scripted prop with a name is an activator, and only
  nameless ones were marked `ScriptMoved`, so its mesh kept a fixed body. 38 models (palace doors, weight pads, levers).
- Ledge hang G (over the tunnel by Kithral): the slit is 44 to 116 high; a running Potion of Leaping covers
  about 848 of the 864 to the far tip. Three passes were luck; then three better aimed leaps slid off it. A second shelf
  of ours (`CV_LEDGE`, 12-23) goes along the last 300 of the wall. Sprint is no help: Skyrim ignores Jump in a sprint.
  `caverns_wall_ledge` passes with it, first try.
- Open: Cyrus standing where a drum of an ogre's column falls can walk out of it, but a save made there and loaded pins
  him (d76: at (8477, -4909), eight headings, 1 unit each). The case walks clear first.
- 2026-12-24 00:01 and 01:01, instance 2: `GAME EXITED` 3 to 8 s into a launch, before any case. No dump, no Windows event, 20 GB of
  commit free, no second game of that instance. Cause unknown; the log ends at "papyrus: VM".
- Coming through the hole while holding the rope outside, he fell (d60 to d62): the wait for the inner rope began only
  when he held none, and he counts as standing for a step or two after the door. FIXED (`WaitForRope`), d63 caught it.
- Door B stood open and stopped him at x -1347 (d70): the wheel turns its leaves by their RANM labels (`rdoor`), and
  `acted_on` matched script names only, so they were not `ScriptMoved` and their bodies stayed shut. FIXED: labels count.
  Six more moved objects, all in CAVERNS; `CV_CRAK2`, `SPIRATE1/2` now removed ones, `OB_GEAR` no longer.
- Ledge hang Q (second mushroom room): no leap can do it (890 round the wall, 475 possible under the ceiling; from the
  geometry, not tried in game). A [shelf](../commentary/tes4_export_redguard.md#shelves) of ours goes under the slit
  (the user's idea, 12-23), with a visual overhaul variant. `caverns_shelf` passes over it in game.
- The wheel (N) is in reach by two potions over the west wall, without the ship's powder; the ship is not tested.
- Passed once each 12-23, in order: `caverns_arrive` to `caverns_skull` (22 cases), `caverns_fish`, `caverns_slabs`,
  `caverns_spine`. The river (S) drains, the bone key comes off the goblin, the skull lift goes up.
- The fish (T to U): it carries Cyrus as it is; a first run threw him off its back at 1.76 times its speed. That was the
  test game (3 physics steps for an 88 ms frame), FIXED in `--fast`
  ([physics covers the frame](../commentary/headless_testing.md#physics-covers-the-frame)); he slips nowhere now.
- From its back a leap onto the sunken roof, two rocking slabs, then 148 up to the shore (potion), and the spine (potion).
- The ogre (V): no hit on a column ever reached its script. An object needs destruction data for `OnHit`, and
  `attr_v_weapon` (only his axe breaks a column, nothing else hurts him) was not converted: see
  [blows](../commentary/tes4_export_redguard.md#blows). The soul gem's dragon and the Dwarven giant have it too.

## The Soul Gem -- 🟢 every case passes (`1200_voas_ring`, `1300_soul_gem`)
- Walked from the caverns' chasm to the gem and out, 12-24. Potions: the raised bridge's 91 step to the high tunnel, and
  the lava pits to the weights room (300 on and 96 up, 300 and 122 up, 290, 380, both ways).
- The dragon fought from his vault's roof, out of reach: no navmesh up there, and Redguard's fighters go straight at
  Cyrus. FIXED: he drops to the floor before him ([dead creatures](../commentary/tes4_export_redguard.md#dead-creatures)).
  Only a heated blade hurts him, and it cools with each hit: the brazier beside him heats it again, as in Redguard.
- The rings' walls moved past Cyrus only because the harness stood still between steps: `ride` keeps him with them.

## The boat to N'Gasta's isle, second trip -- FIXED 12-24
- r171: the boat sailed to the pier without Cyrus (4 of 6 runs). `SetVehicle` never follows an object moved by script; it
  had passed when it tied him late, at the pier. He is fastened by LegacyRuntime now, and a boat that takes him to another
  map goes back to its start ([slaves](../commentary/tes4_export_redguard.md#slaves)).
- Ruled out: the runtime build (02:53, 08:47 and mine all fail) and the boatman's moving body (fails without it too).
- The ride home (`ngasta_back`, new): Cyrus was left at sea off the isle, r184. `LoadWorld`'s map was flag 0, which had no
  place ([maps by time of day](../commentary/tes4_export_redguard.md#maps-by-time-of-day)). The cases had left the isle by
  console until 12-24, which hid it. The soul gem's ending scene had the same fault. A place is a ref's property: it
  needs the import stage, and a checkpoint from before the isle.

## Fixed on the clean run from a new game, 12-24 (r184 to r192)
- `lighthouse_signal` flaked: the lever's flag came 4 to 25 s after the pull, behind every other sound of the island. Sounds
  are not waited for now ([sounds](../commentary/tes4_export_redguard.md#sound-effects)): 4.3 to 5.1 s, first try.
- `joto` listed the plain words: the topic list came up before the greeting's End fragment ran. Such writes run at Begin
  ([scripts](../commentary/script_convert.md#choice-gate-writes-run-at-begin)). The runner's `ask` also waits out the list
  it last clicked in, whatever the topic (20 ticks at most).
- `vile_riddle`: Cyrus slid off the round sigil past the arch; the step stops at the stone and tries again.
- `ruins_scarab_wings`: the legs had folded back. Their standing test reached 32 past their edge, into the gap; 8 now. What
  folded them back in r192 was not seen itself; `ruins_scarab_legs` now stops there if it happens.
- `ruins_scarab_open` (r207, r208): the scarab's parts let go together looked at a flag up to a second apart; a member's
  flag write now waits for them ([sync](../commentary/tes4_export_redguard.md#group-sync)). `ruins_scarab_wings` waits for its chains and spikes to rest.
- `observatory_telescope` (r211): the lift plate lay 151 off, fastened while the telescope already swung to its first panel;
  an `Offset` in the first round counts from both starts ([offset](../commentary/tes4_export_redguard.md#offset)).
- `caverns_wheel` (r215): Cyrus was over the wheel's 24 wide handle for 0.17 s, between two looks 0.25 s apart; a script that
  asks for his feet looks every 0.1 s within 256 units. The case brakes on the beam.
- `gem_bridge` (r220): the pad's flag was up 0.25 s and the block looks once a second; a plate's flag stands 1.1 s now
  ([plates](../commentary/tes4_export_redguard.md#standing-on)). The case strafes off the block.
- `gem_second_ring` (r222): a blade 35 away killed Cyrus as he landed on the third ring; touching tests the model's outline
  now ([touch](../commentary/tes4_export_redguard.md#touch)).
- Case hardening: `ruins_back` lands past the roof's slanting edge, `ruins_bridge_back` returns to its path after each fight,
  `caverns_mushroom` creeps off the bridge and hops up the ledge's 60 high lip.

## Raze the Palace -- 🟢 every case passes, to the ending (`1400_palace`)
- Route: armory, kitchen wheel, chimney chain, ballroom gallery, the pulpit (from the south gallery's rail: 128 up, a
  potion's height; post at x 2560), Richton's chambers for the silver key, throne lift, tower lever, courtyard lift,
  Dram, the dirigible's deck (209 over the wing: a potion's height), Richton.
- Of two keys named "Silver Key" in the palace doors' item box, the palace's own is the first button.
- The cutscene in the grounds was silent for its far half: `Say` on an actor too far to hear does nothing
  ([far lines](../commentary/tes4_export_redguard.md#far-lines); r233 fails, r234 all 13 lines).
- `palace_tower` (r241): the throne lift rose and sank at once, its flag cleared by the room's floor, which took Cyrus on the lift
  for standing on it. Same cause at the dirigible: its outline covers part of the second scaffold, so the scaffolds fell
  with Cyrus on them ([standing](../commentary/tes4_export_redguard.md#standing-on)).
- `palace_richton`: Richton was essential and could not die, so there was no ending ([who can die](../commentary/tes4_export_redguard.md#who-can-die)).
- A crash at SkyrimSE+0xe2514d on the walk to Saban: clothing meshes whose `_0`/`_1` weights differed (another session's
  build); gone once rebuilt. A launch crash at +0x14ddb9d is the test instance's FaceGenFixes
  ([race](../commentary/headless_testing.md#startup-race)).
- `gem_dragon`: Cyrus waits and strikes again until the dragon falls; the ride's end is judged in game by the runner.

## Clean run 1 from a new game, 12-24
- `palace_audience` (r242): the sound events' first run from a new game. 1,800 sounds waited their turn in `TMRgState`, Papyrus
  crawled (177 MB of stack dumps) ([sounds](../commentary/tes4_export_redguard.md#sound-effects)).
- r244 (new game) to r253: every case to `ruins_scarab_legs` passed. Stops on the way:
  - `rune_two_lines`: the exit's heading on the platform (case).
  - `lakene_password`, `joto`: checks made before a stage or topic list was in, right after a 24 s load (cases wait now).
  - `lighthouse_signal`: Papyrus behind on sounds and stuck walks; passes since the sounds' radius (2304) and
    [stuck steps](../commentary/tes4_export_redguard.md#stuck-steps).
  - swinging blows: `/speed` triggers misread the swing on a busy PC (test code: averaged over four positions).
  - `tower_boat`: the boatman's use was over after 1 s of 90 ms frames, before his script looked. Not the docking moment
    (first theory, wrong) ([use](../commentary/tes4_export_redguard.md#use-at-a-round)).
  - `ruins_gem_room`: the walk's heading (case).
- `ruins_scarab_wings` (r253): the arm's flag 296 stood for good: a lever wrote between two machines' looks
  ([group](../commentary/tes4_export_redguard.md#group-sync)). r254: the scarab, ruins and observatory pass.
- `caverns_bounce` (r254): the throw lost its rise in the step it was made
  ([bounce](../commentary/tes4_export_redguard.md#bouncing-objects)). With the full throw the case aims at the ledge's middle.
- `caverns_fish` (r255): the fish turned to a random side at its west end
  ([half turns](../commentary/tes4_export_redguard.md#half-turns)). The case had boarded it on the wrong side's way; now it
  leaps past the hanging slab's end as the fish comes west, sidesteps while it rests (its x -443, 2 s), and leaps to the roof
  as it swings round in the east. Failed first: a second lap (thrown off near the roof), a run to the head (it slopes: a
  jump there is a fall already).

- r258 to r263 (from `caverns_fish`), each stop fixed and passed 3 of 3 before going on:
  - `caverns_ogre`: the ogre lost sight of Cyrus behind a column and stood; each try shows himself first (case).
  - `gem_bridge`: at 90 ms steps a pad run over is missed about 1 in 4 (step length); a press that never comes is a missed
    try now (test code).
  - `gem_ropes`: the walk to the ropes; every walking leg of `1300` and `1400` is a placement now.
  - `gem_lava_pits`: the last leap's potion still worked after the placement (case waits it out).
- `gem_dragon` (r263): the test's `equip` put a sabre in hand that had already become the burning one, which left him with
  fists. The step now refuses what the player does not own (test code). Failed first: facing the brazier alone (1 of 3),
  equipping at each try (0 of 1).
- `palace_chimney` (r264): he hung too high on the chain and his head met the lintel; from 180 to 210 he swings
  and leaps into the opening. `palace_dirigible` (r265): the wing begins 70 past the scaffold: a plain hop.
- **r267, 12-25 01:27: the first pass through to the ending** (`palace_richton`).
- r268 to r275, 12-25 01:28 to 02:57: a new game to the ending, each stop fixed and passed 3 of 3 before going on:
  - `ruins_scarab_head` (r268): stepping off the walk onto the scarab's pincers, he hung on the chain 67 to 100 beside them.
    A fall catches a rope within 50 now ([reach](../commentary/tes4_export_redguard.md#rope-reach)).
  - `caverns_arrive` (r270): he fell past the rope under the hole: the wait for the ropes' names was 6 s of game, 0.3 s of the
    scripts' at 20 times speed; it runs by the wall clock now ([ropes](../commentary/tes4_export_redguard.md#rope-let-go)).
  - `caverns_lake` (r271), `caverns_spine_back` (r273): three `setpos` commands land a frame apart; the new step `place` moves
    him at once ([steps](../commentary/headless_testing.md)). Failed first: "the spot is in the rock", "he hovers
    because the wait resets his time in the air" (both measured wrong).
  - `ruins_slide_east`, `caverns_west_wall`, `gem_lava_pits`: lined up by a walk, he stood up to 40 off his mark. Every
    line-up is a placement now. A runner's `again` after another one looped for good (tries are counted by step now).

- r276 (new game, 12-25 02:57) stopped at `rune_dial_solve`: no "Use which item?" within 10 s. The PC ran at 8 times normal
  speed (18 in r268) and 373 objects of the places left behind still ran their scripts
  ([left places](../commentary/tes4_export_redguard.md#left-places)). Not the cause: the sound queue (259 sent, 259 done).
  Objects of a place he left now stop until he is back; 3/3.
- r277 to r289 (12-25): the same game went on to the ending (`palace_richton`, 05:23), the second time through. Each stop was
  fixed and passed 3 of 3 first. All were the cases' own: placements that replaced walks (`tall_room_rope`, `ngasta_fight`,
  `lore_book`, `observatory_lord`, `caverns_teleport`, `caverns_bounce`, `caverns_river_room`, `caverns_ogre`,
  `gem_lava_pits`), a limit too short for a slow PC (`gem_weights`), and `gem_first_ring`: placed 350 lower while
  he still fell through the hole, the whole way counted as one fall and killed him. He lands first now.
- r290 (new game, 05:23) stopped at `lava_ropes`: `Jump@x<-11200/420` let go at 295. The runner took his speed from two
  positions right after it was armed; it wants all four now. r291 went on from there to the ending without a stop (06:04).
- `caverns_fish` failed in a proof run: he came down on the fish's tail (217 behind its middle) and slid off as it left. From 142 to
  189 behind he stays; within 90 a hump throws him off the side. He sets off at 295 now; Forward and Jump on the way to the roof go
  down in one frame (run first, he slid off before the jump). 8 of 8.
- **r292 (12-25, 08:00 to 08:34): the first clean pass, new game to ending, 172 cases, no stop.**
- r293 and r294 (new games) stopped at `caverns_arrive`, past the rope under the hole, and at `caverns_bounce`, through the
  mushroom (4 of 5 when he came by the teleporter): the runtime's list of ropes and bouncing objects was emptied at every loading
  screen and filled again one by one ([which are near](../commentary/tes4_export_redguard.md#rope-gather)). Failed first: "a script
  reorders the cell's list", "the engine gives the scripts late" (counts of two gathers at once, read as one's).
- `caverns_door` goes through the opened door again (a placement past it had taken the door's collision out of the test); 3/3.
- FIXED: the telescope's star map was a stamp in the page's corner, then no picture at all
  ([book pictures](../commentary/tes5_import_magic.md#book-pictures)); it fills the page's width now, and so do Oblivion's Courier headers.
- FIXED: two spots of the main quest offered no prompt; the cases use them by command and did not notice
  ([used spots](../commentary/tes4_export_redguard.md#used-spots)). N'Gasta's pit: its box hung in the middle, 190 from the rim, and
  the crosshair reaches 180. The Palace gate's keyhole: its box lay in the crack between the leaves. The other 60 spots were checked by casting
  eye rays at each box against the scene's faces, and in game at the five doors the rays could not settle: all are offered.
  `tower_blast` 3/3, `palace_gate` 3/3. A changed `_generated` mesh needs its own conversion: export and import alone keep the old one.
- r295 (new game, 11:25) passed 88 and stopped at `ruins_back`: off the ledge, past the rope, 800 down. He brushed the ledge's curb and
  that ended the search for a rope; slowed by it he then fell beside the rope for 700 before it was taken
  ([a brushed edge](../commentary/tes4_export_redguard.md#edge-touch)). Before: about 1 in 4 failed; after: 8 of 8, all caught at 922 to 1038
  below its top. The case jumped 3 s after its placement as well, once before the room's ropes were named and with the potion on: it waits now.
- r296 stopped at `ngasta_amulet`: N'Gasta stood 450 off, silent. At test speed eleven wandering zombies fill the engine's path
  queue, his request was refused and the walk skipped. FIXED: a walker who has not taken a step is asked again
  ([skipped walks](../commentary/tes4_export_redguard.md#skipped-walks)); the harness refuses goal-less wanders past 50 waiting
  ([path queue](../commentary/headless_testing.md#wanderers-in-the-path-queue)). 12/12. Ruled out: the skeleton fight, the fade, navmesh, pace.
- r297 stopped at `ruins_scarab_door`: the case steered over the folded legs; it is placed for the last way down (no follower). 5/5.
- r298 stopped at `caverns_fish`: a missed leap onto the fish is tried again now, three times. 12/12.
- r299 stopped at `gem_ropes`: the run-up started too far back; 80 nearer. 6/6.
- r300 stopped at `gem_second_ring`, Cyrus dead between the walls. HARNESS: a ring's turn came late and its wall jumped over him
  (`ride` lets a try go now), a `shot` between two rides waited seconds for its ack, and `again` asked the harness for his place while the
  third ring carried him into a still blade. The runner reads `player.GetPos` itself, and a `shot` waits only when pictures are taken. 12/12.
- r301 from `gem_third_ring` to the ending: 22 of 22.
- r302 (new game, 16:31): clean, 172 of 172.
- r303 (new game) passed 70 and stopped at `vile_riddle`, Cyrus killed for a wrong door he was nowhere near. FIXED: `PlayerDistance`
  read his place in three calls, and a jump between two mixed two places
  ([distance](../commentary/tes4_export_redguard.md#player-distance)). The reload then showed a second fault, FIXED in the runtime: a
  save lost the moves under way, and the door's sigil hung out of reach
  ([saved moves](../commentary/tes4_export_redguard.md#saved-moves)). 6/6 from the checkpoint.
- r305 (new game, 17:33): clean, 172 of 172, on the build with both `vile_riddle` fixes.
- r306 (new game) passed 20 and stopped at `lava_ropes`: swinging back wide on rope 6 he hung still in the air over the entry. FIXED: the
  door behind him went to the ledge's location instead of its own and stood out over the lava, unseen
  ([own locations](../commentary/tes4_export_redguard.md#named-places)). Reproduced 4 of 4, after the fix 0 of 7. Ruled out by test: the
  engine landing him on the air at the swing's still end. The same fix makes the Dwarven Ruins' two walkers shoot: the east one's bolt
  now crosses the lava and stays as a step (`ruins_bridge` fires it, 4/4); from it the bridge is 150 up, a ledge hang in
  Redguard, a potion here.
- r307 (new game) failed at once: the opening's two pirates killed Cyrus before god mode was on. HARNESS: a new game gets it before the
  selector's answer now.
- r308 (new game) passed 73 and stopped at `ruins_gem_room`: the second leap set off 15 aside and came down past the pillar. The case leaps
  from one placed spot now. 10/10.
- r309 from `ruins_mine` passed 56 and stopped at `caverns_cage`: the upper pad sent him back, as Redguard's does after 3.6 s, while the
  harness answered a condition. The runner reads several `player.GetPos` joined by `&&` itself; the case walks straight off. 10/10,
  `caverns_teleport` 6/6.
- r310 from `caverns_out` to the ending: 41 of 41.
- r312 (new game) passed 61 and stopped at `isle_figure`: `walk` had ended 400 under the wheel's platform, and the wheel ignores who is not
  before it. The last 22 walks of the cases are placements now (no follower is along). `isle_figure` 4/4.
- r313 stopped at `great_hall_plates`: `setpos` one axis at a time threw Cyrus across the map (as rg-88). `place` everywhere now. 5/5.
- r314 from `great_hall_door_a` passed 93 and stopped at `caverns_wheel`: down on the near edge of the wheel's 24 wide beam, he slid off as it
  turned. A test frame (87 ms) takes him 38 on, a player's about 7. He drifts onto it now instead of braking, and jumps again when he
  passed it with the wheel unturned. 7/7.
- r315 passed 16 and stopped at `caverns_ogre`: a second try walked back into the first try's fallen drums; it is placed now. 5/5, a retry in
  each.
- r316 passed 11 and stopped at `gem_blades`: the case stood on a flying blade's own line. It waits before each of the three lines and
  runs as the blade has passed. 5/5.
- r317 32/32 from `gem_blades`' checkpoint to the ending: every case has passed on the final files.
- r318 (new game) never launched: another session's module was half saved. r319 (new game) passed 36 and stopped at
  `bell_tower_eyepiece`: the wall at y 65 takes the swing's speed on every pass, so the case's even pumping settled just under the
  235 units a second it asked for and never let go. The jump lands from 141 on; it asks for 170 now, still above one pump's 125. 6/6.
- r320 (new game, commit 1a0eaf7a) passed 127 and stopped at `caverns_ogre`: the ogre stood at the entrance, a column between him and
  the spot where the case shows Cyrus, for all 60 tries. Out of sight every fighter stands: a vanilla giant and a draugr put beside him
  did the same, and the navmesh there is whole. The case goes up to him first now. 6/6.
- r321 44/44 from `caverns_voa` to the ending. **r322 (12-25, 23:06 to 23:33): a clean new game, 172 of 172.**
- r323 (new game) passed 102 and stopped at `caverns_arrive`, on the cave floor: RUNTIME, a search for ropes still on from a hop outside
  took the way through the door for one step of flight and caught a rope of the island on the line between
  ([ropes](../commentary/tes4_export_redguard.md#rope-let-go)). With a hop before the door 2 of 3 failed, after the fix 6/6; the case hops now.
- r324 passed 36 and stopped at `gem_blades`: CONVERTER, a flying blade killed him 58 past its line, 203 from him: the touch test mixed an
  old x with a new y ([seen twice](../commentary/tes4_export_redguard.md#touch-twice)). 5 deaths in 48 crossings before, 0 in 240 after. r325
  33/33 to the ending.
- **r326 (12-26, to 01:00): a clean new game with both fixes, 172 of 172. The user counts the main quest as complete with it.**
- r327 (new game) linked an archive caught in the middle of another session's build, without one compiled script: nothing ran, no finding.
- r328 (new game, the 01:10 build with other sessions' work in it) passed 52 and stopped at `jail_window`, 3 of 3 again from the
  checkpoint. FIXED 12-26: Skyrim scales a jump and a run by the body's height (.171), so the gremlin jumped 8 instead of 76 and ran
  57 units a second. Its race carries an ability that undoes both ([the gremlin](../commentary/tes4_export_redguard.md#gremlin)); the
  harness's own jump correction left out the body's scale too. `joto` left Cyrus a gremlin for good, a talk's end having dropped
  `PopPlayer`: he changes back as flag 3 clears. 3/3 each: `falicia_gremlin` (now with Mariah's talk to the gremlin), `jail_window`,
  `joto`, `jail_dram`, `jail_out`. Seen in game: first and third person, idle, run, sneak, hop, gear coming off, death in the sea
  and Cyrus's own camera after the load. The whole quest has not been run from a new game on this build.

## Open side findings (12-23)
- FIXED 12-25: the catacombs' 35 rats left `PathToReference` calls waiting for good (130, later 535): one call for each walker
  ([one call](../commentary/tes4_export_redguard.md#one-walk-call)); 205 to 256 over six minutes, no longer climbing.
- The ogre of the caverns, once he loses sight of Cyrus standing behind a column, waits until Cyrus shows himself (as vanilla fighters do, r320).
- The test game quit twice while loading (15:36, 17:33): no fault, WinMain returned; free commit was down to 3.3 GB the
  second time. Cause not proven. A third time at 20:06 on 12-25 (r311), as New Game was clicked: no fault in the event log, no
  session closed it; the harness polled the dead game for minutes and lost its exit code. It stops at once and prints the code now.
- The lighthouse's first step (8 units) sometimes stops him; its stairs' inner halves (40 to 46 degrees) slide.
- Jail stairs: the walk's path catches on a torch pillar. The tower's spiral stairs have no navmesh.
- Books: `<div align="center">` is not honored by Skyrim's BookMenu (`<p align>` is), so Oblivion's centered titles stand on the left.
- With 52 gold a player can be stuck in the catacombs: a potion costs about 372.
- Not tested: scarab and steam machines, the Spine bridges, ISLAND_SERPENT's fight.
- Cyrus starts without clothes: Redguard's start list has none (his are part of his model there).
- The PC restarted uncleanly twice on 12-23 (21:06, 21:55; Kernel-Power 41, bugcheck 0), with four test games and builds
  running; files written in the last minutes came back all zero. `temp/redguard_mainquest/backup/` keeps zips.

## Containers -- 🟢 crates, barrels and the scripted chests are Skyrim containers
- USER 12-22: one kind of goods per container, no jump potions in them, a dear jump ring at a shop, scripted chests
  real, locked ones Requires Key ([loot](../commentary/tes4_export_redguard.md#containers-loot),
  [chests](../commentary/tes4_export_redguard.md#scripted-chests)). 167 crates and barrels, 20 chests.
- In game 12-22: 42 containers over five places held one kind (or a set) or nothing; the harbor tower chest opens on 50
  gold; Gerrick's says Requires Key; the Silver Boat is in the ship's; Rollo's stays shut at flag 334 = 0 and gives
  locket 82 at 1; the guild's is empty and its script still reaches Cyrus's line. The ring: rise 74 to 381, up on the
  rune ring 2 of 3 with the blades held off (the third jump was cut short in the trench; the open ground never is).
- USER 12-22: prices follow Skyrim's economy; 50 gold is little. Ring value 100 to 1500, potion 10 to 120; the four
  treasure chests hold 50 gold, 2 gold bars and one kind of jewel (all four read in game, build of 20:20).
- A build of 19:53 closed the game on entering RGISLAND (SkyrimSE+0xd228c9): the new water meshes had a big-endian
  header byte. Fixed by the water session at 20:00; the island loads, and the crates, chests and ring were checked again there (Rollo and the guild: 19:31 build).
- Reagents are ingredients, Orc's Blood a quest item ([reagents](../commentary/tes4_export_redguard.md#reagents)), two anvils and a spit as
  [stations](../commentary/tes4_export_redguard.md#stations). In game 12-22: all four island bottles picked up; RemoveAllItems
  leaves only Orc's Blood, plain, mixed and after drinking; every station opens its menu.
- USER 12-26: no [carry limits](../commentary/tes4_export_redguard.md#carry-limits) (500 gold, 100 of a potion), 1000 gold once from each of
  the six catacomb heaps, Gerrick's compasses and shovels are his wares. In game 12-26: a bag at 2220 gold gave 16; a heap gave 1000 and
  then nothing; both compasses and a shovel taken (Gerrick, seeing it, takes one back, as Skyrim's people do).
- USER 12-26: every crate and barrel is one, Gerrick's shop included: 215 more placed (196 of them owned, so taking is
  stealing). Left as they are: powder kegs a torch sets off, and those a script moves or a camera uses. In game: "Steal from".
- USER 12-26: the guild's reagents are [ingredients](../commentary/tes4_export_redguard.md#reagents) (Falicia sells all eight; N'Gasta's
  stay the quest's activators), the palace's halberds, spears and shields are [arms](../commentary/tes4_export_redguard.md#armory) (Krisandra
  sells one each), and quills, skulls, rolled maps, pans, pots and crystal balls are items. In game 12-26: one of each of the 18 kinds
  taken; held, blocked with and sheathed beside Skyrim's own. First build: pans and halberds fell from their hooks once the player came
  near; Don't Havok Settle alone does not hold them, `TES4_HoldOnLoad` does. falicia_barter and krisandra_barter 3/3; the shop's
  other three pass. One krisandra run "GAME EXITED 0x8F" was a `timeout 115` around the runner killing the game (msys ends with 143).
- Open: no potion was brewed in game; Vile's door not opened with the new items.

## Stairs that turn back on themselves -- 🟢 three cells pinned (2026-12-26)
The user saw people on the Mages Guild's stairs walk into the middle. Every sloped triangle of all 21 interiors was checked against
the floor under it (off by more than 28 units), and the outdoor worlds the same way.
- **Crossings, pinned** (`navmesh_pins/Redguard.esm.json`; `mesh_clean` 0/0/0/0 at all three stairs; two old overlaps at the guild's (-600, 182) and one old sliver in the jail stay): `RGMGUILD` (the lower flight was joined
  to a corner of the upper one, and to the hall down its open side), `RGJAILINT` (two flights side by side joined across the wall between
  them, and the lower hall's floor to the side of a flight 113 above it), `RGJFFERS` (mesh over the empty corner between his two flights).
- **Before and after, in game:** Falicia, sent down the guild's stairs, left the upper flight at x 343, dropped to the lower one and stood
  against its open side for 4 s; pinned, she goes round the landing (x 450) and down without a stop.
- **Not crossings, left as they are:** thin fringes past the edge of a flight (N'Gasta's tower, the catacombs at (2655, -1909), the caverns'
  bridge), and a closed ring of mesh with no floor under it in the palace, about (-3000, -1500), joined to no stairs.
- A person sent by one path request (`Actor`, id 37893) stops after 2 to 3 s wherever he is, on the stairs or not: an unscripted
  Skyrim housecarl stopped on the guild's flat floor in all ten walks of ten. Don't judge a stair by it, nor by Falicia, whose own script
  walks her. The harness's `walk` with the height checked (`expect player.getpos z`): three climbs of three and two descents of two.
- `pin_region.py` dragged a balcony's corner down to the stairs when it stood right above the hole's corner: fixed (`ring_of`).

## Casts and moving things -- 🟢 seen, and in one motion (2026-12-26)
- **Casts:** Jaganvir changed Cyrus with his hands on his hips. The script's own cast is a Redguard animation group, so each caster's group
  now sends a real Skyrim cast ([scripted casts](../commentary/tes4_export_redguard.md#scripted-casts)). Seen in game: Jaganvir, Dram, Joto,
  N'Gasta. `falicia_gremlin`, `joto`, `palace_audience`, `ngasta_fight` 3/3 each.
- **Motion:** the guild's pendulum stopped 2.3 s at the bottom of every swing and the poster ran up to 1.09 units off its door. The runtime
  glide now ticks [every frame](../commentary/tes4_export_redguard.md#every-frame) and gets a swing's strokes
  [ahead](../commentary/tes4_export_redguard.md#chained-strokes): only the authored 0.7 s rests are left, the poster at most 0.42 off.

## Crime -- 🟢 Skyrim's: bounty, arrest, jail (`redguard_crime/`)
`drawn_weapon`, `assault_bounty`, `arrest_jail`, `serve_sentence` pass on the final build (12-22); `delivery_gate` and
`palace_audience` (the story cases with changed guards) still pass. What it is: [law](../commentary/tes4_export_redguard.md#law).
12-23: `arrest_jail` failed with Oblivion's Imperial arrest greeting in place of ours (its `Crime` quest outranked
`RGDialogue`); the crime talk is now its own quest `RGCrime`, priority 100, for the town guards' class.
Failed attempts: `SetCrimeGold` as the crime (no guard comes, nor in Whiterun); fists left up (guards fight on, as in
Whiterun), so `press 5 Ready Weapon` lowers them; Siona as the victim (the brawl knocks Cyrus off the pier), so it is Avik.
`assault_bounty` failed once on 12-28: the guard had strolled to a house corner and faced its wall, so `approach` put Cyrus in the
wall and no punch landed. The case now strikes from the street side: 3/3.

## Shops -- 🟢 Gerrick, Falicia and J'ffer trade through the barter menu (`redguard_merchants/`)
- USER 12-22: every merchant Skyrim-style. Was: their buying menus as dialogue, no barter menu, nothing could be
  sold ([merchants](../commentary/tes4_export_redguard.md#merchants)).
- Measured on the kept game with real key presses: Elven Artifacts 40 (Redguard 40; player 140 to 100, J'ffer 500 to
  540), sold back for 4; `RGFlagFlaskstart` 0 to 1 and `RGCyrusLog` 48080 set by the purchase; shovel 30 (30), Dwarven
  Lore 52 (54), aloe 6 each (15 for three), feather 9 (10), health potion 24 (25). A one-of-a-kind ware leaves the list.
- No FormID moved; 26 DIAL and 89 INFO of the old buying menus are gone. No `redguard_main` case is reached.
- USER 12-25: Krisandra is a merchant too, Gerrick sells the islanders' clothes, and there is armor to buy, find and forge
  ([silversmith](../commentary/tes4_export_redguard.md#silversmith), [armor](../commentary/tes4_export_redguard.md#armor),
  [stations](../commentary/tes4_export_redguard.md#stations)). New case `krisandra_barter`.
- USER 12-25: Urik is the [fence](../commentary/tes4_export_redguard.md#fence). Seen with real key presses: three candlesticks stolen from
  Krisandra's house are not on her selling list; Urik lists them as stolen and pays 8 for one (140 to 148, his 1000 to 992).
  Failed first: the shops' menu reading put the League insignia in his chest. New case `urik_fence`, 2/2.
- 12-25, first run with Oblivion as a master: `gerrick_barter` failed, "I'd like to make a purchase." not listed but Oblivion's
  "What have you got for sale?" and "Rumors". Cause: the importer's fallback line at the end of Oblivion's Barter topic comes
  before every later plugin's line. Fix: PNAM order (`lead_barter`) and the No Rumors flag on Redguard's people.
  The same lines were mute too: a reply in a master's topic got no script property, voice file name or lips
  ([replies](../commentary/tes5_import_override.md#new-records-in-master-groups)). Krisandra and Gerrick 3/3, Falicia and J'ffer 2/2, `krisandra_lakene` 1/1.
- 12-25, seen in game: the player uses every station in the right pose; Skyrim's housecarls, left to sandbox, use the grindstone,
  workbench, anvil, smelter and campfire by themselves. None chose the enchanting table in 36 s. Redguard's own people never
  use one: their scripts place them. In the palace the guards must be calm first, as Skyrim allows no furniture in a fight.
- 12-26: the [talk of the wares](../commentary/tes4_export_redguard.md#ware-talk) is back beside the barter menu (53 recorded lines had
  gone with the buying menus): the three barter cases now ask for a shovel and buy it, for ironskin, and for the Flora of Hammerfell.

- USER 12-26, Gerrick's shop. The parrot talks in Skyrim's dialogue ([talkers](../commentary/tes4_export_redguard.md#talkers)); new
  case `gerrick_parrot` (its whole riddle, then a crate) 3/3 from an older checkpoint. Failed first: on that save its script ran
  through the talk by itself (old properties) until it was a new reference. The bin called Feathers holds feathers: the names
  were right, the overhaul had misread the picture as fruit. The cloth doorway sounds of cloth.
- The porch's diamonds were pinched: `_sink_nif` (12-26 00:39) lowered the feet of a model and left its texture where it was
  ([footing](../commentary/tes4_export_redguard.md#footing-texture)). 126 overhaul meshes mended.

## Journal -- 🟢 13 quests in place of Cyrus's Log (2026-12-23)
- `RGCyrusLog` is gone: its 138 entries are stages of 13 `RGQuest*` quests ([log quests](../commentary/tes4_export_redguard.md#log-quests)).
  Stage numbers are unchanged; a case names the quest that holds the entry (`GetStageDone RGQuestLeague 47700`).
- Seen in game at `nidal_iszara_kithral` and `ruins_door` (new game, stitched runs): Starting Out, Escape the Catacombs,
  Contact the League, A Legendary Flask and Rescue Iszara completed.
- N'Gasta's Amulet stays open there, rightly: it ends when Kotaro pays (48110), and no case collects the fee.
- Not yet seen in game: the endings of the other seven, and the silver boat's mark (`TMRgBought`).

## Coverage
Cyrus's log: 10 of the 138 entries the scripts write are reached by the cases (2026-12-16, last full run).

## Greetings
12-25, the user: a greeting is not a script. Were: said by each person's script as Cyrus neared, the talk itself opening in
silence. Now Hello lines ([greetings](../commentary/tes4_export_redguard.md#greetings)). `redguard_merchants` 3/3 with a
greeting at every opening; 14 more people heard once each, the four pirates' generated lines among them.

## Open
- Potion of Leaping cut from 60 to 30 s (12-29, the user). Cases with several leaps, or a wait before one, drink right before each. `catacomb_rope_climb` to
  `tall_room_rope` pass and left fresh checkpoints; `caverns_ledges`, `gem_lava_pits`, `gem_lava_back`, `ruins_mine` and `observatory_gear` pass 1 of 1 each,
  played from `mwtest_tall_room_rope` with a `coc` to their cell. `great_hall_door_a` walked on past the door into the traps once: it now stops there.
- The [people who sit and act](../commentary/tes4_export_redguard.md#acts) (12-29): ten cases pass on the way (`tobias_greeting`, `lakene_bargain`, `prnell_flag`, `wave_flag`,
  `rollo_chest`, `lakene_password`, `basil_talk`, `vander_duel`, `basil_key`, `falicia_gremlin`). `hayle_avik`, `hayle_coyle`, `observatory_erasmo` and
  `saban_soulgem` passed later that day, on new saves. The three talks were opened by hand on a new game.
- **Nobody at rest clips** (12-29, USER: Avik's knee in the carpet, his pipe through him): all sixteen looked at close up in game, but Jaganvir, who
  was not in the guild at that visit. [Seats](../commentary/tes4_export_redguard.md#seated), [clips](../commentary/tes4_export_redguard.md#act-skin).
  Failed first: chairs moved back along the placed person's facing slid beside the table. Erasmo [rides his machine](../commentary/tes4_export_redguard.md#rides).
  `rollo_chest` passes with the chest moved 21 units.
- Prnell's telescope is bright green (12-29), not looked into.
- Checkpoints that crashed the test game (12-29, `SkyrimSE+0x1425cc7`, `+0x1422ec0`, `+0x9a882c`, the value 1 used as a pointer) REPLACED. They were the
  saves of 12-26, which hold scripts removed on 12-28 at 23:06 ([why](../commentary/tes4_export_redguard.md#own-events)). Every case from
  `tall_room_lever` to the ending was played again from the save of `tall_room_rope`, 141 of 141, and no load crashed.
- PLAYER BLOCKER (12-29) FIXED: the goblins' door (`caverns_kithral`) stayed shut after "Ubula", 2 of 2. A use that came while the door's script was
  in its poll was left to the next update, which a talk already open stopped; the use lapsed, and the answer had set `RGVarCVPASS2` to 0, so
  it could never open again. `TMRgSoup.OnUpdate` now takes the use first. 3/3, `gerrick_parrot` 1/1, proof `redguard_goblin_door`. Seen there, not
  looked into: the rising door carried Cyrus, who stood against it, 250 up, and he stayed there until he was moved.
- `flask_dug` (12-29) FIXED, the CASE: it waited to `hear` Cyrus say "What's this?", and since eef4aa8a (12-26 12:21, after its last pass) a test
  instance [silences Cyrus](../commentary/headless_testing.md#cyrus-is-silent), his scripts' lines too: they are shown as a message. The case now
  waits for the lid (70 degrees). It was the only Redguard case that hears a scripted line of his. 3/3.
- `ruins_back` (12-29) FIXED, the CASE: it used the scarab's outer door 017F1595, which 9c6e23cc (12-26 15:27, after its last pass) made a
  [hidden door](../commentary/tes4_export_redguard.md#walk-in-doors) its trigger opens. Cyrus now walks up to it, as `ruins_door` does. 3/3.
- `arrest_jail` (12-28, 12-29) FIXED, the CASE: `redguard_crime` left the opening by `coc`, so the docks' race menu could come up over the arrest.
  `redguard_crime`, `redguard_inn` and `redguard_merchants` now start with `--load mwtest_opening_character`: all 5, 4 and 6 pass, `arrest_jail` 3/3.
- `starstones` and `caverns_arrive` (12-29), chance, hardened: Cyrus ran a step past the first stone's spot (now placed, 3/3); the bridge's goblin
  knocked him off while the game saved (now fought first).
- `ngasta_amulet` GAME HUNG (12-29) FIXED, the CASE: 4 real runs and 11 of 16 replays. `ngasta_boat` ended as Cyrus came to the isle, where the boatman sails
  him in with his controls locked (blocks 80-96, flag 232), and the next case's `cow` took him off the moving boat. In the dump the player
  has no parent cell and no 3D: the main loop then skips the world's draw, and the job at 1.6.1170 0x6d2800 waits for good on the event only
  that draw sets (0x14cbcd4). The case rides to `RGFlagatisle` like the other two trips: 10/10. A player's own trip ends the ride (`KillMyTasks`)
  before `LoadWorld`. Ruled out: the frames of the arrival (`wait 30` still froze); `SetPosition` on a player with no 3D (left out in
  `redguard_motion.cpp`, froze 2 of 4, taken back out); the allocator (Engine Fixes is on, no allocator frame).
- Long steps (12-29): at 60 to 90 ms a held key moves Cyrus 50 to 110 units a step, so a hop to a small place misses. Hardened: `catacomb_rope_climb`
  (jumped over the block, 5 tries of 5), `ruins_mine` (a step back took him off the rock), `ruins_way_out` (ran through the exit's 300
  units unseen), `palace_dirigible` (off the wing; the hop from the scaffold is no longer played, he is placed on the wing), `palace_chimney`
  (tried again, 4/4), `great_hall_door_b` (both plates tried again, 5/5), `gem_first_ring` (back up at once, 5/5), `gem_entry` (2/2).
- `lava_ropes_back` (12-29) FIXED, the CASE: the ledge at the gate (CTPADRP, CTLEDG02) slides into the wall once Cyrus stands on it, as in Redguard, and the case
  left him standing: it passed only when a long leap reached the sill (z -48). He runs on now, and a missed rope is crossed again from the start.
- `ruins_door` (12-29) FIXED, the HARNESS: the door took him in before `steer` had ended, and it ran on at the outdoor point.
  [`steer` ends at a door](../commentary/headless_testing.md#steering-aims-every-frame) now.
- `ruins_scarab_door` (12-29) FIXED, the CASE: the foot he jumps onto is at x 6760 (top z 2022); from x 6811 he landed on its side. In line with it, and tried again.
- OPEN (12-29): Cyrus dies with no killer at two places. Under the great hall's floor (z -612; `great_hall_plates` placed him 16 over the floor and the
  engine set him below it; from z -440 he stands on it). And on the floor under the gem cave's first ring, about (12100, 2500, -635): he
  lands with full health and dies 1 or 2 ticks later, 5 of 5, no blade near. A player can fall there: not yet seen at normal speed. A fall's
  damage is not ruled out: under the hall he lay still a moment first, and whether the runtime's fall hook is on in Redguard was not checked.
  A replay of `ngasta_boat` also died once on the tick of its first `cow`.
- No checkpoint after `bell_tower_eyepiece` and `caverns_arrive` (12-29): both pass, the game refuses the save, each time, also after
  `wait 60`. Cause not looked for. Start `prnell_flag` and `caverns_mushroom` one case earlier (`--from bell_tower_eyepiece`, `--from caverns_arrive`).
- `ngasta_back` (12-29) FIXED: Cyrus left at sea at x -17572, 4 of 6 runs. Traced: after `LoadWorld` the isle's boatman went on in the same
  run, read flag 234 and fastened Cyrus to himself; when he did so last, the island's boat sailed without him. A script that sent the
  player away now stops ([slaves](../commentary/tes4_export_redguard.md#slaves)). 6/6, `ngasta_boat` 3/3. Failed first: stopping only the next `OnUpdate` (1 of 2).
- Sharks and tentacles under the breaking bridges (12-29) FIXED: the sea was 24 deep there ([shoals](../commentary/tes4_export_redguard.md#shoals)), and a sunken swimmer
  was out of reach ([distance](../commentary/tes4_export_redguard.md#swimmer-distance)). Dead in 5 to 12 s under C, D, F, G and H; B and E have none within 1,024.
- J'ffer's talk sometimes closes by itself at test speed (12-22: one tick after it opened in 3 of 8 talks, once just
  before his barter menu, which still opened, so `jffer_barter` failed its `bye` in 1 of 5 runs). In 2 of the 3 his
  greeting (`Say`, asked just before the talk) began 2-3 ticks after it opened; a line's voice file loads in real
  time, so at 20x the window is about 20 times play's. It did not come back on the same script: 0 of 14 talks, 0 of
  24 at varied waits. Yielding in `WalkTo` when a talk cuts a walk short had no measurable effect (reverted). Once
  in that session he fell through the floor at (340, -287) on a cell load (0 of 14 loads without talks).
  12-25: it is anyone's talk (Gerrick, Krisandra): the menu opens and the engine has no speaker one tick later (the
  runtime log's "conversation and menus over" with no "talked to the player" before it), 5 of 171 talks at 26x, one of
  them with Oblivion's greetings still on. RULED OUT by doing each to an open talk: turning the speaker (0 of 16), a `Say`
  just before or after it opens (0 of 32), Cyrus stepping up by `moveto`. Cause open; not seen at normal speed, nor
  looked for there. The merchant cases press use again.
- NEEDS CLIMBING, narrowed (12-22): of the two spots listed 12-18, only the right rune's ring (0730) is real: its top is
  z -502, 255 above the trench (not 140). A Potion or Ring of Leaping (Falicia sells both) at 5 times gets the
  player up; 3.5 and 4 times did not. The "210 step past door B" (0710) does not exist: the floor is level at z -496
  and the player walks through to x -8832 with Auto-Move.
- 🔴 PLAYER BLOCKER (rg-137..161, 12-18): the lava room's (N) first jump is past a Skyrim running jump. The small
  ledge CTLEDG02 ends at x -9720 at its placed (extended) location; rope 6 hangs at x -10042, 322 on. Measured with
  the frame-exact trigger: caught only when Jump went down at x -9693..-9699 (4/4; every press past -9706 missed,
  4/4), and every catch takes the rope at its very end (448 below its top, the hold clamped to its length). rg-3's
  hand-proven leap from rope 6 to 7 also landed at the end (487 of 512). So Cyrus's reach in the conversion
  (Skyrim's jump, fJumpHeightMin 76, run ~375 units/s; our hands 120 over the feet; catch within 80 of the line)
  is short of what Redguard's levels were built for. The constants are ours, not Redguard data (none found): a
  fix needs Redguard's own jump/run/reach numbers (its exe) or the user's call. Case `lava_ropes` (0725) carries
  the measurements and waits on it.
- 🔴 COLLISION (rg-113, 12-18): catacomb rat 05CC52CB dropped through RGCATACOMB's cell floor at about (-5584, 2094),
  on the stepped floor west of the block (steps -528 / -504 / -480, 24 high; `floor_points` finds no hole). First
  time in ~10 runs through the cell. Not looked at: seams between step collision pieces, or the rat's controller on a
  24-unit riser.
- 🔴 ENGINE (rg-104..108, 12-18): the right rune's three CTBLADE1 claws (L) drift out of step. Same code, same start
  (EntryPoint 1): Redguard ran every script each frame, so they show and hide together with a 1.8 s gap; ours poll
  each on its own interval, and one of the three shows every ~0.5 s. The rune's pickup holds Cyrus on the ring (where
  the claws sweep; traced: feet -566, claw -566, 69 from its pivot) for 0.9 s, so he dies (adjustHealth -1000 kill).
  `rune_two_lines` (0730) fails on it; it sits after the center path, which does not need it.
- NAVMESH (rg-78, rg-84, rg-85; FIXED 12-28 with pins, generator untouched): RGCATACOMB's round room D had no mesh on
  its north and south stairs, and Redguard's script-swung doors are baked shut, so each cut the mesh in two. Pins now
  carry both flights and every scripted door that had mesh on both sides. Pieces: RGCATACOMB 30 -> 21, RGDRINT 18 -> 16,
  RGPALACE 12 -> 10. Case `features/redguard_catacomb_walks.tes4test` (`north_stairs`, `south_stairs`,
  `great_hall_door`) 3 of 3; proof `redguard_navmesh`. The observatory and palace doors are checked on the mesh only.
  A shut door does not cut the mesh, so an NPC may walk up to one. Still open: DR_DORC at (-3671, -5276) and DR_DORE
  have mesh on one side only.
- NAVMESH (12-28, FIXED with pins): the opening's boarders wandered instead of fighting; both ships' decks are pinned, apart
  ([ship decks](../commentary/tes4_export_redguard.md#ship-decks)). `opening_pirates` 3/3 from its checkpoint; proof
  `redguard_ship_navmesh`. FAILED ATTEMPT: pinned points as flood seeds meshed the sea bed in 5 cells.
- PLAYER BLOCKER (12-28, FIXED): the rack gate CTRAKDOR (-2746, 2031) swung open on screen but its collision stayed
  shut: its base also stands unmoved elsewhere, so it stayed a STAT. The cases placed Cyrus past it, which hid this.
  Such placements get a movable twin ([twin](../commentary/asset_convert_collision.md#moved-twin)): 15 bases, 221
  placements, two of the observatory's doors among them.
- 🔴 PLAYER BLOCKER (rg-29, measured on the kept game): a conversation the SPEAKER starts (its own code reaches
  `PlayerLineUp`, N'Gasta block 31) runs as silent soup code beside Skyrim's dialogue. Its lines are
  `Line(-1, "")` no-ops, its `menuProc` is `S_None`, and `menuSelection` stays -1. After Cyrus's conversation
  (amulet 1, log 48130) N'Gasta's script loops in its menu (pc0 196..275) and never reaches block 1030's
  `lockoutPlayer(0)`: `bActivationDisabled` stays true, so a player can activate nothing. The lockout also keeps a
  player from opening the talk at all; only the harness's activation gets past it. `0300`/`0400` pass by that
  bypass. 12-18 BUILT (user: "automated testing run", go): line-up = `S_Converse` (force greet through
  `TES4ForceGreets`), per-menu `RGPick<actor><menu>` globals set by the topics, `S_TalkMenu` follows them, and
  responses' gives/attacks/loads are not repeated in the code ([speaker starts](../commentary/tes4_export_redguard.md#speaker-starts)).
  Case `ngasta_amulet` now waits for his greeting, then expects him hidden and one amulet.
- Scripts of other places keep ticking (rg-39 `dps` in RGCATACOMB: island SHARK/SEAGULL, TAVERN DREEKIUS, PALACE
  DRAM in `MoveTo3`/`Tick`), and the VM still dumps suspended stacks. Redguard runs only the loaded map's scripts.
  Not looked at beyond the distance fix.
- RGNECRTOWR navmesh: native `door_reach` flood ran >60 s alone (imports 09:29 and 09:44: 363 s; 10:24 on: 10 s,
  all 102 geometry-cache hits). Cause not found; watch the next import's navmesh time.
- 10 voiced lines lose their `.fuz` in a fresh `output/Redguard.esm` (2026-12-17): the sound stage organises
  4,292 voice files, then `prune_stale_voice_files` deletes 10 as not intended (e.g. `rgmariahcwr_00e8696f_1`,
  whose INFO still has response 1; `rgkrisandlinekl_00b5bc31_1` while `_2`/`_3` stay). Older archives still
  carried them. Cause not looked at.
- Props that never collide in Redguard still collide here (2026-12-17). Redguard admits an object as a
  collision candidate only while attribute 55 is 0. RAAT starts it at 1 on about 100 objects: pickups (`XHEALTH`,
  `XMONEY`), levers, locks, dials, runes, pipes, `WATRFALL`, `SHARK`, `TENTACLE`, `OB_PLT07`. Only the three
  NECRISLE skeletons clear it again; 45 scripts set it at run time (dying actors, `CV_CAGEW`, `NCWHEEL`, `PI_PIG00`).
  A non-solid ACTI still needs a pick-only volume (layer-15 phantom, like the door slabs), or levers stop being
  clickable. Check `OB_PLT07` (a platform) before changing it.
