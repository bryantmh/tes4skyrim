"""N'Gasta's own bones and motions, read off his model's frames."""
import numpy as np

from asset_convert.havok.behavior_clips import classify_clips, gesture_states
from asset_convert.nif.sse_nif import read_nif
from tes4_export import redguard_rig as rig
from tes4_export.redguard_groups import BACK, COUNT, SHOW
from tes5_import.actors.creature_speakers import talking_creatures


def turned(degrees: float) -> np.ndarray:
    """A turn about the axis from side to side."""
    c, s = np.cos(np.radians(degrees)), np.sin(np.radians(degrees))
    return np.array(((1, 0, 0), (0, c, -s), (0, s, c)))


def frames() -> np.ndarray:
    """100 frames of a made-up figure whose left sleeve lifts a degree a frame from the pose at rest."""
    points = np.random.default_rng(1).normal(size=(251, 3)) * 30
    out = np.repeat(points[None], 100, 0)
    held = rig.moved_points()[rig.SLEEVES['L'][0]]
    for i, pose in enumerate(out):
        pose[held] = (pose[held] - 5) @ turned(i - rig.REST).T + 5
    return out


def test_every_point_has_one_bone_and_every_bone_a_parent_before_it():
    """No point of the model is moved twice, and the skeleton can be built in its listed order."""
    held = np.concatenate(list(rig.moved_points().values()))
    assert len(held) == len(set(held.tolist()))
    names = list(rig.BONES)
    assert all(not parent or names.index(parent) < names.index(bone) for bone, (parent, _) in rig.BONES.items())


def test_a_bone_turns_as_its_points_do():
    """The clip gives a sleeve the turn its points make, and the overhaul's arm the same."""
    clip = rig.clip('casttarget', frames(), tuple(range(20, 41)), False)
    tracks = {track.bone: track for track in clip.tracks}
    for bone in (rig.SLEEVES['L'][0], rig.ARMS['L'][0]):
        angles = np.degrees(2 * np.arccos(np.abs(tracks[bone].rotations[[0, -1], 0]).clip(0, 1)))
        assert np.allclose(angles, (20 - rig.REST, 40 - rig.REST), atol=.1)
    assert np.allclose(tracks[rig.HEAD].rotations[:, 0], 1)


def test_the_spell_leaves_at_the_scripts_frame():
    """The cast's Hit key stands where his script waits to, and only the walk moves him."""
    cast, walk = (rig.clip(name, frames(), tuple(range(20, 41)), False) for name in ('casttarget', 'forward'))
    assert dict((text, at) for at, text in cast.text_keys)['Hit'] == rig.LET_GO / rig.FRAME_RATE
    assert all(track.translations is None for track in cast.tracks)
    moved = [track for track in walk.tracks if track.translations is not None]
    assert [track.bone for track in moved] == [rig.ROOT]
    assert np.isclose(np.ptp(moved[0].translations[:, 1]), walk.duration * rig.PACE)


def test_he_has_one_solid_body_and_no_ragdoll(tmp_path):
    """A second body, or a joint, would make the Creatures step build a ragdoll."""
    path = tmp_path / 'skeleton.nif'
    path.write_bytes(rig.skeleton())
    blocks = list(read_nif(str(path)).roots[0].tree())
    bodies = [block for block in blocks if type(block).__name__ == 'bhkRigidBody']
    assert len(bodies) == 1 and bodies[0].num_constraints == 0 and bodies[0].inertia.m_11 > 1
    assert {block.name.decode() for block in blocks if type(block).__name__ == 'NiNode'} >= set(rig.BONES)


def test_a_gesture_goes_round_while_he_speaks():
    """The first group, the middle one for at least GESTURING seconds, then the last."""
    held = {153: [(SHOW, 1)], 155: [(COUNT, 2), (SHOW, 4), (SHOW, 5), (BACK, 1)]}
    shown = rig.gesture_frames(held, (153, 155, 153))
    assert shown[0] == shown[-1] == 1 and set(shown[1:-1]) == {4, 5}
    assert len(shown) - 2 >= int(rig.GESTURING * rig.FRAME_RATE)
    assert rig.gesture_state((153, 155, 153)) == 'ngasta:Gesture153155153'


def test_gestures_are_states_of_their_own(tmp_path):
    """A gesture's kf is no attack, idle or leftover, and its state is the one the response names."""
    for name in ('idle', 'casttarget', 'gesture_153_155_153'):
        (tmp_path / f'{name}.kf').write_bytes(b'')
    clips = classify_clips(str(tmp_path))
    assert [name for name, _ in gesture_states(clips)] == ['Gesture153155153']
    assert not clips['extra'] and not clips['attacks']


def test_a_persons_creature_body_can_talk(tmp_path):
    """The race made for a person's rig lets the player speak to it."""
    body = {'Signature': 'CREA', 'FormID': '01000801', 'EditorID': 'Rig'}
    person = {'Signature': 'NPC_', 'FormID': '01000802', 'Rig': '01000801'}
    assert talking_creatures([body], {'NPC_': [person]}, {}, str(tmp_path))
    assert not talking_creatures([body], {'NPC_': []}, {}, str(tmp_path))
