"""Cyrus's log as Skyrim quests: each log entry a stage of the quest it tells about.

Redguard keeps one log and has no quests. redguard_quests.json files every entry, by its RTX tag, under one of the
story's sections as UESP names them, with the short objectives an entry opens (`show`) and settles (`done`), whether
it ends its quest (`ends`), and stages it reaches in other quests (`also`). A stage under 10 is a mark: a moment the
log has no entry for (`text` names the entry it repeats), reached by `also`, a script's call or an item.
See: docs/commentary/tes4_export_redguard.md#log-quests
"""

import json
from pathlib import Path

from .record_types.common import escape_value
from .redguard_script import sentence_case

TABLE = Path(__file__).with_name('redguard_quests.json')
#: What every quest's EditorID starts with; the table's marks leave it out.
PREFIX = 'RGQuest'
#: TES4 QSDT flag: the stage completes its quest.
COMPLETES = 0x01


class QuestLog:
    """The quests of the log and where each entry is filed."""

    def __init__(self, run, rtx: dict, nouns: set):
        """`rtx`: {tag: entry} in the order of ENGLISH.RTX's index, which numbers the stages."""
        table = json.loads(TABLE.read_text(encoding='utf-8'))
        self.run, self.rtx, self.nouns = run, rtx, nouns
        self.quests, self.item_marks = table['quests'], table['item_marks']
        self.script_marks = table['script_marks']
        self.order = {tag: i for i, tag in enumerate(rtx)}
        self.filed = {tag: q for q, quest in enumerate(self.quests) for tag in (*quest['steps'], *quest['talk'])
                      if not tag.isdigit()}

    def form_ids(self) -> list:
        """Every quest's FormID, in the table's order (the index `entry` and `mark` give)."""
        return [self.run.form_id(f'qust:{quest["id"]}') for quest in self.quests]

    def stage(self, tag: str) -> int:
        """An entry's stage: ten times one plus its place in the RTX index; a mark's own number.

        See: docs/commentary/tes4_export_redguard.md#log-stages
        """
        return int(tag) if tag.isdigit() else (self.order[tag] + 1) * 10

    def entry(self, tag: str):
        """(quest index, stage) of an AddLog entry; None for a tag the RTX lacks (Redguard's log shows nothing)."""
        if tag not in self.order:
            return None
        if tag not in self.filed:
            raise ValueError(f'log entry {tag!r} is in no quest of {TABLE.name}')
        return self.filed[tag], self.stage(tag)

    def mark(self, name: str) -> tuple:
        """(quest index, stage) of a mark written `Quest:stage`."""
        quest, stage = name.split(':')
        return next(i for i, q in enumerate(self.quests) if q['id'] == PREFIX + quest), int(stage)

    def script_mark(self, scene: str, actor: str, function: str):
        """The mark a script's call reaches, None for any other call."""
        name = self.script_marks.get(f'{scene}/{actor}/{function}')
        return self.mark(name) if name else None

    def set_stage(self, entry: tuple) -> str:
        """The TES4 script line reaching an (quest index, stage)."""
        return f'SetStage {self.quests[entry[0]]["id"]} {entry[1]}'

    def _script(self, quest: dict, step: dict, ends: bool) -> str:
        """A step's result script: its objectives, the stages it reaches elsewhere, and with `ends` the quest's end."""
        lines = [f'SetObjectiveCompleted {quest["id"]} {n} 1' for n in step.get('done', ())]
        lines += [f'SetObjectiveDisplayed {quest["id"]} {n} 1' for n in step.get('show', ())]
        lines += [self.set_stage(self.mark(name)) for name in step.get('also', ())]
        return '\r\n'.join(lines + ([f'CompleteQuest {quest["id"]}'] if ends else []))

    def _stage_lines(self, i: int, quest: dict, tag: str) -> list:
        """The export keys of stage `i`, the entry or mark `tag`. A stage with no text ends its quest by script.

        See: docs/commentary/tes4_export_redguard.md#log-quests
        """
        step = quest['steps'].get(tag, {})
        entry = self.rtx.get(step.get('text', tag))
        ends = bool(step.get('ends'))
        lines = [f'Stage[{i}].Index={self.stage(tag)}', f'Stage[{i}].LogCount=1',
                 f'Stage[{i}].Log[0].Flags={COMPLETES if ends and entry else 0}']
        if entry:
            lines.append(f'Stage[{i}].Log[0].Text={escape_value(sentence_case(entry.text, self.nouns))}')
        script = self._script(quest, step, ends and not entry)
        return lines + ([f'Stage[{i}].Log[0].ResultScript={escape_value(script)}'] if script else [])

    def write(self) -> None:
        """The quests' records into `run.out`."""
        for quest, fid in zip(self.quests, self.form_ids()):
            tags = sorted((t for t in (*quest['steps'], *quest['talk']) if t.isdigit() or t in self.order), key=self.stage)
            lines = [f'EditorID={quest["id"]}', f'FULL={quest["name"]}', 'DATA.Flags=0', 'DATA.Priority=50',
                     f'ObjectiveCount={len(quest["objectives"])}']
            for i, (index, text) in enumerate(quest['objectives'].items()):
                lines += [f'Objective[{i}].Index={index}', f'Objective[{i}].Text={escape_value(text)}',
                          f'Objective[{i}].TargetCount=0']
            lines.append(f'StageCount={len(tags)}')
            for i, tag in enumerate(tags):
                lines += self._stage_lines(i, quest, tag)
            self.run.out['QUST'].append((fid, lines))
