"""A firing range on a running test instance: the player (or an NPC) holds a converted gun, and each clip it plays
can be frozen on screen the moment LegacyRuntime's log names it.

The runtime logs every graph event of a player holding a gun ("trace: event '1hpjama' ..."), so a step waits for
its event there instead of guessing a delay; at --fast a two second reload is over in a tenth of a real second.
Address Library ids and offsets are 1.6.1170's. Test code only.

    from tools.live.gun_range import Range
    with ti.connect(20) as bridge, closing(Range(bridge)) as gun:
        gun.enter()
        gun.take(0x05004322, [0x05029364])
        gun.draw()
        gun.still('temp/guns/reload.png', "event '1hpreload", gun.tap, 'side')

See: docs/commentary/headless_testing.md#gun-sweep
"""
import os
import re
import time

from tools.live import attack_button, look, runtime_input
from tools.live import test_instance as ti
from tools.live.creature_sweep import Arena
from tools.live.game_bridge import Bridge, BridgeError
from tools.live.proof_capture import frame

#: Papyrus natives called with (vm, stack, ...): Actor.DrawWeapon, Game.ForceThirdPerson / ForceFirstPerson.
DRAW_WEAPON, THIRD_PERSON, FIRST_PERSON = 54779, 55565, 55564
#: How far ahead the target stands; a bandit, restrained: one with its AI off takes no hits.
TARGET_RANGE, TARGET = 350, 0x000C3CA0
#: Rounds of each kind a gun is given.
ROUNDS = 400
#: Real seconds an event may take at test speed before it counts as missing.
EVENT_LIMIT = 6.0


class RuntimeLog:
    """The lines LegacyRuntime.log gains after this object was made or last read."""

    def __init__(self):
        """Starts at the log's end."""
        self.file = open(os.path.join(ti.MY_GAMES, 'SKSE', ti.RUNTIME_LOG), encoding='utf-8', errors='replace')
        self.file.seek(0, 2)
        self.lines, self.next = [], 0

    def fetch(self) -> None:
        """Appends what the log has gained to `lines`."""
        self.lines += [line.rstrip('\n') for line in self.file.readlines()]

    def skip(self) -> None:
        """The next `wait` looks only at lines still to come."""
        self.fetch()
        self.next = len(self.lines)

    def mark(self) -> int:
        """The log's present end, for `since`."""
        self.fetch()
        return self.file.tell()

    def since(self, mark: int) -> list:
        """Every line logged after `mark`."""
        self.fetch()
        self.file.seek(mark)
        return [line.rstrip('\n') for line in self.file.readlines()]

    def wait(self, pattern: str, limit: float = EVENT_LIMIT) -> str:
        """The first line after the last one waited for that matches `pattern`, or '' after `limit` seconds."""
        want, until = re.compile(pattern), time.time() + limit
        while time.time() < until:
            self.fetch()
            for at in range(self.next, len(self.lines)):
                if want.search(self.lines[at]):
                    self.next = at + 1
                    return self.lines[at]
            time.sleep(0.001)
        return ''

    def take(self) -> list:
        """Every line kept so far, which are then forgotten."""
        self.fetch()
        taken, self.lines, self.next = self.lines, [], 0
        return taken


class Range:
    """The player on the open arena with a gun, a target in front."""

    def __init__(self, bridge: Bridge):
        """Reads the arena's fixed addresses and opens the log."""
        self.b, self.arena, self.log = bridge, Arena(bridge), RuntimeLog()
        self.target, self.buttons = 0, {}

    def enter(self) -> None:
        """Puts the player on the land arena, in third person, with a target that stands still."""
        self.arena.enter('land')
        self.b.call(id=THIRD_PERSON, args_=[0, 0, 0])
        self.new_target()

    def new_target(self) -> None:
        """A fresh target in front of the player, too healthy to die."""
        self.close()
        self.arena.place_player((0, TARGET_RANGE))
        self.target = self.arena.spawn(TARGET)[1]
        spot = [value + shift for value, shift in zip(self.arena.home, (0, TARGET_RANGE, 60))]
        for line in ('setrestrained 1', 'removeallitems', 'setav aggression 0', 'forceav health 1000000', 'setav healrate 0',
                     *('setpos %s %f' % pair for pair in zip('xyz', spot))):
            self.b.console(line, ref=self.target)
        self.arena.place_player((0, 0))

    def close(self) -> None:
        """Removes the target."""
        if self.target:
            self.b.batch(['disable', 'markfordelete'], ref=self.target, stop_on_error=False)
        self.target = 0

    def clear(self) -> None:
        """Removes whoever has wandered in, and stands up a fresh target: a blast moves the old one."""
        self.b.batch(['killall', 'player.stopcombat'], stop_on_error=False)
        self.new_target()

    def target_health(self) -> float:
        """The target's health."""
        return look.number(self.b.console('getav health', ref=self.target))

    def take(self, gun: int, rounds: list) -> None:
        """Gives the player `gun` with ROUNDS of each round, in hand; whatever was carried is gone."""
        self.b.batch(['player.removeallitems', 'player.additem %x 1' % gun]
                     + ['player.additem %x %d' % (form, ROUNDS) for form in rounds]
                     + ['player.equipitem %x' % gun], stop_on_error=False)

    def draw(self, out: bool = True) -> None:
        """Draws the gun, or puts it away; a message box left open would hold the game paused, so it is answered."""
        ti.press_message_button(self.b, 0)
        self.b.call(id=DRAW_WEAPON, args_=[0, 0, self.arena.player]) if out else self.press('Ready Weapon')

    def press(self, event: str, hold: float = 0.05) -> None:
        """One press of control `event`, as the input arrives."""
        if event not in self.buttons:
            self.buttons[event] = attack_button.Button(self.b, event)
        self.buttons[event].tap(hold)

    def tap(self) -> None:
        """One pull of the trigger."""
        self.press(attack_button.USER_EVENT)

    def holding(self, vk: int):
        """A context in which virtual key `vk` (a [Guns] key) is down."""
        return runtime_input.held(self.b, vk, ti.BUILD.window_class)

    def send(self, event: str) -> None:
        """Graph event `event` to the player."""
        self.b.console('player.sae %s' % event)

    def freeze_on(self, pattern: str, act) -> str:
        """Runs `act` (None: nothing to do) and freezes the world at the first log line matching `pattern` (none: at
        once); that line, '' when none came."""
        if act:
            self.log.skip()
            act()
        line = self.log.wait(pattern) if pattern else 'now'
        if line:
            self.b.console('tfc 1')
        return line

    def still(self, path: str, pattern: str, act, view: str, dist: float = 0.0) -> str:
        """A still of the player from `view`, frozen where `pattern` was logged after `act`; that line."""
        line = self.freeze_on(pattern, act)
        if not line:
            return ''
        try:
            if not look.is_free(self.b):
                raise BridgeError('the world did not freeze')
            look.aim(self.b, 0x14, view, dist)
            frame(self.b, path)
        finally:
            look.release(self.b)
        return line
