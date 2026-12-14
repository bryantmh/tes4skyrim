# Cold Oblivion.esm build: where the 40 minutes go (2026-12-13)

**Code:** whole pipeline. Measured with `tools.validate.profile_convert` (per-section wall, CPU seconds and
busy cores) wrapped in `py-spy record --subprocesses --nonblocking -r 25 -f raw` (3.1M samples, every Python
process). A truly cold build: `TESRACT_DATA_ROOT` pointed at an empty sandbox (`temp/perf_cold/`, config copied
with `chargenSource` set to Oblivion.esm, `xWMAEncode.exe` copied in), so export, BSA extraction, navmesh
geometry cache, collision/bounds caches, voice and music all started empty. 32 logical cores, 29 workers.
Steps: export, meshes, speedtrees, creatures, import, sounds, scripts, then the automatic BSA pack. LOD not
included (separate `create_lod.py`).

**Result: 2,412 s wall (40m 12s), 33,143 CPU-s.** Same plugin warm (caches full): 22m 23s.

## Wall time by stage

| Stage | Wall | CPU-s | Mean cores | Biggest parts |
|---|---|---|---|---|
| Export + source index | 64 s | 306 | 4.8 | export 16 s; source settle 47 s (`texture_closure` 27 s serial) |
| NIF meshes | 266 s | (in meshes) | ~20 | ~60 s tail at 7-14 cores: jobs run alphabetically, `oblivion\` architecture last |
| Hair | 117 s | (in meshes) | 26-32 | `head_fit._signed_clearance` / `_closest_point_on_triangles`: 2,554 CPU-s, brute force |
| Texture copy + repair | 147 s | 105 | 0.5-0.8 | serial per-file I/O on freshly written files (below) |
| SpeedTrees | 11 s | 161 | 15.1 | |
| Creatures | 98 s | 1,049 | 10.7 | tail: horse +27 s, grummite +15 s finish last |
| Import | 687 s | 11,210 | 16.3 | navmesh 472 s; pre-scans 85 s; WRLD 49 s; LAND 25 s; parse 20 s |
| Sounds | 788 s | 12,005 | 15.2 | 48,393 voice lines 560 s; scratch `rmtree` 185 s serial; LipGenerator setup 22 s |
| Scripts | 79 s | 194 | 2.4 | pool spawn 35 s (main process pickling); compile 14 s; voice durations 13 s |
| Pack | 145 s | 360 | 2.5 | pack 87 s; deleting 118,224 loose files (15.2 GB) 56 s |

**Scheduling ceiling:** 33,143 CPU-s on 32 logical cores is 1,036 s, so reordering and overlapping alone can at
most reach ~2.3x. Anything beyond ~2x must remove work from the three CPU consumers: sounds (36% of CPU, external
tools), import (34%, mostly native navmesh), meshes (23%).

## Navmesh (472 s of import)

- Pass 1: 8,262 cells in 268 s at a steady ~31 cells/s (no straggler tail); `_native_corridor_cell` is
  10,231 CPU-s, 42% of all Python-visible CPU. It is one native call, so py-spy cannot see inside it.
- Seeding waves: 25 synchronous waves, 87 s for wave 1 alone. Wave 1 rebuilds **5,332 pathgrid cells a second
  time** (regrow with edge seeds); later waves are small (21-283 cells) but each waits on a global barrier.
- Edge links 17.3 s, interior split 8.6 s, 20 s of job preparation before generation starts.

## Serial waste found (main-process samples)

| Where | Cost | Cause |
|---|---|---|
| `audio_converter._run_conversion_jobs` → `shutil.rmtree(scratch)` | 185 s | deleting ~48k MP3s unpacked from the BSA only so ffmpeg can read a path |
| `worldmap_clouds.generate_cloud_bank` → `read_nif` → `sse_to_le` | 39.5 s | the same vanilla source cloud NIF read and SSE→LE converted once per worldspace (84 times), before each worldspace's own rescale/flatten; converting the source once and reshaping a copy per worldspace keeps every deck's shape |
| `ProcessPoolExecutor._spawn_process` → `spawn_guard.guarded_dump` | 59 s | initializer payload pickled once per worker: scripts 34.7 s, LAND 18.8 s, book INAM 6.3 s |
| `bsa_pack.drop_loose` | 56 s | serial unlink of 118,224 packed loose files |
| texture repair passes (`luminance_textures.run` etc.) | ~110 s | each pass walks and reopens 20,907 just-written DDS files one at a time |
| worker start-up imports | ~424 CPU-s | spawn re-imports `convert.py`'s whole tree in every worker (`tes4_export/morroblivion_*` ~360 CPU-s) |

Small-file I/O on this drive (`temp/perf_cold/io_bench.py`, 4,000 files of 128 KB): reading the 128-byte header
of a **freshly written** file costs 3.0 ms serial (12.12 s) vs 0.29 ms with 16 threads (1.14 s, 10.6x); writes
1.42 s vs 0.48 s; deletes 0.59 s vs 0.26 s. The first open after a write is the expensive one (consistent with
antivirus scanning on open), and it parallelizes.

## Voice line cost (per line, serial, 12 Oblivion lines)

| Tool | ms / line |
|---|---|
| ffmpeg MP3 → WAV | 47 (24-26 of it is process start-up) |
| LipGenerator | 232 = **~164 fixed start-up** + 7.4 per second of audio |
| xWMAEncode | 53 |

Three process launches per line, 48,393 lines. LipGenerator's fixed start-up alone is ~2.2 CPU-hours per
Oblivion build. Follow-up 2026-12-14: the "fixed start-up" is ~28 ms process start, ~70 ms of a `Sleep(100)`
thread join (wall, no CPU) and ~40 ms of libresample setup; one looping process per worker made the voice
stage 16% faster
([lipgenerator-job-loop](../commentary/asset_convert_audio.md#lipgenerator-job-loop)).

## Side finding, not investigated

The cold run's "Resting items plan" counted 4,895 fixture models; the warm run of the same code earlier that day
counted 5,240. Either the input differs between a cold and a warm build or a cache changes the result.
