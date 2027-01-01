"""Ask the source game's and Skyrim's own condition functions about every dialogue line, and list where they decide differently.

Each line is tried with real speakers in one situation its source conditions allow, and one per condition group failing
alone. `never plays`: Skyrim refuses an allowed line. `needs more`: ours also asks something the source never did.
`plays anyway`: a failed group does not stop ours. `wrong moment`: a bark opens a conversation, or a greeting is barked.
See: docs/plans/converter_confidence.md#calling

Usage:
  python -m tools.engine_compare.compare -f Oblivion.esm [--esm <copy.esm>] [--tsv out.tsv] [--line 0096DE ...]
"""
import argparse
from collections import Counter, namedtuple
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from core.plugin_masters import export_source, masters_from_export_header
from tools.engine_compare.build import HOSTS, ROOT
from tools.engine_compare.conditions import (
    ask, groups, named, operator, question, rows_of, skyrim_name, value_of)
from tools.engine_compare.games import SKYRIM
from tools.engine_compare.people import RADIO, Converted, Source
from tools.engine_compare.situations import Trials
from tools.engine_compare.translation import OWN, Translation, channel

Finding = namedtuple('Finding', 'line kind detail speaker')

#: GetQuestRunning, in every engine.
_QUEST_RUNNING = 56

#: Skyrim's GetIsVoiceType.
_VOICE_TYPE = 426

#: How many hosts of one engine run side by side.
_HOSTS = 4


def modeled(tests: list, signatures: dict) -> bool:
    """Whether every test runs on the speaker, the target or a named reference, with a known function."""
    return all(t.run_on <= 2 and t.func in signatures for t in tests)


def answers(engine: str, signatures: dict, questions: list) -> list:
    """One engine's answers, from several hosts side by side."""
    size = len(questions) // _HOSTS + 1
    parts = [part for i in range(_HOSTS) if (part := questions[i * size:(i + 1) * size])]
    with ThreadPoolExecutor(_HOSTS) as pool:
        return [answer for rows in pool.map(lambda part: ask(engine, signatures, part), parts) for answer in rows]


def describe(tests: list, edids: dict) -> str:
    """The functions of some converted tests, with the form each names when the converter made it."""
    out = set()
    for test in tests:
        edid = edids.get(test.p0, '')
        kept = edid.split('_')[0] if edid.startswith('TES4') and test.func != _VOICE_TYPE else ''
        out.add(skyrim_name(test.func) + (f'({kept})' if kept else ''))
    return '+'.join(sorted(out))


class Comparison:
    """Both plugins, and the questions built from them."""

    def __init__(self, source, converted):
        """Take both plugins."""
        self.source, self.ours = source, converted
        self.trials, self.translation = Trials(source), Translation(source, converted)
        spoken = [source.lines[fid] for fid in converted.lines
                  if source.topics.get(source.lines[fid].topic, {}).get('DATA.Type') != RADIO]
        asked = [line for line in spoken if modeled(line.tests, source.game.signatures)
                 and modeled(converted.lines[line.fid], SKYRIM)]
        self.lines = [line for line in asked if channel(source, line) is not None or not self.trials.to_another(line)]
        self.skipped = {'on the radio': len(converted.lines) - len(spoken), 'NOT MODELED': len(spoken) - len(asked),
                        'for another listener': len(asked) - len(self.lines)}

    def cases(self) -> list:
        """Every situation of every line, checked with the source engine itself."""
        rows = {line.fid: rows_of(line.tests) for line in self.lines}
        cases = [case for line in self.lines
                 for case in self.trials.of(line, self.translation.audience(self.ours.lines[line.fid]))]
        truth = answers(self.source.game.host, self.source.game.signatures, [question(rows[c.line.fid], c.facts, c.line.inherited) for c in cases])
        wrong = next((c for c, allowed in zip(cases, truth) if allowed != (c.failed < 0)), None)
        if wrong:
            raise RuntimeError(f'{wrong.line.fid:06X}: the source engine disagrees with its own situation')
        return cases

    def findings(self, cases: list) -> list:
        """Every difference, one row per line, kind and cause."""
        rows = {fid: rows_of(tests) for fid, tests in self.ours.lines.items()}
        asked = []
        for case in cases:
            now = channel(self.source, case.line)
            for talking in (now, 1 - now) if now is not None and case.failed < 0 else (now,):
                asked.append((case, talking != now, *self.translation.facts(self.ours.lines[case.line.fid], case, talking)))
        replies = answers('skyrim', SKYRIM, [question(rows[case.line.fid], facts) for case, _, facts, _, _ in asked])
        out = {}
        for (case, moved, _facts, extra, blocked), plays in zip(asked, replies):
            for kind, detail in self._judge(case, moved, plays, extra, blocked):
                out.setdefault((case.line.fid, kind, detail), Finding(case.line.fid, kind, detail, case.speaker.fid))
        return [*out.values(), *self._owners()]

    def _judge(self, case, moved: bool, plays: bool, extra: list, blocked: list):
        """The findings of one answer."""
        if moved:
            if plays:
                yield 'wrong moment', 'opens a conversation' if channel(self.source, case.line) == 0 else 'barked'
        elif case.failed >= 0:
            if plays:
                yield 'plays anyway', named((t.func for t in groups(case.line.tests)[case.failed]), self.source.game.names)
        elif not plays:
            yield 'never plays', describe(blocked, self.ours.edids)
        elif extra:
            yield 'needs more', describe(extra, self.ours.edids)

    def _owners(self):
        """Lines whose topic belongs to another quest than in the source: tied to that one, or to none at all."""
        for line in self.lines:
            quest = self.ours.topic_quest.get(self.ours.owners[line.fid], 0)
            if quest == line.quest + OWN:
                continue
            if not self.ours.edids.get(quest, '').startswith('TES4'):
                yield Finding(line.fid, 'needs more', 'another quest running', 0)
            if line.quest in self.source.quests.keys() - self.source.always_running and not any(
                    t.func == _QUEST_RUNNING and t.p0 == line.quest + OWN for t in self.ours.lines[line.fid]):
                yield Finding(line.fid, 'plays anyway', 'its quest running', 0)


def spell(test, name: str, edids: dict) -> str:
    """One condition as text."""
    who = ('', ' on the target', f' on {test.ref:08X}')[min(test.run_on, 2)]
    form = edids.get(test.p0) or f'{test.p0:X}'
    sign = ('==', '!=', '>', '>=', '<', '<=')[operator(test)]
    return f'{name}({form}{", " + (test.name or str(test.p1)) if test.p1 or test.name else ""}){who} {sign} {value_of(test):g}{" OR" if test.flags & 1 else ""}'


def explain(comparison: Comparison, line) -> str:
    """Both sides' conditions of one line."""
    topic = comparison.source.topics.get(line.topic, {}).get('EditorID')
    names = {fid: edid for edid, fid in comparison.source.names.items()}
    theirs = [('quest: ' if i < line.inherited else '') + spell(t, comparison.source.game.names.get(t.func, '?'), names)
              for i, t in enumerate(line.tests)]
    ours = [spell(t, skyrim_name(t.func), comparison.ours.edids) for t in comparison.ours.lines[line.fid]]
    return '\n    '.join([f'{line.fid:06X} {topic}, quest {names.get(line.quest)}', 'source:', *theirs, 'ours:', *ours])


def cannot_compare(export: Path) -> str:
    """Why a plugin is left out: it has masters, no engine here, or no decomps."""
    if export_source(str(export)) or masters_from_export_header(str(export)):
        return 'it has masters, or comes from a game with no engine here'
    return '' if all(path.exists() for host in HOSTS.values() for path in host[3]) else 'the decomps are not in references/'


def main() -> None:
    """Run the comparison and print the findings by kind, most common first."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('-f', '--file', required=True, help='plugin name, e.g. Oblivion.esm')
    parser.add_argument('--esm', help='a converted plugin to read instead of the one in output/')
    parser.add_argument('--tsv', help='write every finding here')
    parser.add_argument('--line', nargs='+', help='only these source INFOs, with their conditions on both sides')
    args = parser.parse_args()
    if why := cannot_compare(ROOT / 'export' / args.file):
        print(f'{args.file} is not compared: {why}')
        return
    source = Source(ROOT / 'export' / args.file)
    wanted = {int(text, 16) for text in args.line} if args.line else source.lines
    converted = Converted(Path(args.esm or ROOT / 'output' / args.file / args.file), wanted)
    comparison = Comparison(source, converted)
    cases = comparison.cases()
    found = comparison.findings(cases)
    tried = len({case.line.fid for case in cases if case.failed < 0})
    print(f'lines {len(converted.lines)}, ' + ', '.join(f'{why} {n}' for why, n in comparison.skipped.items()) +
          f', without a possible speaker {len(comparison.lines) - tried}, situations {len(cases)}, findings {len(found)}')
    if args.tsv:
        rows = [f'{f.line:06X}\t{f.kind}\t{f.detail}\t{f.speaker:06X}' for f in found]
        Path(args.tsv).write_text('\n'.join(rows) + '\n', encoding='utf-8')
    if args.line:
        print('\n'.join(explain(comparison, line) for line in comparison.lines))
    example = {(f.kind, f.detail): f for f in reversed(found)}
    for row, n in Counter((f.kind, f.detail) for f in found).most_common():
        print(f'    {row[0]}: {row[1]} x{n}   e.g. {example[row].line:06X} said by {example[row].speaker:06X}')


if __name__ == '__main__':
    main()
