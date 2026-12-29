"""The seats Redguard's people sit in: each has a package that takes them to one, as Oblivion's packages name a chair.

Redguard draws a seated person seated, in front of a chair of the scene. redguard_seats.json gives each: the `chair` (the
nearest reference of that model, moved `back` from its table), or one of Skyrim's own (`form`) put `behind` them, to their `right` and
`up`, over the chest (`on`, a model) that goes to the right with them.
See: docs/commentary/tes4_export_redguard.md#seated
"""

import json
import math
import struct
from pathlib import Path

from .redguard_additions import line_value
from .redguard_furniture import TABLE
from .redguard_world import PERSISTENT, make_persistent

#: Who sits where.
SEATS = json.loads(Path(__file__).with_name('redguard_seats.json').read_text(encoding='utf-8'))
#: The (person, scene) of each.
SEATED = {(seat['person'], seat['cell'].removeprefix('RG').partition('X')[0]) for seat in SEATS}
#: TES4 PACK: the Travel type, and a location that is a reference.
TRAVEL, AT_REFERENCE = 6, 0
#: TES4's GetIsReference, and a condition's bytes: equal to a number, the function, its reference.
GET_IS_REFERENCE, CONDITION = 136, struct.Struct('<IfIIII')
#: A chair farther than this from the person is somebody else's.
REACH = 60.0


def export_seats(run, people) -> None:
    """Give every person of the table the package that seats them, and place the seats that are Skyrim's.

    The person is made persistent: a condition that names a temporary reference never holds.
    """
    cells = {line_value(lines, 'EditorID'): fid for fid, lines in run.out['CELL']}
    actors = dict(run.out['NPC_'])
    for seat in SEATS:
        base = people.made[seat['person']]
        person, lines = next((fid, lines) for fid, lines in run.out['ACHR']
                             if f'NAME={base}' in lines and f'ParentCELL={cells[seat["cell"]]}' in lines)
        make_persistent(lines)
        chair = _chair(run, seat, lines) if 'chair' in seat else _placed(run, seat, lines)
        package = run.form_id(f'pack:seat:{seat["person"]}')
        run.out['PACK'].append((package, _package(seat['person'], person, chair)))
        actors[base] += ['AIPackageCount=1', f'AIPackage[0]={package}']
    print(f'[Redguard.esm] Seated people: {len(SEATS)}')


def _spot(lines: list) -> tuple:
    """A reference's position."""
    return tuple(float(line_value(lines, f'Pos{axis}')) for axis in 'XYZ')


def _chair(run, seat: dict, person: list) -> str:
    """The FormID of the nearest chair of the seat's model, made persistent."""
    kinds = {fid for fid, lines in run.out['FURN'] if line_value(lines, 'EditorID').endswith(f'_{seat["chair"]}')}
    chair, found = _nearest(run, seat['chair'], kinds, person)
    make_persistent(found)
    facing = float(line_value(found, 'RotZ')) + math.radians(TABLE['models'][seat['chair']]['facing'])
    _move(found, facing, -seat.get('back', 0), 0)
    return chair


def _nearest(run, model: str, kinds: set, person: list) -> tuple:
    """The FormID and lines of the reference of one of `kinds` (all of the model) the person sits at."""
    home = line_value(person, 'ParentCELL')
    away, fid, lines = min((math.dist(_spot(lines), _spot(person)), fid, lines) for fid, lines in run.out['REFR']
                           if line_value(lines, 'NAME') in kinds and line_value(lines, 'ParentCELL') in (home, ''))
    if away > REACH:
        raise ValueError(f'the nearest {model} is {away:.0f} units away')
    return fid, lines


def _move(lines: list, turn: float, ahead: float, right: float) -> None:
    """Move a reference as its sitter faces (`turn`): Skyrim's body is larger than Redguard's, and reached into the table."""
    x, y, z = _spot(lines)
    at = (x + ahead * math.sin(turn) + right * math.cos(turn), y + ahead * math.cos(turn) - right * math.sin(turn), z)
    where = {f'Pos{axis}': value for axis, value in zip('XYZ', at)}
    lines[:] = [f'{key}={where[key]}' if (key := line.partition('=')[0]) in where else line for line in lines]


def _placed(run, seat: dict, person: list) -> str:
    """Place Skyrim's seat behind the person, turned as they are; its reference's FormID."""
    (x, y, z), turn = _spot(person), float(line_value(person, 'RotZ'))
    if 'on' in seat:
        kinds = {fid for fid, lines in run.out['CONT'] if line_value(lines, 'Model.MODL').endswith(seat['on'])}
        _move(_nearest(run, seat['on'], kinds, person)[1], turn, 0, seat['right'])
    fid = run.form_id(f'refr:seat:{seat["person"]}')
    lines = [
        f'RecordFlags={PERSISTENT}', f'NAME=Skyrim:{seat["form"]}', f'ParentCELL={line_value(person, "ParentCELL")}',
        f'PosX={x}', f'PosY={y}', f'PosZ={z + seat.get("up", 0)}', 'RotX=0.0', 'RotY=0.0', f'RotZ={(turn + math.radians(seat.get("turn", 0))) % math.tau}']
    _move(lines, turn, -seat['behind'], seat.get('right', 0))
    run.out['REFR'].append((fid, lines))
    return fid


def _package(name: str, person: str, chair: str) -> list:
    """The keys of the package that seats the placed `person` in `chair` at every hour."""
    only = CONDITION.pack(0, 1.0, GET_IS_REFERENCE, int(person, 16), 0, 0).hex()
    return [f'EditorID=RG{name}Seat', 'PKDT.Format=new', 'PKDT.Flags=0', f'PKDT.Type={TRAVEL}', f'PLDT.Type={AT_REFERENCE}',
            f'PLDT.Location={chair}', 'PLDT.Radius=0', 'Seat=1', 'PSDT.Month=-1', 'PSDT.DayOfWeek=-1', 'PSDT.Date=0',
            'PSDT.Time=-1', 'PSDT.Duration=0', 'ConditionCount=1', f'Condition[0].Raw={only}']
