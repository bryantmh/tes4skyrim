"""The faces of a building model that draw a door, found from the door trigger standing in them.

Redguard draws most doors as faces of the building: a door picture between two jamb faces, the trigger object a few
units off its plane and inside its outline. A door is the vertical face the trigger projects into, nearest its plane,
with the touching faces in that plane that carry the same picture (both leaves of a double door). Where that finds a
jamb, a knocker or a wall, DOOR_FACES names the door's face, each checked by eye on a render of the source scene.
See: docs/commentary/tes4_export_redguard.md#doors
"""

import math
from dataclasses import dataclass

import numpy as np

from .redguard_scene import skyrim_matrix, to_skyrim_dir, to_skyrim_point, transform

#: (scene, trigger script): (model, face indices) of a door the search misses; angled leaves are listed each.
DOOR_FACES = {
    ('BRENNANS', 'EXTBREN'): ('BOATINT', (250,)),
    ('CATACOMB', 'EXTCATA2'): ('CC#84', (0,)),
    ('OBSERVE', 'EXTOBSRV'): ('OB_INT01', (9,)),
    ('NECRTOWR', 'NC_VILED'): ('NCTOWR00', (18,)),
    ('ISLAND', 'ENTROLL1'): ('TSBLG04', (69,)),
    ('ISLAND', 'ENTSTOR1'): ('HBBLG04', (118,)),
    ('ISLAND', 'ENTSMUG1'): ('TSBLG11', (47,)),
    ('ISLAND', 'ENTGERR1'): ('MKBLG3A', (168,)),
    ('ISLAND', 'ENTCATA1'): ('CCGRATE', (40,)),
    ('EXTPALAC', 'ENTPAL7'): ('PEKINGBT', (43,)),
    ('ISLAND', 'ENTOBSRV'): ('OB_EXT01', (5, 6)),
}
#: Redguard's effect at nearly every door: a wooden one.
DOOR_EFFECT = 35
#: A door's sound by its picture: Redguard's effect (17 is stone), or Skyrim's ITMClothingUp and DRSDwemerSmall01Open.
DOOR_SOUNDS = {'133/3': 35, '133/7': 35, '133/4': 'Skyrim:000334A8', '191/0': 17, '27/0': 'Skyrim:0004BE99'}
#: Models whose origin lies farther than this from the trigger are not searched.
SEARCH = 4000
#: The trigger stands at most this far off the door's plane, and projects at most this far outside its outline.
PLANE_REACH = 64
OUTLINE_MARGIN = 16
#: A face is vertical when its normal's up part is under this.
VERTICAL = 0.3
#: Faces within this of one plane and sharing a corner within this are one door.
SAME_PLANE = 2.0
#: Candidates within this of the nearest plane are compared by size.
PLANE_TIE = 16
#: A pick slab's half thickness through the door, shell included: it stands out on both sides of the face.
SLAB_HALF = 10.0
#: A used spot's face: half sizes at least a door's, or at least a small thing's with its center this near the spot.
DOOR_HALF, THING_HALF, THING_REACH = (30, 160), (12, 64), 40
#: A used spot with no such face is a box of this half size round it.
SPOT_HALF = 40.0
#: A spot hangs over a pit when the floor is more than a man's height under it and walls stand round it this near.
MAN_HEIGHT, PIT_WALL = 128.0, 400.0


@dataclass
class Face:
    """One placed model face in Skyrim space (scene coordinates): corners, picture, model name and face index."""
    corners: list
    picture: str
    model: str
    index: int

    @property
    def normal(self) -> np.ndarray:
        """The face's unit normal (zero for a degenerate face)."""
        ax, ay, az = (self.corners[1] - self.corners[0]).tolist()
        bx, by, bz = (self.corners[2] - self.corners[0]).tolist()
        n = np.array((ay * bz - az * by, az * bx - ax * bz, ax * by - ay * bx))
        length = math.sqrt(n.dot(n))
        return n / length if length else n


@dataclass
class DoorShape:
    """A door's rectangle: center, unit axes (across, through, up), half width and height, and half thickness."""
    center: tuple
    axes: tuple
    half: tuple
    picture: str
    through: float = SLAB_HALF


def scene_faces(library, scene: str, point, hidden: str = '') -> list:
    """Every face of the models placed within SEARCH of `point`, but for the model `hidden`, which is not drawn."""
    out = []
    for item in library.scene(scene).statics + library.scene(scene).objects:
        name, origin = item.model.split('.')[0], np.array(to_skyrim_point(item.position))
        model = name and name.strip().upper() != hidden and math.dist(origin[:2], point[:2]) <= SEARCH and library.model(scene, name)
        if not model:
            continue
        m = skyrim_matrix(item.rotation)
        pts = [np.array(transform(to_skyrim_dir(v), m)) + origin for v in model.vertices]
        out.extend(Face([pts[i] for i in face.vertices], 'solid' if face.solid else f'{face.bank}/{face.image}',
                        name.upper(), index)
                   for index, face in enumerate(model.faces) if len(face.vertices) >= 3)
    return out


def plane_axes(normal) -> tuple:
    """Across and up axes of a plane: across level, up within the plane (any slope; a floor's up is north)."""
    if abs(normal[2]) > 0.99:
        return np.array([1.0, 0.0, 0.0]), np.cross(normal, [1.0, 0.0, 0.0])
    across = np.cross([0.0, 0.0, 1.0], normal)
    across /= np.linalg.norm(across)
    return across, np.cross(normal, across)


def _extent(points, normal) -> tuple:
    """(min across, max across, min up, max up) of points in a plane's axes."""
    across, up = plane_axes(normal)
    us, vs = [p @ across for p in points], [p @ up for p in points]
    return min(us), max(us), min(vs), max(vs)


def _searched(point, faces: list):
    """The face a trigger at `point` stands in: vertical, it projects inside, nearest the plane, then smallest."""
    candidates = []
    for face in faces:
        normal = face.normal
        distance = abs((point - face.corners[0]) @ normal)
        if abs(normal[2]) >= VERTICAL or distance > PLANE_REACH:
            continue
        u0, u1, v0, v1 = _extent(face.corners, normal)
        across, up = plane_axes(normal)
        u, v = point @ across, point @ up
        if u0 - OUTLINE_MARGIN <= u <= u1 + OUTLINE_MARGIN and v0 - OUTLINE_MARGIN <= v <= v1 + OUTLINE_MARGIN:
            candidates.append((distance, (u1 - u0) * (v1 - v0), face))
    if not candidates:
        return None
    nearest = min(c[0] for c in candidates)
    return min((c for c in candidates if c[0] <= nearest + PLANE_TIE), key=lambda c: c[1])[2]


def find_door(library, scene: str, actor: str, position: tuple, hidden: str = ''):
    """The DoorShape of the door a trigger stands in (DOOR_FACES first), or None when it stands in none; no face of the
    model `hidden`, which is not drawn."""
    point = np.array(to_skyrim_point(position), float)
    faces = scene_faces(library, scene, point, hidden)
    named = DOOR_FACES.get((scene.upper(), actor.upper()))
    if named:
        leaves = [f for f in faces if f.model == named[0] and f.index in named[1]]
        return _shape([c for f in leaves for c in _grow(f, faces)], leaves)
    face = _searched(point, faces)
    return None if face is None else _shape(_grow(face, faces), [face])


def door_sound(picture: str, effects: set):
    """A door's sound by its `picture`, None where its script's `effects` have it.

    See: docs/commentary/tes4_export_redguard.md#door-sounds
    """
    sound = DOOR_SOUNDS.get(picture)
    return None if effects - {DOOR_EFFECT} or sound in effects else sound


def find_spot(library, scene: str, actor: str, position: tuple, hidden: str = '') -> DoorShape:
    """What the player uses at a model-less spot, or one whose own model `hidden` is not drawn: the face it stands at,
    else a box round it.

    See: docs/commentary/tes4_export_redguard.md#used-spots
    """
    shape, point = find_door(library, scene, actor, position, hidden), to_skyrim_point(position)
    if shape:
        low, high = min(shape.half), max(shape.half)
        near = math.dist(shape.center, point) <= THING_REACH
        if any(least <= low and high <= most for least, most in (DOOR_HALF,) + ((THING_HALF,) if near else ())):
            return shape
    axes = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
    faces = scene_faces(library, scene, point, hidden) if hidden else []
    across, along = _hollow(np.array(point, float), faces)
    return DoorShape(tuple(point), axes, (across, SPOT_HALF), '', along)


def _hollow(point, faces: list) -> tuple:
    """Half the width and depth of the box round a spot that is not drawn: in the air over a pit, out to the pit's walls,
    as nobody reaches its middle from the rim; SPOT_HALF anywhere else."""
    ways = np.array([[0, 0, -1], [1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0]], float)
    down, *walls = (min((_hit(point, way, f) for f in faces), default=math.inf) for way in ways)
    if down <= MAN_HEIGHT or max(walls) > PIT_WALL:
        return SPOT_HALF, SPOT_HALF
    return max(SPOT_HALF, *walls[:2]), max(SPOT_HALF, *walls[2:])


def _hit(point, way, face: Face) -> float:
    """How far from `point` along the unit vector `way` a face is met; infinite when it is not."""
    normal = face.normal
    slope = float(way @ normal)
    away = float((face.corners[0] - point) @ normal) / slope if abs(slope) > 1e-6 else -1.0
    if away <= 0.0:
        return math.inf
    at, corners = point + away * way, face.corners
    turns = [np.cross(b - a, at - a) @ normal for a, b in zip(corners, corners[1:] + corners[:1])]
    return away if min(turns) >= -1e-6 or max(turns) <= 1e-6 else math.inf


def _grow(face: Face, faces: list) -> list:
    """The corners of a face and of every face touching it in its plane with the same picture."""
    normal, door, used, grown = face.normal, list(face.corners), {id(face)}, True
    while grown:
        grown = False
        for other in faces:
            if id(other) in used or other.picture != face.picture or abs(abs(other.normal @ normal) - 1) > 1e-3:
                continue
            if abs((other.corners[0] - face.corners[0]) @ normal) <= SAME_PLANE and \
                    min(np.linalg.norm(a - b) for a in other.corners for b in door) <= SAME_PLANE:
                door.extend(other.corners)
                used.add(id(other))
                grown = True
    return door


def _shape(points: list, leaves: list) -> DoorShape:
    """The rectangle a door's corners span in its leaves' mean plane."""
    normal = sum(f.normal * np.sign(f.normal @ leaves[0].normal or 1) for f in leaves)
    normal = normal / np.linalg.norm(normal)
    across, up = plane_axes(normal)
    u0, u1, v0, v1 = _extent(points, normal)
    depth = float(np.mean([p @ normal for p in points]))
    center = across * (u0 + u1) / 2 + up * (v0 + v1) / 2 + normal * depth
    return DoorShape(tuple(center), (tuple(across), tuple(normal), tuple(up)), ((u1 - u0) / 2, (v1 - v0) / 2),
                     leaves[0].picture)
