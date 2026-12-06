# Fallout 3 / New Vegas quest-run worklog (2026-11-26 ..)

Companion to [oblivion_quest_runs.md](oblivion_quest_runs.md): the same `.tes4test` runner and every standing rule
there and in [mwscript_full_runs.md](mwscript_full_runs.md). Scope (user, 11-26): the first quest of each game --
Fallout 3 through leaving Vault 101 (CG00 birth .. CG04 Escape!), New Vegas through Doc Mitchell's house (VCG01).
When a case meets a conversion bug, look first at how the ThyMrMan fork (`ThyMrMan/tes4skyrim`, branch `standalone`)
fixed it; port the fix when it is a good decision, else write our own.

## Case rules for Fallout
- USER (12-05): a Fallout case MAY teleport the player with a follower along (`moveto` / placement instead of one
  `walk`). The "never move with a follower" rule exists to test generated navmesh; Fallout's navmesh is authored,
  not generated, so the walk proves nothing about our conversion.

## Launch
- New Vegas: `test_instance build --mod FalloutNV.esm --mod TESGameSelect`, then `questtest --cases
  tes_runtime/tes/testdata/quests/falloutnv_main --new-game 6 --fast --checkpoints --stop-on-fail` (button = game id:
  6 Mojave). Button 1 ran Skyrim's Helgen opening.
- Fallout 3: `convert.py -f Fallout3.esm --data-dir "<Steam>/Fallout 3 goty/Data"` (Fallout3.esm has no `homes`
  entry; the New Vegas folder holds TTW's copy). Instance: `--mod Fallout3.esm --mod TESGameSelect`, `--new-game 7`
  (Capital Wasteland, ported from the fork's `082005a7f`). Cases: `tes_runtime/tes/testdata/quests/fallout3_main`.
- Re-run `test_instance build` after rebuilding TESGameSelect: run 4 ran the new selector scripts against the
  instance's old plugin copy and button 6 started Skyrim.
- New Vegas's New Game plays `FNVIntro.bik` (353 MB in this install, ~5 min real time) and two logos; the harness
  waits through a movie ([a movie is not a hang](../commentary/headless_testing.md#a-movie-is-not-a-hang)).
- FalloutNV.esm starts the four pre-order pack quests (Start Game Enabled in FalloutNV.esm itself); each shows its
  "<Pack> items added" box once, beside the selector's prompt and in any order. The harness's New Game answer
  clicks the game on each box until the selector records it, then OK on the rest (`test_instance.answer_selector`),
  and waits through the intro movie that follows the choice.

## Run ledger
| Run | Game / from | Result | Stop |
|---|---|---|---|
| nv1 | FNV new game, button 1 | 0 | Skyrim's opening ran: button index is the game id |
| nv2 | FNV new game, button 6 | 0 | "GAME HUNG": main thread in Game.PlayBink (FNVIntro.bik) -> HARNESS: `playing_movie` |
| nv3 | FNV new game | 0 | same hang check (before the harness fix) |
| nv4 | FNV new game | 0 | Skyrim opening: instance not rebuilt after the TESGameSelect rebuild |
| nv5 | FNV new game | 2 | vcg01_wake, vcg01_reflectron PASS (pack boxes, intro movie, Doc's VCG01Intro chain, race menu -> 40) |
| nv6 | vcg01_vigor_tester | 0 | AI `walk` 580 units never started (player standing, controls on) -> CASE: place 250 short, walk through |
| fo3-1 | FO3 new game, button 7 | 0 | CG00 stuck at 10, nothing said. CONVERSION: GetIsVoiceType kept the source VTYP FormID -> fixed (below) |
| nv7 | vcg01_vigor_tester (placed) | 0 | player never moves from the placement, path asked every 10 s: the output has NO NAVM at all -> CONVERSION (below) |
| fo3-2 | FO3 new game (voice fix v1) | 0 | identical: the first voice fix keyed the map on the remapped id and looked up the raw one; fixed |
| fo3-3 | FO3 new game (voice fix) | 1 | Dad speaks, 10 -> 20+; stop CG00 22: Mom silent -- an injected GetIsID OR chain left her out -> CONVERSION: audience rule ported from the fork |
| fo3-4..6 | FO3 new game / cg01 | 3 | cg00_birth, cg00_gene_projection, cg00_mom PASS (CG00 COMPLETE). cg01_walk_to_dad: CASE, the Dad trigger is a SPHERE (XPRM 2, r 69) and `walk` stops 128 short -> place south of it, walk a line through it |
| fo3-7 | cg01_walk_to_dad | 0 | 12 reached, stuck at 14: 16 is CG01DadCloseGate's OnEnd section script `setstage CG01 16`, which the export dropped -> CONVERSION: package sections (below) |
| nv8..11 | FNV new game | 0 | HARNESS: the pre-order pack boxes open beside the selector prompt and took the game click (Skyrim started); a settle delay did NOT help (theory wrong, reverted) -> `answer_selector`; then its first read raised E_INTERNAL -> tolerant |
| nv12 | FNV new game | 0 | HARNESS: the game choice went through, then FNVIntro.bik froze the game and the selector read timed out -> the answer waits out a movie |
| nv13 | FNV new game | 2 | wake, reflectron PASS; vigor tester: walk now reaches the trigger (60) thanks to the navmesh fix. CASE: `IsObjectiveDisplayed` is not a Skyrim console name -> `GetObjectiveDisplayed` (live: displayed, the tester then ran 65 .. 80 at once) |
| nv14 | vcg01_vigor_tester onward | 1 | vigor tester PASS. Psych test: Doc repeated statement 2 for every "No opinion." -- HARNESS: during his answer the engine still lists the previous five answers, all with the same texts, and `ask` clicked the old one at once -> TES4 `ask` waits for the list to be rebuilt after its click (test_game.cpp `ListNotRebuilt`, logs the ticks) |
| nv15 | vcg01_psych_test onward | 1 | psych test PASS (ask waits for the rebuilt list). Farewell: a placement at 2303 1850 was off the walkable mesh, the walk never started -> CASE: follow Doc to the door, then walk through the trigger |
| nv16 | vcg01_farewell | 0 | 115 reached (follow works); Doc silent, procedure -1. CONVERSION: his VCG01DocMitchellFarewellDialogueStart is a FNV Dialogue package (type 15), which had no handler and sandboxed -> ForceGreet (below) |
| nv17 | vcg01_farewell | 0 | Doc walks up and greets -- with the wrong line ("relaxed for this next test", gated on objective 40 not completed). CONVERSION: objective conditions were dropped -> mirror globals (below) |
| fo3-8 | cg01_walk_to_dad | 0 | the gate package's OnEnd fragment is bound now, but Dad stood on it 3600 ticks with the toddler beside him; stage 20 seconds after the player was moved away -> CASE: the toddler steps aside |
| fo3-9..12 | cg01 | 1-2 | AI walks out of the playpen never start; a placement first put the toddler OUTSIDE the playpen (its walk to the crib-exit trigger went round it); the trigger box is 241 x 24 full size, so aim the walk through its middle. Measured live: stepping through it sets 40 at y -5650 |
| fo3-13 | cg01_walk_to_dad onward | 2 | walk_to_dad, leave_playpen PASS. follow_dad: stuck at 72, Dad's doTalk 0. CONVERSION: FO3 Begin scripts ran at the line's END ("Listen, kiddo" Begin `doTalk 0` overwrote stage 16's `doTalk 1`, so "You just stay here" stayed unsaid until 72 and cleared doTalk again) -> Begin scripts run at the start (below) |
| nv18 | vcg01_psych_test onward (follow-ups) | 0 | the follow-ups play (Doc goes on "These are yours" -> Pip-Boy -> vault suit), but in the PSYCH TEST: the Blocking lead topic held only the farewell greeting, so it outranked the stage-80 greeting -> the lead copy holds every greeting line in order |
| nv19 | vcg01_psych_test onward | 1 | psych test PASS. Farewell: the vault-suit line offers "Thanks for patching me up, Doc." / "You shouldn't have gone through my stuff." first -> CASE answers it |
| nv20 | vcg01_farewell | **1** | 🟢 PASS: "Don't mention it" -> Sunny Smiles -> Casual/Hardcore box -> 200. Every Doc Mitchell case has passed; a full new-game run is still owed |
| fo3-15 | cg02_party (draft) | 0 | stuck at 10: Dad's "Enjoy your party!" (sets 12) is a Dialogue package of the Say To kind, which sandboxed -> Say template (below) |
| fo3-16 | cg02_party | 0 | Dad's line + 12 now. HARNESS: Amata's force greet has choices; the exit hold kept it open and `talk` to Mrs. Palmer sent Goodbye forever (6,771 refusals) -> `talk` fails after kHeldTicks; CASE answers Amata's present (21) |
| fo3-17 | cg02_party onward | 1 | 🟢 cg02_party PASS. cg02_intercom: Dad repeats "Jonas?" (36), Jonas's intercom line never -- the fork's measured pre-fix state: an NPC conversation package is a Skyrim scene, and the intercom is a talking activator (below, in progress) |
| fo3-18..25 | cg02_party / cg02_intercom | 0-1 | CONVERSION x4, each below: the intercom chain walk saw no chain (FO3 Run On field unread); 86,953 "Action ref cannot be None" from Protectrons (bare Activate on an empty last activator); Butch's sweetroll line repeated forever (a package-only topic voted ENGINE_TARGET); Dad never walked to the range (placed player conversation). CASE: Butch's sweetroll and Amata's question force greets hold the conversation (and the checkpoint save) until answered; Dad's intercom greeting is a goodbye line -> `activate` |
| fo3-26 | cg02_party onward | 3 | 🟢 cg02_party (checkpoint saved), cg02_intercom, cg02_jonas PASS. Stop cg02_bb_gun: Dad stood on an engine MovementBlocked package at the top of the reactor ramp (1432 -12508 z 7808), right above the range marker (z 7040). Watch from the cg02_jonas save with the player left behind: same spot. 🟢 CAUSE (conversion), measured live: stage 42 runs `CG02ReactorStairDoor.Lock 100`; FO3's own navmesh reaches the range only through that door (cut it out: unreachable), so FO3's AI walked through the locked door; Skyrim's AI passes only a door it owns, planned a partial path to the nearest floor and stopped. Console unlock + resetai: Dad at the marker in 8 s (2.6 away). FIX: scripted-lock doors (below). Found on the way: Fallout lock level 100 was written Requires Key (below) |
| nv full 1 | FNV new game | 3 | wake, reflectron, vigor tester PASS (the wake checkpoint did not save). Stop vcg01_psych_test: the player activated the couch from 592 away and was never seated -> CASE: move to the couch first |
| nv full 1b | vcg01_psych_test onward | **2** | 🟢 psych test (85, 90) and farewell (200, VMQ01 10) PASS: with nv full 1, every Doc Mitchell case passed in sequence on this build |
| fo3-27 | cg02_bb_gun onward (import with scripted-lock doors + Fallout lock levels: FO3 98 REFRs changed, 0 added / removed) | 1 | 🟢 SCRIPTED-LOCK FIX WORKS: Dad walks through the locked stair door to the range and greets, 50 (before: bb_gun_before_run26.png (image deleted with temp/), after: bb_gun_after_run27.png (image deleted with temp/)). Stop cg02_targets, CASE: the `console` step sends its line untranslated, so the source FormIDs of the targets were invalid |
| fo3-28..30 | cg02_targets | 0, 0, 1 | HARNESS (tools/live/tes4_cases.py): `#<token>` goes to the console as written, so a case can name Skyrim's Firebolt (#0001C789; Fallout3.esm has its own REFR 0001C789) beside translated FO3 targets in a `run` line. CASE: `player.cast` needs its source argument (`left`; without it "Missing parameter Source" and no cast), and from the range counter (~900) the bolt never reaches the targets -> `approach` the first target; one explosion hits all three (targetCount 9). cg02_targets PASS |
| fo3-31, 32 | cg02_radroach | 0, 1 | CASE: stage 80 -> 90 needs JonasReady, DadReady AND PlayerReady = the player inside a CG02PlayerPictureTrigger (27 x 35 box at 1654 -12604) facing Jonas within 45 degrees (measured live: 80 -> 100 in ~13 s) -> placed there at heading 251. Then Dad's last line left a Dialogue Menu open and CG02SCRIPT's poll waits behind it (as FO3's GameMode did) -> `bye if open`. 🟢 CG02 COMPLETE (100) |
| fo3-33 | cg03_dad (first run of the draft) | 0 | 🛑 CONVERSION GAP, measured live: at CG03 6 Dad's CG03DadTalktoPlayer force greet and every activation only SPEAK his greeting ("Come on, pal. You're fine ...", GREETING 0001CE65, no choices) and no Dialogue Menu opens (IsTalking 1, not in dialogue state; same with controls re-enabled). Skyrim opens the menu only when the NPC has a player topic to offer; FO3 always opened it with a Goodbye button, and here Dad's GOODBYE line "Take care, son. Now, get out of here." (0001CE14 / 0001CE9E) is what sets 10. A player is stuck at CG03 6 too. Census of GOODBYE lines with a result script: FO3 28 of 861, FNV 5 of 274, Oblivion 22 of 1,144. Fix needs a design decision (put to the user) |
| nv full 2 | FNV new game (lock-fix import: 35 REFRs changed, 0 added / removed) | 4 | wake .. psych test PASS. Stop vcg01_farewell at 95. CASE (measured by the line log): the psych test's checkpoint save fell between 85 and the stage-95 SayTo VCG01DocTraitIntro ("Before I turn you loose ..."), which it cut off; Doc then gave his farewell greeting at 95 and nothing set 98. From the same build, psych test + farewell without a save between: PASS. -> the psych test case ends at 110, where Doc waits for the player |
| nv full 3 | FNV new game | **5 of 5** | 🟢 CLEAN FULL RUN: wake, reflectron, vigor tester, psych test, farewell (200, VMQ01 10). End: nv_full3_end.png (image deleted with temp/) |
| fo3-34 (11-27) | cg03_dad onward, goodbye-fallback import | 1 | 🟢 cg03_dad PASS (Dad's goodbye "Take care, son." after his menu-less greeting, stage 10; fix below). Stop cg03_tunnel_snakes at 20: the Amata/Butch scene said nothing |
| fo3-35..37 | cg03_dad / cg03_tunnel_snakes, Shared-Info import | 1 each | 🟢 cg03_tunnel_snakes PASS: all four scene lines play, 25, 30 (fix below). CASE: Butch's greeting lists "What's going on here?" first; the Overseer line is its choice. A one-off game exit loading an OLD-plugin mid-CG03 save did not repeat (3 of 3 loads on instance 2) |
| fo3-38..41 | cg03_goat | 0 | CASE x3 (drafted): answer Brotch ("Sure, I'm ready", 40/42) after hearing his greeting, sit at a desk (50), turn the test in to him at 70 (his job greeting's three answers set 80). CONVERSION x2 (below): the turn-in answers were hidden (inherited only the chaplain greeting's skillFirst == 1), and Fallout object types were read as Oblivion's (the students' "find furniture" was a sandbox, they hopped desks) |
| fo3-42..45 | cg03_goat | 0 | HARNESS: `run` lines take `when <condition>: <line>` (headless_testing.md#guarded-run-lines): the player sits at the one desk left free. Stop at 55: everyone seated but AMATA. Measured (scratch watch case + live): she holds `CG03AmataSitInClass` in the classroom doorway with no procedure; `evp`, `resetai`, a free desk, a direct activation, disable/enable change nothing; stopping the package host quest frees her = her Tunnel Snakes scene never ended (fix below) |
| nv reg 1, 1b | FNV new game on the gate / object-type import | **5 of 5** | 🟢 wake, reflectron, vigor tester; psych test (CASE: `hear` Doc's first question before `ask`, the conversation came after the couch), farewell. FNV import vs the plugin before: 0 FormIDs moved; DLVW TES4View_01116B41 (CK-only view) gone; the rest of the diff is other sessions' uncommitted work |
| fo3-46..48 (11-27) | cg03_goat .. cg04_amata, then cg04_overseer_tunnel | pass, 0 | 🟢 G.O.A.T., leave class, CG04 to Amata PASS. Stop cg04_overseer_tunnel: the message-box terminal ran the wrong item ("Open Overseer's Tunnel" ran another item's script): `Message.Show` returns the VISIBLE button index, the item scripts were keyed by the full one. USER: build the real terminal UI |
| fo3-49 (11-27) | cg04_overseer_tunnel, terminal SCREEN (FalloutRuntime) | **1** | 🟢 the screen opens, conditions hide the right items, `pick Open Overseer's Tunnel` runs item 4's script, the desk and secret door open. Import: only the 350 terminal ACTIs change (VMAD), 0 FormIDs moved / added / removed. Proof shots 1440p: main (image deleted with temp/), sub-menu (image deleted with temp/), note (image deleted with temp/), result (image deleted with temp/) |
| fo3-50 (11-27) | cg04_vault_door, cg04_leave_vault | pass, 0, 0, **1** | 🟢 the vault door case passes on the terminal build. cg04_leave_vault, CASE x2: `Vault101ExitDoor` (REFR 00024657, locked 255 until stage 33, no XTEL) is an inner door; the way out is the cave load door `Vault101CaveDoorInterior` (00024720), whose script shows Fallout 3's own "Before you leave Vault 101 forever, you may revise your character" box -> `button 4` (Finished - Exit Vault 101). CG04 200: **the player leaves Vault 101** (shot (image deleted with temp/)). 🛑 But MQ01 never starts (stage 0, not running): stage 200's `setstage MQ01 10` fails with "FALLOUT3_MQ01Script ... invalid object" -- on a fresh new game MQ01Script does not link: its property MQ01SarahREF's type FALLOUT3_MQ01SarahLyonsSCRIPT -> MQ11Script -> MQ11LDPrimeSCRIPT, one of 15 FO3 scripts that fail to COMPILE. A missing script disables every script naming its type. Console `setstage MQ01 10` works |
| fo3-51 (11-27) | compile fixes; new games | see text | 🟢 all 15 compile (script_convert.md#fallout3-compile-failures); a fresh game has 0 link errors and MQ01's scripts load. A save made before the fix keeps MQ01Script dead (cg04_leave_vault from its old checkpoint: MQ01 0). New-game run 1: cg00_birth "no MessageBox opened" -- HARNESS: `answer_selector` OK'd every box for 5 quiet seconds after the choice and answered CG00's "Boy / Girl" (2 buttons) itself; it now clicks only one-button boxes after the choice (`box_buttons`) and stops at a box with a choice (headless_testing.md#new-game-click); cg00_birth PASS. Run 2: cg01_walk_to_dad "never reached" -- CASE, 1 in 2 (A/B of plugin copies first read as an import regression: wrong, the same copy failed and passed): the toddler pressed against Dad inside the trigger sphere 22 short of the walk's arrival radius, then Dad closed the gate; aim point moved back along the same line (arrives inside the sphere): 3/3 |
| fo3-52 (11-27) | NEW GAME | 6 | CG00 x3, CG01 x3 PASS. Stop cg02_party (replay from its checkpoint: same): Amata never force-greets. MEASURED: she runs CG02AmataWaitForCake (9th in her list), not CG02AmataGreetPlayerBeginning (2nd: gate global 0, CG02 >= 10, GetTalkedToPC == 0), because GetTalkedToPC is already 1: her ambient HELLO "Wow, the Pip-Boy really makes you look all grown up." (INFO 000954E9, topic HELLO) reached the player first. Skyrim's GetTalkedToPC counts any line spoken to the player (CK wiki). In the 7 passing runs her force greet opened at tick ~61-64, before any hello; both INFOs are byte-identical to the 02:51 plugin, so it is a race, lost 2 of 2 now. 🛑 OPEN: whether Fallout's GetTalkedToPC counts a hello (FNV decomp: a per-actor flag, setter not found). If it does not, the converted condition needs a "had a conversation with the player" reading |
| fo3-53 (11-27) | NEW GAME (behavior-flag import) | 14 | 🟢 CAUSE of fo3-52 (conversion): a FO3 PKDT's u16 at +6 = "Fallout Behavior Flags", bits 0-7 = Skyrim's interrupt flags; the exporter dropped it and force greets got vanilla's 0xFEFF (hellos on). `CG02AmataGreetPlayerBeginning` authors 0000, so Amata's hello cut in on her own walk-up. FIX: `PKDT.Behavior` exported; Fallout packages take the authored SPEECH bits (0xB3), combat bits unchanged (tes5_import_package.md#fallout-behavior-flags). Import: 0 FormIDs moved / gone / new, 1,185 PACKs changed (719 now allow hellos as authored, 171 force greets lose them). cg02_party PASS (force greet at stage 10, the Pip-Boy hello after it), all of CG02, cg03_dad, cg03_tunnel_snakes PASS. Stop cg03_goat: stage 60, `question` 0, no box -- Brotch's speech (`doTalk` -> `Say CG03BrotchSpeech`) never ran. 🟢 CAUSE (conversion): his HELLO "Yes?" (INFO 00030449, now allowed by his authored behavior flags 0xF5, as in FO3) was playing when stage 60's Say came; Skyrim drops a Say over a live line, so the SayToDone never came and `talking` stayed 1 (replay without the hello: all 10 questions). FIX: a poll's bare Say of a topic its script waits on with SayToDone is `TES4Polyfill.SayUntilBegun` (SayLine + up to 8 re-asks; script_convert.md#saytodone). Blast radius: Fallout3 54 scripts, FalloutNV 30, Oblivion and Nehrim 0 (only TES4Polyfill.psc); all four compile (15711 / 19431 / 16902 / 3518) |
| fo3-54 (11-27) | NEW GAME (SayUntilBegun scripts) | 10 | CG00-CG02 through cg02_bb_gun PASS. Stop cg02_targets 55 -> 60: CASE -- `approach 000304EB` put the player by the targets, a navmesh island of its own (Vault101d's seven NAVMs have no NVCI links but doors, in FO3 itself: temp/fallout_intro/range/nvci.py), so Dad's stage-55 SayTo package stood "movement blocked" (engine type 36); live, the player moved 280 from Dad -> 60 at once. From the photo spot the BB shots hit Dad (combat). Case now shoots from 1900 -12650 (Dad's island, east of him): 3/3 |
| fo3-55, 56 (11-27) | cg02_targets onward; cg03_leave_class onward | 5 + 5 | 🟢 cg02_targets, cg02_radroach, CG03 (G.O.A.T. with SayUntilBegun) PASS. Stop cg03_leave_class: CASE, CG03FreddieBrotchTrigger (0002B797) is 19 x 112 half-size and `walk` to its centre ended 96 short -> walk aims past it (4680 -8318): 3/3. fo3-56: cg03_leave_class, CG04 x4 PASS: **CG04 200, MQ01 10 running**. With fo3-54 every case passed in sequence from a new game |
| fo3-57 (11-27) | NEW GAME | **20 of 20** | ðŸŸ¢ FIRST CLEAN FULL RUN: CG00-CG04 in one session, CG04 200, MQ01 10 running |
| nv-1 (11-27) | NEW GAME (FalloutNV re-exported + imported with behavior flags: 0 FormIDs moved / gone / new, 1,210 PACKs changed; SayUntilBegun scripts) | 4 | ðŸŸ¢ vcg01_wake .. vcg01_psych_test PASS; vcg01_farewell reached VCG01 200 and failed only on `expect GetStage VMQ01 >= 10` read before stage 200's fragment got past its own `VCG01.Stop()` (live a moment later: VMQ01 10 running, VCG04 running). CASE: `until 600`. vcg01_farewell 3/3: **VCG01 COMPLETE, VMQ01 10** |
| fo3-58 (12-04) | ms11_lucas_greet (new case, from cg04_leave_vault), pre-fix build | 0 | USER REPORT reproduced: Lucas walks up, says "Well I'll be damned ...", and stands; no conversation (RunningPackage 05055471, not in dialogue). CAUSE (conversion): the hello is a `sayTo` in MS11LucasSayHelloTravel's OnBegin, and LucasSimmsScript's topic-less SayToDone (clears `talking`, `evp`) was hooked only to topics his own script names, so MS11LucasForceGreet (`talking <= 0`) never ran. FIX: topic-less SayToDone hooks every script-driven topic (below) |
| fo3-59 (12-04) | ms11_lucas_greet, fixed scripts | 0 (case) | 🟢 the force greet opens unasked ("Name's Lucas Simms ...", DialogueMenu, MS11LucasForceGreet running); the case then failed on `bye` (the greeting holds Goodbye until a reply) -> CASE: `ask` the first reply. Found: the greeting picked is the BAD-KARMA variant -- Karma conditions are dropped (open below) |
| fo3-61 (12-04) | karma build (import + scripts + MorrowindRuntime); ms11_lucas_greet, ms11_gob_karma | 1, 0 | 🟢 Lucas now greets a karma-0 newcomer with the neutral line (`unsaid weird look about you`). Gob: 🛑 OPEN CONVERSION BUG, measured: his MQ01 HELLO "Looking for a drink?" (INFO 00099350) is said as the player arrives, Skyrim's GetTalkedToPC then reads 1, and his first-meeting GREETING "Hey smoothskin ..." (0008726D, GetTalkedToPC == 0) never comes: the menu lists only "I need a drink." / "Where did you come from?" (temp/saytodone_any/gob_menu.png). Same open question as fo3-52. Cromwell's donation, tried instead: mid-sermon he answers activation with "Hello, my Child." and no menu (case dropped: how FO3 first offers the Donate topics is not known). Karma runtime checked on the kept game by writing TES4Karma from the console as `TES4Karma.Mod` does: 0 -> 10 (notice "You've gained Karma!", karma_gain.png), -> -500, 5000 clamped to 1000 (log `karma: +5500 from scripts, -500 -> 1000`) |
| fo3-62 (12-04) | talked-to faction build (import + scripts + LegacyRuntime: GetTalkedToPC = GetInFaction TES4TalkedToPC, joined when Skyrim's Dialogue Menu closes; tes_runtime_dialogue.md#talked-to-the-player); ms11_gob_karma, cg02_party from their checkpoints | 0, 1 | 🟢 cg02_party PASS (Amata's force greet; the runtime logged each speaker joining the faction at close). Gob: activation now opens a conversation, but on his HELLO bark "S'matter? Never seen a Ghoul before?" (INFO 00099351, HELLO, no talked-to condition), not his GREETING "Hey smoothskin" (0008726D, GetTalkedToPC == 0, now valid); same menu as fo3-61 (temp/talked_to_pc/gob_before.png / gob_after.png). Reading, NOT proven: HELLO and GREETING both land on Skyrim's Hello channel; GREETING lines carry IsInDialogueWithPlayer == 1, HELLO lines nothing, so a bark can open a conversation, which Fallout / Oblivion never do. Proposed (not built): HELLO lines get IsInDialogueWithPlayer == 0 (vanilla: 11 of 5,287 HELO lines). Blast: Oblivion 1,893, FO3 2,338, FNV 1,074 lines |
| fo3-63 (12-04) | hello-gate import (every HELLO line IsInDialogueWithPlayer == 0, tes5_import_dialogue.md#problem-1-greeting-lines-are; esm_diff: only DIAL, 2,336 records) + talked-to faction; NEW GAME, every case | **all PASS** | 🟢 GOB FIXED: activation now opens on "Hey smoothskin" with its choices (temp/talked_to_pc/gob_after_fix.png vs gob_before.png), the ghoul chain, RewardKarma; ms11_gob_karma 3/3 from its checkpoint and in session. CASES updated (both assumed the old behavior): cg02_intercom -- Dad's CG02DadTellPlayerTimeToGo now delivers "Hey, that was Jonas on the intercom" by itself (his walk-up used to open on a bark, so the case activated him), and it can come in the load gap -> wait for stage 40 (3/3); ms11_gob_karma -- a full run arrives with 210 karma from the Vault, so the case hears Gob's answer instead of checking karma == 0 (3/3). Open item of this worklog ("GetTalkedToPC") CLOSED |
| fo3-64 (12-05) | notes build (NOTE -> BOOK on the holotape model, TES4HasNote<EditorID> flags, holotape scenes on TES4SpeakAs; import + scripts + sounds, [tes5_import_notes_falloutnv.md](../commentary/tes5_import_notes_falloutnv.md)); ms11_note_flag, ms11_holotape_plays | **3/3** from ms11_gob_karma | 🟢 Love Letter taken -> flag 1; dropped -> flag stays 1; AddItem twice -> one copy. Jaime's holotape: book shows the transcript (temp/fallout_notes/holotape_book.png); his line is said after the menu closes, and again on a second read (case reads twice; subtitle on screen:
temp/fallout_notes/holotape_line_on_screen.png -- under `--fast` a line's subtitle lasts ~0.5 s real time, so a
one-off `shot` misses it; a 0.5 s capture loop during the run caught it). CASES: a non-persistent placed ref (InternmentOrders 000C9414, outdoors) cannot be reached by `take`/`moveto` from another cell -> the flag case uses the persistent MS12LoveLetter (000291EB), the holotape case `coc`s to its cell first; a book menu pauses the game, so `close Book Menu` comes before `hear` |
| fo3-60 (12-04) | ms11_lucas_greet x3 from cg04_leave_vault | **3/3** | 🟢 hello -> force greet -> CASE answers both reply sets (MS11LucasGreet1a, 3a) -> "is there something I can help you with?" -> Goodbye |
| fo3 r1-r9 (12-05) | MQ01 cases (new: 0600_mq01_following) from ms11 | 1-2 | CONVERSION: Jericho and Walter listed no topics. Fallout's DIAL Top-level flag was not exported, so their topics were gated as unreachable (fix below). CASES: Jericho refuses as authored, so the case asks Moira; the caps base is `#0000000F`; the ambush trigger is reached by placement |
| fo3 r10-r15 (12-05) | mq01_city_ambush | 0 | Sarah Lyons's greeting (000228A0) plays but lists only her top-level topics. Theories tried and dropped: replies promoted to top-level topics (now not promoted, kept: it also mattered); a Begin write moved to End while still promoted (r11, r13); a Hello force greet drops choices, so a Blocking lead copy (r14, r15; REVERTED, it broke CG02 below) |
| fo3 r16 (12-05) | mq01_city_ambush, scratch copy of the plugin | **1** | 🟢 CAUSE measured: with ONLY her line's own `GetStage MQ01 < 60` loosened, the replies list. Skyrim rechecks the said line's conditions when it lists its choices, and her Begin script `setstage MQ01 60` had made them false. FIX: such a write waits for the line's End (below) |
| fo3 r17-r19 (12-05) | mq01 from the ambush | 2, 0, 3 | 🟢 ambush, checkpoint PASS. Schoolhouse: MQ01LD 75's trigger (MQ01LDstageTrig75, a TrigPlayerWall01 MESH, no XPRM) never fired: its box read as (-431602080, 29.66, 1.64) -- CONVERSION: early-BSVER Fallout meshes (below); after the mesh fix, schoolhouse, school plan, GNR battle PASS |
| fo3 v1-v4 (12-05) | cg02_party .. cg02_jonas, cg04_amata on instance 1 | 0, 0, 0, **4/4** | Regression check of the write move: cg02_party FAILED, Amata's force greet opened a silent conversation. A/B v2 (only her two packages pointed back at the plain Hello topic): she speaks. The Blocking lead copy for Fallout greetings with choices (r14) was the cause -> reverted. v4: all PASS |
| fo3 r20 (12-05) | mq01_city_ambush onward, reverted build | **9** | 🟢 **MQ01 COMPLETE** in one session (ambush .. three_dog, 150 -> MQ02), mq02_museum, mq02_dish PASS. CASE: Sarah's behemoth shouts are out of subtitle range; their own stages (112, 120) prove them. Stop mq02_relay: GAME EXITED after `player.moveto MQ02RelayWithoutDish` at the top of the Monument (no crash log) |
| fo3 r21-r26 (12-05) | mq02_relay, crash capture + A/Bs | 0, 0, -, 0, **1**, **1** | 🟢 CAUSE (conversion), measured: an access violation through a vtable whose low dword was 0x00004e21 (20001). It hit a MuseumTech02NEW sconce (r21, on leaving) and a rubble pile (r24, loading a save in the museum), the only such object in memory each time. The museum's Virgo II lander carries AddOnNodes 20000-20002. A/B on loose lander copies: 0-2 PASS (r25), 30000-30002 PASS (r26), 20000-20002 crash. Old trigger meshes (r22): still crash. FireSmall01 (index 1) is the one ADDN model with a BSFadeNode root; all 89 vanilla ones are BSMasterParticleSystem. FIX below |
| fo3 r27 (12-05) | mq02_relay onward, add-on root fix | 2 | 🟢 mq02_relay, mq02_three_dog PASS: **MQ02 COMPLETE**, no crash after the museum. Stop mq03_harkness: his gangplank force greet said "Is there a problem?" (DialogueRivetCity) instead of "Hold it right there." (MQ03) -> CONVERSION: greeting pool (below) |
| fo3 r28-r31 (12-05) | MQ03 | 1, 0, 1, 1 | 🟢 mq03_harkness (pool), mq03_doctor_li, mq03_project_purity PASS. CASES: Doctor Li knows the player on sight and offers her own replies; "You know my father?" has no choices, so the path goes back through her topics. The holotape is read in the world (Skyrim reads an inventory book only through its menu; EquipItem does not), then taken. Stop mq03_vault_112: the robobrain says nothing and activation opens nothing -> CONVERSION: creature voices (below) |
| fo3 r32-r36 (12-05) | mq03_vault_112, creature-voice build | 0 | 🟢 the robobrain greets ("Welcome to Vault 112, Resident!", 65) and gives the suit. CASE: OnEquipped never fires for a console or Papyrus equip (CK wiki), so the case stands in for VaultSuit112Script (SuitOn 1, 70). Stop: the pod shell never opens; OpenState stays 0 with every gate true (stage 70, suit equipped, PlayerPodTrigger 0) -> CONVERSION: IsAnimPlaying group (below). The mq03_project_purity checkpoint is NOT SAVED every run (the tape's scene still runs at the save) |
| fo3 r37 (12-05) | from mq03_project_purity, IsAnimPlaying-group build (scripts + LegacyRuntime) | 2 | 🟢 **mq03_vault_112 PASS: MQ03 COMPLETE** (pod opens, the player sits, MQ04Script moves them into Tranquility Lane: MQ03 200, MQ04 5). Stop mq04_enter: no resident walks up unasked in 3,600 ticks -> CASE: the player talks to George Neusbaum |
| fo3 r38-r45 (12-05) | MQ04 from the vault checkpoint | 0, 0, 0, 0, 0, 0, **1**, 0 | CASES: George's force greet fires once the player stands near him; a click while he walks up opens nothing (r40), so the case stands and waits, then hears and answers his follow-on greeting (open item: a Goodbye force-greet line). mq04_enter PASS (r44). Stop mq04_betty_game: Betty takes no conversation (open bug; `pace 1` tried in r45, wrong) |
| fo3 p1-p11 (12-05) | probes from mq04_enter on scratch copies | -- | Betty/Timmy diagnosis, see the open item: Harkness and Dithers talk; Betty, Timmy and George (plain talk) do not; race, voice type, voice flags, package flags ruled out by A/B |
| fo3 r46-r49 (12-05) | MQ04 failsafe route | 1, 0, 0, 0 | 🟢 mq04_dithers PASS. CASES: the failsafe objects are not persistent (`coc TLAbandonedHouse` first); the "terminal enabled" box is clicked by the harness itself; the documentation note fills the screen, so the player logs out and in. Stop: "Initiate" ran the script-less row -> CONVERSION: terminal script variables (below) |
| fo3 r50-r54 (12-05) | MQ04 failsafe onward, terminal-variable build | 2, 2, 1, 2, 1 | 🟢 mq04_failsafe (70), mq04_exit (Dad: "I came here to find you." .. "Okay, let's head for Rivet City."): **MQ04 COMPLETE**. mq05_rivet_city (Dad and Li's scene, 20), mq05_purity_arrival (25), mq05_clear_purity (bodyCount 14, 26), mq05_all_clear (27), mq05_where_to (30) PASS. CASE: the 14 Purity mutants are alive (the MQ03 case teleported past them), so the player clears them room by room (`kill` as the player's shots) |
| fo3 r55 (12-05) | mq05_pumps | 0 | The pump runs (DoOnce 2) and its intercom's `Say(Greeting)` fires, but "Great work on the pumps" (0001E859) is never said -> CONVERSION, open item "Scripted Say(GREETING)" |
| fo3 r56, r57 (12-05) | mq03_vault_112 on the object-graph build (runtime group change reverted; 186 graph meshes rebuilt) | 0, 2 | r56 never started: no mwtest_mq03_project_purity save (known). r57 from mq03_project_purity: project_purity, vault_112 PASS -- the pod opens on the graph's own `TES4IsAnimPlayingBackward`, 0 Papyrus errors (temp/fo3_mq/shots/pod_graph_after_r57.png). That shot showed the player SWIMMING in Tranquility Lane (USER spotted it) |
| fo3 r58 (12-05) | mq04_enter .. mq04_betty_rockwells, water-fix import (6,823 CELLs change, 0 FormIDs moved / added / removed) | **4** | CAUSE of "Betty and Timmy take no conversation": Tranquility Lane was flooded -- player and Betty `IsSwimming` 1 (before: temp/fo3_mq/shots/betty_full2.png, pod_graph_after_r57.png). FO3 FLT_MAX "default" cell water was written as z 0 (fix below). After: IsSwimming 0, Betty's game (15), Timmy cries (20), the Rockwells (25) (temp/fo3_mq/shots/betty_after_water_r58.png). CASE: the parked cases run, `approach` instead of `moveto` onto Betty |
| fo3 r59-r61 (12-05) | mq04_dithers .. mq05_where_to (water-fix build) | 1; 6; 2 | r59: CASE -- after Betty's tasks Dithers' talk ends on two replies ("Where did you say the Failsafe was?" / "Just leave me alone. I'm busy.", temp/fo3_mq/shots/r59_failsafe_fail.png), so the case takes the way out. r60: dithers, failsafe, exit (**MQ04 COMPLETE by the Betty route**), rivet_city, purity_arrival, clear_purity PASS; then GAME HUNG at `player.moveto MQ05ScientistExteriorWaitMarker` (open below). r61 replay from clear_purity: all_clear, where_to PASS (30) |
| fo3 r62-r64 (12-05) | mq05_all_clear .. on the scripted-greeting build | 3+1; 0; 3+1 | ðŸŸ¢ mq05_pumps PASS: the pump intercom says "Great work on the pumps" (40) -- the scripted Say(GREETING) fix (below). CASE: Dad's Say Once karma greeting ("I know there's a lot going on", karma >= 250) comes first, answered. HARNESS (r63): the radiation notice (+155 rads from the pump room's water, as in FO3) held the game while `talk` waited, which never dismissed a notice; `talk` now waits on a one-button notice like the other world steps (test_runner.cpp `WaitsOnMenu`). r64: fuses (50), fusebox (60), mainframe (65) PASS. Stop mq05_intercom: activating MQ05Intercom1 opened its menu with no greeting -- CONVERSION: activator greetings (below), measured on the kept game |
| fo3 r65 (12-05) | mq05_intercom onward, activator-gate import | 2 | 🟢 intercom (70), intake (75) PASS (temp/fo3_mq/shots/r65_mq05_75.png) |
| fo3 r66-r68 (12-05) | mq05_autumn | 0 | CONVERSION x3 (below): Autumn said his two opening lines and Dad never answered (the interrogation was planned "no cast": ColonelAutumn is placed twice); then the talk stopped after Dad's Goodbye-flagged line at ConvVar 10; then all 15 lines played and AutumnTrigger stayed 5 (Dad "Travel"-busy, `GetCurrentAIPackage != 6`) |
| fo3 r69-r71 (12-05) | mq05_autumn | 0, 0, **1** | Dad dies (AutumnTrigger 7). CASE: Li's force greet needs to see the player, who watches behind the control-room glass (GetDetected -8) -> the player goes down to her (temp/fo3_mq/shots/r70_li_greets.png). Also PLD2 trigger import (below). mq05_autumn PASS |
| fo3 r72-r75 (12-05) | mq05_taft_start | 0, 0, -, **1** | CASES: Li escorts the player at 80 (MQ05Stage80LiEscortPlayerToTunnel), so the case follows her and uses each door after her; her last line's choices hold the talk -> "Let's get moving. Follow me." HARNESS (r73, a 30-minute hang): `approach` of a trigger whose force greet opened a conversation with "someone else" pressed Goodbye forever against a line's choices -> the walk's own conversation ends the step; otherwise Goodbye is retried kHeldTicks and fails (test_runner.cpp `Approached`). taft_start PASS (85) |
| fo3 r76-r80 (12-05) | mq05_garza, mq05_citadel | 0, 0, 0, 0, **2** | CASES: a walk through Garza's wall phantom stalls in debris at x 9120 -> the player is placed in the wall; the greeting offers the lines' PROMPTS ("Why would we stop now?"), not the topic names. Theory DROPPED (one round, measured wrong): Li's first Garza talk ended in her GOODBYE "The Citadel is our only chance now" -- read as GarzaScript's `DoctorLiRef.EvaluatePackage` restarting her force greet; a polyfill deferral was built and reverted after console `evp` on her open conversation changed nothing. Real cause: the case's second `player.moveto MQ05GarzaMark` landed at the Goodbye's tick and took the player out of the talk -> the player stays in the wall. **MQ05 COMPLETE (200, MQ06 5)**: temp/fo3_mq/shots/r80_mq05_200.png |
| fo3 r81-r85 (12-05) | MQ05 regression on the final build (mq05_rivet_city ..) | 3; 0; 3; 0; 11 | CASE (r81): Zimmer's MS08GreetPlayer now triggers within its PLD2 radius (1000) and his pitch opened in the lab after Dad's talk, holding the next case's `bye`; in r82 he was busy bugging the scientists instead (a race), so the case leaves the lab at once after 20. r83, r84: GAME HUNG at the Project Purity load (open item below); r85 from mq05_all_clear: all_clear .. garza PASS (11 cases: pumps, fuses, fuse box, mainframe, intercom, intake, Autumn, Taft, Garza), then GAME HUNG at the Citadel load. With r80, every MQ05 case has passed on the final build; the Wasteland-load hang is open |

## Conversion fixes (this worklog's)
- **Gun graphs, classes without gaits** (fork `3f8d112ce`): FO3's third-person rifles have no walk clips; the
  creatures stage crashed in `loco_machine`. Ported ([asset_convert_falloutnv.md](../commentary/asset_convert_falloutnv.md#classes-without-gaits)).
- **TESGameSelect: Fallout 3 as game 7** (fork `082005a7f`): ported as is; no existing FormID moves (new GLOB 0x808,
  new MESG/travel variants above the existing block).
- **`begin SayToDone`** (fork `01162ca0d`): the block becomes a function the topic's INFO End fragments call
  ([script_convert.md](../commentary/script_convert.md#saytodone)). FO3 155 calls / 125 topics, FNV 133 / 123; FO3
  scripts 13,691 -> 14,605 compiled. Not yet confirmed in game.
- **PlayBink flags**: the skippable flag went to Skyrim's mute-audio slot and every movie was unskippable
  ([script_convert.md](../commentary/script_convert.md#playbink-flags)). Own fix (fork unchanged).
- **GetIsVoiceType** (fork has the same fix): the condition pointed at the source VTYP FormID; FO3 516 INFOs and FNV
  2,880 INFOs were dead ([tes5_import_conditions.md](../commentary/tes5_import_conditions.md#authored-voice-types)).
  Not yet confirmed in game.
- **No navmesh in any FO3/FNV build since 2026-11-15** (`0fe75bab`): the authored NAVMs joined `by_type['PGRD']` only
  inside the navmesh phase's shallow copy, so 0 of FNV's 4,771 were written
  ([tes4_export_falloutnv.md](../commentary/tes4_export_falloutnv.md#navmesh-join-on-the-real-index)). Own fix.
- **Audience of a line that names its voice type** (fork): an INFO that authors GetIsVoiceType gets no injected
  GetIsID chain ([tes5_import_conditions.md](../commentary/tes5_import_conditions.md#authored-voice-types)).
  Confirmed by fo3-4 (Mom speaks, CG00 passes).
- **Package section scripts** (fork `be001f2bc`, `85b0baf0a`, `01162ca0d`): POBA / POEA / POCA scripts and topics
  are exported and become package fragments; the fragment script also carries the completion latch / armed-faction
  disarm (57 of FO3's 472 section packages are Once Per Day), which the fork's version would have replaced
  ([export](../commentary/tes4_export_falloutnv.md#package-scripts), [fragments](../commentary/script_convert.md#package-fragments)).
  FO3: 472 of 472 fragments convert. Not yet confirmed in game.
- **FNV Dialogue packages** (type 15; fork `types_falloutnv`): a Conversation with the player is a ForceGreet waiting
  at the package's place ([tes5_import_package.md](../commentary/tes5_import_package.md#fallout-dialogue-packages));
  PKDD / PLD2 exported. Any other Dialogue package is Skyrim's Say (topic to its target; a Say To the player
  first walks within its distance; fork). Patrol / Guard / Use Weapon are not ported.
- **FNV follow-ups (TCFU)** (fork): a line's Follow Up list continues unasked through a hidden topic of shared copies;
  a quest greeting that leads on is copied whole into a Blocking topic its force greets open
  ([tes5_import_dialogue.md](../commentary/tes5_import_dialogue.md#fallout-follow-ups)). FNV: 1,107 follow-up topics,
  no FormID moved. Confirmed in game: nv20.
- **Package topics count as script-spoken** (fork): a section / Dialogue topic only a package names was dropped as
  NPC chatter (CG02IntercomConv, CG03DadConversation, CG04InterrogationScene ...)
  ([tes5_import_dialogue.md](../commentary/tes5_import_dialogue.md#fallout-package-topics)).
- **Conversation scenes + talking activators** (fork `85b0baf0a`, IN PROGRESS): NPC-to-NPC conversation packages play
  as Skyrim scenes; FO3/FNV TACTs are real voiced TACTs and speak as the actor SetTalkingActivatorActor names
  ([scenes](../commentary/tes5_import_dialogue.md#fallout-conversation-scenes),
  [talkers](../commentary/tes5_import_dialogue.md#fallout-talking-activators)). Not yet confirmed in game; the
  talker's voice files are not yet routed to its voice folder (the fork's third voice-map column is not ported).
- **Objective conditions** (fork design): GetObjectiveCompleted / Displayed tests read mirror globals the converted
  objective writes set ([tes5_import_conditions.md](../commentary/tes5_import_conditions.md#fallout-objective-conditions)).
- **FO3/FNV Begin scripts at the line's start** (fork): FO3 1,131 / FNV 2,755 lines move
  ([script_convert.md](../commentary/script_convert.md#fallout-begin-scripts)).
- **`MarkForDelete` in a fragment** got no subject (bare `Delete()`, 11 FNV package fragments failed); it now takes
  the implicit subject like `Delete` (object scripts unchanged).
- **Leading `.` = the implicit subject** (`.disable`, FO3 only: 3 sites) failed two package fragments and
  Vault106AmataHallSCRIPT ([script_convert.md](../commentary/script_convert.md#leading-dot-is-the-subject)).
- **Bare FO3/FNV function operands** (`GetIsLockBroken == 1`) were undefined identifiers; now an inert 0
  ([script_convert.md](../commentary/script_convert.md#unknown-commands-must-be-inert)). Fixes
  `CG04OverseerOfficeDoorSCRIPT`'s compile.

- **FO3/FNV CTDA Run On** (own): the 28-byte CTDA's Run On dword (1 = target) was unread by `_condition_tests`, so
  chain walks, origin gates and speaker audiences took target conditions for subject ones
  ([tes5_import_dialogue.md](../commentary/tes5_import_dialogue.md#fallout-run-on-target)).
- **Bare Activate on the last activator** (own): `GetActionRef`-style activators may be None; the call is guarded
  ([script_convert.md](../commentary/script_convert.md)). Oblivion: 5 scripts change.
- **Package-spoken topics keep their target** (own): a topic only a package names no longer votes for the engine
  target ([tes5_import_dialogue.md](../commentary/tes5_import_dialogue.md#package-spoken-topics-keep-their-target)).
- **Placed player conversation** (own): a Dialogue package at a reference triggers only within its radius + reach
  ([tes5_import_package.md](../commentary/tes5_import_package.md#placed-player-conversation)). FO3 100 / FNV 65 packages.
- **Terminals** (fork): FO3/FNV TERM menus become message pages + a TES4_Terminal script; activate parents and
  linked refs are exported ([tes4_export_falloutnv.md](../commentary/tes4_export_falloutnv.md#terminals),
  [script_convert.md](../commentary/script_convert.md#terminals)). FO3 350 / FNV 292 terminals.
- **Scripted-lock doors** (own): a door a script locks by name is owned to the plugin-origin faction so the AI keeps
  passing it, except a Fallout Requires Key lock ([tes5_import_actors.md](../commentary/tes5_import_actors.md#scripted-locks)).
  FO3 16 doors, FNV 6, Oblivion 99, Nehrim 23 (authored owners kept). Oblivion / Nehrim pick it up at their next import.
- **Fallout lock levels** (own): FO3/FNV write Requires Key as 255; their 100 is Very Hard, not a key lock
  ([tes5_import_world.md](../commentary/tes5_import_world.md#lock-levels)). FO3 90 / FNV 32 doors become pickable.
- **Goodbye after a menu-less greeting** (own): a greeting of a quest whose GOODBYE lines run a result says that
  Goodbye topic in its OnEnd when no Dialogue Menu opened
  ([tes5_import_dialogue.md](../commentary/tes5_import_dialogue.md#goodbye-after-a-menu-less-greeting)). FO3 165
  greetings / 9 quests, FNV 118 / 7, Oblivion 145 / 10. Confirmed fo3-34.
- **Scene originals in Shared Info** (own): a player topic a conversation scene copies keeps its FormID as
  `<edid>_Said`; its originals move to an IDAT topic so the copies resolve
  ([tes5_import_dialogue.md](../commentary/tes5_import_dialogue.md#scene-originals-are-shared-info)). FO3: +245
  records (one terminal page MESG moved by a hash collision, accepted by the user 11-27). Confirmed fo3-35.
- **Any revealer's gate** (own): a choice offered by several greetings inherits "any revealer's conditions hold"
  (shared conditions, then exact OR groups, at most 16), not the first greeting's
  ([tes5_import_quest.md](../commentary/tes5_import_quest.md#conditions-a-choice-target-inherits)). Changes:
  Oblivion 50 of 401 promoted choices (read: same meaning or the faithful wider one), FO3 103 of 419, Nehrim 4,
  FNV 70; FO3 import 130 INFOs, 0 FormIDs moved.
- **Fallout object types** (own): FO3/FNV package object types are their own enum
  ([tes5_import_package.md](../commentary/tes5_import_package.md#fallout-object-types)). FO3 31 PACKs change.
- **A conversation scene ends after its last line** (own): the speaker's hold ends in a closing phase
  ([tes5_import_dialogue.md](../commentary/tes5_import_dialogue.md#conversation-scene-ends-after-its-last-line)).
- **FO3's last 15 compile failures** (own): they disabled MQ01Script through the scripts naming their types, so the
  main quest never started on leaving the vault
  ([script_convert.md](../commentary/script_convert.md#fallout3-compile-failures)). FO3 15,711 / 15,711 compile;
  Oblivion, Nehrim, FNV: 0 scripts changed. Test tests/test_script_fallout_compile.py.
- **Topic-less SayToDone runs after any SayTo** (own): hooked to every script-driven topic, not just the topics its
  own script names ([script_convert.md](../commentary/script_convert.md#saytodone)). FO3 9 scripts (3,095 calls on
  331 topics, was 155 on 125), FNV 1 (737 on 605); every block only clears `talking` (Lucas's also `evp`). Scripts
  stage only: no record changes. Confirmed fo3-59.
- **Fallout Top-level topics** (own): the DIAL DATA Top-level flag is exported, and a Top-level topic is listed and
  never gated as unreachable ([tes5_import_dialogue.md](../commentary/tes5_import_dialogue.md#fallout-top-level-topics)).
  Confirmed fo3 r9 (Megaton).
- **Fallout greetings do not promote their choices** (own): the choice stays a TCLT on the greeting
  ([tes5_import_dialogue.md](../commentary/tes5_import_dialogue.md#fallout-greeting-choices)).
- **A Begin write that closes the line's own gate waits for its End** (own): Skyrim rechecks the said line's
  conditions when it lists its choices ([script_convert.md](../commentary/script_convert.md#own-gate-writes-wait-for-the-end)).
  FO3 5 stage sets + 29 variable writes. Confirmed fo3 r16 (A/B), r17, r20; CG02/CG04 unchanged (v4).
- **ADDN models get a master particle root** (own): an add-on model whose root is not a BSMasterParticleSystem
  gets one over it, so attaching it no longer corrupts the heap
  ([asset_convert_falloutnv.md](../commentary/asset_convert_falloutnv.md#addon-model-roots)). FO3 1 mesh, FNV 1
  (`effects/explosionfiresmall01.nif`, used by no other record).
- **A force greet opens the GREETING pool when another quest outranks its own** (own)
  ([tes5_import_package.md](../commentary/tes5_import_package.md#a-force-greet-opens-the-greeting-pool)). FO3: 8
  of 4,518 packages with a topic change (HarknessGreetPlayer, Charon's Underworld scene, FFEU17 Sydney, MS01 Red and
  Sticky, FollowersFawkesGreetPlayer, FollowersDogmeatFindRETURN, FFEU56). Confirmed fo3 r28. Oblivion, Nehrim and
  FNV change on their next import (not yet measured).
- **FO3/FNV creatures keep their authored voice type** (own): CREA VTCK exported; robot lines were gated on
  TES4MaleImperial and never said ([tes5_import_actors.md](../commentary/tes5_import_actors.md#fallout-creature-voices)).
- **Early-BSVER Fallout meshes** (own): 20.2.0.7 files with BSVER 14-33 (FO3/FNV: 28 each, the trigger meshes among
  them) read neither Havok variant and misaligned by 4 bytes
  ([asset_convert_falloutnv.md](../commentary/asset_convert_falloutnv.md#early-bsver-meshes)). Confirmed fo3 r19
  (MQ01LD 75's wall trigger fires).
- **`IsAnimPlaying <group>` asks only that group** (own): the converter dropped Fallout's group argument, so a mesh
  with a looping Idle always read as playing and Vault 112's pod never opened
  ([tes_runtime_anim.md](../commentary/tes_runtime_anim.md#named-group)). FO3 60 calls / 44 scripts, FNV 52 / 20,
  Oblivion and Nehrim 0. r37 confirmed it with the group answered in TESRuntime; USER (12-05): wrong layer, no
  runtime for this. Now each object graph declares `TES4IsAnimPlaying<sequence>` (BSIsActiveModifier) and the
  engine answers it ([object graphs](../commentary/asset_convert_animation.md#is-anim-playing-variables)); the
  runtime change is reverted. FO3: 186 graph meshes rebuilt.
- **FO3/FNV "default" cell water** (own): a CELL's FLT_MAX XCLW (= the worldspace's DNAM water, FNV 0x005471e0)
  was read through `get_float`, which maps FLT_MAX to 0.0, so the water sat at z 0: Tranquility Lane flooded 2,000
  deep (Betty / Timmy took no conversation, everyone swam) and the Wasteland lost its 10,500 river level
  ([tes5_import_world.md](../commentary/tes5_import_world.md#cell-water-default)). FO3 6,823 cells, FNV 29,680,
  Oblivion and Nehrim 0. The p1-p11 engine probes (can-talk, submerged check, bit 31) were the wrong path: the
  submerged probe read 0 while the actors swam. Confirmed fo3 r58.
- **A script's `Say Greeting` says its speaker's quest's greeting** (own): it bound the source GREETING topic, ONE
  quest's share after the per-quest split, and the lines' talked-to gate refused a scripted Say; now
  `TES4Greeting_<Quest>` (rebound after Phase 5) through `TES4Polyfill.SayGreeting`, which holds
  `TES4ScriptedGreeting` at 1 while the line is picked
  ([tes5_import_dialogue.md](../commentary/tes5_import_dialogue.md#scripted-greetings)). FO3 4 rebinds / 84 INFOs /
  +1 GLOB, FNV 25 rebinds, Oblivion 4, Nehrim 4; 0 FormIDs moved. Confirmed fo3 r62-r64 (pumps, fuse box,
  mainframe intercoms). A line only talking activators say has no talked-to gate (same section).
- **Terminal and talking-activator refs resolve their script variables** (own): TERM and TACT were missing from
  the scriptable base types, so `GetScriptVariable` on such a ref lost its variable name and read 0
  ([tes_runtime_terminals.md](../commentary/tes_runtime_terminals.md#sidecar)).
- **A package's GetIsReference test names its conversation runner** (own): a base placed twice (ColonelAutumn) was
  "no cast", so MQ05's interrogation had no scene
  ([tes5_import_dialogue.md](../commentary/tes5_import_dialogue.md#conversation-runner)). FO3 +2 scenes, 0 FormIDs
  moved. Confirmed fo3 r67.
- **A counted conversation goes on past a Goodbye line** (own): the still-current package reopens its topic, so a
  counted step with no next topic restarts it from the speaker (same section). FO3: only MQ05's two interrogation
  scenes change (+4 steps each, guard ConvVar < 15). Confirmed fo3 r68.
- **`GetCurrentAIPackage <type>` while in a scene** (own): the source gives both people in a conversation a Dialogue
  package, so an actor in a scene runs no package of its own
  ([script_convert.md](../commentary/script_convert.md#package-type-tests)). MQ05's death timer waited on Dad's
  Travel hold. Confirmed fo3 r69 (AutumnTrigger 7, Dad dies). Blast radius (every site read; each changes only
  while the actor is in a scene): FO3 11 sites / 3 scripts (Autumn, Forty, Bannon), Oblivion 9 / 5, Nehrim 8 / 6,
  FNV 9 / 8 (VMS18 white gloves, Vault 21 beds, VMS49 Max). All four plugins' scripts rebuilt and compile.
- **A Dialogue package's PLD2 is its trigger location** (own)
  ([tes5_import_package.md](../commentary/tes5_import_package.md#placed-player-conversation)). FO3 96 PACKs change.
  NOT separately proven in game: Li's MQ05 greeting also needed the player in her sight (r70).

## Open
- FalloutNV.esm and Fallout3.esm lose topic-unlock globals with the Top-level topic fix (FNV 41, FO3 13, all
  `TES4Unlock_*`): those topics are now top-level and need no unlock. No FormID moves; the records are gone.
  Put to the user before shipping.
- A force greet whose line is a Goodbye line does not end the conversation (fo3 r38-r41, George Neusbaum's
  MQ04GeorgeForceGreetPlayer, topic = the GREETING pool 018B4C1C): he says response 1 of "Hey there, sport!"
  (00025739, Goodbye, two responses) as he walks up, response 2 ("Say, you should go talk to Betty ...") is never
  said, and the Dialogue Menu then opens on a fresh greeting from the pool, "What can I do for you, sport?"
  (0002582F, three replies, which the exit hold keeps open). Fallout ends the conversation after a Goodbye line.
  Not diagnosed: how Skyrim treats a Goodbye line as a force greet's opening line.
- Tranquility Lane: `SetPCYoung 1` / `player.AgeRace -1` (MQ04Script) leave the player adult-sized.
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
- cg02_bb_gun fails on today's builds and on the pre-session plugin alike (A/B fo3 vault_ab_before/_dll): Dad walks
  back to CG02DadWaitOutsideDinerMarker. His force greet CG02DadGreetPlayerAtTargetRange (304E1) waits on
  TES4DialogueOpen == 0 while Jonas's conversation is open, and the next package takes over. Not diagnosed further.
- An NPC froze mid-fight with its gun out once in r7 (not repeated; another session says it is not theirs).
- `kf_decode.is_fallout_nif` still reads BSVER == 34 only. 700 FO3 KF files carry BSVER 21-33, so their Euler
  keys take Oblivion's sign. It is a separate copy of `collision_falloutnv.fallout_header`'s rule, left alone
  because that file has another session's uncommitted work in it.
- FalloutNV.esm was rebuilt for today's changes (export, import, scripts 19,352/19,352, sounds, the 28 meshes) but no
  FNV case was run on it.
- Karma is ported (fo3-61, [tes_runtime_karma.md](../commentary/tes_runtime_karma.md)); still missing: the engine's own
  karma for kills, theft and owned locks, and karma titles.
- Terminal screen (tes_runtime_terminals.md): the hacking minigame is not built (a locked terminal still opens by
  password note or Lockpicking); terminal sounds (UIHacking*) are not played; colors measured indoors only. (Add
  Note works since fo3-64: notes are books, [tes5_import_notes_falloutnv.md](../commentary/tes5_import_notes_falloutnv.md).)
- TESGameSelect: every save load logs ~770 Papyrus errors "File \"<plugin>\" does not exist or is not currently
  loaded" (601 for FalloutNV.esm in a Fallout 3 game): `TESGameSelectTravelPlayer.OnPlayerLoadGame` ->
  `TESGameSelectTravel.Sync` -> `HoldSelfStartingOpenings` -> `HoldQuest` -> `GetQuestFrom` -> `Game.GetFormFromFile`
  on games that are not installed. Not diagnosed past the stack.
- FO3 tutorial messages show unconverted string tokens ("To aim, &sUActnBlock;..."; bb_gun_after_run27.png).
- TESGameSelect (design, put to the user): a converted game's Start Game Enabled background quests run in EVERY new
  game, so FalloutNV.esm's pre-order pack quests hand out their items even in a Skyrim or Oblivion start.
- FNV VCG01: tag skills (`SetTagSkills`), traits (`ShowTraitMenu`), S.P.E.C.I.A.L. (`ShowLoveTesterMenuParams`) and
  the sex change are `;NE: TODO` no-ops; the quest moves on its timers without them. The fork has message-box
  versions in its character-rules work (not ported; outside this task's scope).
- FNV/FO3 image space modifiers (`*ISFX`) do not bind (`<nullptr form>`): the IMAD records are not converted.
- FO3 `Dispel StealthBoy` (MQ04, MQ09) is inert: a potion's effect has no Papyrus dispel.
- FO3 saves made before the compile fix keep MQ01Script dead (no instance in the save): only a new game starts MQ01.
- FNV REPCON Nightkin (05096C9F, 05096CA0, 05096CA1, 050CCFEE; REPCONSuperMutantNightkinSCRIPT) log "cannot speak a None
  topic info" several times a second (1,505 lines in nv-1); the script has no Say -- it re-runs `addspell
  StealthBoyInvisibilitySpell` and `ModActorValue sneak 100` every out-of-combat pass. Not diagnosed.
