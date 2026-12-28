"""Lays a creature sweep's stills out as labelled contact sheets, one row per creature.

    python -m tools.live.creature_sheet temp/<task>/sweep [--rows 6] [--flagged] [--only NAME...]

See: docs/commentary/headless_testing.md#creature-sweep
"""
import argparse
import json
import os

from PIL import Image, ImageDraw

#: The columns, the size of one still on the sheet and the label strip above each row.
COLUMNS, CELL, LABEL = ('front', 'side', 'attack', 'dead'), (400, 225), 16


def stills(row: dict) -> list:
    """The row's stills in column order; the attack column takes the cast, shot or swing taken."""
    taken = row['stills']
    attack = taken.get('cast') or taken.get('ranged') or taken.get('melee')
    return [taken.get('front'), taken.get('side'), attack, taken.get('dead')]


def sheet(rows: list, path: str) -> None:
    """One sheet of `rows` as PNG `path`."""
    page = Image.new('RGB', (CELL[0] * len(COLUMNS), (CELL[1] + LABEL) * len(rows)))
    draw = ImageDraw.Draw(page)
    for i, row in enumerate(rows):
        top = i * (CELL[1] + LABEL)
        draw.text((4, top + 2), '%s  %s  "%s"  %s  %s' % (
            row['folder'], row['edid'], row['name'], row.get('summary', ''), row['verdict']), fill='white')
        for j, name in enumerate(stills(row)):
            if name and os.path.exists(name):
                with Image.open(name) as image:
                    page.paste(image.convert('RGB').resize(CELL), (j * CELL[0], top + LABEL))
    page.save(path)


def main() -> None:
    """Writes `sheet_<n>.png` files beside the results and prints their paths."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('folder')
    parser.add_argument('--rows', type=int, default=6)
    parser.add_argument('--flagged', action='store_true')
    parser.add_argument('--only', nargs='*', default=[])
    args = parser.parse_args()
    with open(os.path.join(args.folder, 'results.jsonl'), encoding='utf-8') as f:
        rows = [json.loads(line) for line in f]
    rows = [row for row in rows if (row['verdict'] or not args.flagged)
            and (not args.only or {row['folder'], row['edid']} & set(args.only))]
    for start in range(0, len(rows), args.rows):
        path = os.path.join(args.folder, 'sheet_%02d.png' % (start // args.rows))
        sheet(rows[start:start + args.rows], path)
        print(path)


if __name__ == '__main__':
    main()
