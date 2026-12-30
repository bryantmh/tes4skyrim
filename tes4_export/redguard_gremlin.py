"""The gremlin Jaganvir's spell makes of Cyrus: a race of his own on Skyrim's skeleton, its bones resized to his model's build.

Skyrim's player animations move him as they move anyone; what is his is the size of each bone.
See: docs/commentary/tes4_export_redguard.md#gremlin
"""
import json
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path

import numpy as np

from asset_convert.character.prn_skin import upgrade_skin_instances
from asset_convert.character.worn import arm_shares, listed, nearest_shares, resting, worn_nif
from asset_convert.nif.nifcore import NifFormat
from asset_convert.nif.render_shapes import nif_bytes, points_of, triangles_of, uv_of
from asset_convert.nif.rigged import Rig, bind, hang
from asset_convert.nif.shape_export import build_shape, lighting
from asset_convert.nif.sse_nif import read_nif
from asset_convert.sources.skyrim_assets import get_asset_bytes

from .redguard_additions import jump_effect
from .redguard_library import FX_ART
from .redguard_nif import model_shapes
from .redguard_scene import to_skyrim_dir

#: The scene his model is read from, and the model.
SCENE, MODEL = 'MGUILD', 'GREMA001'
#: The frame he idles in, and what carries each bone's points from it to the rest pose: three rows of a turn, and a shift.
IDLES_IN = 92
TO_REST = json.loads(Path(__file__).with_name('redguard_gremlin_rest.json').read_text(encoding='utf-8'))
#: How often the points' bones are found anew as they near the rest pose.
SETTLING = 4
EDITOR_ID, NAME = 'RGGremlinRace', 'Gremlin'
#: The race he is a copy of (RedguardRace), whose behavior and first person he keeps.
COPIED = '00013748'
BONES = 'meshes/actors/character/character assets/'
FOLDER = 'redguard\\gremlin'
#: His height against a person's: his hips, 11.8 units above his soles, stand where a person's are at 68.9.
HEIGHT = .171
#: TES4 SPEL type: an ability, which its owner always has.
ABILITY = 4
#: How much larger each bone, and all it holds, is than a person's of his height.
SIZES = {'NPC Spine [Spn0]': 1.45, 'NPC Head [Head]': 1.8, 'NPC L Clavicle [LClv]': .45, 'NPC R Clavicle [RClv]': .45,
         'NPC L Foot [Lft ]': 1.5, 'NPC R Foot [Rft ]': 1.5}
#: The biped slots his skin covers: all a person's skin does, and the head and hair he has no face for.
SLOTS = 0x1 | 0x2 | 0x4 | 0x8 | 0x80
TORSO = 32
#: His joints in the model's rest pose, the ground at 0: a side's shoulder to hand and hip to toe, and up the middle.
MIDDLE = {'NPC Pelvis [Pelv]': (0, 0, 11.8), 'NPC Spine [Spn0]': (0, 0, 13.0), 'NPC Spine1 [Spn1]': (0, 0, 15.5),
          'NPC Spine2 [Spn2]': (0, 0, 18.5), 'NPC Neck [Neck]': (0, 0, 21.8), 'NPC Head [Head]': (0, 0, 23.6)}
SIDE = {'NPC {0} UpperArm [{0}Uar]': (2.0, -.9, 22.3), 'NPC {0} Forearm [{0}Lar]': (4.3, -.9, 22.0), 'NPC {0} Hand [{0}Hnd]': (6.0, -.9, 22.1),
        'NPC {0} Thigh [{0}Thg]': (2.6, 0, 11.6), 'NPC {0} Calf [{0}Clf]': (6.6, .5, 8.8), 'NPC {0} Foot [{0}ft ]': (5.6, .2, 3.3),
        'NPC {0} Toe0 [{0}Toe]': (9.4, 5.0, .9)}
#: The bone each bone's own length runs to, for the bones that end at a joint; the others run on past their joint.
RUNS_TO = {'NPC Pelvis [Pelv]': 'NPC Spine [Spn0]', 'NPC Spine [Spn0]': 'NPC Spine1 [Spn1]', 'NPC Spine1 [Spn1]': 'NPC Spine2 [Spn2]',
           'NPC Spine2 [Spn2]': 'NPC Neck [Neck]', 'NPC Neck [Neck]': 'NPC Head [Head]',
           'NPC {0} UpperArm [{0}Uar]': 'NPC {0} Forearm [{0}Lar]', 'NPC {0} Forearm [{0}Lar]': 'NPC {0} Hand [{0}Hnd]',
           'NPC {0} Thigh [{0}Thg]': 'NPC {0} Calf [{0}Clf]', 'NPC {0} Calf [{0}Clf]': 'NPC {0} Foot [{0}ft ]',
           'NPC {0} Foot [{0}ft ]': 'NPC {0} Toe0 [{0}Toe]'}
#: Where the bones past the last joint end, in the model: the crown, a hand's tips, a foot's toes.
ENDS = {'NPC Head [Head]': (0, 0, 33.0), 'NPC {0} Hand [{0}Hnd]': (6.9, -.9, 22.2), 'NPC {0} Toe0 [{0}Toe]': (11.4, 7.6, .5)}

#: The ends of the names of an arm's bones.
ARM = ('Uar]', 'Lar]', 'Hnd]')
#: The ends of the names of a foot's two bones, and its size across, along and up: Skyrim's ankle is lower than his.
FOOT, SOLE = ('ft ]', 'Toe]'), (4.6, 4.6, 1.85)


@dataclass
class Bone:
    """A bone of his skeleton at rest: its place with the ground at 0, its axes as rows, and its size."""
    place: np.ndarray
    axes: np.ndarray
    size: float


def sided(table: dict) -> dict:
    """`table` with every `{0}` name given for both sides, the left's places mirrored."""
    out = {}
    for name, value in table.items():
        if '{0}' not in name:
            out[name] = value
            continue
        for side, way in (('R', 1), ('L', -1)):
            out[name.format(side)] = value.format(side) if isinstance(value, str) else (way * value[0], *value[1:])
    return out


def resized(data) -> None:
    """Give the bones of Skyrim's skeleton NIF `data` his sizes."""
    def walk(node) -> None:
        """Resize `node` and go on below it."""
        if not isinstance(node, NifFormat.NiNode):
            return
        node.scale = SIZES.get(node.name.decode('latin1'), node.scale)
        for child in node.children:
            walk(child)

    for root in data.roots:
        walk(root)


def skeleton_nif() -> bytes:
    """His skeleton, made of the player's own Skyrim's."""
    data = read_nif(get_asset_bytes(BONES + 'skeleton.nif'))
    resized(data)
    return nif_bytes(data)


@lru_cache(None)
def skeleton() -> dict:
    """{bone: Bone} of his skeleton as its file holds it, at a person's height."""
    data, out = read_nif(get_asset_bytes(BONES + 'skeleton.nif')), {}
    resized(data)

    def walk(node, place, axes, size) -> None:
        """Note `node`, whose parent stands at `place` with `axes` and `size`, and go on below it."""
        if not isinstance(node, NifFormat.NiNode):
            return
        place = place + size * np.array(node.translation.as_list()) @ axes
        axes, size = np.array(node.rotation.as_list()) @ axes, size * node.scale
        out[node.name.decode('latin1')] = Bone(place, axes, size)
        for child in node.children:
            walk(child, place, axes, size)

    for root in data.roots:
        walk(root, np.zeros(3), np.eye(3), 1.0)
    return out


def segments() -> dict:
    """{bone: (start, end)} of his model's rest pose."""
    joints, ends = sided(MIDDLE | SIDE), sided(ENDS)
    ends |= {bone: joints[after] for bone, after in sided(RUNS_TO).items()}
    return {bone: (np.array(spot, float), np.array(ends[bone], float)) for bone, spot in joints.items()}


def turned(first, second) -> np.ndarray:
    """The matrix whose rows turn the direction `first` onto `second` the short way (points @ matrix)."""
    a, b = (np.asarray(way, float) / np.linalg.norm(way) for way in (first, second))
    axis, cosine = np.cross(a, b), a @ b
    x, y, z = axis
    cross = np.array(((0, z, -y), (-z, 0, x), (y, -x, 0)))
    return np.eye(3) + cross + cross @ cross / (1 + cosine)


def posed(points, shares: dict) -> np.ndarray:
    """The model's `points` carried onto his skeleton: each bone's stretch of him turned and sized onto the bone."""
    bones, out, whole = skeleton(), np.zeros((len(points), 3)), sum(shares.values())
    after, stretches = sided(RUNS_TO), segments()
    for bone, (start, end) in stretches.items():
        if bone.endswith(FOOT):
            ankle = next(name for name in stretches if name.startswith(bone[:6]) and name.endswith('ft ]'))
            out += (shares[bone] / whole)[:, None] * ((points - stretches[ankle][0]) * SOLE + bones[ankle].place)
            continue
        own, turn, size = bones[bone].place, np.eye(3), 1 / HEIGHT
        if bone in after:
            way = bones[after[bone]].place - own
            size = np.linalg.norm(way) / np.linalg.norm(end - start)
        elif 'Hand' in bone:
            way = own - bones[bone.replace('Hand', 'Forearm').replace('Hnd', 'Lar')].place
        if bone[4] in 'LR':
            turn = turned(end - start, way)
        out += (shares[bone] / whole)[:, None] * ((points - start) @ turn * size + own)
    return out


def weights(points, stretches: dict = None) -> dict:
    """{bone: share} of the model's points by the nearest stretch of him: `stretches`, else those of his rest pose."""
    thick = {'NPC Head [Head]': 4.0, 'NPC Spine1 [Spn1]': 2.6, 'NPC Spine [Spn0]': 3.0, 'NPC Pelvis [Pelv]': 3.0, 'NPC Spine2 [Spn2]': 1.8}
    return nearest_shares(points, {bone: (*ends, thick.get(bone, .9)) for bone, ends in (stretches or segments()).items()}, 6.0)


def body_nif(parts) -> bytes:
    """The skin of `parts`, (shape on his skeleton, {bone: share per point}) pairs, on the bones that hold them."""
    bones = skeleton()
    names = sorted({bone for _, shares in parts for bone in shares})
    data = read_nif(get_asset_bytes(BONES + 'malehead.nif'))
    root = data.roots[0]
    root.name = b'Scene Root'
    rig = Rig({name: bones[name].place for name in names}, dict.fromkeys(names, ''), None,
              rests={name: bones[name].axes for name in names}, sizes={name: bones[name].size for name in names})
    nodes = hang(root, [], rig)
    for shape, shares in parts:
        rig.weigh = lambda _points, shares=shares: listed(shares, names)
        bind(shape, root, nodes, rig)
    root.set_children([*nodes.values(), *(shape for shape, _ in parts)])
    upgrade_skin_instances(data)
    for shape, _ in parts:
        for part in shape.skin_instance.partitions:
            part.body_part = TORSO
    return nif_bytes(data)


def reached(points, shares: dict) -> np.ndarray:
    """The model's arm `points` carried onto a person's arm bones, as first person has them: thick as each is long."""
    out, whole = np.zeros((len(points), 3)), sum(shares.values())
    after, stretches, bones = sided(RUNS_TO), segments(), resting()
    for bone, share in shares.items():
        reach = bone.replace('Hand', 'Forearm').replace('Hnd', 'Lar')
        way, (start, end) = bones[after[reach]][0] - bones[reach][0], stretches[bone]
        size = np.linalg.norm(way) / np.linalg.norm(stretches[reach][1] - stretches[reach][0])
        out += (share / whole)[:, None] * ((points - start) @ turned(end - start, way) * size + bones[bone][0])
    return out


def mitten_shares(points) -> dict:
    """{bone: share} along a person's arms for hands with no fingers of their own: a finger's share is its hand's."""
    out = {}
    for bone, share in arm_shares(points).items():
        whole = f'NPC {bone[4]} Hand [{bone[4]}Hnd]' if 'Finger' in bone else bone
        out[whole] = out.get(whole, 0) + share
    return out


def drawn(shape, points, triangles) -> tuple:
    """`shape` with other `points` and only these `triangles`, in its own texture, after the points it kept."""
    normals = np.array([(n.x, n.y, n.z) for n in shape.data.normals])
    texture = Path(shape.properties[0].base_texture.source.file_name.decode('latin1').replace('\\', '/'))
    used, places = np.unique(triangles, return_inverse=True)
    payload = {'verts': np.column_stack([points, normals, uv_of(shape)])[used].tolist(), 'tris': places.reshape(-1, 3).tolist()}
    return used, build_shape(shape.name.decode('latin1'), payload, lighting(texture.parent, texture.stem, True, 20, .1))


def at_rest(library):
    """His model in its rest pose, which the 3dfx copy lacks: there his idle pose is carried back to it, bone by bone.

    See: docs/commentary/tes4_export_redguard.md#gremlin-rest
    """
    model = library.model(SCENE, MODEL)
    if library.art != FX_ART:
        return model
    idle = np.array([(*to_skyrim_dir(v), 1.0) for v in model.frames[IDLES_IN - 1]])
    shares = weights(idle[:, :3], {bone: tuple((end - TO_REST[bone][3]) @ np.transpose(TO_REST[bone][:3]) for end in ends)
                                   for bone, ends in segments().items()})
    for _ in range(SETTLING):
        points = sum((share / sum(shares.values()))[:, None] * (idle @ TO_REST[bone]) for bone, share in shares.items())
        shares = weights(points)
    return replace(model, vertices=[(x, -z, y) for x, y, z in points.tolist()])


def own_body(run) -> tuple:
    """Redguard's own gremlin on his bones, and his arms in first person: what is seen without the visual overhaul."""
    model = at_rest(run.library)
    low = min(to_skyrim_dir(v)[2] for v in model.vertices)
    parts, arms = [], []
    for shape in model_shapes(model, run.library.scene_palette(SCENE), run.textures):
        points, triangles = points_of(shape) - (0, 0, low), triangles_of(shape)
        shares = weights(points)
        used, whole = drawn(shape, posed(points, shares), triangles)
        parts.append((whole, {bone: share[used] for bone, share in shares.items()}))
        held = {bone: share for bone, share in shares.items() if bone.endswith(ARM)}
        near = triangles[(sum(held.values()) > .5 * sum(shares.values()))[triangles].all(1)]
        if len(near):
            arms.append((drawn(shape, reached(points, held), near)[1], mitten_shares))
    return body_nif(parts), worn_nif(arms)


def write_gremlin(run) -> str:
    """Write his body beside the other meshes and the record that makes a race of it; the race's FormID.

    Skyrim multiplies a jump and a pace by the body's height; his are Cyrus's (attributes 8 and 32), so his ability undoes it.
    """
    folder = run.meshes / FOLDER.replace('\\', '/')
    folder.mkdir(parents=True, exist_ok=True)
    for name, mesh in zip(('body', '1stperson'), own_body(run), strict=True):
        (folder / f'{name}.nif').write_bytes(mesh)
    race = run.form_id('race:gremlin')
    path = FOLDER.replace('\\', '\\\\')
    leap = run.form_id('gremlin:leap')
    run.out['SPEL'].append((leap, ['EditorID=RGGremlinLeap', 'FULL=Leaping', f'SPIT.Type={ABILITY}', 'SPIT.Cost=0', 'SPIT.Level=0',
                                   'SPIT.Flags=0', *man_sized()]))
    run.out['XRAC'].append((race, [f'EditorID={EDITOR_ID}', f'FULL={NAME}', f'Copied={COPIED}', f'Height={HEIGHT}', f'Slots={SLOTS}', f'Ability={leap}',
                                   f'Skeleton={path}\\\\skeleton.nif', f'Body={path}\\\\body.nif', f'First={path}\\\\1stperson.nif']))
    return race


def man_sized() -> list:
    """The two effects that give him a man's jump and pace: a percentage, and percent points above 100."""
    percent = round(100 / HEIGHT)
    return ['EffectCount=2', *jump_effect(percent)[1:], 'Effect[1].EFID=TESPace', f'Effect[1].Magnitude={percent - 100}',
            'Effect[1].Area=0', 'Effect[1].Duration=0', 'Effect[1].Type=Self', 'Effect[1].ActorValue=-1']


def write_skeleton(converted: Path) -> None:
    """Write his skeleton into the converted game's folder, at the Meshes step."""
    target = Path(converted) / 'meshes' / 'redguard' / FOLDER.replace('\\', '/') / 'skeleton.nif'
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(skeleton_nif())
