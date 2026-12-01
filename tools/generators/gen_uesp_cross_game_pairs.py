"""Generate the UESP cross-game equivalence table the vanilla swap review uses for renamed things.

Usage:
    python tools/generators/gen_uesp_cross_game_pairs.py [-o tools/audit/uesp_cross_game_pairs.json]

UESP's Lore pages (Bestiary, Flora, cuisine, ...) give each creature or plant one entry whose template fields link
its page in every game (`|harvest=[[Morrowind:Trama Root]]{{MW}}, [[Skyrim:Trama Root]]{{DB}}`). A template-field
line linking a source-game page and a Skyrim page is UESP's statement that they are the same thing; prose lines
are skipped, since they mention unrelated things side by side. Output: sorted [source game, source name, Skyrim
name, Lore page] rows.
See: docs/plans/vanilla_swaps.md#review-page
"""

import argparse
import json
import re
from pathlib import Path

from tools.misc.uesp_lookup import pages

ROOT = Path(__file__).resolve().parents[2]
#: UESP namespace -> the source game it belongs to.
SOURCE_GAMES = {'Morrowind': 'Morrowind', 'Tribunal': 'Morrowind', 'Bloodmoon': 'Morrowind',
                'Oblivion': 'Oblivion', 'Shivering': 'Oblivion'}
VANILLA_SPACES = frozenset({'Skyrim', 'Dragonborn', 'Dawnguard'})
LINK = re.compile(r'\[\[(\w+):([^|\]#]+)')


def line_pairs(line: str) -> set:
    """{(source game, source name, Skyrim name)} linked together on one template-field line."""
    links = LINK.findall(line)
    sources = {(SOURCE_GAMES[ns], name.strip()) for ns, name in links if ns in SOURCE_GAMES}
    vanilla = {name.strip() for ns, name in links if ns in VANILLA_SPACES}
    return {(game, src, van) for game, src in sources for van in vanilla}


def lore_field_lines():
    """Every template-field line (starting with '|') of every Lore page, with its page title."""
    for title, text in pages():
        if title.startswith('Lore:'):
            yield from ((title, line) for line in text.splitlines() if line.lstrip().startswith('|'))


def cross_game_pairs() -> list:
    """Every (source game, source name, Skyrim name, Lore page) row of the dump, sorted."""
    found = {}
    for title, line in lore_field_lines():
        for pair in line_pairs(line):
            found.setdefault(pair, title)
    return [[*pair, page] for pair, page in sorted(found.items())]


def main():
    """Write the table."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('-o', '--out', default=str(ROOT / 'tools' / 'audit' / 'uesp_cross_game_pairs.json'))
    rows = cross_game_pairs()
    Path(ap.parse_args().out).write_text(json.dumps(rows, indent=0), encoding='utf-8')
    print(f'{len(rows)} pairs')


if __name__ == '__main__':
    main()
