"""Voice the lines Redguard never recorded (guards on crime, Dreekius on rent, Krisandra and Urik on trade) in their own voices, as a pinned pack.

    python assets/redguard/guard_voices/build.py          # speak what is missing, the listening page, the pack, its pin

Needs a Redguard install (conversion_config.json) and the nehrim-voice project beside this repo. A line's takes are
spoken only when the one voices.json picks is not in `redguard_voices/work/raw/`; a line without a "take" there ships
its best scored. See: docs/commentary/tes4_export_redguard.md#guard-voices
"""
import base64
import html
import json
import subprocess
import sys
import wave
import zipfile
from io import BytesIO
from pathlib import Path

SOURCE = Path(__file__).resolve().parent
sys.path.insert(0, str(SOURCE.parents[2]))

from asset_convert.audio.audio_converter import find_ffmpeg
from core.heavy_lock import hold_heavy_lock
from core.subprocess_flags import POPEN_FLAGS
from output_layout import DATA_ROOT, REPO_ROOT
from tes4_export.redguard_guard_voices import PLAN_NAME, added_lines, crime_lines, pack_path, recorded_voices
from tes4_export.redguard_library import RedguardLibrary
from tes4_export.redguard_media import open_redguard
from tes4_export.redguard_treble import Treble
from tes4_export.redguard_treble import pack_path as treble_path
from tools.release.release_packs import record_pack

VOICE_TOOL = REPO_ROOT.parent / 'nehrim-voice'
#: Silence between a prompt's recordings (s).
GAP = 0.3
#: Every member's date, so equal takes give an equal zip.
ZIP_DATE = (1998, 10, 31, 0, 0, 0)
#: Runs a command with UTF-8 output, which the voice tools print.
RUNNER = ('import os, subprocess, sys; sys.exit(subprocess.run(sys.argv[1:], '
          'env=dict(os.environ, PYTHONUTF8="1")).returncode)')


def joined(recordings: list, path: Path) -> None:
    """Write the 16-bit recordings (.wav bytes) one after another."""
    sound = b''
    for recording in recordings:
        with wave.open(BytesIO(recording)) as clip:
            kind = clip.getparams()
            sound += clip.readframes(clip.getnframes()) + bytes(2 * int(GAP * kind.framerate))
    with wave.open(str(path), 'wb') as out:
        out.setparams(kind)
        out.writeframes(sound)


def recordings(plan: dict, work: Path) -> None:
    """Each direction's prompt and the lines Redguard recorded, with their treble restored."""
    config = json.loads((DATA_ROOT / 'conversion_config.json').read_text('utf-8'))
    with open_redguard(config['redguardSource']) as files:
        library = RedguardLibrary(files, Treble(treble_path(), find_ffmpeg()))
        for name, tags in plan['prompts'].items():
            joined([library.recording(tag) for tag in tags], work / 'prompts' / f'{name}.wav')
        for key, recording in recorded_voices(library).items():
            (work / 'recorded' / f'{key}.wav').write_bytes(recording)


def prepare(plan: dict, work: Path) -> None:
    """The recordings, every line's words (lines.json), and the takes still to speak (jobs.json)."""
    for folder in ('prompts', 'recorded', 'raw', 'takes'):
        (work / folder).mkdir(parents=True, exist_ok=True)
    recordings(plan, work)
    lines, jobs = {}, []
    for key, text in texts().items():
        how = plan['lines'][key]
        say = ' '.join(filter(None, (how.get('say', text), how.get('after'))))
        like = next(prompts for prompts in plan['speakers'].values() if how['prompt'] in prompts)
        lines[key] = {'text': text, 'say': say, 'like': like, **({'pause': how['pause']} if 'pause' in how else {})}
        names = [f'{key}__{take:02d}' for take in range(plan['takes'])]
        wanted = [f'{key}__{how["take"]:02d}'] if 'take' in how else names
        if not all((work / 'raw' / f'{name}.wav').exists() for name in wanted):
            jobs.append({'say': say, 'takes': names, 'prompt': str(work / 'prompts' / f'{how["prompt"]}.wav'),
                         'prompt_text': ' '.join(plan['words'][tag] for tag in plan['prompts'][how['prompt']])})
    (work / 'lines.json').write_text(json.dumps(lines, indent=1), 'utf-8')
    (work / 'jobs.json').write_text(json.dumps(jobs, indent=1), 'utf-8')


def texts() -> dict:
    """{key: words} of the lines to generate."""
    return {line['key']: line['text'] for line in added_lines() if 'recorded' not in line}


def stage(environment: str, script: str, work: Path) -> None:
    """Run one of this folder's scripts in a nehrim-voice environment, once no other heavy job runs."""
    hold_heavy_lock(f'Redguard voices ({script})')
    python = VOICE_TOOL / 'envs' / environment / 'Scripts' / 'python.exe'
    subprocess.run([sys.executable, '-X', 'utf8', '-c', RUNNER, str(python), str(SOURCE / script), str(work)],
                   check=True, **POPEN_FLAGS)


def chosen(plan: dict, scores: dict) -> dict:
    """{line key: take name}: the one picked, else the clearest, then one ending in silence, then the likest voice."""
    picks = {}
    for key, how in plan['lines'].items():
        takes = [name for name in scores if name.split('__')[0] == key]
        picks[key] = (f'{key}__{how["take"]:02d}' if 'take' in how else
                      min(takes, key=lambda name: (scores[name]['missed'], not scores[name]['silent_end'], -scores[name]['likeness'])))
    return picks


def player(path: Path, label: str, picked=False) -> str:
    """One audio player of the page."""
    src = f'data:audio/wav;base64,{base64.b64encode(path.read_bytes()).decode()}'
    return f'<div class="{"picked" if picked else ""}"><p>{html.escape(label)}</p><audio controls src="{src}"></audio></div>'


def listening_page(scores: dict, picks: dict, work: Path) -> Path:
    """review.html: the lines Redguard recorded, then each generated line's takes with the chosen one marked."""
    rows = ['<section><h2>Recorded by Redguard</h2><div class=row>',
            *(player(work / 'recorded' / f'{line["key"]}.wav', f'{line["topic"]}: {line["text"]}')
              for line in crime_lines() if 'recorded' in line), '</div></section>']
    for key, text in texts().items():
        takes = sorted((name for name in scores if name.split('__')[0] == key), key=lambda name: name != picks[key])
        rows += [f'<section><h2>{html.escape(text)}</h2><h3>{key}</h3><div class=row>',
                 *(player(work / 'takes' / f'{name}.wav', name + (' (chosen)' if name == picks[key] else ''),
                          name == picks[key]) for name in takes), '</div></section>']
    page = work / 'review.html'
    page.write_text((SOURCE / 'review.html').read_text('utf-8').replace('<!-- rows -->', '\n'.join(rows)), 'utf-8')
    return page


def main() -> None:
    """Make the takes, the page, the pack and the pin."""
    plan = json.loads((SOURCE / 'voices.json').read_text('utf-8'))
    target = pack_path()
    work = target.parent / 'work'
    prepare(plan, work)
    if json.loads((work / 'jobs.json').read_text('utf-8')):
        stage('qwen', 'speak.py', work)
    stage('main', 'finish.py', work)
    scores = json.loads((work / 'scores.json').read_text('utf-8'))
    picks = chosen(plan, scores)
    with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as pack:
        pack.writestr(zipfile.ZipInfo(PLAN_NAME, ZIP_DATE), json.dumps(texts(), indent=1))
        for key, name in picks.items():
            pack.writestr(zipfile.ZipInfo(f'{key}.wav', ZIP_DATE), (work / 'takes' / f'{name}.wav').read_bytes(),
                          zipfile.ZIP_DEFLATED)
    record_pack(target.stem)
    print(f'Listen: {listening_page(scores, picks, work)}')


if __name__ == '__main__':
    main()
