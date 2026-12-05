# Stage stamps: a mod's shared asset work runs once

**Code:** `asset_convert/sources/stage_stamp.py`; its callers `convert_meshes` and `convert_speedtrees` in
`asset_convert/asset_pipeline.py`.

An imported mod's plugins share one source asset tree (`export/<Mod>/`) and one output folder
(`output/<Mod>/`), and the mesh plan already merges every member's records
([one plan per mod](asset_convert_nif.md#one-plan-per-mod)). Converting each plugin still re-ran the
whole NIF batch, the texture copy and repair, and the SpeedTree conversion, which wrote the same tree
again every time. The same happened across runs: converting a mod's ESM today and its ESP tomorrow redid
everything.

Now each of those stages writes a stamp when it finishes cleanly, and skips its shared work whenever the
stamp still matches, however much later and from whichever member the next run comes.

## <a id="what-a-stamp-covers"></a>What a stamp covers

The stamps live in the output folder as `.stage_stamps.json`. They are converter-only, so they are never
packed (a folder's root is never packed) and never installed (`install_mods.SIDECAR_NAMES`). Deleting the
output folder deletes them, and deleting the file forces a full rebuild. Each stage's stamp (`meshes:<ns>`,
`speedtrees:<ns>`) holds:

| Part | Compared by | What it is |
|---|---|---|
| `version` | equality | `current_version()`, which is all a frozen release build can show of its code |
| `options` | equality | the run's switches (below) |
| `trees` | name, size and time of every file | the `meshes`/`textures` (or `trees`/`textures`) folders of every asset folder the mod's records reach: its own, then its masters' |
| `files` | content (SHA-1) | every `.txt` record dump in the mod's record folders and its masters' (`base_plugins.record_chain_for_assets`), less the two texture manifests the mesh stage writes there itself |
| `code` | content (SHA-1) | every `.py`/`.pyd`/`.exe`/`.dll` in each repo folder the finished run loaded a module from, plus `native/dist` |

Record dumps are compared by content because the export stage rewrites them on every run. A size and time
match reuses the stored hash, so only a re-exported dump is read again (Oblivion.esm's 66 dumps total
about 2 GB; that read happens once per re-export). Source asset trees are compared by size and time only,
because extraction and ingest preserve the archive times and skip unchanged trees.

The code list is taken after the stage runs, from `sys.modules`, so it names exactly the folders the
stage used. A whole folder is listed, not just the loaded file, so a sibling module that a code change
starts importing is covered too. A frozen build's sources do not change without a new version.

Mesh options: `textures_only`, `parallax`, the two-sided collision setting, and digests of the active
Morroblivion texture map and the hybrid borrowed list. Those last two are per plugin (each member arms its
own lists), so two members that would convert the tree differently never share a stamp. SpeedTree options:
whether the engine path can run (`engine_available()`), because it falls back to the Python generator
quietly, per tree, when Oblivion.exe is not configured.

A stamp is written only when the stage finishes with no errors (no failed NIF, no failed tree). A stale
stamp is dropped before the stage starts, so a run that stops partway never reads as finished. A
`--mesh-subdirs` run neither reads nor writes the stamp.

## <a id="what-still-runs-per-plugin"></a>What still runs for every plugin

These read the converting plugin's own records, so they run on every conversion of that plugin:

- assembled Morrowind armor, and its texture-manifest merge (`partial=True` once the batch is skipped);
- borrowed hybrid assets (with their own per-file stamps, `hybrid_build`);
- hair, grass profiles, magic-effect phase meshes, book inventory art;
- land-texture flat normals, non-ASCII cleanup, and the namespace root's `default_n.dds`.

None of them needs the batch's loose output: they read the export tree, or the output through
`output_files`, which also finds files a pack has moved into the archives. The batch's mesh-scan fragments
stay in the export tree until the batch next runs, so a skipped batch leaves import its bounds and
collision entries.

Sound, extract and pack already skip unchanged work by themselves (present-output checks, ingest's cheap
skip, the packer's manifest), so they carry no stamp.

## <a id="speedtrees-one-set-per-mod"></a>SpeedTrees: one set per mod

The SpeedTree stage used to pick its trees from the converting plugin's TREE records alone, so whichever
member ran last decided which tree NIFs the shared folder held. That is the bug the mesh plan fixed for
meshes. It now merges every exported member's TREE table (`merge_tree_manifests`, entries in first-seen
order) and searches every member's masters' `trees/` folders, header order, for the `.spt` files a record
names but the mod does not ship. A plugin outside any mod gets exactly the table and master folders it
had before.
