# Oblivion quest-run worklog (2026-11-11 ..), organized by quest

Companion to [mwscript_full_runs.md](mwscript_full_runs.md). **Every standing rule there applies here
unchanged** (user, 11-12: "follow all the same morrowind test rules"): fix-and-resume, 3 passes per changed
case, no route-forcing legs, place the player when no follower is along, `approach`-style placement instead of
waiting for an NPC, SetDisposition for persuasion, generic fixes only, no docs/tests before in-game confirmation.

## 🛑 Lessons specific to TES4 runs (read before touching a case)
- **The user has played by hand from chargen up to delivering Martin to Cloud Ruler Temple (end of MQ04), and
  no further** (user, 11-12). Up to there a failure is the CASE or the HARNESS first (user, 11-12, twice): don't
  reach for the converter until the case does what a player does. **From MQ05 on nothing is hand-verified and
  "it likely has more bugs than we have seen so far"**: treat a failure as a likely conversion bug, find its
  cause from the snapshot and the export, fix it generically, and never reshape the case to get past it.
- **Don't redo Morrowind's work.** Its runner solved timing, placement, dialogue and walking; look there first.
  🛑 User, 11-13 ("again"): a step Morrowind's cases have (`follow`, `defend`, ...) must work in every game's
  cases through the SAME code -- it is base Skyrim functionality. Never write a second implementation or a
  case-side stand-in (repeated `player.moveto`, a new hook): expose MorrowindRuntime's own call (an export taking
  runtime FormIDs, as `defend` / `pace` / `follow` do) and bind it in legacy/test_game.cpp.
- **Never place the player INSIDE a trigger box.** A moveto/setpos into one throws the player elsewhere in the
  cell (chargen cell trigger: landed on CGMarkerAmbushAGlenroy / Renote's marker, 2,600 away). Walk in, as the
  Morroblivion dock case does.
- **A walk "to" a trigger can stop short.** `walk` arrives within 128 on the ground plane; Oblivion's
  TrigZone02 box is 410 x 41 x 292 (bhkBoxShape 2.94/0.29/2.09 x 70), so walk to a floor point PAST it.
- **A topic's result script runs after the answer's last line**: check what it sets with `until`, not `expect`.
- **Skyrim lists a line's new topics only once the line is spoken**: `ask` now waits for its topic.
- **Ask after a greeting's LAST line**: a click between two lines of a multi-line greeting is lost (2r).
- **No case boundary near a greeting**: the harness's checkpoint save (even a failed one, while chargen holds the
  controls) closes an open or opening conversation (1w, 1x, 2b, 2d). Keep a force-greet, its topics and any menu
  re-greet in ONE case, with the boundary at a quiet moment (before a fight, after the last topic).
- **A force-greeter is walked up to, not teleported to**: a teleport into a Skyrim ForceGreet's range gave no
  greeting or lost the menu (1q, 1r, 1t, 1u); a short `walk <npc>` (his greeting ends it) works (1v).
- **Class/answer lines have variants**: `hear` the words they share -- and that NO EARLIER untaken line says
  ("rats and goblins" also matched the answer before the menu, 2i; use "any trouble").
- **Skyrim keeps the Dialogue Menu open under a TES4_Chargen.Ask menu** (2i).
- **Doors: check XLOC before routing through one.** Level 100 + no key = only a script opens it.
- **A case boundary must be a moment where the quest WAITS FOR THE PLAYER.** The game keeps running between a
  resumed save's load and the case's first step (at test pace a whole fight and force-greet fit there, 2g).
- **Saves fail while chargen has controls disabled** (`checkpoint ... NOT SAVED`): resume from the last case
  that saved, not the failed one.

## Launch
- Build: `test_instance --instance N build --mod Oblivion.esm --mod TESGameSelect` (without TESGameSelect there
  is no game picker: "no game selector prompt after New Game").
- New game: `questtest --cases tes_runtime/tes/testdata/quests/oblivion_main --new-game 1 --fast --checkpoints
  --stop-on-fail --timeout 3600` (button 1 = Cyrodiil). Resume: `--from <case>`; one case: `--from X --to X`.
- `--fast` already runs `tgm`; a case must not toggle it again.
- Live probes: `python -m tools.live.tes4_console --instance N` (`!cmd` raw, `@HEXREF cmd` at a ref, else TES4 names resolved).
- Fixed 11-12: the harness swapped console keywords that are also Oblivion EditorIDs (`z` -> 0517D41C, `player`
  -> 05000007): tes4_cases.CONSOLE_WORDS keeps player/x/y/z. A `run` line the engine rejects with a message
  (not "unknown command") does NOT fail the case -- check placements with an `expect`.
- A cross-cell `moveto` lands a few frames later: a `setpos` in the same `run` block is overridden. Put `wait`
  between them.

## Run ledger (one line per run; full detail in [oblivion_quest_runs_archive_1.md](oblivion_quest_runs_archive_1.md))
| Run | From | Result | Stop / cause / fix |
|---|---|---|---|
| 1 (11-11) | new game | 0 | no TESGameSelect in the build |
| 1, 1b | new game | 3, 3 | CASE: player placement; moveto into the cell trigger threw the player out |
| 1c-1e | step_into_cell | 2 | CASE: dialogue idle timer; `ask` before the topic was listed; `expect` before the result script ran |
| 1f | step_into_cell | 8 | stop ambush_b_trigger: Ambush A gate locked 100, no key (only a script opens it) |
| 1g-1m | ambush_b_trigger | 0 | walks stopping short of the thin trigger; cross-cell moveto + setpos race; `z` swapped for an EditorID (HARNESS fixed) |
| 1n-1p | ambush_b_trigger .. nine_question | 3, 1, 1 | both drops WORK; the Emperor barks "Come closer" (r400); 45 -> 50 never |
| -- | -- | -- | RUNNER MERGE (user 11-12): one shared runner, mwtest syntax; MW in-game 187/187 on it |
| 1q-1u | nine_question | 0-3 | teleport/approach into a force-greeter: no greeting or no conversation (later explained: 8a) |
| 1v | nine_question | 10 | `walk` to the Emperor WORKS; Ambush B, Emperor walk, Baurus topics PASS; stop: wrong class-line variant |
| 1w-2d | baurus_* | 0-2 | a checkpoint save between a force-greet and its topics closes it; stale saves cannot re-greet; topics flaky |
| 2e-2n | baurus_speech | 0 | 86/87 greetings: game ran on between load and first step (boundary moved to 68); 87 re-greet played inside the old goodbye dialogue |
| 2o-2t | baurus_speech | 0 | RUNNER FIX: Talked() takes an open conversation as is; 87 re-greet still stuck |
| -- | -- | -- | USER 11-12: no real-time cases (`pace 1` removed); early dialogue exit is a known soft-lock; keep running |
| 2v-3d | baurus_speech | 0 | 86 FIXED in the case (moveto CGMarkerJ2Baurus with the kill); 87 theories (pick too soon, goodbye close, re-greet timing, evp) all WRONG |
| 3e-3y | baurus_speech | 0 | 🛑 user: an intermittent test is not a test. 87 experiments: engine starts the greeting at dialogue end inside the old dialogue; all REVERTED |
| 3z | scratch | 1 | a greeting that starts only after the old menu is gone works |
| 4a-4c | baurus_speech | 1 x3 | 🟢 DIALOGUE GATE FIX (153 force-greet packages gated, 1 GLOB): 87 re-greet 3/3 |
| 4d-4i | baurus_speech .. mq03_savlian | 4, 0, 4, 6 | sewers, MQ02 PASS. HARNESS: coc/cow names kept (BY_NAME_COMMANDS); CASE: Chorrol dummy interiors -> `cow` |
| 4j-4u | ms48_* | 0-3 | CASE fixes for Menien, Sigil Keeper, goodbye greetings (`activate` + `until`). HARNESS: Approach turns the player to the NPC (3D fade blocked talk). Every draft passed once |
| 5a-5f | new game / walk_marker_f | 7, 16, 0 | step_into_cell .. emperor_in_cell merged. 🟢 CAUSE 50 -> 52: escort only while target within 1500 -> `_pick_escort` NPC radius 1,000,000 |
| 5g-5j | new game / walk_marker_g | 17, 10 | ESCORT FIX WORKS; CASE: wait for the Emperor at G before moving the player |
| 6a-6h | new game | 33, 2, 16, 12, 14, 14, 13, 4 | kill-count race (kills one at a time); road assassins; nine_question merges; renote 12 -> 13 first seen |
| 7a-7c | nine_question with `approach` | 0 x3 | Emperor's force-greet never fires for a teleported player (explained 8a) |
| -- | -- | -- | USER 11-12: stop iterating the harness around conversion bugs; fix shared converter causes |
| 8a, 8b | scratch approach | 0, 2 x3 | 🟢 CAUSE: approach teleported in the tick his menu opened (early-exit soft-lock). RUNNER: Approached() does not move with a conversation open |
| -- | -- | -- | USER 11-12: fix every reproducible bug, "solid like Morrowind"; Papyrus extensions in TESRuntime allowed |
| 9a | scratch | 2 x5 | 🟢 COUNT-RACE FIX: remote `set Owner.var to Owner.var + X` -> `Owner.TES4Add_var(X)` (cross_ref, assemble.remote_adders) |
| 10a, 11a | new game | 4, 15 | my regression: handoff surgery only knew `c = c + n` -> `_step_delta` reads both spellings |
| 11b-12d | walk_marker_f / renote | 0-5 | CASE: wait for the Emperor's position; renote 12 -> 13 intermittent (1 in 7) |
| 13a-13g | new game / scratch | 11, 2, 0-2 | CASE: kill tutorial rats; 🟢 early-exit SOFT-LOCK FIX works; HARNESS gap: `bye` with choices listed |
| 13i-13p | scratch early exit | 1 of 2 | stage-44 re-greet a coin flip: ToPlayerB marks itself done before SetDialogueWithPlayer |
| -- | -- | -- | USER 11-12: harness solid, intermittents fixed, new tests cheap |
| 14a-14c | scratch | 1 of 2 | HARNESS: fail_snapshot.py (state lines at failure); `bye` = CloseMenu callback + hide message |
| 16a-16d | scratch | pass x3 | 🟢 WIDER GATE: DialogueGateTick holds through menus + 15 quiet ticks -> re-greet 3/3. 16d: game never loaded (crash_capture `nostart_*`) |
| 17a-17d | new game | 4 | HARNESS: start_new_game waits, clicks once. 🟢 renote CAUSE: stage writes interleave with the handoff -> TES4Hold / TES4Release |
| 18a, 18b | new game / savlian | 26, 1 | Savlian game bug gone (choices now open); Ilend dies in his fight |
| 19a, 20a | ms48_gate_ilend | 0, 7 | HARNESS: `defend <ally>` ported (KillAttackersOf). ALL Kvatch PASS |
| 21a | NEW GAME | **34/34** | FIRST CLEAN FULL RUN |
| 21b, 22a-22d | new game / plaza | 31, 1 x3 | HARNESS: snapshot reads FormIDs in the failure message; bridge cancels unstarted tasks (+0x8d0a fault fixed); plugins copied not linked |
| -- | -- | -- | USER 11-12: keep cases drafted AHEAD of the run; whole main quest drafted (99 cases, 20 files); quest_brief, ask_chain_check |
| 23a-24c | mq04 / mq05 | 0-2 | CASE fixes (Eronor chain, Jauffre topics, Blades join, sit for Baurus). 🟢 lost OnEnd out of earshot -> pipeline._end_watch |
| 24d-24j | mq05 | 0-3 | Baurus falls out of the world in Luther Broad's (explained 28e). 🟢 Once-Per-Day completion -> packages/done_latch.py (112 latched) |
| 25a-25k | mq05_sewer_plan | 0 | LATCH WORKS. HARNESS: false hang check (game_answers); `follow` via Morrowind's exports; trail fill. Sewer stalls: several readings WRONG |
| -- | -- | -- | 🛑 USER 11-13: never hand over a plain render (route_pic interior lookup fixed); stuck patch in Sewers03 pinned by the user |
| -- | -- | -- | 🟢 layer-0 collision counts as pathing when massless (collision_extract, TESCOL11); user approved protected-cell changes at broken barrels (Oblivion + Nehrim) |
| 26a | new game | 33 | latched chargen works; stop chapel_martin: Ilend opens a conversation (explained 29b) |
| -- | -- | -- | 🛑 USER 11-13: never change shared runner values globally; follow back at 150/120, `fillTrail` off by default |
| -- | -- | -- | 🟢 OPENBLAS_NUM_THREADS=1 in every process (core limit_blas_threads): build memory exhaustion fixed |
| -- | -- | -- | Stair bridging in Sewers03: four generator trials, none clean; `flight_reach` applied then WITHDRAWN (gains + regressions = wrong idea) |
| 27a-27i | mq05_sewer_plan | 0 | duplicate frozen triangles (navmesh_frozen `_newest`); escort restarts only inside ~85 (follow 70/50); 🟢 Travel to furniture = sit (`_seat_travelled_to`) |
| -- | -- | -- | USER 11-13: whole-plugin navmesh rebuild needs no ask (be mindful) |
| 28a-28e | new game / mq05 | 33, 0, 7 | HARNESS: `talkingWith` hook; 🟢 UseItemAt at a seat = sit (`_sit_in`): Baurus no longer falls |
| -- | -- | -- | 🛑 USER 11-13: an intermittent miss is never written off |
| 28f-28m | mq05_sewer_plan | 0-7 | escort NEVER_WAIT; Sit template; 🟢 OnActivate that consumes activation re-evaluates the actor (assemble `user_rethinks`); pin apply v7 (`_welded`, `_dissolved`) |
| 29a, 29b | new game | 15, 33 | my regression: NEVER_WAIT on NPC escorts -> NPC_WAIT 512 |
| 29c-29e | chapel / camoran | 14, 0 | 🟢 TES4SetStage no longer restarts a stopped quest (quest_restart); 🟢 OR-ed sequence gate (`_or_run`) |
| 29f-29k | mq06 .. mq09 | 1-10 | 🟢 scripted activation of a door (ActivateScripted, Door-only); CASE fixes (Book Menu, level-up picks, shrine hour) |
| 29l-29o | mq09_shrine | 0-3 | 🟢 nameless DOOR gets a one-space FULL (items `_named`) |
| 29p-29v | mq12_council | 0-1 | 🟢 lifted stage guard uses GetStageDone; ConverseLine retries a dropped line (cause unmeasured) |
| 29w-30b | mq13 / mq14 | 3-5 | PrisonMarker nameless; 🟢 gate-flag doors capture the return gate (cross_ref.gate_scripts); CASE: mq14 entry merged into mq13_battle |
| 30c-30f | mq15_portal | 0 | 🟢 UseItemAt with a spell -> UseMagic; choice inherits greeting's GetInCell (narrowed to single revealer after a regression) |
| 31a-31f | new game / mq14 | 13, 31, 16, 12, 24, 0 | "script packages first" REVERTED (chargen regression); `_own_stop_last` WRONG, reverted; 🟢 poll pile-up measured |
| -- | -- | -- | USER 11-14: no decision needed on blockers -- correctness and faithfulness to Oblivion, polyfill or SKSE as needed |
| 32a | mq13_to_the_field | 4 | 🟢 POLL GUARD (assemble `_pass_guard`) fixes the VM pile-up; package hosts + armed forced packages built |
| 33a-33g | new game / mq05 | 5, 36, 0 | force-greet topic from host's source quest; HARNESS: RUN STALLED detection, reply deadlines, Approach across exterior cells; ONE host `TES4Packages` in list order |
| 34a-35_4 | new game / mq05 | 42, 5, 1-0 | HARNESS: open_menus retry; ramp-top pins (not the fix: actor 1.4 under the floor) |
| 36a-36g | mq05 .. mq15_portal | 20, 12, 5, 0, 2 | runtime looks actors up by FormID (pointer fix); 🟢 engine-form doors out of the navmesh (`is_engine_form`); UseItemAt at a disabled ref = Travel; HARNESS `Ref.var` judge |
| 36h-37e | mq15_grotto .. bands_off | 0-4 | CASE: inner grotto door holds the script; 🟢 Run On Target -> Run On Reference |
| 37f-37k | mq15_bands_off | 0-4 | 🟢 ForceGreet trigger radius 1,000,000 (slot names fixed); 🟢 OnUnequipped skipped when the item left (unequip_guard) |
| -- | -- | -- | 🛑 USER 11-14: a game exit is a bug to fix; crash_capture --watch for every run |
| 37l-37o | mq15_bands_off .. mankar | 2, 1 | 🟢 every Paradise case passes |
| 37p-37w | mq16 | 0-1 | 🟢 door scripts naming an NPC user run for NPCs; poll latch before bare Return (`_latched`); force-greet topic rule (greet_topic.py) -> LAST MAIN-QUEST CASE PASSES |
| 38a-38h | new game .. mq08 | 33, 8, 6, 1, 13 | 🟢 FURN disabled entries via ENAM + NAM0 (`_disabled_entries`): Baurus stops falling |
| 38i-38k | mq10_report | 8, 3 of 5, 5 | 🟢 crash: object palette lacked a skinned target -> `complete_object_palette`; HARNESS: answer the load prompt |
| 39a-39b | new game / walk_f | 15, 5 of 6 | 🟢 runtime EndIdleSpectating ends a spectator of a finished fight |
| 39c-39g | new game / mq04 / mq05 | 34, 1, 0, 3, 7 | 🟢 greetings with choices get ENAM reset 0; behind-only seats isBarStool, multi-seat IsTable |
| -- | -- | -- | 🟢 RAMP-TOP CAUSE: one-tread step not tagged stairs -> collision_stairs `_grounded` (37 meshes) |
| 40_1-3 | mq05_sewer_plan x3 | 0, 1, 1 | ramp top 3/3; 🛑 Sewers01 stair bridging handed to the user |
| 41a-41e | mq05 .. mq15 | 32, 0, 5, 1, 0 | 🟢 TES4AmbushNear root; 🟢 Castle Bruma door: small-world landings seeded, landings joined to seam seeds; 🟢 poll dialogue gate reads TES4DialogueOpen |
| 42a-42c | new game / sewer | 47, 1 of 3, 3/3 | 🟢 runtime RestartStalledEscorts (`escortplayer` sidecar rows) |
| 43a-44g | new game / sewer | 47, 3/3, 47, 3/3 | 🟢 TES4EscortHold faction (6-check hold); HARNESS: exited-game check (STILL_ACTIVE) |
| 45a | NEW GAME | 64 | 🟢 first full run past the sewer; crash: movie work off the UI thread -> AddUITask (PostToUiTask) |
| 46a, 47a | NEW GAME | 64, 69 | 🟢 MessageBox scripts get the dialogue gate (shows_box); HARNESS Activate re-approaches an actor out of reach |
| 48a-50a | NEW GAME | 33, 60, 55 | HARNESS: talk waits for SomeoneSpeaking; WaitsOnMenu skips a pending harness run; `dismissNotice` for one-button boxes |
| 51a | NEW GAME | 71 | 🟢 choice-tested quest-variable writes run in OnBegin (split_choice_writes; 1,656 fragments) |
| 52a | NEW GAME | 4 | renote stop on a stair beside Baurus; 🛑 OPEN, not reproduced |
| 53a-53d | NEW GAME .. finale | 74, 19, --, 2 | 🟢 HARNESS Activate re-approach first; 🟢 skin bone cap on non-creature meshes (Dagon finale crash). EVERY case passed in sequence |
| 54a | NEW GAME | 33 | 🛑 OPEN: Martin's camp conversation closed by a nearby fight |
| 54b, 54c | NEW GAME | 47, 47 | escort hold 5 s real time; 🟢 ReevaluateAfterEnd (wheel stall gone); 🛑 Sewers01 stair bridging |
| 55a, 55b | NEW GAME | 47, 47 | CASE: street door, stay with Baurus into 02; HARNESS: no trail point = player stays put |
| -- | -- | -- | 🟢 my Sewers01 stair pin (pin_region keeps wall-ring heights; close_t_junctions fans only patch vertices) |
| -- | -- | -- | 🟢 TES4SitAt root (Find gated on SingleRef `Seat` input; a TargetSelector condition crashed loads); 42nd import 0 drift |
| seat replays x3 | OLD checkpoint | 2, 2, -- | 🟢 old save loads, Baurus walks 01 into 02 and sits; run 3 cut by my own kill |
| 56a (+43rd import) | NEW GAME | 80 | 🟢 stop mq13_war_council: Countess stuck 498 from marker; Follow gate measured target from the actor. FIX ambush_near.py within_distance_gate: 10th input `Place`. Replays 3/3 |
| 56b, 56c | NEW GAME (43rd import), then mq15_portal | 85, 10 | 🟢 56b stop mq15_portal: Martin stalled (engine stuck warp only with player near). 🛑 NAVMESH: 44-degree hillside, NOT fixed. Case waits in Great Hall; 56c all PASS |
| 57a (+44th import) | NEW GAME | 55 | stop mq07_jauffre_steffan: say-once greeting closed convo. 🟢 FIX dialogue/converter.py convert_INFO `offers`: line with choices gets no bark reset. Case: talk, bye, talk again |
| 57b | NEW GAME (44th import) | 34 | stop mq04_arrive_priory: nearby fight ended Eronor's dialogue. 🛑 ENGINE DIFFERENCE. USER 11-15: keep Skyrim's non-pausing dialogue; cases handle nearby fights as a player would |
| 57c | NEW GAME | 52 | stop mq06_camoran_speech: cut line's OnEnd lost the hand-off. 🟢 FIX pipeline._end_watch: OnEnd waits for OnBegin's steps. OPEN: IsAnimPlaying errors on graph-less objects |
| 57d | NEW GAME | 25 | stop mq02_give_amulet: CASE race; `until 300` |
| -- | -- | -- | 🟢 IsAnimPlaying (USER 11-15: native check in TESRuntime): converter writes GetAnimationVariableBool("TES4IsAnimPlaying"), TESRuntime answers from NiControllerManager (tes_runtime_anim.md#is-anim-playing) |
| 57f | NEW GAME | 33 | stop ms48_chapel_martin: TESNPC::Activate swallows activation while NPC sits down/gets up. 🟢 HARNESS FIX tes/test_game.cpp Activate waits |
| 58a (+45-48th imports) | NEW GAME | 41 | stop mq05_astav: Baurus froze at cellar door. Door-side navmesh fix (toward_landings, half-way cap 32; USER 11-15: 4 protected door links may change) did not cure it. USER 11-16: a save any player can make that stalls a quest is a GAME BUG; case keeps saving there |
| 58a cause | scratch hunts | -- | 🟢 CAUSE: Follow PTDT.Count (authored distance) dropped. FIX converter.keep_within: Max = Count, Min = half. 48th import 179 PACKs; 60-trip loop 60/60 |
| 58c, 58c verify | NEW GAME (import 48) | 86, 1 | stop mq15_kathutet: daedra cut dialogue, second talk gave generic greeting only. 🟢 FIX unlocks._said_once_reveals retires say-once only at chain end; pipeline._first_say_only gates item results. Verified |
| 58d, 58e, 58f, 58g | NEW GAME, then mq04_find_jauffre onward, mq16_to_temple_district | 35, 58, 0, 2 | 🟢 EssentialDeathReload was a dropped comment; FIX TES4Polyfill.EssentialDeathReload. 58f harness fix: move lands only after Loading Menu gone (MoveLanding). 58g: every case passed in sequence |
| 59a | NEW GAME | 11 | stop ambush_b_trigger: Glenroy fell out of the world in ImperialDungeon01 (PROTECTED); navmesh triangle cuts wall corner. 🛑 needs user consent (asked) |
| 59b, 59c | NEW GAME | 28, 33 | harness: approach put player outside Menien's cage; fix g_frontTried/DismissNotice. 59c: my rule unseated seated Martin; fix g_frontAt |
| 59d (+replays) | NEW GAME | 91 | stop mq15_mankar: case goes to Mankar then throne. Harness god-mode fix (LOADING_MENU, god_mode_on). Ocato never heard: gate stuck, runtime fix SpeakerCounts 30 s cap (later reverted). 🛑 OPEN: why greeting began without menu |
| 59e | NEW GAME | 95 of 95 | 🟢 CLEAN FULL RUN |
| 59f | NEW GAME | 93 | stop mq16_to_temple_district: my case put the player inside the trigger box; case now walks past Martin. PASS x3 |
| 60a 1st-3rd try | NEW GAME | 65, 10, 33 | mq10_burd: 🟢 FIX conversation_sequence split_choice_writes (choice-gate SetStage at Begin). ambush_a_baurus_warns: CASE `follow BaurusRef`. chapel_martin: no move onto a seated NPC (SitState) |
| 60b, verify | NEW GAME (chained by mistake), Menien/sewer x3 | 47, 3/3 each | stop mq05_sewer_plan: Baurus blocked by player. HARNESS StepAside (fillTrail games). Verify PASS |
| 60a 4th, verify | NEW GAME | 68 | stop mq10_report: Jauffre changes seats. HARNESS Approach "walked off" rule; Menien killed player: god_mode_on before `load` (my "tgm too early" reading wrong). Verify x3 PASS |
| 60a 5th-6th, verify | NEW GAME, baurus_speech x3 | 18, 28 | baurus_speech: 🟢 FIX converter.in_dialogue_gate: GREETING INFOs get IsInDialogueWithPlayer (50th import, 3,832 INFOs). WalkTo fix. Stage 74-76: 🟢 FIX static TES4_CombatQueue.RetryHeld (3 s retry). 6th: WalkedOff harness fix |
| verify, 60a 7th-8th | three talk cases x3, NEW GAME | 15/15, 28, 78 | Activate fix; menien case kills Keeper first; mq12_give_stone click swallowed (2 of 11), `talkClicks` re-click added. 🛑 engine cause unknown |
| 60a 9th-10th | NEW GAME | 71, 77 | mq09_first_blade: harness Activate waits MoveLanding. mq12_council: case now `coc CloudRulerTempleGreatHall` |
| 60a 11th, sewer x2 | NEW GAME | 47 | mq05_sewer_plan: Baurus waits for player ahead. Travel root (51st import) was WRONG, REVERTED: Skyrim pathing waits for player on its path. HARNESS StepBack (fillTrail) |
| 60a 12th, verify | NEW GAME | 32 | stop ms48_plaza_battle: my "walked off" rule regression; fix: only for seated/seat-changing NPC. Verify 9/9; first_blade 1 of 2 (ghost greeting chased) |
| first_blade, imports 52/53 | from checkpoint | 0 | 🟢 CAUSES: aliases._resolve_receiver (variable receiver of AddScriptPackage), pipeline._prescan_forced_lists (lists unbound in quest/object VMAD). Old save keeps properties None. 🛑 OPEN (end-user state) |
| 60a 13th, 60a/60b | NEW GAME (import 53) | 15, 95 of 95, 64 | walk_marker_f case `approach UrielSeptimRef`. 60a CLEAN. 60b mq10_jauffre: player inside NPC; harness CanTalkFrom (kInsideIt 40) |
| 60a 14th, gate60_1 | NEW GAME | 94 | mq16_dragonfires Ocato silent: runtime gate fix DialogueGateTick was WRONG, REVERTED (holding force-greets during fights keeps conversations whole). Case `defend JauffreRef` + kill zombies |
| fight60 x3, 60a/60b 15th | replays, NEW GAME x2 | 1 ok then stop; 95 of 95, 71 | Martin killed by Dagon: opening `approach` removed, `follow MartinRef`. 60b mq09_first_blade: 🟢 FIX assemble.py hold runs of 2+ plain writes (TES4Hold/Release) |
| 60a 16th-17th, council x3 | NEW GAME | 85, 80 | mq15_portal Martin frozen (replays pass). mq13_war_council: ambush_near.py Follow also needs actor within place radius. 🛑 frozen on engine-made type-32 package, creator not found |
| 60a 18th-20th | NEW GAME | 86, 16, 93 | kathutet case kills daedra first; walk_marker_g waits on `GetStage >= 56`. HARNESS KillAttackersOf: `defend` ally also kills ally's target |
| 60a/60b 21st-22nd | NEW GAME | 95 of 95, 78, 94 | 60a CLEAN. 60b give_stone click swallowed, 🛑 NOT SOLVED. 22nd mq16_dragonfires Ocato Dialogue Menu late, 🛑 OPEN |
| 60a 23rd-25th, restrain replays | NEW GAME; mq09 replays | 71; 0, 0, 2 of 3, 0, 3/3; 71 | mq09_first_blade ghost at Shrine. SetRestrained/SetDontMove readings wrong twice. 🟢 FIX release_order.release_into_package -> TES4Polyfill.ReleaseIntoPackage; TES4Restrained FLST (54th import); polyfill release re-evaluates package. 3/3 |
| 60a 26th-27th | NEW GAME | 47, 41 | Baurus fell out of world at inn street door; Baurus frozen at cellar landing on authored Travel. 🛑 OPEN (both at Luther Broad's load door near checkpoint save). cell_check.py tool fix |
| 60a 28th | NEW GAME | 93 | 🟢 mq09_first_blade PASS. Game exited in Dagon fight: access violation in SkyrimVM OnHit sink via MorrowindRuntime pass-through hook, stale effect in Dagon's active-effect list. 🛑 OPEN |
| 60a 29th, finale | NEW GAME | 93 | mq16_to_temple_district: Martin on engine SPECTATOR package; spectator GMSTs not sufficient. 🛑 OPEN |
| 60a 30th-31st | NEW GAME | 27, 91 | ms48_gate_ilend: case kills gate daedra, waits 90. 31st: game HUNG in mq15_mankar (3rd occurrence), 🛑 OPEN |
| -- | -- | -- | 🛑 USER 11-17: stop restarting full runs on logged-but-unfixed failures; diagnose and fix each first |
| hang dump | hang_1117_091449.dmp | -- | 🟢 DEADLOCK: lost unlock in Bethesda's BSWin32TaskletData destructor stalls 'Main render end' job list; follows cross-cell player move. Which tasklet and why still open |
| finale runs (spectator hook, movie hold) | mq16_to_temple_district..dragonfires x3 | 1 + stop; 1 + FAIL; 2 of 3 | spectator hook + movie hold worked but both automatic runtime hooks; 🛑 put to the user |
| -- | -- | -- | 🛑 USER 11-17: automatic runtime hooks masked conversion bugs; "fix them". 🟢 FIX build_pkdt drops observe-combat 0x04 for TES3/TES4; spectator hook/GMSTs removed |
| nohook finale, binktrace, ml_finale, settle_finale | finale cases | passes then Ocato fails | 🟢 FIXES: script_convert/movie_last.py (PlayBink moved last); assemble `_settling` / TES4StageRan latch (stage fragment runs before poll). Movie hold + lone-speaker cap removed. Ocato still on wait package |
| armtrace, onceab, once_finale | finale x3, chargen, sewer x3 | 3/3, 17/17, 3/3 | 🟢 CAUSE: Once Per Day spent on run cut by movie. FIX packages/converter.py `_forcegreet_flags(gated)`. Escort restart removed (game_calls_escort.cpp deleted) |
| sewer_final, corpse build | sewer x3 | pass | 🟢 CAUSE: ReactToDead package (0x08 Greet corpse); FIX build_pkdt drops 0x08 for TES3/TES4 (tes5_import_package.md#no-spectators). ALL PASS with none of five runtime hooks |
| cellar x5 | mq05_baurus_luther..mq05_astav | 5/5 | cellar-landing freeze does not reproduce from checkpoint. 🛑 still OPEN, full-run only |
| 60a 32nd | NEW GAME, hook-free | 47 | mq05_sewer_plan: creatures cut Baurus's greeting; not a soft lock. CASE `wait 90` before talk. 3/3 |
| 60a/60b 33rd | NEW GAME x2, hook-free | 95 of 95, 95 of 95 | 🟢 TWO CLEAN BACK-TO-BACK FULL RUNS |
| (2o change) | -- | -- | RUNTIME FIX chargen_menu.cpp TickChargen closes Dialogue Menu before opening an asked menu |
| visuals 11-17 | recording cases | all PASS | 🟢 USER: naked NPCs, finale without statue. FIXES: outfit split upper-body-first; TES4Polyfill.Redress after inventory change (locked equip); TES4Polyfill.PlayGroup waits for 3D |
| 61a (11-18) | NEW GAME, recorded | 95 of 95 | 🟢 CLEAN on current build (user: verify recent changes) |
| voice gate (11-19) | baurus_speech..ms48_chapel_martin | 16 of 16 | regression check for recorded-voice gate; morroblivion_guilds case waits then `bye if open` |
| exit_hold (11-19) | chargen_emperor_in_cell, `bye locked` | before 0, after 5/5 | 🟢 USER: Tab out of Emperor's force-greet soft-locks. FIX TESRuntime exit_hold.cpp; USER 11-19: OPT-IN only (TES4Polyfill.HoldExitUntilAnswered, TES4HoldExit); idle timer stands still while held. 🛑 OPEN: chargen_secret_wall 1 of 3 (Renote never activates switch) |
| line gaps (11-20) | prison cell at pace 1 | 4/4, 1/1 | 🛑 HARNESS: instance ran at game volume 0, so lines timed by text; FIX test_instance PREFS_INI volume 1 (headless_testing.md#sandbox-mute) |
| line gaps cause (11-20) | chargen_emperor_in_cell pace 1 | 5.0 s silence before, 0.03 s after | 🟢 USER's "timer runs twice": skipped poll re-armed only 5 s insurance. FIX assemble.py `_pass_guard` re-arms poll's own interval |
| line cut (11-20) | chargen_emperor_in_cell without --fast x5 | cut 2/5 before, 0/5 after | 🟢 USER: Emperor's line cut early. FIX assemble.py `_settle_pair`: TES4StageRan restarts TES4_LastTick. 🛑 HARNESS: under --fast even pace 1 is not real timing |
| walkf (11-21) | walk_marker_f checkpoint, NEW GAME x4 | 0; 14, 5, 14, 16 of 16 | checkpoint miss not a regression (load gap). Runs 1/3: CASE must ask all three choice questions (Goodbye locked). 🛑 OPEN intermittent (1 of 4): Emperor's stage-16 line never heard, SayLine gave up (not measured) |
| flakes (12-05) | se02_gatekeeper repeats | 10/10 | CASE: the player stood on the platform (XSEGatekeeperProtectGates is only his wander center); every Gatekeeper spawn is in the courtyard -> `player.moveto SE02Gatekeeper1Ref` |
| flakes (12-05) | mq13_battle | `pace 5` 0/3 (removed); clock 3/3 + 5/5 | 🟢 CAUSE gateTimer crawl: `_elapsed_prologue` counted a pass > 2 s late as one interval. FIX: real elapsed, capped by game time (TES4Polyfill.WorldSeconds); the clock stops while the Dialogue Menu is open (`_menu_clock_hold`) and restarts when the quest stops or starts. Chargen A/B at 1x: timer lines unchanged; "Stay put" ~3 s earlier (movement-driven, unexplained) |
| flakes (12-05) | SE06 start diagnostic | totals 0 x3 before, 6/6 after | 🟢 CAUSE: two TES4SetStage(SE06, 5) callers; TES4Start's restore wrote back pre-Start values over the stage's totals. FIX quest_restart `_restore_if_reset`: restore only a variable Start() reset. A claim-based fix lost 2 of 3, removed (script_convert.md#setstage-start-keeps-variables) |
| flakes (12-05) | se06_kaneh_plans | 0 of 4 after the se06_mirel save; 3/3 after | 🟢 HARNESS, not the hello gate (pre-gate and current ESM both pass in one session): walk-up left Kaneh 81 behind the player; a click on an actor behind the camera opens nothing. FIX legacy/test_game.cpp Activate turns the player first, clicks next tick (moved from tes/; headless_testing.md#talk-faces-the-actor) |
| flakes (12-05) | SE05 report .. SE06 flame, checkpoints | 10/10 | redesigned se06_enter_passage (player goes ahead with the key, no `follow`) PASS first run |
| flakes (12-05) | NEW GAME .. ms48_chapel_martin (facing fix) | 5 + 29/29 | stop chargen_emperor_in_cell: the stage-16 "I've seen you" drop again (walkf row; at 1x heard in 4/4 this session). OPEN |
| flakes (12-05) | MQ08 .. mq13_battle in one session | 18 + 6/6 | stop mq12_council: Blades "To arms!" on the `coc` arrival, the Jauffre/Martin exchange never began (stage 26 never); retry PASS. OPEN intermittent (29p-29v shape). mq13_battle PASS in session |
| flakes (12-05) | chargen after the stage-16 drop | `--fast` 22/22; 1x 13/13 + 6/6 | 🟢 CAUSE: a late pass drained the stage-16 fragment's 1.75 s Say pre-charge; stage 17 then failed the line's `GetStage == 16`. FIX converter `_held_say`: T holds SAY_TIMER_HOLD (601.5) until SayLine returns (399 sites; script_convert.md#a-say-holds-its-timer). The clock's 11-12 s silence before "What's this prisoner" back to 0.9-2.1 s |
| flakes (12-06) | se06_gate repeats | 1 of 3 before, 5/5 after | CASE: Kaneh's force greet (SE06GSMainPassageRoomAKanehGreetPlayer) keeps her within 800 of SE06GSMarkerWaitRoomA; met on her way she walked on and waited 1,600-1,900 from the player -> `until SEKanehREF.GetDistance SE06GSMarkerWaitRoomA < 800` before `approach` |
| flakes (12-06) | se06_battle repeats | 1 + 1 fail (chain save) + 1 fail (fresh save) | (a) the chain's mwtest_se06_gate read TotalSaints/TotalSeducers 0 (8/15 at se06_enter_passage; a fresh gate save reads 8/18, the gate stage adds 3) = lost once, not reproduced, OPEN. (b) 🛑 OPEN conversion (11-28 route): Kaneh and the Saints reached SE06GSDefendAltarMarker05 without crossing SE06TrigZoneGoldenSaintsReachAltar (-519 2868, at the main-passage entrance); Kaneh stopped ~1,100 from it, SE06Battle stayed 90 |
| altar pin (12-06) | se06_battle x3 | 3/3 | 🟢 CAUSE: XPCylarne01Altar shipped as 2 NAVM pieces split on the main-passage stair (PG_SPLIT 22 828 -152), so the Saints routed in by the XPCylarne02 side door and never crossed the trigger. FIX: my pin on the stair (pin_region, 0/0/0/0); saved to the ESM after navm_patch learned to merge records (deletes NAVM 01B310AF + its NVMI). engine_check: 1 component, 0 split. 🛑 USER: a pin is SAVED TO ESM, never imported |
| flakes (12-05) | se05_chamber from its checkpoint | 0/1 old scripts, 0/1 new | the save loads with the Royal Guards hitting the player; in-session 4/4. OPEN (checkpoint) |
| gnarl (12-06) | se03a_chamber1 repeats, SI full x4 | 3/3, 9 straight, then in-chain fails | conv (built, all 4 plugins): evp_window `pick_before_flip` (evp then a flip its package tests -> TES4Polyfill.EvaluateNow, waits for the package to change; 21 sites/12 scripts); poll_wake (an event write wakes the one ref poll that reads it, `TES4_Wake` reruns a pass it lands in; 38 wakes/19 scripts, none in chargen). Probe at a failure: Lewin 3, Syndel 3, Grommok 2. Trace (script_debug GnarlTrace): Mania01 ENDS the moment StartMeUp turns 6 (Skyrim drops a package whose condition fails; Oblivion runs it to completion), so the legs Bethesda timed are not the legs run. Fix built but NOT IMPORTED: `held_picks` -> Must Complete on the packages an evp picks before a flip (CK: "will not terminate until it completes, regardless of conditions changing"); the `--import-only` was refused by the auto-mode classifier -- needs the user |
| caldana (12-06) | SI full, then se05 torture cases | 4/4 + 3/3 | CASE: Herdir cast from 1,500 across the worship pews hit SEGloorolrosRef twice; every torture case now waits `SEHerdirRef.GetDistance <victim> < 400` (his follow keeps 150) |
| full SI (12-06) | sewer save | 18, 36, 18 of 92 | stops: se03a_chamber1, se05_caldana (fixed), se03a_chamber1 |
| held picks (12-06) | import | 13 Travels Must Complete | first import flagged 31 incl. Follow/Wander (MS49FollowPlayer, MotierreFollow) -> Travel-only; altar cell 1 navm / 1 component straight from the import. Wake only through a reference the writer's source names (unbound SEGrommokRef wakes hit None). Lewin's two "stuck" chamber1 failures stood at the same point behind the east wall (-3838 4558), off-mesh: OPEN |
| full_run 1 (12-06) | NEW GAME + sewer save | main 94/95, SI 89/92 | main: mq16_dragonfires (Ocato, as 11-30). SI: se03a_chamber2 (Keys shape, OPEN), se05_anya (post-torture line, OPEN), se07a_chambers (Alason line, OPEN). Baseline SI 85-87 |
| full_run 2 (12-06) | NEW GAME + sewer save | main 94/95, SI 90/92 | main: mq05_astav (Baurus cellar landing, OPEN). SI: se05_anya (Herdir in another cell from Anya, 3.4e38: follow across cells, OPEN), se07a_chambers. se03a_chamber1 and chamber2 PASS in chain. se07a_chambers both runs: SE07A already at stage 30 when the case runs (Syl's death sets 30 early, OPEN since 12-05), Kithlan's ambush needs < 28 |
| gl (12-12) | regression of the three-valued `GetLocked` scripts (27 Oblivion scripts change; every reached site a door, `GetLocked` = `IsLocked() as Int`; script_convert.md#a-bool-against-another-number) | main 17/17, SI 1 | main: ambush_b_trigger .. sewers_tutorial_ends 11/11 (CGAmbush gate, CG dungeon exit), MQ09 6/6 (Sancre Tor door). SI: se02_gates PASS, se02_jayred_lead STALLED: Jayred 881 from SE02GardenCourtyardGateRef (the changed check runs only within 512), procedure -1 = the OPEN "current, procedure -1" class; gate GetLocked 1. se02_gardens .. se03 not reached |
| jail (12-18) | mq02_chorrol x4 (guard talk added) | 0/1 before, 3/3 after | ðŸŸ¢ CAUSE: IsPlayerInJail (171) dropped, NQDGuard "No talking ... we execute escaping prisoners" greets a free player. Measured in jail (engine SendToJail, slot 185): GetArrestedState False, GetDaysInJail 1, 0 after ServeTime. FIX conditions `_jail_ctda`: PlayerRef GetDaysInJail vs 0 (Oblivion.esm: 63 INFO, 62 PACK). Proof temp/tt_guard_prison_greeting/proof |

---

Full detail for every entry: [oblivion_quest_runs_archive_1.md](oblivion_quest_runs_archive_1.md).

# GENERIC MECHANISMS (harness / runner)

## ONE runner (merged 11-12, user: "use mwtest syntax and code")
- common/test_runner.cpp is the only step loop (MW steps/rules plus the TES4 parts: harness run/judge, hear, ask waits
  for its topic). MorrowindRuntime plugin/test_backend.cpp = in-game MWScript judge; TESRuntime legacy/test_game.cpp = its
  game calls. .tes4test == .mwtest grammar. MW ingame 187/187 on the merged runner; all MW test exes pass.
- TES4 hooks present: approach (MoveTo 80 in front, reach 200, 30-tick landing guard), pace (MorrowindRuntime export
  TESTestPace -> governor; the setgs stand-in for fAIInDialogueModewithPlayerTimer was redundant and removed).
- NOT on TES4 yet: defend/follow (fail "no defend/follow hook"), walk restart/rescue, punch, rest beds, door reach.
  Never hand-roll a stand-in: port the hook.
- OPEN: `walk x y z` (PointMarker: PlaceAtMe XMarker + SetRefPosition) sometimes never starts (runs 1h, 1i) = MW's
  "walk that doesn't start" (RestartedWalk), not ported; cause unproven.
- USER 11-12: teleport, don't walk. The main quest is verified by a human; an AI walk can stall on navmesh a human never
  meets. Walk ONLY to set off a trigger box, a few hundred units, placed just short of it. A stalled walk is not a quest
  bug: shorten or replace it.

## Papyrus noise (not blocking; look at later)
- ~25 "no native object bound" GetParentCell / RegisterForSingleUpdate errors at start from item scripts in containers
  (TES4_CGBladesEquipmentScript, TES4_MS05DreamworldAmuletScript, TES4_CGAkaviriLongswordScript) via
  TES4Polyfill.SafeGameModeGate in OnInit.
- "(05034E17) is not in a loaded cell and cannot have an effect shader played on it" repeats; 050521E7 "cannot fetch
  variable bAnimPlaying" (ImperialDungeon02).

---------------------------------------------------------------------------------------------------------
# QUESTS -- OBLIVION MAIN (tes_runtime/tes/testdata/quests/oblivion_main)

## Charactergen: prison cell (0000) -- PASSING (run 1f)
- Case fixes only: prisoners_talk start `player.setpos x 490` (Valen taunts within 610 of CGValenDrethTauntMarker);
  step_into_cell `walk 00097A3B`; emperor_in_cell checks what/who/why with `until 300`; removed `console tgm`.

## Charactergen: Ambush A (0010) -- PASSING (run 1f)

## Charactergen: Ambush B (0020) -- OPEN
- User 11-12: the player reaches Room B by TWO DROPS (CGTrigZoneAmbushB stage 32; CGTrigZoneEmperorBirthsign). The navmesh
  has no drop-down link at either, so the cases place the player and let them FALL into each box.
- Nine question: the Emperor's stage-42 force-greet (CGEmperorToPlayerA, once per day) waits for the player; moving the
  player AT 42 races it; approaching at 40 met the Emperor outside Room B and Glenroy's escort (CGGlenroyEscortEmperorToF)
  waited with the Emperor never following. Now: hear "Come closer", then approach. 45 -> 50 passed.
- GetCurrentAIPackage reads -1 for alias packages: use GetIsCurrentPackage <runtime id>.
- ambush_b_trigger: Ambush A gate 00026C11 locked with no key; route is the caverns (moveto + activate door 0003816C),
  then walk past the trigger. Run 1g stopped 102 short. ambush_b_enter_room: `walk CGAmbushBMarker1`; not run yet.

## Charactergen: Emperor walk, Baurus (0030, 0040) -- Emperor walk PASSING (1v); Baurus OPEN
- baurus_speech is one case from marker J to MQ02 20 (amulet, fight, 86 force-greet, topics, class menu, 87 re-greet);
  sewer key checked with `until 900`.
- Baurus's player-targeted force-greets (CGBaurusToPlayerA ==86, B ==87) started in ~60% of runs; when stuck he stands 70
  away on the current package (procedure 17), never moves, activation opens nothing. Not pace, pick speed, case boundary.
- 87 runs established: the stage-87 greeting is spoken INSIDE the old "The sewers?" dialogue 2-5 ticks after the pick and
  the dialogue closes with its choice (CGBaurusF) never listed; closing first leaves him silent in 7 of 8; a parked End
  fragment freezes the dialogue. Not: pick speed, goodbye flag, early evp, range, pace.
- Exe (1.6.1170) read: ForceGreet 0x45ac00 waits while a dialogue is properly open, then marks itself DONE and calls
  SetDialogueWithPlayer (0x660410), which returns false without greeting if the topic manager still has a speaker; the
  procedure is already finished so the greeting is lost. Our CloseMenuNamed posts only a UI hide, not the menu's own exit.
- PROVEN CAUSE: the engine re-picks Baurus's package when "The sewers?" ends and ToPlayerB fires while the old menu is
  closing; the line is only spoken, Say Once is spent, nothing retries. Holds for any goodbye line with a result that makes
  a force-greet by the same NPC valid.
- FIX (built, 3/3 in 4a-4c, not user-confirmed so no test/doc yet): converted ForceGreet-template packages get first
  condition GetGlobalValue <TES4DialogueOpen> == 0 (packages/converter.py _dialogue_gate; GLOB from
  owned_records.create_dialogue_open_global; attributes_formid.txt `dialogueopen=`); MorrowindRuntime game_calls_crime.cpp
  DialogueGateTick holds it 1 while Dialogue Menu is up and re-evaluates the last speaker on close. StartConversation pool
  packages: see PENDING item 2.
- 86 (CGBaurusToPlayerA) fails when his own line plays as the greeting is due; stand-back in case 8 of 9, not solid.
  MQ02 10 vs 20 (2o) unmeasured; now `until 600` each.

## MQ01 sewers (0100) -- PASSING (4d, one run)
- sewers_exit_gate: moveto gate 0004BED7 (ImperialSewers03) before activating.

## MQ02 Deliver the Amulet (0200) -- PASSING (4h, one run)
- mq02_chorrol (12-18) talks to ChorrolGuardPatrolDay02Ref and asserts `unsaid execute escaping prisoners` (TT report: NQDGuard's
  prison GREETING 00082EAD to a free player). Cause: IsPlayerInJail (171) dropped. Fix: PlayerRef GetDaysInJail against 0
  (tes5_import_conditions.md#is-player-in-jail). Before FAIL (the line said); after 3/3 from checkpoint.
- mq02_find_jauffre: `player.moveto JauffreRef`; stages 30, 40 want the player in Tamriel cells -18,21 / -14,21 (Chorrol /
  WeynonPriory are dummy interiors): `cow TES4Tamriel x y`.

## MQ03 / MS48 Kvatch (0300) -- PASSING (18b + 20a)
- Fights use `defend` / `defend <ally>`; Ilend Vonius dies in ~2 s otherwise.
- Savlian's first greeting (00024853, force-greet MS48SavlianMatiusGreetPlayer) was spoken before the menu opened and its
  choices never offered: GONE since 18a (said-once globals + wider gate; which one not isolated).
- `approach` left the player facing away, NPC unable to talk: FIXED in harness (FacePlayerTo), confirmed 4p.

---------------------------------------------------------------------------------------------------------
# UNCOMMITTED CHANGES (this worklog's work; the user commits after in-game testing)
- tes_runtime/common/test_runner.cpp (`ask` waits) + rebuilt TESRuntime.dll; tools/live/test_instance.py
  (QUEST_FAST_CONSOLE); the oblivion_main cases; this file; .claude/hooks/worklog_gate.py + settings.json (lock follows
  the worklog the session used, per-session state; user-authorized 11-12) and CLAUDE.md's rule. Console probe is
  tools/live/tes4_console.py.
- 11-12 later: chargen_menu.cpp change REVERTED; runner: Talked() skips activation when a conversation is open,
  NoteMenus() logs menu changes; 0300 Kvatch cases drafted to MQ03 50.

# PENDING
1. 2 back-to-back clean runs from a new game (21a, 21b in flight). Every case has passed on the current build.
2. StartConversation pool packages take the dialogue gate too (force_greets.pool_package -> dialogue_gate, public in
   packages/converter.py): edited, 4 targeted tests pass, NOT imported yet -- import after the runs, then measure FormID
   drift (expect none: one more CTDA per pool PACK).
3. Open game items: chargen_secret_wall freeze (~12-33% of new games since the 11-20 exit hold; SI ledger "hold probe");
   Baurus 86 greeting missed once in 9; "Rumors" listed beside a greeting's forced choices (13b screenshot);
   second-level choices not covered by the said-once globals.
   Suspected (2026-12-13, ghost-dissolve fix, untested): a `<LVLC>_Lvl` shell never gets its LVLN entry's VMAD, so
   the 46 scripted CREA in Oblivion leveled lists (ICArena*, MS47Rat, SE04FelldewElytra1-5, SE Gnarl/Scalon/
   AtronachFlesh variants...) likely lose their TES4 scripts when spawned leveled. See tes5_import_actors.md#ghost-dissolve.
4. Open harness items: bridge faults returning to an abandoned request (TESGameBridge.dll+0x8d0a); kill lists in
   0010/0020/0030/0300 could become `defend` where the story does not need an NPC to die first.
5. None of the game fixes is user-confirmed in game yet: no regression tests written.

---------------------------------------------------------------------------------------------------------
# QUESTS -- SHIVERING ISLES (tes_runtime/tes/testdata/quests/oblivion_si)

USER 11-17: same goal as the main quest, two clean back-to-back full runs. Full run = new game through oblivion_main
`--to sewers_tutorial_ends --checkpoints`, then this folder with `--load mwtest_sewers_tutorial_ends`. Story chain: SE01Door,
SE02, SE03, SE03A, SE04Shell (SE04 + SE05), SE06, SE07 (+ SE07A/B), SE08..SE14. USER 11-17: SE01Door and SE02 were hand-played
first, so a failure there is CASE or HARNESS first; from SE03 on suspect conversion. One-off readers in temp/si/.
Status: every SI case has passed at least once (si_21g, 11-28); 85-87 of 92 per full run on 11-30.
Run ids below are the ledger rows (case = harness/case fix, conv = converter fix, nav = navmesh pin).

## Conversion fixes found and PASSING (one line each)
- Gatekeeper dying offstage (SE02, ~1 in 5): after both stopCombats the two re-engage. FIX static TES4_CombatQueue NoteStop
  (two foes stopped within 1 s both get StopCombatAlarm, never the player); 12/12. script_convert.md#se02-gatekeeper-killed-by-his-ally.
  Wrong: stop timing, ally hit allowances, leftover TES4ForceCombat factions; first re-stop version lost the captain 2 of 6.
- Oblivion EquipItem does nothing for a missing item, Skyrim's ADDS it (SE03 Grummite staffs/crystals): TES4Polyfill.EquipOwned
  (157 calls, 36 scripts; script_convert.md#equipitem-never-adds).
- Carried item's GameMode never ran (RegisterForSingleUpdate fails on items): Utility.Wait loop started by holder events
  (34 scripts; script_convert.md#carried-gamemode-runs-in-event). My first version ran it for ANY holder and loaded the VM
  (broke chargen "quiet", bisected to a9379495); now only while the PLAYER holds it (assemble._carried_pass_loop).
- SE03A pool/host priority: pool 100 (TES4ForceGreets / ForceFlees / CombatApproaches), host 99 (tes5_import_package.md#package-hosts).
- Grommok OnPackageDone (SE03A): Oblivion re-runs a done block every AI update while the Travel stays valid (37 conditional
  blocks of 174 rely on it). FIX script_convert/package_done.py: TES4_OnPackageDoneBody repeated every 0.1 s, bodies that are
  only condition tests, one loop per script (TES4_DoneLoop; first version piled 3,061 queued events). 95/95 main-quest cases.
- Frame counters (SE03A OrcRoom1 fired twice): new script_convert/remote_adds.py, add stamps TES4_addedAt, owner waits 1 s
  (7 Oblivion vars; script_convert.md#remote-write-runs; tests/test_script_frame_counters.py).
- Topic owner: a single-quest topic whose lines all name one other quest is owned by that quest (groups._topic_owner;
  Oblivion 3 topics + TG11TalkToMillona / TGWhoAreYou); fixed a soft lock at Sheogorath's Xedilian choice.
- Undecided force greet (Haskill summon) opens the Hello subtype: packages/converter.py patch_forcegreet_topics, 29 PACKs.
- Script with its own OnLoad block arms the poll there (assemble.lifecycle; 117 Oblivion / 69 Nehrim; script_convert.md#poll-lifecycle).
- `Self` variable: emit/expr.py `_self_cast` stands aside for a declared `Self`; resolve_name.names_self for receivers (8
  scripts, all spell effects; SE05 torture, post-torture greeting).
- Radius-0 TES4 current location is STAY_PUT (near self r0), not Skyrim type 2 (packages/converter.py resolve_location,
  T4_CURRENT_LOCATION; 108 packages; tes5_import_package.md#current-location-radius-0-is-near-self); main quest 95/95.
- Obstacle flag for bases whose script toggles linked path points (tes5_import/base/obstacles.has_obstacle_flag; 88 bases;
  tes5_import_navmesh.md#path-point-toggles-are-obstacles; tests/test_obstacles.py). Navmesh unchanged.
- Force greet rest: float GLOB TES4GreetRest_<fid> + TES4_ForceGreetRest = Oblivion's 20 s fAIGreetingTimer (129 PACKs;
  tes5_import_package.md#a-force-greet-rests-after-its-greeting); fixed Arctus re-greeting after every goodbye. A first
  naming TES4PackDone_<fid> hashed onto a REFR and moved it (FormID drift; renamed).
- Persuasion: start-game quest TES4Persuasion opens MorrowindRuntime's modal; SetRank removes then sets
  (TES4Polyfill.SetRank; morrowind_runtime.md#a-base-listed-faction-rank). Ambush at a place: wait + trigger = the PLDT place (59 PACKs).
- Spawned leveled lists get shell NPC_ (plan_spawned_shells; LVLN_SPAWN_SHELL site, +27 NPC_, 0 moved; tes5_import_actors.md#a-script-spawned-leveled-list).
- Frame fades are rates (poll_motion.scale_frame_fades; script_convert.md#frame-fades-are-rates): fixed Sheogorath disabled after SE08.
- SayTo comma (pipeline._TES4_SAY_RE, +9 topics; script_convert.md#sayto-comma); copy of the player frenzied via
  TES4Polyfill.ForceCombatNow (script_convert.md#a-copy-of-the-player-is-not-the-player).
- Ref tested against a marker stays ObjectReference (symbols._note_identity; SEObeliskNewSCRIPT; script_convert.md#ref-tested-against-a-marker);
  unnamed QF properties bind by EditorID (dialogue/quest.py _bind_unnamed; tes5_import_quest.md#vmad-property-binding).
- Added-topic fix: choice-gate writes run at OnBegin (conversation_sequence.choice_tested_vars; 6 INFO fragments;
  script_convert.md#choice-gate-writes-run-at-begin). The earlier "unlock at Begin" move (5,809 fragments) broke
  mq05_phintias and was REVERTED; the kept form sets unlock globals first in OnEnd (pipeline `_unlock_lines`, `_end_watch`;
  tes5_import_dialogue.md#a-line-unlocks-at-its-start). USER 11-28: closing/reopening a conversation is a player workaround for a BUG.
- Cross-cell follow: a Follow of an NPC or the player uses TES4AmbushNear with the leader as place (Follow within 2048, else
  Travel; packages/converter.py _follow_across, _pick_follow; 144 PACKs; tes5_import_package.md#a-follower-left-in-another-cell-travels).
- Daily-latch: quest-gated Once Per Day force greets latch on completion (latches_when_done; 16 census, 11 PACKs); fixed
  Baurus torch greeting after a cut-off run.
- SetScale clamp 0.5..2.0 as Oblivion.exe (TES4Polyfill.OblivionScale; script_convert.md#setscale-is-clamped): an 8.5x Gnarl sank
  through the floor and slowed the game to 0.3x.
- HELLO lines get IsInDialogueWithPlayer == 0 (1,883 DIAL; tes5_import_dialogue.md#problem-1-greeting-lines-are). GetTalkedToPC =
  GetInFaction TES4TalkedToPC (520 INFOs + 27 PACKs; LegacyRuntime adds the speaker on Dialogue Menu close).
- Poll elapsed clamp (`_elapsed_prologue`): the 2 s clamp is REPLACED (12-05): real elapsed capped by game time (TES4Polyfill.WorldSeconds),
  clock held while the Dialogue Menu is open; mq13_battle 8/8 (ledger "flakes"). An earlier slow-pass change was REVERTED (drained the 1.75 s pre-charge).

## Navmesh pins (mine; protected/pinned boxes 0/0/0/0; backups in temp/si/*)
- XPXedilian01 entry ramp fold (pin_region on_other_level tool fix); XPXedilian02 balcony hall; SENSCrucible stair (island of 52
  triangles, door 01012F79 has no XNDP; tool fixes for worldspace scoping and --extend corners); XPCylarneExterior02 ramp to the
  Despair door; SETheFringeGatesOfMadness1 Gatekeeper platform (Jayred stalled at curb); SETheFringe -12 0 chasm climb (Jayred).
- Unfixed: door links (82 doors lack Door Triangle; SI 04591C Crucible, 04591A Bliss, 6 in SEWorld); ExRuinEntrance01 is placed 24 times and
  the ramp-over-terrain fault may recur; Kaneh froze at the XPCylarneExterior/02 border 2 of 3 (intermittent, OPEN).

## Cases passing (all drafted cases through SE14 now PASS at least once)
- SE01-SE04, SE03A (chambers 1-3, reception, knights), SE05, SE06, SE07 + SE07A, SE08, SE09, SE10, SE11, SE12, SE13, SE14.
  Case-only stops were fixed from authored data (Haskill introWho/introWhat order; Gaius gate speech wait; ask "Xedilian" first;
  `coc XPXedilian02`; `approach` shamans 0006972F / 000696E0 because `player.moveto` drifted; cupboard opened first; sneak for
  se05_eavesdrop; Despair door with SE06CylarneKey; waits for obelisk `respawn == 0`; SENSPalace exit for SE13 255).
- Harness: `sneak` step bound to Actor.StartSneaking (id 54778; MorrowindRuntime sets none); checkpoint saves engine-queued
  (tools/live/test_instance.py `saved`, QueueSaveLoadTask 0xF0000080; headless_testing.md#checkpoint-saves-are-engine-queued);
  `console` retries E_LOADING for 150 s (tools/live/tes4_cases.py; headless_testing.md#a-movie-is-not-a-hang); StepBack/StepAside
  fix in test_runner.cpp (`fillTrail` games only); real_clock.cpp tried and REVERTED.

## Wrong theories / my regressions (do not retry)
- Player-trigger loop (trigger_events.py) and watched-write wake (watched_reads.py): broke walk_marker_f / chargen timing; BOTH
  REVERTED (script_convert.md#player-trigger-loop / #watched-writes-wake-the-reader record it). Instrumented script_debug builds left
  deployed slowed polls (blamed the Gnarl race wrongly); `pace 5` in a case is forbidden.
- Ambush trigger widening (37 PACKs) tripled the Martin escort dead state: REVERTED (wait + trigger = place at its radius; fidelity
  question open: Oblivion's radius is the wait area). evp -> TES4Polyfill.EvaluateNow: USER called it a broad change, REVERTED.
  greet300 (350 -> 300) and unlock-gates-first (11-28 user note) removed 11-30, no effect on Ocato / the failures.
- Secret-wall theories all wrong: end-fragment latch, blocking actor, exit hold, case walk state, stale walk data, AIProcess +0x40,
  actor +0x100, NPC-to-NPC exchange, timer during the wait, stage re-check evp. "Current, procedure -1" class cause for Renault
  proven (see OPEN) only for her.

## OPEN items
- (12-22, Knights.esp) `ND01PelinalGhost` (06000F88) fails to bind on NDPilgrim ("is not the right type"), cause not looked at. The six
  Anvil altars that did not bind either are fixed ([persistent overrides](../commentary/tes5_import_override.md#override-reference-flags)).
- (12-22, Better Cities) Not looked at: Cheydinhal's wooden battlements move and drop the frame rate (Jarl's report). Its missing window
  glass ([rest visibility](../commentary/asset_convert_nif.md#rest-visibility)) and floors ([two-sided](../commentary/asset_convert_collision.md#better-cities-floors)) are fixed.
- (12-18, suspected) Scripts map IsPlayerInJail/GetPlayerInJail/IsPlayerInPrison/SentToJail to `Actor.IsArrested()` (command_rows.py,
  resolve_name.py; 9 sites incl. TG00FindThievesGuildScript). The condition form GetArrestedState measured False while jailed; Papyrus
  IsArrested not measured. Papyrus has no GetDaysInJail native.
- chargen_secret_wall freeze (Renault on CGRenoteOpenSecretDoor, current, procedure -1, stage 18): 12-33% of new games since af21975f
  (exit hold + the case's long `wait 2100`; 0/6 before). Any AI interruption frees her (moveto self, resetai, player's Hello within
  fAIMinGreetingDistance 150 via 0x6f16d0 -> 0x66b410 -> 0x6e07c0); `evp` cannot. PROVEN for Renault: path request refused once
  iMaxQueuedPathingRequests:Pathfinding (50) are pending (0x11d8ea0; Must Complete does not re-request); the test speed floods the
  queue (757 pending at --fast vs 20 at 1x). Cap 1000 ini fixed it but a path-manager deadlock hang (60a 31st shape) followed (removed);
  bBackgroundPathing=0 failed mq04. tes5_import_package.md#the-pathing-queue-cap. flakefix (RetryRefusedPaths, SayLine line hold,
  1 s spell-preload cancel bound) USER 11-30: SUBPAR, to be replaced (slows game, harness-only events in shipped SayLine); not to be built on.
- The "current, procedure -1" class (Baurus cellar landing, Ocato in mq16_dragonfires 340 away, Martin escort, Jayred, Herdir landing,
  Kaneh, Glenroy party at G): `evp` never restarts, re-placement does; some from checkpoint saves taken mid-package (bridge requests ran on job
  threads; engine-queued saves fixed walk_marker_g). Writeup: repeated_failures_2026-11-29.md. Ocato force greet never reaches 0x660410.
  Seen again 12-12 (ledger gl): Jayred in se02_jayred_lead, SE02 60, stood 881 from SE02GardenCourtyardGateRef at (-48113, 362, 1212).
- Gnarl race (se03a_chamber1, ~1 in 2 early): Grommok shoved off marker / navmesh ramps; pick window (package needs StartMeUp == 5 for a
  moment; Papyrus EvaluatePackage is deferred, 0x9e81b0 -> 0x66ccf0 immediate 0); creature speed gap (shipped clip speed vs Oblivion formula).
- SE05 torture race (SE05QuestScript clears TargetRef between fragment write and Herdir's pass); se05_anya / caldana post-torture lines (victim
  in another cell); se05_mazaddha_confront ContainerMenu (suspect: player still sneaking); se06_torch; se06_battle (DeadSeducers off by one,
  Kaneh 1,734 away; suspect the totals race, 1/1 since its fix). FIXED 12-05: se06 totals race (quest_restart),
  se06_kaneh_plans (harness facing), se06_enter_passage redesign; SE05..SE06 10/10. se02_gatekeeper case placement 10/10.
- Engine job-list hangs (24i, 31b, 60a 31st, mq_final, mq_final10, mq_daily_c; QueuedMagicItem stuck at IOManager, 7 occurrences) and one graphics-device null crash
  (full3): recorded, dumps deleted. mq13_battle gateTimer crawl FIXED 12-05. walkf (11-21) "I've seen you" line drop (~1 in 5, SayLine 0.4 s
  accept window under pace; static script). Ma'zaddha eavesdrop needs sneak; detection level fidelity gap withdrawn.
- Main-quest `mq16_to_temple_district` Martin escort (procedure -1; 1x test 0 of 2); mq05_astav Baurus cellar landing (deterministic from the
  save that caught him mid-door).
- Last full runs 11-30: main 94 of 95 (stop mq16_dragonfires, Ocato); SI 87 of 92 (removal build); 12-04 hello-gate run main 94 of 95, SI 26 + stops
  (se06_kaneh_plans: the harness facing, not the gate; ledger "flakes"). New Vegas new game 5/5 on the gate.

---------------------------------------------------------------------------------------------------------
# QUESTS -- MORROBLIVION GUILDS (tes_runtime/tes/testdata/quests/morroblivion_guilds)

## Fighters Guild advancement (0000) -- PASSING (3/3, 11-19)
- Eydis Fire-Eye (Balmora, TES4FemaleNord, rank 7) never listed Advancement: every Fighters Guild 1Advancement line
  inherited the voice set of NPCs in other guilds' lines. FIX: recorded-voice gate
  (tes5_import_dialogue.md#recorded-voice-gate). Before 0; after 3 runs in a row.
- Starts from `mwtest_mb_chargen_exit`. Fargoth's force-greet can land in the load gap: `wait 120` + `bye if open` before
  travelling.
