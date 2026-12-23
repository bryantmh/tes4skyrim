"""Talk Redguard never had, as topics and responses in a quest of their own, voiced where a voice file is given.

See: docs/commentary/tes4_export_redguard.md#guard-voices
"""

from dataclasses import dataclass
from pathlib import Path

from .record_types.common import escape_value
from .redguard_dialogue import START_GAME_ENABLED


@dataclass
class Speaker:
    """Who says a talk's lines: the condition that tests for them ((CTDA hex, run-on)) and their voice files' folder."""
    test: tuple
    folder: Path


class Talk:
    """One quest's talk: its lines by key, written as responses."""

    def __init__(self, run, quest: tuple, speaker: Speaker, lines: list, voices: dict):
        """`quest` is its EditorID, name and priority; `voices` the .wav bytes of the `lines` that have a voice."""
        self.run, self.edid, self.speaker, self.voices = run, quest[0], speaker, voices
        self.quest = run.form_id(f'qust:{self.edid}')
        self.lines = {line['key']: line for line in lines}
        run.out['QUST'].append((self.quest, [f'EditorID={self.edid}', f'FULL={quest[1]}',
                                             f'DATA.Flags={START_GAME_ENABLED}', f'DATA.Priority={quest[2]}']))

    def topic(self, edid: str, name: str, kind: int = 0, flags: int = 0) -> str:
        """A new topic's FormID."""
        fid = self.run.form_id(f'dial:{edid}')
        self.run.out['DIAL'].append((fid, [f'EditorID={edid}', 'QuestCount=1', f'Quest[0]={self.quest}',
                                           f'FULL={escape_value(name)}', f'DATA.Type={kind}', f'DATA.Flags={flags}']))
        return fid

    def say(self, key: str, info: str, topic: tuple, flags: int, conditions: list, more=()) -> None:
        """The response `info` (its FormID key) in `topic` (EditorID, FormID) saying line `key`: with its voice, else as
        a subtitle. `more` ends its keys."""
        fid, voice = self.run.form_id(info), self.voices.get(key)
        lines = [f'ParentDIAL={topic[1]}', 'DATA.DialogType=0', 'DATA.NextSpeaker=0', f'DATA.Flags={flags}',
                 f'QSTI.Quest={self.quest}', 'ResponseCount=1', 'Response[0].EmotionType=1',
                 'Response[0].EmotionValue=50', 'Response[0].ResponseNumber=1',
                 f'Response[0].ResponseText={escape_value(self.lines[key]["text"])}', 'Response[0].ActorNotes=',
                 *([] if voice else ['Response[0].Silent=1']), f'ConditionCount={len(conditions) + 1}']
        for i, (raw, run_on) in enumerate([self.speaker.test, *conditions]):
            lines += [f'Condition[{i}].Raw={raw}'] + ([f'Condition[{i}].RunOn={run_on}'] if run_on else [])
        self.run.out['INFO'].append((fid, [*lines, *more]))
        if voice:
            self.speaker.folder.mkdir(parents=True, exist_ok=True)
            (self.speaker.folder / f'{self.edid}_{topic[0]}_{fid}_1.wav').write_bytes(voice)
