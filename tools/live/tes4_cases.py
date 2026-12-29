"""The harness's half of a TES4 quest run: names, console lines and conditions.

A `.tes4test` case names the ORIGINAL TES4 EditorIDs. Skyrim keeps no
EditorID for a placed reference or most base objects at runtime, so the
harness reads each converted plugin of the instance's load order once,
turns every name into its runtime FormID, and answers the runner's `run`
and `judge` requests through the bridge console.

See: docs/commentary/headless_testing.md#tes4-quest-cases
"""
import glob
import math
import os
import re
import struct
import time

from core.plugin_masters import REDGUARD_SOURCE
from tes5_import.base.tes5_reader import masters, subrecords, walk, zstr
from tools.live.game_bridge import Bridge, BridgeError
from tools.live.look import sight
from tools.live.quest_debug import parse_sqv

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
#: Always loaded before Plugins.txt, in this order; each takes one load index.
VANILLA_MASTERS = ('skyrim.esm', 'update.esm', 'dawnguard.esm', 'hearthfires.esm', 'dragonborn.esm')
#: The TES4 header flag that makes a plugin light: it takes no full load index.
LIGHT_FLAG = 0x200
#: The runtime's own plugin, which ships inside its mod's folder; no case numbers its records.
RUNTIME_PLUGIN = os.path.join('TESRuntime', 'LegacyRuntime.esp')
#: The TES4 header flag that loads a plugin among the masters, before every plain plugin.
MASTER_FLAG = 0x1
#: Steps whose argument is a single reference the runner acts on.
TARGET_STEPS = ('talk', 'activate', 'take', 'equip', 'approach', 'defend', 'follow')
#: Steps with several arguments: which of them are references.
REF_ARGUMENTS = {'punch': (1,), 'strike': (1,), 'cover': (0, 1), 'board': (0,), 'ride': (1,)}
#: The object whose position a `press` control waits for (`Forward@009D4A5D.x>-20`).
PRESS_REF = re.compile(r'(?<=[@!])([0-9A-Fa-f]{8})(?=\.[xyz][<>])')
COMPARE = re.compile(r'^(.*?)\s*(==|!=|>=|<=|>|<)\s*(-?\d+(?:\.\d+)?)\s*$')
QUEST_VAR = re.compile(r'^([A-Za-z_]\w*|[0-9A-Fa-f]{8})\.([A-Za-z_]\w*)$')
TARGETED = re.compile(r'^([A-Za-z_]\w*|[0-9A-Fa-f]{8})\.(.+)$')
#: A console line on the reference a script variable holds: `<ref>.<variable>.<command>`.
HELD = re.compile(r'^([A-Za-z_]\w*|[0-9A-Fa-f]{8})\.([A-Za-z_]\w*)\.(.+)$')
#: A `run` line that runs only while its condition holds: `when <condition>: <console line>`.
GUARDED = re.compile(r'^when\s+(.+?):\s+(.+)$', re.I)
#: Seconds a console line refused as E_LOADING (a loading screen or a game-freezing PlayBink) is offered again.
LOADING_RETRY_SECONDS = 600
NUMBER = re.compile(r'(?:>>|=|:|Gold is)\s*(-?\d+(?:\.\d+)?)')
#: A console token: a name or FormID, or `#<token>`, which goes to the game as written (a Skyrim FormID).
TOKEN = re.compile(r'#?\w+')
#: A resolved `player.moveto <FormID>` with no offset of its own.
MOVE_ONTO = re.compile(r'^player\.moveto ([0-9A-F]{8})$', re.I)
#: A resolved `player.moveto <target> aside <caster>`.
MOVE_ASIDE = re.compile(r'^player\.moveto ([0-9A-F]{8}) aside ([0-9A-F]{8})$', re.I)
#: A resolved `player.cast <spell> <target> <hand>`.
CAST_AT = re.compile(r'^player\.cast [0-9A-F]{8} ([0-9A-F]{8})\b', re.I)
#: A resolved `player.sight <ref> [<units above its origin>]`.
SIGHT_AT = re.compile(r'^player\.sight ([0-9A-F]{8})(?: (-?\d+(?:\.\d+)?))?$', re.I)
#: How far off the caster's line the player steps.
ASIDE = 120.0
#: How far in front of an actor the player lands: the runner's `kTalkStandOff`.
STAND_OFF = 80.0
#: The player's reference.
PLAYER = 0x14
HEX_ID = re.compile(r'^[0-9A-Fa-f]{8}$')
POINT = re.compile(r'^-?\d+(?:\.\d+)?\s+-?\d+(?:\.\d+)?\s+-?\d+(?:\.\d+)?$')
#: The prefix a converted record carries when its TES4 EditorID is taken in Skyrim.esm (MQ00 -> TES4MQ00).
RENAMED = 'tes4'
#: Records the game finds by EditorID at runtime (`setstage MQ101 10`), so the console gets their name.
KEPT_NAMES = (b'QUST', b'GLOB')
#: The engine's text, which `ask` and `hear` compare bytes against: cp1252, as the plugins store it.
GAME_ENCODING = 'cp1252'
#: Console keywords never swapped for a same-named record (Oblivion.esm has EditorIDs `z` and `player`).
CONSOLE_WORDS = frozenset(('player', 'x', 'y', 'z'))
#: Console commands that find their cell or worldspace by EditorID, so their arguments are never swapped.
BY_NAME_COMMANDS = frozenset(('coc', 'cow'))
#: What an export writes before the hex id of a Skyrim.esm form.
SKYRIM_FORM = 'Skyrim:'
#: How `sqv` prints a Papyrus bool.
BOOLS = {'true': 1.0, 'false': 0.0}


class Names:
    """Every EditorID of the instance's converted plugins, as runtime FormIDs."""

    def __init__(self):
        """An empty index."""
        self.ids = {}
        self.quests = {}
        self.placed = {}
        #: Load index of each TES4 file a FormID's index byte names, in the plugin under test.
        self.tes4_slots = []
        #: Runtime FormID -> EditorID, made on first use.
        self.by_id = None
        #: Every placed actor's runtime FormID, made on first use.
        self.actor_refs = None

    def from_tes4(self, hex_id: str) -> int:
        """The runtime FormID of a TES4 FormID of the plugin under test (the last
        converted one loaded); a converted record keeps its low 24 bits, and the
        player is the same reference in every game."""
        fid = int(hex_id, 16)
        if not self.tes4_slots or fid == PLAYER:
            return fid if fid == PLAYER else 0
        return (self.tes4_slots[min(fid >> 24, len(self.tes4_slots) - 1)] << 24) | (fid & 0xFFFFFF)

    def runtime(self, name: str) -> int:
        """The runtime FormID `name` (any case, as authored or renamed) names, or 0."""
        return self.ids.get(name.lower()) or self.ids.get(RENAMED + name.lower(), 0)

    def quest(self, name: str) -> str:
        """The converted EditorID of TES4 quest `name`, or ''."""
        return self.quests.get(name.lower()) or self.quests.get(RENAMED + name.lower(), '')

    def name_of(self, hex_id: str) -> str:
        """The EditorID behind runtime FormID `hex_id`, else the hex itself."""
        if self.by_id is None:
            self.by_id = {fid: name for name, fid in self.ids.items()}
        return self.by_id.get(int(hex_id, 16), hex_id)

    def actors(self) -> set:
        """The runtime FormID of every placed actor."""
        if self.actor_refs is None:
            self.actor_refs = {ref for refs in self.placed.values() for ref in refs}
        return self.actor_refs

    def target(self, name: str) -> str:
        """The hex runtime FormID of the reference a step acts on: a placed
        reference's EditorID or TES4 FormID, or a base whose single placement it is;
        `Skyrim:<hex>`, as an export writes one, is a Skyrim.esm form.

        Raises SystemExit naming the problem, before the game is launched.
        """
        if name.startswith(SKYRIM_FORM):
            return '%08X' % int(name[len(SKYRIM_FORM):], 16)
        fid = self.from_tes4(name) if HEX_ID.match(name) else self.runtime(name)
        refs = self.placed.get(fid)
        if refs is not None:
            if len(refs) != 1:
                raise SystemExit('%r is placed %d times; name the reference' % (name, len(refs)))
            fid = refs[0]
        if not fid:
            raise SystemExit('no converted record is named %r' % name)
        return '%08X' % fid


def load_order(plugins_txt: str) -> list:
    """The lowercased plugins holding a full load index, in index order: masters first, as the engine sorts them."""
    with open(plugins_txt, encoding='utf-8') as f:
        enabled = [line.strip().lstrip('*').lower() for line in f if line.strip().startswith('*')]
    full = [name for name in enabled if not header_flags(name) & LIGHT_FLAG and not name.endswith('.esl')]
    return list(VANILLA_MASTERS) + sorted(full, key=lambda n: not (n.endswith('.esm') or header_flags(n) & MASTER_FLAG))


def converted_esm(name: str) -> str:
    """The converted plugin `name` in output/, or '' when it was not converted here."""
    folder = os.path.join(REPO, 'output')
    for entry in os.listdir(folder):
        path = os.path.join(folder, entry, entry)
        if entry.lower() == name and os.path.isfile(path):
            return path
    return ''


def header_flags(name: str) -> int:
    """The TES4 header flags of plugin `name`, from whichever output folder ships it (0 when none does)."""
    paths = glob.glob(os.path.join(REPO, 'output', '*', glob.escape(name)))
    if not paths:
        return 0
    with open(paths[0], 'rb') as f:
        return struct.unpack('<I', f.read(12)[8:12])[0]


def index_plugin(names: Names, path: str, order: list) -> None:
    """Adds one converted plugin's EditorIDs, quests and actor placements. Redguard's cases number its records from 00,
    masters or not."""
    with open(path, 'rb') as f:
        raw = f.read()
    owners = masters(raw) + [os.path.basename(path).lower()]
    slots = {i: order.index(owner) for i, owner in enumerate(owners) if owner in order}
    numbered = owners[-1:] if owners[-1] == f'{REDGUARD_SOURCE}.esm'.lower() else owners
    names.tes4_slots = [order.index(o) for o in numbered if o not in VANILLA_MASTERS and o in order]

    def runtime(fid: int) -> int:
        """`fid` from this file, as the running load order numbers it."""
        slot = slots.get(min(fid >> 24, len(owners) - 1))
        return 0 if slot is None else (slot << 24) | (fid & 0xFFFFFF)

    for rec, _stack in walk(raw):
        subs = subrecords(rec.body)
        if subs and subs[0][0] == b'EDID':
            name = zstr(subs[0][1])
            if rec.sig == b'QUST':
                names.quests[name.lower()] = name
            elif rec.sig not in KEPT_NAMES:
                names.ids[name.lower()] = runtime(rec.form_id)
        if rec.sig == b'ACHR':
            base = next((data for tag, data in subs if tag == b'NAME'), None)
            if base:
                names.placed.setdefault(runtime(struct.unpack('<I', base)[0]), []).append(
                    runtime(rec.form_id))


def build_names(plugins_txt: str) -> Names:
    """The name index for the runtime's plugin and every converted one the instance loads."""
    names = Names()
    order = load_order(plugins_txt)
    if os.path.basename(RUNTIME_PLUGIN).lower() in order:
        index_plugin(names, os.path.join(REPO, 'output', RUNTIME_PLUGIN), order)
    for name in order:
        path = converted_esm(name)
        if path:
            index_plugin(names, path, order)
    return names


def prepare(cases: str, names: Names, out: str) -> str:
    """Writes `cases` to `out` with each `talk`/`activate`/`take` target turned
    into its runtime FormID; `out`. Fails before launch on a name no plugin has."""
    with open(cases, encoding='utf-8') as f:
        lines = [prepared_line(line, names) for line in f]
    check_inside_cases(lines, cases)
    with open(out, 'w', encoding=GAME_ENCODING) as f:
        f.writelines(lines)
    return out


def check_inside_cases(lines: list, path: str) -> None:
    """Raises ValueError on a step outside `case` ... `end`: the runner adds it to the case before."""
    inside = False
    for number, line in enumerate(lines, 1):
        word = line.strip().split(' ', 1)[0].lower()
        if not word or word.startswith('#'):
            continue
        if not inside and word != 'case':
            raise ValueError('%s:%d: a step outside any case: %s' % (path, number, line.strip()))
        inside = word != 'end'


def look_line(word: str, rest: str, names: Names) -> str:
    """A `shot`/`clip` step with the reference after `look` as a runtime FormID (its `-- shows` text kept)."""
    head, sep, shows = rest.partition(' -- ')
    words = head.split()
    at = words.index('look') + 1
    words[at] = names.target(words[at].strip('"'))
    return '%s %s%s%s\n' % (word, ' '.join(words), sep, shows)


def until_line(rest: str, names: Names) -> str:
    """An `until` step with the placed actor its condition begins with put before it as `@<runtime FormID>`.

    See: docs/commentary/headless_testing.md#an-npc-under-the-terrain
    """
    ticks, _, condition = rest.partition(' ')
    waited = TARGETED.match(condition.strip())
    fid = names.runtime(waited.group(1)) if waited and not HEX_ID.match(waited.group(1)) else 0
    at = '@%08X ' % fid if fid in names.actors() else ''
    return 'until %s %s%s\n' % (ticks, at, condition.strip())


def prepared_line(line: str, names: Names) -> str:
    """One case-file line with the reference it names as a runtime FormID: a
    `talk`/`activate`/`take` target, a `walk` target that is not `x y z`, a
    `punch`/`strike` target, `cover`'s pillar and foe, a `board` or `ride` object, a `rest` bed, and a `hear` speaker that is not `any`."""
    word, _, rest = line.strip().partition(' ')
    word, rest = word.lower(), rest.strip()
    if word == 'follow' and len(rest.split()) > 1:
        target, gap = rest.split(None, 1)
        return 'follow %s %s\n' % (names.target(target.strip('"')), gap)
    if word in ('shot', 'clip') and 'look' in rest.partition(' -- ')[0].split()[:-1]:
        return look_line(word, rest, names)
    if rest and (word in TARGET_STEPS or word == 'walk' and not POINT.match(rest)):
        return '%s %s\n' % (word, names.target(rest.strip('"')))
    if word == 'bye' and rest.lower().startswith('if not '):
        return 'bye if not %s\n' % names.target(rest[7:].strip().strip('"'))
    if word == 'until':
        return until_line(rest, names)
    if word == 'press':
        return 'press %s\n' % PRESS_REF.sub(lambda ref: names.target(ref.group(1)), rest)
    parts = rest.split(None, 2)
    if word in REF_ARGUMENTS and len(parts) > 1:
        return '%s %s\n' % (word, ' '.join(names.target(part.strip('"')) if at in REF_ARGUMENTS[word] else part
                                           for at, part in enumerate(parts)))
    if word == 'rest' and len(parts) == 3 and parts[1] != '-':
        return 'rest %s\n' % ' '.join([parts[0], names.target(parts[1]), parts[2]])
    if word == 'hear' and len(parts) >= 2 and parts[1].lower() != 'any':
        return 'hear %s\n' % ' '.join([parts[0], names.target(parts[1])] + parts[2:])
    return line


def resolved(text: str, names: Names) -> tuple:
    """(`ref` hex or None, command) for one console line: a leading `<name>.`
    becomes the target, and every argument that is a known name its hex FormID."""
    ref, command = None, text.strip()
    targeted = TARGETED.match(command)
    if targeted and targeted.group(1).lower() != 'player':
        ref, command = names.target(targeted.group(1)), targeted.group(2)
    function, _, args = command.partition(' ')
    if function.lower() in BY_NAME_COMMANDS:
        return ref, command

    def swap(match) -> str:
        """A name's or TES4 FormID's runtime id, a quest's EditorID, else the token; a short number stays one."""
        token = match.group(0)
        if token.startswith('#'):
            return token[1:]
        if token.lower() in CONSOLE_WORDS or (token.isdigit() and not HEX_ID.match(token)):
            return token
        fid = names.runtime(token) or (names.from_tes4(token) if HEX_ID.match(token) else 0)
        return '%08X' % fid if fid else names.quest(token) or token

    return ref, (function + ' ' + TOKEN.sub(swap, args)).strip()


def resolved_line(text: str, names: Names) -> str:
    """One console line with its names resolved, as `<FormID>.<command>` when it acts on a reference."""
    try:
        ref, command = resolved(text, names)
    except SystemExit:
        return text
    return command if ref is None else '%s.%s' % (ref, command)


def ground_spot(bridge: Bridge, ref: int, axes: str = 'xy') -> tuple:
    """The position of a reference in the running game, on `axes`."""
    return tuple(float(NUMBER.search(bridge.console('GetPos %s' % axis, ref=ref)).group(1)) for axis in axes)


def aim_cast(bridge: Bridge, command: str, names: Names) -> None:
    """Turns the player to the actor a `player.cast <spell> <actor>` goes at, up or down as well.

    See: docs/commentary/headless_testing.md#a-cast-is-aimed
    """
    cast = CAST_AT.match(command)
    target = int(cast.group(1), 16) if cast else PLAYER
    if target == PLAYER or target not in names.actors():
        return
    (tx, ty, tz), (px, py, pz) = (ground_spot(bridge, ref, 'xyz') for ref in (target, PLAYER))
    away = math.hypot(tx - px, ty - py)
    bridge.console('player.setangle z %.1f' % (math.degrees(math.atan2(tx - px, ty - py)) % 360))
    bridge.console('player.setangle x %.1f' % math.degrees(math.atan2(pz - tz, away)))


def step_aside(bridge: Bridge, target: int, caster: int) -> str:
    """The `moveto` that puts the player beside `target`, off the line `caster` fires along, on the player's own side.

    See: docs/commentary/headless_testing.md#stepping-out-of-the-line-of-fire
    """
    (tx, ty), (cx, cy), (px, py) = (ground_spot(bridge, ref) for ref in (target, caster, PLAYER))
    reach = math.hypot(tx - cx, ty - cy) or 1.0
    across = ((cy - ty) / reach, (tx - cx) / reach)
    side = ASIDE if (px - tx) * across[0] + (py - ty) * across[1] >= 0 else -ASIDE
    return 'player.moveto %08X %.0f %.0f 0' % (target, across[0] * side, across[1] * side)


def clear_landing(bridge: Bridge, command: str, names: Names) -> str:
    """`command`, a `player.moveto` onto an actor made to land in front of it, never inside it (`aside`: beside it).

    See: docs/commentary/headless_testing.md#never-land-inside-an-actor
    """
    aside = MOVE_ASIDE.match(command)
    if aside:
        return step_aside(bridge, *(int(ref, 16) for ref in aside.groups()))
    onto = MOVE_ONTO.match(command)
    if not onto or int(onto.group(1), 16) not in names.actors():
        return command
    heading = NUMBER.search(bridge.console('GetAngle z', ref=int(onto.group(1), 16)))
    angle = math.radians(float(heading.group(1))) if heading else 0.0
    return '%s %.0f %.0f 0' % (command, math.sin(angle) * STAND_OFF, math.cos(angle) * STAND_OFF)


def past_loading(ask):
    """`ask()`'s answer, asked again each second while the game refuses it as E_LOADING (a load or a movie).

    See: docs/commentary/headless_testing.md#a-movie-is-not-a-hang
    """
    give_up = time.time() + LOADING_RETRY_SECONDS
    while True:
        try:
            return ask()
        except BridgeError as error:
            if error.code != 'E_LOADING' or time.time() > give_up:
                raise
            time.sleep(1.0)


def held_target(bridge: Bridge, text: str, names: Names) -> tuple:
    """(ref hex, command) of a `<ref>.<variable>.<command>` line, a script variable naming the target; else None.

    See: docs/commentary/headless_testing.md#a-target-a-script-holds
    """
    held = HELD.match(text.strip())
    if not held or held.group(1).lower() == 'player':
        return None
    listing = bridge.console('sv', ref=int(names.target(held.group(1)), 16))
    found = re.search(r'::%s_var = .*\(([0-9A-F]{8})\)' % re.escape(held.group(2)), listing, re.I)
    if not found:
        raise SystemExit('%s.%s holds no reference' % held.group(1, 2))
    return found.group(1), resolved(held.group(3), names)[1]


def console(bridge: Bridge, text: str, names: Names) -> tuple:
    """(ok, output) of one console line, names resolved; not ok when the
    engine rejected the command or the bridge failed. A line the game could not
    take yet (E_LOADING: loading screen, outro movie) is offered again for up to
    LOADING_RETRY_SECONDS.
    See: docs/commentary/headless_testing.md#a-movie-is-not-a-hang
    """
    def send():
        """The engine's output for the resolved line."""
        ref, command = held_target(bridge, text, names) or resolved(text, names)
        sighted = SIGHT_AT.match(command)
        if sighted:
            return sight(bridge, int(sighted.group(1), 16), float(sighted.group(2) or 0))
        command = clear_landing(bridge, command, names)
        aim_cast(bridge, command, names)
        return bridge.console(command, ref=None if ref is None else int(ref, 16))

    try:
        output = past_loading(send)
    except (BridgeError, SystemExit) as error:
        return False, 'ERROR %s' % error
    return not Bridge.is_unknown_command(output.splitlines()), output.strip()


def run_line(bridge: Bridge, line: str, names: Names) -> tuple:
    """(ok, output) of one `run` line; `when <condition>: <line>` runs its line only while the condition holds.

    See: docs/commentary/headless_testing.md#guarded-run-lines
    """
    guarded = GUARDED.match(line.strip())
    if guarded and not judge(bridge, guarded.group(1), names).startswith('1 '):
        return True, 'skipped: %s is not true' % guarded.group(1)
    return console(bridge, guarded.group(2) if guarded else line, names)


def run_body(bridge: Bridge, body: str, names: Names) -> str:
    """The runner's answer to a `run`: `1`, or `0 "<the failing line and output>"`."""
    for line in body.splitlines():
        if line.strip():
            ok, output = run_line(bridge, line, names)
            print('run %s -> %s' % (line.strip(), output))
            if not ok:
                return '0 "%s: %s"' % (line.strip().replace('"', "'"), output.replace('"', "'")[:200])
    return '1'


def left_value(bridge: Bridge, left: str, names: Names):
    """The value a condition's left side reads, or None when it does not evaluate."""
    quest_var = QUEST_VAR.match(left.strip())
    if quest_var and names.quest(quest_var.group(1)):
        _ok, output = console(bridge, 'sqv %s' % quest_var.group(1), names)
        found = {k.lower(): v.strip().lower() for k, v in parse_sqv(output)['vars'].items()}
        value = found.get(quest_var.group(2).lower(), '')
        number = re.search(r'-?\d+(?:\.\d+)?', value)
        return BOOLS.get(value, float(number.group(0)) if number else None)
    ok, output = console(bridge, left, names)
    numbers = NUMBER.findall(output) if ok else []
    if numbers or not quest_var:
        return float(numbers[-1]) if numbers else None
    return script_variable(bridge, quest_var.group(1), quest_var.group(2), names)


def script_variable(bridge: Bridge, ref: str, name: str, names: Names):
    """A reference's script variable `name` as a number (its `sv` listing), or None."""
    ok, output = console(bridge, '%s.sv' % ref, names)
    found = re.search(r'::%s_var = (-?\d+(?:\.\d+)?)' % re.escape(name), output, re.I) if ok else None
    return float(found.group(1)) if found else None


def judge(bridge: Bridge, condition: str, names: Names) -> str:
    """The runner's answer to a `judge`: the first ` || ` alternative that holds, else the last one's. An
    alternative of ` && ` parts holds when every part does, and answers with its first part that does not."""
    verdict = '-1 null'
    for choice in condition.split(' || '):
        for part in choice.split(' && '):
            verdict = judge_one(bridge, part, names)
            if not verdict.startswith('1 '):
                break
        if verdict.startswith('1 '):
            break
    return verdict


def judge_one(bridge: Bridge, condition: str, names: Names) -> str:
    """One comparison's verdict: `<1|0|-1> <left value or null>`."""
    compared = COMPARE.match(condition.strip())
    left, op, right = compared.groups() if compared else (condition, '!=', '0')
    value = left_value(bridge, left, names)
    if value is None:
        return '-1 null'
    holds = {'==': value == float(right), '!=': value != float(right), '>=': value >= float(right),
             '<=': value <= float(right), '>': value > float(right), '<': value < float(right)}[op]
    return '%d %g' % (holds, value)


def print_spoken(line: dict, names: Names) -> None:
    """Prints a line an actor began to speak, its speaker by EditorID."""
    print('  [%s tick %s] %s: %s' % (line['during'], line['tick'], names.name_of(line['speaker']), line['text']))


def answer(bridge: Bridge, request: dict, names: Names) -> str:
    """The answer-file text for one runner request line."""
    if 'run' in request:
        return run_body(bridge, request['run'], names)
    verdict = judge(bridge, request['judge'], names)
    print('judge %s -> %s' % (request['judge'], verdict))
    return verdict


#: What Papyrus says when a script kills the player under god mode.
PLAYER_KILLED = '(00000014): is invulnerable and cannot be killed'
#: The condition that counts those kills in the running case.
GAME_OVER = re.compile(r'^GameOver\s*==\s*0$', re.I)


class PapyrusLog:
    """The Papyrus log's error lines, read as they arrive."""

    def __init__(self, path: str):
        """Starts at the log's current end."""
        self.path = path
        self.offset = os.path.getsize(path) if os.path.exists(path) else 0

    def game_overs(self) -> int:
        """How often a script has killed the player, whom god mode keeps alive, since the last case's errors were read.

        See: docs/commentary/headless_testing.md#a-scripted-game-over
        """
        seen = self.offset
        kills = sum(PLAYER_KILLED in line for line in self.new_errors())
        self.offset = seen
        return kills

    def new_errors(self) -> list:
        """The error lines written since the last call."""
        if not os.path.exists(self.path):
            return []
        if os.path.getsize(self.path) < self.offset:
            self.offset = 0
        with open(self.path, encoding='utf-8', errors='replace') as f:
            f.seek(self.offset)
            text = f.read()
            self.offset = f.tell()
        return [line for line in text.splitlines() if 'error' in line.lower()]
