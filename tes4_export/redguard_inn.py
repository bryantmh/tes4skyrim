"""Two rooms on the Draggin' Tale's empty gallery, one of them Dreekius's to rent out as Skyrim's innkeepers do.

The rooms are references of their own (partitions in the tavern's stone, timber and plaster, hinged doors, Redguard's
bed, table and chair), so the tavern's own mesh is not touched. The bed is Dreekius's until its rent is paid, and
RGRentedBed gives it back to him a day later.
See: docs/commentary/tes4_export_redguard.md#inn
"""

import json
import math
from dataclasses import replace
from pathlib import Path

from .record_types.common import escape_value
from .record_types.morrowind_bark_conditions import RUN_ON_PLAYER, ctda
from .redguard_crime import place
from .redguard_dialogue import (GET_GLOBAL_VALUE, GET_IS_ID, GET_ITEM_COUNT, GOODBYE, RUN_ON_TARGET, TOP_LEVEL,
                                voice_folder)
from .redguard_items import GOLD, GOLD_NAME
from .redguard_lighting import CANDLE, FLAMES, FLICKER, TORCH_RGB
from .redguard_nif import model_shapes, nif_bytes, textured_shape
from .redguard_script import papyrus_lines
from .redguard_talk import Speaker, Talk
from .redguard_world import PERSISTENT

#: The rooms: partitions with their doorways, doors, furniture and candles, in the tavern cell's coordinates.
ROOMS = json.loads(Path(__file__).with_name('redguard_inn.json').read_text(encoding='utf-8'))
#: The tavern's scene, its palette, and the innkeeper's script name.
SCENE, PALETTE, KEEPER = 'TAVERN', 'ISLAND', 'DREEKIUS'
#: The gallery's floor, the tavern's ceiling, and a doorway's height.
FLOOR, CEILING, DOORWAY = 272.0, 640.0, 168.0
#: A partition's bands from the floor up: texture (bank, image), top above the floor, how far it stands out.
BANDS = (((188, 8), 80.0, 0.0), ((188, 3), 112.0, 2.0), ((188, 9), CEILING - FLOOR, 0.0))
#: The timber round a doorway: its texture, width, and how far it stands out.
FRAME, FRAME_WIDTH, FRAME_OUT = (188, 3), 8.0, 3.0
#: The lighthouse's door, hinged at its x = 0, and its width and height.
DOOR_MODEL, DOOR_SIZE = 'LH_DOOR', (126.0, 186.0)
#: What the fitted door's arch leaves open in a doorway's top corner: (distance from its side, height), a fan's order.
ARCH = ((9.7, 140.9), (0.0, 97.5), (0.0, DOORWAY), (27.0, DOORWAY))
#: Heights of a candle's parts and its flame over what it stands on, and its light's radius and brightness.
CANDLE_PARTS, WICK = (('CANDBOT1', 32.0), ('CANDTOP1', 22.0)), 31.0
CANDLE_RADIUS, CANDLE_FADE = 256, 1.3
#: The rent in gold (Skyrim's), and the global holding the day the paid room is over (0: not rented).
RENT, UNTIL = 10, 'RGRoomUntil'
#: The rented bed's EditorID, for the result script.
BED = 'RGInnBedRef'
INN_QUEST = ('RGInn', "The Draggin' Tale", 60)
#: TES4 CTDA operators.
EQUAL, GREATER, LESS, AT_LEAST = 0x00, 0x40, 0x80, 0x60


# ----------------------------------------------------------------------------
# Placing
# ----------------------------------------------------------------------------

def export_inn(run, people, lines: list, voices: dict) -> None:
    """The rooms, and Dreekius's talk of renting one (`lines`, said by `voices`)."""
    cell, until = run.form_id(f'cell:{SCENE}'), run.form_id(f'glob:{UNTIL}')
    run.out['GLOB'].append((until, [f'EditorID={UNTIL}', 'FNAM.Type=f', 'FLTV.Value=0.0']))
    place(run, 'inn:walls', _walls(run), cell, (0.0, 0.0, 0.0), 0.0)
    door = _door(run)
    for n, at in enumerate(ROOMS['doors']):
        place(run, f'inn:door:{n}', door, cell, (*at['hinge'], FLOOR), math.radians(at['turn']))
    rented = [f'EditorID={BED}', f'RecordFlags={PERSISTENT}', *papyrus_lines('RGRentedBed', [
        ('Until', 'object', until), ('Keeper', 'object', people.made[KEEPER])])]
    for n, item in enumerate(ROOMS['furniture']):
        place(run, f'inn:item:{n}', run.static_for(SCENE, PALETTE, item['model']), cell,
              (*item['at'], FLOOR + item['up']), math.radians(item['turn']), *(rented if 'rented' in item else ()))
    for n, at in enumerate(ROOMS['candles']):
        _candle(run, cell, n, at)
    _rent_talk(run, people, lines, voices)
    print(f"[Redguard.esm] The Draggin' Tale: {len(ROOMS['doors'])} rooms, "
          f"{sum(line['key'] in voices for line in lines)} of {len(lines)} lines of rent voiced")


def _candle(run, cell: str, n: int, at: list) -> None:
    """A lit candle standing at `at`, and its light."""
    x, y, z = at
    for model, up in CANDLE_PARTS:
        place(run, f'inn:candle:{n}:{model}', run.static_for(SCENE, PALETTE, model), cell, (x, y, z + up), 0.0)
    effect, scale, _ = dict(FLAMES)[CANDLE]
    place(run, f'inn:candle:{n}:flame', f'Skyrim:{effect}', cell, (x, y, z + WICK), 0.0, f'XSCL.Scale={scale}')
    light = run.light_for(TORCH_RGB, CANDLE_RADIUS, CANDLE_FADE, FLICKER)
    place(run, f'inn:candle:{n}:light', light, cell, (x, y, z + WICK + 16), 0.0)


# ----------------------------------------------------------------------------
# Meshes
# ----------------------------------------------------------------------------

def _walls(run) -> str:
    """The STAT of every partition, in the cell's own coordinates."""
    boxes = [box for wall in ROOMS['walls'] for box in wall_boxes(wall)]
    shapes = []
    for bank, image in sorted({box[0] for box in boxes}):
        rel, width, height, _ = run.textures.image(PALETTE, bank, image)
        corners = [c for texture, low, high in boxes if texture == (bank, image)
                   for c in box_corners(low, high, (width, height))]
        if (bank, image) == FRAME:
            corners += [c for wall in ROOMS['walls'] if 'doorway' in wall for c in arch_corners(wall, (width, height))]
        points, normals, uvs = zip(*corners)
        triangles = [(k, k + a, k + a + 1) for k in range(0, len(corners), 4) for a in (1, 2)]
        shapes.append(textured_shape(f'RGInn{bank}_{image}', rel, False, points, normals, uvs, triangles))
    rel = run.write_mesh('redguard\\innwalls.nif', nif_bytes(shapes))
    return _base(run, 'STAT', 'RGInnWalls', rel)


def wall_boxes(wall: dict) -> list:
    """[(texture, low corner, high corner)] of a partition `from` one corner `to` another, open at its `doorway`."""
    ends = list(zip(wall['from'], wall['to']))
    along = 0 if ends[0][1] - ends[0][0] > ends[1][1] - ends[1][0] else 1
    (start, stop), across, door = ends[along], ends[1 - along], wall.get('doorway')

    def box(texture: tuple, span: tuple, low: float, high: float, out: float) -> tuple:
        """One box of the partition over `span` of its length, standing `out` from its faces."""
        sides = (across[0] - out, across[1] + out)
        (xa, xb), (ya, yb) = (span, sides) if along == 0 else (sides, span)
        return texture, (xa, ya, FLOOR + low), (xb, yb, FLOOR + high)

    boxes, low = [], 0.0
    for texture, high, out in BANDS:
        boxes += [box(texture, span, low, high, out) for span in ([(start, door[0]), (door[1], stop)] if door else
                                                                  [(start, stop)])]
        if door and high > DOORWAY:
            boxes.append(box(texture, door, max(low, DOORWAY), high, out))
        low = high
    if door:
        lintel = DOORWAY + FRAME_WIDTH
        boxes += [box(FRAME, (door[0] - FRAME_WIDTH, door[0]), 0.0, lintel, FRAME_OUT),
                  box(FRAME, (door[1], door[1] + FRAME_WIDTH), 0.0, lintel, FRAME_OUT),
                  box(FRAME, door, DOORWAY, lintel, FRAME_OUT)]
    return boxes


def box_corners(low: tuple, high: tuple, size: tuple) -> list:
    """[(point, normal, uv)] of a box's six faces, four corners each, a texel of its texture (`size`) to a unit."""
    out = []
    for axis, (u, v) in enumerate(((1, 2), (0, 2), (0, 1))):
        ring = [(low[u], low[v]), (high[u], low[v]), (high[u], high[v]), (low[u], high[v])]
        for side, end in ((-1.0, low), (1.0, high)):
            normal = tuple(side if k == axis else 0.0 for k in range(3))
            for a, b in ring if (side > 0) != (axis == 1) else ring[::-1]:
                point = [end[axis]] * 3
                point[u], point[v] = a, b
                out.append((tuple(point), normal, (a / size[0], -(b - FLOOR) / size[1])))
    return out


def arch_corners(wall: dict, size: tuple) -> list:
    """[(point, normal, uv)], four a face, of the timber filling a doorway's top corners beside the arched door."""
    out = []
    along = 0 if wall['to'][0] - wall['from'][0] > wall['to'][1] - wall['from'][1] else 1
    faces = wall['from'][1 - along], wall['to'][1 - along]

    def corner(length: float, height: float, face: int, normal: tuple) -> tuple:
        """One corner, `length` along the partition and `height` up, on one of its faces."""
        point = (length, faces[face]) if along == 0 else (faces[face], length)
        return (*point, FLOOR + height), normal, (length / size[0], -height / size[1])

    for edge, inward in zip(wall['doorway'], (1, -1)):
        ring = [(edge + inward * x, z) for x, z in ARCH]
        for face, side in enumerate((-1.0, 1.0)):
            normal = (0.0, side, 0.0) if along == 0 else (side, 0.0, 0.0)
            out += [corner(x, z, face, normal) for x, z in ring]
        for (xa, za), (xb, zb) in ((ring[1], ring[0]), (ring[0], ring[3])):
            out += [corner(x, z, face, (0.0, 0.0, -1.0)) for x, z, face in ((xa, za, 0), (xb, zb, 0), (xb, zb, 1), (xa, za, 1))]
    return out


def _door(run) -> str:
    """The DOOR of the rooms: the lighthouse's door made to fit a doorway, standing on its foot."""
    wide, tall = ROOMS['doorway'] / DOOR_SIZE[0], DOORWAY / DOOR_SIZE[1]
    model = run.library.model('ISLAND', DOOR_MODEL)
    fitted = replace(model, vertices=[(x * wide, y * tall - DOORWAY / 2, z * wide) for x, y, z in model.vertices])
    rel = run.write_mesh('redguard\\inndoor.nif', nif_bytes(model_shapes(fitted, PALETTE, run.textures)))
    return _base(run, 'DOOR', 'RGInnDoor', rel, 'FULL=Door', 'FNAM.Flags=0')


def _base(run, kind: str, edid: str, rel: str, *more) -> str:
    """A base record drawn with the mesh `rel`; its FormID."""
    fid = run.form_id(f'{kind}:{edid}')
    run.out[kind].append((fid, [f'EditorID={edid}', f'Model.MODL={escape_value(rel)}', *more]))
    return fid


# ----------------------------------------------------------------------------
# Renting
# ----------------------------------------------------------------------------

def _rent_talk(run, people, lines: list, voices: dict) -> None:
    """Dreekius's answers to being asked for a room: rented already, too little gold, or yours for a day."""
    speaker = Speaker((ctda(GET_IS_ID, int(people.made[KEEPER], 16)), ''), voice_folder(run, *people.voices[KEEPER]))
    talk = Talk(run, INN_QUEST, speaker, lines, voices)
    topic = ('RGRentRoom', talk.topic('RGRentRoom', f"I'd like to rent a room. ({RENT} gold)", flags=TOP_LEVEL))

    def rented(operator: int) -> tuple:
        """The test of whether the room is paid for."""
        return ctda(GET_GLOBAL_VALUE, int(run.form_id(f'glob:{UNTIL}'), 16), 0.0, operator), ''

    def gold(operator: int) -> tuple:
        """The test of the player's gold against the rent."""
        return ctda(GET_ITEM_COUNT, int(GOLD, 16), float(RENT), operator, 0, RUN_ON_TARGET), RUN_ON_PLAYER

    paid = f'Player.RemoveItem {GOLD_NAME} {RENT}\r\nset {UNTIL} to GameDaysPassed + 1 + GameHour / 24\r\n{BED}.SetOwnership'
    talk.say('rent_already', 'info:rent:already', topic, GOODBYE, [rented(GREATER)])
    talk.say('rent_poor', 'info:rent:poor', topic, 0, [rented(EQUAL), gold(LESS)])
    talk.say('rent_yes', 'info:rent:yes', topic, GOODBYE, [rented(EQUAL), gold(AT_LEAST)],
             ['ChoiceCount=0', f'ResultScript={escape_value(paid)}'])
