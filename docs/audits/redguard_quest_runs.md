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
- **Nothing moves the player's view or plays an animation** (user, 2026-12-16). A case never waits on an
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
- **Instance build order**: `build --mod Redguard.esm` (TESGameSelect is added) or `--mod TESGameSelect --mod
  Redguard.esm`; both work since the load-order fix.

## Launch
- Build: `convert.py -f Redguard.esm` (export, import, scripts stages); install with
  `python -m tools.release.vortex_install Redguard.esm`.
- Instance: `test_instance build --mod Redguard.esm`, then `questtest --cases
  tes_runtime/tes/testdata/quests/redguard_main --new-game 7 --fast --checkpoints --stop-on-fail` (button 7 =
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
| Oblivion master (12-22) | tobias_greeting, tobias_iszara_temple, catacomb_prisoner, nidal_iszara_kithral, ngasta_amulet | 5 | PASS with the master, on checkpoints made without it. `catacomb_prisoner` runs `--from palace_audience`: its own 12-18 checkpoint crashes on load in `TMRgSoup.Tick`, whose code was rewritten 12-22 while the save holds it mid-run (Papyrus copies a broken array). HARNESS: a case's `00` id is always Redguard's own (`tes4_cases.index_plugin`) |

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

## Escape the Catacombs -- 🟡 IN PROGRESS (target: the ropes at point R)
`0600_catacomb_cell`: `catacomb_prisoner` (his topics, the rusty key, log 48090) 3/3, `catacomb_block` (the key used three times, the block falls under rope 2) 3/3; `catacomb_rope_climb` (jump to rope 2, climb, jump into hallway B) 3/3, `catacomb_rope_up` (rope 1 to the upper hallway C) 3/3; `catacomb_equipment` (E: CT_STUFF, flag 165, the sabre back) 3/3. `0700_great_hall`: `great_hall_plates` (pads 01+03 open door A), `great_hall_door_a` pass. `0710_center_door`: `great_hall_door_b` (pads 01+02, door B; ends in its doorway: the 210-high step past it needs a climbing mod such as SkyParkour since ledge climbing was removed, USER 12-18) pass. `0720_rope_five` (M: rope 5 up to the corridor to the lava room) pass. `0725_lava_ropes` (N: rope 6, pumping, rope 7) blocked (Open: jump reach). `0730_rune_right` fails (claw desync, Open).
UESP order: cell (prisoner, rusty key, stone block, climb the rope) -> hallways -> equipment room (E) -> Great Hall
buttons (F: 1 clears, 2+3 right, 3+4 center, 4+2 left) -> three runes (G right, M center, P left) -> rune door ->
ropes at R, swing to the balcony, lever at S -> exit V.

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
- Open: no potion was brewed in game; Vile's door not opened with the new items.

## Crime -- 🟢 Skyrim's: bounty, arrest, jail (`redguard_crime/`)
`drawn_weapon`, `assault_bounty`, `arrest_jail`, `serve_sentence` pass on the final build (12-22); `delivery_gate` and
`palace_audience` (the story cases with changed guards) still pass. What it is: [law](../commentary/tes4_export_redguard.md#law).
12-23: `arrest_jail` failed with Oblivion's Imperial arrest greeting in place of ours (its `Crime` quest outranked
`RGDialogue`); the crime talk is now its own quest `RGCrime`, priority 100, for the town guards' class.
Failed attempts: `SetCrimeGold` as the crime (no guard comes, nor in Whiterun); fists left up (guards fight on, as in
Whiterun), so `press 5 Ready Weapon` lowers them; Siona as the victim (the brawl knocks Cyrus off the pier), so it is Avik.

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
- 12-25, first run with Oblivion as a master: `gerrick_barter` failed, "I'd like to make a purchase." not listed but Oblivion's
  "What have you got for sale?" and "Rumors". Cause: the importer's fallback line at the end of Oblivion's Barter topic comes
  before every later plugin's line. Fix: PNAM order (`lead_barter`) and the No Rumors flag on Redguard's people.
  The same lines were mute too: a reply in a master's topic got no script property, voice file name or lips
  ([replies](../commentary/tes5_import_override.md#new-records-in-master-groups)). Krisandra and Gerrick 3/3, Falicia and J'ffer 2/2, `krisandra_lakene` 1/1.
- 12-25, seen in game: the player uses every station in the right pose; Skyrim's housecarls, left to sandbox, use the grindstone,
  workbench, anvil, smelter and campfire by themselves. None chose the enchanting table in 36 s. Redguard's own people never
  use one: their scripts place them. In the palace the guards must be calm first, as Skyrim allows no furniture in a fight.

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
- ðŸ”´ ENGINE (rg-104..108, 12-18): the right rune's three CTBLADE1 claws (L) drift out of step. Same code, same start
  (EntryPoint 1): Redguard ran every script each frame, so they show and hide together with a 1.8 s gap; ours poll
  each on its own interval, and one of the three shows every ~0.5 s. The rune's pickup holds Cyrus on the ring (where
  the claws sweep; traced: feet -566, claw -566, 69 from its pivot) for 0.9 s, so he dies (adjustHealth -1000 kill).
  `rune_two_lines` (0730) fails on it; it sits after the center path, which does not need it.
- ðŸ”´ NAVMESH (rg-78, 12-18): RGCATACOMB's circular room D and its north landing are separate NAVMs (`0x123d6b8` z
  266-480 with hallway C; `0x14d2a92` z 477-480 with the north hallway and E), with no edge link: the north stair
  flight (about (-3150, 3080) z 266 up to (-2850, 3240) z 480, bearing 48) carries no navmesh, and Redguard's own walk
  map stops at its top too. A `walk` from C to E ends at the dead-end door CTDOORC1 (-4803, 3474), the nearest point
  of C's mesh. Guards in D cannot follow a player up to E. Pictures: `temp/redguard_equipment/walk_wide.png`,
  `dnorth.png`. Needs a generator look (stairs between two floors) with the user in cellview. D's SOUTH flight (floor z 266 up to the rack gate CTRAKDOR at
  (-2746, 2031), the hall's mesh `0x1e313d4` starting past it at (-2800, 1800) z 395) is the same: no walk leaves D
  (rg-84). Cases place Cyrus at the top of each flight (timed presses hit the bent flight's walls, rg-81).
- ðŸ”´ NAVMESH (rg-85, 12-18): Redguard's scripted doors (statics that swing open by script, `ScriptMoved=1` in the
  export: the Great Hall's CTDOORAL/AR and the rest) are baked into the navmesh shut, so each splits it: past door A
  is NAVM `0x14ab3a0`, the hall `0x1e313d4`. No NPC paths through an opened one. PROPOSED (not built; a navmesh
  change for the user to review in cellview): generate without a script-moved door's collision and give its base
  Skyrim's Obstacle flag, as `RemovesItself` props are ([hidden objects](../commentary/tes4_export_redguard.md#hidden-objects)).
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
- Avik, Kotaro and the parrot reach a menu in plain flow: both topics and message boxes (rg-39 build).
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
