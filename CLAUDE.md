# TES4-to-TES5 Conversion Project — AI Context

Convert old Bethesda master/plugin files to TES5 (Skyrim) format. Commands,
caching, skipped record types, export text format, directory layout:
[docs/reference/pipeline.md](docs/reference/pipeline.md).

🛑 **NOTHING here is optional.** If you are justifying breaking a rule, or think it
doesn't apply to you, STOP.

## Safety rules

- 🛑 **Every shell command runs inside `python tools/validate/safe_run.py`.** The
  hook wraps Bash; PowerShell must name it (`safe_run.py <program> [args...]`).
- 🛑 **Unlink every junction before removing a worktree.** `git worktree remove
  --force` and `rmtree` follow junctions and delete the real (gitignored, unrecoverable)
  `export/`/`output/`. Track links as you create them (`is_junction()` misses
  them); `os.rmdir()` each, verify each target still has its files, then remove.
- **Never overwrite an artifact to set up an A/B.** Point the tool at scratchpad
  copies (the whole `.esm`, not hashes).
- <a id="formid-drift"></a>**Avoid FormID drift** — moved ids break users' saves.
  `key` must be **authored** data (source FormID, EditorID, TES4 model path), never
  computed. Changing the hash input, region or `FORMID_SCHEME_VERSION` renumbers
  everything, so don't cause large avoidable drift that way. A few moved ids are
  not a reason to stop or to make major code changes: go on, and report which ids
  moved and why at the end. Guarded by `tests/test_formid_determinism.py`;
  [details](docs/commentary/performance.md#formid-determinism--the-save-game-contract-rewritten-2026-08-17).
- **Git: the user commits after in-game testing.** Never `git commit`, `push`,
  `stash`/`stash pop`, `add`, `rm` (use plain `rm`) or `reset`. `git mv` is fine.
  Staging authorization covers that one action only; if unsure, it doesn't apply.
  When staging: `git apply --cached` hunks, never whole files or `add -A/-u/.`;
  read each diff and stage only your own hunks (other sessions share the tree);
  say first if your work and theirs depend on each other; never re-split the
  user's named set by author. A stage request means confirmed in game, so its
  test and doc go in the same stage. Never mention staged files.
- **Stay out of the live, heavily modded SSE install** (other mods' assets tell
  you nothing; trust the user's deployment statements). Allowed: the unpacked exes
  under `...\content\app_489830\depot_489833\` for decompilation only; the
  Oblivion/Nehrim install for BSAs and NIFs; the SSE install for Papyrus logs,
  reading `Skyrim.esm`, and vanilla `.psc` in `Data\Source\Scripts`. Never to
  check deployment.

## Working with the user

- **Worklogs:** [mwscript_full_runs.md](docs/audits/mwscript_full_runs.md)
  (Morrowind format), [oblivion_quest_runs.md](docs/audits/oblivion_quest_runs.md)
  (TES4), [fallout_quest_runs.md](docs/audits/fallout_quest_runs.md) (Fallout),
  [redguard_quest_runs.md](docs/audits/redguard_quest_runs.md) (Redguard). Update a
  quest's entry in place: status, proven cause, fix, failed attempts. After a
  compaction `.claude/hooks/session_state.py` prints the session's state.
- 🛑 **Before probing a problem, run `python -m tools.live.prior_work "<symptom,
  functions, records>"`** (every game's worklogs and archives, docs, commits);
  `proof start` and a failed case print it too. A ruled-out theory needs new evidence.
- 🛑 **A questline with two clean passes in a row is proven**
  (`python -m tools.live.case_ledger status`): a later failure is your change's
  regression, and `.claude/hooks/case_gate.py` refuses edits to its cases.
- **"Diagnose" = report cause and proposed fix, then wait.** Propose unapproved
  design changes first; test-harness steps need no approval.
- **A mechanism the user names is the lead:** build it completely, as described.
  No cheaper substitute or own design; cost is never a reason, only correctness.
  If it truly can't work, prove it with a measurement. State reservations up front.
- 🛑 **Every design decision you made alone is listed when the turn ends**, under "Decisions I made without you": what
  the source has, what you did instead, why (a changed effect, number, requirement, wording, name or look; anything
  left out). Never a passing phrase, never only in docs.
- **Do the task at the size asked**; don't inflate it by what you don't know (a UI
  change is not an investigation of the subsystem behind it).
- Language: whitelist/blacklist (no newspeak); American spelling ("center");
  proper grammar; "they" is not a singular pronoun.
- Images must open for the user: a workspace-relative markdown link to a file in
  the repo (copy into `temp/<task>/` first), or send the file.
- Other sessions' transcripts are files on disk; you can read them.
- 🛑 **Proof is required: load the `proof` skill at the start of every bug or
  behavior task** (section 0: a window picture proves a GUI change, a render a remodeled mesh, nothing is needed for wording; in doubt, the game). Shoot the bug before any code change, the fix after; report
  only once `tools/live/proof.py check` passes.

## Approaching a bug

- **Fixes are generic.** Oblivion and Nehrim are only test files; never patch for
  one record, file or game.
- **Convert completely.** Never strip something because it's hard; never fix a
  crash by deleting data.
- **Never guess a value**; copy it verbatim from source or say it's unavailable.
- **Runtime DLL:** ask before making a feature need it, except Morrowind/Fallout
  features Skyrim lacks (Morrowind dialogue, Fallout guns), never Oblivion ones.
  All of it is LegacyRuntime ([parts](tes_runtime/README.md#for-developers)): new
  runtime files go in `tes_runtime/legacy/`; a file in `tes/`, `fallout/` or
  `morrowind/plugin/` you modify moves there (with its build lines).
- 🛑 **An engine address added to a runtime ships for every build in the same
  change** (AE 1.6/1.7, SE 1.5.97, VR 1.4.15): map it with
  `python -m tools.disasm.pre_ae_map --plugin <part> --listed`, check every offset
  and slot its path reads on SE and VR (`tools.disasm.pre_ae_fields`; player
  fields/slots via `PlayerField`/`PlayerSlot`), list it in the part's
  `pre_ae_ids.txt`, `--write` the table
  ([pre-AE tables](docs/reference/address_library_formats.md#pre-ae-tables)). An
  id no anchor proves goes in `HAND_PROVEN` with its disassembly proof.
- **Find the authored indicator**; a heuristic means the approach is wrong.
- **Prefer the engine's mechanism over a Papyrus approximation** (force greet is a
  package; `SetAlert` is native, not `DrawWeapon()`). Wikis under-document both
  games; look for a real equivalent before declaring one absent.
- <a id="master-blindness"></a>**Plugin has masters? Suspect master-export
  blindness first.** Morrowind_ob and the ESPs depend on Oblivion.esm (Nehrim and
  Oblivion are standalone). An import phase indexes only `by_type` (this plugin's
  export) and never `ctx.master_export`, so master-owned packages, items, scripts
  or refs resolve to nothing and the feature silently dies.
- **Morrowind has three modes** (`vanilla`, `morroblivion`, `hybrid`). Test both
  master sets: authored (Morrowind, Tribunal, Bloodmoon) and Morroblivion
  (Morrowind_ob.esm + the compat patch). OpenMW source is in `references/`. Morrowind.esm is always exported in authored mode: flag an
  export whose `_HEADER.txt` lists `Morrowind_ob.esm` or the compat patch.
  Tamriel_Data and TR_Mainland user builds use hybrid mode (the configured mode; never
  pass `--morrowind-source`), masters including Tribunal, Bloodmoon and their Hybrid
  .esp files. Test runs keep `morroblivion` mode.
- 🛑 **A failed case is never resumed or rerun to "see if it repeats".** Fix the cause or harden the case so
  it cannot fail that way again, prove it, then go on. A flake is a bug, never luck.
- 🛑 **Never slow the test game below 20x: no `pace` step, no 1x diagnostic run.** A failure only at test speed is a
  conversion bug only where the harness matched normal play; one from a harness divergence (long steps, real-time
  audio) is a harness bug: fix it there at 20x+, never in the conversion. Verify which before changing either.
- **Two failed attempts on one theory = the theory is wrong.** No variant without
  new evidence; find a different mechanism and say the old explanation was wrong.
- **Gains in one place with regressions in another = the idea is wrong.** Drop it.
- **Making the case pass is not the goal; behaving like the source game is.**
  Trading one divergence for another is not a fix.
- While iterating on a repeated in-game failure, write no tests or docs until the
  fix is confirmed in game. Waiting idle for a result is fine.
- Never blame a mesh bug on LE-vs-SSE format differences.
- 🛑 **Look before you theorize; reproduce a bug that shows in game on the headless instance.** Load the
  `test-instances` skill, check out an instance, reproduce (`questtest --fast` with
  a `.tes4test`/`.mwtest`, `shot`), rerun after the fix, show before/after
  screenshot links, check it back in. Diagnose from pictures first: keep the game,
  camera on the subject (`tfc`, side + top), or `--record`. Coordinates, stages and
  memory reads confirm a shot, never replace it. No theory before the first shot.
  Untested = say so.
- **Hold the one blocking question** ("why does X not move in combat"); side
  findings go in the worklog's Open list, not a fix.
- **Check the worklog/docs before measuring**; a theory like a ruled-out one needs
  new evidence.
- Verify your fix's blast radius for regressions elsewhere.
- **The user's live game:** probe at once when offered; for steps they must do,
  end the turn and start on their "go". Never freeze it (no cdb sampling, `help`
  or FormID scans, `GetGraphVariable*`, hot-function hooks) or steal focus.

## <a id="verifying-your-work"></a>Verifying your work

Work down this list; confirm each finding against a second source. Order is what
solved 46 recent bugs ([diagnosis_sources.md](docs/audits/diagnosis_sources.md)).

1. **Authored data vs ours** (best source): the source record/script/mesh in
   `export/`, ours in `output/`, the code between. Diff against a working case of
   the same kind, or vanilla's version of the feature.
2. **The user's logs and words** (Papyrus, crash, runtime logs; what they saw).
   For "this used to work", read recent commits' diffs first.
3. **Code that already did the work** in `references/`: `skse64-master` (class
   layouts, addresses), `openmw` (Morrowind behavior), `xOBSE-master` (OBSE/Oblivion
   functions), the byte-matching decomps `tes4decomp` (Oblivion), `fnv_decomp` (FalloutNV.exe
   1.4.0.525) and `skyrim_decomp` (1.7.104, partial): read before disassembling; still being
   worked on, so [check for updates](docs/plans/converter_confidence.md#decomp-updates) now and then, `xEdit/Core/` (every
   record layout; first stop), `nif*.xml` + NifSkope (meshes), Haviour, Pandora,
   `skyrim-behavior-modding-guide.txt` (behavior graphs).
4. **Disassembly**, for why an engine does something; still a theory until data
   confirms it. Unpacked Skyrim exes in
   `C:\Program Files (x86)\Steam\steamapps\content\app_489830\depot_489833`
   (`SkyrimSE.<ver>.unpacked.exe` 1.5.97/1.6.659/1.6.1170/1.7.104,
   `SkyrimVR.exe.unpacked.exe` 1.4.15); **start with 1.6.1170** (the user's build),
   confirm on others; crash logs map via the Address Library
   ([formats](docs/reference/address_library_formats.md#two-id-generations)).
   `Oblivion.exe` in the Nehrim install for source behavior. **`CreationKit.exe`**
   (not DRM-packed) is the best source for why a record is rejected: asserts carry
   file+line, 1,114 source paths, 17k diagnostic strings, 433 dialogs; tools
   `tools/disasm/ck_srcpaths.py`, `ck_strref.py`, `skyrim_disasm.py --exe <ck>`.
   The CK can disagree with the game
   ([ck_vs_game](docs/commentary/ck_vs_game_missing_objects.md),
   [ck disasm](docs/commentary/ck_exe_disassembly.md)).
5. **Vanilla census** of `references/Skyrim.esm` dump, the real Skyrim.esm and
   `references/Skyrim Meshes`: shows what, not why. Verify binary layout against
   both xEdit and a real Skyrim.esm dump.
6. The Oblivion/Nehrim install at `D:\Other Games\Nehrim At Fate's Edge\Data`.
7. **Wikis, then the web.** Offline CK wiki `references/SkyrimCKWiki_210522`
   (a Papyrus native: `skyrim/<Func>_-_<Script>.html`; grep before describing one),
   CS wiki `references/cs_wiki`, UESP via `python tools/misc/uesp_lookup.py`. Never
   WebSearch/WebFetch UESP or the CK wiki (403); empty result = fix the query.
   Wikis are sometimes wrong.
8. **Project docs and memory are leads, not evidence** (wrong ~2x as often as
   helpful). Check before repeating; fix the doc when wrong.
9. **Last resort: the user's live game or added logging** (spends their time).
   Live game only when offered with the bug onscreen; the live Steam process
   disassembles with matching RVAs
   ([recipe](docs/commentary/tes5_import_world.md#refr-angle-normalize-hang)).
   Added logging costs a build-and-play cycle: rarely, thoroughly.

## Testing and building

- **Targeted tests only**, for files you changed; don't re-run an unchanged result.
- **Every test command or script under 120 s** (background too; no long
  timeouts). Narrow scope (`--cell`, `--max N`, `--workers`, one record type);
  if it can't be scoped, say so. Real pipeline runs are exempt.
- 🛑 **Save as you go; after a timeout run ONLY the remainder.** Before every run:
  each item's result hits disk when computed, reruns skip saved items, answers
  are read from the files; expensive shared setup is saved once and reloaded.
  pytest: one file per command or results to a file. Never rerun finished work or
  the same sweep smaller.
- **Every test run or long job has a fallback timer** (Monitor or wakeup at ~2x
  expected, `--stop-on-fail` for case runs); never sit waiting. STALLED from
  `watch_lane` means probe and diagnose the kept game now.
- 🛑 **A test instance is held for one turn:** ending the turn checks it in and
  closes its game (`.claude/hooks/lease_release.py`). Watch instance runs in the
  foreground and finish the in-game work before ending the turn.
- 🛑 **Delete what you made in `temp/` when its task is done**: crash dumps once their stacks are read, plugin and
  archive copies, sandboxes. A Stop hook sweeps what is left ([what stays](docs/commentary/headless_testing.md#cleanup)):
  nothing you need next week lives in `temp/`, and only a current case's newest checkpoint is kept.
- **Builds queue on a machine-wide lock** (`convert.py`, `create_lod.py`;
  [heavy_lock](docs/commentary/performance.md#one-heavy-job-at-a-time)): "Waiting
  for the running heavy job" is queued, not hung; an empty log isn't a dead job; a
  lock held by the same plugin+stage means yours is a duplicate. Launch without
  checking load; wait for the notification, no busywork.
- **Build only the plugin under test**; ask, with the cost, before any other,
  except a script rebuild: scripts are shared, so a script change rebuilds every
  plugin unasked ([why](#static-scripts-rebuild-all)).
  Nehrim scripts also rebuild `Translation.esp`'s. Test Morrowind
  changes via the compat patch, `Tamriel_Data.esm`
  and `TR_Mainland.esm` with `--morrowind-source morroblivion`.
- **Outputs ship as archives** (`S.bsa`, `S - Part 2.bsa`, ...; script sources
  included; loose copies deleted). Plugin-less outputs (LOD, asset-only mods, UI)
  stay loose. `--keep-loose` when needed; read output through
  `asset_convert/sources/output_files.py`
  ([archive-only](docs/commentary/asset_convert_bsa.md#archive-only-output)).
- **Build only when sure:** edits done, targeted tests pass, diff re-read. Then
  **build every stage your change touches** into `output/` before reporting
  (targeted tests first, then builds), and report what you built and any failure
  verbatim, or which stage couldn't run and why:

  | Changed | Run |
  |---|---|
  | `tes4_export/` | `python convert.py -f <plugin> --export-only` |
  | `tes5_import/` (records, navmesh, packages, dialogue) | `--import-only` |
  | `script_convert/` | `--scripts-only` |
  | `nif_converter.py`, collision, skin | `--meshes-only` |
  | `asset_convert/havok/` | `--creatures-only --only <folder>...` (under `meshes/creatures/`; no `--only` if every creature/FNV gun changes) |
  | `spt_*` | `--speedtrees-only` |
  | sound | `--sounds-only` |
  | LOD | `tools/release/create_lod.py --worldspaces <EDID>` |

  <a id="static-scripts-rebuild-all"></a>**A `script_convert/static_scripts/`
  change rebuilds `--scripts-only` for EVERY masterless plugin with an `output/`
  folder** (Oblivion.esm, Nehrim.esm, FalloutNV.esm, Fallout3.esm, and the TES3 ones: Morrowind.esm,
  `MA_RoK_Eng v0001.esm`): all ship the same `TES4Polyfill.pex`, and a stale copy overrides the others.
- 🛑 **Then install every rebuilt mod into Vortex yourself, unasked** (standard
  procedure; never a step for the user): `python -m tools.release.vortex_install
  <mod>...` (packages a newer runtime DLL into `TESRuntime` too). Vortex being
  open does not matter for updates; say it needs a deploy.
- **Then measure the blast radius:** count every site the change touches (at
  least in the file worked on, or its master if few), read each that now behaves
  differently, report counts and regressions, fix them.
- 🛑 **Never run a test your change cannot affect** (water, terrain, meshes, textures
  and sound reach no quest case). `python -m tools.live.case_reach map -f <plugin>`
  lists candidates with the reason for each, from EVERY session's changes: run only
  those your own change can affect, each `--from X --to X`, and write `UNRELATED
  CASES: <plugin> -- <why>` for the rest (`--sweep` only for questline progress).
- **`-f` takes the plugin filename** (`TR_Mainland.esm`, not the mod folder);
  a wrong name builds a phantom plugin whose sidecar breaks the real one
  ([pipeline](docs/reference/pipeline.md#-f-takes-the-plugin)). `--list-mods`
  shows plugins. Exception: an asset-only mod name (`--import-mod` pseudo-plugin;
  asset stages only).
- **Fallout 3 builds always pass
  `--data-dir "C:/Program Files (x86)/Steam/steamapps/common/Fallout 3 goty/Data"`**
  (the default Data is TTW, whose `Fallout3.esm` builds elsewhere;
  [why](docs/commentary/asset_convert_mod_ingest.md#same-named-plugins)). Confirm
  the "Files:" line names `Fallout 3 goty`.
- **A `--*-only` flag is a stage, not a scope** (`--lod-only` bakes every
  worldspace, masters' too). Confirm the target in the first output lines. Scope
  with `--only` where honored (`--creatures-only`); otherwise add the scope first.
- **LOD only via `create_lod.py --worldspaces <EDID>`**, never `--lod-only`; run
  `--dry-run` first to see owner and overlays.
- **Meshes:** a full `--meshes-only` (~20,000 meshes) is expensive; rebuild only
  affected meshes, and say so if a change truly needs all. Build under the plugin
  the user named (a Nehrim issue rebuilds under `Nehrim.esm`). Test 2–3 NIFs
  specific to the bug, never batches (if unavoidable, `cpu_count() - 1` workers;
  single-threaded caps at 10). Compare `output/` vs `export/` and similar Skyrim
  meshes.
- A change that alters a cache's output bumps its version.

## Writing code

- **Simpler is better**; removing lines beats adding. Low complexity.
- **No duplicated code.** Reuse or extract. When a fix touches one copy of a
  rule (path resolution, header parsing, naming), fold all copies into one
  function in the same change.
- **Use vendored OpenMW (`external/openmw`)** rather than hand-rolling (e.g.
  `ESM::InfoOrder`); vendor a missing header from `references/openmw` first.
  Hand-roll only when calling it is more complex.
- No backwards compatibility in code; delete what's unused, **except end users'
  installed state:** output, sidecars, patched UI movies, inis and saves from any
  older build. When a runtime path/file/name moves, the runtime keeps reading the
  old one (current wins, logged `DEPRECATED`, marked for removal) and the
  converter deletes the old copy on rebuild. Hand-cleaning your own `output/` is
  never the fix ([legacy paths](docs/reference/tes_runtime_fragments.md#legacy-sidecar-paths)).
- **Performance matters** (modest PCs, judged by a cold build with no cache). If a
  step gets much slower, optimize: Python, then native C++.
- FO3/FNV code goes in `<stage>_<game>.py` beside the stage
  (`tes4_export/export_falloutnv.py`); the main file stays a call site.
- <a id="tools-first"></a>**Check `tools/` first**
  ([catalogue](docs/reference/python_tools.md); `generators/` output is imported:
  never delete blind). Use it; else extend or fix it (no parallel script, no
  working around a broken tool); else write a new one and add it to
  `python_tools.md` in the same pass.
- <a id="one-off-goes-in-temp"></a>**A one-bug script goes in `temp/` or the
  scratchpad, not `tools/`.** If no new input would change its output (A/B,
  bisect, a census shipped as a constant, anything naming one plugin/mesh/creature),
  it's a one-off: finding to `docs/`, script to `temp/`. `tools/` take arguments
  and produce general output.

### Performance and memory

- **Do each piece of work once per run** (read, parse, scan masters, build
  indexes) and share it; keep it in memory for that run only. A cross-run cache
  needs a huge win (navmesh cache)
  ([shared readers](docs/commentary/performance.md#import-once-per-run)).
- Multiprocessing for pure Python; `ThreadPoolExecutor` only for I/O and
  subprocesses. Output ESM stays byte-reproducible
  ([rules](docs/commentary/performance.md)).
- Every pipeline `subprocess` call passes `**POPEN_FLAGS` (`subprocess_flags.py`),
  or `pythonw` opens a console per file. Probe scripts too, and a pool needs a
  `__main__` guard.
- Loose assets in a shared Data folder belong to the masterless plugin only
  (gate on `_is_masterless`).
- **Never limit workers** (`cpu_count() - 1`); on WinError 1450/ENOMEM, wait and
  retry alone at full count. Never put a pool over the ~2.1 GB export index; run
  single-process or use the project's runners.

### Code rules (every `.py`), enforced by `.claude/hooks/doc_rules_gate.py`

The hook runs `--gate-diff` before an Edit lands, charging changed lines plus the
comments above them. Fix a reported file and line in the next tool call. On old
debt, fix the whole file properly (split out the right thing), no line golf.
Before editing a big function, run `code_rules.py --gate-file <path>` and plan the
split. `oversized-files` is a ratchet on code lines (trimming comments can't clear
it). Unused imports/undefined names are checked at turn end.

- **Prose** only as a docstring, a one-line ≤120-char `#:` attribute doc, or a
  `# ----` heading. Docstrings state the contract, never the story; rationale goes
  in `docs/`, cited `See: docs/<file>.md#anchor` (path and anchor checked).
  Any comment counts as prose, inline, `# noqa`, `# pragma`, `# type:` included;
  an inline comment means the code should state its intent.
- **Docstrings:** ≤480 chars, ≤80 when the body is 1–2 lines (`See:` excluded);
  required on every function over two statements, tests included.
- **Shape:** per function ≤35 statements, complexity ≤25, nesting ≤4, ≤10
  returns; ≤1200 lines per file; no class-level `dict`/`list`/`set`. A file with
  `# ----` headings keeps every `def` under one.
- **No dead code** (`code_rules.py --dead-code` sweeps the program).
- **Module-scope imports**, except to break a real cycle (named in the
  docstring). Never import another module's `_name`; make it public.
- Compressing text keeps every measured count, script name and mechanism.

### Shell and search

- **Use the Grep tool, never `grep -r`** (it honors `.gitignore`, skipping tens of
  GB). Scope any search of data directories.
- `grep "a\|b"` finds nothing in bash; use `-E "a|b"`. Zero matches = broken query.
- Heredocs eat backslashes: write Windows paths, regexes and docs with the Write
  tool; build paths with `chr(92)` or forward slashes.

## Assets and references

- **`references/` is for comparison only, never for runtime assets** (Blender and the
  remaster's downloaded scans live there too; nothing a tool needs lives in `temp/`). Vanilla
  Skyrim files come via `asset_convert/sources/skyrim_assets.py`. Look there before
  assuming a reference project doesn't exist.
- Vanilla `.psc` sources: `<SSE>\Data\Source\Scripts` (`find_skyrim_source_scripts()`
  in `papyrus_compile.py`); other mods' sources sit beside them, so check a file is
  Bethesda's before calling a pattern vanilla.
- **LE assets are SSE-compatible**; never dig through SSE-format assets. Read BSA
  meshes with `asset_convert/nif/sse_nif.py` (`read_nif`). Output is written LE
  (uv2=83). **Except `.hkx`: every shipped hkx is 64-bit** via
  `convert_hkx_to_amd64()`.
- Use `references/nif [version].xml` for valid Skyrim NIFs (newer than the
  `asset_convert/nif/nif.xml` we load); analyze with `asset_convert.nif.nifcore`.
- `output/Oblivion.esm` is a folder (the file is `output/Oblivion.esm/Oblivion.esm`);
  a write failure there means overwriting a folder, not a locked file.

## Navmesh

🛑 **Load the `navmesh` skill before any navmesh work** (a change to
`native/src/navgrow/` or `tes5_import/navmesh/`, a pin, a walk stall, the shared
cache). Its hard rules (protected cells, pinned cells, the cache) are part of
this file.

## Documentation

- **Findings go in `docs/`, not just memory** (memory is per-machine). Record
  learnings once confirmed. Search memory before writing one; strengthen, don't copy.
- Keep this file short: each rule once, one-clause reasons; examples and history
  go in `docs/`. [docs/README.md](docs/README.md) is the index: `reference/` (what
  a format IS), `commentary/` (why shipped code is so; `<package>_<subsystem>.md`,
  opens with `**Code:**`; the default), `plans/`, `audits/` (dated sweeps with
  counts), `assets/` (`banner.png`/`favicon.ico` load at runtime).

## Code review: run the claim, don't read it

- Ship a finding only with a reproduction, a real-data query, or a
  failing-then-passing test; otherwise delete it (never "possible issue"). Every
  number is measured this session. Read code; don't infer. Mark verified vs
  suspected. No nitpicks (edge cases, style, naming).
- Judge whether each change is right, not whether it runs: authored value vs
  constant, settled decisions, effect on Oblivion/Nehrim output.
- 🛑 **Fork PRs: check Commits and Files tabs before merging.** History was
  rewritten 2026-09-26 to purge `morrowind_dialogue.swf`; an older branch brings it
  back under any merge style. Flag a PR containing commit `88fe78ac`, commits
  already on master, or that `.swf` (author must rebase), and any added binary
  (`.swf`, `.dds`, `.nif`, `.bsa`, `.dll`).
