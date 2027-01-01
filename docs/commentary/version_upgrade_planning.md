# Upgrade planning: which steps a new release owes

**Code:** `version.py` — `GLOBAL_STEPS`, `GROUP_STEPS`, `upgrade_plan()`

The upgrade planner answers one question per step: *did this step run, at this
version, for this plugin?* The state file records a version per (key, step), and
the whole design is about choosing the right key.

## <a id="one-table-not-four"></a>One table, not four

The step list exists once, in `core/gui/config.py`: `STEPS` (per-plugin, each with
its `convert.py` flag, tooltip and default state) and `GLOBAL_ACTIONS` (one-off
jobs, each with its tooltip and sidebar button row). Everything else derives:

| Derived | From | Was |
|---|---|---|
| `version.STEP_KEYS` | the key and checklist-name columns of both | a hand-copied 16-row literal |
| `version.GLOBAL_STEPS` | the keys of `GLOBAL_ACTIONS` | a hand-copied frozenset |
| `release_notes.STEP_ORDER` | `[label for _, label in STEP_KEYS]` | a hand-copied 16-row literal |

Order matters — it must read left-to-right, top-to-bottom off the sidebar
buttons — and deriving it is what makes that automatic rather than asserted.

These were copies because `STEPS` and `GLOBAL_ACTIONS` used to live in `gui.py`,
which imports tkinter; `version.py` and `convert.py` are used headless and could
not pay for that. The tables now live in `core/gui/config.py`, which holds no
tkinter import at module scope, so the copies had no remaining justification.

`tests/test_version_upgrade.py` still asserts the three agree. The assertions are
now tautological, and kept deliberately: they are what fails if someone
re-introduces a literal.

## <a id="steps-that-belong-to-no-plugin"></a>Steps that belong to no single plugin

`GLOBAL_STEPS` is recorded under one plugin-independent key (`"*"`), because each
of its members produces ONE artifact for the whole load order rather than
per-plugin output.

Recording such a step per-plugin makes it re-tick forever. Patching while
converting Oblivion left Nehrim with no record of it, so the planner saw a step
that had never run for Nehrim and selected it again — for every plugin the user
had not happened to run it alongside, despite the one shared artifact already
existing on disk.

Why each member qualifies:

| Step | Why it belongs to no plugin |
|---|---|
| `modify_body_meshes` ("Body Slot Patch") | Takes no `-f`. Patches the vanilla Skyrim body records for the user's whole load order and writes ONE shared `Body Slots Patch` mod folder (the plugin plus the split skin meshes) in `output/`, not into any per-plugin folder. `main()` must not bail with "No files to process" when only this step is asked for (an end user's config has no `files` list, so it never ran and the GUI re-ticked it), and it is recorded once under the global key, since stamping it per plugin left every other plugin looking like it had never run. |
| `create_lod` | LOD tiles are files on a fixed grid shared by every plugin that edits a worldspace, so baking them per plugin generates the contested tiles once per sibling and then discards all but one. It reconciles SEVERAL plugins against each other. This is why LOD is no longer a numbered per-plugin step at all. |
| `pack_lod` | Inherits it: zips that one shared folder into one shared archive, so it is no more per-plugin than the bake it packages. |
| `make_master` ("Convert to Master") | The ESM flag has to be applied to a whole dependency CHAIN at once, since an ESM may not master a plain ESP. |
| `convert_ui` ("Convert Oblivion UI") | The purest case: `tools/misc/convert_ui.py` takes no plugin argument at all. It reads the Oblivion and Skyrim installs and writes one `Oblivion UI` mod folder. |

### <a id="group-steps"></a>Steps shared by an added mod's plugins (`GROUP_STEPS`)

Plugins added from one mod read the same meshes, textures and trees and write
into one output folder, so Meshes or SpeedTrees run for one of them converts the
payload for all of them. These steps are recorded once per mod (key
`mod:<group_id>`), as `GLOBAL_STEPS` is once per load order; without it, a
three-plugin resource pack showed Meshes owed for two plugins after it ran.

They also RUN once per mod. The mesh plan already merges every exported member
(`_exported_members`), so a second member's Meshes repeats identical work:
TamRes's three plugins converted its 6,313 NIFs three times and its SpeedTrees
twice in one 19-minute run (one user's log, 2026-12-15). `convert.py` runs a
`GROUP_STEPS` step for the first plugin of each mod only (`first_of_each_mod`),
and the GUI gives every plugin of a mod the shared steps any of them owes
(`runner._shared_steps`), so the mod's plugins land in one `convert.py`
instead of the loader `.esp`, owing no SpeedTrees, getting one of its own. The
mod registry was read from `SCRIPT_DIR/export` before 2026-12-16; in a release
that is `app/export`, which holds no registry, so a released build never found
a group and stamped these steps per plugin.

The record-driven steps (export, import_, scripts, creatures) read that
plugin's own dump and stay per plugin. Sounds stays per plugin too: its effects
are shared, but voice is per plugin end to end (`sound/voice/<plugin>/`, that
plugin's FormID shift, its own voicemap), so a group-wide stamp would claim a
sibling's voice lines were converted when they were never touched. Extract was
a member until the step was removed (2026-12-13).

`make_master` and `convert_ui` were each absent from this set while listed in
`GLOBAL_ACTIONS`, and two tests in `tests/test_version_upgrade.py` assert the two
tables agree precisely because that divergence is invisible at runtime — the step
still works, it just never stops being offered.

## <a id="stamped-as-each-step-finishes"></a>A step is recorded the moment it finishes

**Code:** `_run_steps`, `_run_phase`, `_record_version` in `convert.py`

Each step's version is written as soon as that step succeeds for a plugin, and a step that raises is
printed and counted as failed while the run goes on to its report. Recording used to wait until every
step had run, so an exception in one step (the book-art template lookup at the end of Meshes) ended the
process before anything was recorded: Export and Extract finished yet stayed owed, and each retry re-ran
them for about 16 minutes before crashing at the same place.

## <a id="one-request"></a>Every release in one request

`RELEASES_API` returns every release with its body, which is the annotated tag's message (the release job passes it
through verbatim), so it already carries the "Steps to re-run in the GUI" checklist. Nothing else is published,
committed or kept in sync. The anonymous API allows 60 requests an hour. Listing the tags and then fetching each tag's
message costs one request per tag: measured with 60 tags, one refresh used the whole quota and every later call got a
429. GraphQL can also do it in one query but needs a token, which no end user has.

## <a id="saved-table"></a>The release table is saved between starts

`steps_table()` reads each release's checklist from GitHub, which took about
0.9 s and held up the Choose screen at every start. Every read now saves the
table to `.release_steps.json` beside the state file. While that saved copy
already lists this build's own release, it is used without the network: a
release's checklist never changes once it is cut, and an upgrade plan only asks
about releases up to this build's. A build newer than the saved copy (or a
development build with no release of its own) still fetches, and saves again.
The file records the parser that wrote it (`TABLE_PARSER`); a copy from another
parser is fetched again, because its lists may hold the holes described next.

## <a id="window-labels-and-checklist-names"></a>The window's step labels are not the checklist names

`STEPS` has two names per step: the label the window shows ("5. Build the Skyrim
plugin") and the name release checklists use ("5. Import"). A checklist is a
hidden block (`<!-- -->`) in a published release's notes that only `version.py`
reads. It never changes once published, and an older TESRACT reads newer
releases' checklists with the names of its own day. So the checklist name stays
"5. Import" however the window words the step; a window rename touches one
column and nothing else.

## <a id="checklists-match-by-name"></a>Checklist entries match by step name, not number

A release's checklist is written once, with the step numbers of its day, and
never changes. Commit 8436f32b (2026-12-13) removed "2. Extract" and renumbered
the rest ("3. Meshes" became "2. Meshes", "6. Import" became "5. Import",
"8. Scripts" became "7. Scripts"). The parser matched whole labels, so every
older entry whose number had moved was dropped without a word: measured on
2026-12-16, 32 of the 40 newest release checklists lost steps, among them every
"8. Scripts" before 0.697, and the saved `.release_steps.json` held
`"0.696": ["1. Export", "Package SKSE Mod"]` for a release that owed Meshes and
Import too. An upgrade across those releases left a root master's static
scripts (`TES4Polyfill.psc` and the rest) at the old version while the GUI
showed it up to date; each dependent plugin's Scripts step then failed with
"Oblivion.esm's converted scripts are missing or older than this converter", and
nothing in the GUI offered the fix the error names.

`steps_from_tag_message` now strips the number and matches the name; the two
renamed steps map through `_FORMER_NAMES` ("Patch Skyrim" was
`modify_body_meshes`, "Convert UI" was `convert_ui`). Names that no longer
exist ("Extract", "Pack BSAs", "Pack Mod Zip") are dropped: those steps were
folded into others.

## <a id="development-builds"></a>Development builds count as the release that holds their commit

`steps_between(from, to)` unions every release checklist in (from, to]: an
upgrade that skips four releases owes all four. Only the releases inside the
range are read (one request each ran the anonymous 60-an-hour limit out). A
release missing from the table makes the answer unknown, which re-runs
everything rather than calling stale output current.

That is right for a released build, whose stamp is a bare tag. A development
build stamps `<tag>+g<sha>`, where the tag is merely the newest one the
checkout had fetched, so judging it by tag was wrong in both directions.
Measured 2026-11-26: 111 steps were stamped `0.689+g0c6c217` because the
checkout had never fetched 0.690 and 0.691; `0c6c217` is the new-GUI commit,
part of 0.692, yet the plan charged them every step of 0.690, 0.691 and 0.692.

So a development stamp counts as run at the **first release that contains its
commit** (`commit_steps`), and owes only the releases after that one; a stamp
no release contains yet (this development cycle) owes nothing. A development
run happens in a working tree whose uncommitted edits become the next
release's commits, so that release is what it ran. The lookup is one
`git tag --contains <sha>` (`release_notes.first_release_containing`), saved in
`.commit_steps.json` once a release holds the commit. It needs the checkout's
history: from source the checkout itself, in a development TESRACT.exe the
checkout its `data_root.txt` names (`release_notes.GIT_ROOT`). A sha git cannot
read (a stamp from another machine) falls back to the stamp's tag.

Tried first and reverted (2026-11-26): diffing the files between the stamp's
commit and this build with the notes' rules. A commit cannot see uncommitted
work, so Morrowind steps run at 22:01-22:04 on `dd3c88c`, with the rented-bed
work still uncommitted and later committed as 0.692's `63c938e5`, were charged
for their own changes; every Morrowind plugin read out of date though all were
current. It also cost 27 s on the first start.

## <a id="what-a-release-owes"></a>What a release owes: `tools/release/release_notes.py`

The release job writes each release's "Steps to re-run in the GUI" checklist,
and that checklist is the ONLY input the app's upgrade planner reads.
An over-wide checklist is not cosmetic noise: it tells every user to redo a
multi-hour reconversion. Measured over the 30 releases 0.642–0.671 with the
hunk-header attribution this replaced: 7 asked for all 17 steps, every one
because `convert.py` changed, and in every case the changed code was imports,
the module docstring, or run/dispatch helpers (`_run_pipeline`,
`_phase_runners`, `_run_steps`, `_mod_commands`, …) that no phase calls. 0.672
changed only `tes_runtime/` and a config helper and still asked for all 17; it
owed only Package SKSE Mod.

### <a id="hidden-checklist"></a>The checklist is for the app, not for people

The app ticks the owed steps itself, so since 2026-12-26 nobody is asked to read
them: `build_notes` puts the checklist (and any unmapped paths) in an HTML
comment, which GitHub does not show and `discord_release_notify.strip_comments`
removes. It must stay in the release body, where every installed build reads it.

### <a id="written-notes"></a>Hand-written notes

Commit `docs/releases/after_<previous tag>.md` and the next release opens with
it, with the commit list folded into a `<details>` dropdown under it. The name is
the previous release's, since the new number is known only at the push, so the
file can never be used for a later release. Without the file, the notes are the
commit list as before. Every release gives its lines added and removed first.
Discord has no dropdowns: its post leaves the commits out and shows the written
notes as markdown, cut at a line near 3,800 characters.

The notes are also the tag's message, and `git tag -F` drops every line that
starts with `#`. Both places that tag pass `--cleanup=whitespace`; without it a
release retried after tagging, which reads its notes back from the tag, would
lose every heading.

### <a id="update-size"></a>How long updating takes, in one line

In the checklist's place the notes say what an update costs as a percentage of
a full conversion. `SHARES` holds each step's part, the mean of four full cold
runs on one PC (29 workers) with Create LOD, 2026-12-26:

| Step | Oblivion (4,200 s) | Nehrim (2,392 s) | New Vegas (3,406 s) | Morrowind_ob (1,546 s) | Share |
|---|---|---|---|---|---|
| Export | 0.4% | under 1% | under 1% | under 1% | 1 |
| Meshes | 16% | 46% | 25% | 31% | 29 |
| SpeedTrees | 0.3% | under 1% | none | none | 1 |
| Creatures | 4% | 10% | 9% | 10% | 8 |
| Import | 27% | 17% | 19% | 38% | 25 |
| Sounds | 29% | 3% | 35% | none | 17 |
| Scripts | 1% | 1% | 2% | none | 1 |
| Create LOD | 22% | 22% | 8% | 19% | 18 |

The one-off packaging actions take seconds and count as nothing.

### <a id="scoped-steps"></a>A step only some plugins owe

A file that reaches one plugin ticks its step for that plugin only:
`[x] 5. Import (for Nehrim.esm)`. `release_notes.SCOPES` names those files: each
`navmesh_pins/<plugin>.json` (read only while that plugin's navmesh is built)
and Redguard's modules, which other games' code enters in 12 places that do
nothing for them. Before, a single pin moved in Nehrim made everyone import
every game again, and 37 of the 40 files that forced Export in 0.698 were
Redguard's. `version.steps_between` counts such an entry only for the plugins it
names. Redguard's exporter writes its meshes, sounds and scripts itself, so its
files tick every converting step, for Redguard alone (`REDGUARD_STEPS`).

Morrowind's and Fallout's modules are NOT scoped: shared code uses 177 and 266
of their functions, so one of them can change an Oblivion conversion.

Tried and rejected (2026-12-26): deciding the steps by a call graph over every
module. Small shared helpers reach every step, so it asked for more, not less.

Three layers decide a path's cost, cheapest first.

### <a id="python-files"></a>1. A Python file that runs no differently costs nothing

`modified_units()` parses the file at both revisions and compares each top-level
unit (def, class, single-name assignment) by its AST with docstrings stripped.
So comments, docstrings, formatting and imports never count. A **brand-new**
unit does not count either: nothing calls it until a caller changes, and that
caller is a change of its own. Exceptions, which do count:

- a new **decorated** def (a decorator can register it with no caller);
- any change to loose top-level code that binds no name (`MODULE_UNIT`);
- a file that is new, deleted or unparseable at either end — nothing proves it
  unused, so its rule applies.

Name-based dispatch was checked before relying on "new = unused": the only
`getattr(module, name)` lookup in the stage packages
(`tes5_import/overrides/builder.py`) takes its name from a table, which is
itself a modified unit when an entry is added.

With the change filtered to real units, 0.652, 0.663 and 0.664's
`output_layout.py` edits (new helpers only) and this release's cost nothing.

### <a id="convert-py"></a>2. `convert_pipeline.py` costs the phases that reach the change

`convert_py_steps()` builds `convert_pipeline.py`'s call graph (`PIPELINE_FILE`; the thin `convert.py`
entry costs nothing) (which top-level names each
unit loads) and charges each `phase_*` in `PHASE_STEPS` whose reachable set
contains a modified unit. A modified unit no phase reaches — `main`,
`_run_pipeline`, the dispatch helpers — is orchestration: it decides which
phases run and where output goes, never what a phase writes, so it costs
nothing. This replaced a hand-kept list of orchestration functions, which had
fallen six helpers behind. Only a change to loose top-level code falls back to
every step.

It used to read git's `-U0` hunk headers instead. Those name the nearest
preceding function *line*, so an import hunk read as "not in a function" →
every step, and any helper not on the list did the same.

### <a id="the-rules"></a>3. `RULES`: path → steps

First match wins, so every narrow rule sits above the blanket rule that would
swallow it. The non-obvious entries:

- **Every LOD module feeds ONE step.** The whole load order's LOD, plus the
  sibling merge, comes from the single "Create LOD" action.
- `worldmap_clouds.py` is generated from both sides — per worldspace by Import
  (`record_types/world.py`) and as a merged union by the sibling pass.
- `skin_replacement.py` is imported by `nif_converter`, so it is a mesh change
  as well as a Body Slot Patch one. `skyrim_assets.py` feeds meshes, creature
  skeletons (`extract_skeleton_bones`) and the body patch.
- Audio, video, SpeedTree, havok, LOD, archive and face modules each name the
  steps that import them. Until 2026-12-26 most fell through to the mesh
  catch-all, which was wrong twice: everyone rebuilt meshes for a lip-sync or
  mod-zip fix, and nobody was told to rebuild the sounds, creatures or LOD that
  had changed.
- Adding or opening a mod (`mod_ingest`, `archive`, `source_registry`) costs
  nothing: it decides what a run reads, not what it writes.
- `asset_convert/ui/`: the menu art, fonts and glyphs are packed by Package SKSE
  Mod; only `ui_menus`, `ui_cursor` and `swf` make Convert Oblivion UI's files.
- `native/`: each extension names its own step (navgrow is Import's navmesh, bink
  is Sounds' movies); nifcore and meshkit feed meshes, creatures and LOD.
- `asset_convert` patterns allow any folder depth; a one-level pattern dropped
  nested modules through to the mesh catch-all.
- `native/*.md|txt` sits above `^native/`: 0.57 charged a mesh, creature and
  LOD rebuild for `native/dist/README.md`.
- Five `tools/` scripts ARE global actions (`create_lod`, `pack_lod`,
  `package_start_mod`, `package_runtime_dll`, `tools/misc/convert_ui.py`)
  and sit above the blanket `^tools/` rule.
- `core/worker_budget|subprocess_flags|process_job` and `output_layout.py` cost
  nothing. They once implied every step ("pool plumbing and the output layout
  feed every stage"), and 0.692 asked users to re-run all sixteen steps for a
  worker-budget and data-folder change. Output is byte-identical at any worker
  count, so pool plumbing never changes what a run writes; the layout decides
  where output goes, not what it holds, like `convert.py`'s orchestration.
- `core/run_log|plugin_masters` only report. The bare `^core/` tail reads a new
  module as a GUI change (no re-run) rather than leaving it unmapped.
- `tes_runtime/` and `TESGameSelect/` are committed prebuilt plugins no phase
  reads; they re-run only their own packaging action.
- `preflight.py`, `convert_cli.py`, `source_paths.py`, `requirements.txt`: they
  gate, parse or locate inputs; a fix there makes a failing run work but never
  changes what a working run wrote. `game_bridge/` is a live-debug tool,
  `navmesh_cache/` a README.
- Packaging: packing BSAs is not a step (every producing run ends in one), so a
  packer change (`bsa_pack`, `bsa_write`, `phase_pack`) owes Import, the step every
  plugin with archives has (`REPACK_STEPS`). Old releases' checklists still list
  "9. Pack BSAs"; an unknown label is ignored. Pack LOD comes only with Create LOD.

`tests/test_release_notes.py` fails when any tracked path matches no rule, so
a new top-level file is caught at PR time. When every step fires, the hidden
checklist names the paths that caused it.

## <a id="what-selects-convert-ui"></a>What selects "Convert Oblivion UI" in the release notes

`release_notes.RULES` maps a changed path to the steps it makes stale. Three
patterns feed this action, each listed BEFORE a blanket rule that would otherwise
swallow it (first match wins):

| Pattern | Beats |
|---|---|
| `tools/misc/convert_ui.py` | `^tools/` → `[]`, which would report that changing the tool re-runs nothing |
| `asset_convert/ui/(ui_menus\|ui_cursor\|swf).py` | `^asset_convert/` → `3. Meshes` |

`asset_convert/ui/book_inam.py` is deliberately excluded from the second pattern:
it is the per-plugin book-icon step, takes an `output_dir`/plugin pair, and never
imports `swf`. It falls through to Meshes, which is correct for it.
