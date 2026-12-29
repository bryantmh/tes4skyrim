"""Redguard's people in their seats and at what they do: the seat packages, the events, and the clips made of its frames."""

import json
from collections import defaultdict
from types import SimpleNamespace

import numpy as np
import pytest

from asset_convert.havok import act_clips_redguard as clips
from asset_convert.havok.act_skin_redguard import CLOTH, EASE, FOLDED, Around, Skin, eased
from asset_convert.havok.gun_graph_falloutnv import GunGraphBuilder
from asset_convert.havok.npc_anim_morrowind import SKYRIM_RIGS
from asset_convert.havok.person_graph_redguard import SHOW_PROP, act_event
from asset_convert.havok.rope_graph_redguard import rig_skeleton
from tes4_export import redguard_act_clips as frames
from tes4_export import redguard_seats as seats
from tes4_export.redguard_acts import ACTS, held, met, shown
from tes4_export.redguard_additions import line_value
from tes4_export.redguard_world import PERSISTENT


def _run():
    """A run with every seated person before a chair of the table's model, and a farther one, none of it persistent."""
    run = SimpleNamespace(out=defaultdict(list), form_id=lambda key: f'{abs(hash(key)) % 0xFFFFFF:08X}')
    run.out['FURN'] = [('01000001', ['EditorID=RGFurn_island_tv_seat'])]
    run.out['CONT'] = [('01000002', ['Model.MODL=island\\rr_lidded.nif'])]
    for i, seat in enumerate(seats.SEATS):
        at = [f'PosX={i * 1000}', 'PosY=0', 'PosZ=0', 'RotX=0', 'RotY=0', 'RotZ=0']
        cell = f'{abs(hash(seat["cell"])) % 0xFFFFFF:08X}'
        run.out['CELL'].append((cell, [f'EditorID={seat["cell"]}']))
        run.out['NPC_'].append((f'02{i:06X}', []))
        run.out['ACHR'].append((f'03{i:06X}', [f'NAME=02{i:06X}', f'ParentCELL={cell}', *at]))
        for far, name in ((30, 'near'), (50, 'far')):
            run.out['REFR'].append((f'{name}{i}', ['RecordFlags=0', 'NAME=01000001', *at[:1], f'PosY={far}', 'PosZ=0', 'RotZ=0']))
        if 'on' in seat:
            run.out['REFR'].append(('trunk', ['RecordFlags=0', 'NAME=01000002', *at]))
    return run, SimpleNamespace(made={seat['person']: f'02{i:06X}' for i, seat in enumerate(seats.SEATS)})


def test_everyone_seated_and_their_seat_is_persistent():
    """A condition or a package that names a temporary reference never holds, so person and seat are both persistent."""
    run, people = _run()
    seats.export_seats(run, people)
    refs = dict(run.out['REFR'])
    assert len(run.out['PACK']) == len(seats.SEATS)
    for (_, package), (_, person), (_, base) in zip(run.out['PACK'], run.out['ACHR'], run.out['NPC_']):
        assert line_value(person, 'RecordFlags') == str(PERSISTENT)
        assert line_value(refs[line_value(package, 'PLDT.Location')], 'RecordFlags') == str(PERSISTENT)
        assert line_value(base, 'AIPackageCount') == '1'
    assert line_value(run.out['PACK'][0][1], 'PLDT.Location') == 'near0'
    chairs = [i for i, seat in enumerate(seats.SEATS) if 'chair' in seat]
    backs = [i * 1000 - float(line_value(refs[f'near{i}'], 'PosX')) for i in chairs]
    assert backs == pytest.approx([seats.SEATS[i].get('back', 0) for i in chairs]), 'back from the table: a tavern chair faces 90 degrees off its turn'


def test_a_trunk_goes_along_with_who_sits_on_it():
    """Moved off the table alone, Rollo sat with his sword in the trunk; and each sits on the top, not in it."""
    run, people = _run()
    seats.export_seats(run, people)
    refs, i = dict(run.out['REFR']), next(i for i, seat in enumerate(seats.SEATS) if 'on' in seat)
    seat = refs[line_value(run.out['PACK'][i][1], 'PLDT.Location')]
    assert float(line_value(refs['trunk'], 'PosX')) == float(line_value(seat, 'PosX')) == i * 1000 + seats.SEATS[i]['right']
    assert float(line_value(seat, 'PosZ')) == seats.SEATS[i]['up']


def test_a_seat_out_of_reach_is_refused():
    """A chair farther off than a step is somebody else's."""
    run, people = _run()
    run.out['REFR'] = [(fid, [ln.replace('PosY=30', 'PosY=500').replace('PosY=50', 'PosY=500') for ln in lines])
                       for fid, lines in run.out['REFR']]
    with pytest.raises(ValueError):
        seats.export_seats(run, people)


def test_every_event_of_ours_names_a_clip():
    """The act table asks the graph for no clip that is not made, nor leaves one out that nothing leads to."""
    asked = {events[0] for kind in ('holds', 'plays') for groups in ACTS[kind].values() for events in groups.values()}
    asked |= set(ACTS['rolls'].values())
    made = {act_event(person, name) for person, spec in frames.TABLE.items() for name in spec['clips']}
    led = {act_event(person, clip['then']) for person, spec in frames.TABLE.items() for clip in spec['clips'].values() if 'then' in clip}
    assert made - led <= {event for event in asked if event.startswith('RGAct')} <= made


def test_what_a_group_shows():
    """A pose is '' in a group with nothing of its own; one who has none, and an unlisted push, give nothing."""
    assert held('Vandar', 3)[0] == 'OffsetArmsCrossedStart' and held('Vandar', 0) == ('', '')
    assert not held('NIDAL', 3) and shown('CRENDAL', 9) is None
    assert met('SABAN')[0] == 'RGActSabanRise' and met('AVIK') == held('AVIK', 0) and met('BASIL') is None


#: A body kneeling upright, each joint's place over the floor (the left side mirrors the right).
KNEELING = {'Hip': (5, -10, 14), 'Knee': (10, 12, 5), 'Ankle': (4, -15, 7), 'Toes': (4, -22, 3), 'Shoulder': (9, 0, 55),
            'Elbow': (13, 2, 38), 'Wrist': (10, 16, 32), 'Tips': (6, 22, 32)}
MIDDLE = {'Crown': (0, 2, 78), 'Head': (0, 0, 66), 'Face': (0, 8, 68), 'Neck': (0, -2, 60)}


@pytest.fixture(scope='module')
def skel():
    """The rig every clip is posed on."""
    return rig_skeleton(SKYRIM_RIGS[0])


@pytest.fixture(scope='module')
def skin(skel):
    """Skyrim's male body on it."""
    return Skin(skel, False)


def _shown(prop: tuple) -> dict:
    """The kneeling body as one frame of the export, its prop at `prop`."""
    joints = {side + name: (x * sign, y, z) for name, (x, y, z) in KNEELING.items() for side, sign in (('R', 1), ('L', -1))}
    return {'joints': joints | MIDDLE, 'props': [(prop, np.eye(3).tolist())]}


#: A person with one thing in hand, a stick 12 long across the body, and one in a machine with a wheel.
HOLDER = {'props': {'Pipe': 'AnimObjectR'}, 'rides': False, 'solid': [[(x, 0.0, 0.0) for x in range(-6, 7)]]}
RIDER = {'props': {'Seat': 'AnimObjectA', 'Wheel': 'AnimObjectB'}, 'rides': True, 'solid': [[(0, 0, 0)]] * 2}


def _world(skel, skin, shown: dict, held: dict):
    """The one pose of a still clip."""
    moments = [clips.between([shown], 0.0, 0.0, True)]
    return clips.act_frames(skin, skel, moments, {'loop': True}, 20.0, held)[0]


def _bones(skel, world) -> dict:
    """{bone: its world matrix}."""
    return {name.split(' [')[0].removeprefix('NPC '): matrix for name, matrix in zip(skel.names, world)}


def test_a_kneeling_body_rests_on_the_floor(skel, skin):
    """The lowest skin touches the floor, over where the ankles were; the calf stays out of the thigh."""
    world = _world(skel, skin, _shown((0, 200, 0)), HOLDER)
    bones, points = _bones(skel, world), skin.at(world)
    feet = (bones['L Foot'][3] + bones['R Foot'][3]) / 2
    assert feet[:2] == pytest.approx((0, -15), abs=0.01)
    assert points[:, 2].min() == pytest.approx(0.0, abs=0.05)
    for side in 'LR':
        hip, knee, ankle = (bones[f'{side} {bone}'][3, :3] for bone in ('Thigh', 'Calf', 'Foot'))
        fold = np.dot(hip - knee, ankle - knee) / np.linalg.norm(hip - knee) / np.linalg.norm(ankle - knee)
        assert np.arccos(fold) >= FOLDED - 1e-3


def test_a_prop_is_carried_or_lies_where_it_lay(skel, skin):
    """One in the right hand goes with our hand; one far from both lies at its own place, on the floor."""
    near, far = (_bones(skel, _world(skel, skin, _shown(at), HOLDER)) for at in ((8, 19, 32), (0, 200, 1)))
    assert np.linalg.norm(near['AnimObjectR'][3, :3] - near['R Hand'][3, :3]) < 12
    assert far['AnimObjectR'][3, :3] == pytest.approx((0, 200, 0), abs=0.01)


def test_what_is_held_stays_out_of_the_body(skel, skin):
    """A pipe laid in the lap, where Redguard's thinner thighs leave room, is moved off Skyrim's, hands and all."""
    world = _world(skel, skin, _shown((0, 8, 20)), HOLDER)
    pipe = np.array(HOLDER['solid'][0]) + _bones(skel, world)['AnimObjectR'][3, :3]
    assert Around(skin, skin.at(world)).outside(pipe) >= CLOTH - 0.6


def test_a_move_off_the_body_never_pops():
    """A move one frame needs is there in full on that frame, and comes and goes over those round it."""
    moves = eased([0.0] * 20 + [8.0] + [0.0] * 20, False)
    assert moves[20] >= 8.0 and np.abs(np.diff(moves)).max() <= 8.0 / EASE and moves[0] == moves[-1] == 0.0


def test_a_rider_sits_in_the_machine(skel, skin):
    """Hips and palms are where the machine has them, and each part of it hangs on its bone where Redguard drew it."""
    shown = {**_shown((1, 2, 60)), 'props': [((1, 2, 60), np.eye(3).tolist()), ((0, 5, 33), np.eye(3).tolist())]}
    bones = _bones(skel, _world(skel, skin, shown, RIDER))
    assert (bones['L Thigh'][3, :3] + bones['R Thigh'][3, :3]) / 2 == pytest.approx((0, -10, 14), abs=0.01)
    assert bones['AnimObjectA'][3, :3] == pytest.approx((1, 2, 60)) and bones['AnimObjectB'][3, :3] == pytest.approx((0, 5, 33))


def test_the_clip_table_is_whole():
    """Every clip that goes on names one of the same person, and every person has the joints a pose is made of."""
    needed = {side + name for side in 'LR' for name in ('Shoulder', 'Elbow', 'Wrist', 'Tips', 'Hip', 'Ankle', 'Toes')} | set(MIDDLE)
    for spec in json.loads(json.dumps(frames.TABLE)).values():
        assert needed <= {*spec['joints'], *spec.get('within', ())}
        assert all(clip.get('then', name) in spec['clips'] for name, clip in spec['clips'].items())


def test_a_clip_state_shows_its_props_once():
    """The state's one enter-events entry names both props: a second entry is ignored, and the pipe was never seen."""
    builder = GunGraphBuilder(list(SHOW_PROP), [], 1, SimpleNamespace(entries={}, state_prefix='T'))
    prop = builder.events_array(SHOW_PROP, ['RGAnimErasmoSeat', 'RGAnimErasmoWheel'])
    assert builder.render(prop).count('name="payload"') == 2 * len(SHOW_PROP)
    state = builder.state_c(0, 'TState', 'null', enter_ref=prop.ref)
    assert builder.render(state).count('"enterNotifyEvents"') == 1
    assert f'"enterNotifyEvents">{prop.ref}<' in builder.render(state)
