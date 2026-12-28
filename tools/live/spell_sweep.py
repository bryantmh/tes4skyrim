"""Every distinct magic effect of a plugin cast by the player's own hand on the arena: does it leave the hand, does it
take hold of the right actor, does it do anything, and stills of it in the hand, on its way and on whom it struck.

    python -m tools.live.spell_sweep run --instance N --plan temp/<task>/plan.json --out temp/<task>/sweep
    python -m tools.live.spell_sweep sheet temp/<task>/sweep [--flagged]

Make the plan with `spell_plan`, start the game with `creature_sweep start`. LegacyRuntime.esp's last blank spell is
filled with each effect in turn, as spellmaking fills one. Results append to `results.jsonl`; a rerun takes the rest.
See: docs/commentary/headless_testing.md#spell-sweep
"""
import argparse
import json
import os
import struct
import sys
import time
from contextlib import closing

from PIL import Image, ImageDraw

from tools.live import attack_button, look
from tools.live import test_instance as ti
from tools.live.creature_sweep import active_plugins, actor_ptr, load_index
from tools.live.game_bridge import BridgeError
from tools.live.gun_range import Range
from tools.live.proof_capture import frame
from tools.live.tes4_cases import load_order

#: LegacyRuntime.esp and the local FormID of its last blank spell (tools/release/spell_slots.py).
RUNTIME_PLUGIN, BLANK = 'legacyruntime.esp', 0x9FF
#: SpellItem and MGEF offsets, as tes_runtime/legacy/spellmaking_forms.h lists them.
SPELL_EFFECTS, SPELL_COUNT, SPELL_HOSTILE, SPELL_MAIN, SPELL_COST = 0x58, 0x68, 0x70, 0x78, 0xC0
SPELL_CAST = 0xD0
#: Deliveries: on oneself, by a weapon's blow (cast here as a touch), aimed, at an actor.
SELF, CONTACT, AIMED, TARGET_ACTOR = 0, 1, 2, 3
#: Where the player stands on the arena's line, facing the target 350 along it: for an aimed spell, for a touch.
AIMED_FROM, TOUCH_FROM = -350, 455
#: EditorID prefix of the missile an actor's touch spell flies (magic_art.touch_projectile): it dies at touch distance.
TOUCH_MISSILE = 'TES4TouchProjectile'
#: Game seconds an effect with a duration is given at least: about 2.4 real ones.
LASTING = 60
#: Real seconds the hand charges before the still, and the bolt flies before its own.
CHARGE, FLIGHT, SETTLE = 0.12, 0.02, 0.15
#: Real seconds to wait for an effect to take hold: one with a duration, and an instant one, whose art is brief.
WAIT_LASTING, WAIT_INSTANT = 1.0, 0.03
#: What each watched value is lowered by before the cast, so a restoring effect shows.
HURT = 40
#: Archetypes that change an actor value: with no duration, only that change shows they worked.
VALUE_ARCHETYPES = {0, 4, 5, 34}
#: Actor values read before and after: what an instant effect changes.
WATCHED, WATCHED_INDEX = ('health', 'magicka', 'stamina'), (24, 25, 26)
#: One still on the sheet, the label strip above it, and effects per sheet row.
CELL, LABEL, ACROSS = (320, 180), 28, 2
#: The player's reference.
PLAYER = 0x14


class SpellTrial:
    """One effect's turn."""

    def __init__(self, arena: Range, row: dict, out: str):
        """Finds the effect and the blank spell in the running load order."""
        self.g, self.row, self.out = arena, row, out
        self.effect = load_index(row['plugin']) << 24 | int(row['id'], 16)
        self.spell = load_order(ti.plugins_txt()).index(RUNTIME_PLUGIN) << 24 | BLANK
        self.on = PLAYER if row['delivery'] == SELF else arena.target
        self.far = row['delivery'] == AIMED and not row['art'].get('projectile', '').startswith(TOUCH_MISSILE)
        self.bad, self.facts, self.stills = [], {}, {}

    def fill(self) -> None:
        """Writes the effect into the blank spell with its strongest authored numbers."""
        b, use = self.g.b, self.row['use']
        spell, effect = actor_ptr(b, self.spell), actor_ptr(b, self.effect)
        if not spell or not effect:
            raise BridgeError('%08X or its blank spell is not loaded' % self.effect)
        delivery = TARGET_ACTOR if self.row['delivery'] == CONTACT else self.row['delivery']
        lasting = max(LASTING, use['duration']) if use['duration'] else 0
        item = look.u64(b, look.u64(b, spell + SPELL_EFFECTS))
        b.writemem(item, struct.pack('<fIIIQf', max(1.0, use['magnitude']), use['area'] if delivery else 0, lasting, 0, effect,
                                     1.0))
        b.writemem(spell + SPELL_COUNT, struct.pack('<I', 1))
        b.writemem(spell + SPELL_HOSTILE, struct.pack('<I', self.row['flags'] & 1))
        b.writemem(spell + SPELL_MAIN, struct.pack('<Q', effect))
        b.writemem(spell + SPELL_COST, struct.pack('<I', 0))
        b.writemem(spell + SPELL_CAST, struct.pack('<II', self.row['cast'], delivery))

    def values(self) -> list:
        """The watched actor values of whoever the effect lands on."""
        return [look.number(self.g.b.console('getav %s' % name, ref=self.on)) for name in WATCHED]

    def carries(self, ref: int) -> bool:
        """Whether `ref` has the effect now."""
        return look.number(self.g.b.console('hasmagiceffect %08X' % self.effect, ref=ref)) > 0

    def still(self, name: str, ref: int, view: str, dist: float) -> None:
        """A still of `ref` with the world frozen as it is now."""
        if not self.row['stills']:
            return
        path = os.path.join(self.out, '%s_%s_%s.png' % (self.row['plugin'].split('.')[0], self.row['id'], name))
        look.free_camera(self.g.b, freeze=True)
        try:
            look.aim(self.g.b, ref, view, dist)
            frame(self.g.b, path)
            frame(self.g.b, path)
        finally:
            look.release(self.g.b)
        self.stills[name] = path

    def ready(self) -> None:
        """The spell in the right hand, the hands up, the player in place."""
        g = self.g
        g.arena.place_player((0, AIMED_FROM if self.far else TOUCH_FROM))
        g.b.batch(['set gamehour to 11', 'player.dispelallspells', 'player.addspell %08X' % self.spell, 'player.unequipall',
                   'player.equipspell %08X right' % self.spell], stop_on_error=False)
        g.draw()
        g.b.batch(['damageav %s %d' % (name, HURT) for name in WATCHED], ref=self.on, stop_on_error=False)
        time.sleep(SETTLE)

    def press(self) -> None:
        """One press and release, with stills of the charged hand and of the missile."""
        if attack_button.USER_EVENT not in self.g.buttons:
            self.g.buttons[attack_button.USER_EVENT] = attack_button.Button(self.g.b)
        button = self.g.buttons[attack_button.USER_EVENT]
        for held in (0.0, CHARGE / 2, CHARGE):
            button.send(1.0, held)
            time.sleep(CHARGE / 2)
        self.still('hand', PLAYER, 'front' if self.row['delivery'] in (SELF, AIMED) else 'side', 170)
        button.send(0.0, CHARGE * 2)
        time.sleep(FLIGHT)
        if self.far:
            self.still('flight', self.g.target, 'side', 420)

    def cast(self) -> None:
        """Casts, and judges whom the effect took hold of and what it changed."""
        before, landed = self.values(), False
        self.press()
        lasting = self.row['use']['duration'] > 0
        until = time.time() + (WAIT_LASTING if lasting else WAIT_INSTANT)
        while time.time() < until and not landed:
            landed = self.carries(self.on)
        self.still('struck', self.on, 'front' if self.on == PLAYER else 'side', 230)
        time.sleep(SETTLE)
        change = [round(b - a, 1) for a, b in zip(before, self.values())]
        self.facts.update(landed=landed, change=change)
        measurable = lasting or (self.row['archetype'] in VALUE_ARCHETYPES and self.row['value'] in WATCHED_INDEX)
        if measurable and not landed and not any(change):
            self.bad.append('NOTHING HAPPENED')
        if self.on != PLAYER and self.carries(PLAYER):
            self.bad.append('ON THE CASTER')

    def run(self) -> dict:
        """Every step; the result row."""
        self.fill()
        self.ready()
        self.cast()
        self.g.b.batch(['player.dispelallspells', 'player.unequipspell %08X right' % self.spell], stop_on_error=False)
        return {**self.facts, 'verdict': self.bad, 'stills': self.stills}


def results(out: str) -> list:
    """The rows saved so far."""
    path = os.path.join(out, 'results.jsonl')
    if not os.path.exists(path):
        return []
    with open(path, encoding='utf-8') as f:
        return [json.loads(line) for line in f]


def waiting(args) -> list:
    """The plan's rows of the loaded plugins that have no result yet."""
    done = {(row['plugin'], row['id']) for row in results(args.out)}
    loaded = active_plugins()
    with open(args.plan, encoding='utf-8') as f:
        rows = json.load(f)
    return [row for row in rows if row['plugin'].lower() in loaded and (row['plugin'], row['id']) not in done
            and (not args.only or {row['id'], row['edid']} & set(args.only))]


def run(args) -> int:
    """Casts until no effect is left or `--seconds` have passed; 0 when all are done."""
    os.makedirs(args.out, exist_ok=True)
    rows, started = waiting(args), time.time()
    with ti.connect(20) as bridge, closing(Range(bridge)) as arena:
        arena.enter()
        while rows and time.time() - started < args.seconds:
            row = rows.pop(0)
            try:
                arena.clear()
                result = SpellTrial(arena, row, args.out).run()
            except (BridgeError, look.NotInView) as error:
                if not ti.running_pid():
                    raise
                result = {'verdict': ['ERROR %s' % error], 'stills': {}}
            line = {key: row[key] for key in ('plugin', 'id', 'edid', 'name', 'delivery', 'archetype', 'art', 'faults')}
            line.update(result)
            with open(os.path.join(args.out, 'results.jsonl'), 'a', encoding='utf-8') as f:
                f.write(json.dumps(line) + '\n')
            print('%-10s %s %-44s %s %s' % (row['plugin'][:10], row['id'], row['edid'], result.get('change'),
                                            result['verdict']), flush=True)
    print('%d left' % len(rows))
    return 0 if not rows else 3


def paste(page: Image.Image, slot: int, row: dict) -> None:
    """One effect's label and stills in sheet slot `slot`."""
    left, top = slot % ACROSS * CELL[0] * 3, slot // ACROSS * (CELL[1] + LABEL)
    ImageDraw.Draw(page).text((left + 4, top + 2), '%s %s  %s\n%s %s' % (
        row['id'], row['edid'], row.get('change'), ' '.join('%s=%s' % pair for pair in row['art'].items()),
        row['verdict'] or ''), fill='white')
    for j, name in enumerate(('hand', 'flight', 'struck')):
        path = row['stills'].get(name, '')
        if os.path.exists(path):
            with Image.open(path) as image:
                page.paste(image.convert('RGB').resize(CELL), (left + j * CELL[0], top + LABEL))


def sheet(args) -> int:
    """Lays the stills out as `sheet_<n>.png`, three per effect, and prints the paths."""
    rows = [row for row in results(args.folder) if row['stills'] and (row['verdict'] or not args.flagged)]
    per = ACROSS * args.rows
    for start in range(0, len(rows), per):
        page = Image.new('RGB', (CELL[0] * ACROSS * 3, (CELL[1] + LABEL) * args.rows))
        for slot, row in enumerate(rows[start:start + per]):
            paste(page, slot, row)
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
    sweep.add_argument('--plan', required=True)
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
