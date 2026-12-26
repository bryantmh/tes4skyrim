"""A pistol in each hand: the mirrored arm, the arm that holds still, the clip list and the reload that joins two clips."""

import numpy as np
import pytest

from asset_convert.havok.clip_retarget import Skeleton, compose, source_locals
from asset_convert.havok.gun_anim_falloutnv import classify_stem
from asset_convert.havok.gun_pair_falloutnv import (CLAVICLE, FRAME_SECONDS, TORSO, PairComposer, left_name,
                                                    lower_and_raise, pair_stems, straight_ahead)
from asset_convert.havok.kf_decode import BoneTrack, DecodedClip

HAND = 'NPC R Hand [RHnd]'
QUARTER_TURN = np.array([np.sqrt(0.5), 0.0, 0.0, np.sqrt(0.5)])
AT_REST = np.array([1.0, 0.0, 0.0, 0.0])


def _skeleton() -> Skeleton:
    """A root, the torso, and two mirrored arms with their held bones."""
    names = ['NPC Root [Root]', *TORSO]
    parents = [-1, 0, 1, 2]
    places = [(0, 0, 0), (0, 0, 60), (0, 0, 10), (0, 0, 10)]
    for side in (1, -1):
        for bone, place, parent in ((CLAVICLE, (5, 0, 10), 3), (HAND, (20, 0, 0), None), ('Weapon', (3, 0, 0), None)):
            names.append(bone if side > 0 else left_name(bone))
            parents.append(len(names) - 2 if parent is None else parent)
            places.append((side * place[0], *place[1:]))
    return Skeleton(names, parents, [compose(p, np.eye(3)) for p in places])


def _clip(bone: str, *rotations, keys=()) -> DecodedClip:
    """A clip of one bone, one rotation a frame."""
    times = np.arange(len(rotations)) * FRAME_SECONDS
    return DecodedClip(name='clip', duration=float(times[-1]), cycle_type=0, frequency=1.0, times=times,
                       tracks=[BoneTrack(bone=bone, rotations=np.array(rotations), translations=None)],
                       text_keys=list(keys))


def _positions(clip: DecodedClip, skel: Skeleton, frame: int) -> np.ndarray:
    """Every bone's place in the world at `frame`."""
    return skel.fk(source_locals(clip, skel, frame))[:, 3, :3]


def test_both_hands_mirror_each_other():
    """The left hand and gun stand where the right ones do, reflected across the body."""
    skel = _skeleton()
    out = PairComposer(skel, False).pair(_clip(CLAVICLE, AT_REST, QUARTER_TURN))
    at = _positions(out, skel, 1)
    for bone in (HAND, 'Weapon'):
        right, left = at[skel.index[bone]], at[skel.index[left_name(bone)]]
        assert left == pytest.approx(right * [-1, 1, 1], abs=1e-6)
    assert abs(at[skel.index[HAND]][1]) > 10


@pytest.mark.parametrize('degrees', [-15.0, 0.0, 40.0])
def test_the_arm_swing_points_the_barrel_ahead(degrees):
    """The turn from any level aim leaves the barrel (the held bone's x axis) along +y and keeps its height."""
    angle = np.radians(90.0 + degrees)
    held = compose((0, 0, 0), np.eye(3))
    held[0, :3] = [np.cos(angle), np.sin(angle), 0.1]
    assert held[0, :3] @ straight_ahead([held], 0) == pytest.approx([0.0, 1.0, 0.1], abs=1e-9)


def test_the_arm_that_does_not_fire_holds_the_first_frame():
    """A shot of the right gun moves the right arm alone."""
    skel = _skeleton()
    shot = PairComposer(skel, False).pair(_clip(HAND, AT_REST, QUARTER_TURN), (True, False))
    first, last = _positions(shot, skel, 0), _positions(shot, skel, 1)
    right, left = skel.index['Weapon'], skel.index['Shield']
    assert np.linalg.norm(last[right] - first[right]) > 1
    assert last[left] == pytest.approx(first[left], abs=1e-6)


def test_pair_plan_fires_three_ways_and_leaves_out_sights_and_jams():
    """One shot clip a hand and one for both; one reload, made from the draw clips."""
    stems = ('1hpaim', '1hpaimis', '1hpattackright', '1hpattackleft', '1hpjama', '1hpequip', '1hpunequip',
             '1hpreloada', '1hpreloadb', '2hraim')
    entries = pair_stems([(s, s + '.kf', None, None, None) for s in stems], classify_stem)
    out = {e[0]: e[4]['pair'] for e in entries}
    assert set(out) == {'2graim', '2grattackright', '2glattackright', '2gbattackright', '2grequip', '2grunequip',
                        '2grreloada'}
    assert [out[f'2g{c}attackright']['moves'] for c in 'rlb'] == [(True, False), (False, True), (True, True)]
    assert [d[0] for d in out['2grreloada']['draws']] == ['1hpunequip.kf', '1hpequip.kf']


def test_reload_waits_between_lowering_and_raising():
    """The joined clip lasts as long as asked, lowered in between, without the frames the gun is off the hand."""
    lower = _clip(HAND, AT_REST, AT_REST, QUARTER_TURN, QUARTER_TURN, keys=[(2 * FRAME_SECONDS, 'prn:holster')])
    lift = _clip(HAND, QUARTER_TURN, AT_REST, AT_REST, keys=[(0.0, 'prn:hand')])
    out = lower_and_raise(lower, lift, 10 * FRAME_SECONDS)
    assert len(out.times) == 10
    assert np.allclose(out.tracks[0].rotations, AT_REST)
