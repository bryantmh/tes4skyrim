"""Tests for asset_convert.audio.audio_converter.

Tests cover:
  - find_ffmpeg(): detection on PATH vs missing
  - convert_file_to_xwm(): WAV -> XWM, failure on bad input, zero-size check
  - convert_sounds(): parallel directory batch (with and without ffmpeg)
  - organize_voice_files(): TES4->TES5 layout reorganisation
"""
import struct
import wave
from pathlib import Path

import pytest

from asset_convert import paths
from asset_convert.audio import audio_converter
from asset_convert.audio.audio_converter import (
    VOICE_FILENAME_RE,
    VOICE_OUTPUT_VERSION,
    VOICE_VERSION_SUFFIX,
    _resolve_voice_type,
    convert_file_to_xwm,
    convert_sounds,
    find_ffmpeg,
    find_lipgenerator,
    find_xwmaencode,
    load_lip_text,
    organize_voice_files,
    pack_fuz,
)
from asset_convert.audio.lip_convert import skyrim_lip
from asset_convert.audio.lipgen import FONIX_MUTEX_NAME, LipWorker, build_lipgen_pool
from asset_convert.audio.master_voices import overridden_lines
from asset_convert.audio.voice_races import load_race_voices
from asset_convert.sources import output_files
from asset_convert.game_paths import namespace_for
from output_layout import LIPTEXT_SUFFIX, ledger_file, plugin_ledger_file, record_dir
from script_convert import say_durations

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

FFMPEG = find_ffmpeg()
needs_ffmpeg = pytest.mark.skipif(FFMPEG is None, reason='ffmpeg not on PATH')
XWMAENCODE = find_xwmaencode()
needs_xwmaencode = pytest.mark.skipif(XWMAENCODE is None,
                                      reason='xWMAEncode.exe not found')
LIPGENERATOR = find_lipgenerator()
needs_lipgenerator = pytest.mark.skipif(
    LIPGENERATOR is None, reason='LipGenerator.exe not found (SSE Tools/LipGen)')

# ASF (WMA / XWM) container magic bytes (first 16 bytes)
ASF_MAGIC = bytes([
    0x30, 0x26, 0xB2, 0x75, 0x8E, 0x66, 0xCF, 0x11,
    0xA6, 0xD9, 0x00, 0xAA, 0x00, 0x62, 0xCE, 0x6C,
])


def _make_wav(path: Path, duration_s: float = 0.1, sample_rate: int = 44100) -> Path:
    """Write a minimal silent WAV file; returns *path*."""
    path.parent.mkdir(parents=True, exist_ok=True)
    n_samples = int(sample_rate * duration_s)
    with wave.open(str(path), 'w') as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(b'\x00\x00' * n_samples)
    return path


# ---------------------------------------------------------------------------
# find_ffmpeg
# ---------------------------------------------------------------------------

def test_find_ffmpeg_with_valid_path():
    """find_ffmpeg returns a non-None path when ffmpeg is available."""
    if FFMPEG is None:
        pytest.skip('ffmpeg not on PATH')
    result = find_ffmpeg()
    assert result is not None
    assert 'ffmpeg' in result.lower() or result == 'ffmpeg'


def test_find_ffmpeg_with_invalid_path():
    """find_ffmpeg returns None for a non-existent executable."""
    result = find_ffmpeg('/no/such/ffmpeg_xyz_not_real')
    assert result is None


# ---------------------------------------------------------------------------
# convert_file_to_xwm
# ---------------------------------------------------------------------------

@needs_ffmpeg
@needs_xwmaencode
def test_convert_wav_to_xwm_produces_xwma_output(tmp_path):
    """A WAV input should produce a real xWMA file (RIFF/XWMA container)."""
    src = _make_wav(tmp_path / 'test.wav')
    dst = tmp_path / 'test.xwm'
    ok = convert_file_to_xwm(src, dst, FFMPEG, xwmaencode=XWMAENCODE)
    assert ok, 'convert_file_to_xwm returned False'
    assert dst.is_file(), 'Output file was not created'
    assert dst.stat().st_size > 0, 'Output file is empty'
    header = dst.read_bytes()[:16]
    assert header[:4] == b'RIFF' and b'XWMA' in header, \
        f'Output is not xWMA: {header.hex()}'


@needs_ffmpeg
def test_convert_file_to_xwm_without_encoder_returns_false(tmp_path):
    """Without xWMAEncode there is no ASF fallback — must return False
    (ffmpeg's ASF container does not play reliably in Skyrim)."""
    src = _make_wav(tmp_path / 'a.wav')
    dst = tmp_path / 'a.xwm'
    assert convert_file_to_xwm(src, dst, FFMPEG, xwmaencode=None) is False


@needs_ffmpeg
@needs_xwmaencode
def test_convert_file_to_xwm_creates_parent_dirs(tmp_path):
    """convert_file_to_xwm should create missing parent directories."""
    src = _make_wav(tmp_path / 'a.wav')
    dst = tmp_path / 'deep' / 'nested' / 'out.xwm'
    assert not dst.parent.exists()
    ok = convert_file_to_xwm(src, dst, FFMPEG, xwmaencode=XWMAENCODE)
    assert ok
    assert dst.parent.exists()
    assert dst.is_file()


@needs_ffmpeg
def test_convert_file_to_xwm_returns_false_for_invalid_input(tmp_path):
    """convert_file_to_xwm returns False when ffmpeg cannot process the input."""
    src = tmp_path / 'garbage.wav'
    src.write_bytes(b'not a real audio file xxxxxxx')
    dst = tmp_path / 'out.xwm'
    ok = convert_file_to_xwm(src, dst, FFMPEG)
    assert not ok


def test_convert_file_to_xwm_returns_false_for_missing_ffmpeg(tmp_path):
    """convert_file_to_xwm returns False when ffmpeg is not found."""
    src = _make_wav(tmp_path / 'a.wav')
    dst = tmp_path / 'a.xwm'
    ok = convert_file_to_xwm(src, dst, '/no/such/ffmpeg_xyz')
    assert not ok


# ---------------------------------------------------------------------------
# convert_sounds (batch)
# ---------------------------------------------------------------------------

def _namespace(tmp_path, plugin):
    """Asset namespace `convert_sounds` writes this plugin's sounds under."""
    return namespace_for(record_dir(str(tmp_path / 'export'), plugin))


@needs_ffmpeg
def test_convert_sounds_converts_wav_files(tmp_path):
    """WAV files in the extract dir should be converted to XWM in output dir."""
    plugin = 'Test.esm'
    snd_dir = tmp_path / 'export' / plugin / 'sound'
    for name in ('a.wav', 'b.wav'):
        _make_wav(snd_dir / name)

    result = convert_sounds(
        source_file=plugin,
        extract_dir=str(tmp_path / 'export'),
        output_dir=str(tmp_path / 'output'),
    )

    # Non-voice sounds are copied as-is (Skyrim SE plays WAV/MP3/XWM natively)
    assert result['copied'] == 2
    assert result['failed'] == 0
    assert result['total'] == 2

    out_dir = (tmp_path / 'output' / plugin / 'sound'
               / _namespace(tmp_path, plugin))
    assert (out_dir / 'a.wav').is_file()
    assert (out_dir / 'b.wav').is_file()


@needs_ffmpeg
def test_convert_sounds_copies_non_audio_files(tmp_path):
    """Non-audio files (e.g. .lip) should be copied as-is."""
    plugin = 'Test.esm'
    snd_dir = tmp_path / 'export' / plugin / 'sound'
    snd_dir.mkdir(parents=True, exist_ok=True)
    (snd_dir / 'file.lip').write_bytes(b'LIP DATA')

    result = convert_sounds(
        source_file=plugin,
        extract_dir=str(tmp_path / 'export'),
        output_dir=str(tmp_path / 'output'),
    )

    assert result['copied'] == 1
    out = (tmp_path / 'output' / plugin / 'sound'
           / _namespace(tmp_path, plugin) / 'file.lip')
    assert out.is_file()


def test_convert_sounds_no_ffmpeg_falls_back_to_copy(tmp_path):
    """Without ffmpeg, all files should be copied and counts reflected."""
    plugin = 'Test.esm'
    snd_dir = tmp_path / 'export' / plugin / 'sound'
    for name in ('x.wav', 'y.wav', 'z.lip'):
        p = snd_dir / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b'dummy')

    result = convert_sounds(
        source_file=plugin,
        extract_dir=str(tmp_path / 'export'),
        output_dir=str(tmp_path / 'output'),
        ffmpeg_path='/no/such/ffmpeg_xyz',
    )

    # All files copied; none "converted"
    assert result['converted'] == 0
    assert result['total'] == 3


def test_convert_sounds_missing_sound_dir(tmp_path):
    """Returns zero counts when no sound directory exists; does not raise."""
    result = convert_sounds(
        source_file='NoPlugin.esm',
        extract_dir=str(tmp_path / 'empty_extract'),
        output_dir=str(tmp_path / 'output'),
    )
    assert result == {'converted': 0, 'copied': 0, 'failed': 0, 'total': 0}


# ---------------------------------------------------------------------------
# Lip sync (.lip generation, .fuz packing, transcript map)
# ---------------------------------------------------------------------------

def test_pack_fuz_layout():
    """FUZE container: magic, version 1, lip size, lip bytes, audio bytes."""
    fuz = pack_fuz(b'LIPDATA', b'XWMAUDIO')
    assert fuz[:4] == b'FUZE'
    version, lip_size = struct.unpack('<II', fuz[4:12])
    assert version == 1
    assert lip_size == 7
    assert fuz[12:19] == b'LIPDATA'
    assert fuz[19:] == b'XWMAUDIO'


def test_load_lip_text_roundtrip(tmp_path):
    """The importer's liptext writer output parses back, escapes intact."""
    from tes5_import.pipeline_finalize import _write_lip_text
    texts = {(0x00A1B2, 1): 'Attack! I will tear you apart!',
             (0x00A1B2, 2): 'Line with\nnewline and\ttab and \\backslash',
             (0x123456, 1): 'Plain line.'}
    out_base = str(tmp_path / 'Test.esm')
    _write_lip_text(out_base, texts)
    loaded = load_lip_text(plugin_ledger_file(out_base, LIPTEXT_SUFFIX))
    assert loaded == texts


@needs_ffmpeg
@needs_xwmaencode
@needs_lipgenerator
def test_convert_to_fuz_with_lip(tmp_path):
    """With a transcript + LipGenerator, output is a valid .fuz containing a
    non-empty lip track followed by the xWMA audio."""
    src = _make_wav(tmp_path / 'test.wav', duration_s=0.5)
    dst = tmp_path / 'test.fuz'
    ok = convert_file_to_xwm(src, dst, FFMPEG, xwmaencode=XWMAENCODE,
                             lipgen=LipWorker(LIPGENERATOR, looping=False),
                             lip_text='Hello there, traveler.')
    assert ok
    assert dst.is_file()
    data = dst.read_bytes()
    assert data[:4] == b'FUZE'
    version, lip_size = struct.unpack('<II', data[4:12])
    assert version == 1 and lip_size > 0
    audio = data[12 + lip_size:]
    assert audio[:4] == b'RIFF' and b'XWMA' in audio[:16]


@needs_ffmpeg
@needs_xwmaencode
def test_convert_to_fuz_without_lipgen_falls_back_to_xwm(tmp_path):
    """A .fuz destination without LipGenerator degrades to bare .xwm so the
    audio still plays (mouth just won't move)."""
    src = _make_wav(tmp_path / 'test.wav')
    dst = tmp_path / 'test.fuz'
    ok = convert_file_to_xwm(src, dst, FFMPEG, xwmaencode=XWMAENCODE,
                             lipgen=None, lip_text='Some text')
    assert ok
    assert not dst.exists()
    assert (tmp_path / 'test.xwm').is_file()


@needs_ffmpeg
@needs_xwmaencode
@needs_lipgenerator
def test_organize_voice_files_generates_fuz(tmp_path):
    """A voice line whose transcript is in lip_text comes out as .fuz; a line
    with no transcript stays .xwm."""
    plugin = 'Test.esm'
    voice_src = tmp_path / 'extract' / 'sound' / 'voice' / plugin / 'Nord' / 'M'
    voice_src.mkdir(parents=True, exist_ok=True)
    _make_wav(voice_src / 'hello_0000a1b2_1.wav', duration_s=0.5)
    _make_wav(voice_src / 'hello_0000c3d4_1.wav', duration_s=0.5)

    result = organize_voice_files(
        source_dir=str(tmp_path / 'extract'),
        dest_dir=str(tmp_path / 'output'),
        plugin_name=plugin,
        convert_audio=True,
        ffmpeg_path=FFMPEG,
        lip_text={(0x00A1B2, 1): 'Hello there, traveler.'},
    )
    assert result['errors'] == 0
    assert result['organized'] == 2
    out_dir = tmp_path / 'output' / 'sound' / 'Voice' / plugin / 'TES4MaleNord'
    fuz = out_dir / 'hello_0000a1b2_1.fuz'
    assert fuz.is_file(), 'transcribed line should be packed as .fuz'
    assert fuz.read_bytes()[:4] == b'FUZE'
    assert (out_dir / 'hello_0000c3d4_1.xwm').is_file(), \
        'untranscribed line should stay .xwm'


@needs_ffmpeg
@needs_xwmaencode
def test_organize_voice_files_converts_the_source_lip(tmp_path):
    """A line shipped with its own .lip becomes a .fuz carrying that track converted, with no transcript;
    the .lip itself is not counted as an unrecognised name."""
    plugin = 'Test.esm'
    voice_src = tmp_path / 'extract' / 'sound' / 'voice' / plugin / 'Nord' / 'M'
    _make_wav(voice_src / 'hello_0000a1b2_1.wav', duration_s=0.5)
    payload = struct.pack('<Ii', 1, -2) + struct.pack('<33f', *([0.25] * 33))
    (voice_src / 'hello_0000a1b2_1.lip').write_bytes(struct.pack('<III', 1, len(payload) + 16, 0) + payload)

    result = organize_voice_files(
        source_dir=str(tmp_path / 'extract'), dest_dir=str(tmp_path / 'output'),
        plugin_name=plugin, convert_audio=True, ffmpeg_path=FFMPEG, lipgenerator_path='')
    assert (result['errors'], result['organized'], result['no_match']) == (0, 1, 0)
    fuz = (tmp_path / 'output' / 'sound' / 'Voice' / plugin / 'TES4MaleNord' / 'hello_0000a1b2_1.fuz').read_bytes()
    lip_size = struct.unpack_from('<I', fuz, 8)[0]
    assert fuz[12:12 + lip_size] == skyrim_lip((voice_src / 'hello_0000a1b2_1.lip').read_bytes())


# ---------------------------------------------------------------------------
# find_lipgenerator
# ---------------------------------------------------------------------------

def test_lipgenerator_is_found_in_every_folder_a_player_may_use(tmp_path, monkeypatch):
    """Beside the launcher, inside app/, in the Skyrim chosen in Setup, then in the registered one."""
    data, app = tmp_path / 'data' / 'lipgen', tmp_path / 'app'
    games = {True: tmp_path / 'chosen' / 'Data', False: tmp_path / 'registered' / 'Data'}
    monkeypatch.setattr(paths, 'LIPGEN', data)
    monkeypatch.setattr(paths, 'EXTERNAL', app)
    monkeypatch.setattr(audio_converter, 'load_config', lambda: {'tes5DataPath': 'x'})
    monkeypatch.setattr(audio_converter, 'find_game_path', lambda game, config=None: str(games[bool(config)]))
    assert find_lipgenerator() is None
    folders = [data, app / 'lipgen'] + [g.parent / 'Tools' / 'LipGen' / 'LipGenerator' for g in games.values()]
    for folder in reversed(folders):
        folder.mkdir(parents=True)
        (folder / 'LipGenerator.exe').touch()
        assert find_lipgenerator() == str(folder / 'LipGenerator.exe')


# ---------------------------------------------------------------------------
# build_lipgen_pool (Fonix mutex-rename parallelism)
# ---------------------------------------------------------------------------

def _make_fake_lipgen(dir_path: Path, mutex_count: int = 1) -> Path:
    """Write a fake LipGenerator.exe + FonixData.cdf into *dir_path*."""
    dir_path.mkdir(parents=True, exist_ok=True)
    blob = b'MZ fake exe ' + (FONIX_MUTEX_NAME + b'\x00junk') * mutex_count \
        + b' tail bytes'
    exe = dir_path / 'LipGenerator.exe'
    exe.write_bytes(blob)
    (dir_path / 'FonixData.cdf').write_bytes(b'CDFDATA')
    return exe


def test_build_lipgen_pool_patches_unique_mutex_names(tmp_path):
    """Each copy gets a distinct 16-byte mutex name; the .cdf sits beside it."""
    exe = _make_fake_lipgen(tmp_path / 'src')
    pool = build_lipgen_pool(str(exe), tmp_path / 'pool', 4)
    assert len(pool) == 4
    assert not any(w.looping for w in pool), 'only the known build gets the job loop'
    names = set()
    for w in pool:
        p = Path(w.exe)
        data = p.read_bytes()
        assert FONIX_MUTEX_NAME not in data
        assert len(data) == exe.stat().st_size, 'patch must not change size'
        m = data[data.find(b'FonixMemMtx_'):][:16]
        assert len(m) == 16
        names.add(m)
        assert (p.parent / 'FonixData.cdf').is_file()
    assert len(names) == 4, 'mutex names must be unique per copy'


def test_build_lipgen_pool_falls_back_when_mutex_missing(tmp_path):
    """An exe without the known mutex string is returned unpatched."""
    d = tmp_path / 'src'
    d.mkdir()
    exe = d / 'LipGenerator.exe'
    exe.write_bytes(b'MZ some other tool entirely')
    (d / 'FonixData.cdf').write_bytes(b'CDFDATA')
    assert [w.exe for w in build_lipgen_pool(str(exe), tmp_path / 'pool', 4)] == [str(exe)]


def test_build_lipgen_pool_falls_back_on_multiple_occurrences(tmp_path):
    """Two occurrences of the mutex string = unknown layout, no blind patch."""
    exe = _make_fake_lipgen(tmp_path / 'src', mutex_count=2)
    assert [w.exe for w in build_lipgen_pool(str(exe), tmp_path / 'pool', 4)] == [str(exe)]


@needs_lipgenerator
def test_build_lipgen_pool_real_exe(tmp_path):
    """The real SSE LipGenerator.exe contains the mutex string exactly once,
    so the pool builder must produce patched copies (not fall back)."""
    pool = build_lipgen_pool(LIPGENERATOR, tmp_path / 'pool', 2)
    assert len(pool) == 2
    assert all(Path(w.exe).is_file() for w in pool)
    assert all(w.exe != LIPGENERATOR for w in pool)


@needs_ffmpeg
@needs_lipgenerator
def test_looping_lipgen_runs_jobs_in_one_process(tmp_path):
    """The known build loops: three jobs, one of them too long for a stdin frame, each give a lip.

    A frame within FRAME_MAX reuses the live process; the long one restarts it from argv.
    """
    worker = build_lipgen_pool(LIPGENERATOR, tmp_path / 'pool', 1)[0]
    if not worker.looping:
        pytest.skip('installed LipGenerator.exe is not the build LOOP_PATCH targets')
    texts = ['Hello there, traveler.', 'Leave me be.', 'word ' * 900]
    pids = []
    try:
        for i, text in enumerate(texts):
            wav = _make_wav(tmp_path / f'job{i}' / 'voice.wav', duration_s=0.5)
            assert worker.lip(wav, text), f'job {i} gave no lip'
            pids.append(worker._loop.pid)
    finally:
        worker.close()
    assert pids[0] == pids[1], 'a short frame must reuse the live process'
    assert pids[2] != pids[1], 'a frame past FRAME_MAX restarts the process from argv'


# ---------------------------------------------------------------------------
# VOICE_FILENAME_RE
# ---------------------------------------------------------------------------

@pytest.mark.parametrize('name,expected', [
    ('arenadialogue_attack_0018bd5d_1.mp3',   ('0018bd5d', '1', 'mp3')),
    ('goodbye_0002a7d3_1.mp3',                ('0002a7d3', '1', 'mp3')),
    ('hello_world_00abcdef_10.xwm',           ('00abcdef', '10', 'xwm')),
    ('topic_00000001_0.wav',                  ('00000001', '0', 'wav')),
    ('notavoicefile.mp3',                     None),
    ('tooShort_abc_1.mp3',                    None),
])
def test_voice_filename_re(name, expected):
    m = VOICE_FILENAME_RE.match(name)
    if expected is None:
        assert m is None, f'Expected no match for {name!r}'
    else:
        assert m is not None, f'Expected a match for {name!r}'
        # groups: (prefix, formid8, response index, extension)
        assert m.group(2).lower() == expected[0]
        assert m.group(3) == expected[1]
        assert m.group(4).lower() == expected[2]


# ---------------------------------------------------------------------------
# Race folder -> VTYP resolution (replaced the hardcoded race table)
# ---------------------------------------------------------------------------

#: Display name as it appears on disk -> the VTYP EditorID fragment.
_RACE_FOLDERS = [
    ('Argonian', 'Argonian'), ('Breton', 'Breton'), ('Dark Elf', 'DarkElf'),
    ('High Elf', 'HighElf'), ('Imperial', 'Imperial'), ('Khajiit', 'Khajiit'),
    ('Nord', 'Nord'), ('Orc', 'Orc'), ('Redguard', 'Redguard'),
    ('Wood Elf', 'WoodElf'), ('Dark Seducer', 'DarkSeducer'),
    ('Golden Saint', 'GoldenSaint'), ('Sheogorath', 'Sheogorath'),
    ('Dremora', 'Dremora'),
]


def _race_export(tmp_path, names):
    """An export dir whose RACE.txt names each display name in *names*."""
    recs = ''.join(
        f'---RECORD_BEGIN---\nEditorID={k}\nFULL={n}\n---RECORD_END---\n'
        for n, k in names)
    (tmp_path / 'RACE.txt').write_text(recs, encoding='utf-8')
    return tmp_path


def test_race_folders_resolve_to_voice_types(tmp_path):
    """Every Oblivion voice folder resolves from the plugin's RACE records."""
    rv = load_race_voices(_race_export(tmp_path, _RACE_FOLDERS))
    for folder, key in _RACE_FOLDERS:
        for gender, sex in (('M', 'Male'), ('F', 'Female')):
            got = _resolve_voice_type(folder, gender, False, rv, set())
            assert got == f'TES4{sex}{key}', f'{folder}/{gender} -> {got}'


def test_race_editorid_spelling_also_resolves(tmp_path):
    """`HighElf` resolves as well as `high elf` -- both spellings are authored."""
    rv = load_race_voices(_race_export(tmp_path, _RACE_FOLDERS))
    assert _resolve_voice_type('HighElf', 'M', False, rv, set()) == \
        'TES4MaleHighElf'
    assert _resolve_voice_type('high elf', 'F', False, rv, set()) == \
        'TES4FemaleHighElf'


def test_unknown_race_is_synthesised_and_recorded(tmp_path):
    """A folder no RACE record names still gets a name, and is reported."""
    rv = load_race_voices(_race_export(tmp_path, [('Nord', 'Nord')]))
    unmapped = set()
    assert _resolve_voice_type('Gnome', 'M', False, rv, unmapped) == \
        'TES4MaleGnome'
    assert ('Gnome', 'M') in unmapped


def test_master_races_resolve_for_a_dependent_plugin(tmp_path):
    """A plugin with no races of its own inherits its master's voice folders."""
    master = tmp_path / 'Oblivion.esm'
    master.mkdir()
    _race_export(master, _RACE_FOLDERS)
    plugin = tmp_path / 'Mod.esp'
    plugin.mkdir()
    (plugin / '_HEADER.txt').write_text('Master[0]=Oblivion.esm\n',
                                        encoding='utf-8')
    rv = load_race_voices(plugin)
    assert _resolve_voice_type('high elf', 'M', False, rv, set()) == \
        'TES4MaleHighElf'


def test_plugin_races_override_the_master(tmp_path):
    """The plugin's own RACE record wins over an inherited one."""
    master = tmp_path / 'Oblivion.esm'
    master.mkdir()
    _race_export(master, [('High Elf', 'HighElf')])
    plugin = tmp_path / 'Mod.esp'
    plugin.mkdir()
    _race_export(plugin, [('Hochelf', 'HighElf')])
    (plugin / '_HEADER.txt').write_text('Master[0]=Oblivion.esm\n',
                                        encoding='utf-8')
    rv = load_race_voices(plugin)
    assert rv.by_race_edid['HighElf'] == 'Hochelf'
    assert _resolve_voice_type('High Elf', 'M', False, rv, set()) == \
        'TES4MaleHighElf'


# ---------------------------------------------------------------------------
# organize_voice_files
# ---------------------------------------------------------------------------

@needs_ffmpeg
def test_organize_voice_files_basic(tmp_path):
    """Voice files should be reorganised from TES4 layout to TES5 layout."""
    plugin = 'Test.esm'
    # Build TES4 voice layout: sound/Voice/<plugin>/Nord/M/<topic>_<fid>_0.wav
    voice_src = tmp_path / 'extract' / 'sound' / 'voice' / plugin / 'Nord' / 'M'
    voice_src.mkdir(parents=True, exist_ok=True)
    wav = _make_wav(voice_src / 'hello_0000a1b2_0.wav')

    result = organize_voice_files(
        source_dir=str(tmp_path / 'extract'),
        dest_dir=str(tmp_path / 'output'),
        plugin_name=plugin,
        convert_audio=True,
        ffmpeg_path=FFMPEG,
        formid_index=1,
    )

    assert result['errors'] == 0
    assert result['organized'] == 1

    # Skyrim resolves <prefix>_<fid8 with load byte ZEROED>_<n> — the FormID
    # is NOT shifted, and without a voice map the source prefix is kept.
    out_path = (tmp_path / 'output' / 'sound' / 'Voice' / plugin
                / 'TES4MaleNord' / 'hello_0000a1b2_0.xwm')
    assert out_path.is_file(), f'Expected output not found: {out_path}'


@needs_ffmpeg
def test_organize_voice_files_takes_only_the_plugins_own_folder(tmp_path):
    """A patch sharing its master's tree copies none of the master's lines."""
    voice = tmp_path / 'extract' / 'sound' / 'voice'
    for owner in ('master.esm', 'Patch.esp'):
        (voice / owner / 'Nord' / 'M').mkdir(parents=True)
    _make_wav(voice / 'master.esm' / 'Nord' / 'M' / 'hello_0000a1b2_0.wav')
    _make_wav(voice / 'Patch.esp' / 'Nord' / 'M' / 'bye_0000c3d4_0.wav')

    result = organize_voice_files(
        source_dir=str(tmp_path / 'extract'), dest_dir=str(tmp_path / 'output'),
        plugin_name='patch.esp', convert_audio=True, ffmpeg_path=FFMPEG)
    assert result['errors'] == 0 and result['organized'] == 1
    written = sorted(p.name for p in (tmp_path / 'output').rglob('*.xwm'))
    assert written == ['bye_0000c3d4_0.xwm']


@needs_ffmpeg
def test_a_patch_brings_recordings_for_the_master_lines_it_overrides(tmp_path):
    """They land in the master's folder under the master's names; its other lines there stay out."""
    voice = tmp_path / 'extract' / 'sound' / 'voice' / 'master.esm' / 'Nord' / 'M'
    voice.mkdir(parents=True)
    for name in ('old_hello_0000a1b2_1.wav', 'old_other_0000c3d4_1.wav'):
        _make_wav(voice / name)
    (tmp_path / 'extract' / '_HEADER.txt').write_text('Master[0]=Master.esm\n', 'utf-8')
    (tmp_path / 'extract' / 'INFO.txt').write_text(
        '---RECORD_BEGIN---\nFormID=0000A1B2\nResponseCount=1\nResponse[0].ResponseNumber=1\n'
        'Response[0].ResponseText=Hello.\n---RECORD_END---\n'
        '---RECORD_BEGIN---\nFormID=0100C3D4\nResponseCount=0\n---RECORD_END---\n', 'utf-8')

    lines = overridden_lines(tmp_path / 'extract')
    assert lines == {'Master.esm': {(0xA1B2, 1): 'Hello.'}}
    result = organize_voice_files(
        source_dir=str(tmp_path / 'extract'), dest_dir=str(tmp_path / 'output'), plugin_name='Patch.esp', ffmpeg_path=FFMPEG,
        lipgenerator_path='', master_lines={'Master.esm': (lines['Master.esm'], {0xA1B2: 'quest_hello'}, {})})
    assert result['errors'] == 0 and result['organized'] == 1
    written = [p.relative_to(tmp_path / 'output' / 'sound' / 'Voice') for p in (tmp_path / 'output' / 'sound').rglob('*.*')
               if p.is_file()]
    assert [(p.parts[0], p.stem) for p in written] == [('Master.esm', 'quest_hello_0000a1b2_1')]


@needs_ffmpeg
def test_organize_voice_files_uses_voice_map(tmp_path):
    """The importer's voicemap renames files to the prefix Skyrim will
    actually look up (converted owning-quest + topic EditorIDs)."""
    plugin = 'Test.esm'
    voice_src = tmp_path / 'extract' / 'sound' / 'voice' / plugin / 'Nord' / 'M'
    voice_src.mkdir(parents=True, exist_ok=True)
    _make_wav(voice_src / 'oldquest_oldtopic_0000a1b2_1.wav')

    result = organize_voice_files(
        source_dir=str(tmp_path / 'extract'),
        dest_dir=str(tmp_path / 'output'),
        plugin_name=plugin,
        convert_audio=True,
        ffmpeg_path=FFMPEG,
        voice_map={0x00A1B2: 'newquest_newtopic'},
    )
    assert result['errors'] == 0 and result['organized'] == 1
    out_path = (tmp_path / 'output' / 'sound' / 'Voice' / plugin
                / 'TES4MaleNord' / 'newquest_newtopic_0000a1b2_1.xwm')
    assert out_path.is_file(), f'Expected output not found: {out_path}'


@needs_ffmpeg
def test_organize_voice_files_prunes_renamed_leftovers(tmp_path):
    """A second run under a NEW prefix must not leave the old file behind.

    The runtime name embeds the quest/topic EditorIDs, so any naming change
    renames every affected file. Without a prune the stale copy stays next
    to the new one — the folder doubles, and a still-broken run looks fixed
    because the audio is present under the previous name.
    """
    plugin = 'Test.esm'
    voice_src = tmp_path / 'extract' / 'sound' / 'voice' / plugin / 'Nord' / 'M'
    voice_src.mkdir(parents=True, exist_ok=True)
    _make_wav(voice_src / 'src_topic_0000a1b2_1.wav')
    out_dir = (tmp_path / 'output' / 'sound' / 'Voice' / plugin
               / 'TES4MaleNord')

    common = dict(source_dir=str(tmp_path / 'extract'),
                  dest_dir=str(tmp_path / 'output'),
                  plugin_name=plugin, convert_audio=True, ffmpeg_path=FFMPEG)

    # Run 1: the truncated (wrong) prefix.
    organize_voice_files(voice_map={0x00A1B2: 'oldques_topic'}, **common)
    assert (out_dir / 'oldques_topic_0000a1b2_1.xwm').is_file()

    # Run 2: corrected prefix -> new file written, old one pruned.
    result = organize_voice_files(voice_map={0x00A1B2: 'oldquest_topic'},
                                  **common)
    assert (out_dir / 'oldquest_topic_0000a1b2_1.xwm').is_file()
    assert not (out_dir / 'oldques_topic_0000a1b2_1.xwm').exists(), \
        'stale file under the previous name was not pruned'
    assert result['pruned'] == 1

    # Run 3: nothing changed -> the existing file is SKIPPED, not deleted
    # and not rewritten. Skipping and pruning must never overlap.
    result = organize_voice_files(voice_map={0x00A1B2: 'oldquest_topic'},
                                  **common)
    assert (out_dir / 'oldquest_topic_0000a1b2_1.xwm').is_file()
    assert result['skipped'] == 1
    assert result['pruned'] == 0
    assert result['organized'] == 0


@needs_ffmpeg
def test_organize_voice_files_prune_scope(tmp_path):
    """Pruning sweeps every VTYP folder under a plugin root this run owns,
    but only ever deletes files with a voice extension.

    The whole-root sweep is deliberate: a voice-type RELOCATION empties the
    old race folder, which the run then never writes again, so a
    touched-dirs-only sweep could never reach the stranded copies.  Files
    outside the plugin root, and non-voice files anywhere, stay put.
    """
    plugin = 'Test.esm'
    voice_src = tmp_path / 'extract' / 'sound' / 'voice' / plugin / 'Nord' / 'M'
    voice_src.mkdir(parents=True, exist_ok=True)
    _make_wav(voice_src / 'q_t_0000a1b2_1.wav')
    out_root = tmp_path / 'output' / 'sound' / 'Voice' / plugin
    # A VTYP folder this run never writes into, but which IS under the swept
    # plugin root: its stale voice file is exactly what the sweep exists for.
    other = out_root / 'TES4FemaleNord'
    other.mkdir(parents=True, exist_ok=True)
    (other / 'someone_elses_0000ffff_1.fuz').write_bytes(b'stale')
    used = out_root / 'TES4MaleNord'
    used.mkdir(parents=True, exist_ok=True)
    (used / 'notes.txt').write_text('not a voice file')
    # A different plugin's root is not ours to touch.
    foreign = tmp_path / 'output' / 'sound' / 'Voice' / 'Other.esm' / 'TES4MaleNord'
    foreign.mkdir(parents=True, exist_ok=True)
    (foreign / 'someone_elses_0000ffff_1.fuz').write_bytes(b'keep me')

    organize_voice_files(source_dir=str(tmp_path / 'extract'),
                         dest_dir=str(tmp_path / 'output'),
                         plugin_name=plugin, convert_audio=True,
                         ffmpeg_path=FFMPEG)

    assert not (other / 'someone_elses_0000ffff_1.fuz').exists(), \
        'stale voice file under the swept plugin root was not pruned'
    assert (used / 'notes.txt').is_file(), 'pruned a non-voice file'
    assert (foreign / 'someone_elses_0000ffff_1.fuz').is_file(), \
        "pruned a file under another plugin's voice root"


def test_organize_voice_files_no_match_counted(tmp_path):
    """Files that don't match the voice filename pattern are counted as no_match."""
    plugin = 'Test.esm'
    voice_src = tmp_path / 'extract' / 'sound' / 'voice' / plugin / 'Nord' / 'M'
    voice_src.mkdir(parents=True, exist_ok=True)
    (voice_src / 'notavoicefile.mp3').write_bytes(b'dummy')

    result = organize_voice_files(
        source_dir=str(tmp_path / 'extract'),
        dest_dir=str(tmp_path / 'output'),
        plugin_name=plugin,
        convert_audio=False,
    )
    assert result['no_match'] == 1
    assert result['organized'] == 0


def test_organize_voice_files_finds_a_capitalised_voice_folder(tmp_path):
    """A loose mod's `sound/Voice` is read like an extracted `sound/voice`."""
    voice_src = tmp_path / 'extract' / 'sound' / 'Voice' / 'Test.esm' / 'Nord' / 'M'
    voice_src.mkdir(parents=True)
    (voice_src / 'notavoicefile.mp3').write_bytes(b'dummy')
    result = organize_voice_files(
        source_dir=str(tmp_path / 'extract'),
        dest_dir=str(tmp_path / 'output'),
        convert_audio=False,
    )
    assert result['no_match'] == 1


def test_a_missing_voice_folder_is_reported_under_its_usual_name(tmp_path, capsys):
    """With no voice folder in any case, the message still names `sound/voice`."""
    (tmp_path / 'extract').mkdir()
    result = organize_voice_files(
        source_dir=str(tmp_path / 'extract'),
        dest_dir=str(tmp_path / 'output'),
        convert_audio=False,
    )
    assert result['organized'] == 0
    assert str(tmp_path / 'extract' / 'sound' / 'voice') in capsys.readouterr().out


def test_voice_durations_find_a_capitalised_voice_folder(tmp_path, monkeypatch):
    """The Say-duration scan reads a loose mod's `sound/Voice` too."""
    voice_src = tmp_path / 'sound' / 'Voice' / 'Test.esm' / 'Nord' / 'M'
    voice_src.mkdir(parents=True)
    (voice_src / 'quest_topic_0000a1b2_1.mp3').write_bytes(b'')
    monkeypatch.setattr(say_durations, 'mp3_duration', lambda path: 2.5)
    got = say_durations.scan_voice_durations(str(tmp_path), use_cache=False)
    assert got.get('info:0000A1B2') == 2.5
    assert say_durations.scan_voice_durations(str(tmp_path / 'none'), use_cache=False) == {}


def test_organize_voice_files_missing_voice_dir(tmp_path):
    """Returns zero counts if no Voice directory exists; does not raise."""
    result = organize_voice_files(
        source_dir=str(tmp_path / 'no_such'),
        dest_dir=str(tmp_path / 'output'),
    )
    assert result['organized'] == 0


@needs_ffmpeg
@needs_xwmaencode
def test_voice_lines_are_made_again_when_the_voice_version_changes(tmp_path):
    """A line already in the output is kept while the ledger's voice version matches, and made again otherwise."""
    plugin = 'Test.esm'
    voice_src = tmp_path / 'extract' / 'sound' / 'voice' / plugin / 'Nord' / 'M'
    _make_wav(voice_src / 'hello_0000a1b2_1.wav', duration_s=0.3)
    run = dict(source_dir=str(tmp_path / 'extract'), dest_dir=str(tmp_path / 'output'), plugin_name=plugin,
               convert_audio=True, ffmpeg_path=FFMPEG)
    assert organize_voice_files(**run)['organized'] == 1
    assert organize_voice_files(**run)['skipped'] == 1
    version = ledger_file(tmp_path / 'output', plugin + VOICE_VERSION_SUFFIX)
    version.write_text('1', encoding='utf-8')
    again = organize_voice_files(**run)
    assert (again['organized'], again['skipped']) == (1, 0)
    assert version.read_text(encoding='utf-8') == str(VOICE_OUTPUT_VERSION)


@needs_ffmpeg
@needs_xwmaencode
def test_voice_lines_written_straight_for_the_pack(tmp_path, monkeypatch):
    """With the output folder packing straight, a line goes to the pending store, not loose, and reads back."""
    plugin = 'Test.esm'
    voice_src = tmp_path / 'extract' / 'sound' / 'voice' / plugin / 'Nord' / 'M'
    _make_wav(voice_src / 'hello_0000a1b2_1.wav', duration_s=0.3)
    monkeypatch.setenv(output_files.PENDING_ENV, str(tmp_path / 'output'))
    try:
        result = organize_voice_files(source_dir=str(tmp_path / 'extract'), dest_dir=str(tmp_path / 'output'),
                                      plugin_name=plugin, convert_audio=True, ffmpeg_path=FFMPEG)
        line = tmp_path / 'output' / 'sound' / 'Voice' / plugin / 'TES4MaleNord' / 'hello_0000a1b2_1.xwm'
        assert result['organized'] == 1 and not line.is_file()
        data = output_files.read_bytes(line)
        assert data[:4] == b'RIFF' and data[8:12] == b'XWMA'
    finally:
        output_files.close_pending()
        output_files.forget()


def _export_line(extract: Path) -> None:
    """Export records for one INFO 0000A1B2 of quest `Greet`, topic `Hello`."""
    extract.mkdir(parents=True, exist_ok=True)
    rec = '---RECORD_BEGIN---\n{}---RECORD_END---\n'
    (extract / 'QUST.txt').write_text(rec.format('Signature=QUST\nFormID=00000001\nEditorID=Greet\n'))
    (extract / 'DIAL.txt').write_text(rec.format('Signature=DIAL\nFormID=00000002\nEditorID=Hello\n'))
    (extract / 'INFO.txt').write_text(rec.format(
        'Signature=INFO\nFormID=0000A1B2\nParentDIAL=00000002\nQSTI.Quest=00000001\n'))


def _organize_copies(extract: Path, out: Path, voice_map: dict) -> dict:
    """organize_voice_files copying (no transcode) from `extract` to `out` with `voice_map`."""
    return organize_voice_files(source_dir=str(extract), dest_dir=str(out), plugin_name='Test.esm',
                                convert_audio=False, voice_map=voice_map)


def test_the_take_named_after_the_lines_topic_wins(tmp_path):
    """Of two takes of one line, the one named `<quest>_<topic>` as the engine names it is converted."""
    extract = tmp_path / 'extract'
    _export_line(extract)
    folder = extract / 'sound' / 'voice' / 'Test.esm' / 'Nord' / 'M'
    _make_wav(folder / 'greet_hello_0000a1b2_1.wav', duration_s=0.2)
    _make_wav(folder / 'greet_aaoldtopic_0000a1b2_1.wav', duration_s=0.4)
    _organize_copies(extract, tmp_path / 'output', {0xA1B2: 'new_prefix'})
    out = tmp_path / 'output' / 'sound' / 'Voice' / 'Test.esm' / 'TES4MaleNord' / 'new_prefix_0000a1b2_1.wav'
    assert out.read_bytes() == (folder / 'greet_hello_0000a1b2_1.wav').read_bytes()


def test_a_voice_types_own_folder_beats_a_take_routed_from_another(tmp_path):
    """A line routed to one voice type keeps that type's own folder's take over another race's."""
    extract = tmp_path / 'extract'
    _export_line(extract)
    voice = extract / 'sound' / 'voice' / 'Test.esm'
    _make_wav(voice / 'Nord' / 'M' / 'greet_hello_0000a1b2_1.wav', duration_s=0.2)
    _make_wav(voice / 'Argonian' / 'M' / 'greet_hello_0000a1b2_1.wav', duration_s=0.4)
    _organize_copies(extract, tmp_path / 'output', {0xA1B2: ('new_prefix', ['TES4MaleNord'])})
    out = tmp_path / 'output' / 'sound' / 'Voice' / 'Test.esm' / 'TES4MaleNord' / 'new_prefix_0000a1b2_1.wav'
    assert out.read_bytes() == (voice / 'Nord' / 'M' / 'greet_hello_0000a1b2_1.wav').read_bytes()


@needs_ffmpeg
def test_a_changed_voice_source_remakes_that_plugin_only_once(tmp_path):
    """Voices and sounds already there are kept until the export names another source for them; then all are remade."""
    source, extract = tmp_path / 'extract' / 'Test.esm', tmp_path / 'extract'
    voice = source / 'sound' / 'voice' / 'Test.esm' / 'Nord' / 'M'
    voice.mkdir(parents=True)
    _make_wav(voice / 'src_topic_0000a1b2_1.wav')
    _make_wav(source / 'sound' / 'line.wav')

    def run():
        """Files made by one sounds stage."""
        return convert_sounds('Test.esm', str(extract), str(tmp_path / 'output'))['total']

    assert run() == 2 and run() == 0
    note = record_dir(str(extract), 'Test.esm') / audio_converter.VOICE_SOURCE_NAME
    note.write_text('"pack one"')
    assert run() == 2 and run() == 0
    note.write_text('')
    assert run() == 2 and run() == 0
