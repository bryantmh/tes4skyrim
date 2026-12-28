# CreatureRuntime animation cache fragments

Skyrim registers every animation project in two global text databases,
`meshes\animationdatasinglefile.txt` and `meshes\animationsetdatasinglefile.txt`,
each parsed exactly once per process. A mod that adds projects cannot ship
those files without racing every other mod for the same path. Instead it ships
a **fragment**, and the `CreatureRuntime.dll` SKSE plugin composes
`vanilla base + every fragment` in memory at the moment the engine parses each
file. Any mod can emit a fragment; nothing here is specific to this converter.

## Location

```
Data\SKSE\Plugins\CreatureRuntime\animation\<anything>.json
```

Every `*.json` in that folder is read, sorted by filename (ordinal, case-
insensitive), so composition is deterministic. One fragment per contributing
mod is the convention; the converter names it after the plugin
(`Oblivion.esm.json` → `Oblivion.json`).

## <a id="singlefile-copies"></a>Full singlefile copies

```
Data\SKSE\Plugins\CreatureRuntime\animation\<ModName>\animationdatasinglefile.txt
Data\SKSE\Plugins\CreatureRuntime\animation\<ModName>\animationsetdatasinglefile.txt
```

A mod that ships its own complete copies of the two singlefiles at
`meshes\` only wins if nothing else overrides that path, and the losing copies
are hidden (MO2) or overwritten (Vortex), so the DLL can never find them. A
user who moves a mod's copies into a subfolder of their own gets them read as
one more fragment, after every `*.json`, subfolders sorted like the files.
Either file may be present alone.

Every project in the copy becomes an `animdata` / `animsetdata` entry, and
composition rule 3 then drops each one the base (or an earlier fragment)
already registers. So a copy contributes its **new** projects only; its
edits to a project the base already has (extra draugr attacks, added
character set files) are ignored, never merged. A copy whose name list and
blocks do not line up is skipped whole and logged
(`copy <folder>: malformed singlefile, skipped`).

Reference: `animation_data.singlefile_fragment` (read by `read_fragments`);
DLL: `LoadSinglefileCopy` in `tes_runtime/creature/compose.cpp`.

## <a id="never-packed"></a>Fragments ship LOOSE, never in a BSA

The DLL discovers fragments by listing the folder above with `FindFirstFileA`,
which sees loose files only. A fragment packed into a BSA is therefore
invisible, and the mod registers nothing: its creatures keep their meshes,
skeletons and behavior graphs but have no clips, so they stand still. The
symptom in `CreatureRuntime.log` is `compose: 0 fragment(s)`.

Listing the directory is the only workable discovery method, because the whole
point of a fragment is that any number of unknown mods can each ship one — so
there is no fixed path to open and no name to derive. The engine's resource
layer resolves a path but cannot enumerate a directory, which rules out asking
it instead.

So `SKSE/` is excluded from BSA packing (`bsa_pack.LOOSE_ONLY_DIRS`) and stays
loose in the packaged mod, next to `CreatureRuntime.dll` — which SKSE already
requires to be loose for the same reason. Everything else a plugin converts is
packed as usual.

## Schema (version 1)

```json
{
  "version": 1,
  "source": "Oblivion.esm",
  "animdata": [
    { "project": "tes4oblivion_ratproject.txt",
      "clip_block":   ["1", "3", "Behaviors\\...", "..."],
      "motion_block": ["0", "1.4", "1", "1.4 0 0 0", "1", "1.4 0 0 0 1", ""] }
  ],
  "animsetdata": [
    { "entry": "tes4oblivion_ratprojectData\\tes4oblivion_ratproject.txt",
      "block": ["1", "FullCharacter.txt", "V3", "0", "0", "0", "3", "..."] }
  ],
  "animdata_append": [
    { "project": "DefaultMale.txt",
      "clips":   ["<clip block lines>"],
      "motions": ["<motion block lines>"] }
  ],
  "animsetdata_append": [
    { "entry": "DefaultMaleData\\DefaultMale.txt",
      "set_file": "TES4Guns.txt",
      "block": ["V3", "4", "MagicWeap_ForceEquip", "...", "3", "iLeftHandType", "13", "13", "..."] }
  ]
}
```

Every block is a list of **already-formatted lines** in the singlefile's own
grammar (see the module docstring of `asset_convert/havok/animation_data.py`
for the line-exact grammar). The composer does no float formatting, no CRC and
no root-motion simplification; it only splices lines and rewrites counts.

| Key | Meaning |
|---|---|
| `version` | schema version; the DLL rejects fragments it does not understand |
| `source` | free text naming the contributor, for logs |
| `animdata[].project` | the project file name registered in the name list (`<x>project.txt`) |
| `animdata[].clip_block` | the project's animationdata block, WITHOUT its leading line count |
| `animdata[].motion_block` | the boundanims block, without its count; `null` when the project has no clip data (`HasMotionData == 0`), in which case no count+block pair is emitted |
| `animsetdata[].entry` | the `<Project>Data\<Project>.txt` name registered in the setdata name list |
| `animsetdata[].block` | the project's whole setdata section: set-file count, set-file names, then one V3 block per set file |
| `animdata_append[]` | clip blocks (and motion blocks) spliced INTO an existing project's block; the wrapper counts are rewritten. The FO3/FNV gun clips ride on `DefaultMale.txt` / `DefaultFemale.txt` this way, their animation indices being the positions the build appended to each character file's `animationNames` ([asset_convert_falloutnv.md#gun-graph](../commentary/asset_convert_falloutnv.md#gun-graph)) |
| `animsetdata_append[]` | one set file (name + V3 block) added to an existing project's section; its set-file count is rewritten |

## Composition rules

1. The base is whatever the engine would have opened for the vanilla path:
   the file in `Skyrim - Animations.bsa`, or a loose override such as the
   output of Nemesis or Pandora. Those tools' output is therefore an input,
   not a competitor.
2. `animdata` and `animsetdata` entries are appended: the name onto the end
   of the name list, the block onto the end of the body. Every block is
   preceded by its line count exactly as the wrapper grammar requires. Order
   never matters to the engine — both parsers register each project in a
   hash map keyed by its name (see [registry keys](#registry-keys)).
3. A name the base (or an earlier fragment) already registers is **skipped**.
   One extra name with no matching block desyncs every later project, so the
   first registration always wins and nothing is ever merged into it.
4. `*_append` entries splice into the named existing project. Missing targets
   are ignored. Each splice re-reads the project offsets, so several plugins
   may append to one project. A set file a fragment appends to a project that
   an earlier fragment already appended there (Fallout 3 and New Vegas both add
   `TES4Guns.txt` to DefaultMale / DefaultFemale / FirstPerson) is skipped, with
   that fragment's `animdata_append` to the same project: the first stays, as in
   rule 3. Splicing both at stale offsets made the engine's AnimData parser read
   a missing line (`atof(NULL)`, a fast-fail at load) with both games installed.
5. The composed text is CRLF, latin-1 — what the vanilla files use.
6. With no fragments present the DLL hands the engine the original stream
   untouched.

`asset_convert.havok.animation_data.compose_animationdata` /
`compose_animationsetdata` are the reference implementation of these rules;
`tools/validate/animcache_validate.py --plugin X` runs them offline and
validates the result. Why the runtime design exists and the engine facts it
rests on: [asset_convert_creature.md#runtime-animation-cache-composition](../commentary/asset_convert_creature.md#runtime-animation-cache-composition).

## <a id="registry-keys"></a>Registry keys — by name, not by index

Vanilla's animationsetdata name list is exactly the first 49 of the 429
animationdata names in the same order, which looks like index pairing. It is
not: the AnimData parser (`0x4f7280` on 1.6.659) reads the name list into a
BSTArray, parses each block in order, and inserts every project into a
name-keyed hash map at `AnimationClipDataSingleton+0x18`; the AnimSetData
parser (`0x4fb3c0`) does the same into its own map. Nothing pairs the two
arrays by position, and the caller (`0x501f40`) only invokes the parsers.
A splice-at-the-boundary composer was built on the index theory and
removed once this was read; appending is correct.

## <a id="the-runtime-composer"></a>The runtime composer

`tes_runtime/creature/build.bat` builds `tes_runtime/dist/CreatureRuntime.dll` (standalone MSVC,
no SKSE source tree). One copy serves every converted mod, so it ships as its
own SKSE mod (`tools/release/package_runtime_dll.py`) rather than per plugin;
it is never packed into a BSA because SKSE loads DLLs from loose files only —
the same constraint that keeps fragments loose ([never packed](#never-packed)). It resolves every engine
address through the Address Library (`versionlib-*.bin`) and refuses to hook
when a stable ID is missing, so a game update degrades to "no TES4 projects
registered" rather than a crash. Its log is
`Documents\My Games\Skyrim Special Edition\SKSE\CreatureRuntime.log`.

It reads `Data\SKSE\Plugins\CreatureRuntime\animation\*.json`, the
[singlefile copies](#singlefile-copies) in that folder's subfolders, and the
pre-split folder ([below](#legacy-sidecar-paths)).

## <a id="behavior-patches"></a>Behavior patches

The humanoid project is one set of graphs every race shares, so a plugin that
adds a weapon type or a pose has to change `0_master.hkx`, `1hm_behavior.hkx`
and the character files themselves. Shipping patched copies at the vanilla
paths makes two plugins (or any behavior mod) overwrite each other. Instead a
plugin ships what it changes, and CreatureRuntime applies every plugin's
changes, in folder order, to whatever copy of the file the game opens: the one
in `Skyrim - Animations.bsa`, a Nemesis/Pandora output, or another mod's.

```
Data\SKSE\Plugins\CreatureRuntime\behavior\<plugin>\<target>.json
Data\SKSE\Plugins\CreatureRuntime\behavior\<plugin>\<target>.objects.hkx
```

`<target>` is the file's path under `meshes\` (`actors\character\behaviors\1hm_behavior.hkx`).
Loose only, like the fragments. The converter writes them
(`asset_convert/havok/behavior_patch.py`, recorded by `humanoid_graph.HumanoidGraph`)
and deletes the patched vanilla copies older builds shipped.

```json
{
  "version": 1,
  "target": "actors\\character\\behaviors\\1hm_behavior.hkx",
  "objects": "1hm_behavior.hkx.objects.hkx",
  "events": ["...every event name of the patched file, in id order"],
  "variables": [["iGunShots", 3, 0], ["fGunLoopSpeed", 4, 1065353216]],
  "properties": ["...character property names, in index order"],
  "stubs": {"#0153": {"class": "hkbBlenderGenerator", "name": "X", "path": ["children", 0, "boneWeights"]}},
  "ops": [{"op": "state", "machine": {"class": "hkbStateMachine", "name": "1HM_Behavior"},
           "name": "TES4Gun_AttackState", "id": null, "generator": "#10549"}]
}
```

| Key | Meaning |
|---|---|
| `objects` | a packfile of the new objects plus one stub per vanilla object they point at; its root container lists each by its XML id (`#NNNN`) |
| `events` / `variables` / `properties` | the patched file's tables. Each name is looked up in the loaded file (missing events and variables are appended; `[name, type, initial word]`), and every event, variable and property index in the new objects is renumbered to match |
| `stubs` | XML id -> anchor: the pointers to a stub are bound to the object the anchor reaches |
| anchor | `{class, name}` of an object whose name is unique in its class, plus an optional member `path` (a member name, then an index for an array) |
| ref | `"#NNNN"` (a new object), an anchor, or `null` |

| `op` | Does |
|---|---|
| `state` | adds state `name` (generator a ref) to `machine`; `id` null takes the next free id. Skipped when the machine already has a state so named |
| `transition` | adds `event -> to` (a state name) to `state: {machine, state}` or the `wildcard` machine, copying the layout of the first transition there, with `condition` (an expression or null), `priority`, `flags`; `effect` (a ref) names its transition effect, else the copied one's; `first` puts it ahead of the rest. Skipped when an identical one exists |
| `gate` | gives every unconditioned transition on `event` the `condition` |
| `widen` | `(iRightHandType == old)` becomes `((... == old) \|\| (... == new))` in every expression, `!=` likewise; on transitions of `skip` events only the `!=` tests |
| `slots` | gives every selector or machine keyed on a hand type an entry for `type` (`replace` maps a node name to its generator; the rest copy type `last`) |
| `generator` | appends a generator to a manual selector |
| `animations` | registers animation file names in a character file (case-insensitive, appended) |

A patch applies whole or not at all; a failure is logged (`behavior: ... NOT applied`).
The animdata appends of a plugin whose clips a character patch registers name
their animation instead of its index: a line `${anim:<name>}` in `clips` or
`motions`, and `"character": "<target>"` on the entry, resolve to the name's
position in the patched character file. An entry whose names do not all
resolve (its plugin's character patch is absent) is left out, and so are the
same fragment's `animsetdata_append` entries for that project: a set naming
unregistered clips stalls the engine's hand-type change for every weapon of
that hand type ([hand-type write](../commentary/tes_runtime_guns.md#hand-type-write)).

### <a id="claims"></a>Claims: one plugin's set when two ship the same

Two games' conversions can add the same thing: Fallout 3 and New Vegas both patch the humanoid graphs with the
same gun states, generator names and hand type, and append the same set file (`TES4Guns.txt`). Applied
together, the states never started. A patch, an `animdata_append` entry or an `animsetdata_append` entry may
carry

```json
"claim": {"set": "TES4Guns.txt", "precedence": 2}
```

Before anything is applied, CreatureRuntime keeps, per `set`, only the claims of the highest `precedence`
(ties all stay) and drops the rest, logging `claim: <set> from <plugin> dropped; <winner> ships it`. Entries
without a claim are untouched. The converter's precedence table is `GUN_SET_PRECEDENCE`
(`gun_vocabulary_falloutnv.py`): New Vegas over Fallout 3, a DLC over its masters ([why](../commentary/asset_convert_falloutnv.md#gun-set-of-a-dlc)), so with both installed every gun, Fallout 3's
included, plays New Vegas's clips through New Vegas's graph. Morrowind's thrown weapons claim their own set
(`TES3Throw.txt`).

## <a id="legacy-sidecar-paths"></a>Old sidecar paths (deprecated, to be removed)

Users install new runtime DLLs over converted output of any age, so every
sidecar a runtime change moved is still read from where an older converter
wrote it. The current location always wins; each fallback that is used logs a
`DEPRECATED` line naming the file and what to rebuild. Remove these once no
supported release writes the old layout.

| Runtime | Current | Also read (deprecated) | Code |
|---|---|---|---|
| CreatureRuntime | `CreatureRuntime\animation\<plugin>.json` | `TESRuntime\animation\<plugin>.json`, when no current fragment has the same `source` | `creature/plugin.cpp` `AddLegacyFragments` |
| LegacyRuntime | `LegacyRuntime\<plugin>.<kind>.json` (crime, apparatus, guns, armor, terminals) | the same name under `FalloutRuntime\`, `MorrowindRuntime\`, then `TESRuntime\`, when no earlier folder has it (so FalloutRuntime's guns win over the pre-split `TESRuntime\<plugin>.guns.json`) | `common/engine.cpp` `ForEachSidecar` |
| LegacyRuntime | `LegacyRuntime\<plugin>\` (Morrowind dialogue, scripts, tables) and the root files `chargen.txt`, `skyrim_skills.txt`, `<plugin>.anims.txt` | `MorrowindRuntime\<plugin>\` and the same root files, for a plugin the current folder lacks | `morrowind/plugin/store.cpp` `SidecarPlugins`, `PluginDir`; `common/paths.cpp` `FindSidecar` |
| LegacyRuntime | `LegacyRuntime\LegacyRuntime.ini`, key by key | `MorrowindRuntime\MorrowindRuntime.ini`, `FalloutRuntime\FalloutRuntime.ini`, `TESRuntime\TESRuntime.ini` (keys a player already set), for a key the current file does not set | `common/paths.cpp` `IniInt` |
| LegacyRuntime | `LegacyRuntime\<plugin>.apparatus.json` | `MorrowindRuntime\<plugin>\APPA.txt`, with that folder's `GMST.txt` and `NPC_.txt` for the settings and the player's Intelligence and Luck, when the plugin has no `apparatus.json` | `legacy/alchemy_hooks.cpp` `LoadLegacySidecars` |
| LegacyRuntime | its own script in the journal, `Interface/TESRuntime/journal.swf` | a journal movie the retired Quest Journal Stage Text mod patched, marked `_root.TESRT_Patched` or `_root.MWRT_Patched`: it gets the functions, no second script | `legacy/journal_objectives.cpp` `ServeOldPatch` |

Body parts (`bodyparts.json`) moved too, but limb severing is dormant, so no
fallback is read. The old journal co-save record (`MWJL` under `'MWRT'`) is not
carried over: journal history from before the split is lost.

Rebuilding a plugin removes its old copies: the import's
[sidecar sweep](../commentary/tes5_import_pipeline.md#stale-runtime-sidecars)
deletes the plugin's files under `TESRuntime\`, `FalloutRuntime\` and
`MorrowindRuntime\` (none is written any more), and the creature stage deletes
the old fragment when it writes or drops the current one.

### <a id="old-runtime-dlls"></a>The DLLs LegacyRuntime replaced

`LegacyRuntime.dll` replaced `TESRuntime.dll`, `FalloutRuntime.dll` and
`MorrowindRuntime.dll`. One of them still in `Data\SKSE\Plugins` would hook
what LegacyRuntime hooks, so LegacyRuntime then installs nothing and logs
`OFF: <dll> is still installed` (`legacy/plugin.cpp` `OldRuntimeInstalled`);
the old DLLs keep working until they are deleted. The packaged mod keeps the
name `TESRuntime`, so reinstalling it replaces the folder and takes them out;
the test instances delete them at `build`.

### <a id="old-co-saves"></a>Co-saves made with the old DLLs

SKSE hands a plugin only the co-save records saved under the one id it
registers (`Serialization.cpp` `HandleLoadGame` matches each plugin block's
signature to a loaded plugin's id and skips the rest). LegacyRuntime registers
MorrowindRuntime's `'MWRT'`, so the Morrowind state (`MWST`) of every old save
loads as before. TESRuntime saved the journal's records (`JRNL`) under
`'TES4'`: for a save whose load hands the shared part no record,
`legacy/old_cosave.cpp` reads them from the `.skse` file itself, found as SKSE's
`MakeSavePath` builds it (each `Documents\My Games\Skyrim*` folder's
`sLocalSavePath`, else `Saves\`), during the load callback, so their FormIDs
resolve through the same save's plugin list. FalloutRuntime saved nothing.
