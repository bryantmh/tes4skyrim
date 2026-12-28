# E2E cases that stay green, and proof that is easy to take

Status: PLAN

Quest cases are end-to-end tests that stand in for a real player. Once a questline is green it is a fixed point:
a later failure means a recent change broke it. Proof exists so the agent sees (A) the bug happen and (B) the bug
gone, in game, and so the user can merge with confidence. Both rules have failed as prose: compaction drops them and
agents work around hooks that only check that a file exists. Every rule below is held by a tool or a hook, at the
moment the agent acts. Where an escape hatch exists, using it is allowed but always shown to the user.

## Evidence (measured 2026-12-19)

- **Proof was opt-in.** `proof_gate.py` fired only when `proof check` had printed a link in the turn; a session that
  changed converter code without `proof start` ended freely. 7 of 51 proof folders have a before and no after.
- **`proof add` took anything.** 29 of 51 proof tasks used `add`. Some were real game frames copied from fail
  snapshots (right content, no provenance); others were console text drawn as a PNG (`tt_db_chorrol_trigger`), a
  log drawn as a PNG (`nehrim_line_end_fallback_fast`) or a chart drawn from typed numbers
  (`better_cities_movement_deadlock`).
- **Framing is trial and error.** Across 203 transcripts the worst proofs took 53 `shot` calls (rg_opening), 28
  (fnv_sever_like_fnv), 24 (mw_mehra_wander_home), 20 (redguard_tavern, redguard_swords). Five sessions each wrote
  their own camera helper in `temp/` (`nehrim_mq/cam.py`, `fnv_limb/look.py`, `dismember/probe.py`,
  `tt_bugs/con.py`, `redguard_swords/probe.py`); none knows where the subject is, so the camera is aimed by hand
  (`setpos x -250`, `setangle z 281`, `fov 25`, `fov 35`) and checked by eye, round after round.
- **Timing is luck.** A moment is caught with `sleep 2.2; shot` (Fat Man), or four timed retries (Dagoth Ur's
  after). No clip or burst exists, so bugs that happen over time get one still.
- **Cases cannot take a shot.** No `shot` step exists, so the moment a case already reaches is rebuilt by hand, and
  the after rarely matches the before's spot or time.
- **No case keeps a pass history.** `questtest` deletes `mwtest.jsonl` at each start. "This case passed 3/3" exists
  only as worklog prose, the first thing compaction loses. 29 commits since 11-19 edited case files (one file 5x).
- **The worklog read gate forces reading, not remembering.** It makes a session read 600-800 lines, mostly a run
  ledger, and nothing connects them to the case about to be edited.

## 1. The case ledger (the runner writes it, never the agent)

**Tool: `tools/live/case_ledger.py`.** `run_cases` appends one line per run to
`docs/audits/case_ledger/<folder>.jsonl`: time, folder, the cases chosen (first/last), whether the run started at
the folder's first case, every case result `[name, ok, hash of its case block]`, whether the runner finished, and
the instance build fingerprint (as `proof.py` computes it).

- **A pass** may span sessions and days: it starts with a run from the folder's first case, and any later run, by
  any agent, joins it when it starts at the case after the pass's last passed one (resumed from that checkpoint).
  A failure, or a runner that stops without finishing (hang, crash), ends the attempt as failed. A pass that a new
  first-case run replaces before it ends was abandoned and is dropped. Other runs (`--from X --to X` probes,
  `repeat_case`) belong to no pass. The ledger lives in the repository, so every session extends the same history.
- **Proven questline:** two settled passes in a row, both clean. Proven stays proven: a later failure is a
  regression to fix in the conversion, not a reason to reopen the cases.
- `seed <folder> --cite "<worklog line>"` records a clean pass logged before the ledger existed (oblivion_main:
  60a/60b, 11-17).
- `python -m tools.live.case_ledger status [<folder>]`: per folder, proven or not, the last full runs, and each
  case's last result and build.

## 2. Proven questlines are not edited lightly

**Hook: `.claude/hooks/case_gate.py`** (PreToolUse Edit/Write/MultiEdit on an existing `.tes4test`/`.mwtest`).
In a proven folder the edit is refused, and the message prints the two clean runs and says: *the case passed this
text twice start to end; your change broke it -- diff your change and the build against the last green run.*

- Escape: `python -m tools.live.case_ledger unfreeze --case <file> --why "<how the case differs from the source
  game>"` writes the unfreeze to the ledger and opens that one file for edits until its next run. The Stop gate
  makes the final reply name every unfreeze of the session with its reason.
- New case files in a proven folder are allowed (more coverage never weakens it).

## 3. Run exactly the cases a change reaches

**Tool: `tools/live/case_reach.py`** (python_tools.md). Before a build rewrites a plugin's records or scripts, the
`session_state` PreToolUse hook snapshots the plugin's output and its scripts' units (`case_reach snapshot -f P`,
about 2.5 s). After the build, `case_reach map -f P` diffs the output against the snapshot (`esm_diff.changed_records`,
`psc_units` read from the archives) and writes `temp/case_reach/<P>.json`: every reached case with
the `--from X --to X` command that proves it.

Reach comes from authored links only, never from matching names:
- A case drives the quests its own steps read or set (`GetStage`, `GetStageDone`, `SetStage`, journal functions).
  Each case folder names the plugin it plays in `plugin.txt` (17 of oblivion_main's 20 quest names also exist in
  Nehrim.esm, so the folder cannot be inferred).
- A quest reaches its QUST, the DIALs whose QNAM names it and their INFOs, every record whose CTDA names it, the
  scripts on all of those (VMAD, alias scripts included), the records those scripts' properties bind, and the
  scripts on those.
- Scripts are compared function by function and event by event (`tools/script/psc_units.py`, 1.8 s for
  Oblivion's 16,918 scripts): a changed function reaches each function that calls it, transitively, resolved as
  Papyrus resolves a call (the receiver's declared type, a cast, the script's ancestors, its imports), and each
  child script that inherits it without overriding it. A script-level variable redeclared reaches the functions
  that use it. TES4Polyfill's 151 functions are mostly unrelated, so a change to one reaches only its callers.
- A master's change reaches a dependent's cases through the dependent's master list (Oblivion.esm into
  Morrowind_ob.esm).
- A Morrowind-format plugin has no QUST (its journal and dialogue run in the runtime), so a change to it reaches
  every case of its folders.

Replays against the converted Oblivion.esm (changes made to the snapshot copy, never to output):

| Change | Reached |
|---|---|
| none | 0 cases |
| one placed reference with no script | 0 cases |
| one MQ02 dialogue INFO | 4 (baurus_speech and the three MQ02 cases) |
| MQ02's QUST record, or one of its stage fragments | 29 oblivion_main cases (Charactergen's scripts bind MQ02) |
| every TES4Polyfill function (what whole-script reach did) | 187 cases in 5 folders (16,383 scripts) |
| TES4Polyfill `addtopic` (11,612 call sites) | 182 cases (6,044 scripts) |
| TES4Polyfill `playgroup` (819 call sites) | 128 cases (422 scripts) |
| TES4Polyfill `setactorrefraction` (1 call site) | 0 cases (2 scripts) |
| TES4Polyfill `isincell` (no outside caller) | 0 cases |

Reach is still whole-script on the case side: a case reaches every function of every script attached to its
quests, so one `playgroup` call in one Charactergen stage fragment reaches all 26 chargen cases. Narrowing that
needs which stages and events each case actually runs (open: see Status).

- **The runner enforces it:** `questtest`/`mwtest` refuse a run covering more than one case unless it passes
  `--sweep` (questline progress, or a regression run the user asked for; `full_run.py` passes it). Archived
  sessions: of 2,217 case runs, 1,441 covered a range, in 49 of 203 sessions.
- **Gate:** for each plugin the session built, the Stop hook wants a `case_reach map` after the build and a run of
  the cases on it that its own change can affect, and says `UNRELATED CASES: <plugin> -- <why>` for the others (with no
  map when its change can affect none), or `REACH PENDING: <plugin> -- <next step>`. `output/` is shared, so the map
  holds every session's changes since its snapshot, and names the quest, records and scripts behind each case. Until
  2026-12-23 the gate demanded every listed case, and a session that had changed only waterfalls ran four quest cases.
  They were on the list by mistake: the snapshot, taken during a scripts build, held 908 of 4,175 scripts,
  and the 3,268 it lacked counted as changed. Scripts the snapshot's own records use but it lacks now mark it incomplete,
  and only those it holds are compared.
- Workflow: one change at a time: change, build, map, run the listed cases, next change.

## 4. Proof that is easy to take

### `look`: the tool frames the subject

`proof shot --look <ref> [--view front|side|back|top] [--dist N]` (and `clip --look`, and the case steps' `look`)
reads the ref's position and angle through the bridge, turns on the free camera with the world frozen (`tfc 1`),
writes the camera's position, pitch and yaw at the view's offset aimed at the ref's center, reads them back to
confirm they landed, shoots, then returns the camera. Layout measured on AE 1.6.1170 (test code only, no pre-AE
port): PlayerCamera (Address Library id 400802) +0x28 current state, the free-camera state's +0x30 position,
+0x3C pitch, +0x40 yaw in radians (the game stores yaw normalized to 0..2pi). Views are relative to the ref's own
angle: an actor turned to talk faces away from its ref angle, so `front` of Dar-Ma in dialogue showed her back
while the player's `front` showed the face. A ref outside the loaded area (`GetDistance` over 20,000) is refused
rather than shot as an empty frame. This replaces the per-session camera helpers.

### Case steps `shot` and `clip`

`shot <name> [look <ref> [view] [dist]]` and `clip <name> <seconds> [look ...]` in a `.tes4test`/`.mwtest`. The
runner hands the request to the harness (as `console` does) as `{"capture":"shot","what":"<words>","in":"<case>",
"step":N}` and waits for its ack; the case is under `in`, never `case`, so no result reader takes the line for a
case result. Run the case with
`--proof <task> --phase before|after` and the harness captures into the proof folder; without `--proof` the step
only acks. Before and after are then the same `--from X --to X` run at the same step: the repro is the case, and
it stays as the regression test.

### Clips

`proof clip --task T --phase P --name N --seconds 4 [--fps 10] [--look ...]` grabs the game's own frames through
the bridge at the tester's normal low resolution and writes `<phase>_<name>.gif`; with `--look` it re-aims every
frame (no freeze), so a walking subject stays in frame (30 frames of Dar-Ma at 10.3 fps). `check` writes
`compare_<name>.gif`, before and after side by side, playing in sync. Measured cost at `--fast` on a kept
Chorrol game (game seconds per real second): no clip 512 and 503, a clip 500 and 504, an aimed clip 507 and 518:
within run-to-run noise, so clips do not slow the game.

### Bursts

`proof shot --burst 8 --every 0.25` keeps every frame (`<phase>_<name>_<i>.png`); `proof pick --index i` chooses
the one that shows the bug, so a moment is not caught by guessing a `sleep`.

### Charts from game data only

`proof sample --task T --phase P --name N --ref R --read "GetPos z" [--read ...] --seconds S [--every s]` records
values from the running game through the bridge (with the build fingerprint) and draws the chart itself. A chart
proves things that unfold over time (an animation, a timer, a position). A chart from typed numbers, or text drawn
as an image, cannot be recorded as proof.

### Every item says what it shows

`shot`, `clip`, `sample` and `import` take `--shows "<what in this item is the bug / the fix>"`, printed on the
compare sheet, so the user checks the claim against the picture at a glance.

## 5. Provenance and the gates

- Every proof item records its `source`: `game` (bridge frame), `case` (case step), `clip`, `sample`,
  `harness` (a file the harness wrote: a fail snapshot or case shot under the instance profile, imported by
  `proof import`), or `gui`/`render` (`proof add --kind gui|render`, for the converter's window and for a mesh's shape or texture).
- `proof start --where game|gui|render` (default `game`); `check` rejects `gui`/`render` items on a `game` task.
- **Before comes first:** `.claude/hooks/proof_gate.py` (PreToolUse) refuses an Edit/Write to converter or
  runtime source (`tes4_export/`, `tes5_import/`, `script_convert/`, `asset_convert/`, `tes_runtime/` except
  `testdata/`, `morrowind/`, `core/`, `nif_converter.py`) until the session's proof task has a before item. A task
  with no game behavior (a refactor, a speed-up, wording alone, converter-only behavior) runs
  `proof exempt --task T --why "..."`, with no `start` first. A `.md` file is never source. A screenshot the user
  sent is a before (`proof add --kind user`).
- **Stop:** a session that changed such source ends a turn only when its reply links the passed `check`'s
  compare sheets, or says `PROOF PENDING: <task> -- <next step>`, or quotes its exemption (`NO PROOF: <why>`).
  Every unfreeze of the session is named too.
  Only links printed by a `proof check` command count as this session's: an old transcript or worklog that a search
  prints holds other sessions' links. What a passed turn showed (compare sheets, exemption, unfreeze, unrelated
  cases) is settled and owed again only after a new edit, build or unfreeze; `PENDING` stays owed.
- Which proof task belongs to the session is recorded by the session tracker (section 6) when `proof start` runs.

## 6. Session state replaces the worklog read gate

**Hook: `.claude/hooks/session_state.py`.** PostToolUse records per session: files it edited, the case runs it
started (folder, range), and its proof task. On SessionStart `compact|resume` it prints into the agent's context
(about 40 lines, all read from files, none written by the agent):

- the proof task: bug, repro, which items exist, what `check` says;
- the files the session changed;
- for each folder the session ran: proven or not, and each case's last ledger result;
- the worklog section for the quest the session last ran (only that section).

With several proof tasks in one session (an autonomous run meets one bug after another), every edit is charged to
the task active when it was made (the last one a `proof` command named), and the summary lists every task with
its items and the files changed under it.

`worklog_gate.py` (the whole-file read lock and the 800-line compaction rule) is deleted: nothing forces a full
read any more, and section 7 finds what an agent needs in any worklog or archive.

## 7. Prior work across games

A bug in one questline is often a variant of one already worked through in another (a Nehrim stall the Oblivion
MQ already explained). **Tool: `tools/live/prior_work.py "<symptom, functions, records>"`** ranks (BM25) every
worklog row and paragraph in `docs/audits/` (archives included), every `docs/commentary/` paragraph and every
commit subject, and prints `file:line` hits. It is not left to memory: `proof start` prints it for the bug, and a
failed case prints it for the failing step, so a ruled-out theory surfaces before anyone probes it again.

## 8. Many bugs in one autonomous run

- `proof start --task T --from-failure <case> --cases <folder> --instance N` turns a failed case into a task: the
  bug is the failure, the repro is `--from X --to X`, the step it stopped at is kept, and the harness's failure
  frame is the before (`source: harness`).
- `proof run --task T --phase before|after --instance N --token K` runs that case with `--proof`: on a before run
  a failure captures its own moment; on an after run the runner captures when the step the before failed at is
  done (`<prefix>SHOT_AT`), so both halves show the same moment. Case `shot`/`clip` steps capture in both.
- Each bug is its own task; the Stop gate checks each task with changes under it, so a fix for bug B cannot hide
  that bug A never got its after.

## 9. Status reports cover everything since the user's last message

A status request after hours of autonomous work got only the last compaction's work, written as if the user had
followed along (user, 12-20 04:48: "once again you failed to give your status since MY LAST MESSAGE"). The
transcript keeps every tool call across compactions, so the report is built from it, not from memory.

- **Tool: `tools/live/status_digest.py <transcript>`** lists, since the user's previous message: the time span and
  compactions, converter/runtime files changed, other files, every case run, build, install and proof command
  with its result lines, and the session's own messages.
- **Hook: `.claude/hooks/status_request.py`** (UserPromptSubmit): a prompt asking for status gets the digest and
  the report's rules injected: everything since that message, one list grouped by bug, converter fixes first,
  written for a reader who saw none of it (the work is autonomous), with numbers and proof links.

## 10. An instance is held for one turn

Leases outlived their sessions: on 12-19 all three instances sat checked out for hours with kept games running
(a running game's lease never goes stale), and other sessions could not test. `session_state.py` records each
`checkout`/`checkin` of a session and, at checkout, tells the agent that ending its turn releases the instance;
**`.claude/hooks/lease_release.py`** (Stop and SessionEnd) then checks in every instance the session still holds
(`test_instance checkin`: the game is stopped, the lease released). Runs are watched in the foreground.

## Status (2026-12-20)

Everything above is built. Checked against history and live (scripts in `temp/proof_tooling_verify/`):
- Ledger, stitching and seeds (1): `tests/test_case_ledger.py`. 203 historical runs replayed: no folder proven,
  matching the worklogs (every new-game pass in that sample stopped on a failure). oblivion_main is seeded proven
  from runs 60a/60b (11-17, 95 of 95).
- Case gate (2): `tests/test_case_gate.py`. Of the 19 edits to proven oblivion_main cases since 11-18, the 3 that
  only added checks or comments pass; the 16 that added or removed actions (one the banned `pace`) are refused.
- Reach (3): `tests/test_case_reach.py` and the replays above; `--sweep` refuses a 4-case range before launch.
- Proof (4, 5, 8): runner `shot`/`clip` steps and SHOT_AT (`test_runner_test.exe`); all 49 complete historical
  pairs check and compare cleanly. Live on instance 1: `look` framed Dar-Ma front, side and top and the player;
  a 3 s aimed clip; and a scratch case run with `--proof` (before: the `shot ... look` step framed the guard and
  the failure captured `main` at step 12; after: the same shot, and `main` at step 12 by SHOT_AT;
  `temp/run_selftest/proof/compare_*.png`). That run found two bugs, fixed: capture lines carried `case`, so
  result readers took them for results (the runner now writes `in`), and the failure screenshot opened a second
  bridge client while the run held the only one, so every failure shot since the bridge existed fell back to the
  Auto-HDR window capture (it now uses the run's own bridge).
- Proof gates (5): 117 of 132 past sessions that changed converter/runtime source did so before any before
  capture.
- Session state replacing the read lock (6): replayed on a 15-compaction session, every compaction's summary
  lists all its proof tasks and what each still lacks.
- Prior work (7), status digest and hook (9): the 12-19 17:58 and 12-20 04:48 status requests came after 1,931
  and 2,107 tool calls and 16 and 13 converter files changed; the replies named 3 and 2 of them.
- Instance held one turn (10): `lease_release.py` checks in every lease the session still holds at Stop and
  SessionEnd; the checkout output carries the warning.

Open: reach is function-level on the script side but whole-script on the case side (section 3). The next step is
measuring what each case runs: the runner recording, per case, the quest stages set during it, so a stage
fragment reaches only the cases that set its stage. Not built; proposed to the user 2026-12-20.
