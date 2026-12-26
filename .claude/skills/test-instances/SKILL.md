---
name: test-instances
description: >-
  How to run the headless Skyrim test instances: build an instance for a plugin,
  launch, screenshot, run MWScript (.mwtest) and TES4 (.tes4test) quest cases,
  checkpoints and resuming, the 3-pass repeat loop, stopping a batch cleanly, and
  showing the user in-game proof of a fix. Use whenever a bug must be reproduced
  or a fix verified in game, or when running or writing quest test cases.
---

# Headless test instances

An isolated Skyrim on a hidden desktop: no window, sound or input on the user's
screen, nothing written to their install or saves. It costs the user no time, so
it is the default way to see a bug in game. Full detail:
[headless_testing.md](../../../docs/commentary/headless_testing.md).

Rules that apply (CLAUDE.md): reproduce an in-game bug here before fixing it,
rerun after the build, show before/after screenshots as links; never claim an
untested fix. Quest-run rules live at the top of the worklogs
([mwscript_full_runs.md](../../../docs/audits/mwscript_full_runs.md),
[oblivion_quest_runs.md](../../../docs/audits/oblivion_quest_runs.md)).

## Invisible weapons or armor on the instance: check the setup first

The known cause is stale files: sidecars and graph fragments of a mod this build did not load,
left under `Data/SKSE` by an earlier build. After every `build`, list `Data/SKSE/Plugins`
(`LegacyRuntime/`, `CreatureRuntime/animation/`, and the old `MorrowindRuntime/`, `TESRuntime/`,
`FalloutRuntime/` paths the runtime still reads): nothing there may belong to a game you did not
load. Never equip under `tfc`.
See [headless_testing.md](../../../docs/commentary/headless_testing.md#invisible-items-are-setup).

## Commands

🛑 **Check out an instance first; never use one you have not checked out.**
`checkout` leases a free instance (1-5) and prints its number and token; every
other command needs both `--instance N --token T`, placed **before** the
subcommand. Check it in when done. Never delete another session's lease file;
if all five are taken, wait or coordinate. Instances run side by side and
share `Saves` through a junction.
[Details](../../../docs/commentary/headless_testing.md#checking-out-an-instance).

```bash
python -m tools.live.test_instance checkout --who "<task>"     # -> instance N  token T
python -m tools.live.test_instance checkouts                   # who holds what
python -m tools.live.test_instance --instance N --token T checkin   # stops the game, releases it
```

Below, `--instance 2` stands for `--instance N --token T`:

```bash
python -m tools.live.test_instance --instance 2 build --mod <output folder> [--plugin X.esp]
python -m tools.live.test_instance --instance 2 launch
python -m tools.live.test_instance --instance 2 smoke [--cell QASmoke]   # coc + screenshot
python -m tools.live.test_instance --instance 2 shot --out temp/<task>/<name>.png
python -m tools.live.test_instance --instance 2 menus | status | close <Menu> | stop
```

- **Re-run `build` after every import, sidecar change or runtime DLL build.** The
  importer writes a new ESM and the instance hard-links the old one; runtime DLLs
  are copies taken at `build`.
- `--mod` names an `output/` folder: `Morrowind.esm`, `Oblivion.esm`,
  `TESGameSelect`... Tamriel Rebuilt runs in Morroblivion mode.

## Running cases

```bash
# One case: the normal run. folder = tes_runtime/tes/testdata/quests/<quest>/ (questtest) or
# tes_runtime/morrowind/testdata/quests/<quest>/ (mwtest, Morrowind-format plugins)
python -m tools.live.test_instance --instance 2 questtest --cases <folder> --from <case> --to <case> --fast
# The cases a converter change reaches: build, then map (the hook snapshots before the build)
python -m tools.live.case_reach map -f <plugin>      # -> each reached case as a --from X --to X command
# A questline sweep (progress, or a regression the user asked for): more than one case needs --sweep
python -m tools.live.test_instance --instance 2 questtest --cases <folder> --new-game <button> --sweep --fast --checkpoints --stop-on-fail --timeout 3600
python -m tools.live.test_instance --instance 2 mwtest --cases <folder> --sweep --fast --checkpoints --stop-on-fail --from <case>
# 3 passes in a row from the checkpoint (a fix counts only at 3/3; a flaky history needs ~10)
python -m tools.live.repeat_case --cases <folder> --case <case> --times 3 --instance 2 --token T --out temp/<task>/rc [--tool questtest]
```

- 🛑 **Run only cases your own change can affect**, each on its own. `case_reach map` lists candidates from every
  session's changes, with the reason for each. A change no quest case can notice (water, terrain, meshes, textures,
  sound) runs none. The Stop hook wants the ones that are yours run, `UNRELATED CASES: <plugin> -- <why>` for the
  rest, or `REACH PENDING: <plugin> -- <next>`.
  A run of several cases is refused without `--sweep`.

- `--fast` = iFPSClamp 6 + god mode. 🛑 Never slow the game: no `pace` step in
  any case. A failure only at test speed is a bug in the conversion or in the harness:
  verify which before changing either (CLAUDE.md, "Never slow the test game").
- `--checkpoints` saves `mwtest_<case>` after each pass; `--from X` loads the save
  of the case before X; `--from X --to X` runs only X. `repeat_case` never writes
  checkpoints: refresh a stale one with `mwtest --checkpoints --from X --to X`.
- `--keep` leaves the game running afterwards (for `shot` and console probes).
- 🛑 **A kept game is adjusted through the bridge, never by editing the case and relaunching.**
  Camera, pose, items, anything else to set up before a `shot`:
  `Bridge(pipe=test_instance.PIPE).console(...)` / `.call(...)`, seconds per change. Third person:
  `call(id=55565, args_=[0, 0, 0])` (Game.ForceThirdPerson), then `tfc` and move the player in front.
  [Details](../../../docs/commentary/headless_testing.md#adjusting-a-kept-game).
- Movies are skipped as they start, as with the player's Activate key; `--movies` plays them whole (only to test
  a movie).
- A run takes minutes (the whole Morrowind main quest < 10 min); `--timeout` has no
  default and ends a run only when you pass it. A quiet runtime log for 180 s ends the run as "GAME HUNG".
- 🛑 **An instance is yours for ONE TURN.** Ending the turn checks it in and closes its game
  (`.claude/hooks/lease_release.py`), a background run included. Do the in-game work inside the turn
  and wait on runs in the foreground; end the turn only when the in-game work is done.
- 🛑 **Never start a run without a fallback timer.** Every run gets `--stop-on-fail` and a
  foreground watch (Bash timeout up to 600 s, repeated until the run ends) set to about twice
  the run's expected time (cases x ~10 s; a quest folder ~5 min), which checks the runtime
  log's last `test:` line and stops the run if it has not moved. A run that outlives its timer
  is a hang or a stuck case: read the log and act, never keep waiting.
  Watch: `python tools/validate/safe_run.py python
  tools/live/watch_lane.py <run .out> <instance>` -- it prints
  each case result, `STALLED` after 120 s (its default) with no result (a busy log counts), and
  exits on the run's totals. Monitor timeout = 2x the expected run time.
- Keep the next 2-3 quests' cases drafted, so a pass runs straight on.

## Writing a case

A case is `case <name>` ... `end`; steps run in file order; `#` comments only at
line start. Steps (`TestStepNames()` in `tes_runtime/common/test_runner.cpp`):
`run` (+ script lines), `wait`, `expect`, `until <ticks> <cond>`, `talk`, `ask`,
`choose`, `bye`, `button`, `activate`, `pick`, `close`, `take`, `equip`, `console`,
`persuade`, `sleep`, `rest`, `walk`, `follow`, `steer`, `approach`, `defend`,
`punch`, `press`, `sneak`, `pace` (never use it), `hear`, `said`, `unsaid`, `unlisted`,
`shot <name> [-- <what it shows>]`,
`clip <name> <seconds> [-- ...]` (proof captures; only with `--proof`, else they just pass). Copy
syntax from an existing case in the same folder; the step table in headless_testing.md covers the
first ten.

- Only stand in for what a player does. Never move, enable or set state on an NPC.
- No follower along: place the player (`approach <ref FormID>`, Position,
  PositionCell). Follower along: one `walk` to the destination, never extra legs.
- `approach` takes a REF FormID; the "activation: X is" log line prints the BASE id.
- A walk that stalls is a navmesh question: use the **navmesh** skill.

## Stopping a batch

🛑 **To PROBE a running game, kill only the runner, never its tree.** SkyrimSE.exe is a child of the
`test_instance` python process, so `taskkill //T` on it (or on every `instance N` match) kills the game too.
Free the bridge with `taskkill //F //PID <that python's pid>` (no `//T`), after checking in `find_procs` that
the PID is the runner. The `//T` recipe below is only for ending a run for good.

Stopping a background task kills only the top shell; its children keep the game
and `mwtest.jsonl` open (the next run fails with WinError 32). After stopping:

```bash
python tools/validate/safe_run.py powershell -File tools/live/find_procs.ps1 "instance 2|Skyrim Test 2"
taskkill //F //T //PID <each pid>
python -m tools.live.test_instance --instance 2 stop
```

## Proof for the user

The procedure and its checker are the **proof** skill (`python -m tools.live.proof`); this section
adds the case-run rules.

🛑 **Proving one case is ONE run: `--from X --to X`** from the checkpoint nearest before X
(list `Saves/mwtest_*.ess` first). Never run earlier cases as setup, never forge a checkpoint,
never place things by hand in the kept game. Before changing an `expect`, read the cases before
it: the checkpoint holds the state they leave, and the case's own steps must create what it
asserts. No checkpoint before X: say so and ask.

1. Reproduce: `proof start --from-failure X` (or `--case X`), then `proof run --phase before`; the
   case's `shot`/`clip` steps and its failure capture themselves (`questtest/mwtest --proof T --phase P`).
2. Fix, build every touched stage, `build` the instance again.
3. `proof run --phase after` (captures when the case reaches the step the before failed at), then
   rerun to 3/3.
4. `proof check`; report the compare links with the pass count ("3/3 from checkpoint"), never a
   bare "PASS".

## The ledger and proven questlines

Every case run appends to `docs/audits/case_ledger/<folder>.jsonl` (`python -m tools.live.case_ledger
status <folder>`). Passes stitch across sessions; two clean passes in a row make a questline proven, and
a later failure there is a regression in your change: never reshape the case (the case gate refuses it).
