"""Redguard's ways between maps as Skyrim load doors.

Ported from TamrielMerge's RgPluginBuilder (BuildDoors, LoadDoorBase) and RgScripts (LabelOf), permission granted.
Redguard has no door records: a way out is a model-less script object whose script calls LoadWorld(map, marker,
facing), its door drawn as part of a building. One whose script waits for the use key (its ACTIVATE label) is a door
the player opens by that name: a pick slab fitted to the door's own faces (redguard_door_faces), or the object's
model where it has one. The rest are hidden doors their scripts open, on Redguard's own test of how near he is. Each
XTEL arrives at the destination's marker and names the trigger leading back.
See: docs/commentary/tes4_export_redguard.md#doors
"""

import io
import math
import re
from collections import Counter
from dataclasses import dataclass

from asset_convert.havok.creature_mesh import add_havok_bsx, box_shape, phantom_node
from asset_convert.nif.nif_flags import NIF_FLAGS
from asset_convert.nif.nifcore import NifFormat

from .record_types.common import escape_value
from .redguard_door_faces import DOOR_FACES, DOOR_SOUNDS, find_door
from .redguard_script import activate_labels, thing_named, title_case
from .redguard_world import PERSISTENT, place_point, ref_lines, site_point

#: Skyrim.esm's COCMarkerHeading: where the console's `coc` puts the player.
COC_MARKER = '00000032'
#: Named characters (TamrielMerge's People): their own map change by a scripted map is no door where they stand.
PEOPLE = frozenset((
    'AVIK', 'BASIL', 'BRENNAN', 'COYLE', 'CRENDAL', 'DRAM', 'DREEKIUS', 'ERASMO', 'FALICIA', 'FAVIS', 'GERRICK',
    'ISZARA', 'JAGANVIR', 'JFFER', 'JOTO', 'KOTARO', 'KRISAND', 'LAKENE', 'MAIKO', 'MARIAH', 'NGASTA', 'NIDAL',
    'PRISONER', 'PRNELL', 'RICHTON', 'ROLLO', 'SABAN', 'SIONA', 'TOBIAS', 'TRITHICK', 'URIK', 'VANDAR', 'YAELI',
    'YAELIISL', 'VILEKID'))
#: Not doors: people whose talk sends the player on, and Brennan's ship door, whose ship docks there only by script.
NOT_DOORS = frozenset(('BRENNAN', 'SABAN', 'YAELIISL', 'GUARDTN1', 'BOATMAN', 'BRENDOOR'))
#: The SOUP functions a walk-in trigger waits on before its LoadWorld: the player using it, or coming near it.
APPROACH_TESTS = ('ACTIVATE', 'PlayerDistance')
#: The box shape's convex shell (radius 1.0 at Oblivion's 7 units per havok unit) grows it this much each way.
SHELL = 7.0
#: Oblivion's NIF version and user versions: the meshes stage converts it, phantom and all.
OB_VERSION, OB_USER = 0x14000005, 11
#: Folder of the generated pick models under the asset root's meshes folder.
MODEL_DIR = 'redguard'
#: Redguard's facing units in a turn.
TURN = 2048
#: The arrival is lifted this far over its marker; a one-way door's hidden partner sinks this far under it.
ARRIVAL_LIFT = 8
ONE_WAY_DEPTH = 64
#: An arrival this close to the door it comes out of keeps Redguard's facing.
FACE_MIN = 32
#: TES4 DOOR flags of the one-way partner: hidden, minimal use.
ONE_WAY_FLAGS = 0x0C


@dataclass(frozen=True)
class Trigger:
    """A LoadWorld call: the scene and actor making it, where the actor stands, map id (None: a variable), marker, facing."""
    scene: str
    actor: str
    at: tuple
    world: object
    marker: int
    facing: int
    index: int
    model: str


@dataclass
class Door:
    """A placed load door: its trigger, REFR FormID and keys, destination scene and arrival."""
    trigger: Trigger
    form_id: str
    lines: list
    to: str
    arrival: tuple


def approached(library, scene: str) -> set:
    """The scene's scripts (upper case) testing the player's approach; their LoadWorld is a walk-in door.
    See: docs/commentary/tes4_export_redguard.md#doors"""
    tests = {library.function_id(name) for name in APPROACH_TESTS}
    return {call.actor.upper() for call in library.calls(scene) if call.function in tests}


def door_actors(library, scene: str) -> set:
    """The scene's scripts (upper case) whose walk-in LoadWorld becomes a load door: approached, not NOT_DOORS."""
    return approached(library, scene) - NOT_DOORS


def find_triggers(library, scenes) -> list:
    """Every scene object's walk-in LoadWorld with a constant marker, once per (scene, actor, map, marker),
    NOT_DOORS too."""
    load_world, seen, out = library.function_id('LoadWorld'), set(), []
    for scene in scenes:
        walk_in = approached(library, scene)
        objects = {}
        for index, item in enumerate(library.scene(scene).objects):
            objects.setdefault(item.script.upper(), (index, item))
        for call in library.calls(scene):
            index, item = objects.get(call.actor.upper(), (0, None))
            if call.function != load_world or len(call.args) < 3 or item is None or call.args[1] is None:
                continue
            key = (scene, call.actor.upper(), call.args[0], call.args[1])
            if (call.args[0] is None and key[1] in PEOPLE) or key in seen or key[1] not in walk_in:
                continue
            seen.add(key)
            out.append(Trigger(scene, call.actor, item.position, call.args[0], call.args[1], call.args[2] or 0,
                               index, item.model.split('.')[0]))
    return out


def renew_references(run) -> None:
    """Give each reference in `run.renewed` ({FormID: key}) the FormID of its key, and every line naming it that one.

    See: docs/commentary/tes4_export_redguard.md#new-script-properties
    """
    if not run.renewed:
        return
    ids = {old: run.form_id(key) for old, key in run.renewed.items()}
    named = re.compile('|'.join(ids))
    refs = run.out['REFR']
    for at, (fid, lines) in enumerate(refs):
        lines[:] = [named.sub(lambda m: ids[m[0]], line) for line in lines]
        refs[at] = (ids.get(fid, fid), lines)


class DoorExport:
    """The load doors of one run, each paired with its way back."""

    def __init__(self, run, sites: dict):
        """Doors for every scene in `sites` ({scene: Site})."""
        self.run, self.sites, self.library = run, sites, run.library
        self.one_way, self.bases = None, {}
        self.triggers = find_triggers(self.library, sites)
        run.load_doors, run.door_pictures, run.renewed = {}, {}, {}

    def scene_of_map(self, map_id: int):
        """The scene WORLD.INI gives a map id, or None."""
        entry = self.library.world_ini.maps.get(map_id)
        return entry.scene.upper() if entry else None

    def destination(self, t: Trigger):
        """The scene a trigger leads to; for a scripted map, the scene with most triggers (doors or not) into this one."""
        if t.world is not None:
            return self.scene_of_map(t.world)
        votes = Counter(o.scene for o in self.triggers if o.world is not None and o.scene != t.scene
                        and self.scene_of_map(o.world) == t.scene
                        and t.marker < len(self.library.scene(o.scene).markers))
        return votes.most_common(1)[0][0] if votes else None

    def run_all(self) -> tuple:
        """Place every door and link it; (linked, one-way, without a destination)."""
        triggers = [t for t in self.triggers if t.actor.upper() not in NOT_DOORS]
        doors = [d for d in map(self.place, triggers) if d]
        linked = sum(self.link(d, doors) for d in doors)
        self.coc_markers(doors)
        self.name_cells()
        return linked, len(doors) - linked, len(triggers) - len(doors)

    def coc_markers(self, doors: list) -> None:
        """A `coc` marker in every interior, where the first door into it lets the player in.

        See: docs/commentary/tes4_export_redguard.md#coc-markers
        """
        for scene, d in {d.to: d for d in reversed(doors) if not self.sites[d.to].world}.items():
            keys = dict(line.split('=', 1) for line in d.lines if line.startswith('XTEL.'))
            self.run.out['REFR'].append((self.run.form_id(f'coc:{scene}'), [
                f'NAME.Final={COC_MARKER}', f'ParentCELL={self.sites[scene].cell_at(d.arrival)}', f'RecordFlags={PERSISTENT}',
                *(f'{axis}={keys["XTEL." + axis]}' for axis in ('PosX', 'PosY', 'PosZ', 'RotX', 'RotY', 'RotZ'))]))

    def place(self, t: Trigger):
        """A trigger's load door where its actor stands, or None without a destination."""
        to = self.destination(t)
        if to not in self.sites or t.marker >= len(self.library.scene(to).markers) or (to == t.scene and t.world is None):
            return None
        label = thing_named(activate_labels(self.library, t.scene, t.actor))
        if label and t.model and (t.scene.upper(), t.actor.upper()) not in DOOR_FACES:
            form_id, lines = self._own_ref(t, label)
        else:
            form_id, lines = self._new_ref(t, label)
        lines.append(f'RecordFlags={PERSISTENT}')
        self.run.load_doors[(t.scene, t.actor.upper())] = (form_id, bool(label))
        arrival = place_point(self.library.scene(to).markers[t.marker], self.sites[to])
        return Door(t, form_id, lines, to, arrival)

    def _new_ref(self, t: Trigger, label) -> tuple:
        """A model-less trigger's door: a pick slab on its door's faces with a label, else a hidden one its script opens.

        See: docs/commentary/tes4_export_redguard.md#walk-in-doors
        """
        form_id = self.run.form_id(f'door:{t.scene}:{t.actor}:{t.world}:{t.marker}')
        shape = label and find_door(self.library, t.scene, t.actor, t.at)
        lines = ref_lines(self.hidden_door(), self.sites[t.scene], t.at)
        if shape:
            self.run.door_pictures[(t.scene, t.actor.upper())] = shape.picture
            pos = site_point(shape.center, self.sites[t.scene])
            lines[:5] = [f'NAME={self.slab_door(t, label, shape)}', f'ParentCELL={self.sites[t.scene].cell_at(pos)}',
                         f'PosX={pos[0]}', f'PosY={pos[1]}', f'PosZ={pos[2]}']
        self.run.out['REFR'].append((form_id, lines))
        return form_id, lines

    def _own_ref(self, t: Trigger, label: str) -> tuple:
        """A trigger object drawn with a model: its own placed reference, its STAT turned into a DOOR."""
        form_id = self.run.form_id(f'{t.scene}:mpob:{t.index}')
        lines = next(lines for fid, lines in self.run.out['REFR'] if fid == form_id)
        stat = lines[0].split('=', 1)[1]
        model = next(k for fid, keys in self.run.out['STAT'] if fid == stat for k in keys if k.startswith('Model.'))
        lines[0] = f'NAME={self.door_base(f"door-base:{stat}:{label}", label, model)}'
        drawn = (f'{face.bank}/{face.image}' for face in self.library.model(t.scene, t.model).faces if not face.solid)
        self.run.door_pictures[(t.scene, t.actor.upper())] = next((p for p in drawn if p in DOOR_SOUNDS), '')
        return form_id, lines

    def name_cells(self) -> None:
        """Each interior's FULL: the place its ways in ENTER most often, else the place its ways out EXIT.

        See: docs/commentary/tes4_export_redguard.md#cell-names
        """
        votes = {}
        for t in self.triggers:
            for verb, _, place in (text.partition(' ') for text in activate_labels(self.library, t.scene, t.actor)):
                scene = self.destination(t) if verb == 'ENTER' else t.scene if verb == 'EXIT' else None
                if scene in self.sites and place:
                    votes.setdefault(scene, Counter())[(verb == 'ENTER', place)] += 1
        cells = dict(self.run.out['CELL'])
        for scene, counts in votes.items():
            lines = cells.get(self.sites[scene].cell_at((0.0, 0.0, 0.0)), [])
            full = next((i for i, line in enumerate(lines) if line.startswith('FULL=')), None)
            if full is not None:
                (_, place), _ = max(counts.items(), key=lambda item: (item[0][0], item[1]))
                lines[full] = f'FULL={escape_value(title_case(place))}'

    def slab_door(self, t: Trigger, label: str, shape) -> str:
        """The DOOR opened by `label` at one door: a pick slab fitted to its faces, with nothing drawn."""
        rel = self.run.write_mesh(f'{MODEL_DIR}\\{t.scene}_{t.actor}.nif'.lower(), slab_nif(shape))
        model = f'Model.MODL={escape_value(rel)}'
        return self.door_base(f'door-base:{t.scene}:{t.actor}', label, model)

    def door_base(self, key: str, name: str, model: str) -> str:
        """A DOOR named `name` with a `Model.` key line, made once per key."""
        if key not in self.bases:
            form_id = self.run.form_id(key)
            edid = 'RGDoor' + ''.join(ch for ch in name.title() if ch.isalnum()) + str(len(self.bases))
            self.run.out['DOOR'].append((form_id, [f'EditorID={edid}', 'FNAM.Flags=0', f'FULL={escape_value(name)}',
                                                   model]))
            self.bases[key] = form_id
        return self.bases[key]

    def link(self, d: Door, doors: list) -> bool:
        """XTEL to the way back arriving nearest this door, else to a hidden partner; True if linked."""
        here = place_point(d.trigger.at, self.sites[d.trigger.scene])
        back = min((o for o in doors if o.to == d.trigger.scene and o.trigger.scene == d.to),
                   key=lambda o: math.dist(o.arrival, here), default=None)
        partner = back.form_id if back else self._one_way_partner(d, here)
        d.lines += xtel_lines(partner, d.arrival, ARRIVAL_LIFT, arrival_facing(d, back, self.sites))
        return back is not None

    def hidden_door(self) -> str:
        """The DOOR nothing shows of."""
        if self.one_way is None:
            self.one_way = self.run.form_id('door-base:one-way')
            self.run.out['DOOR'].append((self.one_way, ['EditorID=RGOneWayBack', f'FNAM.Flags={ONE_WAY_FLAGS}']))
        return self.one_way

    def _one_way_partner(self, d: Door, here: tuple) -> str:
        """A one-way way in's hidden partner under its arrival, leading back to it; no lock: both ends would share it."""
        x, y, z = d.arrival
        site = self.sites[d.to]
        form_id = self.run.form_id(f'door-back:{d.form_id}')
        lines = [f'NAME={self.hidden_door()}', f'ParentCELL={site.cell_at(d.arrival)}', f'PosX={x}', f'PosY={y}',
                 f'PosZ={z - ONE_WAY_DEPTH}', 'RotX=0.0', 'RotY=0.0', 'RotZ=0.0', f'RecordFlags={PERSISTENT}',
                 *xtel_lines(d.form_id, here, 0, 0.0)]
        self.run.out['REFR'].append((form_id, lines))
        return form_id


def arrival_facing(d: Door, back, sites: dict) -> float:
    """Skyrim Z facing on arrival: away from the door the player comes out of, else Redguard's own facing.

    Redguard's LoadWorld facing matches that only for 0 and 1024; 512, 1712 and 1724 point elsewhere.
    See: docs/commentary/tes4_export_redguard.md#doors
    """
    if back is not None:
        out = place_point(back.trigger.at, sites[back.trigger.scene])
        dx, dy = d.arrival[0] - out[0], d.arrival[1] - out[1]
        if dx * dx + dy * dy >= FACE_MIN * FACE_MIN:
            return math.atan2(dx, dy)
    return d.trigger.facing * 2 * math.pi / TURN


def xtel_lines(door: str, at: tuple, lift: float, facing: float) -> list:
    """XTEL keys: the partner door, arrival point (lifted) and facing."""
    return [f'XTEL.Door={door}', f'XTEL.PosX={at[0]}', f'XTEL.PosY={at[1]}', f'XTEL.PosZ={at[2] + lift}',
            'XTEL.RotX=0.0', 'XTEL.RotY=0.0', f'XTEL.RotZ={facing}']


def slab_nif(shape, center=(0.0, 0.0, 0.0)) -> bytes:
    """An Oblivion-version NIF of one layer-15 phantom box on a shape's rectangle, `center` off the reference's origin."""
    root = NifFormat.NiNode()
    root.name = b'loaddoor'
    root.flags = NIF_FLAGS
    half = (max(shape.half[0] - SHELL, 1.0), shape.through - SHELL, max(shape.half[1] - SHELL, 1.0))
    root.num_children = 1
    root.children.update_size()
    root.children[0] = phantom_node(b'Door', box_shape(half, center, shape.axes))
    add_havok_bsx(root)
    data = NifFormat.Data(version=OB_VERSION, user_version=OB_USER, user_version_2=OB_USER)
    data.roots = [root]
    buffer = io.BytesIO()
    data.write(buffer)
    return buffer.getvalue()


def export_doors(run, sites: dict) -> None:
    """Write every load door between the scenes in `sites`, and report the counts."""
    linked, one_way, lost = DoorExport(run, sites).run_all()
    print(f'[Redguard] load doors: {linked} linked, {one_way} one-way, {lost} without a destination')
