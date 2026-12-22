"""Prior work on a problem, across every game: the worklog entries, docs and commits that already looked into it.

    python -m tools.live.prior_work "<bug text, failing step, function or record names>" [--top 8]

Ranks (BM25) every worklog row and paragraph of `docs/audits/` (archives included), every paragraph of
`docs/commentary/`, and every commit subject, and prints the best hits as `file:line` with an excerpt. `proof
start` and a failed case print it on their own, so a Nehrim bug shows what the Oblivion runs already found.

See: docs/plans/e2e_blast_radius_and_proof.md#7-prior-work-across-games
"""
import argparse
import glob
import math
import os
import re
import subprocess
import sys
from collections import Counter

from core.subprocess_flags import POPEN_FLAGS

#: The repository root.
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
#: The markdown searched.
SOURCES = ('docs/audits/*.md', 'docs/commentary/*.md')
#: A search word: identifiers whole (GetIsID, fAIMinGreetingDistance, sit_at), lowercased.
WORD = re.compile(r'[A-Za-z_][A-Za-z0-9_]{2,}')
#: Words too common in these documents to rank by.
STOP = frozenset('the and for with that this was not are but from its when has have into than then case run '
                 'runs passed pass fail failed stop fix fixed one two new game player'.split())
#: BM25 constants.
K1, B = 1.2, 0.75
#: Characters of a hit shown.
EXCERPT = 260


def words(text: str) -> list:
    """The ranked words of `text`."""
    return [w for w in (m.lower() for m in WORD.findall(text)) if w not in STOP]


def chunks_of(path: str) -> list:
    """(line, text) per table row, and per paragraph under its heading, of markdown file `path`."""
    with open(path, encoding='utf-8', errors='replace') as f:
        lines = f.read().splitlines()
    found, heading, para, start = [], '', [], 0
    for i, line in enumerate(lines + ['']):
        if line.startswith('#'):
            heading = line.lstrip('# ')
        if line.startswith('|') and not line.startswith('|---'):
            found.append((i + 1, '%s: %s' % (heading, line)))
        elif line.strip() and not line.startswith(('#', '|')):
            start = start if para else i + 1
            para.append(line)
            continue
        if para:
            found.append((start, '%s: %s' % (heading, ' '.join(para))))
            para = []
    return found


def corpus() -> list:
    """(where, text) for every searchable chunk: markdown rows and paragraphs, then commit subjects."""
    found = []
    for pattern in SOURCES:
        for path in sorted(glob.glob(os.path.join(REPO, pattern))):
            rel = os.path.relpath(path, REPO).replace(os.sep, '/')
            found += [('%s:%d' % (rel, line), text) for line, text in chunks_of(path)]
    log = subprocess.run(['git', 'log', '--format=%h %s'], cwd=REPO, capture_output=True, text=True,
                         encoding='utf-8', errors='replace', check=False, **POPEN_FLAGS).stdout
    found += [('commit ' + line[:8], line[9:]) for line in log.splitlines() if line.strip()]
    return found


def search(query: str, top: int = 8) -> list:
    """The `top` best (score, where, text) chunks for `query`."""
    wanted = set(words(query))
    if not wanted:
        return []
    chunks = corpus()
    bags = [Counter(words(text)) for _where, text in chunks]
    average = sum(sum(bag.values()) for bag in bags) / max(len(bags), 1)
    df = Counter(w for bag in bags for w in wanted & bag.keys())
    idf = {w: math.log(1 + (len(bags) - df[w] + 0.5) / (df[w] + 0.5)) for w in wanted}
    scored = []
    for (where, text), bag in zip(chunks, bags):
        size = sum(bag.values())
        score = sum(idf[w] * bag[w] * (K1 + 1) / (bag[w] + K1 * (1 - B + B * size / average))
                    for w in wanted if w in bag)
        if score:
            scored.append((score, where, text))
    return sorted(scored, reverse=True)[:top]


def report(query: str, top: int = 8) -> list:
    """Printable lines: the best prior-work hits for `query`, or a line saying there are none."""
    hits = search(query, top)
    if not hits:
        return ['prior work: nothing found for this text']
    lines = ['PRIOR WORK (read these before probing; a theory already ruled out needs new evidence):']
    encoding = sys.stdout.encoding or 'utf-8'
    for _score, where, text in hits:
        excerpt = ' '.join(text.split())[:EXCERPT].encode(encoding, 'replace').decode(encoding)
        lines.append('  %s  %s' % (where, excerpt))
    return lines


def main() -> int:
    """Command-line entry point."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('query', help='bug text, failing step, function, record or script names')
    parser.add_argument('--top', type=int, default=8)
    args = parser.parse_args()
    sys.stdout.buffer.write(('\n'.join(report(args.query, args.top)) + '\n').encode('utf-8'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
