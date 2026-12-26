"""How many of each plugin's journal quests the headless quest cases check by name.

    python tools/validate/safe_run.py python -m tools.audit.quest_coverage [--export export]
        [--readme | --write-readme | --followers]

A journal quest is a TES4 QUST with at least one stage log text (objective text for FO3/FNV), or a
TES3 journal topic (MWDI `DialType=Journal`), counted only in the plugin that adds it (its masters' ids are left out). A quest
counts as tested when a case line outside comments names its EditorID. Case folders map to plugins
through `tools.live.full_run.STAGES`; a folder missing there takes the stage its name starts with.
Prints a Markdown table per plugin and per case folder; `--readme` prints the README's per-game bars,
each questline (by the ids' authored prefixes) with tested / total quests.
See: docs/audits/quest_test_coverage.md#method
"""
import argparse
import os
import re
import sys

from core.plugin_masters import master_dirs
from output_layout import record_dirs_for_assets
from tes5_import.base.text_reader import parse_export_file, unescape_value
from tes5_import.record_types.world_falloutnv import FALLOUT_ONLY_SIGS, is_fallout_export
from tools.live.full_run import MW, STAGES, TES

#: Case folders that are not quests (the MWScript opcode sweep).
NOT_QUESTS = ('ingame',)
#: The stage log text key of a TES4 QUST.
LOG_TEXT = re.compile(r'Stage\[\d+\]\.Log\[\d+\]\.Text$')
#: The objective text key of a FO3/FNV QUST, whose stage log text is a developer note.
OBJECTIVE_TEXT = re.compile(r'Objective\[\d+\]\.Text$')
#: An EditorID-shaped word in a case line.
WORD = re.compile(r'[A-Za-z0-9_]+')
#: MorrowindRuntime's journal update line: `journal: <id> = <index>`.
JOURNAL_LINE = re.compile(r'journal: (.+?) = (-?\d+)')
#: Every (full_run stage, journal id) a run has advanced, kept across runs since temp/ logs get cleared.
REACHED_FILE = os.path.join('docs', 'audits', 'quest_test_coverage_reached.txt')
#: Case-folder prefixes full_run has no stage for, with the export folders their cases run on.
EXTRA_STAGES = (('fallout3', ('Fallout3.esm',)), ('falloutnv', ('FalloutNV.esm',)), ('redguard', ('Redguard.esm',)))


# ---------------------------------------------------------------------------
#  Journal quests and the cases that name them
# ---------------------------------------------------------------------------

def journal_ids(record_dir: str) -> set:
    """Lower-case EditorIDs of the journal quests in one plugin's export, masters' included."""
    ids = set()
    qust = os.path.join(record_dir, 'QUST.txt')
    if os.path.isfile(qust):
        fallout = is_fallout_export({s: os.path.isfile(os.path.join(record_dir, s + '.txt'))
                                     for s in FALLOUT_ONLY_SIGS})
        text = OBJECTIVE_TEXT if fallout else LOG_TEXT
        ids |= {r['EditorID'].lower() for r in parse_export_file(qust)
                if r.get('EditorID') and any(text.match(k) and v for k, v in r.items())}
    mwdi = os.path.join(record_dir, 'MWDI.txt')
    if os.path.isfile(mwdi):
        ids |= {r['EditorID'].lower() for r in parse_export_file(mwdi)
                if r.get('EditorID') and r.get('DialType') == 'Journal'}
    return ids


def own_journal_ids(record_dir: str, memo: dict) -> set:
    """The journal quests `record_dir`'s plugin adds: its own minus every master's, recursively."""
    if record_dir not in memo:
        memo[record_dir] = journal_ids(record_dir)
    own = set(memo[record_dir])
    pending = list(master_dirs(record_dir))
    while pending:
        d = pending.pop()
        if d not in memo:
            memo[d] = journal_ids(d)
        own -= memo[d]
        pending += master_dirs(d)
    return own


def case_folders() -> dict:
    """{folder path: stage name} for every quest case folder, mapped through full_run's stages."""
    listed = {os.path.normpath(f): stage for stage, _, runs in STAGES for _, f, *_ in runs}
    names = [s for s, _, _ in STAGES] + [s for s, _ in EXTRA_STAGES]
    out = {}
    for root in (os.path.join(MW, 'quests'), TES):
        for name in sorted(os.listdir(root)):
            path = os.path.normpath(os.path.join(root, name))
            if os.path.isdir(path) and name not in NOT_QUESTS:
                out[path] = listed.get(path) or next((s for s in names if name.startswith(s)), None)
    return out


def folder_words(folder: str) -> tuple:
    """(case count, lower-case words on the folder's non-comment case lines)."""
    cases, words = 0, set()
    for name in sorted(os.listdir(folder)):
        with open(os.path.join(folder, name), encoding='utf-8', errors='replace') as fh:
            for line in fh:
                line = line.strip()
                if not line or line.startswith(('#', ';')):
                    continue
                cases += line.startswith('case ')
                words.update(w.lower() for w in WORD.findall(line))
    return cases, words


def stage_record_dirs(export: str, stage: str) -> list:
    """The record folders of every plugin a full_run stage loads."""
    mods = next(m for s, m, *_ in STAGES + list(EXTRA_STAGES) if s == stage)
    dirs = []
    for mod in mods:
        path = os.path.join(export, mod)
        if os.path.isdir(path):
            dirs += [str(d) for d in record_dirs_for_assets(path)]
    return dirs


def reached_from_logs(log_dir: str) -> set:
    """{(stage, journal id)} every MorrowindRuntime log in `log_dir` shows advanced past index 0.

    full_run names each log `<stage>_<folder>_<n>.log`; NOT_QUESTS folders' logs are skipped.
    """
    stages = {s for s, _, _ in STAGES}
    got = set()
    for name in os.listdir(log_dir) if os.path.isdir(log_dir) else []:
        stage, _, rest = name.partition('_')
        if not name.endswith('.log') or stage not in stages or rest.startswith(NOT_QUESTS):
            continue
        with open(os.path.join(log_dir, name), encoding='utf-8', errors='replace') as fh:
            got |= {(stage, m.group(1).lower()) for m in map(JOURNAL_LINE.search, fh)
                    if m and int(m.group(2)) > 0}
    return got


def merge_reached(log_dir: str) -> dict:
    """{stage: journal ids} from REACHED_FILE plus `log_dir`'s logs, saved back to REACHED_FILE."""
    pairs = reached_from_logs(log_dir)
    if os.path.isfile(REACHED_FILE):
        with open(REACHED_FILE, encoding='utf-8') as fh:
            pairs |= {tuple(line.rstrip('\n').split('\t', 1)) for line in fh if '\t' in line}
    with open(REACHED_FILE, 'w', encoding='utf-8', newline='\n') as fh:
        fh.writelines(f'{s}\t{i}\n' for s, i in sorted(pairs))
    out = {}
    for stage, jid in pairs:
        out.setdefault(stage, set()).add(jid)
    return out


def coverage(export: str, reached: dict) -> tuple:
    """({plugin: (own journal ids, ids a case names or a run advanced)}, [(folder, stage, cases, named)])."""
    memo, words_by_dir, folders = {}, {}, []
    for folder, stage in case_folders().items():
        cases, words = folder_words(folder)
        named = 0
        for d in stage_record_dirs(export, stage) if stage else []:
            own = own_journal_ids(d, memo)
            words_by_dir.setdefault(d, set()).update((words | reached.get(stage, set())) & own)
            named += len(words & own)
        folders.append((os.path.basename(folder), stage, cases, named))
    plugins = {os.path.basename(d): (own_journal_ids(d, memo), hit) for d, hit in sorted(words_by_dir.items())}
    return {k: v for k, v in plugins.items() if v[0]}, folders


# ---------------------------------------------------------------------------
#  README view: games and their questlines
# ---------------------------------------------------------------------------

#: Morrowind's faction questlines by the journal id's authored prefix.
MW_FACTIONS = (('Great House Hlaalu', 'hh'), ('Great House Redoran', 'hr'), ('Great House Telvanni', 'ht'),
               ('Fighters Guild', 'fg'), ('Mages Guild', 'mg'), ('Thieves Guild', 'tg'),
               ('Tribunal Temple', 'tt'), ('Imperial Cult', 'ic'), ('Imperial Legion', 'il'),
               ('Morag Tong', 'mt'), ('Daedric shrines', 'da'), ('Vampire clans', 'va'))
#: Morrowind.esm's questlines: the main quest, then each faction id followed by `_` or a digit.
MW_LINES = (('Main quest', r'[abc]\d|cx_'),) + tuple((n, rx + r'(_|\d)') for n, rx in MW_FACTIONS)
#: Morrowind_ob.esm's questlines: Morroblivion prefixes every Morrowind id with `fbmw`.
MB_LINES = tuple((n, 'fbmw' + rx) for n, rx in (('Main quest', r'(mq|chargen|milo|corprus|a\d)'),)
                 + MW_FACTIONS + (('Tribunal', 'tr'), ('Bloodmoon', 'bm'), ('Raven Rock', 'co')))
#: Tamriel Rebuilt's questlines: `tr_m<map>_<faction>_`.
TR_LINES = tuple((n, r'tr_m\d_' + rx + '_') for n, rx in MW_FACTIONS
                 + (('East Empire Company', 'eec'), ('Blades', 'blades')))
#: Oblivion.esm's questlines outside Shivering Isles (`dark` before `da`: the first match wins).
OB_LINES = (('Main quest', r'mq\d|charactergen'), ('Fighters Guild', 'fg'), ('Mages Guild', 'mg'),
            ('Thieves Guild', 'tg'), ('Dark Brotherhood', 'dark'), ('Daedric shrines', 'da'))
#: (game, plugin, id scope regex, questlines, confidence that an untested quest works); unmatched ids are Misc.
GAMES = (
    ('Oblivion', 'Oblivion.esm', r'(?!se\d)', OB_LINES, 'medium'),
    ('Shivering Isles', 'Oblivion.esm', r'se\d', (('Main quest', r'se(0\d|1[0-4])(?!\d)'),), 'medium'),
    ('Nehrim', 'Nehrim.esm', '', (('Main quest', 'mq'),), 'low'),
    ('Morrowind', 'Morrowind.esm', '', MW_LINES, 'high'),
    ('Tribunal', 'Tribunal.esm', '', (('Main quest', 'tr'),), 'high'),
    ('Bloodmoon', 'Bloodmoon.esm', '', (('Main quest', 'bm'), ('Raven Rock', 'co')), 'high'),
    ('Arktwend', 'Arktwend_English.esm', '', (('Main quest', 'a_'),), 'high'),
    ('Morroblivion', 'Morrowind_ob.esm', '', MB_LINES, 'medium'),
    ('Tamriel Rebuilt', 'Tamriel Rebuilt 25.08.12', '', TR_LINES, 'high'),
    ('Fallout 3', 'Fallout3.esm', '', (('Main quest', r'(mq|cg)\d'),), 'medium'),
    ('Fallout: New Vegas', 'FalloutNV.esm', '', (('Main quest', r'v(mq|cg)\d'),), 'low'),
)
#: (game, case stage, confidence) of Redguard, whose data holds no quests (one log; ours are redguard_quests.json).
STORY_GAME = ('Redguard (experimental)', 'redguard', 'medium')
#: (questline, quest, prefixes of its case files) per UESP Redguard:Quests, its walkthrough split of the story.
STORY_QUESTS = (
    ('Main quest', 'Starting Out', ('00', '01', '02')),
    ('Main quest', "N'Gasta's Amulet", ('03', '04', '05')),
    ('Main quest', 'Escape the Catacombs', ('06', '07')),
    ('Main quest', 'Contact the League', ('08',)), ('Main quest', 'A Legendary Flask', ('090',)),
    ('Main quest', "The Archmage's Ring", ('12',)), ('Main quest', 'Investigate the Ruins', ('10',)),
    ('Main quest', 'Rescue Iszara', ('095',)), ('Main quest', "Save Hayle's Soul", ('11',)),
    ('Main quest', 'Recover the Soul Gem', ('13',)), ('Main quest', 'Raze the Palace', ('14',)),
    ('Side quests', "A Parrot's Riddle", ()), ('Side quests', 'Find the Talisman of Hunding', ()),
)
#: (game, questline) with its own case folder run complete and clean.
DONE = (('Oblivion', 'Main quest'), ('Morrowind', 'Main quest'), ('Morrowind', 'Great House Hlaalu'),
        ('Morrowind', 'Thieves Guild'), ('Morrowind', 'Tribunal Temple'), ('Morrowind', 'Daedric shrines'),
        ('Morrowind', 'Vampire clans'), ('Tribunal', 'Main quest'), ('Bloodmoon', 'Main quest'),
        ('Bloodmoon', 'Raven Rock'), ('Arktwend', 'Main quest'), ('Tamriel Rebuilt', 'Great House Telvanni'),
        ('Fallout 3', 'Main quest'), ('Redguard (experimental)', 'Main quest'))
#: The README comments that bracket the generated block.
README_MARKS = ('<!-- quest-coverage:start -->', '<!-- quest-coverage:end -->')


def game_lines(ids: set, scope: str, lines: tuple) -> list:
    """[(questline, its ids)] for the ids inside `scope`, each id in its first matching line, Misc last."""
    inside = {i for i in ids if re.match(scope, i)}
    groups = []
    for name, rx in lines:
        got = {i for i in inside if re.match(rx, i)}
        groups.append((name, got))
        inside -= got
    return groups + [('Misc', inside)]


def share(hit: int, total: int) -> str:
    """`hit / total (n%)`."""
    return f'{hit:,} / {total:,} ({100 * hit / total:.0f}%)'


def questlines_cell(game: str, groups: list, hit: set) -> str:
    """The questlines with a tested quest, `name tested/total`; complete ones first, marked ✅."""
    done = [f'✅ {n} {len(g & hit)}/{len(g)}' for n, g in groups if (game, n) in DONE]
    part = [f'{n} {len(g & hit)}/{len(g)}' for n, g in groups if g & hit and (game, n) not in DONE]
    return ', '.join(done + part) or '-'


def story_row(stage: str) -> tuple:
    """(README row, tested, total) for STORY_QUESTS: a quest is tested when a case file starts with its prefix."""
    files = [n for f, s in case_folders().items() if s == stage for n in os.listdir(f)]
    hit = {q for _, q, prefixes in STORY_QUESTS if any(n.startswith(prefixes) for n in files if prefixes)}
    groups = [(line, {q for ln, q, _ in STORY_QUESTS if ln == line}) for line in ('Main quest', 'Side quests')]
    game, _, confidence = STORY_GAME
    row = f'| {game} | {share(len(hit), len(STORY_QUESTS))} | {confidence} | {questlines_cell(game, groups, hit)} |'
    return row, len(hit), len(STORY_QUESTS)


def readme_block(plugins: dict, story: tuple) -> str:
    """The README's table: per game, quests tested, confidence, and each questline with a tested quest.

    `story` (story_row) follows the games and counts in the total.
    """
    out = ['| Game | Quests tested | Confidence | Questlines tested |', '|---|---:|---|---|']
    all_hit, all_total = 0, 0
    for game, plugin, scope, lines, confidence in GAMES:
        own, hit = plugins.get(plugin, (set(), set()))
        groups = [(n, g) for n, g in game_lines(own, scope, lines) if g]
        total, tested = sum(len(g) for _, g in groups), sum(len(g & hit) for _, g in groups)
        all_hit, all_total = all_hit + tested, all_total + total
        out.append(f'| {game} | {share(tested, total)} | {confidence} | {questlines_cell(game, groups, hit)} |')
    out.append(story[0])
    all_hit, all_total = all_hit + story[1], all_total + story[2]
    out.append(f'| **All games** | **{share(all_hit, all_total)}** | | |')
    return '\n'.join(out)


# ---------------------------------------------------------------------------
#  Untested quests with a follower or escort (Morrowind-format plugins)
# ---------------------------------------------------------------------------

#: An AI follow or escort command in a dialogue result or script.
FOLLOW = re.compile(r'\bai(follow|escort)\b', re.I)
#: A journal named by Journal / SetJournalIndex / GetJournalIndex, quoted (may hold spaces) or bare.
JOURNAL_REF = re.compile(r'\b(?:get|set)?journal(?:index)?\b\s*,?\s*(?:"([^"]+)"|([A-Za-z0-9_]+))', re.I)
#: The actor before `->AiFollow` / `->AiEscort`.
FOLLOWER = re.compile(r'"?([^"\r\n]+?)"?\s*->\s*ai(?:follow|escort)', re.I)


def follow_sites(record_dir: str) -> dict:
    """{journal id: {follower or script}} for every INFO result and script that runs AiFollow / AiEscort."""
    sites = {}
    for sig, key in (('MWIN', 'ResultScript'), ('SCPT', None)):
        path = os.path.join(record_dir, f'{sig}.txt')
        for rec in parse_export_file(path) if os.path.isfile(path) else []:
            text = str(rec.get(key, '')) if key else '\n'.join(str(v) for v in rec.values())
            text = unescape_value(text)
            if not FOLLOW.search(text):
                continue
            who = {m.group(1).strip() for m in FOLLOWER.finditer(text)}
            who = who or {rec.get('Actor') or rec.get('EditorID', '?')}
            for quoted, bare in JOURNAL_REF.findall(text):
                sites.setdefault((quoted or bare).lower(), set()).update(who)
    return sites


def untested_followers(export: str, plugins: dict) -> list:
    """[(plugin, journal id, followers)] for each untested own journal quest with a follow / escort site."""
    out = []
    for name, (own, hit) in plugins.items():
        record_dir = next((d for s, _, _ in STAGES for d in stage_record_dirs(export, s)
                           if os.path.basename(d) == name), None)
        if not record_dir or not os.path.isfile(os.path.join(record_dir, 'MWIN.txt')):
            continue
        out += [(name, jid, who) for jid, who in sorted(follow_sites(record_dir).items())
                if jid in own - hit]
    return out


# ---------------------------------------------------------------------------
#  Output
# ---------------------------------------------------------------------------

def write_readme(block: str, path: str = 'README.md') -> None:
    """Replaces the text between README_MARKS in `path` with `block`, UTF-8."""
    with open(path, encoding='utf-8') as fh:
        text = fh.read()
    start, end = README_MARKS
    a, b = text.index(start) + len(start), text.index(end)
    with open(path, 'w', encoding='utf-8', newline='') as fh:
        fh.write(text[:a] + '\n' + block + '\n' + text[b:])


def main() -> None:
    """Prints the plugin and folder tables, or with --readme the README block."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--export', default='export')
    ap.add_argument('--readme', action='store_true', help='print the README per-game block')
    ap.add_argument('--write-readme', action='store_true', help='rewrite the block inside README.md')
    ap.add_argument('--followers', action='store_true',
                    help='list untested journal quests whose dialogue or scripts run AiFollow / AiEscort')
    ap.add_argument('--logs', default=os.path.join('temp', 'full_run'),
                    help='full_run output whose runtime logs add the journals a run advanced')
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding='utf-8')
    plugins, folders = coverage(args.export, merge_reached(args.logs))
    if args.followers:
        for name, jid, who in untested_followers(args.export, plugins):
            print(f'{name}\t{jid}\t{", ".join(sorted(who))}')
        return
    if args.readme or args.write_readme:
        block = readme_block(plugins, story_row(STORY_GAME[1]))
        if args.write_readme:
            write_readme(block)
        print(block)
        return
    print('| Plugin | Journal quests | Checked by a case | Share |\n|---|---:|---:|---:|')
    for name, (own, hit) in plugins.items():
        print(f'| {name} | {len(own)} | {len(hit)} | {100 * len(hit) / len(own):.0f}% |')
    print('\n| Case folder | Stage | Cases | Quests named |\n|---|---|---:|---:|')
    for name, stage, cases, named in folders:
        print(f'| {name} | {stage or "-"} | {cases} | {named} |')


if __name__ == '__main__':
    main()
