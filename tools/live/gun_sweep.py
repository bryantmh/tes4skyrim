"""Every converted gun of one plugin in the player's hand on the firing range: drawn, fired at a target, reloaded,
bashed, aimed and put away. Each step is judged from LegacyRuntime's log, the target's health and the ammo left.

    python -m tools.live.gun_sweep run --instance N --plugin FalloutNV.esm --out temp/<task>/sweep [--seconds 55]
    python -m tools.live.gun_sweep sheet temp/<task>/sweep [--flagged]

Start the game with `creature_sweep start`. Results append to `results.jsonl`; a rerun takes only the guns left.
See: docs/commentary/headless_testing.md#gun-sweep
"""
import argparse
import json
import os
import re
import sys
import time
from contextlib import closing

from PIL import Image, ImageDraw

from tools.live import attack_button, look
from tools.live import test_instance as ti
from tools.live.creature_sweep import OFF_FORM_TYPE, load_index
from tools.live.game_bridge import BridgeError
from tools.live.graph_vars import actor_ptr
from tools.live.gun_range import Range

#: [Guns] ZoomKey and BashKey's shipped virtual keys.
ZOOM_KEY, BASH_KEY = 0x02, ord('V')
#: Where the player looks to hit the target in third person.
AIM_DOWN, AIM_SIDE = 5, -4
#: Real seconds a reload may take at test speed, and a held key needs to act.
RELOAD_LIMIT, KEY_LIMIT = 8.0, 2.0
#: One still on the sheet, the label strip above it, and guns per sheet row.
CELL, LABEL, ACROSS = (400, 225), 28, 2
_FIRED = re.compile(r"event 'arrowRelease'")
#: Real seconds without a new draw before the gun counts as ready.
DRAW_SETTLES = 0.2
#: TESForm::formType of a placed actor.
ACTOR_TYPE = 62
_STRUCK = re.compile(r'hit: (\w+) struck by')
#: The verdict on a gun the game's own scripts take back (a companion's).
TAKEN = 'TAKEN AWAY'
#: How long the trigger is held: a minigun spins up first.
TAP, BURST = 0.05, 0.6


def plan(plugin: str) -> list:
    """The guns of output folder `plugin`: its sidecar's rows with their EditorIDs."""
    stem = os.path.splitext(plugin)[0]
    path = os.path.join('output', plugin, 'SKSE', 'Plugins', 'LegacyRuntime', stem + '.guns.json')
    with open(path, encoding='utf-8') as f:
        sidecar = json.load(f)
    names, current = {}, ''
    with open(os.path.join('export', plugin, 'WEAP.txt'), encoding='utf-8', errors='replace') as f:
        for line in f:
            key, _, value = line.rstrip('\n').partition('=')
            if key == 'FormID':
                current = value[2:].upper()
            elif key == 'EditorID':
                names[current] = value
    for row in sidecar.get('mods', ()):
        names.setdefault(row['modded']['id'], names.get(row['gun']['id'], '?') + '+')
    return [dict(gun, id=local, edid=names.get(local.upper(), '?')) for local, gun in sorted(sidecar['guns'].items())]


class GunTrial:
    """One gun's turn on the range."""

    def __init__(self, gun_range: Range, row: dict, index: int, out: str):
        """`index` is the plugin's load-order slot."""
        self.g, self.row, self.out = gun_range, row, out
        self.form = index << 24 | int(row['id'], 16)
        self.round = index << 24 | int(row['ammo'][0]['id'], 16) if row['ammo'] else 0
        self.bad, self.facts, self.reloaded = [], {}, False

    def count(self, form: int) -> int:
        """How many of `form` the player carries; 0 for no form (a gun without ammo)."""
        return int(look.number(self.g.b.console('player.getitemcount %x' % form))) if form else 0

    def draw(self) -> bool:
        """The gun comes to hand and any second draw the equip starts is over; False when it never comes."""
        self.g.take(self.form, [self.round] if self.round and not self.row['thrown'] else [])
        if self.row['thrown']:
            self.g.b.console('player.additem %x 4' % self.form)
        self.g.log.take()
        self.g.draw()
        drawn = again = self.g.log.wait("event 'weaponDraw'")
        while again:
            self.g.log.wait("event 'tailCombatState'", 1.0)
            again = self.g.log.wait("event 'BeginWeaponDraw'", DRAW_SETTLES)
        return bool(drawn)

    def shoot(self, again: bool = True) -> None:
        """One trigger pull at the target: rounds spent, hits, damage. A stray hit is taken off the range and, with
        `again`, the shot repeated."""
        g, spent_form = self.g, self.form if self.row['thrown'] else self.round
        g.b.batch(['player.setangle x %d' % AIM_DOWN, 'player.setangle z %d' % AIM_SIDE])
        before, health = self.count(spent_form), g.target_health()
        g.log.take()
        g.press(attack_button.USER_EVENT, BURST if self.row['auto'] else TAP)
        if not g.log.wait("event 'TES4GunAttackEnd'|event 'arrowRelease'"):
            self.bad.append('NO SHOT' if self.count(self.form) else TAKEN)
            return
        g.log.wait("event 'TES4GunAttackEnd'", 2.0)
        self.settle(health)
        lines = g.log.take()
        self.reloaded = any("'TES4GunReloadEnd'" in line for line in lines)
        shots = sum(bool(_FIRED.search(line)) for line in lines)
        if self.strays(lines) and again:
            return self.shoot(False)
        self.facts.update(shots=shots, hits=self.hits(lines),
                          damage=round(health - g.target_health(), 1), spent=before - self.count(spent_form))
        want = shots * (1 if self.row['thrown'] else self.row['ammo_use'])
        if spent_form and self.facts['spent'] != want:
            self.bad.append('SPENT %d, WANTS %d' % (self.facts['spent'], want))
        if not self.row['thrown'] and self.facts['damage'] <= 0:
            self.bad.append('NO DAMAGE')

    def hits(self, lines: list) -> int:
        """How often the target was struck."""
        return [int(found.group(1), 16) for found in map(_STRUCK.search, lines) if found].count(self.g.target)

    def is_actor(self, ref: int) -> bool:
        """Whether `ref` is a living or dead actor; disabling a projectile in flight crashes the game."""
        found = actor_ptr(self.g.b, ref)
        return bool(found) and self.g.arena.m.read(found + OFF_FORM_TYPE, 1)[0] == ACTOR_TYPE

    def strays(self, lines: list) -> bool:
        """Whether only other actors were struck, a body lying in the way included; they are taken off the range."""
        named = {int(found.group(1), 16) for found in map(_STRUCK.search, lines) if found}
        struck = {ref for ref in named if ref == self.g.target or self.is_actor(ref)}
        for ref in struck - {self.g.target}:
            self.g.b.console('disable', ref=ref)
        return bool(struck) and self.g.target not in struck and not self.row['thrown']

    def settle(self, health: float) -> None:
        """Waits for the round to land: a missile or a grenade is slower than the clip."""
        until = time.time() + 1.0
        while time.time() < until and self.g.target_health() >= health:
            time.sleep(0.05)

    def reload(self) -> None:
        """The reload key's event plays the reload to its end; an emptied gun has reloaded by itself."""
        if self.reloaded or self.row['thrown'] or not self.row['clip_size']:
            return
        self.g.log.take()
        self.g.send('TES4GunReloadRequest')
        if not self.g.log.wait("event 'TES4GunReloadEnd'", RELOAD_LIMIT):
            self.bad.append('NO RELOAD END')
        self.g.log.wait("event 'TES4GunJamEnd'", 0.5)

    def bash(self) -> None:
        """The bash key swings the gun."""
        if self.row['thrown']:
            return
        self.g.log.take()
        with self.g.holding(BASH_KEY):
            done = self.g.log.wait('bash: the key', KEY_LIMIT)
        if 'bashes' not in done:
            self.bad.append('NO BASH')
        elif not self.g.log.wait("event 'HitFrame'", KEY_LIMIT):
            self.bad.append('BASH WITHOUT HIT FRAME')
        self.g.log.wait("event 'bashStop'|event 'attackStop'", 1.0)

    def still(self, name: str) -> str:
        """A still of the player with the gun; its path."""
        path = os.path.join(self.out, '%s_%s.png' % (self.row['id'], name))
        self.g.still(path, '', None, 'side', 110)
        return path

    def aim(self) -> str:
        """A still while the zoom key is down."""
        with self.g.holding(ZOOM_KEY):
            time.sleep(0.4)
            return self.still('aim')

    def holster(self) -> None:
        """The gun goes away."""
        self.g.log.take()
        self.g.draw(False)
        if not self.g.log.wait(r"event '(weaponSheathe|\w*unequip\w*)'"):
            self.bad.append('NOT PUT AWAY')

    def run(self) -> dict:
        """Every step; the result row, with the runtime log of a gun that failed one."""
        stills, start = {}, self.g.log.mark()
        self.g.clear()
        if not self.draw():
            self.bad.append('NOT DRAWN')
        else:
            stills['ready'] = self.still('ready')
            self.shoot()
        if stills and TAKEN not in self.bad:
            self.reload()
            self.bash()
            stills['aim'] = self.aim()
            self.holster()
        trail = {'log': self.g.log.since(start)} if self.bad else {}
        return {'id': self.row['id'], 'edid': self.row['edid'], 'class': self.row['class'], **self.facts,
                'verdict': self.bad, 'stills': stills, **trail}


def results(out: str) -> list:
    """The rows saved so far."""
    path = os.path.join(out, 'results.jsonl')
    if not os.path.exists(path):
        return []
    with open(path, encoding='utf-8') as f:
        return [json.loads(line) for line in f]


def run(args) -> int:
    """Runs guns until none is left or `--seconds` have passed; 0 when all are done."""
    os.makedirs(args.out, exist_ok=True)
    done, started = {row['id'] for row in results(args.out)}, time.time()
    rows = [row for row in plan(args.plugin) if row['id'] not in done
            and (not args.only or {row['id'], row['edid']} & set(args.only))]
    index = load_index(args.plugin)
    with ti.connect(20) as bridge, closing(Range(bridge)) as gun_range:
        gun_range.enter()
        while rows and time.time() - started < args.seconds:
            row = rows.pop(0)
            try:
                result = GunTrial(gun_range, row, index, args.out).run()
            except (BridgeError, look.NotInView) as error:
                if not ti.running_pid():
                    raise
                result = {'id': row['id'], 'edid': row['edid'], 'verdict': ['ERROR %s' % error], 'stills': {}}
            with open(os.path.join(args.out, 'results.jsonl'), 'a', encoding='utf-8') as f:
                f.write(json.dumps(result) + '\n')
            print('%s %-32s shots %s hits %s damage %s spent %s  %s' % (
                row['id'], row['edid'], *(result.get(k) for k in ('shots', 'hits', 'damage', 'spent')),
                result['verdict']), flush=True)
    print('%d left' % len(rows))
    return 0 if not rows else 3


def paste_gun(page: Image.Image, slot: int, row: dict) -> None:
    """The gun's label and stills in sheet slot `slot`."""
    left, top = slot % ACROSS * CELL[0] * 2, slot // ACROSS * (CELL[1] + LABEL)
    ImageDraw.Draw(page).text((left + 4, top + 2), '%s %s  dmg %s\n%s' % (
        row['id'], row['edid'], row.get('damage'), row['verdict'] or ''), fill='white')
    for j, path in enumerate(row['stills'].values()):
        if os.path.exists(path):
            with Image.open(path) as image:
                page.paste(image.convert('RGB').resize(CELL), (left + j * CELL[0], top + LABEL))


def sheet(args) -> int:
    """Lays the stills out as `sheet_<n>.png`, two per gun, and prints the paths."""
    rows = [row for row in results(args.folder) if row['stills'] and (row['verdict'] or not args.flagged)]
    per = ACROSS * args.rows
    for start in range(0, len(rows), per):
        page = Image.new('RGB', (CELL[0] * ACROSS * 2, (CELL[1] + LABEL) * args.rows))
        for slot, row in enumerate(rows[start:start + per]):
            paste_gun(page, slot, row)
        path = os.path.join(args.folder, 'sheet_%02d.png' % (start // per))
        page.save(path)
        print(path)
    return 0


def main() -> int:
    """Command-line entry point."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    actions = parser.add_subparsers(dest='action', required=True)
    sweep = actions.add_parser('run')
    sweep.add_argument('--instance', type=int, required=True)
    sweep.add_argument('--plugin', required=True)
    sweep.add_argument('--out', required=True)
    sweep.add_argument('--only', nargs='*', default=[])
    sweep.add_argument('--seconds', type=float, default=55)
    sheets = actions.add_parser('sheet')
    sheets.add_argument('folder')
    sheets.add_argument('--rows', type=int, default=6)
    sheets.add_argument('--flagged', action='store_true')
    args = parser.parse_args()
    if args.action == 'sheet':
        return sheet(args)
    ti.use_instance(args.instance)
    return run(args)


if __name__ == '__main__':
    sys.exit(main())
