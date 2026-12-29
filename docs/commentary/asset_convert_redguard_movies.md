# Redguard's movies

**Code:** `asset_convert/video_redguard.py`, `asset_convert/bink_file.py`, `native/src/bink/`,
`tes4_export/redguard_media.py` (`open_movies`), `tes4_export/redguard_engine/TMRgState.psc` (`PlayMovie`),
`TESGameSelect/scripts/source/TESGameSelectQuest.psc` (`BeginRedguard`)

Redguard has 11 movies, about 29 minutes. They are Smacker files (`.smk`); Skyrim plays only Bink
(`Game.PlayBink`), so the sounds stage makes each one into a Bink 1 file in `Video/`. A movie is made on
each user's PC from that user's own disc and never shipped with the converter.

## Where they are

The movies are on the **play disc** (disc 2), not the install disc `redguardSource` names. `open_movies` looks
in the install folder first, then in every disc image beside the source, then in the images one folder over
(discs kept in a folder each), and takes the first volume that holds a `.smk` file. With none found the stage
prints a warning and the game runs without movies: `PlayBink` on a missing file does nothing.

`MENU.INI` numbers them (`movie_name[n]`), and the scripts' `QueueMovie(n)` uses that number.

| n | File | Length | Played by |
|---|---|---|---|
| 0 | `INTRO.SMK` | 7:40 | New Game (`Redguard.esm Intro.bik`) |
| 1 to 3 | `SCENE3`, `SCENE7`, `SCENE10` | 2:45, 6:38, 7:34 | Iszara's journal, Clavicus Vile, Saban |
| 4 | `WIN` | 3:45 | `S_WonGame` |
| 5 to 10 | `C_`, `A_`, `B_RUINS1` and `2` | 2.7 to 7.4 s | the dwarven ruins (`DR_ST`) |

All but the intro ship as `Redguard.esm Movie <n>.bik`. All can be skipped by holding Activate
([the skip key](tesgameselect.md#skipping)).

**A movie queued in a talk** is played by the response (`PlayBink` in its result script, after its other effects), not
by the speaker's script. Saban's last answer queues movie 3 and loads the palace; the response moves the player, her
script stops with the island behind it, and the movie never played (case `saban_soulgem`, 2026-12-25).

**The ending plays once** (`ShowEnding`). `WonGame` ended Redguard; here the island stays open, and Richton's script
reaches the call on every pass while he lies dead, so without the guard movie 4 replayed for ever (`palace_richton`).

## The picture

640x240 paletted frames at 15 a second, with a header flag for "each row is two high", so rows are doubled to
640x480. Nothing is scaled up or smoothed.

**Subtitles are not drawn on** (user, 2026-12-25): no other game's movies carry burned-in text. `MENU.INI` holds
timed lines (`movie0_text[0] = 0,255,255,255,1543,1594,It is late in the second era...`: line type, color, first
and last frame, text), which Redguard draws over the movie itself. Skyrim has no such layer for a Bink movie.

## <a id="bink-encoder"></a>The Bink encoder

RAD's encoder may not be redistributed, and ffmpeg only decodes Bink, so the project has its own small encoder. The
format was taken from ffmpeg 7.1's decoder (`bink.c`, `binkaudio.c`, `demux_bink.c`) and the layout of files RAD's
encoder wrote (`mw_end.bik`, Oblivion's intro). It writes revision `i`, the one every game's own movies use.

- **Blocks:** each 8x8 block takes the cheapest of skip, motion, fill, intra DCT, inter DCT and raw, by squared
  error plus a price per bit. The other block types (runs, patterns, 16x16) are never written.
- **First frame:** intra only. A decoder has no last picture there, and ffmpeg refuses a motion block.
- **A chunk of length 0 closes its stream for the rest of the plane.** A row that has no values of a kind therefore
  writes the next row's values early (`ChunkCursor`).
- **No clamping:** the player adds a DCT to its reference without a clamp, so a block whose result would leave
  0 to 255 is never coded that way.
- **The first word of a picture** is the byte offset of the chroma planes, counted with the word itself.
- **Sound:** Bink's DCT audio (flags `0x7000`), about 30 kB/s, 25 dB of signal over noise. The first frame carries
  0.75 s of sound, and every later frame keeps that lead, as in RAD's files.
- Rows of blocks depend only on the last picture, so they are coded on all cores; the bytes never depend on
  the thread count.

## <a id="quality"></a>Quality and size

Luma signal to noise against the disc's picture, 12 s of the intro (the map, heavy dithering), 2026-12-25:

| Quantizer | PSNR | Rate |
|---|---|---|
| 2 | 46.8 dB | 1,034 kB/s |
| 6 | 40.8 dB | 579 kB/s |
| 8 | 37.8 dB | 429 kB/s |
| 10 | 33.3 dB | 224 kB/s |

The converter uses 8 (user, 2026-12-26). At 7 the eleven movies came to 791 MB, against 479 MB on the disc.

## ffmpeg

The bundled `external/ffmpeg/ffmpeg.exe` decodes the Smacker file to raw paletted frames and PCM; its build recipe
gained the Smacker demuxer and decoders and the raw output formats for this
(`tools/generators/build_ffmpeg.py`).
