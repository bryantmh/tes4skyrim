"""Attaching Redguard's translated scripts (redguard_scripts) to what stands for their objects in Skyrim.

Ported from TamrielMerge's RgScripts.cs (AttachScripts, Entry, the carriers), permission granted. People carry
their own script on their reference; a scripted prop becomes an activator of its model named by the label its script
activates by; every other scripted object carries its script on a marker where it stood. The scripts share the
quest RGScripts (TMRgState): Redguard's flags (the dialogue's globals, by index), the items (by ITEM.INI index), the
lines the scripts speak (an actor's own voiced topic, else the recording as a sound) and the idles for Redguard's
animation groups. Each carrier's properties are written as `Papyrus.*` keys, which the import turns into VMAD.
See: docs/commentary/tes4_export_redguard.md#script-attachment
"""

import math
import re
from collections import Counter

from script_convert.constants import FORCE_GREET_QUEST
from tes5_import.base.obstacles import LEADS_NOWHERE, REMOVES_ITSELF
from tes5_import.base.owned_records import CHARGEN_REQUEST_GLOBAL
from tes5_import.base.text_reader import GENERATED_PREFIX

from .record_types.common import escape_value
from .record_types.morrowind_bark_conditions import ctda
from .redguard_actors import CYRUS
from .redguard_acts import ACTS, held, met
from .redguard_ambience import Ambience, sounding
from .redguard_arrivals import arrival_point
from .redguard_casts import SUMMONS, write_casts
from .redguard_chests import CHESTS, KEY_LOCK, REPLACED
from .redguard_clutter import TAKEN
from .redguard_creatures import manners, speaks
from .redguard_dialogue import GET_IS_ID, pick_global, place_name, sanitize
from .redguard_door_faces import door_sound, find_spot
from .redguard_doors import MODEL_DIR, slab_nif
from .redguard_footprint import floors, footprint, heights, lies_over, seen_from_above
from .redguard_gremlin import write_gremlin
from .redguard_groups import IDLE, PERFORMING
from .redguard_lighting import TORCH_SCRIPT
from .redguard_menus import Menus
from .redguard_movement import MOVEMENT_QUEST
from .redguard_papyrus import LANDED, TABLE
from .redguard_pictures import write_pictures
from .redguard_scene import to_skyrim_point
from .redguard_sealed import never_opens
from .redguard_slaves import slave_properties, slave_scripts
from .redguard_script import TELLS_BLOWS, activate_labels, papyrus_lines, tag_string, thing_named
from .redguard_sounds import SoundWriter
from .redguard_soup import AssignStmt, CallStmt
from .redguard_seats import SEATED
from .redguard_world import PERSISTENT, make_persistent, place_point, ref_lines

SCRIPTS_QUEST, STATE_SCRIPT = 'RGScripts', 'TMRgState'
#: The quest a new game starts and the marker it starts at (TESGameSelect names both by FormID).
START_QUEST, START_MARKER = 'RGStart', 'RGStartMarker'
#: The list of what Cyrus starts in, and what of Skyrim's that is without the visual overhaul.
START_CLOTHES, CYRUS_WEARS = 'RGStartClothes', ('ClothesBarKeeper', 'ClothesBarKeeperShoes')
#: The global TESGameSelect sets for a new character.
NEW_CHARACTER = 'RGNewCharacter'
#: ITEM.INI indexes the player can't drop or sell: Orc's Blood, plain and mixed, which has no second source.
KEPT_ITEMS = (19, 20)
#: TES4 QUST DATA.Flags: start game enabled.
START_GAME_ENABLED = 0x01
#: TES4 marker bases the import maps to Skyrim's XMarker and XMarkerHeading.
XMARKER, XMARKER_HEADING = '0000003B', '00000034'
#: Calls that only steer the script: a program of nothing else has nothing for Skyrim to do.
CONTROL_ONLY = frozenset(('if', 'goto', 'end', 'gosub', 'return', 'endint', 'pause', 'Wait', 'WaitOnTasks',
                          'WaitNonMulti'))
#: Scripts acting on Cyrus rather than on their own object.
PLAYER_SCRIPTS = ('COMMON',)
#: Starting attributes the engine reads (panic group, camera target height and the like); the sync group's.
ATTR_INIT, SYNC_ATTR = (44, 47, 48, 49), 29
#: A read of a global flag in a translated script, and a write.
FLAG_READ = re.compile(r'\bFlag\((\d+)\)')
FLAG_WRITE = re.compile(r'\b(?:SetFlag|ModFlag|S_SetGlobalFlag)\((\d+)')
#: attr_health, attr_combat, attr_weapon, attr_hit_sound and attr_v_weapon (all that hurts it), for blows.
HEALTH, COMBAT, WEAPON, HIT_SOUND, ONLY_WEAPON = STRUCK_ATTRS = (3, 14, 23, 86, 102)
#: A script light's color (TamrielMerge's), radius limits, the intensity of fade 1 and the fade limits.
SCRIPT_LIGHT_RGB, RADIUS_LIMITS, LIGHT_INTENSITY, FADE_LIMITS = (0xFF, 0xD0, 0x90), (64, 2048), 56, (0.25, 2.5)
#: TES4 LIGH DATA.Flags: flicker; REFR record flag: initially disabled.
FLICKER, INITIALLY_DISABLED = 0x08, 0x800
#: Use scripts that only change health, armor or strength, as Skyrim effects: (code, actor value, magnitude, seconds).
STANDARD_USES = {'IHEALTH': ('REHE', -1, 15, 0), 'IIRONSK': ('SHLD', -1, 50, 89), 'ISTRENTH': ('FOSK', 14, 100, 89)}
#: Where the line recordings go, under `sound\`.
SOUND_FOLDER = 'fx\\rg\\lines\\'
#: TES4 SNDX.Flags: 2D (heard where the player is).
SOUND_2D = 0x40
#: Redguard's angles: 2048 to a turn.
TURN = 2048
#: The facing RGFX.EXE's new game passes to LoadMap(0, 0, 0x400). See: docs/commentary/tes4_export_redguard.md#new-game
START_FACING = 1024
#: How far a person's line carries, in units: past the reach of Skyrim's voices.
EARSHOT = 3072
#: SOUP functions that test the model itself against the player.
OUTLINE_FUNCTIONS = {'PlayerStand', 'PlayerCollide', 'PlayerCollideStatic'}
#: The script functions that take an object somewhere, with whoever stands on it.
MOVE_FUNCTIONS = {'MoveByAxis', 'MoveAlongAxis', 'MoveForward', 'MoveObjectAxis', 'MoveToLocation', 'MoveNodeMarker', 'MoveMarker', 'Offset'}
MARKER_FUNCTIONS = ('MoveMarker', 'MoveNodeMarker', 'AtNodeMarker')
#: SOUP functions that move or turn the object they run on.
MOVERS = ('MoveByAxis', 'MoveAlongAxis', 'MoveObjectAxis', 'MoveForward', 'MoveBackward', 'MoveLeft', 'MoveRight',
          'MoveToLocation', 'WanderToLocation', 'MoveMarker', 'MoveNodeMarker', 'MoveNodeLocation', 'RotateByAxis',
          'RotateToAxis', 'ResetPosition', 'ResetRotation', 'ReloadRotation', 'SetObjectLocation')


# ----------------------------------------------------------------------------
# The run's attachment
# ----------------------------------------------------------------------------

def skyrim(name: str) -> str:
    """A Skyrim.esm form by EditorID, as an export value (`Skyrim:<hex>`)."""
    return f'Skyrim:{TABLE["skyrim_forms"][name]}'


class Attach:
    """The carriers of every scene's scripts and the records shared between them."""

    def __init__(self, scripts):
        """`scripts`: redguard_scripts.Scripts after every scene is translated."""
        self.s, self.run = scripts, scripts.run
        self.quest = self.run.form_id(f'qust:{SCRIPTS_QUEST}')
        self.refs = {fid: lines for sig in ('REFR', 'ACHR') for fid, lines in self.run.out[sig]}
        self.stats = dict(self.run.out['STAT'])
        self.carriers, self.activators, self.places, self.marker_lists = {}, {}, {}, {}
        self.shell_list = self.line_list = ''
        self.counts = Counter()
        self.acted, self.line_topics, self.replaced, self.slaves, self.movers = {}, {}, {}, {}, {}
        self.menus = Menus(self.run, scripts.dialogue, scripts.items)
        self.sounds = SoundWriter(self.run, self.form_list)

    def persistent(self, fid: str) -> str:
        """Make a reference persistent (scripts point at it); its FormID."""
        make_persistent(self.refs[fid])
        return fid

    def new_ref(self, key: str, base: str, cell: str, at: tuple, angle: float = 0.0) -> str:
        """A persistent marker reference; its FormID."""
        fid = self.run.form_id(key)
        lines = [f'NAME={base}', f'ParentCELL={cell}', f'PosX={at[0]}', f'PosY={at[1]}', f'PosZ={at[2]}',
                 'RotX=0.0', 'RotY=0.0', f'RotZ={angle}', f'RecordFlags={PERSISTENT}']
        self.run.out['REFR'].append((fid, lines))
        self.refs[fid] = lines
        return fid

    def glob(self, edid: str, value: float = 0.0) -> str:
        """A GLOB of this module's own; its FormID."""
        fid = self.run.form_id(f'glob:{edid}')
        self.run.out['GLOB'].append((fid, [f'EditorID={edid}', 'FNAM.Type=l', f'FLTV.Value={float(value)}']))
        return fid

    def form_list(self, edid: str, members: list) -> str:
        """A FLST of `members` in order; its FormID."""
        fid = self.run.form_id(f'flst:{edid}')
        self.run.out['FLST'].append((fid, [f'EditorID={edid}'] + [f'LNAM[{i}]={m}' for i, m in enumerate(members)]))
        return fid


def attach_scripts(scripts) -> Attach:
    """Carriers and properties for every scene's scripts, the lines, and the RGScripts quest."""
    att = Attach(scripts)
    library, ambience = scripts.run.library, Ambience(scripts.run, att.sounds)
    for scene in sorted(scripts.sites):
        ambience.place(scene, scripts.sites[scene])
        objects = library.scene(scene).objects
        programs = library.scripts(scene)[0]
        scripted = [(i, o) for i, o in enumerate(objects) if o.script and o.script.upper() != TORCH_SCRIPT
                    and does_something(programs.get(o.script.upper()))
                    and not sounding(library, scene, o.script.upper())]
        for index, obj in scripted:
            att.carriers[(scene, index)] = _carrier(att, scene, index, obj)
        att.replaced.update((att.carriers[(scene, i)][0], o.script.upper()) for i, o in scripted
                            if o.script.upper() in REPLACED | TAKEN.keys() | CHESTS.keys())
        attached = [(i, o) for i, o in scripted if att.carriers[(scene, i)][1] != 'sealed'
                    and attached_output(scripts, scene, o.script.upper())]
        att.counts['idle'] += len(scripted) - len(attached)
        groups = sync_groups(att, scene, attached)
        watched = _watched_flags(att, scene, attached, groups)
        for placed in attached:
            _attach(att, scene, placed, groups, watched)
    for place in sorted(scripts.dialogue.places):
        _place(att, *place)
    write_shells(att)
    write_use_items(att)
    write_lines(att)
    write_state(att)
    write_start(att)
    att.counts['sounds placed'] = ambience.count
    print(f'[Redguard.esm] Scripts attached: {dict(att.counts)}')
    return att


def does_something(program) -> bool:
    """A program with a call or an assignment anywhere (an object carrying it can be named by scripts)."""
    work = list(program.body) if program else []
    while work:
        st = work.pop()
        if isinstance(st, (CallStmt, AssignStmt)):
            return True
        work += getattr(st, 'body', [])
    return False


def attached_output(scripts, scene: str, actor: str):
    """The translated script an object carries: one that does something Skyrim can (None otherwise)."""
    output = scripts.outputs.get((scene, actor)) if actor else None
    if output is None:
        return None
    acts = any(name not in CONTROL_ONLY and set(cats) - {'noeffect', 'dialogue'}
               for name, cats in output.by_function.items())
    return output if acts else None


# ----------------------------------------------------------------------------
# Carriers
# ----------------------------------------------------------------------------

def _carrier(att: Attach, scene: str, index: int, obj) -> tuple:
    """(reference FormID, kind) carrying an object's script: its actor, its load door, its prop as an activator, the
    spot the player uses, a door that never opens, or a marker.

    See: docs/commentary/tes4_export_redguard.md#door-scripts
    """
    derived = att.run.derived
    actor = derived.get(f'{scene}:mpob-actor:{index}'.lower())
    if actor in att.refs:
        att.counts['actor'] += 1
        return actor, 'actor'
    prop = derived.get(f'{scene}:mpob:{index}'.lower())
    door, carries = att.run.load_doors.get((scene, obj.script.upper()), ('', False))
    if carries and door != prop:
        if prop in att.refs:
            att.refs[prop].append(f'RecordFlags={INITIALLY_DISABLED}')
        att.counts['door'] += 1
        return door, 'door'
    if prop in att.refs:
        lines = att.refs[prop]
        base = lines[0][5:]
        if base in att.stats and unseen_spot(att, scene, obj):
            lines[:] = [f'NAME={_spot(att, scene, index, obj, label_of(att, scene, obj.script.upper()))}'] + [
                f'{ln[:5]}0.0' if ln.startswith('Rot') else ln for ln in lines[1:]]
            att.counts['spot'] += 1
            return prop, 'spot'
        talks = obj.script.upper() in att.s.people.made
        moved = (talks or base in att.stats) and obj.script.upper() in moved_objects(att, scene)
        named = label_of(att, scene, obj.script.upper()) or breaks(att, scene, obj.script.upper())
        if base in att.stats and (named or not moved):
            lines[0] = f'NAME={_activator(att, scene, obj, base)}'
        if moved:
            lines.append('ScriptMoved=1')
        att.counts['prop' if talks or base in att.stats else 'door'] += 1
        return prop, 'prop'
    return _undrawn(att, scene, index, obj)


def _undrawn(att: Attach, scene: str, index: int, obj) -> tuple:
    """(reference FormID, kind) standing for a scripted object without a model: a door that never opens, else a 'marker',
    which is a spot the player uses where the script names one.

    See: docs/commentary/tes4_export_redguard.md#sealed-doors
    """
    site = att.s.sites[scene]
    at = place_point(obj.position, site)
    label = label_of(att, scene, obj.script.upper())
    sealed = label and obj.script.upper() not in CHESTS and never_opens(att.run.library, scene, obj.script.upper())
    kind = 'sealed' if sealed else 'marker'
    att.counts['spot' if label and not sealed else kind] += 1
    base = _spot(att, scene, index, obj, label, 'DOOR' if sealed else 'ACTI') if label else XMARKER
    fid = att.new_ref(f'{scene}:mpob-script:{index}', base, site.cell_at(at), at)
    att.refs[fid] += [f'XLOC.Level={KEY_LOCK}'] if sealed else []
    return fid, kind


def _spot(att: Attach, scene: str, index: int, obj, label: str, kind: str = 'ACTI') -> str:
    """The ACTI or DOOR the player uses at a scripted object without a model: nothing drawn, a pick box named `label`."""
    shape = find_spot(att.run.library, scene, obj.script, obj.position, (obj.model or '').split('.')[0].strip().upper())
    center = tuple(a - b for a, b in zip(shape.center, to_skyrim_point(obj.position)))
    rel = att.run.write_mesh(f'{MODEL_DIR}\\spot_{scene}_{index}.nif'.lower(), slab_nif(shape, center))
    fid = att.run.form_id(f'{kind.lower()}:spot:{scene}:{index}')
    att.run.out[kind].append((fid, [f'EditorID=RGSpot{sanitize(scene)}{index}', f'Model.MODL={escape_value(rel)}',
                                      f'FULL={escape_value(label)}'] + [f'{LEADS_NOWHERE}=1'] * (kind == 'DOOR')))
    return fid


def unseen_spot(att: Attach, scene: str, obj) -> bool:
    """Whether a script's first statement hides its own object, which it never shows and the player still uses.

    See: docs/commentary/tes4_export_redguard.md#used-spots
    """
    actor, library = obj.script.upper(), att.run.library
    program = library.scripts(scene)[0][actor]
    first = next(iter(program.body), None)
    hides = isinstance(first, CallStmt) and first.function == library.function_id('HideMe')
    shows = actor in _targets(program, actor, {library.function_id('ShowMe')})
    return hides and not shows and bool(label_of(att, scene, actor))


def _activator(att: Attach, scene: str, obj, stat: str) -> str:
    """The ACTI standing for a scripted prop: the STAT's model, named by its activation label; one of its own,
    flagged Obstacle, for a prop its script removes; one told of blows for a prop that breaks."""
    label = label_of(att, scene, obj.script.upper())
    removed = obj.script.upper() in removed_objects(att, scene)
    struck = breaks(att, scene, obj.script.upper())
    key = (stat, label, removed, struck)
    if key not in att.activators:
        model = [ln for ln in att.stats[stat] if ln.startswith('Model.MODL=')]
        edid = next(ln[9:] for ln in att.stats[stat] if ln.startswith('EditorID='))
        fid = att.run.form_id(f'acti:{stat}:{label or ""}' + (':removed' if removed else '') + (':breaks' if struck else ''))
        lines = [f'EditorID=RGAct{edid[2:]}{sanitize(label or "")}{"Removed" if removed else ""}'
                 f'{"Breaks" if struck else ""}'] + model
        lines += [f'FULL={escape_value(label)}'] if label else []
        lines += [f'{REMOVES_ITSELF}=1'] if removed else []
        lines += TELLS_BLOWS if struck else ()
        att.run.out['ACTI'].append((fid, lines))
        att.activators[key] = fid
    return att.activators[key]


def acted_on(att: Attach, scene: str, names: tuple) -> set:
    """Script names (upper case) of the scene's objects a call to one of `names` acts on: its own, or one named by
    its script or its RANM name."""
    key = (scene, names)
    if key not in att.acted:
        library = att.run.library
        functions = {library.function_id(name) for name in names}
        programs, found = library.scripts(scene)[0], set()
        for actor, program in programs.items():
            found |= _targets(program, actor, functions) - {''}
        att.acted[key] = found | {actor for actor, program in programs.items() if program.label.upper() in found}
    return att.acted[key]


def _targets(program, actor: str, functions: set) -> set:
    """Script names (upper case) one script's calls to `functions` (ids) act on."""
    found, work = set(), list(program.body)
    while work:
        st = work.pop()
        work += getattr(st, 'body', [])
        if isinstance(st, CallStmt) and st.function in functions:
            found.add(_target_name(st.target, actor, program.strings))
    return found


def moved_objects(att: Attach, scene: str) -> set:
    """Script names of the scene's objects a script moves or turns, their slaves, and those fastened to another.

    See: docs/commentary/asset_convert_collision.md#script-moved-stat-mstt
    """
    if scene not in att.slaves:
        att.slaves[scene] = slave_scripts(att.run.library, scene)
    return acted_on(att, scene, MOVERS) | att.slaves[scene] | fastened(att, scene)


def fastened(att: Attach, scene: str) -> set:
    """Script names of the scene's objects whose own script fastens them to another.

    See: docs/commentary/tes4_export_redguard.md#offset
    """
    key = (scene, 'fastened')
    if key not in att.acted:
        functions = {att.run.library.function_id('Offset')}
        att.acted[key] = {actor for actor, program in att.run.library.scripts(scene)[0].items()
                          if _targets(program, actor, functions)}
    return att.acted[key]


def removed_objects(att: Attach, scene: str) -> set:
    """Script names of the scene's objects a script hides and none shows again.

    See: docs/commentary/tes4_export_redguard.md#hidden-objects
    """
    return acted_on(att, scene, ('HideMe',)) - acted_on(att, scene, ('ShowMe',))


def _target_name(target, actor: str, strings: list) -> str:
    """The script name a call acts on: its own object's, or the one its string names."""
    if isinstance(target, str) and target.startswith('string:'):
        k = int(target[7:])
        return strings[k].upper() if k < len(strings) else ''
    return actor.upper() if target in (None, 'Me') else ''


def label_of(att: Attach, scene: str, actor: str):
    """The name a script's ACTIVATE labels give its object ("Pull lever" names it "Lever"), None if none."""
    return thing_named(activate_labels(att.run.library, scene, actor))


def sync_groups(att: Attach, scene: str, scripted: list) -> dict:
    """{attr_group: (barrier number, members)} of the scene's objects whose scripts SyncWithGroup."""
    members = Counter()
    for _, obj in scripted:
        group = _sync_group(att, scene, obj.script.upper())
        if group and 'SyncWithGroup' in att.s.outputs[(scene, obj.script.upper())].by_function:
            members[group] += 1
    first = att.counts['sync groups']
    att.counts['sync groups'] += len(members)
    return {g: (first + k, n) for k, (g, n) in enumerate(sorted(members.items()))}


# ----------------------------------------------------------------------------
# Properties
# ----------------------------------------------------------------------------

def _sync_group(att: Attach, scene: str, actor: str) -> int:
    """The attr_group of a scene's script, 0 for none."""
    attributes = att.run.library.scripts(scene)[0][actor].attributes
    return attributes[SYNC_ATTR] if len(attributes) > SYNC_ATTR else 0


def _watched_flags(att: Attach, scene: str, scripted: list, groups: dict) -> dict:
    """{flag: barrier number} of the flags the scripts of a scene's synchronisation groups read."""
    watched = {}
    for actor in sorted({obj.script.upper() for _, obj in scripted}):
        output = att.s.outputs[(scene, actor)]
        if 'SyncWithGroup' in output.by_function and _sync_group(att, scene, actor) in groups:
            barrier = groups[_sync_group(att, scene, actor)][0]
            watched.update((int(flag), barrier) for flag in FLAG_READ.findall(output.source))
    return watched


def _group_writes(output, watched: dict) -> list:
    """The properties of a script outside the groups that writes flags their members read."""
    if 'SyncWithGroup' in output.by_function:
        return []
    written = sorted({int(flag) for flag in FLAG_WRITE.findall(output.source)} & set(watched))
    return [('WatchedFlags', 'ints', ','.join(map(str, written))),
            ('WatchedBy', 'ints', ','.join(str(watched[flag]) for flag in written))] if written else []


def _attach(att: Attach, scene: str, placed: tuple, groups: dict, watched: dict) -> None:
    """The object's script and properties as `Papyrus.*` keys on its carrier."""
    index, obj = placed
    actor = obj.script.upper()
    fid, kind = att.carriers[(scene, index)]
    output = att.s.outputs[(scene, actor)]
    program = att.run.library.scripts(scene)[0][actor]
    props = entry_props(att, scene, actor, output, program)
    lines = output.cyrus_lines | _far_lines(att, scene, obj, output)
    props += speak_as_props(att, _speaking_place(att, scene, placed) if lines else fid, lines)
    if output.global_locals:
        props.append(('Talks', 'bool', '1'))
    props += manners(att.run.table, actor, att.refs[fid]) if kind == 'actor' else []
    door = att.run.load_doors.get((scene, actor))
    sound = _door_sound(att, scene, actor) if door else []
    props += [('Exit', 'object', door[0])] + sound if door else []
    if sound or door and kind == 'marker':
        att.run.renewed[fid] = f'load-door:{scene}:{actor}'
    props += [('Unseen', 'bool', '1')] if kind == 'spot' else []
    props += [('Breaks', 'bool', '1')] if kind == 'prop' and breaks(att, scene, actor) else []
    props += _striker(att, scene, program.attributes) if kind == 'prop' else []
    light = att.run.derived.get(f'{scene}:mpob-light:{index}:0'.lower())
    light = att.persistent(light) if light in att.refs else _script_light(att, scene, index, obj)
    props += [('MyLight', 'object', light)] if light else []
    group = _sync_group(att, scene, actor)
    props += _group_writes(output, watched)
    props += start_angles(obj) + _footprint(att, scene, placed, output) if kind == 'prop' else []
    if group in groups:
        props += [('SyncGroup', 'int', str(groups[group][0])), ('SyncMembers', 'int', str(groups[group][1]))]
    props += _locations(att, scene, obj, program) if program.locations else []
    att.refs[fid].extend(papyrus_lines(output.script_name, props))


def _door_sound(att: Attach, scene: str, actor: str) -> list:
    """`DoorSound` of a load door that Redguard's wooden one is wrong for, or that has none.

    See: docs/commentary/tes4_export_redguard.md#door-sounds
    """
    library = att.run.library
    plays = {library.function_id(name) for name in ('Sound', 'FlatSound')}
    effects = {c.args[0] for c in library.calls(scene) if c.actor.upper() == actor and c.function in plays and c.args}
    sound = door_sound(att.run.door_pictures.get((scene, actor)), effects)
    if isinstance(sound, int):
        sound = att.run.form_id(f'soun:RGSfx{sound:03d}Flat')
    return [('DoorSound', 'object', sound)] if sound else []


def _locations(att: Attach, scene: str, obj, program) -> list:
    """The Locations property: where the object starts, then its program's locations."""
    offsets = program.locations if program else []
    points = [obj.position] + [tuple(a + b for a, b in zip(obj.position, d)) for d in offsets]
    values = [v for p in points for v in place_point(p, att.s.sites[scene])]
    return [('Locations', 'floats', ','.join(f'{v:.2f}' for v in values))]


def _speaking_place(att: Attach, scene: str, placed: tuple) -> str:
    """The reference Cyrus's lines in an object's script are said at: its carrier, or a marker by a creature that has no
    voice of its own (the import makes a speaker of an object only)."""
    index, obj = placed
    fid, kind = att.carriers[(scene, index)]
    if kind != 'actor' or speaks(att.run.table, obj.script.upper()):
        return fid
    site = att.s.sites[scene]
    at = place_point(obj.position, site)
    return att.new_ref(f'{scene}:mpob-speaker:{index}', XMARKER, site.cell_at(at), at)


def _far_lines(att: Attach, scene: str, obj, output) -> set:
    """The lines a cutscene, which holds the player, has people say too far from it for him to hear.

    See: docs/commentary/tes4_export_redguard.md#far-lines
    """
    if 'lockoutPlayer' not in output.by_function:
        return set()
    at = {o.script.upper(): place_point(o.position, att.s.sites[scene]) for o in att.run.library.scene(scene).objects}
    here = place_point(obj.position, att.s.sites[scene])
    return {line for line, who in output.others_lines.items() if who in at and math.dist(at[who], here) > EARSHOT}


def start_angles(obj) -> list:
    """`Angles`, an object's Redguard angles in degrees, where the placed ones don't tell them: two or more of them
    set, or a pitch of a quarter turn or more. See: docs/commentary/tes4_export_redguard.md#moves-and-turns
    """
    if sum(map(bool, obj.angles)) < 2 and not TURN // 4 <= obj.angles[0] <= TURN - TURN // 4:
        return []
    return [('Angles', 'floats', ','.join(f'{angle * 360 / TURN:.4f}' for angle in obj.angles))]


def _footprint(att: Attach, scene: str, placed: tuple, output) -> list:
    """`Footprint`, `Floors` and `Heights` of an object whose script asks whether the player stands on or touches it,
    or that moves over one that does, which has it in `Above`."""
    index, obj = placed
    pairs = _movers_over(att, scene)
    asked = not OUTLINE_FUNCTIONS.isdisjoint(output.by_function) or any(index in movers for movers in pairs.values())
    model = asked and _model(att, scene, obj)
    measures = {'Footprint': footprint, 'Floors': floors, 'Heights': heights} if model else {}
    shape = {name: measure(model, obj.rotation) for name, measure in measures.items()}
    above = [att.persistent(att.carriers[(scene, i)][0]) for i in pairs.get(index, ())]
    return [(name, 'floats', ','.join(f'{v:.1f}' for v in values)) for name, values in shape.items() if values] + (
        [('Above', 'objects', ','.join(above))] if above else [])


def _model(att: Attach, scene: str, obj):
    """The model an object of the scene is placed with, or None."""
    return att.run.library.model(scene, obj.model.split('.')[0].strip().upper())


def _movers_over(att: Attach, scene: str) -> dict:
    """{index of an object whose script asks PlayerStand: indexes of the moving objects placed over it}, once per scene.

    See: docs/commentary/tes4_export_redguard.md#standing-on
    """
    if scene not in att.movers:
        outlines = {True: {}, False: {}}
        for index, obj in enumerate(att.run.library.scene(scene).objects):
            output = att.s.outputs.get((scene, (obj.script or '').upper()))
            asks = output is not None and 'PlayerStand' in output.by_function
            moves = output is not None and not MOVE_FUNCTIONS.isdisjoint(output.by_function)
            if (asks or moves) and att.carriers.get((scene, index), ('', ''))[1] == 'prop' and (model := _model(att, scene, obj)):
                outline = seen_from_above(model, obj.position, obj.rotation)
                outlines[True].update({index: outline} if asks else {})
                outlines[False].update({index: outline} if moves and floors(model, obj.rotation) else {})
        att.movers[scene] = {i: over for i, large in outlines[True].items()
                             if (over := [k for k, small in outlines[False].items() if lies_over(small, large)])}
    return att.movers[scene]


def entry_props(att: Attach, scene: str, actor: str, output, program) -> list:
    """[(name, type, value)] every carrier of a script has (shells too)."""
    props = [('RG', 'object', att.quest), ('EntryPoint', 'int', str(output.entry_block))]
    props += [('Interrupt', 'bool', '1')] if output.interrupt else []
    props += [('Performs', 'bool', '1')] if actor in PERFORMING else []
    rest = held(actor, program.attributes[IDLE] if len(program.attributes) > IDLE else 0)
    props += [('Seated', 'bool', '1')] if (actor, scene) in SEATED else []
    props += [('Rest', 'strings', '|'.join(rest))] if rest and rest[0] else []
    props += [('Rolls', 'strings', ACTS['rolls'][actor])] if actor in ACTS['rolls'] else []
    props += [('Meets', 'strings', '|'.join(met(actor)))] if met(actor) else []
    props += [('ActsOnPlayer', 'bool', '1')] if actor in PLAYER_SCRIPTS or actor in att.s.use_scripts else []
    for v in sorted(output.global_locals):
        edid = att.s.dialogue.global_for(f'L:{actor}:{v}', program.locals)
        props.append((f'G{v}', 'object', att.run.form_id(f'glob:{edid}')))
    if output.objects:
        props.append(('Objects', 'objects', ','.join(_named(att, scene, name) for name in output.objects)))
    if output.places:
        props.append(('Places', 'objects', ','.join(_place(att, *p) for p in output.places)))
    if any(f in output.by_function for f in MARKER_FUNCTIONS):
        props.append(('Markers', 'object', _markers(att, scene)))
    if output.use_items:
        props.append(('UseItems', 'ints', ','.join(map(str, output.use_items))))
    if len(output.use_items) > 1:
        props.append(('UseMenus', 'objects', ','.join(att.menus.use_menus(output.use_items))))
    props += _pick_props(att, actor, output.talk_menus)
    attrs = program.attributes
    struck = len(attrs) > ONLY_WEAPON and (attrs[ONLY_WEAPON] or breaks(att, scene, actor))
    init = [n for a in ATTR_INIT + STRUCK_ATTRS * bool(struck) if a < len(attrs) and attrs[a] for n in (a, attrs[a])]
    props += [('AttrInit', 'ints', ','.join(map(str, init)))] if init else []
    props += [('Hangable', 'bool', '1')] if 'PlayerHanging' in output.by_function else []
    offset = att.s.sites[scene].offset
    props += [(name, 'float', str(v)) for name, v in (('OffX', offset[0]), ('OffY', offset[1])) if v]
    return props


def breaks(att: Attach, scene: str, actor: str) -> bool:
    """Whether a prop has health for a blow to take and a script that asks whether it is dead.

    See: docs/commentary/tes4_export_redguard.md#blows
    """
    attrs = att.run.library.scripts(scene)[0][actor].attributes
    mortal = len(attrs) > ONLY_WEAPON and attrs[HEALTH] and attrs[COMBAT]
    return bool(mortal) and 'isDead' in att.s.outputs[(scene, actor)].by_function


def _striker(att: Attach, scene: str, attrs: bytes) -> list:
    """`Striker` of a prop only one weapon breaks: the scene's fighter with that weapon."""
    if len(attrs) <= ONLY_WEAPON or not attrs[ONLY_WEAPON]:
        return []
    wielders = [name for name, program in att.run.library.scripts(scene)[0].items()
                if len(program.attributes) > WEAPON and program.attributes[WEAPON] == attrs[ONLY_WEAPON]]
    return [('Striker', 'object', _named(att, scene, wielders[0]))] if wielders else []


def _pick_props(att: Attach, actor: str, menus: list) -> list:
    """Picks: the pick global of each conversation menu the script waits at (None where the dialogue has none);
    Leaves: the item of each that ends the conversation (-1 none).

    See: docs/commentary/tes4_export_redguard.md#speaker-starts
    """
    if not menus:
        return []
    d = att.s.dialogue
    made = {edid for edid, _ in d.globals.values()}
    picks = [pick_global(actor, m) for m in menus]
    return [('Picks', 'objects', ','.join(att.run.form_id(f'glob:{p}') if p in made else '0' for p in picks)),
            ('Leaves', 'ints', ','.join(str(d.leaves.get(p, -1)) for p in picks))]


def _script_light(att: Attach, scene: str, index: int, obj):
    """The light of a script that calls Light(radius, intensity) with constants (its first such call), placed off
    where the object stands and flickering when the script calls LightFlicker; None when it asks for none.

    See: docs/commentary/tes4_export_redguard.md#script-lights
    """
    light, flicker = (att.run.library.function_id(n) for n in ('Light', 'LightFlicker'))
    calls = [c for c in att.run.library.calls(scene) if c.actor.upper() == obj.script.upper()]
    first = next((c for c in calls if c.function == light and len(c.args) >= 2 and None not in c.args[:2]), None)
    if first is None or first.args[1] < 0:
        return None
    radius, intensity = first.args[:2]
    fade = min(max(abs(intensity) / LIGHT_INTENSITY, FADE_LIMITS[0]), FADE_LIMITS[1])
    flags = FLICKER if any(c.function == flicker for c in calls) else 0
    base = att.run.light_for(SCRIPT_LIGHT_RGB, min(max(radius, RADIUS_LIMITS[0]), RADIUS_LIMITS[1]), fade, flags)
    fid = att.run.form_id(f'{scene}:script-light:{index}')
    lines = ref_lines(base, att.s.sites[scene], obj.position) + [f'RecordFlags={PERSISTENT | INITIALLY_DISABLED}']
    att.run.out['REFR'].append((fid, lines))
    att.refs[fid] = lines
    att.counts['script lights'] += 1
    return fid


def _named(att: Attach, scene: str, name: str) -> str:
    """The carrier of the scene object a script names, by its script or RANM name (made persistent; one is made for
    an object whose own program does nothing), '0' when the scene has no such object."""
    objects = att.run.library.scene(scene).objects
    labels = {actor: p.label.upper() for actor, p in att.run.library.scripts(scene)[0].items()}
    named = [i for i, o in enumerate(objects) if name.upper() in (o.script.upper(), labels.get(o.script.upper()))]
    if not named:
        att.counts['unnamed objects'] += 1
        return '0'
    carried = [i for i in named if (scene, i) in att.carriers]
    if not carried:
        att.carriers[(scene, named[0])] = _carrier(att, scene, named[0], objects[named[0]])
        carried = named[:1]
    _keep_places(att, scene, carried[0], objects[carried[0]])
    return att.persistent(att.carriers[(scene, carried[0])][0])


def _keep_places(att: Attach, scene: str, index: int, obj) -> None:
    """RGPlaces on a named object that carries no program: a script sends it to its own locations.

    See: docs/commentary/tes4_export_redguard.md#named-places
    """
    fid, kind = att.carriers[(scene, index)]
    actor = obj.script.upper()
    if kind != 'prop' or attached_output(att.s, scene, actor) or any(ln.startswith('Papyrus.Script=') for ln in att.refs[fid]):
        return
    program = att.run.library.scripts(scene)[0].get(actor)
    att.refs[fid].extend(papyrus_lines('RGPlaces', _locations(att, scene, obj, program)))
    att.counts['places'] += 1


def _place(att: Attach, the_map, marker, facing) -> str:
    """The heading marker where a script's LoadWorld(map, marker, facing) leads, '0' when it leads nowhere known."""
    library = att.run.library
    entry = library.world_ini.maps.get(the_map) if the_map is not None else None
    markers = library.scene(entry.scene).markers if entry and entry.scene in att.s.sites else []
    if marker is None or not 0 <= marker < len(markers):
        return '0'
    key = (the_map, marker)
    if key not in att.places:
        site = att.s.sites[entry.scene]
        at = arrival_point(library, entry.scene, marker, site)
        att.places[key] = att.new_ref(f'place:{the_map}:{marker}', XMARKER_HEADING, site.cell_at(at), at,
                                      (facing or 0) * math.tau / TURN)
        att.refs[att.places[key]].append(f'EditorID={place_name(the_map, marker)}')
    return att.places[key]


def _markers(att: Attach, scene: str) -> str:
    """The scene's markers (MPMK) as persistent heading markers, in a FLST by index."""
    if scene not in att.marker_lists:
        site = att.s.sites[scene]
        refs = []
        for k, point in enumerate(att.run.library.scene(scene).markers):
            at = place_point(point, site)
            refs.append(att.new_ref(f'{scene}:mpmk:{k}', XMARKER_HEADING, site.cell_at(at), (at[0], at[1], at[2] + 8)))
        att.marker_lists[scene] = att.form_list(f'RGMarkers{sanitize(scene)}', refs)
    return att.marker_lists[scene]


# ----------------------------------------------------------------------------
# Shared records
# ----------------------------------------------------------------------------

def write_shells(att: Attach) -> None:
    """OpenShell's programs: an activator each, carrying the program, placed beside the player when opened."""
    members = []
    for scene, actor in att.s.shells:
        made = _shell(att, scene, actor, f'acti:shell:{scene}:{actor}', f'RGShell{sanitize(scene)}{sanitize(actor)}')
        members.append(made or skyrim('XMarker'))
    att.shell_list = att.form_list('RGShells', members)


def _shell(att: Attach, scene: str, actor: str, key: str, edid: str):
    """An activator carrying `actor`'s program of `scene` as a shell (it acts on the player); None if untranslated."""
    output = att.s.outputs.get((scene, actor))
    if output is None:
        return None
    program = att.run.library.scripts(scene)[0][actor]
    props = entry_props(att, scene, actor, output, program) + [('Shell', 'bool', '1')]
    props += [] if any(p[0] == 'ActsOnPlayer' for p in props) else [('ActsOnPlayer', 'bool', '1')]
    fid = att.run.form_id(key)
    att.run.out['ACTI'].append((fid, [f'EditorID={edid}'] + papyrus_lines(output.script_name, props)))
    return fid


def write_use_items(att: Attach) -> None:
    """A usable item's one effect: Skyrim's own for STANDARD_USES, else TMRgUseItem, which gives it back and places its
    use script's shell beside the player.

    See: docs/commentary/tes4_export_redguard.md#use-items
    """
    potions = dict(att.run.out['ALCH'])
    scenes = sorted(att.s.sites, key=lambda sc: (sc != 'ISLAND', sc))
    for index, fields in sorted(att.s.items.items()):
        script = fields.get('use_script', '').upper()
        item = att.s.people.items.get(index)
        if script not in att.s.use_scripts or not item or item[0] not in potions:
            continue
        if script in STANDARD_USES:
            code, value, magnitude, duration = STANDARD_USES[script]
            potions[item[0]][:] = [ln for ln in potions[item[0]] if not ln.startswith('EffectCount=')] + [
                'EffectCount=1', f'Effect[0].EFID={code}', f'Effect[0].Magnitude={magnitude}', 'Effect[0].Area=0',
                f'Effect[0].Duration={duration}', 'Effect[0].Type=Self', f'Effect[0].ActorValue={value}']
            att.counts['standard use items'] += 1
            continue
        scene = next((sc for sc in scenes if (sc, script) in att.s.outputs), None)
        shell = _shell(att, scene, script, f'acti:use:{index}', f'RGShell{sanitize(script)}{index}') if scene else None
        if shell is None:
            att.counts['use script missing'] += 1
            continue
        lines = potions[item[0]]
        lines[:] = [ln for ln in lines if not ln.startswith('EffectCount=')] + [
            'EffectCount=1', 'Effect[0].Magnitude=0', 'Effect[0].Area=0', 'Effect[0].Duration=0', 'Effect[0].Type=Self']
        lines += [f'Effect[0].{ln}' for ln in papyrus_lines('TMRgUseItem', [('Shell', 'object', shell),
                                                                          ('Item', 'object', item[0]), ('RG', 'object', att.quest)])]
        att.counts['use items'] += 1


def line_speaker(att: Attach, index: int) -> str:
    """The script name of the person who says RGLines entry `index`."""
    speaker = att.s.line_list[index][1]
    return next(script for script, fid in att.s.people.made.items() if fid == speaker)


def line_topic(att: Attach, index: int) -> dict:
    """The topic its speaker says RGLines entry `index` as (made once)."""
    if index not in att.line_topics:
        tag, speaker, _text = att.s.line_list[index]
        who = line_speaker(att, index)
        topic = att.s.dialogue.topic(f'RGLine{sanitize(tag_string(tag))}{tag & 0xFFFF:04X}{sanitize(who)}', None, 'line')
        topic['infos'].append({'conditions': [(ctda(GET_IS_ID, int(speaker, 16)), '')], 'prompt': None,
                               'lines': [tag], 'script': '', 'choices': [], 'goodbye': False})
        topic['sites'] = set()
        att.line_topics[index] = topic
    return att.line_topics[index]


def speak_as_props(att: Attach, fid: str, lines) -> list:
    """SceneLines and Scenes: the lines heard in Cyrus's head this carrier's script says (his, and people's out of
    earshot), each through the talking activator the import makes at the carrier, and the scene that speaks it.

    See: docs/commentary/tes5_import_dialogue.md#speaker-activator-construction
    """
    if not lines:
        return []
    ref = att.refs[fid]
    edid = next((ln[9:] for ln in ref if ln.startswith('EditorID=')), None)
    if edid is None:
        edid = f'RGSpeaker00{fid[2:]}'
        ref.append(f'EditorID={edid}')
    scenes = []
    for index in sorted(lines):
        topic, voice = line_topic(att, index), f'RG{line_speaker(att, index)}'
        topic['sites'].add(f'{edid}|{voice}|1')
        scenes.append(f'SpeakAs:{edid}|{voice}|{topic["edid"]}')
    return [('SceneLines', 'ints', ','.join(map(str, sorted(lines)))), ('Scenes', 'objects', ','.join(scenes))]


def write_lines(att: Attach) -> None:
    """RGLines: a person's line as a topic they say (voiced by the dialogue), else its recording as a sound."""
    members = []
    sounds = att.run.meshes.parent.joinpath('sound', *SOUND_FOLDER.split('\\')[:-1])
    sounds.mkdir(parents=True, exist_ok=True)
    for index, (tag, speaker, _text) in enumerate(att.s.line_list):
        name = f'{sanitize(tag_string(tag))}{tag & 0xFFFF:04X}'
        if speaker:
            members.append(att.run.form_id(f'dial:{line_topic(att, index)["edid"]}'))
            continue
        (sounds / f'{name.lower()}.wav').write_bytes(att.run.library.recording(tag_string(tag)))
        fid = att.run.form_id(f'soun:line:{tag}')
        att.run.out['SOUN'].append((fid, [f'EditorID=RGLine{name}', f'FNAM.Filename={escape_value(SOUND_FOLDER + name.lower())}.wav',
                                          f'SNDX.Flags={SOUND_2D}']))
        members.append(fid)
    att.line_list = att.form_list('RGLines', members)


def write_state(att: Attach) -> None:
    """The quest RGScripts and the lists, globals and Skyrim forms TMRgState reads."""
    s = att.s
    flags = [att.run.form_id(f'glob:{s.dialogue.global_for(f"F{i}", [])}') for i in range(len(s.dialogue.flag_defs))]
    casts = att.form_list('RGCasts', [*write_casts(att.run), SUMMONS])
    flags += [casts, att.glob('RGCyrusSilent'), write_gremlin(att.run)]
    items = [s.people.items[i][0] if i in s.people.items else skyrim('XMarker') for i in range(max(s.items) + 1)]
    props = [('Flags', 'object', att.form_list('RGFlags', flags)), ('Items', 'object', att.form_list('RGItems', items)),
             ('KeptItems', 'objects', ','.join(items[i] for i in KEPT_ITEMS)),
             ('Lines', 'object', att.line_list), ('Shells', 'object', att.shell_list),
             ('Fireball', 'object', skyrim('TrapFirebolt01')), ('Breath', 'object', skyrim('VoiceFireBreath1')),
             ('Zap', 'object', skyrim('TrapSparks01')),
             ('Mover', 'object', att.run.form_id(f'qust:{MOVEMENT_QUEST}')),
             ('Greeters', 'object', f'{GENERATED_PREFIX}{FORCE_GREET_QUEST}'),
             ('ClockBase', 'object', att.glob('RGClockBase')), ('RopeHeld', 'object', att.glob('RGRopeHeld'))]
    props += slave_properties(att)
    props += att.sounds.properties(skyrim('XMarker'))
    pictures, att.counts['unreadable pictures'] = write_pictures(att.run, s.pictures, att.form_list, skyrim('XMarker'))
    props.append(('Pictures', 'object', pictures))
    props.append(('LogQuests', 'objects', ','.join(s.dialogue.log.form_ids())))
    att.run.out['QUST'].append((att.quest, [f'EditorID={SCRIPTS_QUEST}', 'FULL=Redguard Scripts', 'KeptItemAlias=Kept',
                                            f'DATA.Flags={START_GAME_ENABLED}', 'DATA.Priority=10']
                                + papyrus_lines(STATE_SCRIPT, props)))


def write_start(att: Attach) -> None:
    """RGStart (TMRgStart: ITEM.INI's start_item_list, player_total of each and at least one, the default weapon
    equipped; the race menu at the docks) and the marker WORLD.INI starts Cyrus at, which TESGameSelect looks up by FormID.

    See: docs/commentary/tes4_export_redguard.md#new-game
    """
    ini = att.run.library.world_ini
    marker = _place(att, ini.start_world, ini.start_marker, START_FACING)
    att.refs[marker].append(f'EditorID={START_MARKER}')
    start = [(i, max(1, int(att.s.items.get(i, {}).get('player_total') or 0))) for i in att.s.start_items]
    props = [('RG', 'object', att.quest), ('StartItems', 'ints', ','.join(str(i) for i, _ in start)),
             ('StartCounts', 'ints', ','.join(str(n) for _, n in start)), ('DefaultWeapon', 'int', str(att.s.default_weapon)),
             ('Clothes', 'object', att.form_list(START_CLOTHES, [skyrim(name) for name in CYRUS_WEARS]))]
    props += [('NewCharacter', 'object', att.glob(NEW_CHARACTER)),
              ('Landed', 'object', att.run.form_id(f'glob:{att.s.dialogue.global_for(f"F{LANDED}", [])}')),
              ('ChargenRequest', 'object', f'{GENERATED_PREFIX}{CHARGEN_REQUEST_GLOBAL}'),
              ('Cyrus', 'object', att.run.form_id(f'npc_:{CYRUS}:preset')),
              ('CyrusSkin', 'object', f'Skyrim:{att.run.table["preset"]["skin"]}'),
              ('CyrusHead', 'object', f'Skyrim:{att.run.table["preset"]["head"]}')]
    att.run.overhaul.lists[att.run.form_id(f'flst:{START_CLOTHES}')] = att.run.clothes[CYRUS]
    att.run.out['QUST'].append((att.run.form_id(f'qust:{START_QUEST}'), [f'EditorID={START_QUEST}', 'FULL=Redguard Start',
                                                                        'DATA.Flags=0', 'DATA.Priority=10']
                                + papyrus_lines('TMRgStart', props)))
