"""Cut, level and score the spoken takes, in nehrim-voice's `main` environment: finish.py <work folder>.

See: docs/commentary/tes4_export_redguard.md#guard-voices
"""
import json
import re
import sys
from pathlib import Path

import librosa
import numpy as np
import pyloudnorm
import soundfile
import torch
import torchaudio

#: The rate takes are measured at, the measuring step in samples and steps a second, and the restored recordings' rate.
RATE, HOP, STEPS, OUT_RATE = 16000, 160, 100, 44100
#: Silence, in dB under a take's peak; the steps it must last; the steps kept of it after the last word.
SILENT, LASTS, KEPT = -50, 3, 3
#: Silence put before and after a line (s), and its fades (s).
BEFORE, AFTER, FADE = 0.05, 0.15, 0.01


def words_of(text: str) -> list:
    """The words of a line, as the aligner spells them."""
    return re.findall(r"[A-Z']+", text.upper().replace('-', ' '))


def loudness(audio: np.ndarray, rate: int) -> float:
    """Integrated loudness (LUFS), a clip too short to measure filled with silence."""
    return pyloudnorm.Meter(rate).integrated_loudness(np.pad(audio, (0, max(0, rate // 2 - len(audio)))))


def levels(audio: np.ndarray) -> np.ndarray:
    """dB under the peak at each step."""
    level = librosa.feature.rms(y=audio, frame_length=2 * HOP, hop_length=HOP)[0]
    return 20 * np.log10(level / level.max() + 1e-6)


def silences(level: np.ndarray, start: int, stop: int) -> list:
    """[(first step, step after the last)] of the silences between two steps."""
    low = np.pad((level[max(0, start):stop] < SILENT).astype(int), 1)
    edges = np.flatnonzero(np.diff(low)) + max(0, start)
    return [(a, b) for a, b in zip(edges[::2], edges[1::2]) if b - a >= LASTS]


class Judge:
    """The models that time, hear and recognize a take."""

    def __init__(self, prompts: Path):
        """Load them; `prompts` holds the recordings each speaker is recognized by."""
        from chatterbox.models.voice_encoder import VoiceEncoder
        from huggingface_hub import hf_hub_download
        from safetensors.torch import load_file
        from transformers import pipeline
        bundle = torchaudio.pipelines.WAV2VEC2_ASR_BASE_960H
        self.letters = {c: i for i, c in enumerate(bundle.get_labels())}
        self.aligner = bundle.get_model().cuda().eval()
        self.hear = pipeline('automatic-speech-recognition', model='openai/whisper-small.en', device=0,
                             dtype=torch.float16)
        self.speaker = VoiceEncoder()
        self.speaker.load_state_dict(load_file(hf_hub_download('ResembleAI/chatterbox', 've.safetensors')))
        self.speaker.eval()
        self.prompts, self.own = prompts, {}

    def likeness(self, audio: np.ndarray, like: list) -> float:
        """How near a clip is to the mean voice of the prompts `like`."""
        if tuple(like) not in self.own:
            own = np.mean([self.voice(librosa.load(str(self.prompts / f'{name}.wav'), sr=RATE)[0]) for name in like], axis=0)
            self.own[tuple(like)] = own / np.linalg.norm(own)
        return round(float(self.voice(audio) @ self.own[tuple(like)]), 3)

    def voice(self, audio: np.ndarray) -> np.ndarray:
        """The speaker embedding, of length 1; a short clip is repeated to three seconds."""
        found = self.speaker.embeds_from_wavs([np.tile(audio, int(np.ceil(3 * RATE / len(audio))))], sample_rate=RATE)[0]
        return found / np.linalg.norm(found)

    def times(self, audio: np.ndarray, words: list) -> list:
        """[(first step, last step)] of each word, by forced alignment."""
        with torch.inference_mode():
            odds = torch.log_softmax(self.aligner(torch.from_numpy(audio)[None].cuda())[0], -1).cpu()
        path, score = torchaudio.functional.forced_align(
            odds, torch.tensor([[self.letters[c] for c in '|'.join(words)]]), blank=0)
        spans = torchaudio.functional.merge_tokens(path[0], score[0].exp())
        step, at, found = len(audio) / HOP / odds.shape[1], 0, []
        for word in words:
            found.append((int(spans[at].start * step), int(spans[at + len(word) - 1].end * step)))
            at += len(word) + 1
        return found

    def scores(self, audio: np.ndarray, line: dict) -> dict:
        """What Whisper hears, how many of the line's words it misses, and the likeness to its speaker's voice."""
        heard = self.hear({'raw': audio.copy(), 'sampling_rate': RATE})['text'].strip()
        return {'heard': heard, 'missed': sum(word not in words_of(heard) for word in words_of(line['text'])),
                'likeness': self.likeness(audio, line['like'])}


def ending(level: np.ndarray, times: list, count: int) -> tuple:
    """(step to stop at, whether in silence): where all sound ends, or the silence between word `count` and the next.
    The aligner ends a word before its last S or K does, so its time is never the cut."""
    if count == len(times):
        last = int(np.flatnonzero(level > SILENT)[-1])
        return last + KEPT, last + 1 < len(level)
    start, stop = times[count - 1][1], times[count][0] + 8
    quiet = silences(level, start, stop)
    return (quiet[-1][0] + KEPT, True) if quiet else (start + int(np.argmin(level[start:stop])), False)


def faded(audio: np.ndarray, rate: int) -> np.ndarray:
    """The clip with its ends faded."""
    ramp = np.linspace(0, 1, int(FADE * rate))
    out = audio.copy()
    out[:len(ramp)] *= ramp
    out[-len(ramp):] *= ramp[::-1]
    return out


def finished(path: Path, line: dict, judge: Judge, target: float) -> tuple:
    """(the shipped line at OUT_RATE, its scores) of one spoken take of `line`."""
    audio, count = librosa.load(str(path), sr=RATE)[0], len(words_of(line['text']))
    level, times = levels(audio), judge.times(audio, words_of(line['say']))
    stop, silent = ending(level, times, count)
    full = librosa.load(str(path), sr=OUT_RATE)[0]
    parts = [full[:stop * OUT_RATE // STEPS]]
    if 'pause' in line:
        gap = silences(level, times[0][1] - 6, times[1][0] + 8)
        middle = sum(max(gap, key=lambda g: g[1] - g[0])) * OUT_RATE // STEPS // 2 if gap else 0
        parts = [full[:middle], np.zeros(int(line['pause'] * OUT_RATE)), parts[0][middle:]] if gap else parts
    whole = faded(np.concatenate(parts), OUT_RATE)
    whole = whole * 10 ** ((target - loudness(whole, OUT_RATE)) / 20)
    whole *= min(1, 0.97 / np.abs(whole).max())
    return (np.pad(whole, (int(BEFORE * OUT_RATE), int(AFTER * OUT_RATE))),
            {**judge.scores(audio[:stop * HOP], line), 'silent_end': silent})


def current(raw: Path, take: Path) -> bool:
    """Whether the finished `take` was made from this `raw` one, not from one spoken before it."""
    return take.exists() and take.stat().st_mtime >= raw.stat().st_mtime


def main() -> None:
    """Every take of `raw/` not yet in `takes/`, or spoken again since, its scores saved in scores.json as it is done."""
    work = Path(sys.argv[1])
    lines, saved = json.loads((work / 'lines.json').read_text('utf-8')), work / 'scores.json'
    scores = json.loads(saved.read_text('utf-8')) if saved.exists() else {}
    waiting = [path for path in sorted((work / 'raw').glob('*.wav'))
               if path.stem not in scores or not current(path, work / 'takes' / path.name)]
    if not waiting:
        return
    judge = Judge(work / 'prompts')
    target = float(np.median([loudness(*soundfile.read(str(path))) for path in (work / 'recorded').glob('*.wav')]))
    for path in waiting:
        clip, scores[path.stem] = finished(path, lines[path.stem.split('__')[0]], judge, target)
        soundfile.write(work / 'takes' / path.name, clip, OUT_RATE, subtype='PCM_16')
        saved.write_text(json.dumps(scores, indent=1), 'utf-8')
        print(path.stem, scores[path.stem], flush=True)


if __name__ == '__main__':
    main()
