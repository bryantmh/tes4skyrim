"""Audio conversion: MP3/WAV → XWM/FUZ (Skyrim voice formats) + lip sync.

Pipeline per voice line:
  1. ffmpeg: MP3 → WAV (PCM, mono, 44100 Hz)
  2. LipGenerator.exe (ships with the SSE Creation Kit): WAV + transcript
     → .lip FaceFX sync track. The transcript comes from the importer's
     `<esm>.liptext.txt` (INFO response text keyed by fid24 + response num).
  3. xWMAEncode.exe: WAV → XWM (proper Microsoft xWMA format)
  4. lip + xwm packed into a .fuz container — SSE only reads lip data from
     .fuz, loose .lip files are ignored. Lines with no transcript stay .xwm.

Handles two operations:
  convert_sounds()       – Parallel batch conversion of all extracted sounds.
  organize_voice_files() – Reorganise TES4 voice files to TES5 directory layout.

xWMAEncode.exe is a Microsoft DirectX SDK utility. It must be placed in
external/xwmaencode/ or on PATH. See README for download instructions.
LipGenerator.exe is auto-detected from the SSE install
(Tools/LipGen/LipGenerator/) — it must sit next to its FonixData.cdf.

All conversion is multithreaded: one worker per file in ThreadPoolExecutor.
Each job gets its own temp directory for its wav and xwm. Lip generation
additionally runs against a pool of mutex-renamed LipGenerator copies
(lipgen.build_lipgen_pool) — the stock exe serializes ALL instances machine-wide
on a named Fonix mutex, capping throughput at ~8 lips/s regardless of
process count.
"""
import os
import queue
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from core.subprocess_flags import POPEN_FLAGS
from core.tool_paths import tool_temp
from core.worker_budget import worker_count


from output_layout import (LIPTEXT_SUFFIX, RADIO_VOICE, VOICECOPIES_SUFFIX, VOICEMAP_SUFFIX,
                           asset_root as _asset_root, ledger_file, plugin_ledger_file, plugin_out_root, record_dir)
from asset_convert.game_paths import find_nocase, namespace_for
from asset_convert import paths
from asset_convert.sources import output_files, source_files
from asset_convert.audio.lip_convert import skyrim_lip
from asset_convert.audio.lipgen import LipWorker, build_lipgen_pool
from asset_convert.audio.master_voices import overridden_lines
from asset_convert.audio.voice_takes import authored_prefixes, take_rank
from asset_convert.audio.xwma_loop import XwmaEncoder, encoder_pool
from source_paths import find_game_path, load_config

#: Assumed when a caller omits extract_dir; the source registry lives here.
_DEFAULT_EXPORT = paths.EXPORT


def _out_root(output_dir, source_name, extract_dir=None):
    """This plugin's output folder (shared-folder rules: output_layout)."""
    return plugin_out_root(output_dir, source_name,
                           str(extract_dir or _DEFAULT_EXPORT))


# Use most CPUs – wmav2 is fast so many parallel ffmpeg processes help.
_WORKER_COUNT = worker_count()

# Voice batches with lip sync use more threads than CPUs: each job spends
# most of its wall time waiting on the LipGenerator subprocess (~0.3 s of
# mostly-idle wait), so the CPU-bound ffmpeg/xWMAEncode stages of other jobs
# fill the gaps.
_LIP_WORKER_COUNT = max(_WORKER_COUNT, min(64, _WORKER_COUNT * 2))
#: Voice files between "done/total" progress lines (the GUI's progress bar reads them).
VOICE_PROGRESS_EVERY = 500
#: How voice lines are made; output from another version is made again. 2: own .lip; 3: the engine's own take.
VOICE_OUTPUT_VERSION = 3
#: After the plugin's name: the ledger file holding the VOICE_OUTPUT_VERSION its voice lines were made with.
VOICE_VERSION_SUFFIX = '.voiceversion'
#: The source race folder of the player character's own lines, and the output folder their .xwm files go in by name.
PLAYER_VOICE = 'Player'
#: File of an export naming what its recordings were made from; sounds made from anything else are made again.
VOICE_SOURCE_NAME = 'voice_source.json'

# ---------------------------------------------------------------------------
# Tool detection + single-file conversion
# ---------------------------------------------------------------------------

def find_ffmpeg(ffmpeg_path: str = 'ffmpeg',
                need_decoder: str = '') -> 'str | None':
    """Return the ffmpeg executable path if found, else None.

    An explicit `ffmpeg_path` is used alone. Otherwise the bundled build is
    returned as-is on Windows, never test-run: it ships with the install and
    decodes every codec the pipeline needs. PATH is the fallback, where
    `need_decoder` skips a build that cannot decode that codec.

    See: docs/commentary/asset_convert_audio.md#which-ffmpeg-a-run-uses
    """
    bundled = paths.EXTERNAL / 'ffmpeg' / 'ffmpeg.exe'
    explicit = ffmpeg_path and ffmpeg_path != 'ffmpeg'
    if not explicit and sys.platform == 'win32' and bundled.is_file():
        return str(bundled)
    candidates = [ffmpeg_path] if explicit else ['ffmpeg']

    for cand in candidates:
        try:
            r = subprocess.run(
                [cand, '-version'],
                capture_output=True,
                timeout=10,
                **POPEN_FLAGS,
            )
            if b'ffmpeg version' not in r.stdout                     and b'ffmpeg version' not in r.stderr:
                continue
            if need_decoder and not _ffmpeg_has_decoder(cand, need_decoder):
                continue
            return cand
        except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
            continue
    return None


def _ffmpeg_has_decoder(ffmpeg: str, decoder: str) -> bool:
    """True when this ffmpeg build can decode *decoder*."""
    try:
        r = subprocess.run([ffmpeg, '-hide_banner', '-decoders'],
                           capture_output=True, timeout=10, **POPEN_FLAGS)
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return False
    out = (r.stdout or b'') + (r.stderr or b'')
    return any(line.split()[1:2] == [decoder.encode()]
               for line in out.splitlines() if line.strip())


def find_xwmaencode(search_dir: 'str | None' = None) -> 'str | None':
    """Return the xWMAEncode.exe path if found, else None.

    Search order:
      1. Explicit search_dir (if provided)
      2. external/xwmaencode/ beside TESRACT.exe, external/ itself, that folder
         inside app/, then beside TESRACT.exe (where people put it)
      3. System PATH
    """
    candidates = []
    if search_dir:
        candidates.append(Path(search_dir) / 'xWMAEncode.exe')
    beside = paths.XWMAENCODE.parents[2]
    candidates += [paths.XWMAENCODE] + [folder / paths.XWMAENCODE.name for folder in (
        beside / 'external', paths.EXTERNAL / 'xwmaencode', paths.EXTERNAL, beside)]

    for cand in candidates:
        if cand.is_file():
            return str(cand)

    # Try PATH
    try:
        r = subprocess.run(
            ['xWMAEncode'],
            capture_output=True,
            timeout=5,
            **POPEN_FLAGS,
        )
        if b'xWMA Encoding Tool' in r.stdout or b'xWMA Encoding Tool' in r.stderr:
            return 'xWMAEncode'
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        pass
    return None


def find_lipgenerator(search_dir: 'str | None' = None) -> 'str | None':
    """Return the path to LipGenerator.exe (SSE Creation Kit lip-sync tool), used in place beside its FonixData.cdf.

    Looks in `search_dir`, external/lipgen beside TESRACT.exe, the same folder inside app/ (where older
    builds looked), then Tools/LipGen of the Skyrim chosen in Setup and of the registered one.
    See: docs/commentary/asset_convert_audio.md#lipgenerator-lookup
    """
    folders = [search_dir] if search_dir else []
    folders += [paths.LIPGEN, paths.EXTERNAL / 'lipgen']
    for data in (find_game_path('skyrimse', load_config()), find_game_path('skyrimse')):
        if data:
            folders.append(Path(data).parent / 'Tools' / 'LipGen' / 'LipGenerator')
    found = (Path(folder) / 'LipGenerator.exe' for folder in folders)
    return next((str(exe) for exe in found if exe.is_file()), None)


def pack_fuz(lip_bytes: bytes, audio_bytes: bytes) -> bytes:
    """Pack lip-sync data + xWMA audio into a Skyrim .fuz container.

    Layout: 'FUZE' magic, u32 version (1), u32 lip size, lip data, audio.
    """
    return (b'FUZE' + struct.pack('<II', 1, len(lip_bytes))
            + lip_bytes + audio_bytes)


#: LipGenerator's analysis rate. See: docs/commentary/asset_convert_audio.md#lipgenerator-job-loop
LIP_RATE = 16000


#: Voice lines one ffmpeg run decodes. See: docs/commentary/asset_convert_audio.md#voice-batch-decode
DECODE_BATCH = 16


def _wav_outputs(wav_path: Path, lip_wav: 'Path | None', stream: str = '') -> list:
    """ffmpeg output arguments: mono 16-bit `wav_path` at 44.1 kHz, plus `lip_wav` at LIP_RATE when given."""
    picks = ['-map', stream] if stream else []
    out = picks + ['-ac', '1', '-ar', '44100', '-c:a', 'pcm_s16le', str(wav_path)]
    if lip_wav:
        out += picks + ['-ac', '1', '-ar', str(LIP_RATE), '-c:a', 'pcm_s16le', str(lip_wav)]
    return out


def _made(items) -> bool:
    """Whether every (src, wav, lip wav or None) of `items` has its decoded files."""
    return all(wav.is_file() and (lip is None or lip.is_file()) for _src, wav, lip in items)


def _decode_wavs(ffmpeg: str, src_path, wav_path: Path, lip_wav: 'Path | None') -> bool:
    """One ffmpeg run decoding one source (an archived one on stdin); True when its files were made."""
    src_arg, src_bytes = source_files.ffmpeg_input(src_path)
    cmd = [ffmpeg, '-y', '-i', src_arg] + _wav_outputs(wav_path, lip_wav)
    r = subprocess.run(cmd, input=src_bytes, capture_output=True, timeout=60, **POPEN_FLAGS)
    return r.returncode == 0 and _made([(src_path, wav_path, lip_wav)])


def _decode_batch(ffmpeg: str, items) -> bool:
    """One ffmpeg run decoding every (src, wav, lip wav or None) of `items`; True when every file was made.

    An archived source is written beside its wav first, since only one input can come on stdin.
    See: docs/commentary/asset_convert_audio.md#voice-batch-decode
    """
    inputs, outputs = [], []
    for i, (src, wav, lip) in enumerate(items):
        src_arg, src_bytes = source_files.ffmpeg_input(src)
        if src_bytes is not None:
            src_arg = str(wav.with_suffix('.src'))
            Path(src_arg).write_bytes(src_bytes)
        inputs += ['-i', src_arg]
        outputs += _wav_outputs(wav, lip, f'{i}:a:0')
    r = subprocess.run([ffmpeg, '-y'] + inputs + outputs, capture_output=True, timeout=60 + 10 * len(items),
                       **POPEN_FLAGS)
    return r.returncode == 0 and _made(items)


def _write_voice(dst_path: Path, xwm_path: Path, lip_bytes: 'bytes | None') -> Path:
    """Write the encoded line to `dst_path` (a .fuz when it has lip bytes, else beside it as .xwm) through
    `output_files.write_output`; the file written."""
    if dst_path.suffix.lower() == '.fuz' and not lip_bytes:
        dst_path = dst_path.with_suffix('.xwm')
    if dst_path.suffix.lower() != '.fuz':
        output_files.write_output(dst_path, xwm_path.read_bytes())
        return dst_path
    output_files.write_output(dst_path, pack_fuz(lip_bytes, xwm_path.read_bytes()))
    stale = dst_path.with_suffix('.xwm')
    if stale.exists():
        stale.unlink()
    return dst_path


def finish_voice(wav_path: Path, lip_wav: 'Path | None', dst_path, encoder: XwmaEncoder,
                 lipgen: 'LipWorker | None' = None, lip_text: 'str | None' = None,
                 lip_src: 'Path | None' = None) -> bool:
    """Lip-sync, encode and write one decoded line to `dst_path`; True when written.

    The lip track is the source's own `lip_src` converted, else LipGenerator's. A .fuz whose lip track fails
    is written as .xwm; a stale .xwm of a line now written as .fuz is removed.
    """
    dst_path = Path(dst_path)
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    if lip_src is not None:
        lip_bytes = skyrim_lip(source_files.read_bytes(lip_src))
    else:
        lip_bytes = lipgen.lip(lip_wav, lip_text) if lip_wav and lipgen else None
    xwm_path = wav_path.with_suffix('.xwm')
    if not encoder.encode(wav_path, xwm_path):
        return False
    return output_files.exists(_write_voice(dst_path, xwm_path, lip_bytes))


def _lip_wav(tmp_dir: Path, stem: str, dst_path, lip: bool) -> 'Path | None':
    """Where a line's 16 kHz lip input goes when its .fuz gets a lip track, else None."""
    return tmp_dir / f'{stem}l.wav' if lip and Path(dst_path).suffix.lower() == '.fuz' else None


def convert_file_to_xwm(src_path, dst_path, ffmpeg: str,
                         xwmaencode: 'str | XwmaEncoder | None' = None,
                         lipgen: 'LipWorker | None' = None,
                         lip_text: 'str | None' = None) -> bool:
    """Convert one source (real or archived) to `dst_path`: .xwm, or .fuz with `lip_text`; True when written.

    ffmpeg makes a mono 44.1 kHz WAV in a private temp dir, then finish_voice. `xwmaencode` is the exe or an
    XwmaEncoder; without one nothing is written.
    """
    if not xwmaencode:
        return False
    encoder = xwmaencode if isinstance(xwmaencode, XwmaEncoder) else XwmaEncoder(xwmaencode)
    tmp_dir = Path(tempfile.mkdtemp(prefix='voice_', dir=tool_temp()))
    wav_path = tmp_dir / 'voice.wav'
    lip_wav = _lip_wav(tmp_dir, 'voice', dst_path, bool(lipgen and lip_text))
    try:
        return (_decode_wavs(ffmpeg, src_path, wav_path, lip_wav)
                and finish_voice(wav_path, lip_wav, dst_path, encoder, lipgen, lip_text))
    except (subprocess.TimeoutExpired, OSError):
        return False
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


# ---------------------------------------------------------------------------
# Batch sound conversion
# ---------------------------------------------------------------------------

def convert_sounds(
    source_file: str,
    extract_dir: str = 'export',
    output_dir: str = 'output',
    ffmpeg_path: str = 'ffmpeg',
    formid_index: int = 1,
) -> dict:
    """Convert all extracted sounds (MP3/WAV → XWM) with multi-threaded ffmpeg.

    Handles two distinct subtrees under ``extract_dir/<source_name>/sound/``:

    * ``sound/Voice/`` — reorganised into TES5 voice layout via
      :func:`organize_voice_files` (race/gender folders → VoiceType folders,
      FormIDs shifted by *formid_index*).
    * Everything else — ENCODED to xWMA under
      ``output/<source_name>/sound/tes4/``. SSE has no MP3 support (no '.mp3'
      string in the exe) and does not play raw PCM .wav for actor sounds; the
      SNDR record still names .wav, exactly as vanilla does, and the engine
      resolves it to the .xwm on disk.

    Args:
        source_file:   Plugin filename (e.g. 'Oblivion.esm').
        extract_dir:   Root extraction directory (default: export).
        output_dir:    Final output root (default: output).
        ffmpeg_path:   Path to ffmpeg executable (default: 'ffmpeg' from PATH).
        formid_index:  Load-order index byte for this plugin (default 1 —
                       Oblivion.esm is index 1 when Skyrim.esm is master 0).

    Returns:
        dict with keys: converted, copied, failed, total.
    """
    extract_dir = Path(extract_dir)
    output_dir  = Path(output_dir)
    source_name = Path(source_file).name

    print('\n' + '=' * 60)
    print('Sound Conversion')
    print('=' * 60)

    snd_src = _asset_root(extract_dir, source_name) / 'sound'
    if not source_files.is_dir(snd_src):
        print(f'  No sound directory found at {snd_src}')
        return {'converted': 0, 'copied': 0, 'failed': 0, 'total': 0}

    snd_dst = (_out_root(output_dir, source_name, extract_dir) / 'sound'
               / namespace_for(record_dir(extract_dir, source_name)))
    ffmpeg    = find_ffmpeg(ffmpeg_path)

    voice_source = _read_text(record_dir(extract_dir, source_name) / VOICE_SOURCE_NAME)
    same_source = _made_from(_out_root(output_dir, source_name, extract_dir), source_name) == voice_source
    print('\n  [Voice files]')
    voice_stats = organize_voice_files(
        source_dir=_asset_root(extract_dir, source_name),
        dest_dir=_out_root(output_dir, source_name, extract_dir),
        plugin_name=source_name,
        copy=True,
        convert_audio=(ffmpeg is not None),
        ffmpeg_path=ffmpeg_path,
        formid_index=formid_index,
        voice_map=find_voice_map(output_dir, source_name),
        lip_text=find_lip_text(output_dir, source_name),
        voice_source=voice_source,
        voice_copies=find_voice_copies(output_dir, source_name),
        master_lines={master: (lines, find_voice_map(output_dir, master), find_voice_copies(output_dir, master))
                      for master, lines in overridden_lines(record_dir(extract_dir, source_name)).items()},
    )

    # ── Non-voice sounds: keep .wav, transcode only .mp3 ────────────────────
    # Non-voice (actor/effect) sounds are PCM .wav in BOTH games, so the file
    # extension must survive the copy unchanged.
    #
    # An earlier version encoded these to xWMA on the theory that "SSE only
    # plays xWMA, and vanilla ANAMs name .wav because the engine substitutes
    # the extension". Both halves are wrong, and together they made every
    # creature silent:
    #   * Vanilla ships real PCM .wav for these. The cached vanilla asset
    #     sound/fx/npc/bear/npc_bear_idlerooting_01.wav is RIFF/WAVE with
    #     wFormatTag=0x1 (PCM, 32 kHz mono) — not xWMA. Vanilla ANAM names
    #     .wav because a .wav is genuinely there.
    #   * No extension substitution exists. The only exe code touching the
    #     ".wav"/".xwm"/".fuz" string trio (0x140512485, GOG build) is the
    #     sound\ / data\sound\ PATH-PREFIX helper; the other .xwm strings are
    #     music paths and the BSA archive-type table. Nothing rewrites a .wav
    #     reference into .xwm.
    # So renaming the files to .xwm left all ~2000 SNDR ANAMs pointing at
    # paths with no file behind them. Only VOICE lines are xWMA/.fuz (that
    # path is separate, above, and keeps its own encoding).
    #
    # MP3 still has to go: the SSE exe contains no '.mp3' string at all. Those
    # transcode to PCM .wav, which is what vanilla would have shipped.
    print('\n  [Non-voice sounds]')
    jobs = _non_voice_jobs(snd_src, snd_dst, same_source)
    count = failed = copied = 0
    if not jobs:
        print('  No non-voice sound files to convert (all already present).')
    else:
        count, failed, copied = _encode_sounds(jobs, ffmpeg)
        print(f'  Copied {copied} sounds'
              + (f', transcoded {count} mp3 -> wav' if count else '')
              + (f', {failed} FAILED' if failed else ''))

    non_voice = copied + count
    total = voice_stats.get('organized', 0) + non_voice
    print(
        f'\n  Sound conversion complete: '
        f'{non_voice} non-voice | '
        f'{voice_stats.get("organized", 0)} voice organised to TES5 layout'
    )
    return {'converted': count, 'copied': total,
            'failed': voice_stats.get('errors', 0) + failed,
            'total': total}


def _voice_version(voice_source: str) -> str:
    """What the version file of voice lines made now from `voice_source` holds."""
    return f'{VOICE_OUTPUT_VERSION} {voice_source}'.strip()


def voices_current(output_dir, source_name: str, extract_dir) -> bool:
    """Whether a plugin's converted voice lines are kept by its next sound conversion, rather than all made again."""
    made = ledger_file(_out_root(output_dir, source_name, extract_dir), source_name + VOICE_VERSION_SUFFIX)
    return _read_text(made) == _voice_version(_read_text(record_dir(extract_dir, source_name) / VOICE_SOURCE_NAME))


def _made_from(dest_dir, plugin_name) -> str:
    """The voice source `dest_dir`'s sounds were last made from: what its version file holds after the version."""
    return _read_text(ledger_file(dest_dir, plugin_name + VOICE_VERSION_SUFFIX)).partition(' ')[2]


def _non_voice_jobs(snd_src, snd_dst, keep: bool) -> list:
    """(source, destination) per non-voice sound, less those in the output already when `keep`; an mp3 lands as wav."""
    jobs = []
    for rel in source_files.relative_paths(snd_src):
        if rel.parts[0].lower() == 'voice' and len(rel.parts) > 1:
            continue
        src = snd_src / rel
        dst = snd_dst / (rel.with_suffix('.wav') if src.suffix.lower() == '.mp3' else rel)
        if not (keep and output_files.exists(dst)):
            jobs.append((src, dst))
    return jobs


def _encode_sounds(jobs, ffmpeg) -> tuple:
    """(transcoded, failed, copied) after copying each non-voice (src, dst) job, mp3s transcoded to wav."""
    count = failed = copied = 0
    need_ffmpeg = any(s.suffix.lower() == '.mp3' for s, _ in jobs)
    if need_ffmpeg and not ffmpeg:
        print('  WARNING: ffmpeg not found — .mp3 sounds will be copied '
              'unconverted and will NOT play in SSE.')

    def _encode(job):
        """None when copied, else whether ffmpeg produced the wav."""
        src, dst = job
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.suffix.lower() != '.mp3':
            source_files.copy_to(src, dst)
            return None
        if not ffmpeg:
            source_files.copy_to(src, dst.with_suffix(src.suffix))
            return None
        src_arg, src_bytes = source_files.ffmpeg_input(src)
        r = subprocess.run(
            [ffmpeg, '-y', '-loglevel', 'error', '-i', src_arg,
             '-acodec', 'pcm_s16le', str(dst)],
            input=src_bytes, capture_output=True, timeout=120, **POPEN_FLAGS)
        return r.returncode == 0 and dst.is_file() and dst.stat().st_size > 0

    with ThreadPoolExecutor(max_workers=worker_count()) as pool:
        for ok in pool.map(_encode, jobs):
            if ok is None:
                copied += 1
            elif ok:
                count += 1
            else:
                failed += 1
    return count, failed, copied


# ---------------------------------------------------------------------------
# TES4 voice file organisation (TES4 layout → TES5 layout)
# ---------------------------------------------------------------------------

#: Oblivion voice filename. See: docs/commentary/asset_convert_audio.md#voice-file-naming-prefix
VOICE_FILENAME_RE = re.compile(
    r'^(.+)_([0-9a-fA-F]{8})_(\d+)\.(mp3|ogg|wav|xwm|fuz)$',
    re.IGNORECASE,
)


def load_voice_map(map_path) -> dict:
    """Load the importer's `<esm>.voicemap.txt`.

    Returns {info_fid24: (prefix, [target_vtyp_edids])}. The optional
    tab-separated VTYP list names the folder(s) the line's speaker resolves to
    when that differs from the Oblivion source race folder (e.g. Arvena Thelas
    is a Dark Elf but her recordings sit under high elf/f/). Empty list = keep
    the source race folder (generic lines are recorded per race, correctly)."""
    voice_map = {}
    with open(map_path, encoding='utf-8') as f:
        for line in f:
            line = line.rstrip('\n')
            if not line or line.startswith('#') or '=' not in line:
                continue
            fid_hex, value = line.split('=', 1)
            if '\t' in value:
                prefix, vt = value.split('\t', 1)
                vtyps = [v for v in vt.split(',') if v]
            else:
                prefix, vtyps = value, []
            try:
                voice_map[int(fid_hex, 16) & 0xFFFFFF] = (prefix, vtyps)
            except ValueError:
                continue
    return voice_map


def find_voice_map(output_dir, source_name) -> 'dict | None':
    """Load the voicemap the importer kept in the converted ESM's ledger, if present."""
    map_path = plugin_ledger_file(_out_root(output_dir, source_name) / source_name, VOICEMAP_SUFFIX)
    if map_path.exists():
        return load_voice_map(map_path)
    return None


def find_voice_copies(output_dir, source_name) -> dict:
    """{source INFO low 24 bits: (prefix, low 24 bits) of its ambient conversation copy}; {} when there is none.

    See: docs/commentary/tes5_import_ambient_conversations.md#voice-files
    """
    path = plugin_ledger_file(_out_root(output_dir, source_name) / source_name, VOICECOPIES_SUFFIX)
    rows = (line.partition('=') for line in _read_text(path).splitlines() if not line.startswith('#'))
    return {int(fid, 16): (name.partition('\t')[0], int(name.partition('\t')[2], 16)) for fid, _eq, name in rows if name}


def load_lip_text(map_path) -> dict:
    """Load the importer's `<esm>.liptext.txt`.

    Returns {(info_fid24, resp_num): spoken text}. Lines are
    `<fid24 hex>_<resp_num>=<text>` with backslash escapes (\\ \n \r \t).
    """
    lip_text = {}
    with open(map_path, encoding='utf-8') as f:
        for line in f:
            line = line.rstrip('\n')
            if not line or line.startswith('#') or '=' not in line:
                continue
            key, text = line.split('=', 1)
            if '_' not in key:
                continue
            fid_hex, _, num = key.rpartition('_')
            try:
                fid24 = int(fid_hex, 16) & 0xFFFFFF
                resp_num = int(num)
            except ValueError:
                continue
            text = (text.replace('\\\\', '\x00').replace('\\n', '\n')
                    .replace('\\r', '\r').replace('\\t', '\t')
                    .replace('\x00', '\\'))
            lip_text[(fid24, resp_num)] = text
    return lip_text


def find_lip_text(output_dir, source_name) -> 'dict | None':
    """Load the lip transcript map the importer kept in the converted ESM's ledger, if present."""
    map_path = plugin_ledger_file(_out_root(output_dir, source_name) / source_name, LIPTEXT_SUFFIX)
    if map_path.exists():
        return load_lip_text(map_path)
    return None


from asset_convert.audio.audio_falloutnv import (folder_gender,
                                                  is_fallout_voice_root,
                                                  load_voice_type_edids,
                                                  voice_type_edid)
from asset_convert.audio.radio_songs_falloutnv import radio_songs
from asset_convert.audio.voice_races import (load_race_voices,
                                             voice_key,
                                             vtyp_edid as _vtyp_edid)

_VOICE_OUTPUT_EXTS = frozenset(('.fuz', '.xwm', '.wav', '.mp3', '.ogg', '.lip'))


def _voice_decoder(voice_root) -> str:
    """ffmpeg decoder this voice tree needs, or '' when plain MP3/WAV.

    See: docs/commentary/asset_convert_audio.md#which-ffmpeg-a-run-uses
    """
    return 'vorbis' if source_files.files_under(voice_root, '.ogg') else ''


def _subdirs(folder) -> list:
    """The folders directly in `folder`, real or in the source view."""
    return [Path(folder, n) for n in source_files.listdir(folder)
            if source_files.is_dir(Path(folder, n))]


def _resolve_voice_type(race: str, gender: str, fallout: bool,
                        race_voices, unmapped_races: set,
                        fnv_edids: dict = None) -> str:
    """VTYP EditorID a source voice folder maps to.

    A FO3/FNV folder IS the voice type. Oblivion resolves the race through the
    RACE records the importer built its VTYPs from -- the plugin's own and its
    masters' -- falling back to a synthesised name recorded in *unmapped_races*.

    See: docs/commentary/asset_convert_audio.md#race-identity-spans-the-masters
    """
    if fallout:
        return voice_type_edid(race, fnv_edids)
    if race.lower() == PLAYER_VOICE.lower():
        return PLAYER_VOICE
    key = race_voices.folder_key(race)
    if key:
        return _vtyp_edid(key, gender)
    unmapped_races.add((race, gender))
    return _vtyp_edid(voice_key(race), gender)


def voice_destination(m, voice_map, voice_type, lip_text, ffmpeg,
                       lipgenerator, lip_src=None):
    """(dst_name, destination VTYPs, transcript, source lip) for one source filename.

    The prefix comes from the CONVERTED records via *voice_map*, keyed on the
    24-bit InfoFormID; the source's own .lip `lip_src`, else a transcript,
    yields lip-synced .fuz, otherwise .xwm. A radio's line has no lips.
    Oblivion holds ONE take per VOICE, so a multi-speaker line emits only into
    the VTYP this source folder speaks for -- all of them when none is its own.

    See: docs/commentary/asset_convert_audio.md#vnam-voice-routing
    """
    prefix, src_ext = m.group(1), m.group(4).lower()
    fid24 = int(m.group(2), 16) & 0xFFFFFF
    targets = []
    if voice_map and voice_map.get(fid24) is not None:
        prefix, targets = voice_map[fid24]
    if RADIO_VOICE in targets:
        lip_src = lip_text = None
    text = None
    dst_ext = src_ext
    if ffmpeg and src_ext in ('mp3', 'ogg', 'wav'):
        if lip_src is None and lipgenerator and lip_text:
            text = lip_text.get((fid24, int(m.group(3))))
        dst_ext = 'fuz' if text or lip_src else 'xwm'
    else:
        lip_src = None
    dst_name = f'{prefix}_{fid24:08x}_{m.group(3)}.{dst_ext}'.lower()
    return dst_name, [v for v in targets if v == voice_type] or targets, text, lip_src


def _voice_leaf_dirs(race_dir, fallout: bool) -> list:
    """Directories holding this voice folder's recordings."""
    if fallout:
        return [race_dir]
    return _subdirs(race_dir)


def prune_stale_voice_files(touched_dirs: set, intended: set,
                             plugin_roots: 'set | None' = None) -> list:
    """Delete voice files this run did not intend to produce.

    `plugin_roots` are the `Sound/Voice/<plugin>` directories this run owns;
    their VTYP subfolders are swept too, since a voice-type relocation empties
    the old folder entirely. Only files with a voice extension are removed.
    The .xwm of an intended .fuz stays while there is no such .fuz: its lip track failed.
    Files only the plugin's archives hold are swept too (`output_files`).
    See: docs/commentary/asset_convert_audio.md#pruning-stale-voice-output
    """
    sweep = {os.path.normcase(str(d)): Path(d) for d in touched_dirs}
    for root in (plugin_roots or ()):
        for rel in output_files.files_under(root):
            if '\\' in rel:
                sub = Path(root).resolve() / rel.split('\\', 1)[0]
                sweep.setdefault(os.path.normcase(str(sub)), sub)
    without_lips = {p.with_suffix('.xwm') for p in map(Path, intended)
                    if p.suffix.lower() == '.fuz' and not output_files.exists(p)}
    wanted = {os.path.normcase(str(p)) for p in without_lips.union(intended)}
    removed = []
    for key in sorted(sweep):
        d = sweep[key]
        found = output_files.files_under(d)
        for name in sorted(rel for rel in found if '\\' not in rel):
            f = Path(found[name]) if isinstance(found[name], str) else d / name
            if f.suffix.lower() not in _VOICE_OUTPUT_EXTS or os.path.normcase(str(f)) in wanted:
                continue
            try:
                output_files.discard(f)
                removed.append(f)
            except OSError as exc:
                print(f'  WARN could not remove stale {f.name}: {exc}')
    return removed


def _find_voice_tools(convert_audio, voice_root, ffmpeg_path,
                      xwmaencode_path, lipgenerator_path, lip_text):
    """(ffmpeg, xwmaencode, lipgenerator) for this run, each None when unused.

    Raises RuntimeError when conversion is requested but ffmpeg is absent.
    """
    if not convert_audio:
        return None, None, None
    decoder = _voice_decoder(voice_root)
    ffmpeg = find_ffmpeg(ffmpeg_path, need_decoder=decoder)
    if not ffmpeg:
        raise RuntimeError(
            f'no ffmpeg with the {decoder or "mp3"} decoder: '
            'external/ffmpeg/ffmpeg.exe is missing or stale -- rebuild it '
            'with python tools/generators/build_ffmpeg.py')
    xwmaencode = xwmaencode_path or find_xwmaencode()
    if xwmaencode:
        print('  ffmpeg + xWMAEncode found -- converting MP3 -> WAV -> XWM '
              '(proper xWMA)')
    else:
        print('  WARNING: xWMAEncode.exe not found -- falling back to ffmpeg '
              'ASF container')
        print('           Voice audio may not play in Skyrim! See README for '
              'xWMAEncode setup.')
    lipgenerator = None
    if lip_text:
        lipgenerator = lipgenerator_path or find_lipgenerator()
        if lipgenerator:
            print(f'  LipGenerator found -- generating .lip sync tracks, '
                  f'packing voice as .fuz ({len(lip_text)} transcripts)')
        else:
            print('  WARNING: LipGenerator.exe not found (SSE Tools/LipGen) '
                  '-- voice converts without lip sync (.xwm only)')
    return ffmpeg, xwmaencode, lipgenerator


def _lip_worker_pool(lipgenerator, conversion_jobs):
    """(n_workers, lip workers, lip_pool_dir) for the transcode stage; no workers when no job has a transcript.

    Stock LipGenerator instances serialize machine-wide on a named Fonix mutex
    (~8 lips/s total), so each worker gets its own mutex-renamed copy.

    See: docs/commentary/asset_convert_audio.md#lipgenerator-fonix-mutex
    """
    if not (lipgenerator and any(job[2] for job in conversion_jobs)):
        return _WORKER_COUNT, [], None
    lip_pool_dir = Path(tempfile.mkdtemp(prefix='lipgen_pool_', dir=tool_temp()))
    workers = build_lipgen_pool(lipgenerator, lip_pool_dir, _LIP_WORKER_COUNT)
    print(f'  LipGenerator: {len(workers)} parallel copies'
          + (', one process each across its jobs' if workers[0].looping else '') if len(workers) > 1
          else '  WARNING: unrecognised LipGenerator.exe layout -- running '
               'unpatched; lip generation serializes at ~8 lips/s')
    return _LIP_WORKER_COUNT, workers, lip_pool_dir


def _copy_one(job, copy) -> str:
    """Copy (or move) one job that needs no transcode; 'ok' or 'exception:..'."""
    src_path, dst_path = job[:2]
    try:
        dst_path.parent.mkdir(parents=True, exist_ok=True)
        if copy:
            source_files.copy_to(src_path, dst_path)
        else:
            shutil.move(str(src_path), dst_path)
        return 'ok'
    except Exception as e:
        return f'exception:{e}'


def _finish_line(job, item, decoded: bool, ffmpeg, encoder, lip_pool) -> str:
    """Decode one line when its batch could not, then finish it; 'ok'/'error'/'exception:..'."""
    src_path, dst_path, text, lip_src = job
    _src, wav, lip_wav = item
    lipgen = lip_pool.get() if lip_wav is not None else None
    try:
        ok = ((decoded or _decode_wavs(ffmpeg, src_path, wav, lip_wav))
              and finish_voice(wav, lip_wav, dst_path, encoder, lipgen, text, lip_src))
        return 'ok' if ok else 'error'
    except (subprocess.TimeoutExpired, OSError):
        return 'error'
    except Exception as e:
        return f'exception:{e}'
    finally:
        if lipgen is not None:
            lip_pool.put(lipgen)


def _convert_batch(batch, ffmpeg, encoders, lip_pool) -> list:
    """'ok'/'error'/'exception:..' per (src, dst, text) of `batch`, decoded in one ffmpeg run where it can be.

    A batch one ffmpeg run cannot decode whole (an unreadable source fails the run) is decoded line by line.
    See: docs/commentary/asset_convert_audio.md#voice-batch-decode
    """
    if encoders is None:
        return ['error'] * len(batch)
    tmp_dir = Path(tempfile.mkdtemp(prefix='voice_', dir=tool_temp()))
    encoder = encoders.get()
    try:
        items = [(src, tmp_dir / f'{i}.wav', _lip_wav(tmp_dir, str(i), dst, bool(text and lip_pool is not None)))
                 for i, (src, dst, text, _lip) in enumerate(batch)]
        try:
            whole = _decode_batch(ffmpeg, items)
        except (subprocess.TimeoutExpired, OSError):
            whole = False
        return [_finish_line(job, item, whole, ffmpeg, encoder, lip_pool) for job, item in zip(batch, items)]
    finally:
        encoders.put(encoder)
        shutil.rmtree(tmp_dir, ignore_errors=True)


def _tasks(conversion_jobs, ffmpeg) -> list:
    """(transcode?, jobs) tasks: transcodes DECODE_BATCH lines at a time, every other job alone."""
    def transcodes(job):
        """Whether `job` is decoded and encoded rather than copied."""
        return bool(ffmpeg) and job[1].suffix in ('.xwm', '.fuz')
    lines = [job for job in conversion_jobs if transcodes(job)]
    return ([(True, lines[i:i + DECODE_BATCH]) for i in range(0, len(lines), DECODE_BATCH)]
            + [(False, [job]) for job in conversion_jobs if not transcodes(job)])


def _encoder_queue(xwmaencode, count: int):
    """A queue of `count` XwmaEncoders for the voice threads, or None without xWMAEncode."""
    if not xwmaencode:
        return None
    encoders = queue.Queue()
    for encoder in encoder_pool(xwmaencode, count):
        encoders.put(encoder)
    return encoders


def _count(stats, job, result: str, done: int, total: int) -> None:
    """Fold one job's result into `stats`, printing progress and the first errors."""
    stats['organized' if result == 'ok' else 'errors'] += 1
    if done % VOICE_PROGRESS_EVERY == 0:
        print(f'    {done}/{total} voice files', flush=True)
    if result != 'ok' and stats['errors'] <= 5:
        print('    ERROR: ' + (result[10:] if result.startswith('exception:') else f'ffmpeg failed on {job[0].name}'))


def _run_conversion_jobs(conversion_jobs, stats, tools, copy):
    """Run every conversion job on a thread pool, accumulating into *stats*.

    *tools* is (ffmpeg, xwmaencode, lipgenerator); the LipGenerator and xWMAEncode pools are built here and
    torn down before returning.
    """
    ffmpeg, xwmaencode, lipgenerator = tools
    n_workers, workers, lip_pool_dir = _lip_worker_pool(lipgenerator, conversion_jobs)
    lip_pool = queue.Queue() if workers else None
    for worker in workers:
        lip_pool.put(worker)
    encoders = _encoder_queue(xwmaencode, n_workers)
    print(f'  Processing {len(conversion_jobs)} voice files '
          f'({n_workers} workers)...')
    try:
        with ThreadPoolExecutor(max_workers=n_workers) as pool:
            futures = {pool.submit(_convert_batch, jobs, ffmpeg, encoders, lip_pool) if transcode
                       else pool.submit(lambda j: [_copy_one(j[0], copy)], jobs): jobs
                       for transcode, jobs in _tasks(conversion_jobs, ffmpeg)}
            done = 0
            for fut in as_completed(futures):
                for job, result in zip(futures[fut], fut.result()):
                    done += 1
                    _count(stats, job, result, done, len(conversion_jobs))
    finally:
        for worker in workers + (list(encoders.queue) if encoders else []):
            worker.close()
        if lip_pool_dir is not None:
            shutil.rmtree(lip_pool_dir, ignore_errors=True)


def _voice_root(source_dir: Path) -> Path:
    """`source_dir`'s `sound/voice` folder, in whatever case the tree spells it.

    See: docs/commentary/asset_convert_texture.md#case-blind-lookups
    """
    return (find_nocase(source_dir, 'sound', 'voice', kind=source_files.is_dir)
            or source_dir / 'sound' / 'voice')


def _own_voice_dirs(voice_root: Path, plugin_name) -> list:
    """The `sound/Voice/<plugin>` folders `plugin_name`'s lines are in: its own
    (any case), as the game looks them up; every folder when no plugin is named.

    See: docs/commentary/asset_convert_audio.md#own-voice-folder
    """
    dirs = _subdirs(voice_root)
    if not plugin_name:
        return dirs
    return [d for d in dirs if d.name.casefold() == plugin_name.casefold()]


def _voice_folders(voice_root: Path, source_dir: Path, plugin_name, race_voices,
                   unmapped_races: set):
    """Yield (plugin folder, VTYP EditorID, source folder) per race/gender voice folder.

    The one place a recording's voice type is decided: the audio stage files
    each recording by it and the importer gates voiced lines by it.
    See: docs/commentary/tes5_import_dialogue.md#recorded-voice-gate
    """
    for plugin_dir in _own_voice_dirs(voice_root, plugin_name):
        fallout = is_fallout_voice_root(plugin_dir)
        fnv_edids = load_voice_type_edids(source_dir) if fallout else {}
        for race_dir in _subdirs(plugin_dir):
            for gender_dir in _voice_leaf_dirs(race_dir, fallout):
                gender = (folder_gender(race_dir.name) if fallout
                          else gender_dir.name.upper()[:1])
                yield (plugin_name or plugin_dir.name,
                       _resolve_voice_type(race_dir.name, gender, fallout,
                                           race_voices, unmapped_races,
                                           fnv_edids),
                       gender_dir)


def recorded_voice_types(source_dir, plugin_name) -> dict:
    """{INFO FormID low 24 bits: VTYP EditorIDs that hold a recording of it}.

    See: docs/commentary/tes5_import_dialogue.md#recorded-voice-gate
    """
    source_dir = Path(source_dir)
    voice_root = _voice_root(source_dir)
    if not source_files.is_dir(voice_root):
        return {}
    recorded = defaultdict(set)
    for _, voice_type, folder in _voice_folders(
            voice_root, source_dir, plugin_name, load_race_voices(source_dir),
            set()):
        for name in source_files.listdir(folder):
            m = VOICE_FILENAME_RE.match(name)
            if m:
                recorded[int(m.group(2), 16) & 0xFFFFFF].add(voice_type)
    return dict(recorded)


def _normalized_voice_map(voice_map) -> dict:
    """The importer's voicemap as {fid24: (prefix, [vtyps])}, loaded from a path if given."""
    if isinstance(voice_map, (str, Path)):
        voice_map = load_voice_map(voice_map)
    if not voice_map:
        print('  WARNING: no voice map — keeping Oblivion filename prefixes; '
              'lines whose quest/topic EditorIDs were truncated differently '
              'will not play')
        return {}
    print(f'  Voice map: {len(voice_map)} filename prefixes from importer')
    return {k: (v if isinstance(v, tuple) else (v, []))
            for k, v in voice_map.items()}


def _queue_voice_file(src: Path, dst_path: Path, lip: tuple, plan: dict, rank: tuple) -> None:
    """Mark *dst_path* intended and offer `src` as its take; `lip` is (transcript, source lip), `rank` the
    take's `take_rank`, the lowest of which `_pick_takes` keeps.

    See: docs/commentary/asset_convert_audio.md#voice-takes
    """
    parent = plan['dirs'].get(dst_path.parent)
    if parent is None:
        dst_path.parent.mkdir(parents=True, exist_ok=True)
        parent = plan['dirs'][dst_path.parent] = dst_path.parent.resolve()
    plan['intended'].add(parent / dst_path.name)
    plan['touched'].add(parent)
    key = parent / dst_path.name
    if key not in plan['takes'] or rank < plan['takes'][key][0]:
        plan['takes'][key] = (rank, (src, dst_path, *lip))


def _pick_takes(plan: dict) -> list:
    """The jobs of every destination's chosen take, less the ones already present while the version holds.

    Intended is recorded before the exists skip, so the prune keeps a wanted file that needs no rewrite.
    See: docs/commentary/asset_convert_audio.md#pruning-stale-voice-output
    """
    jobs = []
    for _rank, job in plan['takes'].values():
        if plan['keep'] and output_files.exists(job[1]):
            plan['stats']['skipped'] += 1
        else:
            jobs.append(job)
    return jobs


def _plan_voice_folder(folder: Path, out_dir: Path, voice_type: str,
                       plan: dict, maps: tuple, tools: tuple) -> None:
    """Queue every recording in one source race/gender folder into *plan*; a recording's own .lip goes with it.

    `maps` ends with the INFO ids wanted, None for all.
    See: docs/commentary/asset_convert_audio.md#source-lip-conversion
    """
    voice_map, lip_text, authored, wanted = maps
    ffmpeg, _, lipgenerator = tools
    names = source_files.listdir(folder)
    lips = {name[:-4].lower(): folder / name for name in names if name.lower().endswith('.lip')}
    for name in names:
        audio_file = folder / name
        m = VOICE_FILENAME_RE.match(name)
        if name.lower().endswith('.lip') or not source_files.exists(audio_file):
            continue
        if voice_type == PLAYER_VOICE:
            _queue_voice_file(audio_file, out_dir / f'{audio_file.stem}.xwm', (None, None), plan, (0,))
            continue
        if not m:
            plan['stats']['no_match'] += 1
            continue
        if wanted is not None and int(m.group(2), 16) & 0xFFFFFF not in wanted:
            continue
        dst_name, owned, text, lip_src = voice_destination(
            m, voice_map, voice_type, lip_text, ffmpeg, lipgenerator, lips.get(audio_file.stem.lower()))
        fid24 = int(m.group(2), 16) & 0xFFFFFF
        for od in ([out_dir.parent / vt for vt in owned] if owned
                   else [out_dir]):
            rank = take_rank(od == out_dir, m.group(1), fid24, authored, audio_file)
            _queue_voice_file(audio_file, od / dst_name, (text, lip_src), plan, rank)
            if fid24 in plan['shared']:
                prefix, copy = plan['shared'][fid24]
                plan['copies'][od / dst_name] = od / f'{prefix}_{copy:08x}_{m.group(3)}{Path(dst_name).suffix}'.lower()


def _copy_shared_lines(plan: dict, made: set) -> int:
    """Copy each converted line an ambient conversation also speaks to that copy's name; returns the count.

    A copy already present stays unless its line was converted anew (`made`).  A line whose lip track failed is an .xwm.
    See: docs/commentary/tes5_import_ambient_conversations.md#voice-files
    """
    copied = 0
    for line, copy in plan['copies'].items():
        if not output_files.exists(line):
            line, copy = line.with_suffix('.xwm'), copy.with_suffix('.xwm')
        plan['intended'].add(plan['dirs'][copy.parent] / copy.name)
        if output_files.exists(line) and (line in made or not output_files.exists(copy)):
            output_files.write_output(copy, output_files.read_bytes(line))
            copied += 1
    return copied


def _finish_voice_run(plan: dict, unmapped_races: set, prune: bool) -> dict:
    """Report unmapped races, prune stale outputs, print and return the stats."""
    stats = plan['stats']
    if unmapped_races:
        print('  Warning: unmapped race/gender combos (synthesised folder names):')
        for r, g in sorted(unmapped_races):
            print(f'    {r}/{g}')
    pruned = prune_stale_voice_files(plan['touched'], plan['intended'],
                                      plan['roots']) if prune else []
    print(f'  Voice files: {stats["organized"]} organised, '
          f'{stats["skipped"]} already present, '
          f'{stats["shared"]} shared copies, '
          f'{len(pruned)} stale pruned, '
          f'{stats["errors"]} errors, '
          f'{stats["no_match"]} unrecognised names')
    return {**stats, 'pruned': len(pruned), 'unmapped_races': unmapped_races}


def _plan_owner(owner, trees: tuple, races: tuple, plan: dict, maps: tuple, tools: tuple) -> None:
    """Queue the recordings in the voice folder of plugin `owner` (every folder for None); `trees` is
    (voice root, source folder, output folder), `races` (race voices, the unmapped ones found)."""
    voice_root, source_dir, dest_dir = trees
    for plugin, voice_type, folder in _voice_folders(voice_root, source_dir, owner, *races):
        out_dir = dest_dir / 'sound' / 'Voice' / plugin / voice_type
        out_dir.mkdir(parents=True, exist_ok=True)
        plan['roots'].add(out_dir.parent)
        _plan_voice_folder(folder, out_dir, voice_type, plan, maps, tools)


def _plan_master_lines(master_lines: dict, trees: tuple, races: tuple, plan: dict, authored: dict, tools: tuple) -> None:
    """Queue the recordings shipped for the master lines the plugin overrides, named as the master's import names them.

    See: docs/commentary/asset_convert_audio.md#master-voices
    """
    for master, (lines, voice_map, copies) in master_lines.items():
        if _own_voice_dirs(trees[0], master):
            print(f'  Lines of {master} this plugin overrides:')
            plan['shared'] = copies
            maps = (_normalized_voice_map(voice_map), lines, authored, {fid24 for fid24, _response in lines})
            _plan_owner(master, trees, races, plan, maps, tools)


def organize_voice_files(
    source_dir,
    dest_dir,
    plugin_name=None,
    copy=True,
    convert_audio=True,
    ffmpeg_path='ffmpeg',
    formid_index: int = 1,
    xwmaencode_path: 'str | None' = None,
    voice_map: 'dict | str | None' = None,
    lip_text: 'dict | str | None' = None,
    lipgenerator_path: 'str | None' = None,
    prune: bool = True,
    voice_source: str = '',
    voice_copies: 'dict | None' = None,
    master_lines: 'dict | None' = None,
) -> dict:
    """Reorganise extracted TES4 voice files into the TES5 directory layout.

    `<source>/sound/Voice/<plugin>/<Race>/<Gender>/<topic>_<infoFID>_<idx>.mp3`
    becomes `<dest>/Sound/Voice/<plugin>/<VoiceType>/<prefix>_<infoFID>_<idx>.fuz`.
    `voice_map` / `lip_text` are the importer's maps or their paths; `master_lines` is
    {master: (its lines the plugin overrides, its voicemap, its copies)}. Returns the stats.

    See: docs/commentary/asset_convert_audio.md#voice-file-naming-prefix
    and docs/commentary/asset_convert_audio.md#pruning-stale-voice-output
    """
    source_dir, dest_dir = Path(source_dir), Path(dest_dir)
    voice_map = _normalized_voice_map(voice_map)
    if isinstance(lip_text, (str, Path)):
        lip_text = load_lip_text(lip_text)
    voice_root = _voice_root(source_dir)
    if not source_files.is_dir(voice_root):
        print(f'  Voice directory not found: {voice_root}')
        return {'organized': 0, 'skipped': 0, 'no_match': 0, 'errors': 0,
                'unmapped_races': set()}
    tools = _find_voice_tools(convert_audio, voice_root, ffmpeg_path,
                              xwmaencode_path, lipgenerator_path, lip_text or master_lines)
    version_file = ledger_file(dest_dir, (plugin_name or 'voice') + VOICE_VERSION_SUFFIX)
    version = _voice_version(voice_source)
    plan = {'stats': {'organized': 0, 'skipped': 0, 'no_match': 0, 'errors': 0},
            'shared': voice_copies or {}, 'copies': {}, 'takes': {}, 'intended': set(), 'touched': set(), 'roots': set(), 'dirs': {},
            'keep': _read_text(version_file) == version}
    unmapped_races: set = set()
    race_voices = load_race_voices(source_dir)
    if race_voices:
        print(f'  Plugin races: {len(race_voices.keys)} voice identities '
              f'from {len(race_voices.by_race_edid)} RACE records')
    authored, trees, races = authored_prefixes(source_dir), (voice_root, source_dir, dest_dir), (race_voices, unmapped_races)
    _plan_owner(plugin_name, trees, races, plan, (voice_map, lip_text, authored, None), tools)
    _plan_master_lines(master_lines or {}, trees, races, plan, authored, tools)
    for song, line in radio_songs(source_dir, dest_dir, plugin_name or ''):
        _queue_voice_file(song, line, (None, None), plan, (0,))
    jobs = _pick_takes(plan)
    if jobs:
        _run_conversion_jobs(jobs, plan['stats'], tools, copy)
    plan['stats']['shared'] = _copy_shared_lines(plan, {job[1] for job in jobs})
    version_file.parent.mkdir(parents=True, exist_ok=True)
    version_file.write_text(version, encoding='utf-8')
    return _finish_voice_run(plan, unmapped_races, prune)


def _read_text(path: Path) -> str:
    """`path`'s text, stripped; empty when it cannot be read."""
    try:
        return path.read_text(encoding='utf-8').strip()
    except OSError:
        return ''
