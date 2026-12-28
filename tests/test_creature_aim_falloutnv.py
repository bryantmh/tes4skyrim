"""The aim stance of FO3/FNV gun creatures: which bones the authored aim takes from the idle and from the walk."""

import numpy as np

from asset_convert.havok.creature_aim_falloutnv import settle_aims, stance_pose
from asset_convert.havok.hkx_skeleton import Bone
from asset_convert.havok.kf_decode import BoneTrack, DecodedClip


def _clip(name, frames=2, keys=(), **tracks):
    """A clip of {bone: (priority, x offset)} tracks."""
    return DecodedClip(name=name, duration=1.0, cycle_type=0, frequency=1.0, times=np.linspace(0, 1, frames),
                       tracks=[BoneTrack(bone=b, priority=p, translations=np.full((frames, 3), float(x)))
                               for b, (p, x) in tracks.items()], text_keys=list(keys))


def _bones(*names):
    """A flat skeleton."""
    return [Bone(name=n, parent=-1, translation=(0, 0, 0), quat_xyzw=(0, 0, 0, 1), scale=1.0) for n in names]


def test_the_stance_is_the_idle_with_the_aim_on_the_bones_it_outranks():
    """An idle bone of higher priority (a wing) keeps moving, and the idle's events stay out."""
    idle = _clip('mtidle', 4, [(0.5, 'Sound: x')], Arm=(20, 1), Wing=(45, 2), Leg=(20, 3))
    pose = stance_pose(idle, _clip('2hraim', 2, Arm=(35, 7), Wing=(31, 8)))
    at = {t.bone: t.translations[:, 0].tolist() for t in pose.tracks}
    assert at == {'Arm': [7.0] * 4, 'Wing': [2.0] * 4, 'Leg': [3.0] * 4}
    assert pose.text_keys == [] and idle.text_keys and len(idle.tracks) == 3


def test_the_walk_keeps_the_bones_any_aim_loses():
    """A bone is overlaid only where every aim outranks the walk; an aim that did not decode is dropped."""
    clips = {'idle': 'mtidle.kf', 'locomotion': {'MoveForward': 'mtforward.kf'},
             'gun_aim': {'2hr': '2hraim.kf', '2hh': '2hhaim.kf', '2hl': 'gone.kf'}}
    decoded = {'mtforward': (_clip('w', Arm=(30, 0), Spine=(30, 0), Leg=(30, 0)), None),
               '2hraim': (_clip('a', Arm=(35, 0), Spine=(25, 0), Leg=(25, 0), Hand=(5, 0)), None),
               '2hhaim': (_clip('b', Arm=(35, 0), Spine=(35, 0), Leg=(25, 0), Hand=(5, 0)), None)}
    settle_aims(clips, decoded, _bones('Arm', 'Spine', 'Leg', 'Hand', 'Tail'))
    assert clips['gun_aim_bones'] == [1.0, 0.0, 0.0, 1.0, 0.0]
    assert list(clips['gun_aim']) == ['2hr', '2hh']


def test_a_creature_without_an_aim_overlays_nothing():
    """Most creatures: no aim, no bones."""
    clips = {'idle': 'mtidle.kf', 'locomotion': {}}
    settle_aims(clips, {}, _bones('Arm'))
    assert clips['gun_aim'] == {} and clips['gun_aim_bones'] == []
