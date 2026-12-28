# Native NIF object model

**Code:** [asset_convert/nif/nifcore.py](../../asset_convert/nif/nifcore.py),
[asset_convert/nif/nifcore_data.py](../../asset_convert/nif/nifcore_data.py),
[asset_convert/nif/nif_schema.py](../../asset_convert/nif/nif_schema.py),
[asset_convert/nif/nif_schema_fixes.py](../../asset_convert/nif/nif_schema_fixes.py),
[native/src/nifcore/](../../native/src/nifcore/)

## Why

PyFFI builds one Python object per NIF field (a `BasicBase` holder for every
float of every vertex) and walks a generic XML attribute list in Python for
every read, write, size, link and hash. Profiling the cold Oblivion mesh stage
put about 60% of conversion time inside that object model.

## Design

- The field tables come from nif.xml (0.7.1.1, the copy PyFFI 2.2.3 shipped)
  through our own loader, `nif_schema.py`, with the layout fixes of
  `nif_schema_fixes.py` applied ([schema](#schema)); PyFFI is no longer a
  dependency.
- Each struct gets a class over the native `Struct` base; values live in C
  slots (one per unique attribute name, typed by the first declaration).
- Basic values are plain Python values (int, float, bool, bytes, block); arrays
  are a native `list` subclass holding those values or struct objects, with
  PyFFI's `update_size`/`deepcopy`/`_count1`/`_count2`/`_elementType` API.
- The helper methods (`get_transform`, `add_child`, ...) are our ports of
  PyFFI's ([ported helpers](#ported-helpers)), set on the classes they name.
- `Ptr` values are strong references (PyFFI used weak ones): a pointer to a
  block outside the written tree still writes as -1, as PyFFI's dead weakref did.
- Walks (links, strings, sizes, writes, hashes, node replacement) dispatch on the
  field's **declared** type: a `Ref` value is a block object, and treating it as
  an inline struct recursed into the referenced block (stack overflow on the
  first test). `deepcopy` keeps PyFFI's value-based dispatch on purpose: PyFFI
  deep-copies into an existing referenced block.

## Measured (2026-12-14)

- **Equivalence oracle** (PyFFI and native read the same file, every active field
  compared, both write): 0 field differences on 300
  Oblivion, 60 Morrowind (4.0.0.2), 60 Nehrim, 40 Fallout 3, 40 New Vegas
  meshes and 80 of our own Skyrim-format outputs. Pre-20.2 files write
  byte-identical to PyFFI. 20.2 files differ only in the header string-table
  order: unpatched PyFFI dedupes with `set()`, the native writer in first-use
  order; PyFFI re-reads every native write and re-writes it to its own bytes.
- **Speed in isolation:** read 11-46x, write 8-62x faster than PyFFI (Oblivion lowest).
- **Mesh conversion** (60-mesh Oblivion sample, seed 23, CPU time over two runs
  each): 16.9 s to 8.8 s, **1.92x**; all 60 outputs byte-identical to the PyFFI
  pipeline's. Namespace build at import: 0.04 s (PyFFI plus patches: 0.33 s).
- **What is left** (profile of that sample, ~14.8 s inside `convert_nif`):
  collision 8.6 s (CMS build 5.8 s, of which the MOPP bridge subprocess is 2.9 s
  over 34 spawns; clutter hull decomposition 2.5 s, nearly all in pure-Python
  `_hull_volume`), skin retargeting 2.5 s (PyFFI's `update_skin_partition` 1.4 s),
  `process_geometry` 1.9 s, parallax/spec-mask texture scans 1.2 s.
- **Full Oblivion `--meshes-only`** (8,991 NIFs, 29 workers, with the native mesh
  kernels and the MOPP bridge job loop, see
  [performance](performance.md#native-mesh-kernels)): NIF conversion 320 s to 69.5 s
  (4.6x), the same 8,989 converted and 2 skipped. The 53 meshes that log "missing
  from the nif tree" were converted with both pipelines: 50 are byte-identical (the
  native core logs that warning more often, because a `Ptr` to a block outside the
  tree is a strong reference where PyFFI's weak one had died; both write -1) and the
  other 3 differ only in the morph-clone UVs below. On the 60-mesh sample the only
  other difference is the skin-partition triangle order (vertex-cache ties).

### Morph clone UVs

<a id="morph-clone-uvs"></a>Morph emulation (`morphs.emulate_morphs`) clones a shape
per flipbook frame with `morphs.copy_block_fields`. Under PyFFI that copy left the
2-D `uv_sets` array zeroed (the copier swallows every exception), so every frame of
`obgatemini01.nif` (35 clones), `OblivionGate_Forming.NIF` (123) and
`explodingrootpod.nif` shipped with all-zero UVs; in game the gate's mounds render
flat grey. The native arrays copy them, and the same mounds show their rock texture
and red glow (A/B of the two conversions on the headless instance, 2026-12-14).
Guarded by `tests/test_morph_block_copy.py`.

### A dead mesh worker hangs the build

<a id="dead-worker-hangs-pool"></a>`nif_batch.batch_results` used a
`multiprocessing.Pool`. When a worker process died mid-task (the hull kernel's
uncaught C++ exception aborted one, `0xC0000409`), the pool silently started a
replacement and `imap_unordered` waited forever for the lost result: every worker
idle, the parent in `IMapIterator.next`, no error printed (found with `py-spy dump`
on the stalled 2026-12-14 build). It now runs on `spawn_guard.init_once_pool`, a
`ProcessPoolExecutor`: a feeder thread submits what the `MemoryGate` releases (the
gate may block, so it cannot run on the consuming thread) and the results are read
as they finish, so a dead worker raises `BrokenProcessPool` within about a second
(a 4-worker, 40-task batch whose task 7 calls `os._exit`: hung 60 s before, raised
in 1.2 s after). Guarded by `tests/test_nif_batch_pool.py`.

## Schema

<a id="schema"></a>`nif_schema.load()` reads nif.xml into classes with PyFFI's
table attributes (`_attrs`, `_attribute_list`, `_has_links`, ...), and
`nif_schema_fixes.apply()` edits them ([schema layout fixes](asset_convert_nif.md#schema-layout-fixes)).
Measured when PyFFI was removed (2026-12-14): every table handed to the native
core (88 basics, 554 structs: every field's type, template, arg, arrays,
conditions, versions and default) is identical to the one built from PyFFI's
patched classes, apart from PyFFI's duplicate entries for its customized classes
and the printed text of type-test expressions. Condition and array-size expressions (`nif_expression.py`) are parsed
into the same `_left` / `_op` / `_right` tree PyFFI 2.2.3 built, quirks
included, because the native core compiles that tree and the parse order
decides operator precedence (it splits at the first operator outside brackets,
left to right, with no precedence rules), and the layout fixes are written
against that reading.

### Ported helpers

<a id="ported-helpers"></a>The PyFFI helper methods our code calls are ported into
our own modules (PyFFI is BSD; its notice is kept in
`asset_convert/nif/PYFFI_LICENSE.rst`). The set was found by scanning our code
for every member name PyFFI rebound, plus everything those members call: 143
members on 33 classes, including the operator methods (`*`, `-`, `/`, `==` on
the vector and matrix structs), which a name scan cannot see.
`nif_math.py` covers the vector and matrix structs with one field table per
type. Its arithmetic matches PyFFI's exactly: sums add left to right in PyFFI's
term order (never `sum()`, which has used compensated summation since Python
3.12), and only a Python `float` or `int` counts as a scalar.
The rest are in `nif_scene.py` (tree search, children, controllers, extra data,
transforms, string palettes, B-spline channels), `nif_geometry.py` (triangles
and strips, `float_to_int`, vertex hashes, bounds, dismember partitions, skin
validation) and `nif_skin_partition.py` (`update_skin_partition`: PyFFI's set
order and weight sums, vertex-cache order from `_meshkit_native`, never strips).
Each module's `HELPERS` table names the struct each function lands on.

Measured against PyFFI on 2026-12-14: 45,000 math calls with 0 mismatches; 60
skinned Nehrim meshes (255 shapes) with identical helper output; a full Oblivion
`--meshes-only` (8,989 meshes) gave 12,412 identical files and 87 that differ,
all in tangent space: 86 now store the [fallback frame](#vectorised-tangent-space)
PyFFI left as zeros, and `se01waitingroomwalls.nif` clears the tangent flag on
shapes with no normals (no tangent bytes are written either way, because nif.xml
writes tangents only with normals).

Per game, 400 seeded meshes each (`tools/nif/nif_perf.py`, one process, PyFFI-backed
build loaded for the old side), 2026-12-14:

| Plugin | Old s | New s | Speedup | Differ | All tangent fallback |
|---|---|---|---|---|---|
| Oblivion.esm | 38.5 / 35.5 | 32.3 / 32.5 | 1.14x | 2 | yes |
| FalloutNV.esm | 47.6 / 41.6 | 40.3 / 40.3 | 1.11x | 25 | yes |
| Fallout3.esm | 25.8 / 24.6 | 23.2 / 23.2 | 1.09x | 34 | 33; `furnituremarker03.nif` also keeps one authored normal PyFFI moved by 1 ULP |
| Morrowind.esm | 21.3 / 19.4 | 17.3 / 16.9 | 1.19x | 1 | yes |

Namespace setup per process drops from 0.29 s to 0.15 s. In game (headless
instance), four Oblivion and four FalloutNV changed meshes render the same with
the old and new files.

## Behavior patches

<a id="behavior-patches"></a>Layout fixes that edit the attribute tables live
in `nif_schema_fixes.py`. Fixes that replace a whole `read`/`write`/`get_size`
(or a helper such as `update_tangent_space`) live in `nif_behavior_patches.py`
and `nif_tangent_space.py`, installed by `apply_behavior_patches(NifFormat)` once
the namespace is built.

### Skyrim NiPSysData layout

<a id="skyrim-nipsysdata-layout"></a>PyFFI's NiPSysData layout is wrong for
Skyrim (it lacks Material CRC, Consistency Flags, Additional Data, Has Texture
Indices and Aspect Flags), so a Skyrim NIF reads and writes a hand-rolled 70-byte
`#BS202#` prefix with an empty particle pool (Skyrim generates particles from
BS Max Vertices at runtime). Values that are not copied from the block:

- BS Max Vertices: the larger of `num_vertices` and `bs_max_vertices`, at least 75.
- Has Vertex Colors 1 (810/837 vanilla blocks), Has Radii 1 (837/837).
- Additional Data -1 (837/837 vanilla); 0 would reference block 0, the root node.
- Has Texture Indices **must** be 0 when Num Subtexture Offsets is 0: the engine
  picks an atlas frame with `rand % count`, an integer divide by zero in the
  emitter update. No vanilla block pairs 1 with a count of 0 (atlas blocks have
  1..128).
- The Additional Data ref is pushed on the link stack when reading, so link
  fixing stays aligned.

<a id="particle-texture-windows"></a>**Texture windows and rotation are the source's
own.** Fallout cuts a particle texture into a sheet: NiPSysData lists one
(x, width, y, height) window per picture ("UV Quadrants" in our nif.xml,
"Subtexture Offsets" in the newer ones), and each particle draws one of them.
Skyrim's array has the same layout. Until 2026-12-26 the rebuilt block dropped it,
so every particle drew the whole sheet: a severed limb sprayed little grids of
eight drops. 479 of the 925 particle systems in New Vegas's effect, gore,
projectile and weapon meshes have windows; Oblivion has none.

Has Rotation Angles is copied too, and Has Rotation Speeds follows it. The engine
keeps a particle's spin in those arrays, so without the flags NiPSysRotationModifier
does nothing. Vanilla sets both exactly when the system has that modifier (192 of
192 with it, 0 of 109 without), and the source games author the first the same way
(948 of 948 with, 0 of 184 without). Until 2026-12-26 both were always 0.

### Old blend interpolators

<a id="old-blend-interpolators"></a>10.1.0.104-10.1.0.107 blend interpolators
store the full runtime blend array: ArraySize (u16), ArrayGrowBy (u16), Items
{ref, f, f, i32, f} x ArraySize, ManagerControlled (u8), WeightThreshold (f),
OnlyUseHighestWeight (u8), InterpCount (u16), SingleIndex (u16), HighPriority
(i32), NextHighPriority (i32), then each subclass's value snapshot: Transform 35
bytes (translation 3f, quaternion 4f, scale 1f, 3 valid flags), Point3 12, Float
4, Bool 1 (byte-verified on `scampswitch01.nif`: each block ends at the next
block's zero tag). PyFFI knows only the 10.1.0.112+ layout, so every following
block misparsed. The old state is skipped and the attributes keep their
defaults (Skyrim output writes a fresh blend state). The item refs are not
pushed on the link stack: the class has no Ref attributes to pop them.

### Vectorised tangent space

<a id="vectorised-tangent-space"></a>PyFFI's `update_tangent_space` loops per
vertex in Python. The numpy version accumulates per-triangle s/t directions
onto vertices merged by quantised position and normal (PyFFI's `float_to_int`:
round half away from zero, NaN to 0), then orthogonalizes each pair against
its normal by per-vertex Gram-Schmidt. PyFFI's fallbacks are reproduced: a zero
or non-finite normal becomes (0, 1, 0); a degenerate pair becomes
bin = x cross n (y cross n if that is zero), tan = n cross bin. PyFFI computed
that pair but never stored it (it rebound a local), so a degenerate vertex
kept its partial vectors (zeros where no usable triangle reaches it); here it
gets the pair, now also in a shape with no usable triangle at all, which used
to run PyFFI's method. Data without UV sets gets its extra vector flags cleared,
and data without normals or vertices is left alone (PyFFI's normal array kept its
length without normals, so it computed a frame and set the flag, though nothing
was written).
