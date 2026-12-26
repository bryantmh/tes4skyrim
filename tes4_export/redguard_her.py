"""The lines that take the player for a man, said to a woman: each response gets a twin with her words, and the player's sex
decides between them, as Skyrim's own dialogue does it.

See: docs/commentary/tes4_export_redguard.md#her-lines
"""

import json
import re
from collections import defaultdict
from pathlib import Path

from output_layout import DATA_ROOT

from .record_types.morrowind_bark_conditions import ctda
from .redguard_dialogue import OR_FLAG, voice_root
from .redguard_guard_voices import note_voices, pack_lines
from .redguard_script import sentence_case

#: {RTX tag: [[his words, her words], ...]}, each found once in the tag's line.
HER_LINES = Path(__file__).with_name('redguard_her_lines.json')
#: The pack of these lines as they are said to her, and the pin that names it.
PACK_PIN, PACK_NAME = Path(__file__).with_name('redguard_her_voices.json'), 'redguard_her_voices.zip'
#: TES4's GetPCIsSex, and its two sexes.
GET_PC_IS_SEX, MALE, FEMALE = 131, 0, 1
#: The keys of an INFO that hold words: the player's own, or a response's.
SAID = re.compile(r'(?:RNAM|Response\[(\d+)\]\.ResponseText)=(.+)', re.S)


def pack_path() -> Path:
    """Where the pack is kept once downloaded or built."""
    return DATA_ROOT / PACK_PIN.stem / PACK_NAME


def her_words(text: str, changes: list) -> str:
    """`text` with each [his, her] pair of `changes` swapped, a capital kept."""
    for his, her in changes:
        found = re.search(rf"(?<![\w']){re.escape(his)}(?!\w)", text, re.I)
        if found:
            capital = found[0][0].isupper()
            text = text[:found.start()] + (her[0].upper() + her[1:] if capital else her) + text[found.end():]
    return text


def her_texts(entries: dict, nouns) -> dict:
    """{tag: her whole line} of every line that changes; `entries` are the RTX file's."""
    return {tag: her_words(sentence_case(entries[tag].text, nouns), changes)
            for tag, changes in json.loads(HER_LINES.read_text('utf-8')).items()}


def letters(text: str) -> str:
    """The letters of a line alone, by which a written line is known again."""
    return re.sub(r'[^a-z0-9]', '', text.lower())


def _for_sex(lines: list, sex: int) -> list:
    """An INFO's keys with the condition that the player is of `sex` after its others."""
    at = next(i for i, line in enumerate(lines) if line.startswith('ConditionCount='))
    count = int(lines[at].split('=')[1])
    held = [line for line in lines if re.match(r'Condition\[\d+\]', line)]
    last = f'Condition[{count - 1}].Raw='
    held = [last + f'{int(line[len(last):][:2], 16) & ~OR_FLAG:02x}' + line[len(last) + 2:] if line.startswith(last) else line
            for line in held]
    rest = [line for line in lines[at + 1:] if not re.match(r'Condition\[\d+\]', line)]
    return [*lines[:at], f'ConditionCount={count + 1}', *held, f'Condition[{count}].Raw={ctda(GET_PC_IS_SEX, sex)}', *rest]


class HerLines:
    """The export's twins: made once every line and voice file of the export is written."""

    def __init__(self, run, nouns, config: dict, export: Path):
        """Read the lines, and their voices from the pack."""
        entries = run.library.rtx_entries()
        self.run, self.texts = run, her_texts(entries, nouns)
        self.tags = {letters(entries[tag].text): tag for tag in self.texts}
        self.voices = pack_lines(PACK_PIN, pack_path(), 'Lines said to a woman', config, self.texts) if PACK_PIN.exists() else {}
        note_voices(self.voices, export)
        self.files = defaultdict(list)

    def write(self, picked: list) -> list:
        """Give every line that changes its twin; `picked`, the player's own recorded lines, joined by the twins' own."""
        for path in voice_root(self.run).rglob('*.wav'):
            fid, _, n = path.stem.rpartition('_')
            self.files[fid[-8:]].append((n, path))
        made, infos = {}, []
        for fid, lines in self.run.out['INFO']:
            changed = {i: self.tags[letters(said[2])] for i, line in enumerate(lines)
                       if (said := SAID.fullmatch(line)) and letters(said[2]) in self.tags}
            infos.append((fid, _for_sex(lines, MALE) if changed else lines))
            if changed:
                infos.append(self._twin(fid, lines, changed))
                made[fid] = infos[-1][0], any(lines[i].startswith('RNAM') for i in changed)
        self.run.out['INFO'][:] = infos
        print(f'[Redguard.esm] Lines said to a woman in her own words: {len(made)}, {len(self.voices)} recordings')
        return picked + [(made[fid][0], code) for fid, code in picked if fid in made and not made[fid][1]]

    def _twin(self, fid: str, lines: list, changed: dict) -> tuple:
        """The response `fid` as said to her, with a voice file for every line that has one."""
        twin, out, hers = self.run.form_id(f'info:her:{fid}'), list(lines), {}
        for i, tag in changed.items():
            key, _, _ = lines[i].partition('=')
            out[i] = f'{key}={self.texts[tag]}'
            if key != 'RNAM':
                n = int(SAID.fullmatch(lines[i])[1])
                hers[str(n + 1)] = self.voices.get(tag)
                out += [] if hers[str(n + 1)] else [f'Response[{n}].Silent=1']
        for n, path in self.files[fid]:
            voice = hers[n] if n in hers else path.read_bytes()
            if voice:
                path.with_name(path.name.replace(fid, twin)).write_bytes(voice)
        return twin, _for_sex(out, FEMALE)
