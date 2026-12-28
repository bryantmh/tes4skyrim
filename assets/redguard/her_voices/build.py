"""Voice the lines that change for a woman: the sentence is spoken anew, and only its changed words go into the recording.

    python assets/redguard/her_voices/build.py          # speak what is missing, the listening page, the pack, its pin

Needs a Redguard install (conversion_config.json) and the nehrim-voice project beside this repo. `takes.json` names the
take picked by ear, {tag: number}; any other line ships its best scored.
See: docs/commentary/tes4_export_redguard.md#her-lines
"""
import html
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

SOURCE = Path(__file__).resolve().parent
sys.path[:0] = [str(SOURCE.parents[2]), str(SOURCE.parents[2] / 'assets/redguard')]

from asset_convert.audio.audio_converter import find_ffmpeg
from core.subprocess_flags import POPEN_FLAGS
from guard_voices.build import ZIP_DATE, joined, player, stage
from output_layout import DATA_ROOT
from tes4_export.redguard_guard_voices import PLAN_NAME
from tes4_export.redguard_her import her_texts, pack_path
from tes4_export.redguard_library import RedguardLibrary
from tes4_export.redguard_media import open_redguard
from tes4_export.redguard_script import sentence_case
from tes4_export.redguard_treble import Treble
from tes4_export.redguard_treble import pack_path as treble_path
from tools.release.release_packs import record_pack

#: Takes of each line; the bytes a second of a recording; the seconds a prompt should last.
TAKES, BYTES_A_SECOND, PROMPT = 8, 88200, 7.0
#: Lines spoken by one process, which holds the machine's heavy lock to its end: a build that waits gets in between two.
BATCH, SPEAK = 20, '--speak'
#: The scenes whose tags start alike for several speakers, told apart by one letter more.
SHARED = '79z'
#: The last letter of Cyrus's own tags; his lines are never spoken to a woman playing.
CYRUS = 'c'


def sentences(text: str) -> list:
    """The sentences of a line that have words."""
    return [part for part in re.split(r'(?<=[.!?])\s+', text.strip()) if re.search(r'[A-Za-z]', part)]


def changed(his: str, hers: str) -> tuple:
    """(first, after the last) of the sentences that differ."""
    pairs = [a != b for a, b in zip(sentences(his), sentences(hers), strict=True)]
    return pairs.index(True), len(pairs) - pairs[::-1].index(True)


class Lines:
    """The lines to speak and the recordings to speak them like."""

    def __init__(self, library):
        """Read `library`."""
        self.library, self.entries = library, library.rtx_entries()
        self.words = {tag: sentence_case(entry.text, set()) for tag, entry in self.entries.items()}
        self.hers = {tag: text for tag, text in her_texts(self.entries, set()).items() if not tag.endswith(CYRUS)}

    def like(self, tag: str) -> list:
        """The speaker's recordings by how near they come to a prompt's length, nearest first."""
        start = tag[:2] if tag[0] in SHARED else tag[0]
        own = [t for t, entry in self.entries.items() if t.startswith(start) and not t.endswith(CYRUS) and entry.audio_len and t != tag]
        return sorted(own, key=lambda t: (abs(len(self.words[t]) - 14 * PROMPT), t))[:3]

    def plan(self, tag: str, work: Path) -> tuple:
        """(what splice.py needs, what speak.py needs) of one line; its recordings are written to `work`."""
        his, hers, like = self.words[tag], self.hers[tag], self.like(tag)
        own, near = self.library.recording(tag), [self.library.recording(t) for t in like]
        (work / 'recorded' / f'{tag}.wav').write_bytes(own)
        short = len(own) < PROMPT / 2 * BYTES_A_SECOND
        joined([near[0], own] if short and near else [own], work / 'prompts' / f'{tag}.wav')
        joined([own, *near], work / 'like' / f'{tag}.wav')
        first, last = changed(his, hers)
        say = ' '.join(sentences(hers)[first:last])
        names = [f'{tag}__{take:02d}' for take in range(TAKES)]
        line = {'his': sentences(his), 'first': first, 'last': last, 'say': say}
        return line, {'say': say, 'takes': names, 'prompt': str(work / 'prompts' / f'{tag}.wav'),
                      'prompt_text': f'{self.words[like[0]]} {his}' if short and near else his}


def prepare(work: Path) -> dict:
    """The recordings, lines.json and jobs.json (the takes still to speak); {tag: her whole line}."""
    for folder in ('prompts', 'recorded', 'like', 'raw', 'takes'):
        (work / folder).mkdir(parents=True, exist_ok=True)
    config = json.loads((DATA_ROOT / 'conversion_config.json').read_text('utf-8'))
    with open_redguard(config['redguardSource']) as files:
        lines = Lines(RedguardLibrary(files, Treble(treble_path(), find_ffmpeg())))
        plans = {tag: lines.plan(tag, work) for tag in lines.hers}
    jobs = [job for _, job in plans.values() if not all((work / 'raw' / f'{name}.wav').exists() for name in job['takes'])]
    (work / 'lines.json').write_text(json.dumps({tag: line for tag, (line, _) in plans.items()}, indent=1), 'utf-8')
    (work / 'jobs.json').write_text(json.dumps(jobs, indent=1), 'utf-8')
    return lines.hers


def listening_page(texts: dict, scores: dict, picks: dict, work: Path) -> Path:
    """review.html: each line as recorded and as said to her."""
    rows = []
    for tag, text in texts.items():
        rows += [f'<section><h2>{html.escape(text)}</h2><h3>{tag}: {scores[picks[tag]]}</h3><div class=row>',
                 player(work / 'recorded' / f'{tag}.wav', 'recorded'),
                 player(work / 'takes' / f'{picks[tag]}.wav', f'{picks[tag]} (chosen)', True), '</div></section>']
    page = work / 'review.html'
    template = SOURCE.parent / 'guard_voices' / 'review.html'
    page.write_text(template.read_text('utf-8').replace('<!-- rows -->', '\n'.join(rows)), 'utf-8')
    return page


def main() -> None:
    """Make the takes, the page, the pack and the pin."""
    target = pack_path()
    work = target.parent / 'work'
    texts = prepare(work)
    jobs = json.loads((work / 'jobs.json').read_text('utf-8'))
    for start in range(0, len(jobs), BATCH):
        (work / 'jobs.json').write_text(json.dumps(jobs[start:start + BATCH], indent=1), 'utf-8')
        subprocess.run([sys.executable, __file__, SPEAK, str(work)], check=True, **POPEN_FLAGS)
    stage('main', '../her_voices/splice.py', work)
    scores = {name: score for tag in texts for name, score in json.loads((work / 'words' / f'{tag}.json').read_text('utf-8')).items()}
    heard = json.loads((SOURCE / 'takes.json').read_text('utf-8'))
    picks = {tag: f'{tag}__{heard[tag]:02d}' if tag in heard else min((name for name in scores if name.split('__')[0] == tag), key=lambda name: scores[name]['cost'])
             for tag in texts}
    with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as pack:
        pack.writestr(zipfile.ZipInfo(PLAN_NAME, ZIP_DATE), json.dumps(texts, indent=1))
        for tag, name in picks.items():
            pack.writestr(zipfile.ZipInfo(f'{tag}.wav', ZIP_DATE), (work / 'takes' / f'{name}.wav').read_bytes(), zipfile.ZIP_DEFLATED)
    record_pack(target.stem)
    print(f'Listen: {listening_page(texts, scores, picks, work)}')


if __name__ == '__main__':
    if SPEAK in sys.argv:
        stage('qwen', 'speak.py', Path(sys.argv[-1]))
    else:
        main()
