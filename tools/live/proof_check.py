"""`proof check`: verifies every before/after pair of a proof task and draws the comparison each pair gets.

A pair passes when both items exist, neither is blank, they differ, the after was taken on a newer build than
the before, and a task whose bug is in game has no GUI/render items. Stills and charts compare as a
side-by-side PNG, clips as a side-by-side GIF playing in sync; each half is captioned with what it shows.

See: docs/plans/e2e_blast_radius_and_proof.md#5-provenance-and-the-gates
"""
import os
import textwrap

from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageSequence, ImageStat

#: Grayscale standard deviation below which a frame is blank (black load screen, solid fill).
BLANK_STDDEV = 4.0
#: The two phases of a proof, in the order they must be taken.
PHASES = ('before', 'after')
#: Sources that are not the game: allowed only on a task whose bug has no game moment.
NOT_GAME = ('gui', 'render')
#: The source of a screenshot the user sent: a before only, and good for any task.
USER = 'user'
#: Caption font size and the characters a caption line holds per 640 pixels of width.
FONT_SIZE, CHARS_PER_640 = 15, 80


def frames(path: str) -> list:
    """Every frame of a still or a GIF, as RGB images."""
    with Image.open(path) as image:
        return [f.convert('RGB') for f in ImageSequence.Iterator(image)]


def blank(path: str) -> bool:
    """Whether the item's middle frame is near-uniform."""
    shown = frames(path)
    return ImageStat.Stat(shown[len(shown) // 2].convert('L')).stddev[0] < BLANK_STDDEV


def identical(a: str, b: str) -> bool:
    """Whether two items have the same frames."""
    left, right = frames(a), frames(b)
    return len(left) == len(right) and all(
        x.size == y.size and not ImageChops.difference(x, y).getbbox() for x, y in zip(left, right))


def pair_problems(folder: str, name: str, pair: dict, where: str) -> list:
    """What is wrong with one before/after pair; [] when it passes."""
    missing = [phase for phase in PHASES if phase not in pair]
    if missing:
        return ['%s: no %s item' % (name, ' or '.join(missing))]
    files = [os.path.join(folder, pair[phase]['file']) for phase in PHASES]
    problems = ['%s: %s is missing' % (name, f) for f in files if not os.path.isfile(f)]
    if problems:
        return problems
    problems = ['%s: %s is blank' % (name, os.path.basename(f)) for f in files if blank(f)]
    problems += ['%s: %s is a %s image, not the game; this task\'s bug is in game' % (name, phase, pair[phase]['source'])
                 for phase in PHASES if where == 'game' and pair[phase].get('source') in NOT_GAME]
    if os.path.splitext(files[0])[1] != os.path.splitext(files[1])[1]:
        problems.append('%s: before and after are different kinds (%s, %s)' % (name, *map(os.path.basename, files)))
    elif identical(*files):
        problems.append('%s: the after is identical to the before' % name)
    prints = [pair[phase].get('fingerprint') for phase in PHASES]
    if all(prints) and prints[0] == prints[1]:
        problems.append('%s: after was taken on the same instance build as before; rebuild the stages you changed, '
                        'run `test_instance build`, relaunch, reproduce, capture again' % name)
    return problems


def caption(width: int, phase: str, shows: str) -> Image.Image:
    """The header above one half: the phase and what the item shows, wrapped to `width`."""
    font = ImageFont.load_default(size=FONT_SIZE)
    lines = textwrap.wrap('%s: %s' % (phase.upper(), shows or '(no --shows given)'),
                          max(20, CHARS_PER_640 * width // 640))
    header = Image.new('RGB', (width, 8 + (FONT_SIZE + 4) * len(lines)), 'white')
    draw = ImageDraw.Draw(header)
    for i, line in enumerate(lines):
        draw.text((6, 4 + (FONT_SIZE + 4) * i), line, fill='firebrick' if phase == 'before' else 'darkgreen',
                  font=font)
    return header


def side_by_side(left: Image.Image, right: Image.Image, heads: tuple) -> Image.Image:
    """`left` and `right` next to each other under their captions."""
    top = max(h.height for h in heads)
    sheet = Image.new('RGB', (left.width + right.width + 10, top + max(left.height, right.height)), 'white')
    sheet.paste(heads[0], (0, 0))
    sheet.paste(heads[1], (left.width + 10, 0))
    sheet.paste(left, (0, top))
    sheet.paste(right, (left.width + 10, top))
    return sheet


def compare(folder: str, name: str, pair: dict) -> str:
    """Writes the pair's comparison (`compare_<name>.png`, or `.gif` for clips); its path."""
    files = [os.path.join(folder, pair[phase]['file']) for phase in PHASES]
    left, right = frames(files[0]), frames(files[1])
    heads = tuple(caption(img[0].width, phase, pair[phase].get('shows', ''))
                  for img, phase in zip((left, right), PHASES))
    count = max(len(left), len(right))
    sheets = [side_by_side(left[min(i, len(left) - 1)], right[min(i, len(right) - 1)], heads) for i in range(count)]
    ext = '.gif' if count > 1 else '.png'
    path = os.path.join(folder, 'compare_%s%s' % (name, ext))
    if count > 1:
        with Image.open(files[0]) as first:
            duration = first.info.get('duration', 100)
        sheets[0].save(path, save_all=True, append_images=sheets[1:], duration=duration, loop=0)
    else:
        sheets[0].save(path)
    return path
