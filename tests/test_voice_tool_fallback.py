"""A blocked patched LipGenerator or xWMAEncode copy hands its lines to the stock exe, with one warning."""
import math
import queue
import struct
import wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from asset_convert.audio import lipgen, xwma_loop
from asset_convert.audio.audio_converter import find_lipgenerator, find_xwmaencode
from core.job_loop import JobLoop

LIPGENERATOR, XWMAENCODE = find_lipgenerator(), find_xwmaencode()

needs_lipgen = pytest.mark.skipif(not LIPGENERATOR, reason='needs LipGenerator')
needs_xwma = pytest.mark.skipif(not XWMAENCODE, reason='needs xWMAEncode')


def _wav(path: Path, rate: int) -> Path:
    """A one-second 16-bit mono tone at `rate`, its folder made."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tone = (int(8000 * math.sin(2 * math.pi * 220 * i / rate)) for i in range(rate))
    with wave.open(str(path), 'wb') as out:
        out.setparams((1, 2, rate, 0, 'NONE', ''))
        out.writeframes(b''.join(struct.pack('<h', v) for v in tone))
    return path


def _refuse(*_args):
    """Fail as a write antivirus blocks does."""
    raise PermissionError(13, 'Access is denied')


@needs_lipgen
def test_blocked_lip_copies_use_the_stock_exe(tmp_path, capsys):
    """Workers whose copies are gone all give lip bytes, run at the same time, and one warning is printed."""
    pool = lipgen.build_lipgen_pool(LIPGENERATOR, tmp_path / 'pool', 3)
    for worker in pool:
        Path(worker.exe).unlink()
    wavs = [_wav(tmp_path / str(i) / 'line.wav', 16000) for i in range(3)]
    with ThreadPoolExecutor(3) as threads:
        lips = list(threads.map(lambda worker, wav: worker.lip(wav, 'Hello there'), pool, wavs))
    assert all(lips)
    out = capsys.readouterr().out
    assert out.count('WARNING') == 1 and 'LipGenerator.exe could not run' in out


@needs_lipgen
def test_an_unwritable_lip_copy_uses_the_stock_exe(tmp_path, monkeypatch, capsys):
    """A copy that cannot be written leaves a worker that still gives lip bytes."""
    wav = _wav(tmp_path / 'line.wav', 16000)
    monkeypatch.setattr(Path, 'write_bytes', _refuse)
    worker, = lipgen.build_lipgen_pool(LIPGENERATOR, tmp_path / 'pool', 1)
    assert worker.lip(wav, 'Hello there')
    assert capsys.readouterr().out.count('WARNING') == 1


def test_a_stock_lipgenerator_that_cannot_run_warns(tmp_path, capsys):
    """With no exe that runs, lines have no lip track and the log says so once."""
    worker = lipgen.LipWorker(tmp_path / 'gone.exe', looping=False)
    assert [worker.lip(tmp_path / 'line.wav', 'Hello') for _ in range(2)] == [None, None]
    out = capsys.readouterr().out
    assert out.count('WARNING') == 1 and 'without lip sync' in out


@needs_xwma
@pytest.mark.parametrize('blocked', ('start', 'write'))
def test_a_blocked_xwma_copy_uses_the_stock_exe(tmp_path, monkeypatch, capsys, blocked):
    """Each file equals a stock encode's, and two encoders print one warning."""
    wav, stock = _wav(tmp_path / 'line.wav', 44100), tmp_path / 'stock.xwm'
    assert xwma_loop.XwmaEncoder(XWMAENCODE).encode(wav, stock)
    monkeypatch.setattr(xwma_loop, 'patched_copy',
                        _refuse if blocked == 'write' else lambda *_args: tmp_path / 'gone.exe')
    for i, encoder in enumerate(xwma_loop.encoder_pool(XWMAENCODE, 2)):
        xwm = tmp_path / f'{i}.xwm'
        assert encoder.encode(wav, xwm) and xwm.read_bytes() == stock.read_bytes()
    out = capsys.readouterr().out
    assert out.count('WARNING') == 1 and 'xWMAEncode.exe could not run' in out


def test_an_xwma_exe_that_cannot_run_warns_and_raises(tmp_path, capsys):
    """With no exe that runs the caller gets the OSError, and the log names the exe once."""
    encoder = xwma_loop.XwmaEncoder(tmp_path / 'gone.exe')
    for _ in range(2):
        with pytest.raises(OSError):
            encoder.encode(tmp_path / 'line.wav', tmp_path / 'line.xwm')
    assert capsys.readouterr().out.count('WARNING') == 1


@pytest.mark.parametrize('deleted', (False, True))
def test_a_loop_that_dies_raises_only_when_its_exe_is_gone(tmp_path, monkeypatch, deleted):
    """A dead process is a failed job, unless its exe was deleted: then the exe was blocked."""
    exe = tmp_path / 'tool.exe'
    exe.touch()
    loop = JobLoop(exe, 0.01)

    def start(_argv):
        """A process that never answers, its exe gone when `deleted`."""
        loop._done = queue.Queue()
        loop._done.put(None)
        if deleted:
            exe.unlink()

    monkeypatch.setattr(loop, '_start', start)
    monkeypatch.setattr(loop, '_send', lambda _frame: True)
    if deleted:
        with pytest.raises(FileNotFoundError):
            loop.run(b'job')
    else:
        assert loop.run(b'job') is False
