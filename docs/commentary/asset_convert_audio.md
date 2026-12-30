# asset_convert/audio/audio_converter.py - sound and music

**Code:** `asset_convert/audio/audio_converter.py`, `asset_convert/audio/music_convert.py`, `asset_convert/audio/door_sounds.py`, `asset_convert/audio/morrowind_voice.py`

## Morrowind barks
<a id="morrowind-barks"></a>

Morrowind is barely voiced, and every line it DOES voice is a bark: 8,549 INFOs
over Morrowind.esm + Tamriel Rebuilt + Tamriel Data, all of topic type `Voice`,
naming 6,152 distinct files (~118 MB). All 8,549 carry response text, so every
one can have a lip track.

The only difference from the Oblivion layout is the FILENAME. Morrowind names
its audio outright (`Vo\d\m\Hlo_DM008.mp3`) while `organize_voice_files` matches
`<prefix>_<infoFID>_<n>.<ext>` under `sound/Voice/<plugin>/<Race>/<Gender>/`. So
`morrowind_voice.bark_aliases` points each referenced file into that layout
under its INFO FormID (a `_ALIASES.txt` row; nothing is copied), and the ordinary pipeline supplies lip, xWMA and fuz
unchanged.

A bark names its file by STEM, not extension: a record or script may say `.wav`
where the tree ships `.mp3`, and Morrowind resolves either way. Measured over
the 87 scripted `Say` targets: 39 match exactly, 48 only once the extension is
ignored, none are missing.

A scripted `Say` line names no race, so it is staged in a neutral bucket
(`Imperial/M`) and the importer's voicemap sends it to the voice-type folder of
each authored speaker. A line spoken by something with no mouth is pointed at under
`sound/` by `say_aliases`, keeping the SOURCE's extension under the name
the script wrote, so the sound stage transcodes an `.mp3` a script called
`.wav`. See [scripted Say](morrowind_runtime.md#scripted-say).

## Contents

- [The core fact: no record names a music file](#core-fact-no-record-names)
- [Scoping: per plugin, not per worldspace](#scoping-per-plugin-not-per)
- [Format: xWMA, not PCM](#format-xwma-not-pcm)
- [Bitrate: native rates only, scaled to the source](#bitrate-native-rates-only-scaled)
- [Record structure](#record-structure)
- [The manifest is built by whichever stage needs it first](#manifest-built-whichever-stage-needs)
- [🛑 Exterior music comes from REGN.RDMO, not WRLD.ZNAM](#exterior-music-comes-from-regnrdmo)
- [Reading the playing music](#reading-the-playing-music)
- [Group order](#group-order)
- [Script revival](#script-revival)
- [The one authored value](#one-authored-value)
- [Verified output](#section)
- [Running the extract stage for a standalone conversion](#running-extract-stage-standalone-conversion)

Implemented 2026-08-25. Built and verified on Oblivion.esm and Nehrim.esm.

## The core fact: no record names a music file
<a id="core-fact-no-record-names"></a>

TES4 has **no music records at all**. Oblivion's engine scans
`Data\Music\<Category>\` and shuffles whatever it finds; the plugin carries only
a 3-value enum (xEdit `wbMusicEnum`):

| value | meaning |
|---|---|
| 0 | Default |
| 1 | Public |
| 2 | Dungeon |

stored in `CELL.XCMT` (U8) and `WRLD.SNAM` (U32).

**So the FOLDER is the authored unit of meaning**, and a
"only extract files the plugin references" filter is wrong here. Measured:

| | referenced music paths | files on disk |
|---|---|---|
| Oblivion.esm | **0** | 32 |
| Nehrim.esm | 35 (all from SCPT/SOUN) | 76 |

For Nehrim, **49 of 76 files (64%) are referenced by no record** — all of
`Battle/` and `Public/`, most of `Explore/` and `Dungeon/`. Those are exactly
the files the engine's folder-scan uses. A reference filter would ship 0 files
for Oblivion and silence every town and fight in Nehrim.

Conversely **8 of Nehrim's 35 references do not exist on disk**
(`bardemusik01.wav`, `music\nehrim\theme_03.mp3`, `theme_06_part01/02.mp3`,
`schandmaulbacktrack.mp3`, `event_chase01.mp3`, and the `specialevent_05.mp3`
typo — a missing path separator). The reference list is not even a reliable
subset; those call sites keep an inert marker.

## Scoping: per plugin, not per worldspace
<a id="scoping-per-plugin-not-per"></a>

Output goes to `Music\tes4\<plugin>\<Category>\`. This is load-bearing:
Oblivion and Nehrim **both** ship `Explore/`, `Dungeon/`, `Public/`, `Battle/`
and `Special/`, so a shared `Music\Explore\` would have one overwrite the other.

Per-*worldspace* scoping was considered and rejected — there is no authored
source for it. Nehrim's 23 worldspaces with `SNAM` carry only the same 3-value
enum (18 Dungeon + 5 Public); `MQ08SanktumWorld` and `CubeWorldspace` both just
say `music=2`. Vanilla Skyrim agrees: **9 distinct MUSC across 27 worldspaces**,
with `MUSDungeonCave` reused 8× and `MUSTownTest` 6×.

Loose music is ingested **only for masterless plugins**
(`bsa_extract._is_masterless`, which delegates to `terrain_lod._master_names`).
Nehrim's `Data\` holds five plugins (Nehrim.esm, ORN.esp, Translation.esp, …)
beside one `Music\` tree; without the gate every dependent ESP would re-ship
329 MB.

## Format: xWMA, not PCM
<a id="format-xwma-not-pcm"></a>

Vanilla SSE ships loose music as `RIFF/XWMA, wFormatTag=0x161, 44.1 kHz stereo`.
All 240 vanilla `MUST.ANAM` strings say `.wav`, but `.xwm` loads too and we
write `.xwm` in the ANAM so no extension substitution is assumed.

Encoding is **stereo** — `audio_converter.convert_file_to_xwm` downmixes to mono,
which is right for dialogue and wrong for a soundtrack, hence the separate
`music_convert.convert_music_file`.

## Bitrate: native rates only, scaled to the source
<a id="bitrate-native-rates-only-scaled"></a>

🛑 **xWMAEncode accepts only 20000, 32000, 48000, 64000, 96000, 160000, 192000.**
Anything else fails outright with `XWMA_E_UNSUPPORTED_BITRATE` — 128000 looks
natural and is not selectable.

🛑 **Of those, only a subset is NATIVE per (sample rate, channels).** From
xWMAEncode's own usage text:

```
44100Hz mono:   32000, 48000
44100Hz stereo: 32000, 48000, 96000, 192000
48000Hz stereo: 48000, 64000, 96000, 160000, 192000

"Other combinations are supported by resampling the source data
 and/or using a bitrate of 48kbps as a fallback"
```

**64000 and 160000 are NOT native at 44.1 kHz.** Asking for either silently
resamples the output to 48 kHz. Verified by reading the `fmt` chunk of the
result rather than trusting the request:

| asked | actual | sample rate | size | |
|---|---|---|---|---|
| 48000 | 48 | 44100 | 0.68 MB | native |
| 96000 | 96 | 44100 | 1.35 MB | native |
| **160000** | 160 | **48000** | 2.25 MB | **RESAMPLED** |
| 192000 | 192 | 44100 | 2.69 MB | native |

We normalize every source to 44.1 kHz stereo before encoding, so only the
`44100Hz stereo` row applies. `pick_bitrate()` never returns anything outside
`NATIVE_44K_STEREO` / `NATIVE_44K_MONO`.

### Why the target tracks the source

Re-encoding lossy→lossy compounds artifacts: spending 192k on a 128k mp3
preserves that mp3's existing damage more faithfully without recovering
anything. Measured SNR of the decoded xWMA against the source PCM:

| source | @32k | @48k | @96k | @192k |
|---|---|---|---|---|
| 128 kb/s | 12.96 | 14.37 | **20.92** | 29.50 |
| 192 kb/s | 12.75 | 14.51 | **26.77** | 33.88 |
| 320 kb/s | 15.26 | 19.25 | **25.62** | 31.50 |

The 128k source at 96k (20.92 dB) is worse than the 320k source at the same
96k (25.62 dB) — the ceiling is the SOURCE, so the ladder scales with it:

| source kb/s | target |
|---|---|
| ≤ 64 | 32000 |
| ≤ 128 | 48000 |
| ≤ 224 | 96000 |
| > 224 | 192000 |

Mono clamps to `NATIVE_44K_MONO` (tops out at 48000).

For calibration, **vanilla Skyrim ships ALL its music at 48 kb/s** 44.1 kHz
stereo — measured on `mus_combat_01.xwm` / `mus_dungeon_01.xwm` in
`Skyrim - Sounds.bsa` and all 49 loose AE soundtrack files. Even the bottom
rung here is vanilla parity; the top is 4×.

### Measured source spread and result

| source kb/s | Nehrim | Oblivion | → target |
|---|---|---|---|
| 64 (mono) | 1 | — | 32k |
| 112–128 | 16 | 1 | 48k |
| 160–192 | 2 | 29 | 96k |
| 320 | 57 | 2 | 192k |

| plugin | source mp3 | output xwm |
|---|---|---|
| Nehrim.esm | 328.6 MB | **194 MB** |
| Oblivion.esm | 103.6 MB | **53 MB** |

All 108 output files verified at 44.1 kHz — none resampled.

## Record structure
<a id="record-structure"></a>

Per `wbDefinitionsTES5.pas` and a real Skyrim.esm dump (258 MUST / 50 MUSC):

```
MUSC: EDID, FNAM flags(u32), PNAM {Priority u16, Ducking u16}, WNAM fade(f32),
      TNAM array of MUST FormIDs
MUST: EDID, CNAM track type(u32), FLTV duration(f32), DNAM fade-out(f32),
      ANAM track filename
```

`CNAM` values are **hashes, not an ordinal enum** — writing 0/1/2 gives a track
the engine ignores:

| constant | value | vanilla count |
|---|---|---|
| Single Track | `0x6ED7E048` | 240 |
| Palette | `0x23F678C3` | 13 |
| Silent Track | `0xA1A9C4D5` | 5 |

Vanilla census drove what we omit: only **1** record carries `LNAM` loop data,
so that is left out rather than invented. 210 of 240 `ANAM`s start with a
leading backslash; we follow the majority.

🛑 **`FNAM` cue points are NOT optional for combat tracks.** They were
originally omitted with `LNAM`/`BNAM`, and the result was that combat music
stopped playing entirely — *including Skyrim's own*, because our Battle MUSC
and vanilla `MUSCombat` are both found by the engine scanning for the combat
flag signature (neither is referenced by any record: our Battle FormID appears
exactly **once** in the ESM, its own header). Ours was selected, could not
play, and displaced theirs.

All **10** vanilla MUST carrying `FNAM` are combat tracks; no ambient track has
any. Per the CK wiki (*Music Track*, "Choose Finale") the engine crossfades
"from one of the Cue Points directly into the Finale track when combat ends
before the completion of a Combat track" — the cues are how a combat track both
enters and leaves.

Measured vanilla shape, over all 10:

| | range |
|---|---|
| cue count | 12–20 |
| gap | 3.74–8.00 s |
| layout | evenly spaced, first cue ≈ one gap in, last ≈ one gap before the end |

The gap is that track's musical **bar length**, which TES4 gives no way to read,
so `combat_cue_points()` tiles the measured duration at ≈6 s (vanilla's mean),
clamped to vanilla's 12–20 count. Every Oblivion battle track lands inside the
measured ranges (12–20 cues, gaps 4.75–6.10 s).

`BNAM` is still omitted — Oblivion's `Battle\` folder ships 8 tracks and **no
finale file**, so there is nothing authored to point at. With no `BNAM` the
engine exits on a cue point instead of crossfading into a finale. Neither
subrecord is `SetRequired` in xEdit.

Per-category MUST shape, matching vanilla:

| category | shape |
|---|---|
| Battle | `EDID CNAM ANAM FNAM` |
| Explore / Public / Dungeon | `EDID CNAM ANAM` |
| silence | `EDID CNAM FLTV` |

🛑 **A MUST carries exactly the subrecords its track TYPE takes — no more.**
Censused over all 258 vanilla MUST in `references/Skyrim.esm/MUST.txt`:

| CNAM type | count | shape | FLTV | DNAM |
|---|---|---|---|---|
| Single Track | 240 | `EDID CNAM ANAM` (203 exactly this) | **0/240** | **0/240** |
| Silent | 5 | `EDID CNAM FLTV` | 5/5 | 0/5 |
| Palette | 13 | `EDID CNAM FLTV DNAM` | 13/13 | 13/13 |

`FLTV` is the duration of a track with **no file to measure**; a Single Track
names a file in `ANAM` and the engine reads the length from it. `DNAM` is the
**Palette** fade-out — CK wiki, *Music Track*: "when the duration of the Palette
has been reached, the Palette will be faded out over this value in seconds."

**Neither belongs on a single track.** Emitting `DNAM` without `FLTV` makes a
combination that occurs in **no** vanilla record, and the track goes silent —
which in practice means every exterior worldspace loses its music, because the
45 unauthored worlds all fall through to `Explore`. Confirmed in game.

Only the one silent track per plugin needs an ffmpeg probe (Oblivion 300 s,
Nehrim 230 s).

### Silence tracks

A stem containing `silence` becomes a Silent Track (no `ANAM`). Both games
author one: Nehrim's `Special\Silence.mp3`, and — at the music **root** with no
category folder — Oblivion's `5min-silence.mp3` (300 s). A root-level file is
given one-shot `special` treatment rather than joining `Explore`'s rotation,
where it would play as five minutes of dead air.

## The manifest is built by whichever stage needs it first
<a id="manifest-built-whichever-stage-needs"></a>

Music rides the **sound** stage (phase 7) but the records are built by the
**import** stage (phase 6) — so on a plugin's first conversion the manifest did
not exist yet, `load_music_manifest` returned `{}`, and the ESM shipped with
**zero MUST/MUSC and no `XCMO`/`ZNAM`** while the `.xwm` files converted
normally. Music was simply absent in game until the plugin was converted a
second time, which is why it reproduced for some users and not others.
(Shipped in 0.618, the first release with music at all.)

Everything the importer reads — `source_rel`, `category`, `stem`, `game_path` —
comes from the **directory walk alone**, so `music_convert.scan_music` writes a
complete manifest with no ffmpeg, no xWMAEncode and no subprocess.
`load_music_manifest` calls it when the file is absent, and the records no
longer depend on stage order at all. `duration`, `bitrate` and `source_kbps`
are encode-side only; the sole exception is the silent track's duration, which
is the one value `scan_music` probes (1 file per plugin, not 76).

Verified: a first-ever import now builds Oblivion 32 MUST / 9 MUSC and Nehrim
76 / 34 — matching the table below, where it previously built none. FormIDs are
unchanged (`derive_formid` keys on `source_rel` / category, neither of which
moved). Regression: `tests/test_music_first_run.py`.

## 🛑 Exterior music comes from REGN.RDMO, not WRLD.ZNAM
<a id="exterior-music-comes-from-regnrdmo"></a>

**This is the mechanism, and getting it wrong is why "cities have music but the
countryside is silent" survived three separate fixes.**

Vanilla Skyrim's `Tamriel` DOES carry a `ZNAM` — pointing at a MUSC named
`_NONE` (priority 5) whose single track is `_MUSExploreSILENT30`: a **Silent
Track of 30 seconds**. The overworld's ZNAM is deliberately near-silence. Every
real explore type reaches the player through a **region**:

| | count |
|---|---|
| vanilla REGN with `RDMO` | 28 |
| distinct MUSC they reference | 5 (`MUSExploreMountain` ×12, `MUSExploreTundra` ×7, `MUSExploreForestPine` ×7, …) |
| vanilla exterior CELLs with `XCMO` | 150 of 16,978 |

So neither ZNAM nor per-cell XCMO carries the open world in vanilla — `RDMO` does.

That is how vanilla *authors* it, not a limit of the engine. A converted ZNAM on its own does
play: Morrowind.esm (authored mode, plus its Hybrid ESP) has 9 regions and none carries `RDMO`,
yet on the headless instance (2026-12-02, `coc AshlandsRegionX2Y1`) `MUSMorrowindesmExplore`
read status 1 (playing) at `BSIMusicType+0x48`, its current `BGSMusicSingleTrack` held a live sound
handle, and the type moved from track 5 to track 9 and then 3 over about three minutes. It was the only
active type apart from a finished `MUSTavernSILENCE`.

TES4 authors exactly the same thing: **`REGN` → `RDAT` type 7 (Sound) →
`RDMD`**, the identical 3-value `wbMusicEnum`. Measured on the raw plugins:

| | REGN | with RDMD | values |
|---|---|---|---|
| Oblivion.esm | 211 | **127** | 126× Default(0), 1× Dungeon(2) |
| Nehrim.esm | 78 | **60** | 39× Default, 9× Public, 12× Dungeon |

`RDMD` was never exported and `RDMO` never written, so the countryside had
nothing to play. The export now emits `RegionData[i].MusicType` and
`convert_REGN` writes `RDAT`(type 7, override 0, priority 50) + `RDMO` —
byte-identical to vanilla's header. A region with music but **no** weather list
is no longer dropped.

Verified in the built ESM: **127 of 133 REGN carry RDMO**, 126 → `MUSOblivionesmExplore`.

### Cities: a default RDMD must yield to the worldspace

**Oblivion's cities are their own worldspaces** (`BrumaWorld`, `ChorrolWorld`,
the 8 IC districts…), each with `SNAM=1` (Public). But each also has a weather
region whose `RDMD` is **0**, and a region overrides the worldspace — so
honouring it pinned every city to Explore and the track never changed on
entering one.

`RDMD=0` is the CS's **unset default, not a choice**:

| | count |
|---|---|
| Oblivion RDMD = 0 (Default) | **126** |
| Oblivion RDMD ≠ 0 | **1** (`WaitingRoomRegion`, Dungeon) |
| regions whose RDMD contradicts their worldspace SNAM | **21 — every one a city** |

So `convert_REGN` drops a default-valued `RDMD` when its worldspace authors a
non-default `SNAM`; a region naming a real type still wins. Because REGN
converts in Phase 1 — before WRLD — the worldspace enums are indexed in
Phase 0c via `register_world_music()`.

Result: RDMO 127 → **106**, the 21 city regions yielding, while
`BrumaWorld`/`ChorrolWorld`/`SkingradWorld`/`ICMarketDistrict` keep
`ZNAM=MUSOblivionesmPublic` and `TES4Tamriel` keeps Explore.

## Reading the playing music
<a id="reading-the-playing-music"></a>

`python -m tools.live.music_state --instance N --watch 30` prints every active music type of a test instance with its
current track; `proof sample --read "music <plugin>"` charts how many play a track of that plugin (a silence counts as
none). It reads the `BGSMusicType` forms from the data handler's form arrays: status at `+0x68` (1 playing, 2 paused, 3 finishing,
4 finished), current track index at `+0x34`, track list at `+0x50`. A Silent Track is told by its track object's
vtable, compared with `_MUSExploreSILENT30`'s.

## Group order
<a id="group-order"></a>

MUSC/MUST go **after** CELL, matching vanilla. Measured on the real Skyrim.esm
top-level order: CELL 57, WRLD 58, LCTN 86, MUSC 91, DLBR 97, MUST 98.

Unlike a REFR base object, a cell's `XCMO` is **not** resolved when the CELL
group parses — vanilla's own 701 `XCMO` cells load with the music groups 34
slots later — so the base-object rule in `writer._group_order` does not apply.

## Script revival
<a id="script-revival"></a>

`StreamMusic` was previously inert. It now resolves to `MusicType.Add()` on the
per-cue MUSC built from that exact path.

- **38 `StreamMusic` calls in Nehrim.esm** (35 by path, 3 by bare category);
  Oblivion.esm has **none**.
- **26 revived**; the remaining 12 call sites are the 5 distinct dead
  references above and `StreamMusic Random`.
- All **13** declared `MusicType` properties bind to a real MUSC record.

The EditorID is the contract between the two sides:
`script_convert.constants.music_cue_editor_id` / `music_type_editor_id` **must**
match `tes5_import.record_types.music.musc_cue_editor_id` / `musc_editor_id`.
If they drift, the property binds to nothing and the cue is silent.

Music cues ride `initargs` into the script workers — Windows **spawns** workers,
so a dict built only in the parent leaves every worker with an empty map.

`emc*` (Elys Music Control: `emcMusicStop`, `emcSetMusicHold`,
`emcIsBattleOverridden`, `emcGetPlaylist`) stays inert — those control the
playlist rather than naming a track, and Papyrus has no equivalent even with
MUSC authored.

## The one authored value
<a id="one-authored-value"></a>

`Battle\` has **no record-level source** — Oblivion picks combat music by folder
name alone, and `XCMT` has no combat value. Its MUSC priority/flags are authored
in `CATEGORY_SPECS`. Every other category is a direct folder mapping.

## Verified output
<a id="section"></a>

| | Oblivion.esm | Nehrim.esm |
|---|---|---|
| MUST | 32 (31 single + 1 silent) | 76 (75 single + 1 silent) |
| MUSC | 9 (4 category + 5 cue) | 34 (4 category + 30 cue) |
| CELL `XCMO` | 1,871 | 613 |
| WRLD `ZNAM` | — | 23 of 34 |

Counts match the source census exactly (Oblivion 1104 Dungeon + 767 Public =
1871; Nehrim 386 + 227 = 613, and 18 + 5 = 23 worldspaces).

## Reading a standalone conversion's Data folder
<a id="running-extract-stage-standalone-conversion"></a>

The Export step reads the single global `tes4DataPath`, and `find_game_path`
checks that config value BEFORE falling back to registry detection. So a
standalone total conversion (Nehrim ships its own game folder on another drive)
works by pointing `tes4DataPath` at that install — which is what the GUI's data
path selector writes (`gui.py`, `updated["tes4DataPath"]`).

With `tes4DataPath` empty, a bare CLI run registry-detects Oblivion and finds
none of Nehrim's BSAs or its loose `Music\`. That is a configuration state, not
a bug: set the path (or use the GUI) and both the BSA pass and the loose-music
ingest resolve correctly.

## <a id="source-lip-conversion"></a>Voice conversion: the source's own `.lip` is converted, not regenerated (2026-12-14)

**Code:** `asset_convert/audio/lip_convert.py` (`skyrim_lip`), `_plan_voice_folder` and `finish_voice` in
`audio_converter.py`.

Oblivion ships a `.lip` beside every voice `.mp3` (38,882 in `Voices1`/`Voices2.bsa`). It is the same track
Skyrim reads, not an older format. The FNV decomp (`fallout_shared/lipsynchanim.cpp` `ReadAnimationFromStream`,
`staging/blk_004c0000_od.cpp` `ReadBufFromMemory`, Oblivion's lineage) reads a 12-byte header `{u32 version 1,
u32 uncompressed size, u32 flags}`, a zero-run payload when flags bit 0 is set (a 0 byte, then a u16 count of
zeros), then `u32 frames, i32 start frame` and 16 phoneme plus 17 modifier floats per frame at 30 fps. A file
whose version is not 1 is headerless: one skipped byte (`0xFF` in all 36 such Oblivion files), then zero-run
data the reader sizes by scanning.

Skyrim's LipGenerator writes the same payload with one change: flags `0xD` and a u32 `16` (the phoneme
count) after the start frame. Every one of 3,000 shipped `.fuz` tracks has exactly that; every version-1
Oblivion track has flags `0x1` and no count. In both games the header's size is the payload plus 16 bytes.
`skyrim_lip` inserts the count, sets `0xD`, keeps that size rule and zero-run encodes the result; re-encoding a
LipGenerator payload this way reproduces its bytes exactly.

The channels mean the same thing in both games. For one line (`temp/land_pack/lip_corr.py`), 14 of the 15
phoneme channels Oblivion drives correlate 0.55-0.90 with the same index of LipGenerator's track, and the whole
mouth curve correlates best at zero frame offset; blinks, brows and head modifiers are active on the same
indices. All 38,882 Oblivion tracks convert (0 failures, ~0.45 ms each against LipGenerator's ~79 ms).

So a recording with a `.lip` of the same stem gets that track converted, with no transcript, 16 kHz decode
or LipGenerator call; one without (Morrowind, a mod that shipped none) still goes through LipGenerator. A
source track that does not parse writes the line as `.xwm`, as a missing lip would.

A line already in the output is normally kept as is, so an existing build would keep LipGenerator's tracks.
`VOICE_OUTPUT_VERSION` (2 for this change) is written to `<plugin>.voiceversion` in the output ledger after a
voice run; a run whose ledger holds another version, or none, makes every line again. Bump it whenever existing
lines must be rebuilt.

The version rebuilds every game's lines. An export whose recordings changed for one plugin names their source in
`voice_source.json` instead (Redguard: the SHA-256 of its [treble pack](tes4_export_redguard.md#voice-treble) and of its [guard lines](tes4_export_redguard.md#guard-voices)); the
ledger keeps it after the version, and another source remakes that plugin's voices and its loose sounds. Without it, an
existing Redguard build kept 4,279 of 4,281 old lines (2026-12-23).

## Voice conversion: the LipGenerator Fonix mutex
<a id="lipgenerator-fonix-mutex"></a>

`LipGenerator.exe` is single-threaded *for the whole machine*, not per process.
The Fonix engine inside it serializes every instance through a named mutex
(`FonixMemoryMutex`), so aggregate throughput caps at **~8 lips/s** no matter
how many processes run. The visible symptom is dozens of LipGenerator processes
each sitting at ~0.1% CPU, ~97% idle waiting their turn.

The mutex guards nothing shared: the exe creates no file mapping, and each
process's Fonix state is private. Renaming the mutex in per-worker copies of the
exe lets them run genuinely in parallel.

**Measured: ~8.5 → ~105 lips/s with 32 workers.** Per-call latency also drops
from 6–9 s to ~0.3 s, because the tool's own 1 s poll loop was itself waiting on
the contended mutex.

`build_lipgen_pool()` makes the per-worker copies; each lands in its own
subdirectory with `FonixData.cdf` hard-linked beside it, since the exe loads the
`.cdf` relative to its own location.

<a id="lipgenerator-timeout"></a>**Timeout: 15 s (`LIP_TIMEOUT`).** Some
recordings hang LipGenerator outright, whatever the transcript: Tamriel_Data's
`Imperial/F/mw_00cc716f_1.mp3` (a 1.57 s hit grunt) never returned with its own
text, "Argh!" or a full sentence, while the same sentence on another line took
0.2 s. The old 120 s limit made that one line cost every warm Sounds run two
minutes. The longest voice lines measured (Oblivion's 20-22 s speeches) take
about 1 s, so 15 s leaves ~15x headroom for 58 copies sharing the CPU. A worker
takes an exe from the pool before launching it, so with the single stock exe
(unrecognised layout) jobs queue in Python and the limit still times one run.

Lip sync contracts: the SSE Creation Kit's own `LipGenerator.exe`
(`find_lipgenerator()`, `<SSE install>/Tools/LipGen/LipGenerator/`, needs the
sibling `FonixData.cdf`) runs as `LipGenerator <wav> "<text>"` and writes
`<wav basename>.lip` beside the input. It resamples internally but writes
`tmp16khz.wav` into its CWD, so every parallel job runs in a private temp dir
(`convert_file_to_xwm` uses `mkdtemp` per job). SSE reads lip data ONLY from `.fuz`
containers (loose `.lip` is LE-only): `FUZE` + u32 version 1 + u32 lipSize + lip +
xwm (`pack_fuz()`). Transcripts come from `dialog_converter`
({(info_fid24, resp_num): NAM1 text}), are written to `<esm>.liptext.txt`, and
`organize_voice_files` pairs them by (fid24, response index); a line without a
transcript stays a bare `.xwm` (audio, no mouth movement). INFO ENAM bit 0x0800
("No LIP File") is never set. Lip bytes are nondeterministic run to run, even
stock: never byte-compare (see the measurements below). FaceFXWrapper was rejected (same Fonix core, same cap,
and its mutex string is compressed and unpatchable). A line whose source ships its own `.lip` never reaches
LipGenerator: [source-lip-conversion](#source-lip-conversion).

### <a id="lipgenerator-lookup"></a>Where LipGenerator is looked for (2026-12-22)

`find_lipgenerator` tries `external/lipgen/` beside TESRACT.exe (`paths.LIPGEN`, under `DATA_ROOT`), then
`app/external/lipgen/`, then `Tools/LipGen/LipGenerator/` of the Skyrim chosen in Setup, then of the
registered one. Before, a release looked only in `app/external/lipgen/` (the message said
`external/lipgen/`) and read the registry itself, so a player whose Setup named another game folder (one
Skyrim per Mod Organizer 2 instance) was stopped before Sounds with the tool installed. The `app/` folder
stays in the list because players put it there to get past that; an update replaces `app/`, so the data
folder comes first.

### <a id="lipgenerator-job-loop"></a>One LipGenerator process per worker, many jobs (2026-12-14)

**Code:** `asset_convert/audio/lipgen.py` (`LOOP_PATCH`, `LipWorker`).

Copies of the one known build (SHA-1 `bd47496c…`, the SSE CK's 785,920-byte exe)
are patched so one process runs every job its worker gets. Any other build keeps the
old one-launch-per-line behavior (mutex rename only).

Where a stock line's time goes (3.27 s clip, serial; 0.6 s and 6 s clips cost 175 and
197 ms, so ~7 ms per audio second on top of a fixed cost):

| Part | ms | Found by |
|---|---|---|
| Process start + CRT | ~28 | exe with no arguments |
| `Sleep(100)` thread join at `0x43808d` | ~70 wall, 0 CPU | main-thread EIP samples: 67% in `NtDelayExecution`, every one under `0x438094` |
| libresample high-quality open + resample to 16 kHz (`0x4011f0`) | ~40 | 87% of running samples; a 16 kHz input skips it (`CopyFileA` at `0x4012e3`) |
| Fonix analysis + curve build | the rest | |

The join (`0x438060`) raises a stop flag, then polls `Sleep(100)` until the worker
thread's exit flag is set, so every line paid one full 100 ms sleep. The other polls
(`Sleep(50)` at `0x436135`, `Sleep(100)` at `0x436268`, `Sleep(10)` at `0x438023`)
cost nothing measurable when shortened. Shortening them all to 1 ms instead (`Sleep(0)`
in the wrapper) gave ~170 ms vs ~220 ms.

`LOOP_PATCH` (eight runs):

- `0x186`: clear `DYNAMIC_BASE`, so the cave's absolute addresses hold.
- `0x228` / `0x278`: `.text` / `.data` VirtualSize to 0x8a200 / 0x1a000. The read
  cave lives in `.text` slack; MARK/GOT/LEN/BUF (4,016 bytes) live in the `.data` tail.
- `0x3748e`: the join polls `Sleep(1)`.
- `0x242e`: NOP the banner call (`0x402f20`, printed only without the `Automated`
  option), whose 160 bytes become the main cave.
- `0x2520`: main's shutdown check (`0x403120`) jumps to the main cave.
- The main cave writes `\n@<edi>\n` to stdout (`@0` = `.lip` saved). It then reads a
  little-endian u32 length and `wav\0text\0` from stdin, sets the `AudioFileName` and
  `SpokenText` options (`0x405000`, ecx = name, edx = value), resets the CRT `rand`
  state, and re-enters the analysis at `0x40307b`. EOF or an oversized frame falls
  through to the original shutdown.
- **The rand reset matters:** `0x45fe70` dithers the samples with `rand()`, whose
  per-thread state is never seeded. A fresh process starts at 1; a looping one would
  carry the state from job to job.

The first job of a process comes from argv (an argv with a missing wav exits before
the loop). `LipWorker` sends a frame larger than `FRAME_MAX` as the argv of a fresh
process. A stall past `LIP_TIMEOUT` kills the process; the next job restarts it.
Strings go out in the ANSI code page, as the CRT decodes argv.

Cave source (GNU as, `as --32` then `ld -m elf_i386 -Ttext=<va> --oformat binary`):

```asm
# main cave at 0x402f20
    mov dword ptr [0x4c5030], 0x0a30400a   # "\n@0\n"
    mov eax, edi
    add byte ptr [0x4c5032], al            # status digit
    push 0; push 0x4c5034; push 4; push 0x4c5030; push -11
    call dword ptr [0x48c11c]              # GetStdHandle(STD_OUTPUT)
    push eax
    call dword ptr [0x48c120]              # WriteFile
    push 4; push 0x4c5038; call read_exact
    test eax, eax; jz done
    mov eax, dword ptr [0x4c5038]; cmp eax, 0xfb0; ja done
    push eax; push 0x4c5040; call read_exact
    test eax, eax; jz done
    mov edx, 0x4c5040; mov ecx, 0x4a43b8; call 0x405000   # AudioFileName
    mov edi, 0x4c5040; xor eax, eax; or ecx, -1; repne scasb
    mov edx, edi; mov ecx, 0x4a43d4; call 0x405000        # SpokenText
    call reset_rand
    mov edi, 1
    jmp 0x40307b
done:
    cmp byte ptr [0x4bff10], 1
    jmp 0x403127
# read cave at 0x48b160
read_exact:                                # stdcall (buf, n) -> eax 1 ok, 0 EOF
    push ebx; push esi
    mov ebx, [esp+12]; mov esi, [esp+16]
1:  test esi, esi; jz 2f
    push 0; push 0x4c5034; push esi; push ebx; push -10
    call dword ptr [0x48c11c]; push eax
    call dword ptr [0x48c0c0]              # ReadFile
    test eax, eax; jz 3f
    mov eax, [0x4c5034]; test eax, eax; jz 3f
    add ebx, eax; sub esi, eax; jmp 1b
2:  mov eax, 1; jmp 4f
3:  xor eax, eax
4:  pop esi; pop ebx; ret 8
reset_rand:                                # _getptd()->_holdrand = 1
    call 0x4693e9
    mov dword ptr [eax+0x14], 1
    ret
```

**Measured** (1,500 Oblivion `Voices1.bsa` lines through `_run_conversion_jobs`, 58
workers, CPU 96-99% busy throughout):

- Stage wall time: stock 22.3 / 19.2 / 25.5 / 20.2 / 21.0 s (mean 21.6), looping
  18.8 / 18.5 / 17.9 / 17.8 / 17.3 s (mean 18.1), **16% faster**.
- Thread time in lip calls: 625-775 s → 377-397 s.
- The stage is CPU-bound, so time freed in lips partly moves to the concurrent ffmpeg
  and xWMAEncode launches. In the loop, a job costs ~115 ms wall and ~100 ms CPU.

**Output.** Stock lips are not reproducible: 10-20 distinct files in 40 runs of one
line, and a stock batch taken minutes later matched 0 of 16 files from an earlier
batch. So byte membership cannot judge a change. Per-line curve size (lip header
field 2) over all 1,500 lines:

| Comparison | Ratio median | p5 / p95 | Lines >10% off | Equal size |
|---|---|---|---|---|
| stock vs stock | 1.000 | 0.913 / 1.107 | 143 | 38 |
| stock vs loop | 1.000 | 0.912 / 1.100 | 131 | 35 |

<a id="lip-input-16khz"></a>**16 kHz lip input (2026-12-14).** `_decode_wavs` has the one ffmpeg run that
makes the 44.1 kHz WAV for xWMAEncode also write a mono 16 kHz WAV (`LIP_RATE`) for
LipGenerator only. LipGenerator analyzes at 16 kHz regardless: given that rate, the
check at `0x4012d4` copies the file straight through (`CopyFileA` at `0x4012e3`)
instead of resampling with libresample, saving ~40 ms per line (the voice stage
~15% faster on top of the job loop's ~16%). The audio in the `.fuz` is unchanged.
The curves differ from stock (0 of 60 outputs matched any stock output, against 12
of 60 for the join patch alone), so the check is in game: the Emperor's greeting in
the Oblivion opening, recorded head-on with both lip sets, opens and closes the mouth
on the same frames ("You are the one from my dreams", closed for "from", "my",
"dreams" and at the end), and the scene's case passed with both sets.

### <a id="xwmaencode-job-loop"></a>One xWMAEncode process per thread, many files (2026-12-14)

**Code:** `asset_convert/audio/xwma_loop.py` (`LOOP_PATCH`, `XwmaEncoder`), `core/job_loop.py`.

Under the voice stage's full load (58 threads, 1,500 Oblivion lines) a launch costs far more wall
time than work: ffmpeg 294 ms of wall per line for 41 ms of CPU, xWMAEncode 156 ms for 39 ms,
LipGenerator (already looping) 172 ms for 95 ms; the stage kept ~16 of 32 cores busy. Copies of the
known build (SHA-1 `56baf3c1â€¦`, the DirectX SDK's 684,376-byte 32-bit exe) are patched so each
voice thread keeps one live process:

- The CRT's `call main` at `0x10224be` calls a cave at `0x10b0000`, the start of `.reloc`, made
  executable; `DYNAMIC_BASE` is cleared, `IMAGE_FILE_RELOCS_STRIPPED` set and the relocation
  directory emptied, so nothing reads the old relocation bytes. `.text` has only 38 spare bytes.
- The cave takes stdin and stdout from the PEB (the exe imports no `GetStdHandle`), reads frames
  (u32 length, then the job's arguments, each NUL-terminated, at most `0xec0` bytes into the
  zero-filled tail of `.data`, whose VirtualSize is raised to `0x2d000`), calls `main(argc, argv,
  envp)` and writes `
@0
` (`S_OK`) or `
@1
`. EOF or an oversized frame returns 0.
- `main` keeps its state on the stack (a local reader object opened, encoded through and
  destroyed per call) and returns an HRESULT, so it runs again cleanly.

Measured on 60 Oblivion lines: every looped `.xwm` is byte-identical to stock's, 13.4 ms per line
serial against 36.6 ms; a missing input answers `@1` and the next job runs in the same process
and still matches.

### <a id="blocked-voice-tools"></a>A blocked patched copy falls back to the stock exe (2026-12-27)

**Code:** `StockExe` in `core/job_loop.py`, `LipWorker._run`, `XwmaEncoder._run_loop`, `encoder_pool`.

Defender quarantined the MOPP bridge's patched copy on a user's PC
([bridge](asset_convert_collision.md#mopp-bridge-unavailable)); these two tools are patched the same way.
With its copies deleted, LipGenerator gave `.xwm` lines without lip sync and no message, and xWMAEncode
failed every line, reported as an ffmpeg error.

- A copy that cannot be written or started, or is deleted during a job, hands that job and its worker's later
  ones to the stock exe. One `WARNING` per tool goes to the log, however many workers it happens to.
- Stock LipGenerator runs take turns on one lock. They would serialize on the Fonix mutex anyway, and waiting
  there counts against `LIP_TIMEOUT`.
- A stock exe that cannot run either gets its own warning: LipGenerator's lines go out without lip sync,
  xWMAEncode's count as errors, as before.

### <a id="voice-batch-decode"></a>One ffmpeg run decodes a batch of lines (2026-12-14)

**Code:** `_decode_batch`, `_convert_batch`, `DECODE_BATCH` in `asset_convert/audio/audio_converter.py`.

ffmpeg has no job loop, but one run takes many inputs and writes one output pair per input (`-map
<i>:a:0`, the 44.1 kHz WAV and the 16 kHz lip WAV), so the voice stage hands each thread
`DECODE_BATCH` (16) lines at a time and pays one launch per batch. An archived source is written
beside its WAV for the run (only one input can come on stdin). One unreadable source fails the whole
run (Oblivion ships six empty or half-frame voice MP3s), so a batch that is not decoded whole is
decoded again line by line, and only the bad line fails. Each line is then lip-synced, encoded on
the thread's looping xWMAEncode ([job loop](#xwmaencode-job-loop)) and written by `finish_voice`.

## Voice file naming: the Oblivion prefix cannot be trusted
<a id="voice-file-naming-prefix"></a>

The two engines name voice files differently, and the difference is not
recoverable from the filename alone:

| | Pattern |
|---|---|
| Oblivion | `<quest>_<topic>_<infoFID8hex>_<idx>.<ext>` |
| Skyrim | `<prefix>_<InfoFormID>_<RespNum>.<ext>` |

Skyrim builds `<prefix>` **at runtime** from the converted plugin's own
owning-quest and topic EditorIDs, applying its own truncation rules (see
`dialog_converter.voice_file_prefix`). The Oblivion filename prefix encodes
*Oblivion's* truncation of the *original* quest name, so it will not match.

Files are therefore renamed through the voicemap the importer emits, keyed on
the InfoFormID with the load-order byte stripped (a 24-bit value). The voicemap
line may also carry a tab-separated VTYP list naming the folder(s) the speaker
actually resolves to when that differs from the Oblivion source race folder —
Arvena Thelas is a Dark Elf whose recordings sit under `high elf/f/`. An empty
list means keep the source race folder, which is correct for generic lines
recorded once per race.

## <a id="voice-takes"></a>Several takes of one line: the engine's own take wins (2026-12-14)

**Code:** `asset_convert/audio/voice_takes.py` (`authored_prefixes`, `take_rank`); `_queue_voice_file`,
`_pick_takes` in `audio_converter.py`

User report: the Oblivion intro plays beta voice recordings. Oblivion's source data holds more than one
recording for 1,421 converted voice files, and every take was converted to the same destination, so whichever
finished last shipped. 1,275 of the 1,421 shipped a take the game never plays. Two kinds:

- **Older topic names.** `mq12_greatwelkyndstonetopic_000270ff_1` and `mq12_mq12martinb_000270ff_1` are the same
  INFO; only one is named after the INFO's current topic.
- **Other race folders.** A line whose speaker resolves to one voice type (the voicemap's VTYP list) was also
  routed in from every other race folder that recorded it. The Emperor's `charactergen_chargenvoice_*` lines
  shipped the `redguard\m` recording instead of his own `imperial\m` one.

The engine builds a recording's name from the INFO's own quest and topic and looks under the speaker's race
folder (`TESResponse::GetAudioFilename` in the FNV decomp, Oblivion's lineage). Oblivion uses the full
`<quest EditorID>_<topic EditorID>`; the decomp's 25-character cut (quest to 10, topic to 15) is a later
engine's, and Oblivion's files do not follow it. Checked over every Oblivion take: 47,768 single takes carry
exactly that name, and in each of the 124 folders holding several takes of one line exactly one does. 16
single takes carry only an older name and 302 have no INFO; they are kept as the line's only recording.

So each destination keeps one take, ranked: from the voice type's own race folder, then named as the engine
names the line, then by source path, so the choice no longer depends on run order. `VOICE_OUTPUT_VERSION` 3
makes existing lines again.

## A plugin's lines come from its own voice folder
<a id="own-voice-folder"></a>

Oblivion finds a line under `sound/Voice/<the plugin that defines the INFO>/`,
so a plugin's run converts only the source folder named after it (any case).
Every other folder in a shared tree belongs to another plugin: converting it
under this plugin's name copied a master's whole library into a dialogue-less
patch, and its lines never play there.

Measured over every extracted tree: each has one voice folder, named for its
plugin, except Unique Landscapes Compilation, whose second folder
(`xulbrenariverravine.esp`, a plugin merged into it) holds the same 81 INFO ids
as `unique landscapes.esp`. Both used to land on the same output names, so the
copy written last won; now the plugin's own copy does.

Lines are not borrowed from other folders by voicemap id: the voicemap is keyed
on the 24-bit INFO id, so a master's line can share a patch INFO's low bits.

### <a id="master-voices"></a>Recordings for a master's lines

**Code:** `asset_convert/audio/master_voices.py`, `_plan_master_lines` in `audio_converter.py`

An English patch (Nehrim's Translation.esp) overrides its master's lines and may ship new recordings of them. The game
looks a line up under the plugin that defines it, so they are in `sound/Voice/<master>/`, in the source and in the
output. Of that folder a plugin's run converts only the INFO ids whose record the plugin itself overrides (its
`INFO.txt`, by the master index of the FormID), so a patch that shares its master's tree still copies none of the
master's library. Names, voice types and ambient copies come from the master's own voicemap, as its import wrote it; the
lip text is the patch's words, not the master's.

## Race identity spans the masters
<a id="race-identity-spans-the-masters"></a>

A source voice folder is named after a race's **display name** (`FULL`), so
resolving `high elf/` to `TES4MaleHighElf` means finding the RACE record whose
FULL is "High Elf". `load_race_voices` reads masters first, then the plugin's
own RACE.txt, so a later record overrides an inherited one of the same EditorID.

This replaced a hardcoded `TES4_VOICE_TYPE_MAP` of 39 (folder, gender) pairs.
Measured against it before deletion:

| Export | Table entries reached | Verdict |
|---|---|---|
| Oblivion.esm | 0 of 39 | every folder already resolved from its own races |
| Nehrim.esm | 0 | standalone; German FULLs (`Hochelf`, `Eraterna`) — the table *disagreed* on 8 |
| ElsweyrAnequina.esp, Unique Landscapes, Morrowind_ob | all folders | declare `Master[0]=Oblivion.esm`; the table was standing in for a master lookup the audio stage never did |

The table was a transcript of Oblivion.esm's RACE records, so a plugin mastered
on Oblivion.esm now reads the real thing. Its alternate spellings (`high elf`
alongside `HighElf`) are likewise authored: `by_folder` registers both the FULL
and the EditorID of every race.

A race with **no FULL** is skipped — the folder on disk is the display name, so
a race without one has no folder to route to. Oblivion's `VampireRace`
(`0x00000019`) is the only such record, and no `vampire/` source folder exists.

## VNAM: which race's actors voice a race
<a id="vnam-voice-routing"></a>

Oblivion does not record one take per RACE. It records one take per **voice**,
and the TES4 RACE record says which voice a race uses: `VNAM` is a per-gender
pair of RACE FormIDs (xEdit `wbDefinitionsTES4.pas`, `wbStruct(VNAM, 'Voice')`).
A null/absent VNAM means the race is voiced by its own actors.

Measured on Oblivion.esm — 15 RACE records, 10 carrying VNAM:

| Race | Male voice | Female voice |
|---|---|---|
| Orc | Nord | Nord |
| Khajiit | Argonian | Argonian |
| DarkElf | HighElf | HighElf |
| WoodElf | HighElf | HighElf |
| Breton | Breton (own) | Imperial |

That is exactly why only **17 voice folders** exist on disk for 15 races, why
there is no `breton/f`, and why no folder exists for Orc, Khajiit, DarkElf or
WoodElf. It is also why an Orc legitimately speaks with a Nord-family voice —
authored, not a conversion artifact.

`build_npc_to_vtyp_map` (`tes5_import/dialogue/converter.py`) resolves NPC voice
types through VNAM, so the voicemap's per-INFO VTYP list already reflects it.

The audio stage therefore needs no VNAM lookup of its own: a source folder maps
to exactly one VTYP (`_resolve_voice_type`), and `_voice_destination` emits a
take only into the targets equal to that VTYP — all of them when none matches,
which preserves the relocation case where a line is recorded under a different
race than the speaker's.

**The defect this fixes:** the destination name is `(prefix, InfoFormID, resp)`,
with no voice component, and it was fanned into *every* target VTYP. Whichever
race `os.walk` reached first won, and `dst_path.exists()` discarded the rest.
Measured on Oblivion.esm: 24,017 source keys, 5,793 present in more than one
voice folder, of which **5,782 hold genuinely different takes** (11 byte-
identical). `000363B1`/`000363B2` — eligible to Ruslan (Redguard) and Luronk
(Orc→Nord) — emitted one 27,831-byte file into both folders from sources of
29,885 and 24,660 bytes.

**FormID constraint:** `RaceVoices.keys` and `by_race_edid` drive VTYP FormID
allocation in `owned_records._emit_race_vtyps`, so neither may change — moving a
VTYP FormID breaks saves.

## Pruning stale voice output
<a id="pruning-stale-voice-output"></a>

`prune_stale_voice_files()` deletes output files this run did not want, and the
ordering around it is load-bearing in two places:

- **Prune even when every file already exists.** "Nothing to convert" is exactly
  the state a re-run lands in after a rename, with the OLD names still sitting
  alongside the new ones.
- **Prune AFTER conversion, never before.** A job that fails never writes its
  output; pruning first would delete the previous run's still-usable file and
  leave nothing in its place.
- **Keep the `.xwm` of a line whose lip track failed.** `finish_voice` writes such a line as
  `.xwm` while the run had asked for a `.fuz`, so until 2026-12-26 the prune deleted the file the
  same run had just written and the speaker was silent (one of Redguard's 7,026 lines).

## <a id="which-ffmpeg-a-run-uses"></a>Which ffmpeg a run uses

**Code:** `asset_convert/audio/audio_converter.py` (`find_ffmpeg`)

An explicit `ffmpeg_path` (anything but the bare default `ffmpeg`) is used
ALONE: a caller naming a specific binary -- from config, or a test -- gets that
binary or None. Silently falling back to the bundled copy would turn a typo'd
config path into a run that looks fine while ignoring what the user asked for.

Otherwise the search order is the bundled `external/ffmpeg/` build first (see
`external/ffmpeg/BUILD.md`), then PATH. Bundled wins so a run is reproducible:
it is a known build with a known codec set, whereas whatever ffmpeg a user
already has could be any version with any codecs compiled out.

On Windows the bundled build is returned without being run. It ships with
every install and checkout, and test-running it (`-version`, then
`-decoders`, each with a 10 s limit) is what made the window's Setup screen
report ffmpeg "missing" twice on 2026-11-23 while the file sat there intact; the
cause of those failed runs was never reproduced. Preflight no longer checks
ffmpeg at all for the same reason: it is part of the install, not something the
user provides.

`need_decoder` applies only to a PATH ffmpeg. The bundled build is
deliberately minimal (`--disable-everything`) but enables every decoder the
pipeline reads (`tools/generators/build_ffmpeg.py`: mp3, vorbis, the PCM and
ADPCM WAV codecs) -- FO3/FNV voice is Ogg Vorbis where Oblivion's is MP3, and a
build once predated Vorbis, which failed every one of FalloutNV.esm's 52,896
`.ogg` lines with "Invalid data found when processing input". Rebuild the
bundled copy when a new source codec is added.
