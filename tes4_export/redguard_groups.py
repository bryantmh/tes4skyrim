"""Redguard's animation groups, for the props whose scripts play them.

An actor's groups (RAGR, found by its RAHD record) are small programs over its model's frames. A script plays one with
`PushAnimation(group, times)`; between them the object plays the group its idle attribute names. `clips` lists what a
script can ask for, by the names the model's sequences and the converted script share.
See: docs/commentary/tes4_export_redguard.md#animation-groups
"""
import struct
from dataclasses import dataclass, fields, is_dataclass

from .redguard_soup import ACTOR_PREFIX, ACTOR_SIZE, CallStmt, Num

#: RAHD: the actor's name and the offset of its groups in RAGR.
NAME_AT, GROUPS_AT = 4, 49
#: A group's head: size, number, two flags, steps; and the bytes of a step.
HEAD, STEP = struct.Struct('<5H'), 3
#: What a step does (its low four bits): shows a frame, ends, goes back to a step, sets how often it goes back.
SHOW, END, BACK, COUNT = 0, 1, 2, 3
#: The attribute naming an object's idle group.
IDLE = 44
#: Redguard's frames a second.
FRAME_RATE = 12.14
#: The props that play their groups: {model: (scene, script)}.
PERFORMERS = {'BMANA001': ('ISLAND', 'BOATMAN'), 'SERPA001': ('ISLAND', 'SERPENT'), 'BEAMA001': ('ISLAND', 'BEAM'),
              'LASRA001': ('DRINT', 'DR_LASER'), 'TS_RP': ('ISLAND', 'TS_RP')}
#: Their scripts.
PERFORMING = frozenset(script for _scene, script in PERFORMERS.values())
#: The values of PushAnimation's second argument that are how it stops, not how often it goes round.
STOP_KINDS = (0, 1, 2)


@dataclass(frozen=True)
class Clip:
    """The model frames a clip shows in turn (1 is the first the model holds after its rest pose), and if it repeats."""
    frames: tuple
    loops: bool

    @property
    def seconds(self) -> float:
        """How long it plays once."""
        return len(self.frames) / FRAME_RATE


def groups(rgm: bytes, sections: dict, script: str) -> dict:
    """{group: [(what, value)]} of the scene's actor `script`."""
    rahd, (base, _) = sections['RAHD'][0], sections['RAGR']
    for i in range(struct.unpack_from('<i', rgm, rahd)[0]):
        record = rahd + ACTOR_PREFIX + i * ACTOR_SIZE
        if rgm[record + NAME_AT:record + NAME_AT + 9].split(b'\0')[0].decode('latin1').strip().upper() == script:
            return dict(_read(rgm, base + struct.unpack_from('<i', rgm, record + GROUPS_AT)[0]))
    return {}


def _read(rgm: bytes, at: int):
    """Each (group, steps) of the list at `at`."""
    while HEAD.unpack_from(rgm, at)[0]:
        size, group, _, _, count = HEAD.unpack_from(rgm, at)
        words = [int.from_bytes(rgm[p:p + STEP], 'little') for p in range(at + HEAD.size, at + HEAD.size + STEP * count, STEP)]
        yield group, [(word & 15, word >> 4) for word in words]
        at += 2 + size


def played(steps: list, times: int = 0) -> tuple:
    """The frames `steps` show from start to end, going back `times` times where that is given."""
    out, at, left = [], 0, None
    while at < len(steps) and steps[at][0] != END:
        what, value = steps[at]
        at += 1
        if what == SHOW:
            out.append(value)
        elif what == COUNT and left is None:
            left = times or value
        elif what == BACK and left:
            left -= 1
            at = value if left else at
    return tuple(out)


def held_by(library, scene: str, script: str) -> dict:
    """`groups` of one of the scene's actors, by its script."""
    return groups(library.files.read(f'maps/{scene}.RGM'), library.scene(scene).sections, script)


def idle_frames(library, scene: str, script: str) -> tuple:
    """The frames of the group one of the scene's actors idles in when the game starts, () if it has none."""
    program = library.scripts(scene)[0].get(script)
    group = program.attributes[IDLE] if program and len(program.attributes) > IDLE else 0
    return played(held_by(library, scene, script).get(group, []))


def pushed(steps: list, times: int) -> Clip:
    """What `PushAnimation(group, times)` plays of the group's `steps`."""
    return Clip(played(steps, 0 if times in STOP_KINDS else times), False)


def push_name(group: int, times: int) -> str:
    """The clip of a pushed group."""
    return f'Push{group}' + (f'x{times}' if times not in STOP_KINDS else '')


def idle_name(group: int) -> str:
    """The clip of an idle group."""
    return f'Idle{group}'


def clips(library, scene: str, script: str) -> dict:
    """{name: Clip} of every group the script of a performer pushes or idles in."""
    program, held = library.scripts(scene)[0][script], held_by(library, scene, script)
    pushes, idles = set(), {program.attributes[IDLE] if len(program.attributes) > IDLE else 0}
    push, setting = library.function_id('PushAnimation'), library.function_id('SetAttribute')
    for call in calls(program.body):
        values = [arg.v if isinstance(arg, Num) else None for arg in call.args]
        if call.function == push and call.target in (None, 'Me'):
            pushes.add(tuple(values))
        elif call.function == setting and values[0] == IDLE:
            idles.add(values[1])
    out = {push_name(*key): pushed(held[key[0]], key[1]) for key in sorted(pushes)}
    return out | {idle_name(group): Clip(played(held[group]), True) for group in sorted(idles) if group in held}


def calls(node):
    """Every call statement below `node`."""
    if isinstance(node, CallStmt):
        yield node
    for part in node if isinstance(node, (list, tuple)) else [getattr(node, f.name) for f in fields(node)] if is_dataclass(node) else ():
        yield from calls(part)
