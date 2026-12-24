"""What a cooked Oblivion Remastered blueprint puts together: its mesh components, and how a container's parts open.

See: docs/commentary/asset_convert_remaster.md#blueprints
"""
import struct
from dataclasses import dataclass, field

from asset_convert.remaster.package import Package, unversioned

#: Unreal's property numbers of a static mesh component: mesh, materials, physics body, place, rotation, scale.
MESH, MATERIALS, BODY, PLACE, ROTATION, SCALE = 4, 33, 127, 151, 152, 153
#: Those of a construction node: its class, the component it makes, and the name of the one it hangs on.
NODE_CLASS, NODE_TEMPLATE, NODE_PARENT = 0, 1, 4
#: What a blueprint's component is called in its package, after the component's own name.
TEMPLATE = '_GEN_VARIABLE'
#: Bytes of a saved class field after its type, name and flags, and of what only some types add.
FIELD_COMMON, FIELD_EXTRA = 27, {'StructProperty': 4, 'ObjectProperty': 4, 'BoolProperty': 6, 'DoubleProperty': 0, 'IntProperty': 0}
#: The field that holds a class's own running state, saved as an empty structure of two bytes.
FRAME = 'UberGraphFrame'
#: A blueprint's first mesh component, a container's body.
MAIN = 'StaticMeshComponent'
#: How each kind of container opens: {its fields for a part's open pose: (the part, 'turn' or 'move', phase)}.
MOTIONS = {
    '1rotation': {'Target Rotation': ('Lid1', 'turn', 'after')},
    '1rotationinclude1rotation': {'Target Rotation Lid2': ('Lid2', 'turn', 'before'),
                                  'Target Rotation Lid1': ('Lid1', 'turn', 'after')},
    '1rotationtranslation': {'Target Rotation 1': ('Lid1', 'turn', 'after'), 'Target Location 1': ('Lid1', 'move', 'after')},
    '1translation': {'Target Location 1': ('Lid1', 'move', 'after')},
    '2rotation': {'Target Rotation 1': ('Lid1', 'turn', 'before'), 'Target Rotation 2': ('Lid2', 'turn', 'after')},
    '2translation': {'Target Location 1': ('Lid1', 'move', 'before'), 'Target Location 2': ('Lid2', 'move', 'after')},
    '3translation': {'Target Location 1': ('Lid1', 'move', 'before'), 'Target Location 2': ('Lid2', 'move', 'after'),
                     'Target Location 3': ('Lid3', 'move', '3rd')},
}


# ----------------------------------------------------------------------------
#  Mesh components
# ----------------------------------------------------------------------------

@dataclass
class Component:
    """One mesh of a blueprint: its materials where not the mesh's own, its place and (pitch, yaw, roll) on `parent`."""

    name: str
    mesh: str
    materials: list = field(default_factory=list)
    place: tuple = (0.0, 0.0, 0.0)
    rotation: tuple = (0.0, 0.0, 0.0)
    parent: str = ''


@dataclass
class Opening:
    """Where a container's part `component` goes: its open place and rotation, None where that stays, in `phase`."""

    component: str
    phase: str
    place: tuple = None
    rotation: tuple = None


def components(package: Package) -> dict:
    """{name: Component} of the mesh components the blueprint `package` saves itself; raises ValueError on one it cannot
    place."""
    out = {}
    for number, (title, *_) in enumerate(package.exports):
        name = title.removesuffix(TEMPLATE)
        if title == MAIN or title.endswith(TEMPLATE):
            body = package.export(number)
            found, zero, at = unversioned(body, 0)
            if MESH in found and MESH not in zero:
                out[name] = _component(package, name, body, [n for n in found if n not in zero], at)
    for child, parent in _attached(package).items():
        if child in out:
            out[child].parent = parent
    return out


def _component(package: Package, name: str, body: bytes, saved: list, at: int) -> Component:
    """The component `name` with the properties `saved` from offset `at`."""
    part = Component(name, '')
    needed = [n for n in saved if n in (MESH, MATERIALS, PLACE, ROTATION, SCALE)]
    for number in saved:
        if number > needed[-1]:
            break
        if number == MESH:
            part.mesh, at = package.imported(struct.unpack_from('<i', body, at)[0]), at + 4
        elif number == MATERIALS:
            count = struct.unpack_from('<i', body, at)[0]
            part.materials = [package.imported(n) for n in struct.unpack_from(f'<{count}i', body, at + 4)]
            at += 4 + 4 * count
        elif number in (PLACE, ROTATION):
            setattr(part, 'place' if number == PLACE else 'rotation', struct.unpack_from('<3d', body, at))
            at += 24
        else:
            raise ValueError('a part is placed in a way not read')
    return part


def _attached(package: Package) -> dict:
    """{component: the component it hangs on} of the construction nodes that name one."""
    out = {}
    for number, (title, *_) in enumerate(package.exports):
        if title.startswith('SCS_Node'):
            body = package.export(number)
            found, zero, at = unversioned(body, 0)
            if {NODE_CLASS, NODE_TEMPLATE, NODE_PARENT} <= set(found) - zero:
                template, parent = struct.unpack_from('<2i', body, at + 4)
                out[package.exports[template - 1][0].removesuffix(TEMPLATE)] = package.names[parent]
    return out


def _fields(package: Package) -> list:
    """[(name, type)] of the fields the blueprint class in `package` adds to its parent's, in saved order."""
    number = next(i for i, e in enumerate(package.exports) if e[0].endswith('_C') and not e[0].startswith('Default__'))
    body = package.export(number)
    parent = next(-i - 1 for i, (name, outer) in enumerate(package.imports)
                  if name.endswith('_C') and not name.startswith('Default__') and name.lower() == _parent_class(package))
    at = body.index(struct.pack('<i', parent)) + 4
    at += 4 + 4 * struct.unpack_from('<i', body, at)[0]
    count, at = struct.unpack_from('<i', body, at)[0], at + 4
    out = []
    for _ in range(count):
        kind, name = (package.names[n] for n in struct.unpack_from('<i4xi4x', body, at))
        if kind not in FIELD_EXTRA:
            raise ValueError(f'a {kind} field')
        out.append((name, kind))
        at += 20 + FIELD_COMMON + FIELD_EXTRA[kind]
    return out


def _parent_class(package: Package) -> str:
    """The class, in lower case, whose default object the blueprint's own is made from: the most derived one named."""
    named = [n.lower().removeprefix('default__') for n, _ in package.imports if n.lower().startswith('default__bp_vchest')]
    return max(named, key=len)


# ----------------------------------------------------------------------------
#  Containers
# ----------------------------------------------------------------------------

def openings(chain: list) -> dict:
    """{component: Opening} of the container whose blueprint, its kind and the common chest are the packages `chain`."""
    kind = chain[1].title.rsplit('_', 1)[-1]
    fields = [_fields(package) for package in chain[:2]]
    poses = {**_defaults(chain[1], fields[1]), **_defaults(chain[0], fields[0] + fields[1])}
    out = {}
    for name, (component, way, phase) in MOTIONS[kind].items():
        if name in poses:
            part = out.setdefault(component, Opening(component, phase))
            setattr(part, 'rotation' if way == 'turn' else 'place', poses[name])
    return out


def attachments(chain: list) -> dict:
    """{component: the component it hangs on} over a blueprint and those it descends from, `chain`, youngest first."""
    out = {}
    for package in reversed(chain):
        out |= _attached(package)
    return out


def _defaults(package: Package, fields: list) -> dict:
    """{field: its value} of the open poses the class in `package` saves, its own and inherited `fields` in order."""
    number = next(i for i, e in enumerate(package.exports) if e[0].startswith('Default__'))
    body = package.export(number)
    found, zero, at = unversioned(body, 0)
    out = {}
    for name, kind in (fields[n] for n in found if n < len(fields) and n not in zero):
        if kind == 'StructProperty' and name != FRAME:
            out[name] = struct.unpack_from('<3d', body, at)
        elif name != FRAME and kind != 'ObjectProperty':
            raise ValueError(f'a {kind} default')
        at += 2 if name == FRAME else 24 if kind == 'StructProperty' else 4
    zeros = {fields[n][0]: (0.0, 0.0, 0.0) for n in zero if n < len(fields) and fields[n][1] == 'StructProperty'}
    return out | {name: value for name, value in zeros.items() if name != FRAME}
