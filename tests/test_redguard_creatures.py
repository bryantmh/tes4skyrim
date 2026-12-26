"""What Redguard's creatures add to an actor. See: docs/commentary/tes4_export_redguard.md#dead-creatures"""
import json
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

from tes4_export import redguard_creatures as creatures
from tes4_export import redguard_poses as poses
from tes5_import.actors.corpse_pose import ragdoll_subrecord

TABLE = json.loads((Path(creatures.__file__).parent / 'redguard_actors.json').read_text(encoding='utf-8'))
PLACED = ['NAME=01B9D146', 'PosX=11680.0', 'PosY=6672.0', 'PosZ=-1930.4375']


@dataclass(frozen=True)
class Item:
    """The parts of a scene object the module reads."""
    script: str
    model: str
    position: tuple = (100.0, 50.0, 200.0)
    rotation: tuple = ((1, 0, 0), (0, 1, 0), (0, 0, 1))


def test_the_dragon_keeps_the_place_the_export_gave_him():
    """His script gets his authored place and keeps his own corpse; nobody else is told of a place."""
    assert creatures.manners(TABLE, 'DRAGON', PLACED) == [
        ('Roost', 'floats', '11680.0,6672.0,-1930.4375'), ('Unseen', 'bool', '1')]
    assert creatures.manners(TABLE, 'BULL', PLACED) == [('Answers', 'bool', '1')]
    assert creatures.manners(TABLE, 'NIDAL', PLACED) == []


def test_recorded_creatures_do_not_speak_for_themselves():
    """The dragon's and the bull's lines are played as recordings; a person says theirs."""
    assert [creatures.speaks(TABLE, s) for s in ('DRAGON', 'BULL', 'NIDAL')] == [False, False, True]


def test_own_lines_carry_stance_and_outfit():
    """The dragon stands still in a Skyrim outfit; the bull wears a mesh of ours."""
    kinds = {k['prefix']: creatures.own_lines(k) for k in TABLE['creatures']}
    assert kinds['DRAGON'] == ['StandsStill=1', 'SkyrimOutfit=0EBC0C']
    assert kinds['BULL'][0] == 'StandsStill=1' and any(line.startswith('Wear[0].Model=') for line in kinds['BULL'])


def test_dead_creatures_draw_nothing_themselves():
    """The goblin with the key and what a kill shows lose their model, a living scene object keeps it."""
    shown = {s: creatures.without_bodies(TABLE, Item(s, 'X.3DC')).model for s in ('CV_KEY', 'GOLMDEAD', 'DEADNAFR', 'CHEST')}
    assert shown == {'CV_KEY': '', 'GOLMDEAD': '', 'DEADNAFR': '', 'CHEST': 'X.3DC'}
    assert creatures.without_bodies(TABLE, Item('', 'GARDDED1.3DC')).model == ''


def test_every_corpse_has_its_creature():
    """Each script and model that is a dead body names a creature of the table; a rat is not one."""
    kinds = {k['prefix'] for k in TABLE['creatures']}
    assert set(TABLE['corpses'].values()) | set(TABLE['corpse_models'].values()) <= kinds
    assert creatures.corpse_kind(TABLE, Item('RAT', '')) is None


def test_a_corpse_starts_dead_where_its_model_lay(monkeypatch):
    """CV_KEY becomes one ACHR that starts dead; other objects, and the rat that only marks the telescope's foot, none."""
    monkeypatch.setattr(creatures, 'ref_lines', lambda base, site, at, turn: [f'NAME={base}', f'At={at}', 'RotX=1.0'])
    model = SimpleNamespace(vertices=[(0, 0, 0), (256, 256, 256)])
    scene = SimpleNamespace(objects=[Item('CHEST', 'C.3DC'), Item('CV_KEY', 'DEADGOBL.3DC')], statics=[Item('', 'RAT.3DC')])
    library = SimpleNamespace(scene=lambda _s: scene, model=lambda _s, _m: model)
    run = SimpleNamespace(library=library, table=TABLE, out={'ACHR': []}, form_id=lambda key: key)
    creatures.place_corpses(run, 'CAVERNS', None, lambda kind: kind['prefix'])
    [(fid, lines)] = run.out['ACHR']
    assert fid == 'CAVERNS:mpob-actor:1' and lines[0] == 'NAME=GOBLIN'
    assert f'RecordFlags={creatures.PERSISTENT | creatures.STARTS_DEAD}' in lines and 'RotX=0.0' in lines


def test_a_pinned_body_leaves_its_object_as_the_board(monkeypatch):
    """The object keeps its FormID as an unseen board; a pin lies where the pose has the bone, in the board's own frame."""
    monkeypatch.setattr(creatures, 'ref_lines', lambda base, site, at, turn: [f'NAME={base}'])
    monkeypatch.setattr(creatures, 'corpse_pose', lambda *_: ([], {bone: (1.0, 2.0, 3.0) for bone in creatures.PINS}))
    quarter = ((0, 0, 1), (0, 1, 0), (-1, 0, 0))
    run = SimpleNamespace(out={'REFR': []}, form_id=lambda key: key)
    lines = creatures.pinned_lines(run, 'S:mpob:4', None, SimpleNamespace(position=(0, 0, 0), rotation=quarter), 'X', None)
    assert run.out['REFR'] == [('S:mpob:4', [f'NAME={creatures.PIN_BOARD}', f'RecordFlags={creatures.PERSISTENT}'])]
    pins = [float(v) for v in lines[-1].split('=')[1].split(',')]
    assert len(pins) == 3 * len(creatures.PINS) and pins[:3] in ([2.0, -1.0, 3.0], [-2.0, 1.0, 3.0])


def test_a_body_at_rest_keeps_the_rest_angles():
    """Joints read off the resting skeleton give each trunk and leg bone the rotation it rests in."""
    rest = poses.rest_pose()
    at = {f'{s}{name}': rest[f'{s}{bone}'][4] for s in 'LR' for name, bone in (
        ('Hip', 'Thigh'), ('Knee', 'Calf'), ('Ankle', 'Foot'), ('Toes', 'Toe'), ('Shoulder', 'UpperArm'), ('Elbow', 'Forearm'),
        ('Wrist', 'Hand'), ('Tips', 'Finger'))}
    head = rest['Head'][4]
    at |= {'Neck': rest['Neck'][4], 'Head': head, 'Crown': head + (0, 0, 10), 'Face': head + (0, 8, 0)}
    turns = poses.turned(rest, at)
    assert set(turns) == set(poses.BONES)
    for side in 'LR':
        now = turns[f'{side}Forearm'] @ (rest[f'{side}Hand'][4] - rest[f'{side}Forearm'][4])
        assert abs(now - (rest[f'{side}Hand'][4] - rest[f'{side}Forearm'][4])).max() < .01


def test_every_marked_body_has_all_joints():
    """Each posed body is a corpse model or script's, and marks every joint but the knees a robe hides."""
    needed = {'Crown', 'Head', 'Face', 'Neck'} | {s + j for s in 'LR' for j in ('Shoulder', 'Elbow', 'Wrist', 'Tips', 'Hip', 'Ankle', 'Toes')}
    assert all(needed <= set(marks) <= needed | {'LKnee', 'RKnee'} for marks in poses.TABLE['bodies'].values())


def test_ragdoll_data_is_eighteen_rows():
    """The pose is packed as Skyrim's 504 bytes, the hips first; no pose, no subrecord."""
    packed = ragdoll_subrecord({'Ragdoll': ';'.join(['1,2,3,.1,.2,.3'] * 18)})
    assert len(packed) == 6 + 504 and packed[:4] == b'XRGD' and packed[6] == 2
    assert ragdoll_subrecord({}) == b''
