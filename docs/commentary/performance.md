# the whole pipeline - performance and parallelism

**Code:** `asset_convert/nif/nifcore_data.py`, `tes5_import/base/writer.py`, `asset_convert/ui/book_inam.py`, `asset_convert/nif/nifcore.py`

## Contents

- [Low-core machines: where the time actually goes (measured 2026-08-09)](#low-core-machines-where-time)
- [Import: each read happens once per run (measured 2026-09-30)](#import-once-per-run)
- [Memory of a full run (measured 2026-12-14)](#run-memory)
- [Parallelism rules (learned 2026-07-16)](#parallelism-rules)
- [FormID determinism — the save-game contract (rewritten 2026-08-17)](#formid-determinism-save-game-contract)
- [One heavy job at a time](#one-heavy-job-at-a-time)
- [Process containment — orphaned workers (learned 2026-07-29)](#process-containment-orphaned-workers)
- [Navmesh generation (learned 2026-07-25)](#navmesh-generation)
- [Measured throughput](#measured-throughput)

Linked from [CLAUDE.md](../../CLAUDE.md). Measured optimisation results and the
rules that keep the output byte-reproducible.

## Low-core machines: where the time actually goes (measured 2026-08-09)
<a id="low-core-machines-where-time"></a>

The pipeline takes ~30 min on a 32-core box. Profiling for 4-8 core machines
found that **the parallel stages are already mature** — the wins were all in
*serial* work and in *per-process-spawn* overhead, both of which a low-core
machine pays in full.

When this was measured the default worker count was `cpu_total() - 3`, so a 4-core
machine ran **1 worker**; it runs 3 since 2026-12-26 ([many-core and small PCs](#many-core-pcs)).
Anything not parallel therefore dominates there.

### 1. Papyrus compile — one process per script (the biggest low-core win)

`phase_compile` spawned **one `papyrus.exe` per .psc file**: 15,961 processes
for Oblivion.esm, each re-parsing the ~3,000 Skyrim `Data\Source\Scripts`
headers from scratch.

| | measured |
|---|---|
| per-file, serial | 82 ms/script -> **~1,316 s of CPU** |
| per-file @ 4 cores (1 worker) | **~22 minutes** |
| per-file @ 32 cores (29 workers) | ~45 s (why it was invisible here) |
| **batch `-i <dir>`, one process** | 200 scripts in 1.08 s; **2.37 ms/script marginal**, ~40 s for the whole plugin |

`papyrus.exe compile -i` accepts a **directory**. The catch — and the reason
the original code deliberately used per-file — is that **the compiler aborts
the whole batch on the first bad file and writes ZERO .pex** (measured: 1
broken script of 201 -> 0 .pex).

So `phase_compile` is now **batch-first with quarantine-and-retry**: compile the
directory; parse the failing filenames out of the error lines; copy everything
except those into a staging dir; retry. Error-reporting shape (measured):

- **Scanner/parser** errors surface **one file at a time**, each aborting.
- **Checker** (semantic) errors surface for **every** bad file in one pass
  (`failed to compile files, N errors`).
- Every error line is `<path>\Foo.psc:LINE:COL: <Kind> error: <msg>`, so the
  failing file is always recoverable from stdout.

Quarantined scripts are then re-tried individually (a file can be dragged into
a batch failure by a dependency), and if the batch cannot make progress at all
the original per-file path still runs as a fallback. A healthy build spawns
**one** compiler process instead of 15,961.

Measured end-to-end on Oblivion.esm with every `.pex` deleted first:

- **Clean build: 15,961/15,961 succeeded in 10.0 s** (one compiler process).
- **With 2 deliberately-broken scripts injected**: quarantined both over two
  retries, still compiled **15,961 of 15,963**, and reported each failure with
  its exact compiler error. Plain batch mode would have emitted **zero** .pex.

The staging directory is built **once and maintained incrementally** (each
retry only deletes the newly-quarantined file). Re-copying all ~16k scripts per
retry cost 129 s for the two-failure case — far more than the compiles.

### 2. `build_edge_links` — 60-93 s single-threaded (4.25x, byte-identical)

The largest serial block in `--import-only`: 93.2 s cold / 60.3 s warm, versus
**21.7 s** for generating all 8,228 navmeshes across 29 workers.

The cause was **not** algorithmic. Real seams are tiny — mean |A| = 5.7,
median 5, max 33; 262k total inner-loop iterations across every seam — so
`_match_seam`'s O(A x B) greedy pairing is only **1%** of the pass. The cost was
per-element `struct` work:

| | share |
|---|---|
| `NavMeshView.__init__` (per-vertex/per-tri `unpack_from`) | 39% |
| `_border_edges` (Python triangle scan, 24k calls) | 28% |
| `zlib.compress` | 11% |
| `pack()` (per-element `struct.pack`) | 6% |

numpy vectorisation of the decode, the pack, and the border-edge scan gives
**4.25x (35.9 s -> 8.4 s), byte-identical output and an identical link count**
(258,872). Two traps, both of which silently changed the link count:

- **Vertices must stay float64.** The original computed seam midpoints from
  Python floats (doubles). Doing it in float32 shifts midpoints by ~1e-2 units,
  which reorders near-ties in the greedy pairing — **4 extra links**.
- **Keep `verts`/`tris` as numpy arrays; do NOT `.tolist()` them.** `add_link`
  mutates a triangle in place, so a list form has to be re-converted with
  `np.asarray` on every seam scan: 103k calls costing **11.9 s**, more than the
  decode it was meant to save. That version measured only 1.15x. Arrays are
  mutated directly (`self.tris[i]` is a row view) and need no cache at all.
- `np.frombuffer` returns a **read-only** array; the `.astype()` that widens
  i2 -> i4 is what makes it writable (and restores the two unsigned columns
  with `&= 0xFFFF`).

Profile it in isolation without paying for a full import: set
`TESCONV_DUMP_NAVM_CACHE=<path>` on an import run to pickle the precomputed
navmesh cache, then profile `build_edge_links` against it.

### 0b. The ESM was NON-DETERMINISTIC too (fixed 2026-08-21)

Same root cause as the NIF case below, in a different file: an override built
twice from unchanged inputs emitted its subrecords in a different ORDER.
Measured on `Morrowind_ob - Chargen and Transport Mod.esp`, REFR
`CATShipCabinDoorExteriorREF` (70 bytes differing, record size identical):

```
run A:  NAME XLOC XSCL XNDP DATA EDID XTEL XLCN
run B:  NAME XLOC XSCL XNDP DATA XTEL EDID XLCN
```

Cause, in `export_diff.diff_records`:

```python
for key in set(m_scalars) | set(p_scalars):   # <- per-process order
```

`set` over **str**, randomised per process (PEP 456). That dict becomes
`pending` in `override_builder.build_override_record`, whose insert loop puts
every newly-inserted subrecord at the SAME index — so dict order decided which
of EDID/XTEL landed first. Verified directly: under `PYTHONHASHSEED` 1 / 999 /
12345 / 777 the pre-fix `diff_records` returned four different key orders; the
fixed version returns one.

Two changes, both needed:
* `diff_records` iterates `sorted(...)` — the actual cause.
* The insert loop splices the pending subrecords in as a BLOCK
  (`out[pos:pos] = insertable`) instead of one at a time, which had silently
  REVERSED them relative to `pending`.

Guarded by `tests/test_export_diff_determinism.py` (both tests fail against
the pre-fix code). The end-to-end check is two `--import-only` runs under
opposed `PYTHONHASHSEED` values: they must be byte-identical.

🛑 **Any `set` of strings/bytes whose ITERATION ORDER reaches the output is
this bug.** Membership tests are fine; iteration is not.

### 0. NIF output was NON-DETERMINISTIC (fixed — read this first)

Converting the same source NIF twice produced **different bytes**, with no code
change between runs. It is stable *within* one process and varies *between*
processes — the signature of `PYTHONHASHSEED`. Pinning the seed makes three
separate runs agree exactly.

Cause, in PyFFI's `NifFormat.Data.write` (line ~1462):

```python
self._string_list = list(set(self._string_list))   # ensure unique elements
```

`set` over **bytes**, whose hash is randomised per process (PEP 456). Every
`NiStringRef` stores an *index* into that list, so the whole header string table
and its references shuffle. Measured on `dungeons/chargen/dobrick01.nif`: same
size, same 10 blocks, same geometry — **26 of 7,433 bytes differ**, all in the
string table and the indices into it.

The native core's writer (`asset_convert/nif/nifcore_data.py`) builds the
string table in first-use order, so the fix is now built in rather than a patch
over PyFFI's method (the old Patch 10).

Why it matters beyond tidiness: **no mesh build was reproducible**, a BSA
differed from the previous one for no reason, and — the reason this surfaced —
every before/after byte-comparison of a mesh optimisation reported a spurious
mismatch, so it could not tell a real regression from seed noise. Any mesh
perf work done before this fix was measured with a broken instrument.

Check it with `python tools/nif/nif_determinism.py` (converts a sample under
several `PYTHONHASHSEED` values and diffs the hashes; non-zero exit on failure).
Verified: 65 meshes across 5 seed pairs, 0 differences.

### 3. Mesh conversion was ~100% PyFFI object-model overhead

Per-mesh cost scaled with file size (~95 ms per 100 KB) and the profile was
almost entirely PyFFI's generic XML-driven object model (`struct_.__init__`,
`get_basic_attribute`, `_get_filtered_attribute_list`), not conversion code.
Five patches over PyFFI took the mesh stage to 2.40x (logging no-op, numpy
tangents, single-hop interchangeable copy, native float arrays, numpy-backed
geometry arrays). All five are gone: the native NIF core replaced PyFFI's object
model outright. See: docs/commentary/asset_convert_nif_core.md#why

Lessons from that work that still bind any NIF code:

- **Measure CPU time** (`time.process_time`); wall-clock on this box swings
  Â±20% between identical runs.
- **float64, never float32**, for any vertex math the converter writes back:
  PyFFI's `Float` (and the native core's) holds a Python float; only the disk
  format is 32-bit. A float32 store broke 5 of 60 meshes.
- **Filter attributes on the SOURCE when copying across classes**: a new object
  has `has_normals`/`has_vertex_colors` False, so filtering on the target drops
  every normal and color.
- **Never memoise `_get_filtered_attribute_list` per class**: conditions read
  instance fields set during the read itself (changed 7 of 30 sample meshes).
- **A baseline recorded with an optimisation active is worthless**; it invented
  a phantom "4 of 60 regression" once.

### 3a. The winding oracle's vertex transform (vectorised 2026-08-24)

`collision._visual_tri_soup` transforms every render vertex under a node into
Havok units, to serve as the orientation oracle for `_repair_inverted_floors`.
It did that one vertex at a time:

```python
for v in data.vertices:
    w = v * m                      # Vector3 * Matrix44
```

`Vector3.__mul__` against a `Matrix44` recurses into
`self * x.get_matrix_33() + x.get_translation()` — three Python calls and
several `Vector3` allocations **per vertex**. Measured on a 20-mesh sample it
was **3.42 s of 18.27 s (18.7%) in 24,887 calls**, and `print_callers` showed
**all** of them came from this one function: the largest single item left at the time.

Replaced by `collision._transform_verts`, a bulk numpy affine transform.
`_visual_tri_soup` went **3.76 s → 0.208 s (18x)** and `Vector3.__mul__`
disappeared from the profile.

🛑 **It must be BIT-EXACT, and float64 is what makes it so.** The soup feeds a
nearest-face search with a trust radius, so a 1e-7 drift can flip a DIFFERENT
triangle and change the collision we ship. Two traps, both hit and both fixed:

- **float32 is wrong.** PyFFI's `Float` holds a plain **Python float**, so
  `v * m` is evaluated in *double* precision — only the on-disk representation
  is 32-bit. Computing in float32 left just **0.47% of 52,159 sample vertices**
  bit-exact (worst 9.5e-07).
- **`v @ rot` is wrong.** matmul reorders and fuses the accumulation. The
  transform is written as explicit per-component mul/add in PyFFI's own
  evaluation order so every intermediate rounds where the scalar loop rounds.

With both: **52,159 of 52,159 vertices bit-exact across 168 shapes, worst diff
0.** Verified byte-identical on 60 Oblivion + 50 Nehrim + 40 Morrowind_ob NIFs,
and — the invariant that actually matters — `_INVERTED_FLOOR_FLIPS` is
unchanged on all three (53 / **693** / 93), including Nehrim where the repair
does the most work. Toggle with `TESCONV_NO_FAST_VERT_XFORM=1`; guarded by
`tests/test_collision_vert_transform.py`.

There is **no size crossover**: numpy wins at every vertex count measured,
including n=4 (16 us vs 135 us, 8x), because the scalar loop pays three Python
calls and several `Vector3` allocations *per vertex* while the array round trip
is paid once. `_VECTOR_XFORM_MIN` is therefore 2, not the 24 first guessed.

**1.12x–1.18x on its own** (60 NIFs).

### <a id="native-mesh-kernels"></a>3b. Native mesh kernels (2026-12-14)

**Code:** `native/src/meshkit/` (`_meshkit_native`).

After the native NIF core, the mesh stage's largest pure-Python costs were
numeric kernels. Each now runs natively, checked against its reference on the
real inputs of a 60-mesh Oblivion sample:

- **Convex hull volume** (`collision_hulls._hull_volume`, ~30 calls per split
  node of the clutter decomposition). scipy's qhull creates and deletes a temp
  file for its messages on every call on Windows, a third of its cost. The
  quickhull centers the cloud, measures distances from a face vertex with a
  tolerance of 1e-13 of the centered extent, and returns None for a flat cloud
  (simplex triple product within its rounding error), as qhull raises. 24,828
  clouds (4,828 captured, 20,000 adversarial: grids, slabs, cylinders,
  repeats): same None cases, worst difference 2.7e-7, and on the slabs where
  the two differ the native volume is the one matching the volume measured
  with the thin axis stretched (335 of 338). 2.08 s to 0.16 s.
  🛑 Two traps, both hit in a full build: a face built on a horizon edge must
  keep that edge's winding (re-orienting it against the interior point flipped
  near-flat faces, broke the edge map, and the uncaught C++ exception aborted
  the worker, `0xC0000409` on `madnessarmormold.nif`, which hung the pool); and
  a plane normal from a near-collinear triangle is too inexact to test a fourth
  point against. A topology failure now raises RuntimeError and the caller
  falls back to scipy. The first 4,839-cloud check passed with the winding bug
  in: only real coplanar-rich mesh clouds triggered it.
- **DXT3/DXT5 alpha histograms** (`parallax.classify_alpha`). The numpy decode
  allocated several arrays per texel row; the kernel counts decoded values
  into 256 bins and every statistic is read from the bins. Identical
  statistics on 40 textures; 0.59 s to 0.04 s.
- **Vertex-cache triangle order** (PyFFI's `get_cache_optimized_triangles`,
  used by `update_skin_partition`). Same scores, cache model and update rules;
  ties among just-updated triangles go to the lowest index where PyFFI took its
  set's iteration order, so the order differs while the triangles and the
  modeled cache-miss ratio (13.17 vs 13.20 over 18 partitions) do not.
  0.25 s to 0.015 s.

### 4. Terrain LOD: the Python side is not the bottleneck

Object LOD (786 `_far.nif` across 29 workers) and the terrain tile pool are both
properly parallel. Two findings:

**Stage result: 18m37s -> 10m58s (1.70x) for all 18 worldspaces**, with
**every one of the 18 LODGen reference counts identical** (Tamriel 180,575) and
**2,507 terrain tiles in both runs**. Measured end-to-end, not extrapolated.

- **`write_lodgen_input` was the real bottleneck — 249.9 s for Tamriel, and
  99.6% of it was one function.** Instrumented: `_lod_mesh_is_safe` accounted
  for **248.8 s in 2,968 calls (84 ms each)**; `_parse_esm` was 5.0 s and the
  `_mesh_exists`/`_import_master_mesh` filesystem checks 0.1 s each.

  That screen exists for a real reason — LODGenx64 casts every LOD mesh's root
  to `NiNode` without checking, and one bad root kills the whole worldspace's
  object LOD — but it was doing a **full `NifFormat.Data.read`** to learn one
  block's type name. Reading just the header (version string, `user_version_2`,
  the 3 export-info strings, the block-type table, `block_type_index[0]`) gives
  the same answer **267x faster** (25.12 s -> 0.09 s over 600 meshes).

  **Verify any change to that parser with `temp/root_check.py`**, which diffs
  the fast path against the full parse. The first attempt omitted
  `user_version_2` and the export-info strings and returned False for **600 of
  600** meshes — i.e. it would have silently dropped every object from LOD.
  Header shapes older than 10.0.1.0 fall back to the full parse.

- **`LODGenx64.exe` is NOT the dominant cost** (an earlier note here said it
  was — wrong). Its own log brackets each run: Tamriel is **3m27s**, and all
  seven worldspaces in one measured run totalled **3.6 min**. It is a
  third-party binary already using 6.4 cores across 122 threads, so it is not
  our lever either way.

- **`_parse_esm` ran once per worldspace**, re-deriving identical data from the
  same 613 MB file 18 times (5.7 s, 1,017,612 refs) — ~103 s. Now memoised on
  `(path, mtime, size)`. The overlay merge mutates all four returned
  structures, so `generate_lod` shallow-copies them when overlays exist;
  without that the second worldspace inherits the first one's merged state.

- <a id="lod-overlay-scoping"></a>**Overlays were attached by master chain, not
  by what they actually edit.** `create_lod` gave a worldspace every selected
  plugin that depends on its owner — which is what a plugin is ALLOWED to touch,
  not what it DOES. On the 12-plugin selection that stacked all 9 of
  Oblivion.esm's dependents onto all 18 of its worldspaces: **162 overlay
  attachments, 114 s of parsing, 4 s of it useful**. Most dependents edit exactly
  one worldspace and three edit none of Oblivion's at all. Scoping on
  `sibling_lod.touched_worldspace_fids` (one linear GRUP walk; bodies never
  parsed) cuts it to **7 attachments**, and the whole planning phase to ~10 s.

  Two caches make the rest cheap: the parsed-ESM memo now holds **the base AND
  its overlays** (it kept one entry, so the two evicted each other and the
  overlay stack was re-parsed every worldspace), and `create_lod` resolves every
  worldspace FormID an owner is responsible for from **one** read of its bytes.

  🛑 **Scope must be judged per file, from its own records only.** A raw FormID
  is meaningless across plugins — the index byte offsets into each file's OWN
  master list, so Morrowind_ob.esm's `02xxxxxx` and Tamriel.esp's `02xxxxxx` are
  both *self* and name unrelated records. The two collide on **4 CELL FormIDs**;
  resolving one plugin's cells against another's table reads that coincidence as
  183 overrides and drags Morrowind **interior** clutter into Cyrodiil's distant
  terrain. Guarded by `tests/test_lod_overlay_scope.py`. See
  [tes5_import_override.md](tes5_import_override.md) (master-index routing).

  Scoping removes the 183 phantom refs as a side effect, but the merge itself
  needed the real fix — see below.
- <a id="lands-shared-memory"></a>🛑 **`lands` IS SHARED WITH THE TILE WORKERS,
  NEVER COPIED PER WORKER — AND LOW CPU WITH HIGH RAM IS THE TELL.**
  (found 2026-08-12, reported by the user as "taking forever, cpu usage low,
  ram near 100%")

  `generate_terrain_lod` passed `lands` to the pool via `initializer=`, which
  **pickles it once per worker**. On Windows (spawn) that is a private copy in
  every process. The data is far bigger than it looks: **~24 KB per cell**,
  dominated by the 17x17 float32 opacity grids, NOT the heights.

  | worldspace | LAND records | packed | x29 workers |
  |---|---|---|---|
  | Tamriel (Oblivion.esm alone) | 14,686 | 329 MB | ~9.5 GB |
  | Tamriel + 6 overlays | 110,260 | **1,205 MB** | **~35 GB** |

  Measured mid-run on a 31 GB machine: 25 python processes, **22.9 GB resident,
  1.2 GB free, 13.4 GB of pagefile**. The box was swapping, which is why the
  symptom was **low CPU** while the stage crawled — the instinct to blame
  compute is wrong here.

  Fixed by publishing ONE copy through `multiprocessing.shared_memory`; each
  worker maps it and rebuilds numpy **views** (`SharedLands`). After: **4.8-6.7
  GB peak with all 29 workers and 15 GB free.** Do NOT "fix" this by cutting
  `worker_count()` — the workers were never the problem, the per-worker copy was.

  Three traps, all found by testing:
  - **`decode_land_layers` returns `(ltex_fid, grid)` 2-tuples**, not
    `(layer, fid, grid)`. It sorts by layer and DROPS the index, so **list order
    is the only thing carrying blend order** — a packer that rebuilt from a dict
    would silently reorder terrain texture blending.
  - **Size the block, then fill it in place** (`lands_layout` + `write_lands`).
    Packing into a `bytearray` first holds a second full copy in the parent —
    1.2 GB — exactly while 29 workers spawn.
  - **Drop the parent's `lands` after packing** and keep the `SharedMemory`
    handle in a module global in the worker: if it is garbage collected the
    mapping goes with it and every view becomes invalid memory. `close()` AND
    `unlink()` in a `finally`, or the segment leaks once per worldspace.

  Sharing is only worth anything if it is lossless: verified by generating one
  worldspace single-process and again through the pool — **498 files, 0
  byte-different**. Guarded by `tests/test_terrain_lod_shared_lands.py`.

  Note `worker_count()` is CPU-derived with **no memory awareness**, so any
  future stage that hands workers a large structure hits this same wall.
- **The serial LAND parse runs once PER WORLDSPACE**, and Oblivion.esm ships
  **18** of them, so the same ESM is re-scanned ~18 times before each
  worldspace's tile pool starts. Tamriel alone has **14,686 LAND records**.
  Two vectorisations roughly **halve** that parse — measured per worldspace:

  | worldspace | LANDs | before | after | saved |
  |---|---|---|---|---|
  | TES4Tamriel | 14,686 | 11.09 s | 5.57 s | 5.52 s |
  | MS13CheydinhalOblivionWorld | 1,762 | 3.25 s | 2.39 s | 0.86 s |
  | OblivionRD004 | 441 | 1.81 s | 1.67 s | 0.14 s |

  **Do not multiply the Tamriel figure by 18.** The saving scales with LAND
  *count* (~0.37 s per 1,000 records) on top of a ~1.6 s fixed cost — scanning
  the whole 613 MB file — that the vectorisation does not touch. Only Tamriel is
  large; the other 17 worldspaces have 45-1,762 records. Realistic total across
  the stage: **~9 s, of which Tamriel is ~5.5 s (62%)**. An earlier note here
  claimed ~54 s by assuming every worldspace cost the same; that was wrong.
  The two changes:
  - `_decode_land` (VHGT) ran a **33x33 nested Python loop per LAND record**.
    Replaced with integer prefix sums. The deltas are int8, so an integer
    `cumsum` is **exact** — there is no accumulation-order rounding to
    reproduce, unlike a float cumsum, which could not have matched the scalar
    loop's mixed float32/Python-float accumulator anyway. Worst height
    difference vs the old code: **0.002 game units (0.0014 cm)**.
  - `decode_land_layers` (VTXT) did one `struct.unpack_from` **per opacity
    entry** — 14.7M calls across Tamriel, since one layer carries up to
    17x17 = 289 entries per quadrant. A structured-dtype `np.frombuffer` reads
    each array in one go: **1.4x**, and verified **identical on 4,000 real LAND
    records** (`temp/vtxt_verify.py` pattern).
- Do NOT bother caching the plugin bytes across worldspaces: measured, the
  613 MB read is **0.10 s** (OS page cache) against a ~2.9 s scan. Tried and
  reverted.
- **The remaining per-worldspace fixed cost is the record walk itself**, not the
  read — `scan_land_file` walks every record in the file to find one
  worldspace's LANDs, 18 times over. Caching the *parsed* result per worldspace
  (or bucketing all worldspaces in a single pass) is the next real LOD win and
  is NOT done.
- Stage scale, for anyone timing this: a `--lod-only` run on Oblivion.esm did
  **1,584 tiles across 6 worldspaces in ~50 minutes** and was still going when a
  3,000 s harness timeout killed it at worldspace 7 of 18. **Tamriel alone is
  1,301 of those tiles (82%).** Budget accordingly — and do not put a timeout on
  a real LOD build.

## <a id="run-memory"></a>Memory of a full run (measured 2026-12-14)

A cold Oblivion build in one `convert.py` (the GUI's shape: every step in one process) left free
physical memory at 303 MB during hair baking and 0.5 MB during script conversion on a 32 GB
machine. Each peak had its own cause.

### <a id="import-in-a-child"></a>The import runs in its own process

**Code:** `core/step_child.py`, `convert._run_steps`.

After the import the main process held ~9 GB, and the sounds, scripts and pack steps ran on top of
it. The census at that point (`gc.collect()`, then `sys._debugmallocstats()`): **489 MB of live
Python blocks in 9,079 arenas**, 6.5 GB of them in wholly unused pools. pymalloc returns an arena
only when its last block is freed; the import allocates 1.17M parsed records and, among them, the
indexes and plans that outlive it, so nearly every arena keeps a survivor and none is returned.
Nothing later reads import state from memory: each step already runs alone (`--scripts-only`), so
a multi-step run executes the import in a child `convert.py` (`CHILD_STEPS`), the same command line
with `TESCONV_STEP_CHILD=import<TAB><plugin>`. The child runs that one step, relays its output into
the parent's log, and returns every page when it exits.

### <a id="parse-interning"></a>Parsed records share their keys and short values

**Code:** `tes5_import/base/text_reader.parse_record_block`.

The export parse runs in a pool and pickles each chunk's records back, so every field name of every
record arrived as its own string: Oblivion's 1,167,016 records took **8.4 GB** in the importing
process. Interning the keys, and values of up to 16 characters (numbers, flags, FormIDs), shares
them: **3.4 GB**, and the parse went from 13.3 s to 7.1 s because the pickles shrink with it.
Interned strings stay mortal on Python 3.14 (3M interned and dropped: 335 MB back to 128 MB, the
rest being the intern table).

### <a id="shared-layout-records"></a>Placed references share one key layout per shape

**Code:** `tes5_import/base/record.py` (`SharedRecord`), called from `text_reader.parse_file_range`.

After interning, a parsed record's biggest cost is its dict. Oblivion's 1,025,617 REFR records took 454 MB
of dicts (about 460 bytes each for 12.5 keys), the largest single holder in the import process after
LAND packing. They have only 128 distinct key orders, so a `SharedRecord` keeps the key-to-index map once
per order and per record only a list of values: 223 MB for the same records (`temp/land_pack/record_proto.py`).
A lookup costs ~69 ns against a dict's ~40 ns. It reads, iterates, compares, copies and pickles like the dict
it came from (a pickle carries the layout's key tuple, shared within a chunk), so no consumer and no cache key
changes. Types whose records rarely share keys stay dicts: every PGRD has its own layout (8,103 for
8,228), where a layout per record would cost more than the dict.

### <a id="land-vertex-packing"></a>LAND per-vertex alpha keys are packed at parse time

**Code:** `tes5_import/base/land_vertices.py` (called from `text_reader.parse_file_range`).

The export writes each painted vertex of an alpha layer as two keys, `Layer[i].VT[j].Pos` and
`Layer[i].VT[j].Opacity`. A sample of 300 Oblivion LAND records averaged 2,524 keys each, 2,399 of
them these pairs. In the importing process the 31,823 LAND dicts took **2,953 MB**, the largest
single holder at the start of navmesh (the process was 4.3 GB).

The parse worker folds each layer's pairs into one string, `Layer[i].VT = "pos opacity pos
opacity ..."`, keeping the exported tokens in `j` order. Every consumer sees the same values:
`build_land_layers` parses the tokens through `parse_int`/`parse_float`, exactly what
`get_int`/`get_float` did per key; the override diff compares a layer's fields, and two layers are
equal as packed strings exactly when their pairs were. Navmesh and its cache key read only `VHGT`,
which is untouched, so the shared navmesh cache keeps its keys.

### <a id="worker-import-trees"></a>A pool worker imports only what its task needs

**Code:** `tes4_export/morrowind_patch.py` / `morrowind_patch_build.py`, `core/plugin_masters.is_tes3_export`.

On Windows every pool worker is a fresh interpreter that imports its task's module tree, so a module
that imports more than it uses costs time and memory in every worker of every pool. Measured on one
process (private bytes, Python 3.14, scipy 1.18.1): importing scipy costs **~75 MB**, 53 MB of it
from `platform.machine()`, which `numpy.testing` calls at import and Python answers on Windows with a
WMI query; scipy's bundled `array_api_compat` reaches `numpy.testing` through `from numpy import *`.

The import-stage, NIF and other workers reached scipy only through the patch builder: `morrowind_patch`
imported `morroblivion_pairs`, which imports the hand-mesh cutter (`hand_pairs` -> `body_slots` ->
scipy), and plugins, the sidecar and the resting-items plan imported `morrowind_patch` for its names
and paths. The patch's Export step now lives in `morrowind_patch_build`, and `morrowind_patch` keeps
only the names, ids and paths. `is_tes3_export` moved beside `export_source` for the same reason:
`world_morrowind` imported the whole Morrowind sidecar writer for it.

### <a id="no-wmi"></a>No process asks WMI what machine it runs on

**Code:** `core/no_wmi.py`, imported first by `convert.py` and `gui.py` (TESRACT.exe's entry), so every pool worker
runs it before anything imports `platform`.

Python 3.14's `platform` answers `machine()`, `win32_ver()` and `processor()` on Windows with a WMI query, which
loads the COM/WMI stack: **52.6 MB private** per process (0.6 MB without it) and ~40 ms. Nothing of ours asks, but
scipy's bundled `array_api_compat` does `from numpy import *`, which imports `numpy.testing`, which calls
`platform.machine()` at import. Every NIF and creature worker paid it: a NIF worker's start-up memory went from
115 MB to 63 MB without it, ~1.6 GB across a 31-worker pool at the build's peak. With `_wmi` unimportable,
`platform` takes its own fallback (environment variables and `sys.getwindowsversion`); every answer was compared
on this machine and is identical.

### <a id="thin-entry"></a>`convert.py` is a thin entry point

**Code:** `convert.py` (entry), `convert_pipeline.py` (the pipeline).

`multiprocessing` on Windows starts each pool worker as a fresh interpreter that re-runs the parent's
main file as `__mp_main__`. When `convert.py` held the pipeline, every worker of every pool imported
its whole tree first: 832 modules, ~110 MB private and ~0.5 s, whatever the worker's own task was.
`convert.py` now does at module scope only the process setup every worker already ran
(`configure_multiprocessing`, `create_pool_job`, 75 modules, 6 MB) and loads `convert_pipeline` in
`main()`, so a worker carries its own task's tree and nothing else. The frozen exe never re-ran the
main module in workers (spawn skips it for a frozen program), so this changes source runs only;
`tools/release/build_exe.py` lists `convert_pipeline` in `RUN_MODULES` because `main()` names it as a
string.

### <a id="script-worker-memory"></a>Script workers

Each of the 29 script workers unpickles the whole `CrossRefGraph` from its initializer: 45 MB
pickled, ~250 MB live (a fresh worker: 136 MB of imports, 384 MB after the unpickle). The maps keyed
by every FormID dominate (`record_type` 17 MB pickled, `record_base` 22 MB, `_placed_index` 11 MB).
`record_base`'s values are base FormIDs that a million refs repeat, and each arrived from the scan
pool as its own string, so pickle wrote and every worker rebuilt one string per ref. `_merge_scan`
interns them: 328 MB per worker, ~1.8 GB less across the pool.

## Import: each read happens once per run (measured 2026-09-30)
<a id="import-once-per-run"></a>

A cProfile of `TR_Mainland.esm --import-only` (navmesh cached, 4m12s) found
the same inputs read over and over. The shared readers that replaced them
live in memory for the run only, and each is dropped after its last use:
`folder_tables` once the sidecar is staged; `gather` trimmed to `sounds` then,
and dropped after the runtime sound table. Kept whole for the run they
measured 246 MB (`gather`) + 63 MB (`folder_tables`) on TR_Mainland; the
signature index holds only positions and keys.

| Reader | What it replaced |
|---|---|
| `dialogue/morrowind_sidecar_source.gather` (one per chain) | The TES3 binaries parsed twice: sidecar `gather` + vendor `read_tables` (8.2 s per pass, 1.7 GB to keep raw, so the chain is FOLDED once and `table_records` keeps only the 8 types `read_tables` needs); the patch's sound table parsed the vanilla chain a third time |
| `dialogue/morrowind_placements.folder_tables` (one per export folder) | `REFR.txt` (1.24M refs) read four times per folder by markers, instances, placed refs and travel; CELL.txt and the scripted exports twice |
| `base/master_export.MasterExport.of` (one signature index) | ~40 sites walking every master record (483k-1.6M) to filter by type |
| `navmesh/pool._records_of` (answers memoized until jobs are gathered) | REFR/CELL/base types merged twice (teleport grid, then job gathering) |
| `base/record.matching_values` | Scans of every reference for a few field names (the texts scripted locks read, the variables aliases assign) testing each name of each record; it asks once per shared key layout |
| `script_convert/cross_ref.get_cell_family` | A walk of every cell name per `GetInCell`; a bisect over the sorted names |
| `pipeline_records._children_by_cell` | REFR/ACHR/LAND/PGRD bucketed by cell separately in the CELL and WRLD builders |

<a id="master-signature-index"></a>The signature index holds a reference to each record beside its key (8 bytes a
record). Looking each up by key again cost Anchorage 17.6 s over about ten walks of its masters' 1.35M records (2026-12-28).

`index_convertible_records` (FO3/FNV FLST members) is skipped for a plugin
with no FLST/IPCT/EXPL. Result on TR_Mainland: record conversion 150.7 s ->
101.2 s, total 4m12s -> 3m21s; the Morrowind chain (7 plugins) rebuilt
byte-identical (ESMs and every sidecar table). The two scans (2026-12-26, Oblivion.esm, same answers): creature races
~12 -> ~8 s, script plans ~8 -> ~5 s. Gathering the navmesh jobs read a million references twice for their
4,397 teleport doors and partners; `pool._teleport_doors` hands `door_reach` only those (Oblivion 4.8 -> 0.2 s, Nehrim
2.8 -> 0.1, Morrowind_ob 1.5 -> 0.1, same landings). `pool.py` is outside the navmesh cache's tag (`_TAG_EXCLUDE`).

## Parallelism rules (learned 2026-07-16)
<a id="parallelism-rules"></a>

- **ThreadPoolExecutor is ONLY for I/O or subprocess work** (file reads,
  papyrus.exe, xWMAEncode). Pure-Python record conversion/parsing/formatting
  holds the GIL — threads pin one core AND (when converters allocate companion
  FormIDs) make output nondeterministic. Use ProcessPoolExecutor.
- <a id="small-file-io-runs-on-threads"></a>**A pass over many small files runs
  on threads** (`core.worker_budget.io_map`). On Windows the first open of a
  file just written is slow (consistent with on-access scanning) and overlaps
  well: reading the 128-byte header of 4,000 fresh 128 KB files took 12.12 s
  serially and 1.14 s on 16 threads; writes went 1.42 s to 0.48 s, deletes
  0.59 s to 0.26 s (2026-12-13,
  [cold build profile](../audits/cold_build_profile_2026-12-13.md)). The cold
  Oblivion texture passes reopened 20,907 just-copied DDS files one at a time
  and ran at under one busy core for 147 s. A pass that also parses what it
  reads holds the GIL, so it takes a process pool instead: the loose-texture
  closure (`source_view._texture_closure`) reads every mesh source and
  regex-scans it for texture paths, 27 s on one thread in the cold Oblivion
  build; on Oblivion's 14,301 loose files it measured 61.8 s serial and 3.1 s
  pooled (second run, warm file cache), same owned set.
- <a id="initargs-pickled-once"></a>**A pool with large initializer arguments
  pickles them once** (`core.spawn_guard.init_once_pool`). `ProcessPoolExecutor`
  pickles `initargs` into every worker's start-up data, and on Windows the parent
  starts workers one after another, each write waiting until that worker has
  booted far enough to read it. The cold Oblivion build spent 59 s there
  (scripts 34.3 s, LAND 18.3 s, book art 6.2 s): 20.2 s pickling the same
  payload 29 times and 38.1 s blocked in the pipe write. With the payload in
  one file, each worker gets only its path and loads the file itself, in
  parallel with the others.
- <a id="head-fit-native-clearance"></a>**Hair head fit: signed clearance is
  native** (`native/src/headfit/clearance.cpp`, `_headfit_native`). The cold
  Oblivion build spent 2,698 CPU-s in `_fit_core`, 2,441 of them in the
  triangle pass's `_signed_clearance` (45 samples per triangle, up to 10
  rounds): ~15 numpy temporaries of (points, 8, 3) per solve, the gather, and
  every head triangle's normal recomputed per 4,096-point chunk. The k-d tree
  query stays in scipy, so the candidates are unchanged; the kernel does the
  closest point, distance, argmin and sign in one pass. It repeats numpy's
  operation order: numpy 2.5's `einsum` over three terms sums
  `(x0*y0 + x2*y2) + x1*y1` (two SIMD lanes, then their sum; matched 100% of
  random cases, the in-order sum 70%), `norm` sums in order, and `clip` and
  `argmin` keep their NaN rules. Checked bit for bit on 2,721,319 points from
  real bakes: 0 distances and 0 nearest triangles differ. The kernel is now
  the definition, so a numpy upgrade cannot move the hair.
  `core.native_ext.load_native` loads it; `tes5_import/navmesh/native_loader.py`
  keeps its own copy because any byte change to a top-level navmesh file
  invalidates every user's shared navmesh cache.
- <a id="largest-jobs-first"></a>**A pool takes its largest jobs first**
  (`source_files.largest_first`, by stored source size). Queued in path order,
  the cold Oblivion NIF batch reached `oblivion\` architecture last and ran its
  final ~60 s on 7-14 of 32 cores; creatures ended the same way on horse and
  grummite. A pool whose results are merged unordered (`imap_unordered`, or a
  per-job output file) can take any order without changing its output.
- **Worker state replay pattern**: converter functions depend on module globals
  set in Phase 0 (formid offset, cell locations, WORLD_NAMES, furniture origin
  shifts, mesh bounds). Process pools must replay them via an initializer — see
  `tes5_import/navmesh/worker.py` and `tes5_import/base/convert_worker.py`.
- **Determinism contract**: the output ESM must be byte-reproducible. Process
  results in submission order (`ex.map`, not `as_completed`) and keep record
  EMISSION serial — derived ids no longer depend on call order, but group order
  still does. Verify with `tools/esm/esm_diff.py A.esm B.esm` (distinguishes real
  diffs from reorders).
- **Export format workers re-read from mmap**: `tes4_export` scans record
  offsets only (`read_file(..., parse_subs=False)`) and workers re-read/format
  from their own mmap — never pickle `Record` objects across process boundaries.
- **`unescape_value` fast path matters**: a `'\\' not in value` check made text
  parsing ~7x faster; keep C-speed scans in per-line hot paths.
- **Don't parallelize µs-level converters** (REFR/ACHR/CELL): the pickle
  round-trip costs more than the conversion. Only LAND (~0.9 ms/record) is worth
  a pool.
- **`bytes += big` is quadratic** — accumulate group contents in lists and
  `b''.join` at wrap points (CELL/WRLD builders).
- **Measured on Oblivion.esm after the pass**: export 47.3 s -> 7.3 s; import
  203 s -> ~57 s (text parse 99 -> 11 s in chunked pools, phase 0 36 -> 13 s,
  WRLD builder 15 -> 4.3 s); scripts 33.4 s -> 14.9 s (`CrossRefGraph.load_from_export`
  15.9 -> 1.1 s, skipping LAND/PGRD/ROAD). Phase 1 stays serial because
  converters call `writer.alloc_formid`. A record belongs to the parse chunk
  holding its `---RECORD_BEGIN---` byte offset (`text_reader.parse_file_range`,
  reused by the cross_ref scan).
- **Pool tools can exhaust memory**: some load the ~2.1 GB export index PER
  WORKER. Cap `--workers` or run single-process for those.
- <a id="blas-threads-commit"></a>**One BLAS thread per process (WinError 1450).**
  numpy's and scipy's OpenBLAS each reserve per-thread buffers at import,
  sized by core count: on a 32-thread machine one process importing
  `tes5_import.overrides.nested` commits 1,607 MB before doing any work, and
  128 MB with `OPENBLAS_NUM_THREADS=1`. With 29 pool workers, that is about 46 GB
  of commit (RAM plus page file) reserved and never touched. ElsweyrPelletine's
  import, whose parent also holds four masters' exports, drove available commit
  to 0 within 2 s of `parse_export_directory` starting its pool, while physical
  RAM peaked at 90%. The failure surfaced as `OSError: [WinError 1450]
  Insufficient system resources` from a worker's result `WriteFile` (six runs in
  a row). Cutting the parse slice from 16 MB to 2 MB changed nothing.
  `configure_multiprocessing()` therefore defaults `OPENBLAS_NUM_THREADS` to 1
  before anything imports numpy. The pool gives the parallelism, and 29
  processes × 32 BLAS threads would only oversubscribe the cores anyway.
- <a id="venv-pool-workers"></a>**In a venv, workers run the BASE `pythonw.exe`.**
  A venv's `Scripts\pythonw.exe` is a redirector stub that re-launches the base
  interpreter as a second process, and the pool's inherited handles do not
  survive it: every worker died at start, surfacing as `BrokenProcessPool` from
  `parse_export_directory` on the first `--import-only` under the repo's
  `.venv` (no worker traceback, as `pythonw` has no stderr). CPython's own
  spawner bypasses the stub only when the executable IS `sys.executable`, by
  launching `sys._base_executable` with `__PYVENV_LAUNCHER__` set, so
  `subprocess_flags._worker_executable` does the same for the console-less one.
- <a id="stall-capture"></a>**A stalled build is evidence; capture it before anything stops it.**
  A Fallout 3 `--import-only` sat 40 minutes at "Converting 40256 LAND records across 29
  processes..." holding the heavy-job lock, so every queued build waited; it was killed
  before anything recorded why. `tools/validate/stall_capture.py <log> <match>` watches a
  build's log and, once it stops growing (`--quiet`, 300 s), writes free commit, the log
  tail, and every process of the build's tree with its CPU, memory and `py-spy dump`
  stack, then exits without killing anything.
  What that stall left behind: the lock holder was the step supervisor (2.45 s of CPU, no
  live child), and the supervisor read its step child's output until the PIPE closed,
  never checking the child itself (`process_job._pump`). A child that dies while its own
  children (pool workers) still hold the inherited pipe leaves that read waiting as long
  as they live: measured 40.1 s for a grandchild sleeping 40 s, forever for a stuck one.
  `_pump` now also ends `EXIT_DRAIN` (2 s) of silence after the child exits, logs that
  the pipe was still open, and returns the child's exit code, so the step fails instead
  of hanging (`tests/test_process_job_orphan_pipe.py`). Why the import child itself died
  during its LAND pool is not known: it was killed before anything was captured.
- <a id="spawn-guard"></a>**A worker that dies at start fails its pool; the spawn never waits on it.**
  A Morrowind `--meshes-only` sat 17 minutes in "Generating book inventory-art meshes" (2026-12-04):
  `py-spy` showed the main thread in `ProcessPoolExecutor.map` → `popen_spawn_win32.Popen.__init__`
  → `reduction.dump`, no child process alive, CPU flat, 17 GB physical free, and no crash in the
  event log. CPython's Windows spawn keeps its own copy of the pipe's read end open (the child
  duplicates it), so a worker that dies before reading its preparation data leaves that write
  blocked forever. `core/spawn_guard.py`, installed by `configure_multiprocessing`, watches the
  worker's process handle during each spawn write; when the worker exits, `CancelSynchronousIo`
  aborts the write and the spawn raises `WorkerDiedAtStart` with the worker's exit code, which
  breaks the pool and fails the build (`tests/test_spawn_guard.py` reproduces the hang unguarded).
  Why that worker died is not known: `pythonw` workers have no stderr, and it died before running
  any converter code. The error's exit code is the evidence the next occurrence will carry.
  The first guard watched only `reduction.dump`. A Fallout 3 `--scripts-only` still sat 24 minutes
  (2026-12-04) with 8 workers up and the 9th's spawn blocked: native stack `WriteFile` under
  `popen_spawn_win32.py:73`, the `with` that closes the pipe. A cancelled write leaves its bytes in
  the `BufferedWriter`, and the close retries them unwatched. Measured with a dead worker: a 2 KB
  payload fits the pipe's own buffer and fails cleanly (`BrokenProcessPool`) even unguarded; 6 KB
  and 20 KB hung under the old guard. The guard now pickles into memory and writes straight to the
  raw pipe, so nothing is ever buffered for the close (`tests/test_spawn_guard.py`, 6 KB and 4 MB).
- <a id="memory-gate"></a>**Pools size to free commit, and feed tasks through a memory gate.**
  The real failure is commit exhaustion (WinError 1450, see
  [blas-threads-commit](#blas-threads-commit)), not physical RAM: Windows pages long
  before RAM is the limit, and "available physical" dips on a merely busy machine
  (Morrowind's meshes left 588 MB physical free with no failure). So
  `worker_budget.memory_workers(workers, mb)` caps a pool at what free commit
  (`ullAvailPageFile`: commit limit minus committed), less `RESERVE_MB` (2 GB), holds at
  that step's measured commit per worker; `MemoryGate` hands a pool its next task only
  while free commit is above the reserve, or nothing is running, so a machine that runs
  short does fewer at once and never stops. It is the one exception to "never limit
  workers": the count still defaults to the cores, and only commit that is actually
  short lowers it. It always says so: one `  Memory: N of M workers (commit free X GB)`
  line when the cap lowers a pool, `  Memory: holding tasks (...)` when the gate first
  holds, and a held-seconds summary when the pool is fed; a healthy machine prints
  nothing. Per-worker figures come from `temp/profile/runs/*.cpu.tsv` (run PRIVATE MB
  is commit) as `(private - largest process) / (processes - 2)`, the maximum over rows
  inside the meshes / creatures section with 8 or more processes, at 29 workers:
  meshes 231-262 MB (Tribunal, Nehrim, FNV; Morrowind 390, Bloodmoon 283),
  creatures 145-175 MB. `MESH_WORKER_MB` is 260 (gated) and `CREATURE_WORKER_MB` 170.
  **The cap is measured again, never fixed for the run** (`memory_batches`): at full
  size every task goes to one pool; while commit caps it, the pool runs only
  `REGROW_TASKS_PER_WORKER` (20) tasks per worker, then commit is measured again and a
  new pool of the new size takes the next batch. Sized once at start, a Fallout 3
  meshes run that began while other sessions' builds and a test game held the commit
  (0.9 GB free) stayed at 1 of 29 workers for all 10,649 meshes, still 74% done
  after 25 minutes; with the test game closed, commit free was back at 17 GB. The 31 GB / 61 GB-commit-limit
  dev machine has 28 GB commit free idle, so 29 mesh workers (7.5 GB) never trip it.
  Navmesh and sound workers stay small (about 10 MB each), but ElsweyrAnequina's
  import parent held 12.6 GB for Oblivion.esm's export.

- <a id="shared-source-index"></a>**A pool's workers share one source index.**
  **Code:** `asset_convert/sources/shared_index.py`, `source_view._load_snapshot`.
  A view lists every file a plugin and its masters own. Each worker used to unpickle its own copy: 90 MB for
  Oblivion, 160 MB for New Vegas and each of its DLCs, so 29 workers held 4.6 GB of identical tables and a New
  Vegas DLC build peaked at 16.5 GB (2026-12-27). The parent now writes the views as flat arrays that every worker
  maps read-only: one copy in the page cache, none of it private memory. Entries keep the parent's order, so
  listings are the same either way. Each snapshot has a name of its own, because Windows refuses to replace
  or delete a file a live worker still maps; one still in use is deleted by a later write or at exit.
- <a id="listing-a-source-folder"></a>**A source folder is listed from sorted keys.**
  **Code:** `asset_convert/sources/shared_index.py` (`ListedDict`).
  The process that builds a view holds it as a dict, and each folder listing tested every key of it. A SOUN whose
  FNAM is a folder lists that folder, so New Vegas spent 13.1 s and Oblivion 5.1 s of an import there (2026-12-28).
  The keys are now sorted at the first listing and each folder is a binary search; results keep the dict's order.
- <a id="mesh-graphs-freed"></a>**A mesh worker frees each mesh before it takes the next.** A NIF graph is full of
  reference cycles, so it outlives its conversion until Python's collector next runs a full pass: Lonesome Road's
  largest mesh left 320 MB behind, all of it freed by one `gc.collect()` (468 to 147 MB). A pool of such workers held
  1.7 GB of dead graphs. Collecting after every mesh costs 137 ms with the start-up objects in the scan and 16 ms once
  `gc.freeze()` has taken them out of it.
- <a id="ray-matrix-products"></a>**Ray tests are matrix products.** `mesh_rays` built (rays, triangles, 3) arrays for
  every chunk. Each Moller-Trumbore triple product is a ray vector (`o`, `d`, `o x d`) dotted with a triangle one
  (`e1 x e2`, `a x e1`, `a x e2`), so the whole chunk is a few BLAS products over (rays, triangles).

## FormID determinism — the save-game contract (rewritten 2026-08-17)
<a id="formid-determinism-save-game-contract"></a>

A save game stores **FormIDs**. If a rebuild gives a generated record a
different id, every save silently rebinds that object to whatever now holds the
id. And because every user converts the mod themselves, two people's builds
must agree or they cannot share a save or a patch.

So the requirement is stronger than "deterministic on one machine":

> **Same source plugin + same converter version → the same FormIDs, on any
> machine, with no shared state.** Ids must also survive a converter update.

### Two id classes

**Source records keep their TES4 id**, index-shifted into the output's load
order by `text_reader.remap_formid`. Nothing hashes or reallocates them. This
is what lets converted mods interoperate: a patch written against Oblivion's
`0001A2B3` still resolves.

**Generated records derive their id from their source**, via
`PluginWriter.derive_formid(site, key)` (`tes5_import/base/writer.py`). `site` names
the kind of record ('OTFT', 'ARMA', 'NAVM'), `key` identifies what it was
generated FROM — normally the source TES4 FormID. The id is
`md5(site, key)` mapped into `DERIVED_ID_BASE`.. and is therefore a pure
function of authored data: independent of call order, record volume, machine,
and of every unrelated change in the converter.

This replaced a bare `+1` counter whose ids were decided purely by **call
position** — so adding, removing or reordering any allocation, or a site
allocating one more id than before, renumbered everything after it.

### The one rule for new generated records

**The key must be AUTHORED data** — a source FormID, an EditorID from the
export, a TES4 model path. **Never a value our own conversion computes**: a
merged mesh name, a rounded output distance, a resolved path, a component
index. Those change when our logic changes, and the id moves with them.

Shared companions (one record serving many sources) key off the shared thing's
authored identity, not the first source that reached it — e.g. the book
inventory STAT keys on the source model path, `SOPM` on the TES4 min/max
distances, `IPCT`/`IPDS` on the source SOUN.

`navm_split.py` is the instructive case: component *order* falls out of
triangle connectivity (derived), so each split sibling keys on the sorted
**door REFRs its triangles touch** — authored ids that survive
re-triangulation.

### <a id="added-masters-never-move-a-hash"></a>Added masters never move a hash

**Code:** `tes5_import/base/formid_hash.py`

Many keys hold a FormID after the load-order shift (`get_formid(rec, 'FormID')`),
so the index byte is part of the hash input. When the importer adds a vanilla
master, every later index moves up one and every such key hashes to a new id.
Adding Dragonborn.esm to authored-mode Morrowind.esm, for the ash storm weather,
moved **10,475** generated ids (outfits, armor addons, navmeshes, locations and
4 generated quests) before this rule.

`derive_formid` therefore hashes each FormID with the index it would have if
Update, Dawnguard, HearthFires and Dragonborn were not listed. A FormID inside
one of those masters is hashed as `(file name, local id)`. No plugin had a
vanilla master past Skyrim.esm before this rule, so it moved nothing that
already existed, and a vanilla master added later moves nothing either. The
rule covers integer keys and tuples of them. A key that spells a shifted FormID
into a string is not covered, so build string keys from the export's raw hex.

### Collisions

Hashing into a finite space collides. Resolution **rehashes with a salt**
rather than probing to the next free slot: a probe would make an id depend on
which other keys exist, reintroducing the coupling this design removes.
`reserve_source_ids()` blocks every authored id first, so a companion can never
land on a real record.

Measured on Oblivion.esm's real source ids, 26,800 derived records:
**28 collisions (0.10%), max 1 rehash.**

Residual risk: if a future converter version adds a record that happens to
collide with an existing one, one of the two moves. Per-record and rare, versus
the old scheme where *any* change moved *everything*.

### Which record types must be stable — measured, not assumed

Ground truth is a real save's FormID array. `tools/esm/save_formid_scan.py`
decompresses an SSE `.ess` (LZ4) and reports it; cross-referenced against the
built ESM (0 unmatched of 14,368):

| Type | ids in save | Type | ids in save |
|---|---|---|---|
| REFR | 5,794 | GLOB | 567 |
| ACHR | 2,349 | **NAVM** | **564** |
| PACK | 1,179 | DIAL | 450 |
| CELL | 1,115 | QUST | 384 |

Plus MESG 41, OTFT 11, DLVW 4, VTYP 1, IPDS 1.

**NAVM is save-persisted** — the engine records navmesh obstacle/door pathing
state against it. So there is **no "build-internal" class** that may be
allocated sequentially: an earlier plan to exempt NAVM/DLVW/IPDS from hashing
would have silently broken 564 navmesh state entries per save. Everything
derived is hashed.

### `FORMID_SCHEME_VERSION`

Bumping it (in `writer.py`) deliberately renumbers every derived record. It
exists so an id-layout change is an explicit decision — changing the hash
input, the site names, or the region silently invalidates every existing save,
and the version is what records that it was intended.

### If a change WILL shift ids: tell the user, up front

Drift is the user's call, not a detail to absorb — the cost lands on players,
not on the build. Prefer the non-drifting route (key off authored data, reuse
an existing record). If drift is genuinely unavoidable, finish the work, then
**lead the final report with it**: say it explicitly, state which record types
renumber and roughly how many, say why it was unavoidable, and which
alternative you rejected. Never accept drift for a refactor or tidy-up.

This is a reporting duty, not a licence to stop mid-task.

Guarded by `tests/test_formid_determinism.py`, which checks stability across
writers, independence from allocation order, non-collision with authored ids,
and — via a subprocess at three `PYTHONHASHSEED` values — that Python's
randomised `hash()` never reaches an id.


## One heavy job at a time
<a id="one-heavy-job-at-a-time"></a>

**Code:** `core/heavy_lock.py`, called from `convert.py:_run_steps` (and the patch
build) and `tools/release/create_lod.py:main`; the Redguard asset scripts call it where their work starts
(`guard_voices/build.py:stage`, `surface_nets.py:mesh_form`, `cage_sculpt.py:cage_distance`, `remodel.py`).

Two pooled stages at once exhaust RAM on a 32 GB box. On 2026-09-26 a
Morrowind_ob navmesh pool (29 workers) died as `BrokenProcessPool` beside
another session's Nehrim import. A TR_Mainland import then lost 33 ENCH
records to bare `MemoryError`s (an empty message in the log) and its pool died
the same way. The written rule ("check load first") did not stop agents from
launching blind, so the check is now mechanical.

**Anything with a pool, a GPU model or a Blender bake takes it, not only converter stages.** On 2026-12-26 a voice
script outside the lock held 18 GB of commit (PyTorch's GPU cache counts as Windows commit) beside another session's
build, which left the machine 2.5 GB.

`hold_heavy_lock` takes the named mutex `Local\TESConversionHeavyJob` for the
rest of the process. A second `convert.py` or LOD bake WAITS instead of
failing. It prints the holder, recorded in `logs/heavy_job.txt`, at once and
again every 5 minutes. The holder writes that file as
`{pid, label, work, queued, started}` and deletes it on exit.
`python -m tools.misc.build_queue` shows the running build and the whole queue
live. Another project calls `use_queue(mutex, holder file, env var)` first to get a
queue of its own (OBRConversion's Unreal jobs), never waiting on this one.

- **Strict arrival order.** Every job leaves a ticket in
  `logs/heavy_queue/<pid>.json` naming its work (plugins, steps, `--only` and
  `--mesh-subdirs` scopes, the settings that change output) and its place in
  line, `queued`. Only the earliest live, unreplaced ticket may take the mutex;
  the rest poll. Agents queue dependent builds back to back (Nehrim import,
  then its scripts), so letting the kernel pick a waiter would run them out of
  order.
- **No work queued twice.** A newer job whose work covers a queued or running
  job's (`covers`) marks that job replaced and takes the EARLIEST place among
  the jobs it replaces, so it still runs before anything queued after them.
  It never moves ahead of a job it `needs`: pipeline order (`STEP_FLAGS`)
  decides, so a new import may jump queued scripts, but new scripts replace
  only the scripts queued behind the last import, and an unknown step (the
  Morroblivion patch build) is needed by and needs everything. Only jobs on
  the run's own plugins or their masters count (`convert.py` lists the
  transitive masters from the binaries as `masters`): a plugin-blind check
  let any other plugin's import, queued between a duplicate and its
  replacement, block the replace. Work without `masters` (`create_lod.py`)
  still counts every plugin as related. A job that was
  first in line when a replacement took an earlier place hands the lock back
  if it gets it.
  A replaced queued job stops waiting, follows its replacement, and exits with
  that job's exit code, so its launcher still learns the result. A job
  replaced in the instant it gets the lock hands the lock on. Dead tickets are
  swept by the next arrival.
- **The holder works in a child, so it can be replaced too.** A job with work
  reruns its own command (`sys.orig_argv`) as a child with
  `TESCONV_HEAVY_LOCK_SUPERVISED` set, via the GUI's `run_process`, and
  forwards the child's output. The child prints a marker on reaching the lock;
  the holder drops everything before it, which repeats its own banner and plan
  (unless the child exits first). `convert.py` opens no run log in the child;
  the holder's log records the forwarded lines. When the holder file is marked
  replaced, the holder kills the child's tree with `kill_process_tree` (the
  GUI's Cancel), releases the mutex, follows the replacement, and exits with its
  code. A killed import leaves nothing half-written that a later run trusts:
  the ESM and navmesh cells are temp-then-rename, the collision/bounds caches
  fail their decode and rescan, and sidecars are rewritten.
- **No stale locks.** The kernel releases a mutex whose owner dies, however it
  dies; the next waiter gets `WAIT_ABANDONED`, which counts as acquired.
- **No self-deadlock.** The holder sets `TESCONV_HEAVY_LOCK_HELD`, so a child
  it spawns, such as a nested `convert.py`, skips the wait. Pool workers never
  run `main`.
- **Not in `create_pool_job`.** The GUI calls that at import, and would hold
  the lock for its whole life. The GUI's per-step `convert.py` processes each
  take it instead.
- Only runs that convert take it. `--help`, `--list-mods`, the mod commands and
  `--dry-run` never wait.
- It is a courtesy, never a failure: off Windows, or if the mutex cannot be
  made, the run proceeds unlocked.

## Process containment — orphaned workers (learned 2026-07-29)
<a id="process-containment-orphaned-workers"></a>

`process_job.py` puts the pipeline in a **Windows Job Object**. Two properties,
one mechanism:

- `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE` — when the parent dies the kernel kills
  every process in the job. This covers the cases no Python cleanup can: a
  crash, Task Manager "End task", the console window closed.
  `kill_process_tree` only covers a deliberate kill (Cancel, a replaced build).
- `JobMemoryLimit` — a committed-memory ceiling across the whole job.
  **OFF by default**; opt in with `TESCONV_JOB_MEM_GB=<gb>`. See the measured
  trap below before enabling it.

**A job-wide memory cap divides by the worker count — do not "just set one".**
Measured 2026-07-29: a ceiling of available-RAM-minus-4GB (13.1 GB) sounded
generous but was shared across the import stage's **29 workers**, leaving
~0.45 GB each. A previously-healthy `--import-only` then failed 48 furniture
marker NIF reads. Two things made this nasty to diagnose:

- The failures surfaced as a mix of `MemoryError` **and a misleading numpy
  `ImportError`** ("you should not try to import numpy from its source
  directory"). numpy misreports an allocation failure during import as a
  source-tree problem — it is not a `sys.path`/CWD bug, it is OOM.
- `furniture_model_info_job` catches broad `Exception`, so each failure became a
  per-file "failed to read" line and the stage **silently degraded** to 37/85
  markers while still exiting 0.

A cap safe for 29 workers must sit near total RAM, where it protects nothing the
OS would not. Hence: off by default, and orphan containment does not depend on
it. Verified with the cap off: 0 MemoryErrors, all 85 markers resolved.

**Why orphans were expensive:** `subprocess_flags.configure_multiprocessing()`
points `multiprocessing` at `pythonw.exe`, so leaked workers are console-less
and near-invisible in Task Manager. They kept the multi-GB export index resident
and held handles on `output/`, so the *next* run had less RAM and hit file
permission errors — which is what made a reboot look necessary. It never was:
`taskkill /F /IM pythonw.exe` reclaimed it.

### <a id="every-pool-is-contained"></a>Every pool is contained, whoever starts it

**Code:** `core/spawn_guard._contain`, `core/kill_job.py`, `tools/validate/pool_site/sitecustomize.py`.

Only `convert.py`, `gui.py` and `create_lod.py` made a job, so a pool in any other script had none: on 2026-12-27,
48 workers of scripts killed two days earlier still held 9.85 GB. The spawn guard now puts each worker, before it
reads its start-up data, in a kill-on-close job whose only handle its parent holds. Only workers are in that job, so
a test game the same script launched lives on. Importing `core.worker_budget` installs the guard, and `safe_run` puts
`pool_site` on `PYTHONPATH`, whose `sitecustomize` installs it in every Python it launches, one-off scripts included.

### Measured contracts (verified 2026-07-29, Win11 / Python 3.14)

- **A worker MUST close its own handle to the job after assigning itself.**
  `KILL_ON_JOB_CLOSE` fires only when the *last* handle closes. A worker holding
  one keeps the job — and every process in it — alive after the parent dies.
  Measured both ways: handle leaked → orphans survive a parent kill; handle
  closed → terminated immediately. This is the whole mechanism.
- **Job membership is inherited automatically.** A process spawned by a job
  member joins the same job, so `create_pool_job()` in `convert.py` covers all
  ~25 pool sites *and* the helper .exes (ffmpeg, hkxcmd, BSArch, LODGen) with no
  per-site changes. Verified with a pool that has no initializer at all. The
  explicit `join_pool_job()` calls in the initializers cover only the case of a
  worker whose parent chain was re-parented.
- **Nested jobs work.** GUI job → `convert.py` job → workers: killing the GUI
  still takes the entire tree down (Win8+ allows nesting).
- **`AssignProcessToJobObject` rejects the `GetCurrentProcess()` pseudo-handle**
  with ERROR_INVALID_HANDLE; a real handle from `OpenProcess` is required.
- **Handle argtypes must be pointer-sized.** ctypes defaults to `c_int`, which
  truncates handles on x64 — assignment then *reports success* against a garbage
  handle and silently contains nothing.
- The memory cap surfaces in a worker as a normal catchable `MemoryError`
  (measured: 960 MB allocated against a 1 GB cap), and the parent survives with
  the pool intact — not a `BrokenProcessPool`.

### BrokenProcessPool causes

It is always a symptom: a worker died without returning a result. Known causes
here, in the order worth checking:

1. **Orphan/kill timing** — fixed by the job object above.
2. **An initializer that raises.** An exception inside `initializer=` cannot be
   returned to the parent, so it surfaces as an opaque `BrokenProcessPool` with
   no traceback — and the worker's stderr is invisible when multiprocessing runs
   `pythonw.exe`. `asset_convert/ui/book_inam.py` and
   `import_main._precompute_navmeshes` both guard this by running the
   initializer once in the parent first.
3. **A C++ exception escaping a native extension** (verified 2026-07-29, this is
   what broke the Nehrim import). See the section below.
4. **RAM exhaustion.** Historically real (see the `navm_worker` docstring: a
   heavy worker module cost several GB of RSS per child), which is why that
   module is deliberately light.
5. **Commit exhaustion from the math library's thread buffers.** See below.

### <a id="one-blas-thread-per-process"></a>One math-library thread per process

**Code:** `core/__init__.py` (`limit_blas_threads`), also called by `tools/validate/safe_run.py`.

numpy and scipy each load their own OpenBLAS, and each copy reserves buffers for
every CPU thread when it is imported. Measured on a 32-thread PC
(`temp/import_cost.py`, private commit of one process):

| Import | Commit added |
|---|---|
| `numpy` | 743 MB |
| `scipy.linalg` (reached through `asset_convert.character.body_slots`) | 741 MB |
| everything a navmesh pool worker imports | 1,608 MB |
| the same with `OPENBLAS_NUM_THREADS=1` | 129 MB |

A pool of 31 workers therefore asked for about 50 GB of commit against a 66.7 GB
limit. The buffers are reserved, not touched, so Task Manager shows free RAM
while workers die with `MemoryError`, "The paging file is too small" on a DLL
load, or a `BrokenProcessPool`.

The limit costs nothing the converter uses. Every linear-algebra call in the
pipeline is a 3x3 or 4x4 matrix or a tall, thin fit; 180 character-conversion
tests ran in 60.36 s / 60.35 s with all threads and 60.38 s / 61.00 s with one.
The one operation that slows is a bulk point transform (200,000 points by a 3x3,
50 times: 0.047 s to 0.064 s). A large dense product does need the threads
(1500 x 1500: 0.015 s to 0.090 s) — nothing in the pipeline does one; a step
that ever does must lift the limit for itself.

The variable must be set before numpy is first imported in a process, and
workers inherit it from their parent, so it is set when the `core` package is
imported: `convert.py` and the GUI both import `core` before anything that
imports numpy. `setdefault` leaves a value the user exported alone.

### A native extension that aborts (Nehrim import, fixed 2026-07-29)

**Symptom.** `--import-only` on Nehrim died at "Generating 2929 navmeshes" with a
bare `BrokenProcessPool` and no traceback anywhere. It reproduced at **4**
workers as readily as 29 and failed after **0** results, which rules out memory
pressure and worker count — the giveaway that one specific job kills its worker.

**How to find the culprit fast.** Do not bisect the pool. Run the jobs
*in-process* in dispatch order, flushing each job's identity BEFORE the call
(`temp/navm_find_killer.py`); a hard crash then leaves the culprit as the last
line printed. That named `job[27]`, cell `011E4FEC`, and — because the abort
happened in-process — Python printed the C-level frame:
`corridor_grow.py:93 in grow_batch` → `_navgrow_native`.

**Root cause, in two layers.**

- *The data.* Nehrim ships REFRs with uninitialised placement floats: 17 records
  across 10 base objects carry `PosY = 8.936455989415117e+17` (with
  `PosX = 1.68e-36`), e.g. REFR `001E57C4` in cell `001E4FEC`. Oblivion.esm has
  **zero** such records, which is why only Nehrim hit this. These are real
  exported values, not an export bug.
- *The code.* `TriGrid::build` in `native/src/grow.cpp` buckets triangles into a
  **dense** `nx*ny` array sized from the soup's XY *extent*, with no upper bound.
  One outlier vertex put the extent at 8.9e17 units → 5.4e14 buckets → a
  **4-billion-GB** allocation. The `std::bad_alloc` was thrown inside
  `Py_BEGIN_ALLOW_THREADS` with **no `try`/`catch` anywhere in the extension**, so
  it reached `std::terminate()` and the worker died by `abort()` (exit code 3).

**Why it was invisible.** Three failures compounded:
- A C++ throw with the GIL released cannot become a Python error, so there was no
  traceback to return.
- `navm_worker.run_job` caught per-cell errors and `print`ed them — but workers
  run under `pythonw.exe`, where stdout goes nowhere.
- The parent only counted results, so it never reported which cells produced no
  navmesh.

**The fixes (all four are load-bearing).**
- `grow.cpp`: reject non-finite coordinates, bound the grid at `kMaxBuckets`
  (16M; a 4096-unit exterior cell is 33x33 = 1,089, the largest real interior
  measured 77x83), widen the CSR accumulator to 64-bit (`int acc` could overflow
  negative and then `(size_t)acc` allocated huge and wrote out of bounds), and
  wrap **both** entry points' GIL-released blocks in `try`/`catch` that stashes
  the message and raises it as a Python `ValueError` after reacquiring the GIL.
  The same unbounded-bucket pattern existed in `levels_at`'s strip grid and
  `NeighbourField::build` (sparse maps, so no dense allocation trips first — they
  just grow until memory runs out); both are now bounded too.
- `navmesh/world.py`: drop refs whose placement is not finite or exceeds
  `_MAX_PLACEMENT` (1e7, ~50x the whole map) before any geometry is placed. Also
  guarded in `pgrd_to_navm._collect_doors` and `navmesh/build.py`
  (`float()` happily parses `nan` and `8.9e17`). The ref itself still converts
  normally — only its navmesh collision is skipped, and it is nowhere near the
  pathgrid anyway.
- `navm_worker.run_job`: **return** the error instead of printing it, and
  `_precompute_navmeshes`: print the returned failures in the parent.

**That reporting change immediately paid for itself.** With failures finally
visible, the next run surfaced two cells that had been silently shipping with no
navmesh at all: `012217C1` and `01193F44`, both `IndexError` in
`corridor_union._storey_groups`. `group_polys` is built once from `out`, but an
unmatched door strip does `out.append([s])` — so the next door's
`group_polys[gi]` ran off the end. `group_polys` now grows in step (and is
refreshed when a group gains a strip, since its cached footprint goes stale).
Both cells now build (8 KB and 80 KB of navmesh).

**Result:** 2,929/2,929 navmeshes, 0 failures, and the full Nehrim import
completes — 26,865 records, 197 MB.

## Navmesh generation (learned 2026-07-25)
<a id="navmesh-generation"></a>

Corridor navmesh generation was **9.8x** faster after four fixes, all
**byte-identical output** (13 cells A/B'd on (verts, tris) hashes; large
interiors 11-14x, small cells 1.3-2.5x). Those measurements were taken on the
Python build with `tools/navmesh/perf.py`, deleted with the Python reference
([cell-baseline](tes5_import_navmesh.md#cell-baseline)); the build is now one
native call per cell, timed with `job_trace.py --no-cache`.

- **Never recompute a whole-mesh property inside a per-node loop.**
  `_merge_at_pathgrid_nodes` called `_tri_components` (full-mesh union-find) once
  per pathgrid node — 831 x ~4000 tris, ~60% of a large cell. It is only stale
  after an ACTUAL weld, and most nodes weld nothing, so memoise it and clear the
  memo only when a weld happens (61% -> 0.5% of build time).
- **All-pairs shapely predicates are the default hotspot.** `pa.intersects(pb)`
  over N ribbons was 7.4M scalar calls (~33%). `shapely.STRtree(polys)` +
  `tree.query(polys, predicate='intersects')` does the same box filter in bulk C.
  Same in `_same_surface_region`. **Sort the candidate pairs** — the union-find
  that consumes them must see the old nested-loop order or output shifts.
- **Memoise `_ribbon_polygon`** (pure function of the strip, called 379,250x for
  a few thousand strips; the invalid-outline buffer/union repair re-ran every
  time). Keyed on `id(strip)` while holding a reference to the strip, cleared per
  `build_union_mesh` so a worker converting thousands of cells cannot leak.
- **Set-membership beats rebuilding tuples in a loop:**
  `any((min(i,j),max(i,j)) in cset for j in sub)` over sub-sheet members was
  17.8M min/max calls; per-ribbon adjacency sets + `set.isdisjoint` replace it.
- **Batch scalar shapely into vectorised calls only where the work is Python
  overhead, not GEOS.** 9 grid samples per `_overlap_height_gap` built 274k
  `Point` objects; `shapely.points(list)` + `shapely.intersects` in one call won.
  But batching the pairwise `intersection`/`area` was **SLOWER** (17.0 -> 17.9s):
  GEOS clipping dominates and the bulk form materialises an intersection for
  every candidate instead of discarding most on a cheap area test. Measure.
- **C++ is NOT warranted here (measured).** After the above, 46% of remaining
  tottime is inside shapely/GEOS (robust boolean ops + triangulation) and only
  30% is our Python; a perfect union rewrite is Amdahl-capped at 5.3x and would
  mean reimplementing GEOS against a byte-exact output contract. `grow.cpp`
  (`_navgrow_native`) stays. `decimate.cpp`/`_navmesh_native` was DELETED — it
  served only spanmesh.
- **DELETED with the old generator:** `navmesh/voxel.py`, `region.py`,
  `spanmesh.py`, `native/src/decimate.cpp`, and their tests/fixtures in
  `tests/test_pgrd_navm.py` (which asserted collision-discovery rules the
  corridor model does not have — it derives the mesh from the pathgrid).
  Corridor geometry is verified against real cells by `tools/navmesh/check.py`,
  `navmesh_reach.py`, `navmesh_slope_check.py`.

### <a id="cache-keys-must-be-machine-independent"></a>Cache keys must be machine-independent (2026-08-09)

The navmesh geometry cache is now **published as a release asset**
([python_tools.md](../reference/python_tools.md#release--repo)), which
turned two long-standing properties of its key into bugs:

- **`os.stat().st_mtime` was in the tag.** `_navmesh_geom_cache` hashed
  `(size, mtime)` of `collision_cache.bin`. mtime is machine-local and is
  preserved by neither git nor a zip round-trip, so *every* downloader computed
  a different tag and the shared cache would have missed 100% of the time.
  Measured: shifting the mtime by **one second** changed the tag and orphaned
  all 8,217 Oblivion entries. **Never put mtime, an absolute path, a worker
  count, or anything else machine-local into a cache key** — hash the CONTENT.
  Content-hashing a 19 MB collision cache costs 10 ms, once.
- **Whole-file collision hashing made every entry share one fate.** One
  replaced mesh invalidated all ~8,200 entries. Collision now enters each
  cell's hash *per mesh* (`collision_extract.collision_digest`, memoised on
  load), so a user who swaps a few meshes only loses the cells that place them.
  Cost of the finer key, measured on a 400-REFR / 120-model cell:
  **0.083 ms → 0.122 ms per cell (+0.32 s across a full 8,228-cell import)** —
  against navmesh generation measured in minutes. Digesting all 6,080 meshes
  (74 MB of float arrays) is 39 ms once per process.

Measured on Nehrim.esm (2,929 cells, 29 workers), real `--import-only` runs:

| run | navmesh stage | cache hits | whole import |
|---|---|---|---|
| cold (tag changed, full regen) | **192.08 s** | 0 | 205.13 s |
| warm | **3.81 s** | 2,918 / 2,929 (99.6%) | 15.80 s |

**50x on the stage, 13x on the whole import**, and the ESM is identical
(180,578,463 bytes both ways, 27,014 records / 0 errors). The 11 non-hits are
cells whose geometry legitimately depends on something the entry does not
cache. Expect **one** full regeneration after any navmesh source change — that
is the tag doing its job, not a cache bug.

The collision cache is **byte-reproducible** across worker counts (verified:
identical bytes and identical content hash at `--workers 2` vs `6`), which is
what makes a shared cache viable at all — `ex.map` preserves input order and
`os.walk` is deterministic. If that ever changes, every downloader's hash
diverges and the published cache silently stops hitting.

Freshness is certified by `navmesh_geom_cache/CACHE_TAG`, written **only after
a failure-free generation pass** — never by `_navmesh_geom_cache` itself, or
merely *reading* the tag would stamp a stale cache as fresh. Comparison is
stamp-vs-tag, deliberately not mtime: a checkout or unzip rewrites mtimes and
would reject perfectly valid caches.

### <a id="many-core-pcs"></a>PCs with more than 64 threads

`ProcessPoolExecutor` raises `ValueError: max_workers must be <= 61` on Windows. `worker_count()` was the thread count
less 3, so every pool failed at 65 threads and more; five places counted `cpu_count() - 1` themselves, failed from 63
threads, and ignored the Workers setting a slow PC's owner had chosen. `cpu_total()` now stops at 61 and every pool of
the pipeline asks `worker_count()` (2026-12-26).

Small PCs: a flat 3 threads were left free, which gave a PC with 4 threads one worker, so nothing ran side by side.
Now a quarter of the threads stay free, 1 to 3: 4 threads run 3 workers, 6 run 5, 8 run 6, 12 and more as before.

### <a id="ansi-tools"></a>Tools that read ANSI paths

Measured 2026-12-26 with folders named in Cyrillic and Chinese on an English PC: ffmpeg, 7-Zip and the Papyrus compiler
work; hkxcmd and xWMAEncode get "????" and find nothing, so creatures, voices and music failed for a user whose name is
written in letters their Windows code page lacks (the temp folder holds the name too). `core/tool_paths.tool_temp` gives a
folder they can read: the temp folder, else its 8.3 name, else `ProgramData/TESRACT/temp`. hkxcmd's files are copied
through it only when their own path cannot be read or is too long; the voice, lip and music work folders and the MOPP
bridge's files are made in it.

## Measured throughput
<a id="measured-throughput"></a>

- Export: ~8s to parse 1.17M records from Oblivion.esm, ~36s total with write.
- Import: ~28K records from Oblivion.esm, 413 MB output.
- NIF conversion: 8032 source NIFs; 7380 v20 converted (91.9%), 650 v10/v4
  copied as-is.
