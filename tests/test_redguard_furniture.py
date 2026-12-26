"""Redguard's chairs and beds made furniture, and the inn's rooms, rent and doorways."""

import json
import math
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

import pytest

from asset_convert.nif import furniture_markers
from tes4_export import redguard_furniture as furniture
from tes4_export import redguard_inn as inn
from tes4_export import redguard_owners as owners
from tes4_export.redguard_additions import line_value


@dataclass(frozen=True)
class _Model:
    """A model as far as its points go."""
    vertices: list


@pytest.mark.parametrize('stem', sorted(furniture.TABLE['models']))
def test_a_users_place_is_where_the_table_puts_it(stem):
    """The converter's own seat finding turns each model's entries back into one seat at `at`, facing `facing`."""
    how = furniture.TABLE['models'][stem]
    spots = furniture.entry_markers(how).positions
    kind = 'sleep' if 'sleep' in how else 'sit'
    for spot in spots:
        reach = 80.0 if kind == 'sleep' else furniture_markers.SIT_FRONT_DIST if spot.position_ref_1 == 14 else \
            furniture_markers.SIT_SIDE_DIST
        way = spot.orientation / 1000
        seat = spot.offset.x + reach * math.sin(way), spot.offset.y + reach * math.cos(way)
        assert seat == pytest.approx(how['at'], abs=0.1)
        facing = math.degrees(way + furniture_markers.REF_HEADING[spot.position_ref_1])
        assert math.cos(math.radians(facing - how['facing'])) == pytest.approx(1, abs=1e-4)


def test_the_floor_is_zero_and_only_the_seat_comes_down():
    """A chair's feet land on zero; points between the two heights drop, the back above them does not."""
    how = {'floor': -36, 'lowered': [-3.5, 1.5, 7]}
    made = furniture.grounded(_Model([(0, 36, 0), (0, 0, 0), (0, -30, 0)]), how)
    assert [-y for _, y, _ in made.vertices] == [0, 29, 66]


def _bed(x: float, y: float) -> list:
    """A reference standing at a spot."""
    return [f'PosX={x}', f'PosY={y}', 'PosZ=0']


def test_a_bed_belongs_to_who_lives_there():
    """Brennan owns the bed beside the table's spot, not the other; a cell the table leaves out has no owner."""
    run = SimpleNamespace(out={'NPC_': [('01', ['EditorID=RGBRENNAN']), ('02', ['EditorID=RGROLLO'])], 'FACT': []})
    assert owners.owner_lines(run, 'beds', 'RGBRENNANS', _bed(-192, 506)) == ['XOWN.Owner=01']
    assert owners.owner_lines(run, 'beds', 'RGBRENNANS', _bed(-192, 765)) == []
    assert owners.owner_lines(run, 'beds', 'RGROLLOS', _bed(5, 5)) == ['XOWN.Owner=02']
    assert owners.owner_lines(run, 'beds', 'RGJAILINT', _bed(0, 0)) == []


def test_a_toppled_chair_stays_scenery():
    """A whole turn is upright; a chair on its side is not."""
    assert furniture._is_upright([f'RotX={math.tau}', 'RotY=0'])
    assert not furniture._is_upright(['RotX=1.57', 'RotY=0'])


def test_a_doorway_is_open_from_floor_to_lintel():
    """No box of a partition stands in its doorway below the lintel, and the arch keeps to its corners."""
    for wall in (w for w in inn.ROOMS['walls'] if 'doorway' in w):
        along = 0 if wall['to'][0] - wall['from'][0] > wall['to'][1] - wall['from'][1] else 1
        first, last = wall['doorway']
        for _, low, high in inn.wall_boxes(wall):
            assert high[along] <= first or low[along] >= last or low[2] >= inn.FLOOR + inn.DOORWAY
        for point, _, _ in inn.arch_corners(wall, (64, 64)):
            assert min(point[along] - first, last - point[along]) <= 27 and point[2] >= inn.FLOOR + 97


def test_rent_is_asked_paid_and_answered(tmp_path):
    """One answer fits each case: rented already, too poor, paid; only the paid one takes gold and gives the bed."""
    run = SimpleNamespace(out=defaultdict(list), root=tmp_path, meshes=tmp_path,
                          form_id=lambda key: f'01{sum(key.encode()):06X}')
    people = SimpleNamespace(made={inn.KEEPER: '01000AAA'}, voices={inn.KEEPER: ('argonian', False)})
    lines = json.loads(Path(inn.__file__).with_name('redguard_inn_lines.json').read_text(encoding='utf-8'))
    inn._rent_talk(run, people, lines, {})
    said = {line_value(i, 'Response[0].ResponseText'): i for _, i in run.out['INFO']}
    assert set(said) == {line['text'] for line in lines}
    scripts = [line_value(i, 'ResultScript') for i in said.values() if line_value(i, 'ResultScript')]
    assert 'to GameDaysPassed + 1 + GameHour / 24' in scripts[0]
    assert len(scripts) == 1 and 'RemoveItem Gold001 10' in scripts[0] and 'RGInnBedRef.SetOwnership' in scripts[0]
    assert all(line_value(i, 'Response[0].Silent') == '1' for i in said.values())


def test_a_candle_stands_clear_of_the_ledge():
    """The tavern's upper walls stand in from x 575 and y 272 (measured): a candle there is buried, its flame unseen."""
    assert all(x < 570 and y < 267 for x, y, _ in inn.ROOMS['candles'])
