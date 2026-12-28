# Import speed and memory since 12-14 (2026-12-28)

**Code:** `tes5_import/`, `asset_convert/sources/`. Read from the 200 run logs of 2026-12-28, then a py-spy profile of
the record import (navmesh generation left out) of Oblivion.esm, FalloutNV.esm and Anchorage.esm. Baseline:
[the 12-14 profile](cold_build_profile_2026-12-14.md).

## Against 12-14

| Oblivion import | 12-14 | 12-28 |
|---|---|---|
| Before navmesh | 114 s | 88 s |
| After navmesh, to the written plugin | 46 s | ~100 s, 53 s of it the ambient conversations (new 12-27) |
| Faces (new 12-26) | none | ~125 s |
| Peak private memory, all processes | 8.9 GB | 8.7 GB |

The 12-28 logs are imports with a filled navmesh cache, so navmesh time is not comparable and was not judged.

## Fixed

| Cost | Cause | Fix |
|---|---|---|
| New Vegas 21 s, Anchorage 6 s | Scope pictures drawn one after another | One worker process each |
| Anchorage 17.6 s | `MasterExport.of` looked up each of 1.35M records by key on every call | [The index holds the records](../commentary/performance.md#master-signature-index) |
| New Vegas 13.1 s, Oblivion 5.1 s | Every folder listing tested every source file's name | [Sorted keys](../commentary/performance.md#listing-a-source-folder) |
| New Vegas 8.3 s, Oblivion 5.0 s | `_emit_conversation_topics` grew one `bytes` by `+=` | Joined once |
| Oblivion 5.0 s | `package_texts` named every reference; no Oblivion package asks for one | Only the names asked for |
| Oblivion ~12 s | Ambient conversations | [Second pass](../commentary/tes5_import_ambient_conversations.md#speed-and-a-stable-result) |
| Not measured alone | The furniture marker scan unpacked whole meshes to read 8 KB | `output_files.read_head` |

Same plugin (sha256) before and after for Oblivion.esm, by replay and by a real import, and for Anchorage.esm. New Vegas
differed in the letter case of four gore statics, a coin toss older than this work: `write_falloutnv_sidecars` sorted a
set by lowercase name, so two spellings of one model tied and Python's hash seed chose. The spelling now breaks the tie.

## Left

- Faces: ~100-125 s an import, a third of it before the first skins are done.
- Ambient conversations: ~35-45 s on one core.
- Master loading: 10-20 s for each Fallout 3 DLC, whose seven to nine masters hold 1.35M records.
- `EarCover` (New Vegas): 9.5 s of ray tests on one core.
