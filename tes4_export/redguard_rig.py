"""N'Gasta the Sload as a creature of his own: the skeleton, body and clips his model's frames hold, for the Creatures step.

Redguard's models have no bones, only frames; which of N'Gasta's points move as one says where his bones are.
See: docs/commentary/assets_redguard_visual_overhaul.md#ngasta-motion
"""
import io
from dataclasses import replace
from functools import lru_cache

import numpy as np

from asset_convert.character.prn_skin import upgrade_skin_instances
from asset_convert.havok.kf_decode import CYCLE_CLAMP, CYCLE_LOOP, BoneTrack, DecodedClip
from asset_convert.havok.hkx_skeleton import ROOT_BONE_NAME
from asset_convert.havok.kf_writer import write_skyrim_kf
from asset_convert.havok.ragdoll_math import OB_TO_GAME
from asset_convert.nif.nifcore import NifFormat
from asset_convert.nif.render_shapes import nif_bytes, points_of, set_points
from asset_convert.nif.rigged import Rig, bind, bone_nodes, skinned_to
from asset_convert.nif.sse_nif import read_nif
from asset_convert.sources.skyrim_assets import get_asset_bytes

from .redguard_groups import FRAME_RATE, calls, groups, played
from .redguard_nif import MORROWIND_VERSION, model_shapes
from .redguard_scene import to_skyrim_dir
from .redguard_soup import Num

#: The scene, model and script the frames are read from, and the frame he stands in at rest.
SCENE, MODEL, SCRIPT, REST = 'NECRTOWR', 'NGASA001', 'NGASTATW', 13
#: The scene and script of his talk with Cyrus.
TALK = 'NECRISLE', 'NGASTA'
#: His creature folder below `meshes`, his body in it, and the CREA record that names them.
FOLDER, BODY, EDITOR_ID = 'creatures/ngasta', 'ngasta.nif', 'RGNgastaRig'
#: How much larger he is made, his record's height being the inverse, and how far he is moved back.
SIZE, SET_BACK = 1.25, 8.0
ROOT, ACCUM, BASE, CHEST, HEAD = 'Bip01', 'Bip01 NonAccum', 'Bip01 Pelvis', 'Bip01 Spine', 'Bip01 Head'
#: By side, the arm and hand of the overhaul's body, and those of the source's, whose wide sleeves turn farther out.
ARMS = {side: (f'Bip01 {side} UpperArm', f'Bip01 {side} Hand') for side in 'LR'}
SLEEVES = {side: (f'Bip01 {side} Sleeve', f'Bip01 {side} Fist') for side in 'LR'}
TAIL = tuple(f'Bip01 Tail{k}' for k in range(1, 5))
#: {bone: (its parent, its pivot with the ground at 0)}, in the size he is made.
BONES = {
    ROOT: ('', (0, 0, 0)), ACCUM: (ROOT, (0, 0, 62)), BASE: (ACCUM, (0, 0, 62)), CHEST: (BASE, (0, -6, 58)), HEAD: (CHEST, (0, 26, 89)),
    ARMS['L'][0]: (CHEST, (-13, -3.7, 106.5)), ARMS['L'][1]: (ARMS['L'][0], (-28.6, 3, 74)),
    ARMS['R'][0]: (CHEST, (13, -3.7, 106.5)), ARMS['R'][1]: (ARMS['R'][0], (28.6, 3, 74)),
    SLEEVES['L'][0]: (CHEST, (-41, 0, 104)), SLEEVES['L'][1]: (SLEEVES['L'][0], (-43.6, 16, 73)),
    SLEEVES['R'][0]: (CHEST, (39, 0, 105)), SLEEVES['R'][1]: (SLEEVES['R'][0], (43.6, 14, 78)),
    TAIL[0]: (BASE, (0, -26, 18)), TAIL[1]: (TAIL[0], (0, -42, 17)), TAIL[2]: (TAIL[1], (2, -58, 15)), TAIL[3]: (TAIL[2], (6, -74, 11)),
}
#: The model's points that move as one, as (first, last) runs; the rest, the hem of his gown, stands still.
MOVED = {
    CHEST: ((0, 1), (8, 9), (17, 18), (31, 32), (40, 41), (50, 51), (85, 86), (90, 101), (140, 140), (165, 166), (179, 179)),
    HEAD: ((2, 7), (10, 16), (19, 30), (33, 39), (42, 49), (52, 77), (174, 178)),
    SLEEVES['L'][0]: ((124, 135), (138, 139), (141, 147)), SLEEVES['L'][1]: ((122, 123), (136, 137)),
    SLEEVES['R'][0]: ((152, 161), (164, 164), (167, 168), (171, 173), (180, 250)), SLEEVES['R'][1]: ((148, 151), (162, 163), (169, 170)),
    TAIL[1]: ((107, 111), (115, 116)), TAIL[3]: ((112, 114), (117, 121)),
}
#: The clips by the name the Creatures step knows them by: the group, and whether it goes round.
CLIPS = {'idle': (0, True), 'forward': (20, True), 'casttarget': (102, False), 'death': (121, False)}
#: The scripts that move him, and the group with which he throws a spell.
RIGGED, CAST = ('NGASTA', 'NGASTATW'), CLIPS['casttarget'][0]
#: The shortest a gesture goes on, in seconds: its middle group is gone round until then.
GESTURING = 4.0
#: How far he glides in a second of his walk: Skyrim's people's pace.
PACE = 80.0
#: The frame of the cast its script lets the bolt go at (`WaitAnimFrame(102, 10)`).
LET_GO = 10
#: The mesh of Skyrim's whose frame a body of ours is written in, and the body part a creature's is.
BORROWED, TORSO = 'meshes/actors/character/character assets/malehead.nif', 32
#: The heights the solid body of his trunk reaches between, and how thick it is.
TRUNK = (26.0, 104.0), 20.0
#: Havok's layer of a creature's limbs, and the body of Oblivion's ghosts (`creatures/ghost/skeleton.nif`).
BIPED = 8
GHOST_BODY = {'collision_response': 1, 'process_contact_callback_delay': 65535, 'mass': 200.0, 'linear_damping': 20.0,
              'angular_damping': .01, 'friction': .9, 'restitution': .01, 'max_linear_velocity': 250.0, 'max_angular_velocity': .1,
              'penetration_depth': .15, 'motion_system': 4, 'deactivator_type': 2, 'solver_deactivation': 2, 'quality_type': 3}
#: Oblivion's NIF version, its user version and Bethesda's own.
OBLIVION_VERSION = 0x14000005, 11, 11
#: The samples a second the clips are written with.
RATE = 30.0


@lru_cache(None)
def moved_points() -> dict:
    """{bone: indices of the model's points it moves}."""
    return {bone: np.concatenate([np.arange(first, last + 1) for first, last in runs]) for bone, runs in MOVED.items()}


def carried(points, then) -> np.ndarray:
    """The turn that best carries the `points` onto where they are `then`."""
    left, _, right = np.linalg.svd((points - points.mean(0)).T @ (then - then.mean(0)))
    flip = np.diag((1, 1, np.sign(np.linalg.det(right.T @ left.T))))
    return right.T @ flip @ left.T


def halfway(first, then) -> np.ndarray:
    """The turn halfway between two."""
    left, _, right = np.linalg.svd(first + then)
    return left @ right


def frame_turns(rest, pose) -> dict:
    """{bone: its turn from rest in the model's space} of one frame; bones between two the frames tell lie halfway."""
    turns = {bone: carried(rest[held], pose[held]) for bone, held in moved_points().items()}
    turns |= dict.fromkeys((ROOT, ACCUM, BASE), np.eye(3))
    turns |= {bone: turns[own] for side in 'LR' for bone, own in zip(ARMS[side], SLEEVES[side])}
    turns[TAIL[0]] = halfway(turns[BASE], turns[TAIL[1]])
    turns[TAIL[2]] = halfway(turns[TAIL[1]], turns[TAIL[3]])
    return turns


def quaternions(turns) -> np.ndarray:
    """(n, 4) w, x, y, z of (n, 3, 3) turns, each on the side of the one before."""
    out = np.empty((len(turns), 4))
    for i, m in enumerate(turns):
        _, vectors = np.linalg.eigh(np.array((
            (m[0, 0] + m[1, 1] + m[2, 2], m[2, 1] - m[1, 2], m[0, 2] - m[2, 0], m[1, 0] - m[0, 1]),
            (m[2, 1] - m[1, 2], m[0, 0] - m[1, 1] - m[2, 2], m[0, 1] + m[1, 0], m[0, 2] + m[2, 0]),
            (m[0, 2] - m[2, 0], m[0, 1] + m[1, 0], m[1, 1] - m[0, 0] - m[2, 2], m[1, 2] + m[2, 1]),
            (m[1, 0] - m[0, 1], m[0, 2] + m[2, 0], m[1, 2] + m[2, 1], m[2, 2] - m[0, 0] - m[1, 1]))))
        out[i] = vectors[:, -1] * (np.sign(vectors[0, -1]) or 1)
        if i and out[i] @ out[i - 1] < 0:
            out[i] *= -1
    return out


def clip(name: str, frames, shown: tuple, loops: bool) -> DecodedClip:
    """The clip that shows the model's `frames` numbered `shown`, at Redguard's pace."""
    order = [min(frame, len(frames) - 1) for frame in shown] + [shown[0]] * loops
    turns = [frame_turns(frames[REST], frames[frame]) for frame in order]
    lasts = (len(order) - 1) / FRAME_RATE
    times = np.append(np.arange(0, lasts - .5 / RATE, 1 / RATE), lasts)
    at = np.arange(len(order)) / FRAME_RATE
    tracks = []
    for bone, (parent, _) in BONES.items():
        own = quaternions([(turn[parent].T if parent else np.eye(3)) @ turn[bone] for turn in turns])
        keyed = np.column_stack([np.interp(times, at, part) for part in own.T])
        way = np.outer(times * PACE, (0, 1, 0)) if (name, bone) == ('forward', ROOT) else None
        tracks.append(BoneTrack(bone=bone, translations=way, rotations=keyed / np.linalg.norm(keyed, axis=1, keepdims=True)))
    keys = [(0.0, 'start'), (lasts, 'end')]
    if name.startswith('cast'):
        keys.insert(1, (LET_GO / FRAME_RATE, 'Hit'))
    return DecodedClip(name=name, duration=lasts, cycle_type=CYCLE_LOOP if loops else CYCLE_CLAMP, frequency=1.0, times=times,
                       tracks=tracks, text_keys=keys)


def held_groups(run, scene: str, script: str) -> dict:
    """The animation groups of a scene's `script`."""
    return groups(run.library.files.read(f'maps/{scene}.RGM'), run.library.scene(scene).sections, script)


def gestures(run) -> dict:
    """{line tag: the groups its rtxAnim plays: the first, the one gone round while he speaks, the last}."""
    says = run.library.function_id('rtxAnim')
    said = [[arg.v for arg in call.args if isinstance(arg, Num)] for call in calls(run.library.scripts(TALK[0])[0][TALK[1]].body)
            if call.function == says and call.target in (None, 'Me')]
    return {tag: (first, middle, last) for tag, first, middle, last in (words for words in said if len(words) == 4)}


def gesture_state(played_groups: tuple) -> str:
    """What the response names: his folder and the graph state of a gesture's clip."""
    return f'{FOLDER.rpartition("/")[2]}:Gesture{"".join(map(str, played_groups))}'


def gesture_frames(held: dict, played_groups: tuple) -> tuple:
    """The frames of a gesture, its middle group gone round for at least GESTURING seconds."""
    first, middle, last = (played(held[group]) for group in played_groups)
    return first + middle * -(-int(GESTURING * FRAME_RATE) // len(middle)) + last


def frames_of(model) -> np.ndarray:
    """(frames, points, 3) of the model with its rest pose first, in Skyrim's axes, the ground at 0 where he stands."""
    out = np.array([[to_skyrim_dir(v) for v in pose] for pose in (model.vertices, *model.frames)])
    return out - (0, 0, out[REST][:, 2].min())


def rig(weigh=None) -> Rig:
    """His bones, all square at rest."""
    return Rig({bone: spot for bone, (_, spot) in BONES.items()}, {bone: parent for bone, (parent, _) in BONES.items()}, weigh)


def skeleton() -> bytes:
    """The NIF of his bones, with one solid body round his trunk, laid out as Oblivion's ghosts have theirs.

    One body is no ragdoll: he is hit, and dies by his own clip. See: docs/commentary/assets_redguard_visual_overhaul.md#ngasta-motion
    """
    bones = bone_nodes(rig())
    held, body, shape = NifFormat.bhkCollisionObject(), NifFormat.bhkRigidBody(), NifFormat.bhkCapsuleShape()
    middle, reach = BONES[BASE][1][2], TRUNK[1] / OB_TO_GAME
    shape.radius = shape.radius_1 = shape.radius_2 = reach
    shape.first_point.z, shape.second_point.z = ((end - middle) / OB_TO_GAME for end in TRUNK[0])
    for name, value in GHOST_BODY.items():
        setattr(body, name, value)
    body.inertia.m_11 = body.inertia.m_22 = body.inertia.m_33 = .4 * body.mass * reach ** 2
    body.havok_col_filter.layer = body.havok_col_filter_copy.layer = BIPED
    body.rotation.w, body.translation.z, body.shape = 1.0, middle / OB_TO_GAME, shape
    held.flags, held.body, held.target = 1, body, bones[BASE]
    bones[BASE].collision_object = held
    return nif([bones[ROOT]], OBLIVION_VERSION)


def nif(children, version=(MORROWIND_VERSION, 0, 0)) -> bytes:
    """NIF bytes of `children` under one root, Morrowind's unless another `version` is given."""
    root, data, buffer = NifFormat.NiNode(), NifFormat.Data(*version), io.BytesIO()
    root.name = b'Scene Root'
    for child in children:
        root.add_child(child)
    data.roots = [root]
    data.write(buffer)
    return buffer.getvalue()


def skinned_nif(parts) -> bytes:
    """The Skyrim NIF of a body in his creature folder, made of `parts`: (shape, weigh), weigh giving (points, BONES) shares.

    Its first bone has the name the Creatures step gives a skeleton's."""
    data = read_nif(get_asset_bytes(BORROWED))
    root = data.roots[0]
    root.name = b'Scene Root'
    bones = bone_nodes(rig())
    bones[ROOT].name = ROOT_BONE_NAME.encode()
    for shape, weigh in parts:
        bind(shape, root, bones, rig(weigh))
    root.set_children([bones[ROOT], *(shape for shape, _ in parts)])
    upgrade_skin_instances(data)
    for shape, _ in parts:
        for part in shape.skin_instance.partitions:
            part.body_part = TORSO
    return nif_bytes(data)


def own_body(run, model, stands) -> bytes:
    """The model as he `stands`, hung on his bones: what is seen without the visual overhaul."""
    names = [BASE, *MOVED]
    holds = np.zeros(len(stands), int)
    for bone, held in moved_points().items():
        holds[held] = names.index(bone)
    shapes = model_shapes(replace(model, vertices=model.frames[REST - 1]), run.library.scene_palette(SCENE), run.textures)
    bones, low = bone_nodes(rig()), min(points_of(shape)[:, 2].min() for shape in shapes)
    for shape in shapes:
        points = points_of(shape)
        points = points - (0, 0, low)
        nearest = np.linalg.norm(points[:, None] - stands[None], axis=2).argmin(1)
        set_points(shape, points * SIZE - (0, SET_BACK, 0))
        skinned_to(shape, bones[ROOT], {name: bones[name] for name in names}, rig(lambda _points, nearest=nearest: np.eye(len(names))[holds[nearest]]))
    return nif([bones[ROOT], *shapes])


def write_rig(run) -> None:
    """Write his creature folder beside the other meshes, and the CREA record that makes his race of it."""
    folder = run.meshes / FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    model = run.library.model(SCENE, MODEL)
    frames = frames_of(model)
    held, talk = held_groups(run, SCENE, SCRIPT), held_groups(run, *TALK)
    (folder / 'skeleton.nif').write_bytes(skeleton())
    (folder / BODY).write_bytes(own_body(run, model, frames[REST]))
    for name, (group, loops) in CLIPS.items():
        write_skyrim_kf(clip(name, frames, played(held[group]), loops), str(folder / f'{name}.kf'))
    for shown in set(gestures(run).values()):
        name = f'gesture_{"_".join(map(str, shown))}'
        write_skyrim_kf(clip(name, frames, gesture_frames(talk, shown), False), str(folder / f'{name}.kf'))
    path = FOLDER.replace('/', chr(92) * 2)
    run.out['CREA'].append((rig_id(run), [
        f'EditorID={EDITOR_ID}', "FULL=N'Gasta", f'Model.MODL={path}{chr(92) * 2}skeleton.nif', 'ACBS.Flags=0', 'ACBS.Level=5',
        'DATA.Type=0', 'BNAM.BaseScale=1.0', 'NIFZCount=1', f'NIFZ[0]={BODY}']))


def rig_id(run) -> str:
    """The FormID of the CREA record that stands for his body."""
    return run.form_id('crea:ngasta_rig')
