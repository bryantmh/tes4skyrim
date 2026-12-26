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
| jail (12-18) | mq02_chorrol x4 (guard talk added) | 0/1 before, 3/3 after | 🟢 CAUSE: IsPlayerInJail (171) dropped, NQDGuard "No talking ... we execute escaping prisoners" greets a free player. Measured in jail (engine SendToJail, slot 185): GetArrestedState False, GetDaysInJail 1, 0 after ServeTime. FIX conditions `_jail_ctda`: PlayerRef GetDaysInJail vs 0 (Oblivion.esm: 63 INFO, 62 PACK). Proof temp/tt_guard_prison_greeting/proof |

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
Status: **PROVEN 12-22: passes f1 (06:42) and f2 (07:02), 92 of 92 each, back to back on build c35a3f01.**
Run ids below are the ledger rows (case = harness/case fix, conv = converter fix, nav = navmesh pin).

## Conversion fixes found and PASSING (one line each)
- (12-22) Kithlan never answered after Herdir's torture (se05_kithlan, ~1 in 25; nobody could ever talk to him again): his script's lock was never
  released. The engine reads a method call's variable twice, and Kithlan's line empties `SEHerdirRef.TargetRef` between the two reads of Herdir's
  `TargetRef.HasMagicEffectWithKeyword`. FIX: a call on a script's own reference variable is made on a copy (script_convert/held_receivers.py;
  script_convert.md#a-call-reads-its-callee-twice). Old script failed at rep 3; after, 100/100 traced and 100/100 untraced. 130 Oblivion scripts,
  ~29 Nehrim, ~246 New Vegas.
- (12-22) CASES, SE05: Herdir's bolts hit a player standing between him and Kithlan or Anya, so the player steps aside
  (`player.moveto <target> aside <caster>`). Kithlan left his house at 18:59, so the case meets him at home. 25/25 replays.
- (12-22) REACH of the lock fix, main quest: every one of its 87 cases passed (main1 from a new game to mq15_grotto/eldamil, main2 mq15_cage ..
  mq16_elder_council, main4 the finale); mq15_orthe_eldamil 1/1; New Vegas 5/5 from a new game.
- (12-22) HARNESS, mq16_to_temple_district: `defend MartinRef` counted its reach from the player only, so Martin died 2,300 away
  (headless_testing.md#defend-strikes-within-reach). CASE: Ralsa Norvalo stops the player with MS23 on the way, as in Oblivion; the case now says
  goodbye to her (`bye if not MartinRef`) and walks on.
- (12-21) Grommok walked back to chamber one (SE03A): the keep copy of his finished Travel took over after its end block's MoveTo. FIX: no keep
  copy for a Travel whose own end block moves its actor (5 packages; tes5_import_package.md#a-travel-that-ends-in-a-move-is-not-kept).
- (12-21) The chamber two "Keys pick window": Grommok finished his walk on the keep copy, and the end block names the original. FIX: a finished
  copy counts as its original (FLST TES4KeptPackages; script_convert.md#a-keep-copy-ends-as-its-original).
- (12-21) Grommok not at chamber three's mark: the end block's MoveTo did not hold while his finished Travel was still current (replayed 6/6
  in a kept game; 5/5 on the mark after the fix). FIX: `EvaluateNow(Self)` before an end block's MoveTo of its own actor
  (script_convert.md#an-end-block-drops-its-package-before-it-moves-the-actor).
- (12-21) Kiliban's greeting after chamber three closed after half a second (3/3): the uncommitted Nehrim `ResetAI` retry in `ForceGreet` fired
  on a greeting already open, because `PlayerIsInDialogue` still named the last speaker. FIX: the retry also tests the actor's own
  `IsInDialogueWithPlayer` (tes5_import_package.md#start-conversation-replaces-the-running-package).
- (12-21) Haskill silent at a summon (se04shell_summon): the runtime's dialogue gate waited 15 ticks of REAL time, about 12 game seconds at 25x,
  and his visit lasts 5. FIX: it also opens after 500 ms of game time (tes_runtime_dialogue.md#the-dialogue-gate-settles-in-game-time);
  baurus_speech, the case the gate was built for, still passes.
- (12-21) Jayred stood on the Gardens climb (se02_jayred_lead, 351 class): the shipped mesh of SETheFringe -12 0 (NAVM 011E18DB) had a crossing
  27 wide at the climb, under the ~44 the path smoother needs. PIN: 15 small triangles re-laid as 6, narrowest crossing 90; mesh_clean 0/0/0/0.
  With it 6/6 up the climb, gate locked or unlocked. The before (0 of 7) had a dialogue menu open, so its count is not evidence; the
  refused smoothing is. His ~38 s stands at the start were the Escort's follower check, which waits whenever the PLAYER's own path search to the
  goal comes back partial (goal behind the locked gate SE02GardenCourtyardGateRef): gone with TES4LeadWhenNear (lead case 27 s, was 70+).
- (12-21) CASES and HARNESS, SI: se05_anya meets her at her daytime marker (at hour 3.7 she went indoors as the player arrived; unloaded she
  stands at the palace door). se05_eavesdrop listens at 43500 13650, out of both speakers' sight (score -21; at 43300 it ran -1 to -5 against 0: 65 in
  3 of 12; 10/10 after). se04_return uses `talk` (a swallowed click). se09_body_parts clicks until Relmyna answers between two torture lines (5/5).
  se06_battle stays at the altar until 17 of 18 are dead (leaving at 200 left three up and Kaneh bleeding out). Harness: `approach` on an
  activator crashed the game (its "runs PACK" log line asked a non-actor; se03_resonator, 2 of 2); a checkpoint could be another
  instance's autosave (headless_testing.md#checkpoint-saves-are-engine-queued).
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
- (12-21) Grommok at chamber three: NOT TES4StandStill pulling him back to an anchor (moved by hand while on it, he stayed 15 s), NOT landing
  on the mark and walking back (30 ms samples never show him there).
  Haskill: NOT his turning every tick, NOT the player's pitch alone, NOT a slot that never empties.
- (12-21) Jayred's silent force greet: NOT a hello bark taking the greeting, NOT "player must be detected", NOT 3D height against 2D distance
  (it opened at 3D 364). It is the 3D fade gate (HARNESS: `hear` looks round, headless_testing.md#hear-looks-round).
  Chamber two: NOT cured by dropping every Travel's keep copy (1,493 copies; stalled 2 of 2).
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
- (12-23) Dratis's camp line "Wartet..." is said as he arrives; a runner who covers the 1,250 units in under 3.5 s cuts his first line and the second is dropped (flavor, no stage). Not measured at normal speed.
- (12-23) Kalrador (MQ11KalradorFindPlayer, force greet within 200) halts 217 from a player at exactly (3293, 5491, 3075), TreomarTempel, after a bend round the desk, and greets only when the player moves closer or 310+ away: every load of that save; 9 other player spots stop him at 189-200 and he greets. Why the walk ends 17 short is not known.
- (12-21) `GetIsCurrentPackage <package>` is false while the package's keep copy runs: 390 of Oblivion's 407 reads (scripts and INFO
  conditions) name a package that has a copy, none of Nehrim's 2. No failure traced to it yet.
- (12-21) Jayred stood at 351-353 (2D 350.6, 351.9) and never greeted, 2 times, only with cdb attached; 16 of 16 without it greeted.
- (12-21, suspected) Ocato's finale freeze ("current, procedure -1", the engine's open call never arrives) fits the same fade gate: he stops 348
  away and nobody turns the player. Not tested against it.
- (12-19, regression of the slot factions + player-centered Find) NEW GAME main: chargen .. mq04_arrive_priory 33 PASS (Kvatch forced fights,
  Eronor's Find greeting heard); then GAME EXIT in mq04_find_jauffre, 2/2 from its checkpoint (crash capture temp/obl_mq04_exit/run.txt; dump
  deleted, reproducible). 1.6.1170 AV on a job thread: SkyrimSE+0x11af7e0 (id 90654) called with this = null (`test [rbx+82h],2`), from
  0x11b6f30 (id 90853) passing `[r15]` of a stack request whose first field is 0, via 0x77ce50 (id 41607: `[rcx+8]` -> vtbl+0x18 interface
  query, vtbl+8 call) <- 0x692c4c (37801) <- 0x482144 (29199) <- 0x6d5371 (39111). The pathing actor is FallsRider 050700F0 on FallsHorse
  050700F1 (ImperialLegionRiderFalls: Travel packages between FallsRiderRef -38457 118074 and ChorrolCrossRiderRef -53267 98085, far from the
  player at Weynon). Neither change touches him. Not yet traced: what the null request field is.
- (12-19, obl regression row) mq05_sewer_plan: chained after mq05_baurus_meeting (meeting at MQ05BaurusStage72) Baurus led into
  ImperialSewersElvenGardens01, then stood procedure -1 ~211 from the player beside door 00023D2E (03 never reached). From the new
  mwtest_mq05_baurus_meeting checkpoint he walked south instead and both he and the player ended UNDER WATER in the canal below the
  Palace-wall bridge (26320 67504 z 3353; shot temp/nehrim_mq/obl_baurus_canal.png) on MQ05BaurusGoToSewerGate. Before n27 the meeting
  was in the inn and this route never ran. Not the ForceGreet change. Next: route_pic of the escort from the meeting spot to 00022CEA.
- (12-19) mq05_astav now fails FROM ITS CHECKPOINT (mwtest_mq05_jauffre, range mq05_baurus_luther..mq05_astav): MQ05 stays 25,
  Baurus stands on MQ05BaurusLeaveLutherBroads (authored Must Complete Travel to MQ05BaurusWaitMarker in the cellar cell),
  procedure 49, at (-170 32 -226), 114 from MQ05BaurusChair (shot temp/obl_sitat_reg/astav_fail.png). 2 of 3 fail on the
  Travel-first TES4SitAt, 1 of 1 on the old root (A/B, temp/obl_sitat_reg/ab): not that change. "cellar x5" was 5/5 earlier.
  Same regression ranges otherwise PASS on the new root: mq02 2/2, mq06 5/5, mq13_war_council, mq16_elder_council.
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
- (12-21, fixed 12-22) A gate, portcullis or secret wall opened by a script's `playgroup` stood SHUT after a cold load while its script said open
  (SE06NewLockedGate01REF, OPEN = 1; the Xedilian exit gate 0003B9BB uses the same mesh). Cause: the generated graph left a finished clip for the
  empty `Rest` state, so a save had no pose to restore. Fix: each play-once group ends in a held `<group>EndPose` state
  ([why](../commentary/asset_convert_animation.md#held-end-poses)). Proof temp/gate_pose_cold_load/proof/compare_gate.png. Oblivion.esm rebuilt; Nehrim.esm,
  FalloutNV.esm and Fallout3.esm need a mesh build to get it. A save older than the rebuild keeps its shut gate until the gate next moves.
- (12-22, fixed) `player.moveto <actor>` landed the player inside the actor, which pushed it through the floor (pass c6, se03_crystal1; the old "drift
  in Xedilian"). The harness lands it 80 units in front ([measurements](../commentary/headless_testing.md#never-land-inside-an-actor)).
- (12-22, fixed) Oblivion.esm shipped two-sided collision from 12-14: every Oblivion mesh passed for one of Morroblivion's
  ([why](../commentary/asset_convert_collision.md#two-sided-collision)). It did not cause the falls. Rebuilt one-sided. Nehrim.esm needs a mesh build.
- (12-21) se04_burrow "Loading Menu holds the game" > 10 s once; 389 door trips and a rerun did not repeat it. A launch exited before the bridge
  came up, skse64.log ending at message 8 (second time, first 12-19); a third on 12-22: EngineFixes, plugin 3, was handling that message, its log ending at "installed bslightingshader parallax bug fix"; the next launch was fine). Kaneh ran SE06CommanderGreetPlayerAfterVictory and said only "How may I
  serve?" (once, s9). None reproduced.
- (12-21, c3) GAME HUNG in se06_flame after 52 passes: engine deadlock on the two process-list locks; harness guard added
  (headless_testing.md#process-list-deadlock). Fallback forced on: se06_flame 23 actors queued, se02_jayred_lead 7, se05_anya 10, all PASS.
- (12-21) GAME EXITED ~3 min into se06_battle loaded cold from its checkpoint (forced-fallback build, 0 actors queued, no crash record). Cause unknown.
- (12-21, c4) se03a_knights: the walk to Kiliban dropped on a 36-degree ramp at 75-95 ms frame steps; `walk` now asks again
  (headless_testing.md#a-walk-dropped-on-a-slope).
- Gnarl race, measured 12-21: lost 1 in 13 traced runs (temp/si_two_clean/race_3_4.txt): the growing Gnarl stood on Grommok's marker or
  between him and it for 12 game s while Lewin and Syndelius went on to Go 3; a won race has all three at 2 within 3 s. Cause = the speed gap below: a
  folder's clips are baked for its FASTEST creature (creature_pipeline._speed_attr_by_folder), so the Speed-25 Gnarl runs ~401, not 236.
- Gnarl race (se03a_chamber1, ~1 in 2 early): Grommok shoved off marker / navmesh ramps; pick window (package needs StartMeUp == 5 for a
  moment; Papyrus EvaluatePackage is deferred, 0x9e81b0 -> 0x66ccf0 immediate 0); creature speed gap (shipped clip speed vs Oblivion formula).
- SE05 torture race (SE05QuestScript clears TargetRef between fragment write and Herdir's pass); se05_anya / caldana post-torture lines (victim
  in another cell); se05_mazaddha_confront ContainerMenu (suspect: player still sneaking); se06_torch; se06_battle (DeadSeducers off by one,
  Kaneh 1,734 away; suspect the totals race, 1/1 since its fix). FIXED 12-05: se06 totals race (quest_restart),
  se06_kaneh_plans (harness facing), se06_enter_passage redesign; SE05..SE06 10/10. se02_gatekeeper case placement 10/10.
- Engine job-list hangs (24i, 31b, 60a 31st, mq_final, mq_final10, mq_daily_c; QueuedMagicItem stuck at IOManager, 7 occurrences) and one graphics-device null crash
  (full3): recorded, dumps deleted. mq13_battle gateTimer crawl FIXED 12-05. walkf (11-21) "I've seen you" line drop (~1 in 5, SayLine 0.4 s
  accept window under pace; static script). Ma'zaddha eavesdrop needs sneak; detection level fidelity gap withdrawn.
- (12-22) mq15_cage FIXED (harness): the governor's 100 ms step let the player sink through the moving floor; cap now 90 ms
  (headless_testing.md#the-longest-step). Not collision: the cage is closed convex boxes, two-sided build identical.
- (12-22) mq16_to_temple_district, Martin on the palace landing FIXED (navmesh pin ICImperialPalaceMQ16 6 15). The mesh ran up to the
  parapets, so a partial path (Baurus, guards and the player across the stairs) ended against a wall: its finish line was y 63,322.8 and his
  body stops at y 63,327, so he walked at it forever. End y 63,313 and 63,318 stuck, 63,325 and 63,330 free. The earlier "pin refuted" note was
  a bad test (the end was moved while he stood past it). Same cell, same pin file: Prince Camarril's tomb (ICMausoleumMQ01, 25739 62299), a
  persistent ref the navmesh does not see; Martin paced into it for 1,721 game s in one replay. 10/10 replays on the shipped mesh.
  (12 earlier replays that day ran on the UNPINNED mesh: the instances had been built just before the pin shipped.)
- (12-22) MAIN QUEST IN ONE RUN: full4, new game to mq16_dragonfires, **92 of 92** (one game, nothing else of mine running).
  Runs before it: full1 8, stop ambush_a_baurus_warns; full2 91, stop mq16_to_temple_district; full3 51, then the MACHINE ran out of memory
  (145 MB free commit, three test games open), no case failed.
- (12-22) ambush_a_baurus_warns FIXED (converter): both of Baurus's lines were refused while he muttered and the conversation driver latched
  done without a word spoken (tes5_import_dialogue.md#a-refused-line-is-asked-again). Passed in full2, full3, full4.
- (12-22) se03a_chamber2 FIXED (converter, regression of the 12-22 arrival rule): Grommok let go of his copied package 128 units early, so its
  end block never ran (tes5_import_package.md#a-moved-traveler-lets-go-on-arrival). 10/10 replays, then si4.
- (12-22) mq16_to_temple_district, Martin freezing in the Elder Council Chambers FIXED (harness): the checkpoint at stage 21 left the player
  far behind, and `follow` stood the player on the door spot. mq16_elder_council is merged into it, `follow MartinRef 200`; a stopped escort is
  left and met again (headless_testing.md#a-stopped-escort-is-left-and-met-again). OPEN: whether the crowd can hold him at 60 fps.
- (12-22) se05_mazaddha_home (si4 stop) FIXED (converter): Ma'zaddha's "player is in another cell" check never ran once he unloaded
  (script_convert.md#a-poll-that-waits-for-the-player-to-leave). Not new: f1 needed 971 checks. While he stood there Herdir, sent after a
  player dropped under the town by `player.moveto <door>`, blocked the spur below the chapel steps and Ma'zaddha fell under the street.
- (12-22) si5 stop se05_caldana FIXED (case): every bolt of Herdir's hit the player, who stood on the line. The step aside Kithlan and Anya have is
  now in se05_mazaddha_torture and se05_caldana too (3/3 each).
- (12-22) si6 stop se05_eavesdrop FIXED (converter): the bolt's `PickIdle` threw the seated Ma'zaddha onto his pew (z 33, floor 2), where he
  stayed wedged (script_convert.md#an-idle-never-unseats-an-actor). Leaves the chapel: 6 of 15 before, 7 of 7 after.
- (12-22) si7, all of Shivering Isles on the away-poll and PlayIdle scripts: **92 of 92**.
- (12-22) full5, main quest on the same scripts: 90, stop mq16_to_temple_district. OPEN, two rare stops of that case, each about 1 in 25, both seen
  with the PC overloaded (steps at 90 ms); neither touches the changed scripts:
  (a) full5: the player's walk to the Temple stood at (23934, 58287), its path dropped on 4 asks in a row, for ~100 game s; a daedra
  killed the mortal Martin. 0 of 24 since. RULED OUT: the slope at 90 ms (the same walk without the battle: 9 of 9 on the first ask).
  (b) loop round t15: Martin wedged in the Council Chambers with the player 215 behind; five walk-offs did not free him (62 of 62 before).
  Next, on an idle PC: loop the case from mwtest_mq15_mankar in one game and end the runner (not the game) at either stop, to probe it live.
- Main-quest `mq16_to_temple_district` Martin escort (procedure -1; 1x test 0 of 2); mq05_astav Baurus cellar landing (deterministic from the
  save that caught him mid-door).
- Last full runs 11-30: main 94 of 95 (stop mq16_dragonfires, Ocato); SI 87 of 92 (removal build); 12-04 hello-gate run main 94 of 95, SI 26 + stops
  (se06_kaneh_plans: the harness facing, not the gate; ledger "flakes"). New Vegas new game 5/5 on the gate.

---------------------------------------------------------------------------------------------------------
# QUESTS -- NEHRIM MAIN (tes_runtime/tes/testdata/quests/nehrim_main)

USER 12-18: consistent automated tests for at least the first 10 quests (MQ00, MQ01Tate, MQ01Porim, MQ01, MQ02 ..
MQ07); fix conversion gaps, never work around them. USER 12-22: the goal now runs through act two, MQ14 "Ein
wahnwitziges Unterfangen" (A Mad Venture): two clean full chains on one build. New game = `questtest ... nehrim_main --new-game 3` (button 3 =
Nehrim). Build: `build --mod Nehrim.esm --mod TESGameSelect`.
- ðŸ›‘ USER 12-18 (furious, twice): the quest through the mine exit (MQ00) is hand-tested and NEVER fails: a failure there
  is the CASE or the HARNESS, full stop. Fix the case from the authored data in minutes; never probe the converter there.
  The last bit (player controls disabled at Merzul) occasionally flakes: a bug to find, never rerun past.
- USER 12-18: known from the last hand playthrough (may still exist): the mages kill the player instead of knocking the
  soap loose (NQ00Karick, karick_provoke_mage). God mode can hide it: check the mages' targets, not the player's life.
- Kim is the opposite sex of the player (KimFermaleRef for a male player); both start disabled and enable themselves
  from their own GameMode (TES4Polyfill.ShouldRunGameMode, script_convert.md#the-self-enable-deadlock).

## Ledger
| Run | From | Result | Stop / cause / fix |
|---|---|---|---|
| n1 (12-18) | NEW GAME (import + scripts rebuilt 12-18) | 3 | mq00_torch: console `equipitem` never reached the torch's OnEquip. HARNESS: `equip` step = Inventory Menu's EquipObject with the stack's ExtraDataList (Papyrus EquipItem passes none; headless_testing.md#equip-is-the-inventory-menus). CASE: 0000_chargen toggled `tgm` off under --fast (removed). Proof temp/nehrim_mq00_torch/proof |
| n2-n5 (12-18) | mq00_torch .. | 2, 1, 1 | HARNESS: `console` steps never had names resolved (resolved_line); `Dead Count: 2` unparsed (NUMBER takes `:`); snapshot sqv on TES4MQ00. CASE: lift trolls via `defend`; wheel: stand on the 3D marker and click the AXLE "Achse" 001BFC30 (the nameless hole 001BFC33 is not what the player clicks; my converter theory was WRONG, reverted) |
| n6-n10 (12-18) | mq00_leave_start_cave .. merzul_arrives | 4, 1, 1, 0 | CASE: mine legs placed by moveto (AI walk pinned at the lift top); grate marker within 100 (3D); stage 30 is set in Part05 (MQ00Marker01), not Part04; exit trigger crossed by walking past it; stage 45 is journal-only. 🟢 CONV: Merzul's StartConversation stalled 1,900 away (USER: ~50/50 by hand). StartConversation pool ForceGreet trigger = Find-anywhere (1,000,000) in dialogue/force_greets._package (tes5_import_package.md#start-conversation-seeks-the-player). Proof temp/nehrim_startconversation_far/proof; 10/10 from checkpoint |
| n11-n12 (12-18) | gate_tate_stops_player .. | 2 | CASE: Porim's greeting offers "Zeigt mir den Weg." directly (no "Arbeit"); MQ01PorimAIPackageMineMerre is an Escort, so the case `follow`s him |
| n13-n14 (12-18) | gate_follow_porim_to_merre | 0, 0 | n13 CASE: `follow` stops at a load door; the player takes door 00001BC2 after him (Fallout 3 cases' shape). n14: 🟢 CONV: Porim, on the escort root, reaches the unloaded Part07 ahead of the player and keeps a dead Escort (procedure -1) once it loads; reproduced 3/3; not the player in his path (150 behind: still), not `evp`; gate flip or `tai` off/on restarts him. EnableAI off/on (3 variants) and `evp` do NOT (WRONG, dropped). FIX TES4_StagePackageAlias OnCellAttach: the escort root's Escort branch is gated on not-in TES4EscortHold; the alias adds the actor for fEvaluateProcedureTimer (3.0 s), removes, evp (`EscortRoot`/`EscortHold`, hosts._listeners; tes5_import_package.md#an-escort-restarts-when-its-cell-attaches). Proof temp/nehrim_escort_load_door/proof |
| n15-n18 (12-18) | NEW GAME / gate_follow | 3, many | n15 still EnableAI build (stuck). n16 CASE exit_cave walk stalled after level-up box; n17 walk stopped 37 short of the trigger: now `moveto MQ00MerzulTeleportMarkerRef` + walk south past the box. n18: hold fix PASSES gate_follow (11 s) through karick_helmet; stop karick_merre_suggests_soap: Merre's greeting is a Goodbye line (no menu). CASE: ask Porim "Seife" (INFO 001A9DA9 sets 15) |
| n19-n20 (12-18) | karick_merre_suggests_soap / karick_tate_refuses | 1, 1 | n19 stop tate_refuses: Branick's SayTo NQ00Soldat01 silent, INFO had inherited GetIsID(quest NPCs). 🟢 CONV groups `_said_off_menu`: a script-said or say-only unreachable topic keeps no quest-NPC fallback (212 INFOs, all removals; tes5_import_dialogue.md#a-said-topic-keeps-its-speaker). n20 PASS; stop karick_provoke_mage: console `cast` needs a source |
| n21-n22 (12-18) | karick_provoke_mage | 0, 0 | n21 the spell hit a rock. HARNESS: `punch` ported to TES4 through Peers (MorrowindRuntime PlayerPunch, now game_calls_brawl.cpp in legacy/, target via PlayerTarget). n22 the punch landed (TrefferPlayer 2) but stage 21 never: 🟢 CONV GetAttacked was IsAlarmed() (stayed false) -> `IsInCombat() as Int` (command_rows; Papyrus has no attacked-flag read; 1 live site, NQ00MagierScript; script_convert.md) |
| n23-n24 (12-18) | karick_provoke_mage / siege_tate_task | 4, 3 | n23: whole NQ00Karick PASSES (punch, soap); stop siege_tate_task: CASE `expect` before the topic's result script -> `until`. n24 stop siege_gate_opens: CASE waited for Tate's "Die Verstaerkung" (INFO 001A2509 is a stage-35 GREETING, heard only by talking to him; soldiers reached 40 first) -> hear dropped, gate lock checked |
| n25-n26 (12-18) | siege_gate_opens | 0, 2 | n25 CASE: GetLockLevel stays 255 after Unlock -> `GetLocked == 0`. n26 siege_gate_opens, siege_mages_dead PASS; stop siege_reward: "no conversation is open" -- Bartulus, Malte, Kelrim all have Tate (0500E0F5) as combat target after every mage is dead. 🟢 CAUSE (probed in the kept game): Tate is in TES4ForceCombatVictims (05243942) from the mages' `StartCombat WachsoldatTateRef` (MQ01MagierAttackZoneTrigBoxScript, TateScript); the soldiers are in TES4ForceCombatAttackers (05243941) from their own StartCombat on the mages; the two factions are enemies, so every forced attacker fights every forced victim (TES4Polyfill.ForceCombatNow's "cross-pair contamination ... accepted between NPCs" is WRONG). Shot temp/nehrim_mq/shots/reward_fail.png |
| n27 (12-18, import 5) | karick_provoke_mage | 10 | 🟢 CONV per-attacker enemy factions: the queue's 32 slots each own `TES4ForceCombatAttackers<n>`/`Victims<n>` (combat_approach `_slot_factions`, TES4_CombatQueue `SlotOf`/`ClearSlot`; 65 records added, 0 moved; script_convert.md#a-forced-attacker-fights-only-its-own-targets). Tate's stage-35 `Say Greeting` (TateScript, I was wrong that it is talk-only: hear restored) now heard; siege_reward PASS. Stop porim_finds_player: Porim in SchattenrufMinePart07 on FindPlayer (stage 11), never left: the anywhere trigger was "near package start r 1e6", never true for a player in another cell. 🟢 CONV force_greet_inputs: trigger = near the PLAYER r 1e6 (tes5_import_package.md#find-the-player-anywhere) |
| n28-n29 (12-18, import 6) | porim_finds_player / porim_to_the_boat | 1, 0 | porim_finds_player PASS. porim_to_the_boat stalls 2/2 at the same spot (-51877 -34063 z330): Porim's escort stands on the lake deck at the walkway's end. Not freed by hold flip, Must Complete cleared, moveto self, resetai; placed elsewhere he walks on, placed on the upper walkway he walks back to that spot. Daylight shot: the deck's south/west sides are a plank wall with a railing (the authored pathgrid dead-ends on the deck); the shipped navmesh linked the deck (329) to the ground west/south (~300) across that wall. 🟢 NAV PIN cell NehrimWorldspace -13 -9 (0000457C): deck rebuilt with a notch along the wall and over the rock, mesh_clean 0/0/0/0, 1 component, 0 pathgrid split. TOOL fixes: engine_check takes an unnamed exterior's FormID; pin_region drops an empty notch leftover and names a part that fills with nothing |
| n30-n32 (12-18, plank pin) | porim_to_the_boat | 0, 0, 0 | n30 oscillates at a DUNPlank01 barrier (-53100 -34200): second pin (planks) in the same cell. n31 swam into the lake (water flags present; vanilla meshes lake beds too, median depth 140). n32 land route stalls at (-53920 -34299) beside more DUNPlank01 refs. Ruled out: refused-path class (moveto self, resetai, Must Complete off: nothing), connectivity (reach ok), race. 🟢 CAUSE: TrapRottenPlank01 bodies are layer 10, keyframed, mass 100 (held until scripted); `_body_tris` dropped every non-pathing layer, so the navmesh ran through all 76 plank refs on the route. A collision_extract rule (held bodies block on any layer) was built, then REVERTED: USER 12-19, collision extraction is part of the navmesh generator, NEVER change it; route stalls get pins. Import 7 |
| n33-n35 (12-19, imports 7-8) | porim_to_the_boat; NEW GAME | 0, 1, 21 | n33 stall inside my plank pin (drawn on the old collision): both my -13 -9 pins REMOVED (import 8). n34 porim_to_the_boat PASS with no pins (proof temp/nehrim_held_planks_navmesh/proof). 🛑 The rule changes 7 of 8 PROTECTED SchattenrufMine cells (254 planks used as mine timbering; Taverne, no planks, unchanged; area -0.34%). n35 new game: every MQ00 case passes, stop gate_follow_porim_to_merre: Porim at the Part07 door (3515 1209), escort current, procedure -1, hold flip and `tai` do not free him. pathfind: shipped mesh breaks 42 apart at (3650 1169)-(3687 1190); old ESM routes through. A fresh generation is connected there: the break is the seam of the USER's Part07 pin (frozen 3427..4674 x 1119..1361) against the regenerated neighbors. Asked the user (WRONG: autonomous); USER: no generator change. Rule reverted, my two -13 -9 pins restored, the third plank barrier gets a pin |
| n36 (12-19, import 9 + fence pin) | porim_to_the_boat | 1 | Import 9 on the reverted code: protected + pinned mine cells 0 changed, Part07 route whole. The boards are a FENCE (posts 00049225 every ~410 at y~-34300, x -54909..-52482, TrapRottenPlank01 triples between) the shipped mesh runs between the posts. NAV PIN cell NehrimWorldspace -14 -9 (0000457B): notch strip post to post Â±25 (pin_region box -55037 -34437 -53268 -34167, band 400 1200, floor step 30, margin 24, thin 20; 404 tris / 97 voids), baked by mesh_to_esm (NAVM 012951BF 1711 tris). 1 component, 0 PG split, 0 overlaps/T; the 2 slivers are shipped generator triangles kept verbatim (same in the pre-pin ESM). porim_to_the_boat PASS (proof temp/nehrim_held_planks_navmesh/proof) |
| n37 (12-19) | NEW GAME | 7 | stop mq00_lift_rides (Storyvar stayed 6): CASE. StartCelleAufzugTriggerZone01 is TrigZone01 x0.36 (bhkBoxShape 2.97 x 70 = 75 from center, x 1682..1832); `walk` to its center stops within 128 and stood at x 1855, outside (passed in n35 by luck). Case walks to floor point 1650 -100 5925 past it: 3/3 from checkpoint |
| n38 (12-19) | NEW GAME / mq00_gondola | 9; 0/3, 0/3, 1/3, 3/3 | stop mq00_gondola: Gondelvar stayed 6, controls frozen. 🟢 CONV: the gondola glides ~240 units a pass at test speed and skipped the 182-unit Var07 window (TES4 tests every frame). FIX swept GetDistance in moving polls (expr `_swept_distance`, TES4Polyfill.SweptDistance; Nehrim 81 sites, FO3 1). Tries: `1.0e30` literal (compile), `afMemo == None` (runtime cast), 2 s real-time staleness (WRONG: real time runs ~11x at test speed) -> pass counter. 1/3 then: 9 but not 10; authored race, SchattenrufGondelHalterungScript's own 45 s timer enables V02 and stops the gondola at Timer 44.40 (x 8985, ~9057 in Oblivion), so pass length decides the shortfall; my first sweep read 7 natives a site. Sweep now 1 GetDistance a site (triangle from two distances, shared mover position): 3/3 + kept run (x 8948, 209 from the arrival marker, needs <= 300). Proof temp/nehrim_gondola_marker_skip/proof |
| n39 (12-19) | NEW GAME | 21 | every MQ00 case PASS (gondola in chain). Stop gate_porim_calls_out: "He, Ihr da!" never heard. CASE: `approach` put the player inside MQ01PorimScript's 750 call range and his Find greeting (MQ01PorimAIPackageMineWallGreeting) in one tick, the greeting cut the call; the player now waits at the gate and Porim walks up (~1,840): 3/3 from checkpoint. Drafted kim_to_sanktum (MQ04 61-70) and 1000_mq07_stormwend (MQ07 4-80) |
| n40 (12-19) | gate_porim_calls_out | 15 | stop siege_gate_opens: Tate's stage-35 `Say Greeting` ("Die Verstaerkung ist da!") never heard, 0 of 2 (chain + checkpoint); at tick 1 Tate was saying his combat grunt "Argh!". 🟢 CONV: TES4's Say cut in on the line being spoken, Skyrim drops it; TES4Polyfill.SayGreeting now waits for an actor speaker, holds TES4ScriptedGreeting only around each ask and re-asks (SAY_REASKS) until the line begins (`_AwaitLineStart`, shared with SayLine); activators keep the single Say. 3/3 from checkpoint. Sites: Nehrim 3, Oblivion 2, FO3 12 (actors: CG02 Andy, MS01 kids), FNV 11 |
| n41 (12-19) | siege_gate_opens | 3 | FO3 CG02 regression 6/6 on the new SayGreeting. Stop porim_finds_player "no conversation is open": the soldiers killed every mage ~40 ticks after the gate opened, MQ01Tate 40 -> MQ01Porim 10/11, and Porim's force-greet (INFO 0000877A) began inside siege_gate_opens; the checkpoint save at its boundary closed it. CASE: gate, mages dead, Porim's greeting and "Gehen wir." are one case now (porim_finds_player removed): 3/3 from checkpoint |
| n42 (12-19) | siege_gate_opens | 1 + GAME HUNG | merged case PASS (Porim's greeting, "Gehen wir.", 14). The checkpoint save then hung (bridge: request not processed): main thread in the job-list wait (ID 91402, spins until the list is done), job thread 14 in a path-manager search (0xd00edb -> 0x11d7e18 -> ID 90396 -> 47074 -> 50180/50063..50090 -> 90439 -> 92993..93009), as Porim's escort from SchattenrufMinePart07 to the boat began. Offline pathfind mine door -> boat is clean (via my fence pin 012951BF). Same case with its save once more: saved, PASS. 🛑 OPEN, see the Nehrim OPEN list |
| n43 (12-19, import 10) | siege_reward | 2 | siege_reward, porim_to_the_boat PASS. Stop porim_boat_ride: player seated, Porim 476 from MQ01BootPorimStuhlRef on MQ01PorimAIPackageBootFahrt (Find of that chair), procedure -1, `evp` no help. 🟢 CONV: `_find_by_ref_sig` made a Find of a placed seat SitTarget, which never walks; it now goes through `_sit_in` (TES4SitAt / Sit round the seat) as Travel and UseItemAt to a seat do (27 Nehrim, 17 Oblivion PACKs; test test_find_at_a_placed_seat_walks_there_and_sits). Import 10: 27,491 records, 0 errors. The old checkpoint still fails: the seat is host alias 47, new in this build, and a quest loaded from an older save keeps its old aliases (end-user state, as first_blade). Proof by NEW GAME (n44) |
| n44 (12-19) | NEW GAME (import 10) | 39 | stop porim_boat_ride (Find-at-seat build): Porim stands ~500 from MQ01BootPorimStuhlRef, procedure -1. Probes: set at the seat entry he sits and the ride reaches 20. A diagnostic `moveto` of Porim deadlocked the kept game (loader thread holding spin lock SkyrimSE+0x319c2a8, AI job thread waiting on it): my probe, game stopped |
| n45 (12-19) | porim_boat_ride | pin: 0/1, 0/1, then 8 of 9 | The boat MQ01BootRef and the seat are PERSISTENT refs (cell 00000F9F), so 0000457D's navmesh never saw the boat: 11 triangles from the pathgrid floated 20-58 over the lakebed. NAV PIN 0000457D: deck at the boat's own collision z 22 (x -48872..-48648, y -35556..-35456), boarding tongue over the gunwale (top z 58, pier 57-65) along pathgrid 15-16, sacks/crate notched, seat left on the mesh (a notched seat failed); 0/0/0/0 plus the one sack void, 1 component, 0 PG split. TOOL FIX navm_patch.carry_water_flags: the water plane came from wet triangles' highest corner (a shore triangle's 59), flagging the z-22 deck Water; now from wet centroids, as the generator flags (test_a_shore_triangles_high_corner...); my earlier pins 0000457B/C checked clean. Placed on the deck Porim walks and sits; from the pier he did not (before the seat was unnotched). Pin alone: 2-4 of 10. 🟢 CAUSE (case `run` samples every 0.3 game h, 6 runs): Porim stood ~460 from the seat on BootFahrt, procedure -1/49, 3 game min to 2+ game h, then walked and sat at once; vanilla Sit's Find beside its Travel stalls from there. Wrong: queue cap (cap 100000 still failed), Find-reach dead band (Travel to the seat beside Find still failed), old checkpoint alone. FIX sit_at: Sequence { Travel to the Sit Location, vanilla Sit }, the converter's seat location radius 0 (SEAT_SEARCH_RADIUS; vanilla TG08BMercerWaitsAtStatue); root input layout unchanged. Import 13, checkpoint refreshed: 15/15 (one extra startup exit, see OPEN). HARNESS: test_instance --ini now overrides FAST_INI. Proof temp/nehrim_porim_boat_seat/proof |
| n46 (12-19) | porim_boat_ride | 1 + GAME EXIT | boat ride PASS in chain; 2 s after its checkpoint save the game faulted (see OPEN: XHOR mount crash). Repro from the checkpoint: no fault, but porim_abbey_reached FAILED twice: (a) CASE: MQ01PorimAbteiScript (on MQ01AbteiMarker inside AbteiTirinAbtei) sets 30 only with the player in there -> case takes door 000017BB. (b) Porim MovementBlocked (engine type 36) in the shore bushes 64 from the player. 🟢 CAUSE: MQ01BootScript moves boat, player, Porim to `start + Timer * M`, stops at `Timer >= 63`; a pass covers ~3.3 s at test pace, so the last pass carried all three up to 640 past the landing (boat at x -35817, the authored MQ01BootIdleRef at -36453). FIX script_convert/timer_limits.py: a GetSecondsPassed step a later `if` of the same body tests with `>=`/`<=` goes through TES4Polyfill.StepTo (lands on the limit, as TES4's per-frame test did; script_convert.md#a-timer-stops-at-its-limit). Sites: Nehrim 452 steps/207 scripts, Oblivion 66/54, FNV 103/63, FO3 26/19. Scripts rebuilt for all 4 masterless + Translation.esp, 0 compile failures. The old checkpoint has the overshoot baked in: refreshed (boat_ride + abbey PASS), abbey 3/3. Proof temp/nehrim_boat_overshoot/proof |
| n47 (12-19) | handin_aratornias | 2 | handin_aratornias, sanktum_vanmiria PASS. Stop pilgrimage_inscription: CASE, the inscription 001A3DC3 is not persistent, so a console moveto finds nothing until its cell loads -> `cow NehrimWorldspace -2 -5` first. PASS |
| n48 (12-19) | pilgrimage_inscription | 1 | stop pilgrimage_shadow_world: Sarantha's "Willkommen, Schattengeborener" never said. 🟢 CONV: MQ02TriggerSaranthaSCN says it from the trigger itself (`say MQ02SaranthaOff 1 "Sarantha02" 1`, no receiver), so the speak-as path (named emitters only) made a plain `Self.Say` on a voiceless trigger. FIX: every placed reference whose base runs such a script is an emitter keyed `ref<FormID>` (speak_as `_self_sites`); the script names `TES4Scene_self_<voice>_<topic>` (commands.say, SELF_EMITTER); each reference re-declares its base script in its own VMAD bound to its own scene (object_scripts `_plan_self_speakers`, as 3,779 of Skyrim.esm's 4,383 scripted placements do); REFRs now read planned VMADs (world.py); quoted voices parse. Nehrim 55 speakers (40 scripts), FO3 12; Oblivion/FNV 0 sites. Reimported Nehrim + FO3, scripts rebuilt (Nehrim, Translation, FO3). CASE: the line comes 2 s after arrival, so its `hear any` moved into pilgrimage_inscription; Sarantha's greeting is Goodbye + Say Once (no menu) -> `activate` + `until` 10. Proof temp/nehrim_self_speak_as/proof |
| n49 (12-19) | pilgrimage_shadow_world .. | 3 | shadow_world, report_vanmiria, wait_for_night PASS. Stop observatory_merzul_greets: Merzul's StartConversation disables the controls and opens the birthsign menu; the case held it. CASE `pick <BSGN FULL>` answers MorrowindBirthMenu; his greeting is Goodbye + Say Once -> `activate` + `hear` + `until` |
| n50 (12-19) | observatory_merzul_greets | 0 of 3 then PASS | Merzul never greeted: on MQ03MerzulPackageTravel01 (Must Complete Travel) StartConversation waits for the Travel to end. evp, moveto self, moving the player: nothing; `resetai` opened it at once. TES4 StartConversation replaces the running package (fnv_decomp), Must Complete is about the schedule only. 🟢 FIX TES4Polyfill.ForceGreet: FillPoolSlot returns whether the actor took a new slot; if the package has not changed 0.1 s later and no dialogue is open, SKSE ResetAI (tes5_import_package.md#start-conversation-replaces-the-running-package). Scripts rebuilt for 4 masterless + Translation, 0 failures. Checkpoint refreshed: greets PASS, tells opens the conversation |
| n51 (12-19) | observatory_merzul_tells | 0 | stop: `ask "Erzählt mir mehr."` not listed though listed. CASE FILE: 0600's two `ask` lines were double-encoded UTF-8 (C3 83 C2 A4); repaired (no other case file had any). Oblivion regression of the ForceGreet change (instance 2): ms48 7/7, mq06 5/5, mq05 5 then mq05_sewer_plan: player met Baurus OUTSIDE the inn (72 moves him onto MQ05BaurusStage72 by the street door; his wander package walks him back in) and the case takes the inn door -> CASE `until` Baurus in the inn (WRONG, reverted: see the obl regression row) |
| n52 (12-19) | observatory_merzul_greets (merged) | 0, 0, 1, then 0/3 | Merzul's StartConversation fires as the greets checkpoint saves and the save closes it: greets + tells + farewell are ONE case (farewell is Goodbye lines: `bye if open`). His poll's "die Sterne stehen gut" (MQ03Merzul01) was dropped in 3 of 4 runs. WRONG theory, REVERTED: the lost-OnEnd fallback firing early (WaitHeard, real-time wait): stage 10 came 1-2 s real after the greeting began in every run, the fallback needs >= 5 s real. MEASURED cause: the Say's line begins ~1 s real after it is issued (tick 8 -> 26 at 5.3x), after the 5 + 3 game-second timers have opened the stage-15 conversation = the open 'a line starts in real time' item (headless_testing.md#a-line-starts-in-real-time), test speed only. The case no longer hear-checks that line. Proof folder temp/nehrim_line_end_fallback_fast is of the reverted theory |
| obl regression (12-19) | mq05_baurus_meeting..sewer_plan | meeting PASS, sewer_plan 0 x3 | Not the ForceGreet change: since the player-anywhere Find (n27), MQ05BaurusMeetPlayerAtSewer (Find player at MQ05 == 72) brings Baurus to the player, so the meeting is wherever the Gwinas case left the player (Palace district in the checkpoint). HARNESS: TestDistance measured across worldspaces (Papyrus GetDistance) and `follow` put the player at Baurus's palace-side trail inside Elven Gardens (the wall void at z 3316). FIX legacy/game_calls.cpp TestDistance: different PlaceOf = unreachable. CASE: meeting starts at MQ05BaurusStage72 (Luther Broad's street); sewer_plan follows until Baurus is in 01 (GetInSameCell flips at every exterior border) |
| n53 (12-19) | acorias_task .. | 7 | acorias_task .. fortress_kim_frees_player PASS. Stop fortress_gear_chest: Kim's stage-60 Goodbye greeting (INFO 001D85B3) re-opened every ~110 ticks, the player never left the cell. 🟢 CAUSE: TES4 binds `||` TIGHTER than `&&` (Oblivion.exe operator table at 0x708d2c: && 1, || 2, comparisons 3; same in FalloutNV.exe and GECK); the lexer used Papyrus order, so MQ04ScriptFestung `( state == 18 ) && ( KimMale < 200 ) || ( KimFemale < 200 )` re-ran StartConversation whenever a female Kim was near. FIX lexer PRECEDENCE (TES4, parser) vs PAPYRUS_PRECEDENCE (emitter parens); 32 scripts' trees change (Nehrim 14, Oblivion 3, FNV 14, FO3 1), each now as authored (script_convert.md#18-operator-precedence-encoded-twice; tests/test_tes4_precedence.py). Scripts rebuilt for all 5, 0 failures |
| n54 (12-19, import 14) | fortress_gear_chest .. kim_to_sanktum | 1 + 3/3 | n53 cases: trade + frees merged (`bye if open`), gear chest by moveto, 0700 PASS to 61. Stop kim_to_sanktum: Kim stayed at the chest, house trigger never set 65. 🟢 CAUSE: MQ04KimFollowPackagePlayer is `GetStage == 60` and nothing of hers holds at 61; TES4 PackageList::FindCurrentPackage returns the CURRENT package when none passes (fnv_decomp 0x0067e780), Skyrim drops to the default list. FIX keep_current.add_keep_copies: every listed package that can stop holding gets a `<EDID>Keep` copy (unowned, any time, gated only on GetIsCurrentPackage original/own copy/itself) at the end of the actor's list, allocated in finalize after every other generated id (allocated in the package plan, 2 of 1,283 took an existing DLBR's and NAVM's FormIDs: moved; now 0 moved, only +1,283 PACK, ~966 NPC_). Case: Kim's farewell is Goodbye + Say Once -> `bye if open`. Proof temp/nehrim_kim_keeps_follow/proof |

| n55 (12-19) | narel_chase (ladder ramp + walkway pins, NAVM 01889CA7 832 tris, 0/0/0/0) | 0 | Narel climbed the ramp and reached marker02 (35) in mq05_7; mq05_8 stopped at tick 396: escape box "Der Dieb ist Euch entkommen." the tick the player came out of Reman's house, Narel already at MQ05NarelMarker01 6,100 away (MQ05NarelScript escape: player outside, Narel outside, > 3500). Stage 25 to the player outside took ~2 s real (~50 game s); OPEN, see the harness rows |
| harness (12-19) | mq00_gondola, AUTHORED (unswept) script loose on instance 3 | 3 of 10 -> 6/6 | 🟢 HARNESS: a script stack makes one ObjectReference (delayed) native call per VM round and a frame runs ONE round (job-list jobs: SkyrimVM update 53926 via job 39074, tasklets 53927, delay functors 53928/53929), so at the governor's ~61 ms step a poll pass spans 3.45 game s (13 passes per 45 s ride, counters read with `sv`) against ~0.9 s at 60 fps. FIX legacy/game_calls_query.cpp VmUpdateHook: the update job runs one more round (tasklets, functors A, B, update) per further 1/60 s of the step, within 1/4 of the frame's real time at the target speed: 49 passes, 0.92 s, gondola stops at x 9057 (Oblivion's), speed 20-35x. WRONG first: raised fUpdateBudgetMS (0/2), rounds from Main::Update's call (gated, never ran), rounds without tasklets (no change). Uncapped rounds spiralled to 4x (step 100 ms, 5 rounds) in Oblivion chargen: capped. The sweep (n38) and StepTo (n46) stay: TES4 tests every frame, a 0.9 s pass still overshoots fast movers. Proof temp/harness_papyrus_rounds/proof |
| n56 (12-19, capped rounds) | NEW GAME | 40 | Every MQ00/MQ01Tate case PASS in chain (siege_mages_attack included). Stop porim_abbey_reached: Porim on MQ01PorimAIPackageAbteiTirin (current, procedure -1) on the stern deck of MQ01BootIdleRef (z 50-57; persistent + initially disabled, flags 0x400/0x800, so never meshed; only lakebed -50..2 under it). He stands up from MQ01BootPorimStuhlRef, which rode the boat into the hold (-36408, z 5), 115 east onto the deck. Player out of the way: no move. NAV PIN cell -9 -9 (000040B4): deck quad at the drop heights (50..56) + drop link to the beach (temp/nehrim_mq/idleboat_ops.py), NAVM 0167AD12 1483 tris; mesh_clean counts unchanged (all pre-existing generator ones). A/B from the checkpoint: pre-pin ESM FAIL (Porim on the deck), pinned PASS. Proof temp/nehrim_idleboat_deck/proof |
| obl (12-19, capped rounds) | NEW GAME | 41 | ambush_a_baurus_warns PASS (the 4x spiral is gone); stop mq05_astav = the OPEN cellar-landing item (failed from its checkpoint before this change) |
| n57 (12-19) | porim_abbey_reached | 6 | abbey 3/3 first (deck pin). Stop observatory_wait_for_night: Merzul (ref 001A670D) never left his study (AUSanktumTurmEnklave) for MQ03MerzulPackageTravel01 (22:00 4 h, Must Complete, to marker 001A685C on the roof). 🟢 CAUSE (kept game, AIProcess at actor+0xF8, level at +0x137): an actor never loaded this session is process level 3 (low); Skyrim's low process never moves him (a game day, 22:00 starts, Wait menu, `evp`, `resetai`, `moveto` self, disable/enable: nothing). After his cell loads once he stays level 1 and travels off-screen at once. The source's low process teleports a traveler after distance/speed while the player sleeps or rests, or while neither cell is buffered (fnv_decomp LowProcess::ProcessPatrolTravelingToNextRef). Must Complete only holds the stuck package (A/B ESM without it: same). Not keep copies (probed), not the harness. Actor.MoveToPackageLocation's work function (0x673d10) put the level-3 Merzul on the marker. n49 passed with a save chain in which his cell had loaded. FIX rest_travel.py + static TES4_RestTravel: on each Sleep/Wait Menu close, listed persistent actors with a Travel (Nehrim 514, Oblivion 1,309, FNV 1,386, FO3 690) that are off-screen on a converted Travel get MoveToPackageLocation (tes5_import_package.md#a-traveler-arrives-while-the-player-rests); imports 3 records each, 0 FormIDs moved (pinned NAVMs: same triangles, edge links reordered). CASE: the wait goes past 23:00 (his line says midnight; the last wait had closed at 21:56, before his window). An old save starts the quest after load, so its first waits ran unregistered: checkpoint chain refreshed. 3/3 from checkpoint. Only Nehrim cases rest/sleep. Proof temp/nehrim_merzul_keep_travel/proof |
| n58 (12-19) | observatory_wait_for_night | 11 | MQ03, MQ04 PASS. Stop reman_memory_spell: MQ05 stayed 6; runtime log "hit: 051CF174 struck by 051BCA24" = the spell hit ANCastleWallEx01Corner, not Reman (17:00 RemanPackageTravelGrab walks him through Erothin). From the checkpoint PASS. 🟢 HARNESS: `approach` waited a fixed 30 runtime ticks (1/30 s REAL each = 25 game s at 25x) to land, and the TES4 harness read requests every 0.1 s: Reman went round the corner before the cast. FIX legacy/test_game.cpp MoveLanding ends once the player stands within 64 of the move's spot (>= 2 ticks, no loading screen; 30 the cap); test_instance TES4_POLL_SECONDS 0.02, results parsed only when changed (headless_testing.md#a-move-lands-at-its-spot). Chain repro reman_task + memory_spell: spell struck Reman 1 s real after the approach (was 2 s). Proof temp/nehrim_reman_spell_wall/proof |
| n59 (12-19) | narel_chase | 0 x4 | Narel escaped 2/2 ("Der Dieb ist Euch entkommen." the tick the player left Reman's house). 🟢 HARNESS: step log (`test: tick N step K done`) showed `bye` + its fixed 30-tick beat took ~60 ticks = ~50 game s; beat now 1 game s, >= 3 ticks (test_runner kByeBeatGameMs/kByeFloorTicks; headless_testing.md#a-move-lands-at-its-spot): player out 3 ticks after bye, no escape since. Narel then stood at the foot of the Erothin wall-side plank stair (cell 0018DF70, MQ05NarelMarker02 at 2228 halfway up). Player drops: the persistent planks (woodplanks02, FarmHouseConstruction05; no collision in the generator's input) run x -28700..-28660 from z 2202 (y 91260) to the landing (z 2293, y ~91030); my n55 pin ended the stair at y 91140 with a 50-unit step onto the wall top. NAV PIN (temp/nehrim_mq/stairtop_ops.py, ops in two cells): east 0018DF70 stair top flight + step onto the landing, steep bridges and the wall-walk triangle over the stair removed; west 0018DF00 stair strip x -28700..-28672 (no mesh there at that height). 0/0/0/0. ab3: Narel climbed to y 91080 on the west strip and stopped where the only way on was an 8-unit wedge; ab4 (13-unit portal onto the landing): did not climb. Placed past the landing he walked to marker03 in 2 s. ab5: west landing carried to y 90880 so its border edge is the wall-walk triangle's whole 153-unit edge (running). Also seen: Erothin guards fight Narel at the stair foot (unexplained, OPEN) |
| obl chain8 (12-19, bye beat) | NEW GAME | 7 | stop ambush_a_arrive: Baurus below the world (z -81,661) 2 s after the chargen_secret_wall checkpoint (stage 19, the party sets off; Baurus at -641 in that save). No `bye` near it. CASE: secret_wall's checks moved into ambush_a_arrive (no boundary at 19). MW main (instance 3): chargen_walk_tip "no MessageBox opened": the tip box comes up while chargen_ship's checkpoint save waits for chargen's controls and is answered before the case; the DLL from before today's harness work fails the same with --checkpoints (passes without) = pre-existing. CASE: chargen_ship merged into chargen_walk_tip |
| obl chain9 (12-19, bye beat) | ambush_a_arrive | 33 | stop mq05_astav = the OPEN cellar item (MQ05 25, Baurus on MQ05BaurusLeaveLutherBroads); being worked |
| mw a2_4 (12-19, bye beat) | MW main NEW GAME chain | 57 | stop a2_4_prophecies: Mehra Milo 3.4e38 from the player. Not the bye beat (31 ticks, as the old 30). MoveMehra did PositionCell her to Holamayan; she then walked back across Vvardenfell to her Library of Vivec spot (low process, x 113926 -> 64619 -> library 3 1137). TEMP logs: she holds script slot wander0 (a ranged AiWander), and `AfterMoveIn` carried only a range-0 wander's marker, so the Sandbox around the Library marker walked her home; the chain passed only because its check came 1 s after the move. 🟢 FIX LegacyRuntime AfterMoveIn: a ranged AiWander whose centre is in another TES3 cell leaves its slot and idles at the new spot (OpenMW keeps the centre and finds no point there), new shared `InTes3Cell`; game_calls_ai.cpp + game_calls_move.cpp moved to legacy/. CASE: `wait 300` + Mehra still near after the topic. 3/3 from checkpoint. Proof temp/mw_mehra_wander_home/proof. Also seen: one GAME EXIT at startup before the bridge (skse64.log ends at message 8 to EngineFixes; n45 shape) |
| n60 (12-19, ab5 stair pin) | narel_chase | 0 x2 | Narel climbed the new stair in one run, but in both he FIGHTS and kills Erothin guards on the way (051E21F9, 051E3C26, 051E3C2A "killer 051BF7FD"), then stands at the stair foot or swims after a third. Theory: MQ05NarelFlucht01-07 carry TES4 Defensive Combat (0x400000, dropped by the converter); Narel tier 1 (aggression 20), BanditFactionFreundlich -100 with CityErothinWachen. A self Calm ability built and imported: Narel still attacked guard 051E3C29 560 from marker02. WRONG, REVERTED (code, docs; reimport): Oblivion.exe 0x64bf13 refuses a combat start only for a target beyond the radius that is ALREADY in combat and not fighting the actor, so dropping the bit is right for idle guards (package_ai_contracts.md). The guard fight is likely authentic (faction -100). |
| n61 (12-19, ESM restored to pre-defensive) | narel_chase | 0 | Narel reached MQ05NarelMarker01 (30), then fought Erothin guards (authentic: BanditFactionFreundlich -100 to CityErothinWachen, aggression 20; Oblivion.exe 0x64bf13 / FNV TryStartCombatAction refuse only targets already in combat) and the fight carried him OFF-MESH onto the pond bank west of the courtyard (cell -8 21, NAVM 0182FD4F tris 209/521/955/526/954/534; its south side ends in SHORT64 edges, 85/18 are dead ends). After the fight he stands there on MQ05NarelFlucht02 (current, procedure -1/49), and so does guard 051E1E51 placed there: the place, not the actor. Same placement on the courtyard (282/329) or marker01 runs to marker02 in < 4 s. RULED OUT by measurement: player in the way (player 2,500 away), Water triangles (predictor costs water; 521 dry), path-queue load (stuck guards disabled), portal width (>= 44 reaches everything), lookup height (282 at floor height works, 954 placed high fails), grid buckets (both sides of x -31013 work and fail), the Magieverbot trigger Obstacle flag (every Erothin zone disabled + area reloaded: still stuck). A clean 20-tri rebuild pin of the bank (0/0/0/0) did NOT free him: REVERTED (ESM + pins restored). Results vary between sessions (534 failed, then worked after a reload). Tool fix: floor_points.py resolves "<worldspace> X Y" through bake.resolve_cell. ðŸ›‘ OPEN, see the Nehrim OPEN list |
| mw b2 (12-19) | b2_escort | 0, then PASS | walk 94552 167450 1220 stalled at (94161 163383 -95) in shallow water with follower Sinnammu 056712DB 65 ahead on the walk line (follow PACK 0517381C, out of combat); slide rescue answered "on mesh". 🟢 HARNESS legacy/game_calls_ai.cpp StepPastFollower: a stalled AI walk with a player follower ahead within 160 and 64 of the line puts the player 110 past her and reissues the Travel (3 a walk; headless_testing.md#a-follower-in-the-way). Fired once at that spot, PASS. Proof temp/mw_b2_follower_blocks_walk/proof. Side: 7 of 13 kill ids "unknown form id" (refs not loaded; case passes) |
| obl chain7 (12-19, landing + poll) | NEW GAME | 10 | stop ambush_a_baurus_warns: Charactergen 26, Baurus 97 from the Emperor, CGBaurusToEmperor latched done, TES4NPCConvOblivion polling (chain 14 latched: its gate passes, nothing fired). The chain's checkpoint (saved at 26) failed again from load. Without the boundary save PASS; with it PASS once; 12 console saves across the conversation PASS (a save cutting a line: WRONG, dropped). CASE: the boundary sat at stage 26, where the NPC conversation starts on its own (not a moment the quest waits for the player): kill_assassins merged into ambush_a_baurus_warns (26..29 in one case), 3/3 from checkpoint, checkpoint refreshed. Which line the chain lost is unmeasured. Proof temp/obl_npcconv_save_cut/proof |
| n62 (12-20/21) | narel_chase | 5 of 8 since the exit fix | "Der Dieb ist Euch entkommen." at Reman's door (about half the runs). CASE: the player stood on the door's arrival spot (1358 2358) and blocked Narel's only way out; after 3 failed paths the engine's stuck rescue (MovementPlannerAgentWarp) put him 6,100 down his route (tes5_import_package.md#a-traveler-through-a-door-lands-on-its-destination). The player now steps in to (1000 2418). WRONG on the way: an engine difference needing a runtime hook (USER 12-21), harness waits in the house, `_entry_arm` (removed), a `follow` guard (removed). CASE: the sewer door 001BF828 lands 4,409 from marker07 (rightful escape); the way is gate 0020D78E, then 0020DDF0; the gate ignores a click for a moment after he passes (`wait 30`). 🟢 CONV `TES4Polyfill.OwnDistance`: a script's own `GetDistance X > R` is false while its reference stands in a cell that is not loaded, where Oblivion runs no script (script_convert.md#own-distance-after-a-door). HARNESS: step lines carry the game clock; `proof run` attaches the debugger only with `--crash` (it slows a chase to 2x) |
| n63 (12-21, import 11) | narel_chase, narel_hideout | see n62 | NAV PIN the canal landing (-29500 89150; cell -8 21, 0182FD4F; temp/nehrim_narel_exit/landing_ops.py): a guard Narel fought ran against its 28-unit north riser for good, so the fight never ended and Narel stood at the stair foot. Put at the south foot (14-unit treads) in the kept game he climbed at once; the mesh now enters there and lies on the measured floor (0/0/0/0); a guard on the same spot is up in 1 s. Proof temp/nehrim_narel_far_fight/proof. 🟢 CONV `OnDrop` ran for an item given or destroyed: Narel's answer adds the letter and removes his copy, `MQ05BriefScript` set 85 there and 80 never came (script_convert.md#block-type-guards). Proof temp/nehrim_letter_not_dropped/proof. 🟢 CONV `tes4stepto` typed Float: a `short` timer keeps its cast (Morrowind_ob 17,982 -> 17,984 compile). CASE: the greeting is awaited by stage 25 (its subtitle was missed once at test speed), each line is heard out before `bye`, narel_hideout takes door 001BF028 after him |
| n64 (12-21) | narel_chase .. melvin_task | 5 | CASE: a TES4 line flagged Goodbye ends its talk itself: no `bye` after it, and a Goodbye greeting is `approach` + `activate`, never `talk`. In Reman's house the player must face 280 (Narel comes down the west stairs; a force greet waits until its speaker was on screen). One silent GAME EXIT at the gate door, no dump: see n66 |
| n65 (12-21, import 12) | melvin_traces | 0 of 5, then 3/3 | Melvin stopped on the forest slope and only faced the player. 🟢 CONV: Skyrim's Escort procedure (0x45E360) waits whenever the PLAYER's own path to him comes back partial (radius 22.66, one cell-grid corner), at any distance; a player escort is now Travel while the player is near, else Wait (`TES4LeadWhenNear`, tes5_import_package.md#a-player-escort-travels; NPC escorts keep Escort). PACKs: Nehrim 68, Oblivion 27, FO3 23, FNV 8. WRONG first: player in front (a `follow` change, removed), a navmesh sliver (pin tried and reverted), mesh width. Proof temp/nehrim_melvin_escort_stops/proof |
| n66 (12-21) | melvin_golems_outside | 0 of 7, then 3/3 | HARNESS: `follow`/`defend` killed the parked golems from 3,400 away (now only within 2,048: headless_testing.md#defend-strikes-within-reach), and any auto-kill skips the authored fight: a golem dropped to 0 health cycles state 1 -> 0 for good and makes Melvin shout "Vergesst nicht" (MQ06Ruf5) over his own "Exzellent!". CASE fights as taught: below 50650 health, `strike` with the Golemdolch, below 50270, the spell Stoss. New step `strike`. WRONG first, reverted: TES4Polyfill.ForceGreet's reset, the voice timer (0x660a08), a refused conversation (0x5e0840 answers False for every Goodbye line, then it is simply said). GAME EXIT during a load printed 192 MB as the lowest free commit: launch waits for 8 GB |
| n67 (12-21) | melvin_inside .. mq07_to_the_ship | 10 in a row | CASE: Melvin enters the sanctum first, the player follows through the door |
| n68 (12-21, import 13) | mq07_voyage | 0 | 🟢 CONV: "You cannot sleep in this location" aboard the Bessy, stage 75 unreachable for a player. Skyrim's Can't Wait cell flag refuses sleep too, the source engines' does not; a flagged cell with a bed loses the flag (`base/bed_cells.py`, tes5_import_world.md#cant-wait-cells-with-a-bed): Nehrim 13 cells, Oblivion 1, FO3 4, FNV 3. Proof temp/nehrim_ship_bed_refused/proof. TOOL: `rest` resolves its bed's id |
| n69 (12-21) | melvin_golems_outside | 3/3 | 🟢 CONV: the bare topic menu after "Exzellent!": a force greet that ends in a Goodbye line may greet only once (`TES4ForceGreetOnce`, `packages/greet_once.py`). WRONG first: the authored flag, menu timing, a refused conversation. Proof temp/nehrim_melvin_bare_menu/proof. On that build every reached case passed (gate_porim_calls_out .. reman_report). CASE: siege_gate_opens merged into siege_mages_attack (its save fell between two lines under 1 s apart). HARNESS: a killed runner no longer orphans its game |
| n70 (12-22, import 14) | mq07_voyage, mq07_arktwend | 2 | 🟢 CONV: Captain Blei stayed on the Wellenfels dock: his kept Travel ran again after the script's MoveTo and walked him back. A kept Travel of a script-moved actor now holds only while he is over 128 units short of its destination (tes5_import_package.md#a-moved-traveler-lets-go-on-arrival): 213 PACKs. Ruled out: holding his AI with `tai`. Proof temp/nehrim_blei_left_behind/proof. CASE: `walk` to him, as `approach` teleports and hid the bug |
| n71 (12-22) | mq07_to_stormwend | 0 of 4 | (1) Blei; (2) CASE: a ladder's own point is under the floor, walk to its landing; (3) wedged between two shrubs at -29946 185690: 🟢 CONV every SpeedTree was solid; the source gives collision only to a tree with its own NIF or over 64 units of bare trunk below the lowest branch (asset_convert_speedtree.md#which-trees-are-solid; USER approved, exterior navmesh included). A pin around the shrubs was made and dropped again; (4) left the line at the cell border x -32768 and wandered at -33200 187450 with nothing solid and no fight there: to be rerun on the new navmesh |
| n72 (12-22) | mq07_to_stormwend .. mq07_silver_plate | 2 | n71 (4) was Kim standing in the AI-driven player's way: HARNESS steps past a follower, to its far side (headless_testing.md#a-follower-in-the-way; toward the walk's end and along the heading both failed in the vault). 🟢 CONV Arkt's lines 2 to 6 were silent: speak-as lines got the origin and GetIsID gates (tes5_import_dialogue.md#speak-as-lines-get-no-speaker-gate; 64 INFOs, proof nehrim_arkt_silent). 🟢 NAV PIN StormwendTurmgewoelbe: a 20-unit neck in the mesh by the ladder kept Kim from ever following (proof nehrim_kim_vault). 🟢 CONV Arantheal never answered Arkt: a quoted topic name was filed with its quotes and never bound (script_convert.md#quoted-names-register-bare; 11 Nehrim scripts, no other game; proof nehrim_arantheal_mute). CASE: MQ07 has no stage 107 (the freed plate is checked instead); the plate and the quarrel are one case, as no save is allowed between them. The collision cache fold also kept the soup of a mesh rebuilt without collision, so the first tree build changed no navmesh: fixed |
| n73 (12-22) | new game .. gate_follow_porim_to_merre | 21 (73 not run) | Regression of this session's TES4LeadWhenNear: Porim stood dead behind SchattenrufMinePart07's load door. The host alias restarted an escort on OnCellAttach only when its root was TES4EscortWhenNear. 🟢 CONV: the host also names LeadRoot (tes5_import_package.md#an-escort-restarts-when-its-cell-attaches); PASS in n74 and from its checkpoint; proof nehrim_porim_load_door. |
| n74 (12-22) | new game .. karick_tate_refuses | 27 | HARNESS `approach`: the front spot of an earlier talk was remembered after it had worked, so the next talk to an NPC that stayed put went onto it (player 0.06 from Tate; the engine's step-aside package, type 32, swallows clicks). Forgotten once the player is in reach. |
| n75 (12-22) | karick_soap_given | 5 | CASE: his script opens the reward talk itself; the case's click cut the line off after 1 s, its OnEnd set 40 and the box came early. `talk` removed, `button 0` answers the box. |
| n76 (12-22) | karick_soap_given .. sildren_meet_kim | 17 | 🟢 CONV the player stayed restrained for good after the siege: OnEffectFinish read GetTargetActor() = None (script_convert.md#an-effect-end-names-its-target; 71 effect scripts in four games). Then siege_mages_attack: 🟢 CONV Tate's stage-30 shout lost behind his own combat bark (script_convert.md#a-greeting-comes-before-the-fight; the 12-19 open item; 1 site). Proof nehrim_tate_shout. |
| n77 (12-22) | siege .. observatory_wait_for_night | 10 | see n80. WRONG first: a wait dropped during TES4_RestTravel's sweep (changed, then reverted: that run had no wait at all). |
| n78 (12-22) | observatory .. narel_hideout | 14 | CASE: `follow` put the player 19 to 42 from Narel in the opening of gate 001BF51C; the step-aside package never ended there (evp freed him, he ran on). `follow NarelRef 60`. |
| n79 (12-22) | narel_hideout .. mq07_silver_plate | 19 | Arantheal still silent to Arkt. NOT the converter: 0 of the legs since n76 came from n74's new game; karick_soap_given's save was refused and its file of 12-21 was resumed (property None in the save, bound in the plugin). HARNESS: a refused save now deletes the older one (headless_testing.md#a-refused-save-leaves-none). |
| n80 (12-22) | new game .. observatory_wait_for_night | 44 | CASE: the clock already read 23:40, so `rest until 23:00` waited not at all and Merzul, whom only a wait moves (tes5_import_package.md#a-traveler-arrives-while-the-player-rests), stayed home. The player now waits on the roof until he comes: PASS from the checkpoint with one hour. |
| n81-n83 (12-22) | observatory_wait_for_night .. mq07_silver_plate, from checkpoints | 18, 9, 6 | n81: game exit after the golem fight, no dump. n82 CASE: mq07_captain walked to 125 from a 100 trigger -> moveto. n83 stop mq07_silver_plate: Arantheal mute in the quarrel. CONV: a speaking OBJECT script had no dialogue poll gate, so the quarrel ran under the open menu (script_convert.md#the-dialogue-poll-gate). |
| n84 (12-22) | mq07_silver_plate, mq08_acorias | 1, 1 | Quarrel heard; case waits 3000 for MQ07 140 (greeting is 48.6 s of real-time voice). CONV: Acorias's second line came 0.2 s before his first ended, was dropped with its SetStage 22, controls off for good (script_convert.md#a-line-the-script-waits-on). |
| n85 (12-22) | mq08_first_square | game exits in the fight: 7 of 9 runs; cause and fix in n87 | CASE: packages are Continue if PC Near, held while the player shares the cell (same rule in both engines): the player walks ahead. OPEN CRASH: SkyrimSE+0x7ec60d -> 0x5bd60e -> 0x5cad59 -> 0x5c35ec / 0x5c37bc, a projectile adding an effect to guard 051AC0E9 or 050043FC; spell 051B0D89 (2Feuerball); the list entry AND the new effect are freed memory. CAUSE (n87): two spells hit the same trigger box in one frame on two worker threads and corrupt its unlocked effect list. The early "box 0021FEA7 off: 3 exits in 4 runs" did not refute it: a second box, SanktumRemovePlayerTrigBox 00232828, covers the same square. Ruled out: the harness's extra Papyrus rounds; the zero-duration effect SpellEinschlag12Prozent (each still exits). Void runs: plain_1-3, plain_f, ship_b-d. |
| n86 (12-22, Nehrim rebuilt 08:57 by the creature session) | observatory_merzul_greets .. sildren_kim_agrees, then sildren_trade_himself | 6; 1 of 3 failed | CASE: MQ04 5 comes a tick after MQ03 25 from one result script -> `until 60`. OPEN: in sildren_trade_himself the player fell through the floor of SildrenFestung01 after the capture teleport (z -63,788,476; Kim stands at 7504), the game slowed to 0.1x and Kim never spoke; two repeats from the checkpoint passed with the player at 7504. |
| n87 (12-22, two-sided Nehrim meshes 10:07) | sildren_trade_himself, mq08_first_square | 7 of 9; 4 of 5 with memory | FIX: Nehrim built two-sided (its floors facing only down: ErothinKathedrale 9 of 12 drops fell, now 0; AlteZwergenwachtPart01 stairs 6 of 24, now 0); it does NOT stop the SildrenFestung01 fall (fell again once, floors there hold at 74 drop points). FIX: Kim held 2,000 from Solran while the fight package applies at 1,024, so she stood still with him cornered: 3 of 8 dead in 20 s, 29 of 34 with one reach for both (`script_convert.md#ranged-hold-radius`). FIX: the MQ08 crash, trigger boxes only actors touch (`asset_convert_collision.md#actor-trigger-twin`): 0 spell hits on boxes in two traced battles, no such crash in about 8. FIX: pin in MQ08SanktumWorld cell 00001096 (3900, 2960), slivers that jammed Acorias and four guards. CASE: mq08 squares move the player ahead. OPEN: the SildrenFestung01 fall; Solran once never reached his marker. A "GAME EXITED" under 500 MB of free commit is out of memory, not evidence. |
| mc5-mc82 (12-22/23) | mq08 .. mq11_soldiers_again | piecewise to MQ11 | FIX, each with its doc: held packages (`script_convert.md`), the path floor under a moved door (`tests/test_path_floors.py`), own-stage choices (`tests/test_own_stage.py`), solid trees (`asset_convert_speedtree.md#which-trees-are-solid`), conversation order. Pins: ErothinKerker02 (stair, spiral), Bergkloster and wrld 809 -33 5. |
| mc83-mc94 (12-23) | mq11_soldiers_again .. mq12_hidden_path | 5 | FIX: a cell's detached navmesh pieces are flagged as islands in NAVI, so Haimon leaves the mine platform (`tes5_import_navmesh.md#one-main-mesh-per-cell`). Pins: ZwergenHalle, ZwergenMinenLuftschiff, Aufzug. |
| mc95-mc133 (12-23) | mq13_dratis .. mq14_back_at_taranors | piecewise to the end of MQ14 | FIX: awaited lines (`script_convert.md`, "A line the script waits on"); a loose body enabled in the air falls: the great bell (`asset_convert_collision.md#a-loose-body-enabled-in-the-air`); IsCasting's variable names; script glides keep game time (runtime). |
| full1, mc134-mc136 (12-23) | NEW GAME; then checkpoints | 55; 7 | stop reman_memory_spell: CASE, the spell can miss: cast up to 3 times. stop narel_chase: CASE, begins indoors. stop melvin_golems_outside: FIX, outsize creature health wrapped negative in the engine's 16-bit sum (`tes5_import_actors.md#outsize-health`). |
| full2 (12-23) | NEW GAME | 63 | Silent GAME EXIT entering AltesSanktum, no dump. Every run now has a crash capture. |
| mc138-mc141 (12-23) | melvin_inside .. mq13_through_town | 21, 23, 6, 6 | FIX: a scripted touch cast stops 200 from its target, so Melvin is not wedged behind Reman (`script_convert.md#a-scripted-touch-cast-walks-to-its-target`). CASE: walk to the monastery's bridge. FIX: placements a million units out start disabled, the cave wall across the king's arch (`tes5_import_world.md#a-placement-outside-the-world`). |
| mc142-mc146 (12-23) | mq13_sewer | 1 | PIN: CahbaetKanalisationPart01 (`tes5_import_navmesh.md`, a pinned tunnel). WRONG first: placing the player off the landing (over the canal). |
| mc147-mc153 (12-23) | mq13_sewer_way_out .. mq14_back_at_taranors | 1, then 13 | stop mq13_lost_camp: Dratis mute after a cut line, HARNESS (`headless_testing.md#a-cut-line-ends-on-game-time`). WRONG first: "IsTalking is stuck" (it reads 1 on any idle actor). mc151 GAME EXIT, dump: FIX, slivers in collision, mostly the solid trees (`asset_convert_collision.md#float32-collinear-triangles`); full2's exit and n81's may be the same, not proven. CASE: his camp lines follow by timer and overlap at test speed, so progress is checked. |
| full3 (12-23) | NEW GAME | 55 | stop reman_memory_spell: CASE. `player.cast` flies where the player faces; `approach` ran on the tick the player landed and the landing undid the turn, so all 4 casts hit furniture. Lands first, then `approach` before each cast. |
| mc154-mc156 (12-23) | reman_memory_spell .. mq09_cellar_door | 28, 7, 1 | stop mq09_cell: HARNESS, my cut-line fix stopped Melvin's greeting (fixed). stop mq09_cellar_door: PIN, a false drop link beside ErothinKerker02's spiral stair (`tes5_import_navmesh.md`, a cut takes a false drop link; proof temp/nehrim_stair_drop). |
| mc157-mc158 (12-23) | mq09_cellar_door .. mq11_report | 0, 15 | stop mq09_cellar_fight: CASE, a soldier fought ghosted Melvin (`defend MelvinGefRef`). stop mq11_kalrador: CASE, the player's chance spot; he now waits where the fight was. |
| mc159-mc162 (12-23) | mq11_kalrador .. mq13_trimack | 12, 5, 6, 0 | stop mq13_through_town: FIX, a leader waits past a load door (`tes5_import_package.md#a-leader-waits-past-a-load-door`; proof temp/nehrim_leader_waits). mc160 GAME EXIT +0x3FF101 in mq13_trimack: FIX, idle trap twin (`asset_convert_collision.md#idle-trap-twin`; proof temp/nehrim_cloud_trap). mc162 ran under a breakpoint hit 1,073 times at the grate: "Da sind wir" not seen though stage 55 came, not a finding. |
| mc163 (12-23) | mq13_trebuchets | 0 | stop: Trimack MovementBlocked (engine package 36) at (-98302, 63242), two units from a cell border: PIN `wrld:000809 -25 15`, 13 triangles up to 60 below the slope and a 5-unit crack rebuilt on the terrain's heights. Placed there, he was stuck in 2 of 8 loads. |
| mc164 (12-23) | mq13_trebuchets .. mq14_back_at_taranors | 10 | PASS to the end of MQ14; old mesh held Trimack in 10 of 10 loads, the pin in 0 of 10. |
| full4 (12-23) | NEW GAME | 42 | stop pilgrimage_shadow_world: her greeting never came. CASE: one click a tick after the walk-up, before Sarantha had faded in, is ignored by the engine; a later click works. Nine one-click greetings now have approach + wait 30. |
| full5, mc165, mc166 (12-23) | NEW GAME, then the case alone | 48, 0, 1 | stop sildren_kim_hiding: placed kobolds and a shadow wolf chased deer into Sildren and Kim fought past the wait. CASE: defend Kim, wait for GetCombatState == 0 (IsInCombat prints words the judge cannot read: -1). PASS from the mid-fight checkpoint. |
| full6, mc167 .. mc171 (12-23) | NEW GAME, then melvin_task .. melvin_traces | 61, then 2, 1, 2, 2, 2 | stop melvin_traces: Melvin restrained in the loaded town. 🟢 CONV (regression of the leader-waits script): `MelvinRef.MoveTo` then `Player.MoveTo` attached his cell inside the script's 0.1 s wait, which then held him (traced: OnUnload, OnCellAttach, HELD); an attach now cancels the hold (tes5_import_package.md#a-leader-waits-past-a-load-door). Proof temp/nehrim_leader_held_after_moveto/proof |
| full7, mc172, mc173 (12-23) | NEW GAME, then melvin_golems_outside alone | 62, 0, 1 | stop melvin_golems_outside, no "Exzellent!": CASE, the player ran 3,500 ahead and killed golem 1 with Melvin 1,750 from it; his script needs to come within 950 of it (21), in the source too. The player now walks to where he leads (001C8853) and waits for 21. |
| full8, mc174 (12-23) | NEW GAME, then reman_memory_spell .. reman_report | 57, then 5 | stop narel_chase: CASE, it was 19:00, Reman at home; Narel (bandit faction, enabled at 10) and Reman (city guard) fought, a guard arrested the player for the trespass (authored: the scripts clear the crime gold at 15 and 20). The case now goes at noon, once Reman has left home. |
| full9, mc175, mc176 (12-23) | NEW GAME, then narel_chase alone | 57, 0, 1 | two stops at narel_chase. CASE: the player landed where Narel came through, he stood inside the player unseen and the engine held his greeting; the player now steps back and looks. The other stop (stage 20, never 25, a topic menu open) is the next row. |
| mc177 (12-23, two imports) | narel_chase .. reman_report | 3 | 🟢 CONV: a goodbye greeting left a bare topic menu open: the finished package starts over before Papyrus has run its line's result (greet step 0x46b7b0 hit twice). Goodbye greetings use `TES4ForceGreetThenWait` (tes5_import_package.md#a-goodbye-greeting-waits-for-its-result), 21 PACKs in Nehrim, 7 in Oblivion; the rule also named package type 7 for Ambush (9). WRONG first: the greet-once root alone, the Say Once flag over a reload, the case's setpos, Must Complete (1 of 6 without it). Fresh games: about 7 of 9 stuck, then 0 of 19. OPEN: 1 of the 19 still talking at stage 15 after 5 s, not seen in 10 more. Proof temp/nehrim_goodbye_menu/proof |
| full10 (12-23) | NEW GAME | 53 | stop kim_to_sanktum: Kim stood outside the house door, 65 never came. CASE: the player was moved first and Kim 96 game s later, already on foot after the player; such a moveto comes late or is undone (2 of 26 replays; moved together 0 of 49). Ruled out: Kim settled at the door (0 of 97), a Follow running when she unloads (3 of 3 arrive), the new greeting root (stage 65 not reached). |
| mc178, full11, mc179 (12-23) | kim_to_sanktum; NEW GAME; sildren_trade_himself | 1, 51, see next | stop sildren_trade_himself: CASE, `expect GetStageDone MQ04 60` ran one tick before the line's result. Every `expect` of something a result script sets is now `until 60` (stage 60: 600), in all Nehrim cases. Not the open floor fall: the player stood at 7504. |
| full12, mc180 (12-23) | NEW GAME; narel_chase .. reman_report | 57; 3 | stop narel_chase: HARNESS, at 90 ms steps Narel ran 247 past MQ05NarelMarker06 (his script wants 150) and a finished Travel never restarts. `follow` now puts a stalled leader back on the goal of its finished path (`headless_testing.md#a-leader-held-by-a-long-step`); seen firing once in 3 runs held at 90 ms, 96 past. The other two unfinished 90 ms runs were guard fights (authored) past a 150 s cap. |
| full13, mc181 (12-23) | NEW GAME; narel_chase .. reman_report | 57; 3 | stop narel_chase: HARNESS, Narel killed the last guard (051E3C29) and stayed in combat state 1 with no target for 79 game minutes: ActorState1 still said "swing 4" after the graph had left it. Clearing the bits in the kept game ended the fight and he ran on. `follow` now does that for a stalled leader with nobody to fight. Not Reman (combat state 0). |
| full14, mc182, mc183 (12-23) | NEW GAME; gate_follow_porim_to_merre | 21; 1; 1 | stop gate_follow_porim_to_merre: HARNESS, the player stood 45 from Porim at the mine landing, in his way; "walks off and comes back" (22 times) moved nobody because the trail of a cell just entered holds only that spot. Player set 300 aside by hand: he walked at once. The player now backs off in a line (`headless_testing.md#a-walk-off-without-a-trail`; unit test in test_runner_test). Not my alias hold (not restrained), not the mesh. |
| full16 (12-23) | NEW GAME | 73 | (full15 stopped by hand for a harness rebuild.) stop mq07_voyage: HARNESS, stage 75 came as `rest` used the bed again; the step ended and its Sleep/Wait menu stayed open, which pauses the game for good (log silent, main thread rendering). `rest` now closes the menu it opened (`headless_testing.md#rest-closes-its-menu`; unit test fails without it). narel_chase PASS on the way. |
| full17, mc186 (12-23) | NEW GAME; narel_chase .. reman_report | 57; 3 | stop narel_chase: HARNESS, at 90 ms Narel and guard 051E1CC7 ran off the street into the pool 475 below (-32493 93014; no navmesh) and swam there in combat for good. Put on the street by hand he killed the guard and ran on. A leader three step-backs do not free is now asked after like a sliding player (`headless_testing.md#a-leader-off-the-navmesh`; not seen firing in game: set in the pool on purpose, alone or with the guard, he swam out by himself). The overrun and swing corrections now leave a fighting leader alone. mc186: the overrun correction fired at MQ05NarelMarker06, the very stop of full12, and the chase went on (MQ05NarelMarker06 correction seen working). |
| full18, mc187 (12-23) | NEW GAME; siege_mages_attack | 34; 1 | stop siege_mages_attack: CASE, `approach` put the player beside Tate 3 ticks after the mine door, 9,000 units a player walks; the outside was still loading (0.6x for 7 s), and the stage-30 shout did not begin in any of `SayGreeting`'s nine asks (0.4 s each). First sound was Tate's "Argh!" 93 ticks later. The player now walks there. Not the 12-22 bark order. (Two hard restarts of the PC between full17 and full18: heat.) |
| full19, mc188 (12-23) | NEW GAME; porim_to_the_boat | 36; 1 | stop porim_to_the_boat: HARNESS, Porim stayed on the engine's step-aside package (type 32) for 5 minutes, 4 units past the end of its 36-unit path; not the player's distance (1,300 away: still), not his spot (set on the path's end: still); `evp` freed him, as in n78. `follow` re-checks a still leader's package only while it runs that one (`headless_testing.md#a-leader-held-by-a-long-step`). |
| full20, mc189 (12-23/24, Nehrim scripts rebuilt) | NEW GAME; sildren_trade_himself | 51; 1 | stop sildren_trade_himself, the OPEN fall of n86/n87, now closed. FIX: `Player.SetAngle Z 0` in MQ04ScriptBetaubung was a `TranslateTo` glide, which holds a position too and now and then put the player back at the hut's x/y/z after the teleport; a fixed turn of the player stays `SetAngle` (`script_convert.md#the-player-turns-without-a-glide`; one line in one Nehrim script, no other plugin). Ruled out: floors, a long or endless glide on its own. |
| full21, mc190 (12-24, Nehrim reimported 00:06) | NEW GAME; porim_to_the_boat | 36; 1 | stop porim_to_the_boat: Porim stuck at the plank bridge (-50224 -35572), the engine renewing its `movement blocked` package (type 36; `evp` does not free him). Every earlier run halted there 2-4 s and waded round. CAUSE: two held DUNPlank01 (00194A65, 00194A67; layer 10, dropped by `_body_tris` as in n30-n32) form a bridge; the mesh ran under it, the source pathgrid (nodes 40, 62, 61, 60, 43) runs over it. NAV PIN cell NehrimWorldspace -13 -9 (0000457C): strip on the planks at their measured z 33, gaps beside, nothing beneath; 0 overlaps/T/slivers, 2 meant holes; baked by mesh_to_esm. He now crosses without a halt (proof temp/nehrim_plank_bridge/proof). |
| full22, mc191, mc192 (12-24) | NEW GAME; porim_boat_ride .. | 37; 0; 21 | stop porim_boat_ride: CASE, the chair refuses a player in combat; with no halt at the plank bridge the player is at the boat before the shore's fight ends. `until player.GetCombatState == 0` first (`IsInCombat` answers in words and is never judged: mc191). mc192 stop narel_hideout: Narel walked in place against a pillar of gate 001BF51C (ErothinKanalisationSueden). CAUSE: the pillars belong to the door model sewerTunnelDoor01, and doors are no navmesh collision, so the mesh spans the whole tunnel. NAV PIN: both pillars cut out at the opening measured in game (y 2814..2888), 0/0/0/0. The likely cause of n78 too. |
| mc193 (12-24) | narel_hideout .. | 5 | narel_hideout PASS through the middle of the gate. Stop melvin_inside: Melvin fought the creature he summons for the player (24,900 to 50,000 health) for 25 game minutes, short of the beam (40). CAUSE: `ForceCombatNow` had raised his Aggression 0 to 1 for the golem outside and it stayed. FIX: `TES4_CombatQueue` gives it back once the fight is over (`script_convert.md#a-forced-attacker-calms-down`). |
| mafter (12-24) | melvin_golems_outside .. | 1 + GAME EXIT | OPEN crash 1.6.1170+0xbef31e (Havok 3-axis sweep, removing one physics system of 70 static bodies as the player leaves by MQ06DoorSanktum 0.5 game s after a `moveto` to it): bodies and their ids are good, the id list just built from them is all zero. Seen once. CASE: `wait 60` between the moveto and the door. |
| mafter2, m3, spurb, spura (12-24) | melvin_inside | stuck x3, then 1/1 | PIN: Melvin stands at (-77802, 26653) outside the sanctum on the engine's blocked package (type 36, zero-length path), game at 0.2-5x. The navmesh under him (cell -19 6) was a spur of 4 triangles up to 55 below the ground, touching the rest by one folded edge; moved 120 aside he walks in at once. Seven triangles rebuilt on measured floor (own pin `wrld:000809 -19 6`). Same save: old mesh stuck, new mesh PASS. Proof `nehrim_melvin_spur`; `nehrim_melvin_creature` after shot taken. |
| mc194 (12-24) | melvin_energy .. mq09_cell | 19 | stop mq09_cell: CASE. The quest ran on to stage 90 by itself, but Melvin's greeting was cut before its first word: `hear` turned the player to him in the tick his greeting opened. `wait 60` between a `walk` and the `hear` after it (6 places); `hear` counts lines begun during the wait. |
| mc195 (12-24) | mq09_cell .. mq11_kalrador | 23 | stop mq11_kalrador: CASE, the known 217 halt (OPEN list): the `walk` to the fight's spot ended where it began, 92 off, at the bad spot. The player now walks up to Kalrador. |
| mc196, trainb, trainb2, traina (12-24) | mq11_kalrador .. mq12_train | 5; 0, 0; 1/1 | stop mq12_train: FIX (conversion), the ride of 12 hours took 18 when boarded at 18:30: Nehrim.esm has no GameDaysPassed record, so its reads kept Skyrim's day fraction (`tes5_import_conditions.md#whole-days`; 9 scripts, among them the Bessy's voyage of MQ07). CASE: `rest 14` is now `rest 11`, so a ride over 14 hours fails. Proof `nehrim_train_ride`. |
| mc197, ldr_1-5, ldr_11-13, ldr_21, ldr_31 (12-24) | mq12_to_the_king .. mq13_through_town | 6; traced replays | stop mq13_through_town: FIX (conversion), Dratis ran on alone past the castle's outer door and was set down on an isolated balcony (the OPEN item of that spot): a town still in memory sends no OnUnload, so the hold never came (`tes5_import_package.md#a-leader-waits-past-a-load-door`; proof `nehrim_leader_balcony`). ldr_13 stopped at mq13_taranors_plan: HARNESS, the leader rescue got no interior from a TES4 run and answered from the outdoor mesh, under the floor (`headless_testing.md#a-leader-off-the-navmesh`). |
| ldr_41-43, st_11-14, balc, bp_before, bp_after (12-24) | mq13_dratis .. mq13_through_town | 3/3, 4/4, 1/1, 3, 2 | bp_after stop mq13_through_town: "Da sind wir" not heard though stage 55 came (next row). The player now stops 700 short of the grate and comes up once Dratis is there. |
| mc198, mc199, bq_before, bq_after, lamp_1-3, mute_1-33 (12-24) | mq13_dratis .. mq14_back_at_taranors | 0, 16 (to the end), 3, 1, 2, 2, 3, 14/14 | bq_after stop mq13_taranors_plan: PIN (own, `CahbaetBurgPart02`), Dratis stood pressed against a floor candlestick: the mesh ran through every lamp of the hall, and both stalls (ldr_13 the other) were at lamps on his route; three lamps cut out. Proof `nehrim_hall_lamps`. bp_after, lamp_1, lamp_2: Dratis mute after his first tour line, greeting included: only runs with `--proof` (3 of 5; 0 of 14 without), whose `shot` freezes the world as that line begins. Not a finding. |
| full23 (12-24) | NEW GAME | 16 | stop mq00_merzul_arrives (first time in 20 chains): eleven of twelve trolls dead, Merzul walking for good against a ledge in the pit at (4119, 10253, 7900), SchattenrufMinePart05, on his route to the last one. The mesh climbs 95 over 55 there (floor 7886 to 7938 over 40: 52 degrees); a walkable ramp lies 150 further east (tris 1094, 1095). OPEN, NEEDS THE USER: SchattenrufMine* is protected, so no pin. Not a dead end: the player can walk there. CASE: with one troll left the player goes over and helps. |
| full24, rc1, mc201 (12-24) | NEW GAME, then reman_memory_spell .. | 55; 1; 8 | stop reman_memory_spell: HARNESS, `player.cast` flew level over Reman, who stood lower (76 down, 110 away); every cast hit the house behind. The player is now aimed at the actor, pitch too (`headless_testing.md#a-cast-is-aimed`). WRONG first: the pitch in the runner's FacePlayerTo (Papyrus SetAngle drops an actor's pitch; reverted). |
| mc201, mb_1, w1-w33, we1-we2, wf1-wf3 (12-24, import + scripts) | melvin_golems_outside, melvin_inside | 0 of 2, then 3/3 | stop melvin_inside: 🟢 CONV, Melvin's bare topic menu again: the greeting step tested the distance to the player while its Goodbye line ran, so a player who walked off was followed and greeted twice (player 700 away + `evp`: 2/2; after the fix 0/3). `tes5_import_package.md#a-greeting-under-way-outlasts-the-distance`. WRONG first: the slot emptied late (delayed 2 s: no menu), a blow at the dead golem, creatures fighting him. Proof temp/nehrim_melvin_reopened_menu/proof. The import also carries the magic-effect fixes of the spellmaking work. |
| mc202, ws1-ws45, wc2 (12-24, own pin ErothinKerker01) | mq09_past_wolff | 23 cases, then 0 of 1; ws41-ws45 5/5; wc2 1/1 | stop mq09_past_wolff: PIN. The stair out of the guardroom had mesh 32 wide and 27 off the floor, its inner corner beyond the wall: Reman turned into the soldiers' dining corner, stood there and was warped later. EVERY earlier run raised the soldiers' alarm, which is a scripted game over that god mode hid. Pin follows the true slope; case follows him with `follow ... close` and expects `GameOver == 0`. WRONG first: the 330-unit hold after a step aside (one way to lose him, not the cause); a pin with a landing the stair does not have (3 of 4 alarms). Proof temp/nehrim_reman_stairs/proof. |
| full25 (12-24) | NEW GAME | 115 | stop mq12_hidden_path, two causes. 🟢 CONV: Roland's mule had left its marker and stood in the mine's exit, Haimon behind it for good: a TES4 Wander under 60 units STANDS at its marker, our radius-0 Sandbox strolls (225 Nehrim packages; `tes5_import_package.md#a-wander-under-60-stands`, before/after in temp/nehrim_mule_gate/proof). HARNESS: the results reader stopped at line 10,000, so the failure was never reported (`headless_testing.md#results-of-any-length`). WRONG first: Sandbox with every allow flag off (still strolls). |
| walls (12-25) | persistent refs cut the mesh: narel_chase, porim_abbey_reached, mq10_drawbridge, mq11_back_to_the_monastery, mq21_south, mq21_hideout, mq23_ruins, mq28_harbor, each run against the plugin before and after | no case fails only after | NAVMESH: persistent outdoor refs that stand all game cut it (`tes5_import_navmesh.md#persistent-refs-cut-nothing`); walk past `OstianPerformanceObjekt04Ref` 663 short before, arrives after. CASE mq10_drawbridge (failed 1 of 3 before, 4 of 12 after): the checkpoint can load Akarus standing at 364, outside his 350 greeting distance; one step nearer and he greets. `approach AkarusRef`, 10/10. The ledger's runs of these cases between 19:14 and 20:07 are partly on the OLD plugin. |
| pins (12-25) | mq21_south, mq21_hideout, narel_chase without the pins of persistent objects | 3/3, 1/1, 1 of 2 | PINS removed, the generator cuts these itself now: `SRGrenze`, `12 -11` (rune stone), `-12 -25` and the west patch of `Ostian` (guild). Kept: `Ostian` east, `-11 -24`, and the plank stair `-7 22`, `-8 22` (Narel stood at its foot, -29018 91454). |
| OPEN (12-24) | SchattenrufMinePart05 ledge (full23) | | The user allows own pins in protected cells at UNPINNED spots; this ledge lies inside the user's own hand pin (cellview, 09-28/29), so it stays theirs. A tested plan that cuts the strip and keeps the ramp: temp/nehrim_mine_ledge/pin.sh (28 triangles, mesh_clean 0/0/0/0). |

## OPEN
- mq28_harbor: Kim hangs at -46540 -93282 2087, the top of the plank ramp in `OstianTorW` (mesh triangles of 48 to 55 degrees, the ramp itself). Same place and same triangles with and without the persistent-ref cuts (1 fail old; 1 fail, 1 pass after 5 minutes new).
- mq21_south (1 of 2): after a random fight Callisto took the track by the cave door 0021EA63 and stood at -38 -77431; the planner names a 54-wide pinch at -241 -77414. Mesh there unchanged by the cuts.
- Oblivion, not run since 12-22, now fail on the plugin of 12-25 11:29 and on the current one alike: mq16_to_temple_district (MQ16 stays at 27), se06_battle (SE06Battle never 90), se08_passwall (SE08 never 20). Cause not looked for.
- (12-22, Knights.esp) `ND01PelinalGhost` (06000F88) fails to bind on NDPilgrim ("is not the right type"), cause not looked at. The six
  Anvil altars that did not bind either are fixed ([persistent overrides](../commentary/tes5_import_override.md#override-reference-flags)).
- (12-22, Better Cities) Not looked at: Cheydinhal's wooden battlements move and drop the frame rate (Jarl's report). Its missing window
  glass ([rest visibility](../commentary/asset_convert_nif.md#rest-visibility)) and floors ([two-sided](../commentary/asset_convert_collision.md#better-cities-floors)) are fixed.
- (12-21) A blow of the golem fight hit Melvin once and he turned hostile: the case should strike only with him out of reach.
- (12-21, n67) The game died once as the player was sent into AltesSanktum by console after the run; no dump (cdb had attached to the previous game). The case enters it without trouble.
- (12-22) `NEHRIM_MQ00TorchSchattenrufMineScript` calls EffectShader.Stop on itself twice a second for as long as the torch is carried (22,000 log errors in a test run); harmless, log noise only.
- (12-22) `TES4_RestTravel` ignores a wait that ends while it still sweeps its travelers (514 in Nehrim); not seen to matter, length of a sweep not measured. And a traveler whose hour comes while the player neither waits nor has him loaded stays home (documented gap): Nehrim's Merzul at 23:40 needs one wait.
- (12-22) an instant script effect's OnEffectStart can also find its effect gone: GetTargetActor() None, 75 times for `SpellEinschlag12Prozent` in run n79, so its start block does nothing. `akTarget` would reach it, but for a freeze the end could then run before the start and leave the actor restrained; not changed.
- (12-21) `TES4Polyfill.SafeGameModeGate` answers True on `Is3DLoaded` for an actor in a cell that is not attached (measured: Narel past the gate, 3D 1, attached 0), so any reference poll runs on there; only the far-distance test is guarded (`OwnDistance`).
- (12-21) an unfiltered `OnAdd` block has the same width as `OnDrop` had (it also runs when the item leaves); not measured.
- (12-19, n61) narel_chase stall: the engine paths no actor off the Erothin pond bank (cell -8 21, 0182FD4F) that the offline predictor and body test call walkable; cause not found (n61 lists what is ruled out). Side findings, not fixed: (a) tes5_import/base/obstacles.py flags TRIGGER volumes Obstacle (every MagieverbotZone*, MQ01MagierAttackZoneTrigBox; their scripts only disable themselves) -- the rule was meant for solid blockers; not proven to cause this stall. (b) NEHRIM_MagieverbotErothinTorScript.OnTrigger held 5,401 of the suspended stacks ("over our warning threshold" once a minute) while the chase ran in Erothin = the open player-trigger flood (script_convert.md#player-trigger-loop).
- (12-19, obl chain7) TES4NPCConvOblivion chain 14 (Baurus/Emperor, CharacterGen 26 -> 27) latched `_done14` with stage 27
  never set, once, in the run whose checkpoint was saved at 26. The driver latches after the last SayLine whether or not
  a line played (a drop returns 0 and moves on), so any lost line ends the chain for good; Oblivion's scheduler would start
  it again while the head's conditions pass. Not reproduced since (no save, boundary save, 12 saves); unmeasured which
  line was lost. The case no longer has a boundary there.
- (12-19, harness) First chains on the uncapped rounds: Oblivion stop ambush_a_baurus_warns (28 -> 29 never; speed 4x, the spiral) and Nehrim
  stop siege_mages_attack (Tate's stage-30 `Say Greeting` never began, the stage-35 line did); both PASS from their checkpoints and in the
  capped chains (n56, obl capped). Doc: headless_testing.md#papyrus-rounds-follow-the-step. porim_abbey_reached on the deck pin 3/3.
- (12-19, n54) Keep copies reach every TES4-family plugin (Oblivion, FO3, FNV): imported (Oblivion +5,498 PACK, FNV +1,675,
  FO3 +2,355; 0 FormIDs moved in any). Oblivion NEW GAME on keep copies: 48 PASS, stop mq05_sponsor (next item).
- (12-19, FIXED by pin) Oblivion mq05_sponsor: MQ05 stayed 79, Raven (MQ05RavenToTableRoom) procedure -1 at (491 2971)
  before gate 00060352. CAUSE: the shipped NAVM 0190E8F8 left the gate's closed footprint (the real opening, y 2957..3059
  at x 509..536) a hole and linked west to east only under the frame's south jamb (tris 43/75/101, y 2919..2985), where
  sewerTunnelDoor01's static frame is solid; from (450 3008) he walked back to the jamb and stopped (partial path).
  Measured with player drops: free in the opening, pushed out of both jambs. WRONG first: gate collision stuck closed
  (player stands at 524/548 on the centre line), XNDP on a non-load door (A/B ESM without it: same stall). NAV PIN
  ImperialSewersElvenGardens02: doorway filled (--extend the hole), both jambs notched (thin 14: thin 30 swallowed the
  notches), 0/0/0/0, 1 component; mesh_to_esm. Before/after temp/obl_raven_sewer_gate/proof. Why it passed 12-06 not known.
- (12-19, n46) GAME EXIT, AV at SkyrimSE+0x120db21 (1.6.1170, ID 92556+0x221) reading `[rcx+0x83]` with rcx = MovementAgentPathFollowerVirtual+0x48 = null; stack 92541 <- 92387 <- 91878 (MovementControllerNPC agent loop, vtbl+0x48) <- 37347 (actor update, the same 37347 <- 41302 path as the n45 boat-ride hang). The actor: 05208135, the donkey ReisenderBurgSteinfeldErothinBauern01EselWache (HorseRace swap) at (-51905 29270), far from the player; XHOR mount of the guard 01208134, whose Follow (TES4 Use Horse -> Ride Horse 1) trails the farmer 00208132 riding between two Travel places (Use Horse). Same shape as the Oblivion mq04 FallsRider/FallsHorse exit (OBL OPEN). Not reproduced from the checkpoint (1 run). Dump read and deleted.
- (12-19, n52) Merzul's three-response greeting (INFO 001A6F79/001EF202/001EF2FD, Goodbye, no menu): its responses 2-3 were heard in 1 of 5 runs under --fast, stage 10 1-2 s real after it began (real OnEnd; responses advance faster than their audio at test pace). Unmeasured at 1x.
- Checkpoints are NOT SAVED after a case that ends in combat (Skyrim refuses saves in combat): the next case resumes from an older save.
- (12-18, run n15) The carried MQ00 torch floods Papyrus with ~100 errors/s after the mine: "Cannot stop an effect shader on a None
  object" from NEHRIM_MQ00TorchSchattenrufMineScript.TES4_PollPass <- TES4_CarriedPasses <- OnContainerChanged (EffectShader.Stop on a
  None ref). A VM load suspect for later timing failures. Read 12-18: the torch's GameMode `sms` runs every pass once MQ00 > 27;
  the engine runs a carried item's script on a shared 3D-less stand-in reference at the holder's location (fnv_decomp
  InventoryChanges::RunScripts 0x004d2480, DAT_011c6444), so the source does nothing either: only the log differs. 31 of 87 Nehrim
  carried-pass scripts use Self in their pass (Oblivion 0). A fix must give carried passes that stand-in's answers, not skip lines.
- (12-19, n42) Game hang at a checkpoint save right after Porim's "Gehen wir." (escort Part07 -> boat starting): main thread waits the job list (ID 91402), a job thread sits in a path-manager search (IDs 90396 -> 47074 -> 50063..50180 -> 90439 -> 92993..93009). Not reproduced (1 of 2 saves there). Dump read and deleted. Compare with the engine job-list hang class in the SI OPEN list.
- (12-19, n45 hunt try 8) UNCONFIRMED hang during the boat ride (Porim seated, stage 16 and his line heard, 20 never): that run
  used questtest's default `--timeout 60`, so "runner did not finish" may be only the timeout; the bridge then reported "game
  did not process the request in time". A waiting main thread (0x5fc241) is the normal state (headless_testing.md). No probe ran. Job threads
  wait the spin lock (ID 13663) under 41343 <- 19799 <- 37313 <- 39174 <- 37347 <- 41302; the loader thread sleeps in 41290 <- 37972 <-
  37174 <- 40246 <- 19544 <- 13763 <- 19112 <- 20460 <- 18527; main thread in 35409 <- 36564 <- 36544. Same shape as my n44 `moveto`
  probe deadlock (moving Porim across cells). The ride moves MQ01BootRef with two seated actors (TranslateTo). Stacks
  temp/nehrim_porim_boat_seat/hang8.txt. 1 of ~14 boat-ride runs.
- (12-19, n45 rcsit4 run 6; again 12-22 04:26, 7 GB of commit free, no Windows event) GAME EXITED at startup before the bridge came up: skse64.log ends after dispatching message 8,
  no crash log, no dump (that run had no --crash-capture). Later repeats run with --crash-capture.
- RESOLVED (n18): MQ01Porim stage 7 (OnPackageDone) is set in the chain since the escort hold fix.

---------------------------------------------------------------------------------------------------------
# QUESTS -- MORROBLIVION GUILDS (tes_runtime/tes/testdata/quests/morroblivion_guilds)

## Fighters Guild advancement (0000) -- PASSING (3/3, 11-19)
- Eydis Fire-Eye (Balmora, TES4FemaleNord, rank 7) never listed Advancement: every Fighters Guild 1Advancement line
  inherited the voice set of NPCs in other guilds' lines. FIX: recorded-voice gate
  (tes5_import_dialogue.md#recorded-voice-gate). Before 0; after 3 runs in a row.
- Starts from `mwtest_mb_chargen_exit`. Fargoth's force-greet can land in the load gap: `wait 120` + `bye if open` before
  travelling.
