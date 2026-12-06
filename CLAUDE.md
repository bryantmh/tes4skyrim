# TES4-to-TES5 Conversion Project — AI Context

Convert TES4 (Oblivion) master/plugin files to TES5 (Skyrim) format.

| Stage | Package | Responsibility |
|---|---|---|
| Export | `tes4_export` | Reads TES4 binary, dumps every record to KEY=VALUE text. **Pure dump — no transformations.** |
| Import | `tes5_import` | Reads the text, writes a binary TES5 ESM/ESP. **All TES4→TES5 transformations live here.** |
| Assets | `asset_convert` | Meshes, textures, SpeedTree, collision, sound, LOD, BSA packing |
| Scripts | `script_convert` | TES4 script → Papyrus |

`convert.py` orchestrates all stages. Quick start:

```bash
python convert.py -f Oblivion.esm      # full pipeline for one file
python -m pytest tests/test_import.py -v
```

See [docs/reference/pipeline.md](docs/reference/pipeline.md) for all commands,
caching, skipped record types, the export text format, and the directory layout.

---

## Safety rules

These protect things that are hard or impossible to get back.

- 🛑 <a id="safe-run"></a>**Every shell command runs inside
  `python tools/validate/safe_run.py`**, which gates the `.py` files it wrote.
  The hook wraps a Bash command for you; PowerShell must name it
  (`safe_run.py <program> [args...]`).
- 🛑 **Unlink every junction before removing a worktree.** Linking live
  `export/`/`output/` into a worktree is fine; `git worktree remove --force` and
  `rmtree` both follow junctions and delete the real tree, and both dirs are
  gitignored so nothing restores them. Order: `os.rmdir()` each link, verify each
  target still has its files, then remove. `is_junction()` misses them — track
  links as you create them.
- 🛑 **Never overwrite an artifact to set up an A/B or comparison.** Work on
  scratchpad copies and point the tool at them — regenerating wastes the user's
  time and destroys the baseline. Copy the whole `.esm`, not hashes.
- 🛑 <a id="formid-drift"></a>**Never ship FormID drift without asking first.**
  Moving even one existing id breaks the user's saves. Measure the count, stop, and
  ask. FormIDs are hashed, not counted — `derive_formid(site, key)` — so allocation
  order is irrelevant and generators can go anywhere, but:
  - `key` must be **authored** data (source FormID, EditorID, TES4 model path),
    never a value we compute.
  - Changing the hash input, region, or `FORMID_SCHEME_VERSION` renumbers
    everything.
  Guarded by `tests/test_formid_determinism.py`; details:
  [performance.md](docs/commentary/performance.md#formid-determinism--the-save-game-contract-rewritten-2026-08-17).
- **Git: the user commits after in-game testing.** Never `git commit`, `git push`,
  `git stash`/`stash pop`, `git add`, or `git rm` (use plain `rm`). Never
  `git reset` — it destroys the user's own staging.
  <a id="staging-is-single-use"></a>If the user authorizes staging, it covers that
  one action only, not your next edit or turn. Stage hunks via
  `git apply --cached`, never whole files (they carry the user's own work), and
  never `git add -A` / `-u` / `.`. If unsure whether authorization still applies,
  it does not.
  `git mv` is fine. When staging: read each diff then and stage only your own
  hunks (other sessions share the tree); say first if your work and theirs depend
  on each other; never re-split the user's named set by author. A stage request
  means confirmed in-game, so its test and doc go in the same stage. Never
  mention staged files.
- **Stay out of the live, heavily modded SSE install** except for its sanctioned
  use. It is full of other mods' assets, so it tells you nothing about this
  converter. Never inspect it to check whether your changes were deployed —
  trust the user's deployment statements.

  | Path | Use it for | Not for |
  |---|---|---|
  | `...\content\app_489830\depot_489833\` (unpacked exes) | exe decompilation | assets, deployment checks |
  | Oblivion / Nehrim LE install | BSA files and NIFs | anything Skyrim-side |
  | The modded SSE install | Papyrus logs, reading `Skyrim.esm`, and the vanilla `.psc` sources in `Data\Source\Scripts` | everything else, especially verifying deployment |

## Working with the user

- 🛑 **After a compaction or resume, `.claude/hooks/worklog_gate.py` blocks every
  tool until the whole run worklog that session was using has been Read** (it tracks the lines covered):
  [mwscript_full_runs.md](docs/audits/mwscript_full_runs.md) for Morrowind-format runs,
  [oblivion_quest_runs.md](docs/audits/oblivion_quest_runs.md) for TES4 runs,
  [fallout_quest_runs.md](docs/audits/fallout_quest_runs.md) for Fallout runs. A session that never read or
  edited a worklog is not locked. Update a quest's entry in place. **Past 800
  lines, compact it before adding more** (the hook refuses an edit that grows it
  past that), yourself, never with subagents: one ledger line per run, ~10 lines per
  quest entry (status, proven cause, fix, failed attempts); move superseded detail
  to the next `docs/audits/<worklog>_archive_<n>.md`, never delete it.

- Spawn subagents only when it clearly saves cost: focused or repetitive work a
  smaller model can do from a complete prompt. Rarely more than 3. Haiku for
  mechanical work (search, reading files, simple bulk edits), Sonnet for anything
  needing judgment; always medium effort, never inheriting the parent model.

- 🛑 **A question asked mid-task: answer it directly, then end the turn.**
- **"Diagnose" means report the cause and proposed fix, then wait.** Propose
  unapproved design changes first; test-harness steps need no approval.
- **Otherwise finish the whole task without stopping** — no option menus, "go
  ahead?" or interim reports; never revert your own work unprompted.
- The prompt is complete as written. A design question asked twice: stop and let
  the user choose. An approved plan is a contract. "I need X anyway" = do X too.
  An obvious gameplay bug found while testing gets fixed, not listed.
- Read a file the user names before writing it.
- **A fact the user states is ground truth — don't search to confirm it.** Search
  only for what they didn't tell you. If the code later contradicts it, say so in
  the final report.
- **A mechanism the user names is the lead — build it to completion.** Never swap
  in a cheaper substitute, and never drop it because it is "invasive" or "needs new
  records". Cost is never a reason, only correctness. If it truly cannot work,
  prove it with a measurement and say so.
- Build the implementation idea the user describes, not your own preconception
  of it. NEVER silently swap an approved design for your own
- **Do the task asked, at the size asked.** Size the work by the request, never by
  what you don't know: a UI change is a UI change, not an investigation of the
  subsystem behind it. Feeling a task is too big is the signal you've inflated it.
- If the user gives multiple constraints for a bug, the fix must satisfy all of
  them. Work in the order the prompt presents.
- Measure the invariant the user asked for, not a proxy for it.
- **Trust the user's in-game results.** Never question whether they tested
  something or rebut a result with file timestamps. Reading Papyrus logs to
  diagnose is encouraged; using them to dispute the user's report is not. A crash
  they call yours is yours: diff your artifact against the last good one.
- **A user report is about their build, not yours.** Diagnose from the log they
  gave plus the source (`tes_runtime/`, `tes5_import/`, `external/`) — "absent
  from my `export/`/`output/`" says nothing about their bug.
- **Never ask the user to leave the game running, reproduce a bug, or replay
  something.** Their game time is the [last resort](#attach-to-the-live-game). If
  they offer the game with the bug already onscreen, use it right away.
- **Report honestly.** Say what is untested or skipped and why. Never describe an
  unverified change as working.
- **Reply in plain, ordinary words** — "I keep my own list", not "the queue is
  DLL-owned state". American spelling ("color", "center"). Say whitelist and
  blacklist, not allowlist/blocklist. Reports stand alone (goal, status, changes,
  open items); every image must actually open for the user: a markdown link
  with a workspace-relative path to a file INSIDE the repo (copy scratchpad or
  instance images into `temp/<task>/` first; AppData or absolute paths do not
  open), or send the file itself. Use proper grammar. "They" is not a singular pronoun.
- Other sessions' transcripts are files on disk — you can read them.

## Approaching a bug

- **Fix one bug at a time**, edits included, before moving on. A second bug found
  while fixing gets fixed too.
- **All fixes must be generic.** Oblivion and Nehrim are only test files — we
  never know what plugin this runs on. Never patch for a single record or file.
  Never scope a fix to one game.
- **The goal is complete conversion.** Don't strip something out because
  converting it is complicated, and never fix a crash by deleting data.
- Find a quest, NPC or package the user names by reading `export/`, never from
  memory of the game.
- **Never guess a value**; copy it verbatim from source or say it's unavailable.
- Never classify by filename; never touch or blame `unknown_*` NIF/Havok fields.
- Never store state on a vanilla actor value. A ported mechanic keeps Skyrim's own
  notices and UI.
- Ask before adding a runtime-DLL requirement to a feature. The exception is a
  Morrowind or Fallout feature Skyrim has no native support for (Morrowind's
  dialogue, Fallout's guns); it never covers an Oblivion feature. All of it is
  LegacyRuntime ([parts](tes_runtime/README.md#for-developers)). Every new
  runtime file goes in `tes_runtime/legacy/`, never `tes/`, `fallout/` or
  `morrowind/plugin/`; a file of those three you modify moves to `legacy/` in
  the same change (with its build lines), so they empty out as work goes on.
- 🛑 **An engine address added to a runtime ships for every build in the same
  change** (AE 1.6/1.7, SE 1.5.97, VR 1.4.15): map it with
  `python -m tools.disasm.pre_ae_map --plugin <part> --listed`, check every
  offset and slot its path reads on SE and VR (`tools.disasm.pre_ae_fields`;
  player fields and slots go through `PlayerField`/`PlayerSlot`), list it in the part's
  `pre_ae_ids.txt`, and `--write` the table
  ([pre-AE tables](docs/reference/address_library_formats.md#pre-ae-tables)).
  An id no anchor proves goes in `HAND_PROVEN` with its disassembly proof.
- If you don't see the described problem, the test data is not stale — there is
  always a real problem to find.
- **Look for the authored indicator.** Everything in the original plugin works for
  a reason; needing a heuristic usually means the approach is wrong.
- **Census vanilla before calling something wrong.** If Skyrim.esm or the DLCs do
  the same thing at scale, it is legal — several docs record "verified
  vanilla-legal, don't fix this". Conversely, "all 3,740 vanilla records write 0
  here" is the strongest evidence for what to write.
- **Prefer the engine's own mechanism over a Papyrus approximation** (force greet
  is a package; `SetAlert` is native, not `DrawWeapon()`). The wikis
  under-document both games, so check for a real equivalent before declaring one
  absent.
- **A symptom's cause is often several layers away.** Frozen NPCs have traced to
  navmesh, condition params, package data, and behavior graphs in turn. A
  plausible story is not a diagnosis — confirm the mechanism before fixing.
- <a id="master-blindness"></a>**If the plugin has masters, suspect master-export
  blindness first.** Morrowind_ob and the ESPs depend on Oblivion.esm (Nehrim and
  Oblivion are standalone). The recurring defect: an import phase indexes only
  `by_type` — the current plugin's export — and never consults
  `ctx.master_export`, so master-owned packages, items, scripts or refs resolve to
  nothing and the feature silently dies.
- **Morrowind has two modes, and both must be tested:** authored masters
  (Morrowind, Tribunal, Bloodmoon), and Morroblivion (Morrowind_ob.esm plus the
  Morroblivion-Morrowind compat patch). The full OpenMW source is in `references/`.
  - 🛑 **Morrowind.esm is always exported in authored mode, never Morroblivion
    mode.** An export whose `_HEADER.txt` lists `Morrowind_ob.esm` or the compat
    patch as masters is wrong — flag it; it is not the user's setup.
  - Tamriel_Data and TR_Mainland are built in hybrid mode (the configured
    default; never pass `--morrowind-source` on a user build), whose masters
    include Tribunal.esm and Bloodmoon.esm and their Hybrid .esp files. Test
    runs keep the old `morroblivion` mode.

### When an idea isn't working

- **Two failed attempts on one theory means the theory is probably wrong.** Don't
  re-apply a variant without new evidence. Go back to the sources below, find a
  different mechanism, and say plainly that the earlier explanation was wrong.
- **Marginal gains in one place with regressions in another mean the idea is
  wrong** — it will not reach the goal with more iteration. Drop it and find
  another one.
- **While iterating on a repeated in-game failure, write no tests or docs** until
  the fix is confirmed in game. Each round trip costs them a full
  build-and-play cycle, and tests written against an unconfirmed theory encode the
  wrong theory. Confirmed means the user's game OR your own before/after pass on
  the headless test instance; either way, add the regression test and the doc
  note at once, without waiting for the user.
  Don't then delete prose written for a wrong theory; do revert regressing code.
- A theory must predict what the user saw; a census deviation is not a diagnosis.
- Never trade working behavior for an unproven fix of a lesser defect.
- Settle it offline before asking the user for an in-game test; at most one
  instrumented run per bug.

### <a id="regression-read-the-commits"></a>Regressions: read the commits

"This used to work" means the cause is on a `+` line in a recent diff.

```bash
git log --oneline --since=3.days                 # candidates
git show <sha> -- script_convert/ tes5_import/   # read the + lines
```

Read every candidate diff before rebuilding at an old commit, writing a probe, or
re-examining the same record. "Nothing changed in this window" means the tool is
broken, not that nothing changed. Generated `.psc`/`.pex` are artifacts too:
`--import-only` does not regenerate scripts, so a behavioral regression means
reading `script_convert/` diffs and running `--scripts-only`. Still unfound:
`git log -S'<symbol>'`, then byte-diff one asset built in a detached worktree at
`<sha>^`. Changing a call's emitted shape: grep post-pass regexes for the old one.

## <a id="verifying-your-work"></a>Verifying your work

Work down this list and confirm every finding against a second source. The order
comes from what actually solved 46 recent bugs
([diagnosis_sources.md](docs/audits/diagnosis_sources.md)).

1. **The authored data against ours.** Read the source record, script or mesh in
   `export/`, what we wrote in `output/`, and the code between them. Put a
   working case beside the broken one and diff them: another creature, mesh or
   record of the same kind that works, or vanilla's version of the feature. This
   solved more bugs than any other source.
2. **The user's logs and words.** Papyrus, crash and runtime logs from their run,
   and what they saw; their observations cracked as many bugs as disassembly.
   For "this used to work", [read the commits](#regression-read-the-commits).
3. **Code that has already done the work.**
   - `references/skse64-master`: engine class layouts and addresses.
   - `references/openmw`: how Morrowind behaves.
   - `references/xOBSE-master`: what an Oblivion or OBSE function really does.
   - `references/fnv_decomp`: byte-matching C++ decomp of FalloutNV.exe
     1.4.0.525. Oblivion's engine lineage, so read it before disassembling
     either source game (packages, conditions, script functions).
   - `references/xEdit`: `Core/` has every record type's binary layout, so it's
     the first stop for a layout lookup.
   - For meshes: `references/nif*.xml` and the NifSkope source.
   - For behavior graphs: Haviour, Pandora and `skyrim-behavior-modding-guide.txt`.
4. **Disassembly, for why an engine does something.** A theory from disassembly
   is still a theory; confirm it against data before building on it.
   - **Unpacked Skyrim exes** in
     `C:\Program Files (x86)\Steam\steamapps\content\app_489830\depot_489833`:
     `SkyrimSE.<version>.unpacked.exe` (1.5.97, 1.6.659, 1.6.1170, 1.7.104) and
     `SkyrimVR.exe.unpacked.exe` (1.4.15). All disassemble statically (a retail
     Steam copy is encrypted); crash logs map across via the Address Library.
     **Start with 1.6.1170, the build the user plays**; use the others to
     confirm. See
     [address_library_formats.md](docs/reference/address_library_formats.md#two-id-generations).
   - **`Oblivion.exe`** in the Nehrim install, for how the source game really
     behaved.
   - <a id="ck-is-a-source"></a>**`CreationKit.exe` (Steam)**: not DRM-packed, and
     the best source for why a record is rejected. Asserts carry file+line; it
     keeps 1,114 Bethesda source paths, 17k diagnostic strings, and 433 record
     editor dialogs the game strips. Tools: `tools/disasm/ck_srcpaths.py`,
     `ck_strref.py`, `skyrim_disasm.py --exe <ck>`. Runtime behavior still comes
     from the game exe; the CK can disagree with the game
     ([ck_vs_game_missing_objects.md](docs/commentary/ck_vs_game_missing_objects.md)).
     Details: [ck_exe_disassembly.md](docs/commentary/ck_exe_disassembly.md).
5. **A vanilla census** of the Skyrim.esm dump at `references/Skyrim.esm`, the
   real Skyrim.esm, and `references/Skyrim Meshes`. It picks the value or pattern
   to write; it shows what, not why. **Verify binary layout against both the
   xEdit definition and a real Skyrim.esm dump.**
6. The Oblivion/Nehrim install at `D:\Other Games\Nehrim At Fate's Edge\Data`.
7. **Wikis, then the web.** The offline CK wiki (`references/SkyrimCKWiki_210522`)
   and CS wiki (`references/cs_wiki`), then UESP via
   `python tools/misc/uesp_lookup.py`. Never WebSearch or WebFetch UESP or the CK
   wiki (they 403); an empty result means fix the query. Wikis describe; they are
   sometimes wrong. Last, a web search for other authoritative sources.
8. **Project docs and memory are leads, not evidence.** In the census they were
   wrong about twice as often as they helped. Check a claim against code or data
   before repeating it, and fix the doc when it's wrong.
9. <a id="attach-to-the-live-game"></a>**Last resort, only in extreme need: the
   user's live game or added logging.** Both spend the user's own time (the
   headless test instance does not). Use the live
   game only when the user offers it with the bug already onscreen. The live
   Steam process disassembles (decrypted in memory) with RVAs matching the
   running build; recipe: [REFR angle hang](docs/commentary/tes5_import_world.md#refr-angle-normalize-hang). Added logging
   costs the user a full build-and-play cycle, so do it rarely and thoroughly.

- Never blame a bug on LE-vs-SSE mesh format differences — verify engine theories
  externally first.
- **A clean audit is not an alibi.** If every check passes and the symptom is
  real, suspect a value the engine chokes on, not a structure it rejects.
- 🛑 **Reproduce an in-game bug on the headless test instance, rerun after the
  fix, and show before/after screenshots as links.** Untested = say so. Load
  the `test-instances` skill first and use its tools (`questtest --fast` with a
  `.tes4test`/`.mwtest` case, `shot`). Check out an instance first
  (`test_instance checkout`) and check it back in when done.
- Verify every case a change touches, not one; never fit a constant to one cell.
- **The user's live game:** probe at once when offered; for steps they must do,
  end the turn and start on their "go". Never freeze it (no cdb sampling, `help`
  or FormID scans, `GetGraphVariable*`, hot-function hooks) or steal focus.

## Testing and building

- **Targeted tests only** — the tests for files you changed, never the full suite;
  don't re-run an unchanged result.
- **Keep every test command or script under 120 seconds** (background steps
  too); never set a long
  timeout. Narrow the scope instead: one cell, 2–3 NIFs, one record type (most
  tools take `--cell` / `--max N` / `--workers`). If something can't be scoped
  down, say so. Test scripts print as they go and write each result as computed;
  on timeout, use what was written — never re-run the same sweep smaller. This
  limit does not apply to real pipeline runs.
- 🛑 **Never start a test run or long background job without a fallback timer**
  (a Monitor or wakeup at ~2x its expected time, plus `--stop-on-fail` for case
  runs) that checks progress and stops a stalled run. Never sit waiting on one.
  How: the **test-instances** skill.
- **Builds queue themselves; launch them without checking the load.** `convert.py`
  and `create_lod.py` take a machine-wide lock
  ([heavy_lock](docs/commentary/performance.md#one-heavy-job-at-a-time)), so a
  build that prints "Waiting for the running heavy job" is queued, not hung.
  Targeted tests first, then builds. While yours runs, wait for its completion
  notification and don't fill the wait with busywork. A lock held by the same
  plugin+stage means yours is a duplicate. An empty log is not a dead job.
- **Build only the plugin under test**; ask, with the cost, before any build the
  change doesn't need. Nehrim scripts also rebuild `Translation.esp`'s.
  Morrowind-format plugins have no scripts stage. Morrowind changes are tested via
  the compat patch, `Tamriel_Data.esm` and `TR_Mainland.esm`, always with
  `--morrowind-source morroblivion`.
- **Plugin outputs ship as archives** (`S.bsa`, then `S - Part 2.bsa`, `S - Part 3.bsa`, ...; script
  sources included); the pack deletes the loose copies. Plugin-less outputs (LOD, asset-only mods, the UI) stay loose. Use `--keep-loose` when you need
  loose files; read output through `asset_convert/sources/output_files.py`, never by assuming a loose path
  ([archive-only output](docs/commentary/asset_convert_bsa.md#archive-only-output)).
- **Don't start a build until you're sure the fix is correct:** edits finished,
  targeted tests passed, your own diff re-read.
- <a id="build-every-file"></a>**Build every stage your changes touch before
  reporting back**, into `output/`, so the user can launch the game immediately:

  | Changed | Run |
  |---|---|
  | `tes4_export/` | `python convert.py -f <plugin> --export-only` |
  | `tes5_import/` (records, navmesh, packages, dialogue) | `--import-only` |
  | `script_convert/` | `--scripts-only` (compiles .psc → .pex) |
  | `asset_convert/nif/nif_converter.py`, collision, skin | `--meshes-only` |
  | `asset_convert/havok/` (creature skeleton, behavior, ragdoll, mesh) | `--creatures-only --only <folder>...` (folders under `meshes/creatures/`; drop `--only` for a change every creature or FNV gun needs) |
  | `spt_*` | `--speedtrees-only` |
  | sound conversion | `--sounds-only` |
  | LOD | `tools/release/create_lod.py --worldspaces <EDID>` |

  🛑 <a id="static-scripts-rebuild-all"></a>**A change to
  `script_convert/static_scripts/` rebuilds `--scripts-only` for EVERY
  masterless plugin with an `output/` folder (Oblivion.esm, Nehrim.esm,
  FalloutNV.esm)**
  Each ships the same-named `TES4Polyfill.pex`; installed together, one game's
  copy overrides the other's, so a stale copy breaks every game's newer calls.

  Several areas means several stages. Other flags:
  `--extract-only`, `--prune-textures-only`. Report what you
  built and any failures verbatim; if a stage can't be run, say which and why.
- <a id="blast-radius"></a>**After the build, measure the change's blast radius
  and read it for regressions before reporting.** Count every site the change
  touches in at least the file you are working on (or its master if examples are few) and read each one that now behaves differently. A fix that is right for the bug's script is often wrong elsewhere. Report the counts and any regression, and fix it.
- 🛑 **`-f` takes the plugin's filename, never the mod or folder name:**
  `-f TR_Mainland.esm`, not `-f "Tamriel Rebuilt 25.08.12"`. A wrong name
  builds a phantom plugin whose sidecar breaks the real one in game
  ([pipeline.md](docs/reference/pipeline.md#-f-takes-the-plugin)).
  `--list-mods` shows each mod's plugins.
- 🛑 **Fallout 3 builds always pass
  `--data-dir "C:/Program Files (x86)/Steam/steamapps/common/Fallout 3 goty/Data"`.**
  The configured Data folder is New Vegas (TTW), whose own `Fallout3.esm` builds into
  `Fallout3.esm (Fallout New Vegas)/` instead
  ([same-named plugins](docs/commentary/asset_convert_mod_ingest.md#same-named-plugins)).
  Confirm the "Files:" line names `Fallout 3 goty`.
- An asset-only mod (no ESP/ESM) is the one exception and is still a `-f` target: `--import-mod` registers
  a pseudo-plugin, so its asset stages run normally (`python convert.py -f
  "Tamriel Landscape Pack" --speedtrees-only`); only record stages are skipped.
  `--list-mods` shows them.
- **A `--*-only` flag is a stage, not a scope** — `--lod-only` bakes every
  qualifying worldspace, masters' included. Confirm the target from the first
  output lines; a banner is not progress. Scope with `--only <names>` where a
  stage honors it (today: `--creatures-only --only rat`); for a stage that
  doesn't, add the scope before running the whole stage for one unit.
- **LOD builds only via `create_lod.py --worldspaces <EDID>`, never
  `--lod-only`.** A worldspace bakes once from its owner plus every plugin as an
  overlay. Run `--dry-run` first; the plan names owner and overlays.
- **A full `--meshes-only` rebuild is expensive** (~20,000 meshes, many minutes at
  100% CPU). Rebuild only the meshes your change affects; if a change genuinely
  touches every mesh, say so when you run the full stage.
- **Build the mesh in the plugin the user named.** A Nehrim issue rebuilds under
  `Nehrim.esm` even if a same-named mesh exists under `Oblivion.esm`.
- **Never batch-test many NIFs** — test 2–3 specific to the bug. If a batch is
  genuinely required, use `cpu_count() - 1` workers (single-threaded runs cap at 10
  NIFs). Compare the `output/` mesh against the `export/` mesh and a few similar
  Skyrim meshes.
- If a change makes a cache (e.g. the collision cache) generate differently, bump
  its version.

## Writing code

- **Simpler is better.** Deletion and simplification are core to the work: a
  change that removes lines, or adds only a few, beats one that adds many. Keep
  cyclomatic complexity low.
- **No duplicated code.** Check whether it's already built; point to it or pull
  it into a shared function. **De-duplicating code that can drift is a
  priority:** when a fix touches one of several copies of the same rule (path
  resolution, header parsing, naming), fold them into one function in the same
  change — the unfixed copy is the next silent bug.
- **Use the vendored OpenMW (`external/openmw`) instead of hand-rolling what it
  already does** (e.g. `ESM::InfoOrder` for dialogue order), so our behavior
  can't drift from OpenMW's. Hand-roll only when calling it would make the code
  more complex; vendor a missing header from `references/openmw` first.
- Don't preserve backwards compatibility in code — delete what is no longer used.
  (Save-game compatibility is different: see [FormID drift](#formid-drift).)
- <a id="end-user-state"></a>**Except what end users already have installed.**
  This ships to users whose converted output, sidecars, patched UI movies,
  inis and saves can come from ANY older build. When a runtime path, file or
  name moves, the runtime keeps reading the old one (current wins, logged as
  `DEPRECATED`, marked for removal) and the converter deletes the old copy on
  its next rebuild. Cleaning up the developer's own `output/` by hand is a fine
  one-off during development, but it never counts as the fix.
  ([legacy paths](docs/reference/tes_runtime_fragments.md#legacy-sidecar-paths))
- **Performance matters** — this must run quickly on a modest PC. If your change
  makes a step significantly slower, optimize: Python first, then native C++ if
  needed. Judge speed by a cold build: end users convert any mod, with no cache.
- FO3/FNV-specific code goes in its own `<stage>_<game>.py` beside the stage
  (e.g. `tes4_export/export_falloutnv.py`); the main file stays a call site.
- Keep files under ~1200 lines; split by responsibility when one grows.
- <a id="tools-first"></a>**Check `tools/` before building anything bespoke.**
  ~147 tools exist — catalogue in
  [docs/reference/python_tools.md](docs/reference/python_tools.md). Folders:
  `generators` (code imports their output — never delete blind), `release`,
  `validate`, `audit`, `live`, `disasm`, `nif`, `creature`, `dialog`, `script`,
  `lod`, `esm`, `navmesh`, `misc`. Order:
  1. Use the existing tool.
  2. If it almost fits, extend or fix it. Never write a parallel script, and never
     work around a broken tool while leaving it broken.
  3. Only if nothing is close, write a new one — and add it to `python_tools.md`
     in the same pass, or the next session will rebuild it.
- <a id="one-off-goes-in-temp"></a>**A script that chases one bug goes in `temp/`
  or your scratchpad, not `tools/`.** A tool re-answers its question on new input;
  if nothing new would change its output, it's a one-off. A/B and bisect harnesses,
  censuses whose answer ships as a constant, and anything naming one
  plugin/mesh/creature are one-offs — finding to `docs/`, script to `temp/`.
  `tools/` scripts take arguments and produce general output.

### Performance and memory

- **Do each piece of work once per run.** Read a file, parse a binary, scan
  the masters' records or build an index once, and share the result with
  every step that needs it; never re-derive what an earlier step already
  computed. Keep it in memory for that run only. A cache between runs is
  justified only by a huge win (the navmesh cache).
  ([shared readers](docs/commentary/performance.md#import-once-per-run))
- Multiprocessing, not threads, for pure-Python work; `ThreadPoolExecutor` only for
  I/O and subprocesses. The output ESM must stay byte-reproducible. Rules and
  measurements: [docs/commentary/performance.md](docs/commentary/performance.md).
- Every `subprocess` call in the pipeline passes `**POPEN_FLAGS`
  (`subprocess_flags.py`) — otherwise a per-file stage opens a console window per
  file under `pythonw`.
- Loose assets in a shared Data folder belong to the masterless plugin only — gate
  on `_is_masterless`, or every expansion re-copies and re-transcodes its master's
  tree.
- 🛑 **Never limit workers** (`cpu_count() - 1`); on WinError 1450/ENOMEM, wait
  and retry alone at full count. Never put a pool over the ~2.1 GB export index
  (each worker copies it): run single-process or use the project's runners.
- Probe scripts with a pool need a `__main__` guard; probe subprocesses pass
  `**POPEN_FLAGS`.

### <a id="doc-rules"></a>Code rules (every `.py`) — enforced by a hook

`.claude/hooks/doc_rules_gate.py` runs `--gate-diff` before an Edit lands and
refuses it, charging the lines you changed plus the comments above them.
`--gate-file` scores a whole file including old debt; use it only to audit before
refactoring.

- A hook report naming a file and line: fix it in the next tool call.
- **When the hook fires on old debt, fix it properly** — examine the whole file,
  no line golf. If a file needs splitting, pull out the right thing, not
  necessarily the thing you're working on.
- **Check before you edit a big function.** Run `code_rules.py --gate-file
  <path>` first: a function already over a limit, or a comment above the lines
  you change, is charged to your edit. Plan the split as part of the change.
- `oversized-files` is a ratchet: it fires only when your edit raises the count.
  It counts code lines, so trimming comments can't clear it — remove or relocate
  code.
- An import and its use may land in separate edits. Unused imports and undefined
  names are checked when the turn ends, not per edit.
- **Prose:** only a docstring, a one-line 120-char `#:` attribute doc, or a
  `# ----` heading. A docstring states the contract, never the story; rationale
  and measurements go in `docs/`, cited by `See: docs/<file>.md#anchor` (the gate
  checks path and anchor — always include the anchor).
- **Docstring budget:** at most 480 chars, and at most **80** when the body is
  one or two code lines; a `See:` line doesn't count. Every function over two
  statements needs one, tests included.
- A comment is prose wherever it sits — the scanner tokenizes, so end-of-line
  placement hides nothing, and `# noqa`/`# pragma`/`# type:` count too. An inline
  comment means the code can't state its intent — fix the code.
- **Shape:** per function ≤35 statements (not lines), complexity ≤25, nesting ≤4,
  ≤10 returns; ≤1200 lines per file; no class-level `dict`/`list`/`set`.
- **No dead code:** no unused import or variable, no undefined name, nothing
  unreachable. `code_rules.py --dead-code` is the whole-program sweep.
- **Imports go at module scope.** Keep one inside a function only to break a real
  import cycle, and name the cycle in the docstring. Never import another
  module's `_name`; drop the underscore to make it public.
- **A file with `# ----` section headings keeps every `def` under one.**
- When compressing text, keep every measured count, script name and mechanism;
  drop the narration and dates.

### Shell and search gotchas

- **Search with the Grep tool, never `grep -r`.** It honors `.gitignore`, so it
  skips `export/`/`output/`/`references/` (tens of GB) and covers the repo in ~1s.
  Never grep whole data directories — scope it.
- `grep "a\|b"` silently finds nothing (bash eats the backslash). Use
  `grep -E "a|b"` or `-e a -e b`. Zero matches is a broken query, not evidence.
- A bash heredoc eats backslashes (`\a`, `\1`, `\_`). Never write a Windows path,
  regex or doc text through `cat <<'EOF'` / `python - <<'EOF'` — use the Write
  tool, and build paths with `chr(92)` or forward slashes.

### Scripts

When restructuring `script_convert/` (new modules, moving logic between layers),
run the decision procedure in
[script_convert_architecture.md](docs/reference/script_convert_architecture.md) §3
and score it with `python tools/script/arch_fitness.py --fail-on-regression`. For
ordinary fixes the edit gate is enough.

## Assets and references

- **`references/` is for comparison only — the pipeline must never resolve
  runtime assets through it.** Vanilla Skyrim files come via
  `asset_convert/sources/skyrim_assets.py` (cache in `export/skyrim_assets/`, else
  auto-extracted from the SSE BSAs via the registry-detected install).
- `references/` holds other projects (`NIFConverter/`, `xEdit/`, `UESP/`,
  `nifskope`, `openmw`, and more) — look before assuming a reference doesn't exist.
- <a id="ck-wiki-offline"></a>**What a Papyrus native does:**
  `references/SkyrimCKWiki_210522/skyrim/<Func>_-_<Script>.html`. Grep it before
  describing one — never invent semantics. Oblivion: `references/cs_wiki/` (.txt).
- **How vanilla scripts use it:** the game's own `.psc` sources, at
  `<SSE>\Data\Source\Scripts` — the directory `find_skyrim_source_scripts()`
  (`papyrus_compile.py`) resolves and the script stage compiles against. Other
  mods' sources sit beside vanilla's there, so check a file is Bethesda's
  before calling a pattern vanilla.
- **LE assets are SSE-compatible** — never dig through SSE-format assets. BSA
  meshes are SSE-format; read them with `asset_convert/nif/sse_nif.py` (`read_nif`
  converts BSTriShape to LE NiTriShape in memory; pyffi Patch 8 supplies the SSE
  read layouts). Output is always written LE (uv2=83), which SSE loads natively.
- **Except `.hkx`: every hkx we ship is 64-bit.** `convert_hkx_to_amd64()` is the
  mandatory final step.
- Use `references/nif [version].xml` for valid Skyrim NIF behavior — newer and more
  correct than pyffi 2.2.3's bundled version. Use pyffi with the clock monkey patch
  when analyzing.
- `output/Oblivion.esm` is a folder; the .esm goes in
  `output/Oblivion.esm/Oblivion.esm`. A write failure there means you're
  overwriting a folder with a file, not that a file is locked.

## <a id="navmesh-changes"></a>Navmesh changes

- 🛑 **Protected cells never change without explicit consent:** Oblivion
  `ImperialDungeon*` and Nehrim `SchattenrufMine*`, nothing else (Morrowind has
  none). Check them on every change (`tools/navmesh/navmesh_ab.py build` +
  `protected`); one differs → stop and ask.
- 🛑 **Pinned cells are a separate by-name check, not protected cells.** Never edit
  the user's pins. Your own pins must be clean (no overlaps, holes, slivers),
  proven by the walk, and shipped via `tools.cellview.bake.mesh_to_esm`, never a
  reimport.
- **Be mindful of whole-plugin navmesh rebuilds:** run one when the work needs
  it, never several in a row. The one build is cellview's (`world.cell_entries`).
- A navmesh regression gets the smallest fix in the step that regressed.
- Navmesh logic is C++ only (`native/src/navgrow/`), in the per-cell build
  cellview runs. Changes touch only the cells that need them and keep speed.
- Every comparison reports every health trait (topology, width, connectivity,
  coverage, height, slope, doors, `engine_check`), per plugin, interiors and
  exteriors apart, with protected and pinned cells by name.
- Look first (`render.py --collision`, cellview, a screenshot); a walk stall
  goes through `pathfind_calibrate.py` first.

## <a id="shared-navmesh-cache"></a>The shared navmesh cache

Navmesh generation is the slowest import stage; per-cell results are cached and
published as a GitHub Release asset.

```bash
python tools/navmesh/navmesh_cache.py verify  --plugin Oblivion.esm   # publishable?
python tools/navmesh/navmesh_cache.py install --plugin Oblivion.esm   # get the cache
python tools/navmesh/navmesh_cache_hook.py --install                  # gate pushes
python tools/navmesh/navmesh_cache_hook.py --run                      # publish manually
```

- **Never ship `collision_cache.bin`** — it holds Bethesda's Havok triangles keyed
  by asset path. Only our own `navmesh_geom_cache` pickles go in.
- Never put mtime, absolute paths, or worker counts in a cache key — they're
  machine-local, so every downloader misses.
- **The cache tag is a SHA-1 over the bytes of every `tes5_import/navmesh/*.py`**
  (`navmesh/pool.py:navmesh_geom_cache`). The experimental `lattice/` package
  feeds only its own local `navmesh_geom_cache_lattice/` and never gates a push.
  Any edit to a top-level navmesh file, whitespace included,
  invalidates everyone's cache — republish when you touch it.
  `NAVMESH_PATHS`/`NAVMESH_FUNCS` in `navmesh_cache_hook.py` gate the push; a
  function added directly below a gated one reads as a navmesh change (git's `-U0`
  hunk header names the function above an insertion). Check with
  `navmesh_cache_hook.py --check`.

Rationale and contracts:
[tes5_import_navmesh.md](docs/commentary/tes5_import_navmesh.md#the-shared-navmesh-cache--design-rationale).

## Documentation

- **Findings go in `docs/`, not just memory** — memory is per-machine; a doc is
  the only copy another computer sees. Record new learnings once confirmed (see
  [When an idea isn't working](#when-an-idea-isnt-working) for in-game fixes).
- **Before writing a memory, search memory for the topic** and strengthen the
  existing file instead of adding a copy.
- Keep this file short: each rule in one place, with at most a one-clause reason.
  Worked examples, history and measurements go in `docs/`, linked.

**[docs/README.md](docs/README.md) is the index and says where a new document goes.**

| Folder | Holds |
|---|---|
| [reference/](docs/reference/) | What a format or contract IS — stable, no dates |
| [commentary/](docs/commentary/) | Why the SHIPPED code is the way it is — named `<package>_<subsystem>.md` after the code it explains, opens with `**Code:**`. Measurements, engine behavior, reverted attempts. The default |
| [plans/](docs/plans/) | Designed, not yet built |
| [audits/](docs/audits/) | A dated sweep over a corpus, with counts |
| [assets/](docs/assets/) | Images and icons; `banner.png`/`favicon.ico` load at runtime |

## <a id="code-review"></a>Code review: run the claim, don't read it

An unexecuted finding is a guess — delete it; never soften it to "possible issue".
Ship a finding only with a reproduction, a query against real data, or a
failing-then-passing test.

- Every number is measured this session or absent.
- Read the code; don't infer — inference produces confident nonsense.
- Mark verified and suspected findings differently.
- Don't nitpick: no theoretical edge cases, style, or naming.
- **Judge whether each change is right, not whether it runs**: authored value vs
  constant, settled decisions, and what it changes in Oblivion/Nehrim output.
- 🛑 **Fork PRs: check the Commits and Files tabs before merging.** History was
  rewritten on 2026-09-26 to purge Bethesda art (`morrowind_dialogue.swf`); a
  branch older than that carries the old commits, and any merge style, squash
  included, brings the file back. Flag a PR that contains commit `88fe78ac`,
  shows commits already on master, or lists that `.swf`: the author must rebase
  onto the new master. Also flag any added binary (`.swf`, `.dds`, `.nif`,
  `.bsa`, `.dll`), since a file-type test cannot see art embedded inside one.
