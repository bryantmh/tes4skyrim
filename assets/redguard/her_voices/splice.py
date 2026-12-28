"""Put only the changed words of each spoken take into the recording, and score the joins, in nehrim-voice's `main`
environment: splice.py <work> [tag...].

See: docs/commentary/tes4_export_redguard.md#her-lines
"""
import json
import sys
from dataclasses import dataclass
from difflib import SequenceMatcher
from itertools import pairwise
from pathlib import Path

import librosa
import numpy as np
import soundfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'guard_voices'))

from finish import HOP, KEPT, OUT_RATE, RATE, STEPS, Judge, current, levels, loudness, silences, words_of

#: dB under the peak: where a clip's sound ends, how far down two clips are told apart, and where a pitch is heard.
SOUND, FLOOR, VOICED = -42, -50, -25
#: Silence put round a clip while it is worked on (steps); a join's crossfade and how far it slides to match waves (s).
PAD, FADE, SLIDE = 10, .016, .006
#: The most a take's tone is bent to the recording's (dB).
BENT = 9
#: What counts against a take, in dB of a join: a recorded word given up, a new word unheard, any other word misheard.
LOST, UNHEARD, MISSED = 2.0, 12.0, 6.0
#: The difference at a join (dB) past which it counts twice.
ROUGH = 4.0
#: The same for a semitone and a dB between the new words and the old, and for the whole of a speaker's likeness.
PITCH, LEVEL, LIKENESS = .5, .3, 20.0


@dataclass
class Clip:
    """A recording and what is measured of it at each step."""
    full: np.ndarray
    level: np.ndarray
    tone: np.ndarray
    pitch: np.ndarray
    times: list

    @property
    def ends(self) -> tuple:
        """(first, last) step of its sound."""
        loud = np.flatnonzero(self.level > SOUND)
        return max(PAD // 2, int(loud[0]) - KEPT), min(len(self.level) - PAD // 2, int(loud[-1]) + KEPT)

    def cuts(self, gap: int, late: bool) -> list:
        """The steps it may be cut at before word `gap`: a quiet's end nearest the new words, or anywhere between two words."""
        if gap in (0, len(self.times)):
            return [self.ends[gap > 0]]
        start, stop = self.times[gap - 1][1] - 2, self.times[gap][0] + 3
        quiet = silences(self.level, start, stop)
        if quiet:
            a, b = max(quiet, key=lambda found: found[1] - found[0])
            return [max(a, b - KEPT) if late else min(b, a + KEPT)]
        return list(range(max(PAD // 2, start), max(start + 1, stop)))

    def near(self, step: int) -> tuple:
        """(tone, pitch or nan) round one step."""
        around = slice(max(0, step - 2), step + 2)
        loud = self.level[around].max() > VOICED
        return self.tone[:, around].mean(1), float(np.median(self.pitch[around])) if loud else np.nan


@dataclass(order=True)
class Join:
    """Where the recording and a take go over into each other: the word gap and the step of each."""
    cost: float
    lost: int
    gap: int
    take_gap: int
    step: int
    take_step: int


def measured(full: np.ndarray, words: list, judge: Judge) -> Clip:
    """The clip `full` (at OUT_RATE, padded) with its measures, its `words` timed."""
    audio = librosa.resample(full, orig_sr=OUT_RATE, target_sr=RATE).astype(np.float32)
    tone = librosa.power_to_db(librosa.feature.melspectrogram(y=audio, sr=RATE, n_fft=512, hop_length=HOP, n_mels=40), top_db=None)
    pitch = 12 * np.log2(librosa.yin(audio, fmin=60, fmax=420, sr=RATE, frame_length=1024, hop_length=HOP) / 60)
    return Clip(full, levels(audio), np.maximum(tone, tone.max() + FLOOR), pitch, judge.times(audio, words))


def padded(path: Path) -> np.ndarray:
    """A file's sound at OUT_RATE with silence round it."""
    return np.pad(librosa.load(str(path), sr=OUT_RATE)[0], sample(PAD))


def sample(step: int) -> int:
    """The sample a step starts at."""
    return step * OUT_RATE // STEPS


def balance(audio: np.ndarray) -> np.ndarray:
    """Mean dB of each frequency over the loud parts of a clip, smoothed."""
    power = np.abs(librosa.stft(audio, n_fft=2048)) ** 2
    loud = power.sum(0) > power.sum(0).max() / 1000
    mean = 10 * np.log10(power[:, loud].mean(1) + 1e-9)
    return np.array([mean[int(i / 1.15):int(i * 1.15) + 2].mean() for i in range(len(mean))])


def toned(take: np.ndarray, own: np.ndarray) -> np.ndarray:
    """The take with the recording's balance of low and high tones, and its loudness."""
    bend = balance(own) - balance(take)
    bend = np.clip(bend - np.median(bend[5:370]), -BENT, BENT)
    out = librosa.istft(librosa.stft(take, n_fft=2048) * 10 ** (bend[:, None] / 20), n_fft=2048, length=len(take))
    return out * 10 ** ((loudness(own, OUT_RATE) - loudness(out, OUT_RATE)) / 20)


def roughness(own: Clip, step: int, take: Clip, other: int) -> float:
    """How far apart the two clips are where one goes over into the other, in dB."""
    (tone, pitch), (tone2, pitch2) = own.near(step), take.near(other)
    apart = abs(pitch - pitch2)
    return float(np.abs(tone - tone2).mean() + (0 if np.isnan(apart) else min(apart, 12)))


def best_join(own: Clip, take: Clip, gaps: list, late: bool) -> Join:
    """The best place to go over among `gaps`, (gap, gap in the take) with the nearest to the new words first."""
    return min(Join(roughness(own, a, take, b) + LOST * lost, lost, gap, other, a, b)
               for lost, (gap, other) in enumerate(gaps) for a in own.cuts(gap, late) for b in take.cuts(other, late))


def swaps(own: Clip, take: Clip, his: list, say: list, offset: int) -> list:
    """[(join into the take, join out of it)] for each run of words that differ; runs that meet are one."""
    same = [(0, 0, 0), *SequenceMatcher(None, his, say, False).get_matching_blocks()]
    out = []
    for (a, b, size), (c, d, after) in pairwise(same):
        if (a + size, b + size) == (c, d):
            continue
        into = best_join(own, take, [(offset + a + size - n, b + size - n) for n in range(size + 1)], True)
        back = best_join(own, take, [(offset + c + n, d + n) for n in range(after + 1)], False)
        if out and out[-1][1].gap >= into.gap:
            into = out.pop()[0]
        out.append((into, back))
    return out


def carried_on(out: np.ndarray, clip: np.ndarray, start: int, stop: int) -> np.ndarray:
    """`out`, which runs half a fade past its cut, going over into `clip` at sample `start` and on to half a fade past `stop`."""
    fade, slide = int(FADE * OUT_RATE), int(SLIDE * OUT_RATE)
    tail, first = out[-fade:], start - fade // 2 - slide
    window = clip[first:first + 2 * slide + fade]
    match = np.correlate(window, tail, 'valid') / np.sqrt(np.convolve(window ** 2, np.ones(fade), 'valid') + 1e-4)
    first += int(np.argmax(match))
    ramp = np.sin(np.linspace(0, np.pi / 2, fade)) ** 2
    return np.concatenate([out[:-fade], tail * (1 - ramp) + clip[first:first + fade] * ramp, clip[first + fade:stop + fade // 2]])


def spliced(own: Clip, take: Clip, pairs: list) -> np.ndarray:
    """The recording with the take's words in it."""
    out = own.full[:sample(pairs[0][0].step) + int(FADE * OUT_RATE) // 2]
    stops = [sample(into.step) for into, _ in pairs[1:]] + [len(own.full)]
    for (into, back), stop in zip(pairs, stops, strict=True):
        out = carried_on(out, take.full, sample(into.take_step), sample(back.take_step))
        out = carried_on(out, own.full, sample(back.step), stop)
    out = out[sample(PAD):-sample(PAD)]
    return out * min(1, .97 / np.abs(out).max())


def spoken_at(clip: Clip, start: int, stop: int) -> tuple:
    """(pitch in semitones, loudest dB) of a stretch of a clip."""
    span = slice(start, max(stop, start + 1))
    level = clip.level[span]
    return np.median(clip.pitch[span][level >= np.percentile(level, 60)]), clip.tone[:, span].mean(0).max()


def unlike(own: Clip, take: Clip, pairs: list) -> list:
    """[semitones, dB] between the words put in and those they replace."""
    apart = [np.abs(np.subtract(spoken_at(own, into.step, back.step), spoken_at(take, into.take_step, back.take_step)))
             for into, back in pairs]
    return [round(float(value), 1) for value in np.mean(apart, axis=0)]


def made(path: Path, own: Clip, line: dict, judge: Judge) -> tuple:
    """(the recording with the take's words, its scores) of one spoken take."""
    before, his, after = (words_of(' '.join(part)) for part in (
        line['his'][:line['first']], line['his'][line['first']:line['last']], line['his'][line['last']:]))
    say, offset = words_of(line['say']), len(before)
    sentence = own.full[sample(own.cuts(offset, True)[0]):sample(own.cuts(offset + len(his), False)[0])]
    take = measured(toned(padded(path), sentence), say, judge)
    pairs = swaps(own, take, his, say, offset)
    audio = spliced(own, take, pairs)
    found = judge.scores(librosa.resample(audio, orig_sr=OUT_RATE, target_sr=RATE).astype(np.float32),
                         {'text': ' '.join(before + say + after), 'like': [path.stem.split('__')[0]]})
    unheard = sum(word not in words_of(found['heard']) for word in say if word not in before + his + after)
    pitch, level = unlike(own, take, pairs)
    joins = [join for pair in pairs for join in pair]
    rough = [join.cost - LOST * join.lost for join in joins]
    cost = (sum(join.cost + max(0, value - ROUGH) for join, value in zip(joins, rough, strict=True)) + UNHEARD * unheard + MISSED * (found['missed'] - unheard)
            + PITCH * pitch + LEVEL * level - LIKENESS * found['likeness'])
    return audio, {**found, 'spoken': [' '.join(say[into.take_gap:back.take_gap]) for into, back in pairs],
                   'joins': [round(value, 1) for value in rough],
                   'pitch': pitch, 'level': level, 'unheard': unheard, 'cost': round(cost, 2)}


def main() -> None:
    """Every take not yet spliced, the scores of a line's takes saved in words/<tag>.json as it is done."""
    work, only = Path(sys.argv[1]), sys.argv[2:]
    lines, judge = json.loads((work / 'lines.json').read_text('utf-8')), Judge(work / 'like')
    (work / 'words').mkdir(exist_ok=True)
    for tag in only or lines:
        saved = work / 'words' / f'{tag}.json'
        scores = json.loads(saved.read_text('utf-8')) if saved.exists() else {}
        waiting = [path for path in sorted((work / 'raw').glob(f'{tag}__*.wav'))
                   if path.stem not in scores or not current(path, work / 'takes' / path.name)]
        if not waiting:
            continue
        own = measured(padded(work / 'recorded' / f'{tag}.wav'), words_of(' '.join(lines[tag]['his'])), judge)
        for path in waiting:
            audio, scores[path.stem] = made(path, own, lines[tag], judge)
            soundfile.write(work / 'takes' / path.name, audio, OUT_RATE, subtype='PCM_16')
        saved.write_text(json.dumps(scores, indent=1), 'utf-8')
        print(tag, min(scores.values(), key=lambda score: score['cost']), flush=True)


if __name__ == '__main__':
    main()
