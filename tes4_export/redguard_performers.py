"""The props that play Redguard's animation groups, finished at the Meshes step from the player's own Skyrim.

The 1998 models hold their clips already and only take the behavior graph a script plays them through. The pack holds the
boatman's oar on the bones he moves on. Skyrim's skeleton may not be passed on, so it is hung on those bones here, and
every such prop gets its graph too.
See: docs/commentary/assets_redguard_visual_overhaul.md#performers
"""
from functools import cached_property, lru_cache
from pathlib import Path

import numpy as np

from asset_convert.havok.hkx_animobject import generate_animobject_project
from asset_convert.nif.nif_passes import add_animobject_bged
from asset_convert.nif.render_shapes import lighting_of, nif_bytes, points_of, set_points, shapes_of
from asset_convert.nif.rigged import Rig, between, bind
from asset_convert.nif.sequences import CYCLE_LOOP
from asset_convert.nif.sse_nif import NifFormat, read_nif
from asset_convert.sources import output_files
from asset_convert.sources.skyrim_assets import get_asset_bytes

from .redguard_groups import PERFORMERS
from .redguard_swap_animals import unskinned

#: What the name of a shape taken from Skyrim starts with, so that no pack holds it.
BORROWED = 'Skyrim:'
#: The folder beside a model that holds its behavior graph.
GRAPH_FOLDER = '_behavior/'
ACTORS = 'meshes/actors/draugr/character assets/'
BODY, BONES = ACTORS + 'skeletonnecroskin.nif', ACTORS + 'skeleton.nif'
#: The bones of the boatman, and the one of Skyrim's each stands for.
STANDS_FOR = {'Pelvis': 'NPC Pelvis [Pelv]', 'Spine': 'NPC Spine [Spn0]', 'Spine1': 'NPC Spine1 [Spn1]', 'Spine2': 'NPC Spine2 [Spn2]',
              'Neck': 'NPC Neck [Neck]', 'Head': 'NPC Head [Head]'}
#: An arm's bones, and what is in the names of those of Skyrim's that go with each.
ARM = {'Clav': ('Clavicle',), 'Arm': ('UpperArm', 'Pauldron'), 'Fore': ('Forearm',), 'Hand': ('Hand', 'Finger')}
#: Skyrim's skeleton in the source's place: its size, the point it is measured from, and where that point goes.
SIZE, FROM, TO = 1.65, np.array((0, -1.0, 76.0)), np.array((6.5, 167.0, 76.0))
#: How far each joint of a finger closes round the oar, in degrees, and the thumb's.
CURL, THUMB = (52, 48, 30), (10, 22, 18)
#: How far the oar's middle lies from the knuckles toward the palm and the wrist, in Skyrim's size.
PALM, BACK = 2.6, .6
#: The bone color of the bare skeleton (Skyrim's own is black here: a ghost's shader lights it).
IVORY = (1.0, .93, .82)


class Skeleton:
    """The upper half of Skyrim's skeleton as the boatman's bones, read from the player's game when first asked for."""

    @cached_property
    def spots(self) -> dict:
        """{Skyrim bone name: its place in the bind pose}."""
        out = {}

        def walk(node, turn, place):
            """Note `node`'s place and go on below it."""
            if isinstance(node, NifFormat.NiNode):
                place = place + turn @ np.array(node.translation.as_list())
                turn = turn @ np.array(node.rotation.as_list()).T
                out[node.name.decode('latin1')] = place
                for child in node.children:
                    walk(child, turn, place)

        for root in read_nif(get_asset_bytes(BONES)).roots:
            walk(root, np.eye(3), np.zeros(3))
        return out

    @cached_property
    def joints(self) -> dict:
        """{bone of the boatman: its place in the model}, parents first."""
        spine = {name: placed(self.spots[bone]) for name, bone in STANDS_FOR.items()}
        arms = {part + side: placed(next(spot for bone, spot in self.spots.items() if f' {side} {names[0]} [' in bone))
                for side in 'RL' for part, names in ARM.items()}
        return spine | arms

    @cached_property
    def parents(self) -> dict:
        """{bone: the bone it hangs on}."""
        spine = list(STANDS_FOR)
        chain = dict(zip(spine, ['', *spine]))
        return chain | {part + side: before + side if before else 'Spine2' for side in 'RL' for before, part in zip(['', *ARM], ARM)}

    def hand(self, side: str) -> np.ndarray:
        """The hand's own axes as rows: along the fingers, across the knuckles to the first, out of its back."""
        root = [self.spots[f'NPC {side} Finger{k}0 [{side}F{k}0]'] for k in range(1, 5)]
        ahead = np.mean(root, axis=0) - self.spots[f'NPC {side} Hand [{side}Hnd]']
        ahead /= np.linalg.norm(ahead)
        across = root[0] - root[-1]
        across -= ahead * (across @ ahead)
        across /= np.linalg.norm(across)
        return np.array((ahead, across, np.cross(ahead, across) * (1 if side == 'R' else -1)))

    def hand_rest(self, side: str) -> np.ndarray:
        """The turn from the bind pose to the arm straight out to its side, palm down, first finger ahead."""
        out = 1.0 if side == 'R' else -1.0
        return np.array(((out, 0, 0), (0, 1, 0), (0, 0, 1.0))).T @ self.hand(side)

    def arm_rest(self, name: str) -> np.ndarray:
        """The turn from the bind pose that stretches an arm bone straight out to its side."""
        following = {'Arm': 'Fore', 'Fore': 'Hand'}[name[:-1]] + name[-1]
        way = self.joints[following] - self.joints[name]
        w, x, y, z = between(way / np.linalg.norm(way), np.array((1.0 if name[-1] == 'R' else -1.0, 0, 0)))
        return np.array(((1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)),
                         (2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)),
                         (2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y))))

    def grip(self, side: str) -> np.ndarray:
        """The middle of what the closed hand holds, in the model."""
        ahead, _, back = self.hand(side)
        root = np.mean([self.spots[f'NPC {side} Finger{k}0 [{side}F{k}0]'] for k in range(1, 5)], axis=0)
        return placed(root - PALM * back - BACK * ahead)


SKELETON = Skeleton()


def placed(points) -> np.ndarray:
    """Points of Skyrim's skeleton where and as large as the source's stands."""
    return (np.asarray(points, float) - FROM) * SIZE + TO


def seated(points, bone: str) -> np.ndarray:
    """Every one of `points` held by one `bone` of the boatman."""
    return np.tile([float(name == bone) for name in SKELETON.joints], (len(points), 1))


def own_bone(bone: str) -> str:
    """The boatman's bone a bone of Skyrim's belongs to."""
    for name, stands in STANDS_FOR.items():
        if bone == stands:
            return name
    side = ' R ' if ' R ' in bone else ' L '
    part = next((part for part, names in ARM.items() if any(name in bone for name in names)), None)
    return part + side.strip() if part and side in bone else 'Head' if 'Head' in bone else 'Pelvis'


def closed(points: np.ndarray, shares: dict) -> np.ndarray:
    """The hands of the skeleton closed round what they hold, joint by joint from the tips in."""
    points = points.copy()
    for side, sign in (('R', 1.0), ('L', -1.0)):
        axis = SKELETON.hand(side)[1] * sign
        for finger in range(5):
            chain = [f'NPC {side} Finger{finger}{k} [{side}F{finger}{k}]' for k in range(3)]
            for k in (2, 1, 0):
                held = sum(shares.get(bone, 0.0) for bone in chain[k:])
                angle = np.radians((CURL if finger else THUMB)[k])
                off = points - SKELETON.spots[chain[k]]
                turned = off * np.cos(angle) + np.cross(axis, off) * np.sin(angle) + np.outer(off @ axis, axis) * (1 - np.cos(angle))
                points += (turned - off) * np.reshape(held, (-1, 1))
    return points


def boatman(raw: bytes) -> bytes:
    """The pack's oar and bones `raw` with Skyrim's skeleton on the bones."""
    data = read_nif(raw)
    root = data.roots[0]
    nodes = {}

    def walk(node):
        """Note every bone below `node`."""
        for child in node.children:
            if isinstance(child, NifFormat.NiNode):
                nodes[child.name.decode('latin1')] = child
                walk(child)

    walk(root)
    names = list(SKELETON.joints)
    bones = {name: nodes[name] for name in names}
    kept = [child for child in root.children if not is_borrowed(child)]
    added = []
    for shape, shares in unskinned(get_asset_bytes(BODY)):
        if lighting_of(shape) is None:
            continue
        points = points_of(shape)
        set_points(shape, placed(closed(points, shares)))
        held = np.zeros((len(points), len(names)))
        for bone, share in shares.items():
            held[:, names.index(own_bone(bone))] += share
        shape.name = (BORROWED + shape.name.decode('latin1')).encode()
        bare(shape)
        bind(shape, root, bones, Rig(SKELETON.joints, SKELETON.parents, lambda _points, held=held: held))
        added.append(shape)
    root.set_children(kept + added)
    return nif_bytes(data)


def bare(shape) -> None:
    """Light a shape of the raised skeleton as plain bone: no ghost's glow, no black corners."""
    shader = lighting_of(shape)
    shader.skyrim_shader_type = 0
    shader.shader_flags_1.slsf_1_own_emit = shader.shader_flags_2.slsf_2_glow_map = 0
    shape.data.has_vertex_colors = 1
    shape.data.vertex_colors.update_size()
    for color in shape.data.vertex_colors:
        color.r, color.g, color.b, color.a = (*IVORY, 1.0)
    shader.shader_flags_2.slsf_2_vertex_colors = 1


def is_borrowed(block) -> bool:
    """Whether a block of a performer's file is a shape of Skyrim's."""
    return bytes(getattr(block, 'name', b'') or b'').decode('latin1').startswith(BORROWED)


def without_borrowed(raw: bytes) -> bytes:
    """A finished performer's file as a pack may hold it."""
    data = read_nif(raw)
    if not any(is_borrowed(shape) for shape in shapes_of(data)):
        return raw
    data.roots[0].set_children([child for child in data.roots[0].children if not is_borrowed(child)])
    return nif_bytes(data)


@lru_cache(None)
def _finished(raw: bytes, name: str) -> bytes:
    """A performer's model with its body, if it is on bones; a prop may stand in several folders."""
    return boatman(raw) if name == 'bmana001' and b'NiSkinInstance' in raw else raw


def write_performers(folder: Path) -> list:
    """Finish every performer in the mod `folder`, the converted game or the overhaul: a remodeled boatman's body, each
    prop's graph and the graph's name; the paths written."""
    meshes, written = Path(folder) / 'meshes', []
    for rel in sorted(rel for name in PERFORMERS for rel in output_files.files_under(meshes, f'{chr(92)}{name.lower()}.nif')):
        path = meshes / rel.replace(chr(92), '/')
        data = read_nif(_finished(output_files.read_bytes(path), path.stem))
        clips = sequences(data.roots[0])
        add_animobject_bged(data, generate_animobject_project(str(meshes), rel, list(clips), frozenset(n for n, loops in clips.items() if not loops)))
        output_files.write_output(str(path), nif_bytes(data))
        written += [path, *(p for p in path.with_name(path.stem + GRAPH_FOLDER.strip('/')).rglob('*') if p.is_file())]
    print(f'  Props that play their animations: {len(written)} files')
    return [p.relative_to(folder).as_posix() for p in written]


def sequences(root) -> dict:
    """{clip name: whether it repeats} of a model's controller manager."""
    controller = root.controller
    while not isinstance(controller, NifFormat.NiControllerManager):
        controller = controller.next_controller
    return {s.name.decode('latin1'): s.cycle_type == CYCLE_LOOP for s in controller.controller_sequences}
