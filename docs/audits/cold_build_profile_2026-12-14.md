# Cold Oblivion.esm build after the native NIF core (2026-12-14)

**Code:** whole pipeline. Same method as [the 12-13 profile](cold_build_profile_2026-12-13.md):
`tools.validate.profile_convert` inside `py-spy record --subprocesses -r 25 -f raw` (2.57M samples), with
`TESRACT_DATA_ROOT` pointed at an empty sandbox (config copied, `chargenSource` Oblivion.esm, `xWMAEncode.exe`
copied in). Steps: export, meshes, speedtrees, creatures, import, sounds, scripts, then the BSA pack. 32
logical cores, 29 workers. LOD not included.

**Result: 1,493 s wall (24m 53s), 24,259 CPU-s** (was 2,412 s, 33,143 CPU-s: 1.62x wall). The CPU floor on 32
cores is now 758 s.

## Wall time by stage

| Stage | 12-13 | 12-14 | Parts (12-14) |
|---|---|---|---|
| Export + source settle | 64 s | 30 s | export 15 s, source settle 15 s |
| Meshes | 530 s | 139 s | NIF batch 72 s, hair 19 s, texture copy + repairs 32 s, book art 9 s, plans 4 s |
| SpeedTrees | 11 s | 8 s | |
| Creatures | 98 s | 68 s | 11.2 mean cores; goblin (59 body NIFs) and grummite finish last |
| Import | 687 s | 646 s | before navmesh 114 s, **navmesh 485 s**, LAND/CELL/WRLD/DIAL/write 46 s |
| Sounds | 788 s | 445 s | 48,393 voice lines 429 s (113 lines/s), music 3 s |
| Scripts | 79 s | 58 s | cross-ref 10 s, convert 32 s, compile 15 s |
| Pack | 145 s | 99 s | pack 74 s at ~4 cores, deleting 118,230 loose files 22 s |

## CPU by consumer

| Consumer | CPU-s | Share |
|---|---|---|
| Navmesh `_native_corridor_cell` (one native call per cell) | 9,937 | 41% |
| Voice tools (ffmpeg, LipGenerator, xWMAEncode; external, invisible to py-spy) | ~9,000 | 37% |
| Meshes stage (NIF, hair, textures) | 2,281 | 9% |
| Creatures | 760 | 3% |
| Worker start-up imports (spawn re-imports `convert.py`'s tree; 322 s under `tes4_export/morroblivion_companion`) | 407 | 2% |
| PyFFI runtime (`update_skin_partition` 217, `get_interchangeable_tri_shape` 99, expression eval 23) | 367 | 1.5% |
| PyFFI import (XML table build in each worker) | 136 | 0.6% |

## Navmesh (485 s of import)

| Step | Wall |
|---|---|
| Job preparation before generation | 12 s |
| Pass 1: 8,262 cells at ~32 cells/s | 256 s |
| Seeding wave 1: 5,597 cells (5,332 pathgrid cells built a second time) | 87 s |
| Seeding waves 2-25: 1,228 cells, then 503, 283, ... down to 1; each waits on a barrier | 69 s |
| Edge links | 11 s |
| Interior split | 8.5 s |
| `geom_cache.prune()`: serial unpickle of every cache file this run wrote; 0 dropped on a cold run | 52 s |

## Voice line cost (serial, 40 Oblivion lines of 5.7 s mean audio)

| Tool | ms / line |
|---|---|
| ffmpeg MP3 → two WAVs | 35 |
| LipGenerator (looping process) | 79 |
| xWMAEncode (one process per line) | 38 |

## Memory

Free physical memory reached 15 MB during the NIF batch (28.6 GB private across 133 processes) and 0.5 MB
during script conversion (21.9 GB, one process at 10.2 GB). A machine with less RAM than this one's 32 GB
pages or fails here.

## Side finding: 7 voice "errors" are empty source files

`generic_goodbye_0002b7ae_1`, `charactergen_lost/seen/unseen` and `mq05_unseen_00095894_1` fail on the voices
that ship them as 0 bytes (argonian m, imperial f, redguard m) or 209 bytes (half of one MP3 frame;
redguard m). The other voices' copies decode. Oblivion has no audio to play for them either; writing no file
keeps the line silent with subtitle timing, so the output is right and only the ERROR label is wrong.

## Rerun after the memory and voice work (2026-12-14, evening)

Same sandbox and steps, `tools.validate.profile_convert` alone (no py-spy): **1,223 s wall** (was 1,493 s; 2,412 s
on 12-13, 1.97x). Other sessions kept 2-13 cores busy at times, so stage times carry some noise.

| Stage | Wall (was) | Peak private, all processes (was) | Largest process (was) |
|---|---|---|---|
| Export | 28 s (30) | 7.6 GB (7.7) | 2.2 GB |
| Meshes, NIF batch | 91 s (97) | 11.9 GB in 129 processes (28.6 in 133) | 1.1 GB (1.4) |
| Meshes, textures | 33 s | 7.8 GB | 0.3 GB |
| SpeedTrees | 7 s (7) | 7.4 GB | 0.3 GB |
| Creatures | 64 s (68) | 8.7 GB (9.0) | 0.4 GB |
| Import | 581 s (646) | **12.1 GB** (17.3) | 9.9 GB (15.0) |
| Sounds | 280 s (445) | 2.9 GB (11.9) | 0.6 GB (10.4) |
| Scripts | 47 s (58) | 10.0 GB (21.9) | 1.7 GB (10.5) |
| Pack | 89 s (99) | 4.4 GB (14.5) | 0.6 GB (10.9) |

The run peaks at 12.1 GB, in the import (navmesh generation, the import process at 7.4-9.9 GB) and the NIF batch.
Navmesh first pass: 8,262 cells in 259 s.

## Rerun after LAND packing, light pool workers and the KF decode (2026-12-14, night)

Same sandbox and steps (`oblivion_cold5`): **1,129 s wall** (cold4 1,223 s; 2.14x the 2,412 s of 12-13). Changes:
LAND per-vertex keys packed at parse ([land-vertex-packing](../commentary/performance.md#land-vertex-packing)),
the thin `convert.py` entry and cut import edges ([thin-entry](../commentary/performance.md#thin-entry),
[worker-import-trees](../commentary/performance.md#worker-import-trees)), and the vectorized B-spline KF decode
([kf-decode](../commentary/asset_convert_animation.md#kf-decode)). The import's ESM and all 1,517 creature `.hkx`
files are byte-identical to the previous build.

| Stage | Wall (cold4) | Peak private, all processes (cold4) | Largest process (cold4) |
|---|---|---|---|
| Export | 17 s (28) | 3.6 GB (7.6) | 2.1 GB |
| Meshes | 120 s (125) | **11.8 GB** in 133 processes (11.9) | 1.0 GB |
| SpeedTrees | 7 s (7) | 5.0 GB (7.4) | 0.3 GB |
| Creatures | 28 s (64) | 8.5 GB (8.7) | 0.4 GB |
| Import | ~541 s (581) | 8.9 GB (12.1) | 8.5 GB (9.9) |
| Sounds | 281 s (280) | 2.9 GB (2.9) | 0.6 GB |
| Scripts | 48 s (47) | 7.5 GB (10.0) | 1.7 GB |
| Pack | 86 s (89) | 1.3 GB (4.4) | 0.6 GB |

Inside the import: the LAND conversion pool peaked at 8.2 GB (12.1), the script-plan pool at 7.2 GB (11.2), the
mesh-bounds pool at 5.6 GB (9.5); LAND conversion 2.6 s (6.1). Worker private memory after start-up: import-stage
35 MB, scripts 33 MB, collision 25 MB, sounds 8 MB (each ~110-120 MB before). The run's peak is now the NIF batch
alone: 31 workers that legitimately import scipy (skin replacement, equipment rig) at ~115 MB each, 75 MB of it
scipy, 53 MB of that `platform.machine()`'s WMI query (see worker-import-trees).

## Under 10 GB: no WMI and the hair bias (2026-12-14, late)

`core/no_wmi.skip_wmi()` ([no-wmi](../commentary/performance.md#no-wmi)) took the NIF batch peak from 11.3 to
9.7 GB (`oblivion_cold6`). That exposed the hair bake's last second: ~15 workers decoding the 4096x4096 argonian
diffuse at once, three whole copies each, 10.4-10.5 GB (reproduced standalone with `temp/land_pack/hair_run.py`).
Reading it in row runs and caching the bias per worker
([hair-texture-bias-memory](../commentary/asset_convert_armor.md#hair-texture-bias-memory)) took the standalone hair
bake from 10.4 to 7.5 GB; all 820 baked hair files are byte-identical to the shipped ones. With both, the mesh stage
peaks at **9.7 GB** (`oblivion_cold7`, stopped after its mesh stage). Every other stage was already lower in cold5
and cold6: import 8.9, creatures 8.5 (6.9 in cold6), scripts 7.5 GB. The cold build now peaks under 10 GB.

## Source lips, parallel archive writes, shared-layout records (2026-12-14, late night)

Measured per stage, not with a new cold run:

| Change | Measured | Result |
|---|---|---|
| Oblivion's own `.lip` converted, LipGenerator only for lines without one ([source-lip-conversion](../commentary/asset_convert_audio.md#source-lip-conversion)) | `--sounds-only`, all 48,386 lines made again | sounds stage **124 s** (cold6 281 s); 46,822 `.fuz` and 17 `.xwm` shipped, against 2,480 of 3,000 sampled lines lip-synced before; same 7 empty-source errors |
| Archives written at the same time ([parallel-archive-writes](../commentary/asset_convert_bsa.md#parallel-archive-writes)) | the 6 shipped archives rewritten from spans | 19.6-21.3 s one after another, 13.8 s at once; the rest of the cold pack's 72 s is first reads of fresh loose files |
| REFR/ACHR/ACRE parsed as `SharedRecord` ([shared-layout-records](../commentary/performance.md#shared-layout-records)) | whole Oblivion export parsed in one process | 2,170 MB of records as dicts, 1,706 MB shared (-464 MB); parse 9.3-9.8 s either way; the rebuilt ESM byte-identical; navmesh 8,245/8,262 geometry-cache hits (keys unchanged) |

In game: the Emperor's force-greet recorded head-on on instance 1 before and after
(`temp/oblivion_source_lips/proof/compare_face.png`); the mouth animates through every line with the converted
tracks, with rounded vowel shapes LipGenerator's tracks lacked.
