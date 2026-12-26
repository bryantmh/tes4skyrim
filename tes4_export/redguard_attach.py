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
from collections import Counter

from script_convert.constants import FORCE_GREET_QUEST
from tes5_import.base.obstacles import REMOVES_ITSELF
from tes5_import.base.text_reader import GENERATED_PREFIX

from .record_types.common import escape_value
from .record_types.morrowind_bark_conditions import ctda
from .redguard_actors import CYRUS
from .redguard_chests import CHESTS, REPLACED
from .redguard_creatures import manners, speaks
from .redguard_dialogue import GET_IS_ID, pick_global, place_name, sanitize
from .redguard_groups import PERFORMERS
from .redguard_menus import Menus
from .redguard_movement import MOVEMENT_QUEST
from .redguard_papyrus import TABLE
from .redguard_pictures import write_pictures
from .redguard_script import papyrus_lines, tag_string, title_case
from .redguard_sounds import SoundWriter
from .redguard_soup import AssignStmt, CallStmt
from .redguard_world import PERSISTENT, place_point, ref_lines

SCRIPTS_QUEST, STATE_SCRIPT = 'RGScripts', 'TMRgState'
#: The quest a new game starts and the marker it starts at (TESGameSelect names both by FormID).
START_QUEST, START_MARKER = 'RGStart', 'RGStartMarker'
#: The list of what Cyrus starts in, and what of Skyrim's that is without the visual overhaul.
START_CLOTHES, CYRUS_WEARS = 'RGStartClothes', ('ClothesBarKeeper', 'ClothesBarKeeperShoes')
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
#: The menu-shown globals TMRgState keeps (nine items and "More...").
MENU_SHOWS = 10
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
MARKER_FUNCTIONS = ('MoveMarker', 'MoveNodeMarker', 'AtNodeMarker')
#: SOUP functions that move or turn the object they run on.
MOVERS = ('MoveByAxis', 'MoveAlongAxis', 'MoveObjectAxis', 'MoveForward', 'MoveBackward', 'MoveLeft', 'MoveRight',
          'MoveToLocation', 'WanderToLocation', 'MoveMarker', 'MoveNodeMarker', 'MoveNodeLocation', 'RotateByAxis',
          'RotateToAxis', 'ResetPosition', 'ResetRotation', 'ReloadRotation', 'SetObjectLocation')
LABEL_VERBS = ('Talk to', 'Look at', 'Pick up', 'Put in', 'Put on', 'Climb up', 'Climb down', 'Go to', 'Look in',
               'Look through')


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
        self.acted, self.line_topics, self.replaced = {}, {}, {}
        self.menu_shows = [self.glob(f'RGMenuShow{i}') for i in range(MENU_SHOWS)]
        self.menus = Menus(self.run, scripts.dialogue, scripts.items, self.menu_shows)

    def persistent(self, fid: str) -> str:
        """Make a reference persistent (scripts point at it); its FormID."""
        lines = self.refs[fid]
        if f'RecordFlags={PERSISTENT}' not in lines:
            lines[:] = [ln for ln in lines if not ln.startswith('RecordFlags=')] + [f'RecordFlags={PERSISTENT}']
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
    library = scripts.run.library
    for scene in sorted(scripts.sites):
        objects = library.scene(scene).objects
        programs = library.scripts(scene)[0]
        scripted = [(i, o) for i, o in enumerate(objects) if o.script and does_something(programs.get(o.script.upper()))]
        for index, obj in scripted:
            att.carriers[(scene, index)] = _carrier(att, scene, index, obj)
        att.replaced.update((att.carriers[(scene, i)][0], o.script.upper()) for i, o in scripted
                            if o.script.upper() in REPLACED or o.script.upper() in CHESTS)
        attached = [p for p in scripted if attached_output(scripts, scene, p[1].script.upper())]
        att.counts['idle'] += len(scripted) - len(attached)
        groups = sync_groups(att, scene, attached)
        for placed in attached:
            _attach(att, scene, placed, groups)
    for place in sorted(scripts.dialogue.places):
        _place(att, *place)
    write_shells(att)
    write_use_items(att)
    write_lines(att)
    write_state(att)
    write_start(att)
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
    """(reference FormID, kind) carrying an object's script: its actor, its prop as an activator, or a marker."""
    derived = att.run.derived
    actor = derived.get(f'{scene}:mpob-actor:{index}'.lower())
    if actor in att.refs:
        att.counts['actor'] += 1
        return actor, 'actor'
    prop = derived.get(f'{scene}:mpob:{index}'.lower())
    if prop in att.refs:
        lines = att.refs[prop]
        base = lines[0][5:]
        if base in att.stats and obj.script.upper() in moved_objects(att, scene) and not label_of(
                att.s, scene, obj.script.upper()):
            lines.append('ScriptMoved=1')
        elif base in att.stats:
            lines[0] = f'NAME={_activator(att, scene, obj, base)}'
        att.counts['prop' if base in att.stats else 'door'] += 1
        return prop, 'prop'
    site = att.s.sites[scene]
    at = place_point(obj.position, site)
    att.counts['marker'] += 1
    return att.new_ref(f'{scene}:mpob-script:{index}', XMARKER, site.cell_at(at), at), 'marker'


def _activator(att: Attach, scene: str, obj, stat: str) -> str:
    """The ACTI standing for a scripted prop: the STAT's model, named by its activation label; one of its own,
    flagged Obstacle, for a prop its script removes."""
    label = label_of(att.s, scene, obj.script.upper())
    removed = obj.script.upper() in removed_objects(att, scene)
    key = (stat, label, removed)
    if key not in att.activators:
        model = [ln for ln in att.stats[stat] if ln.startswith('Model.MODL=')]
        edid = next(ln[9:] for ln in att.stats[stat] if ln.startswith('EditorID='))
        fid = att.run.form_id(f'acti:{stat}:{label or ""}' + (':removed' if removed else ''))
        lines = [f'EditorID=RGAct{edid[2:]}{sanitize(label or "")}{"Removed" if removed else ""}'] + model
        lines += [f'FULL={escape_value(label)}'] if label else []
        lines += [f'{REMOVES_ITSELF}=1'] if removed else []
        att.run.out['ACTI'].append((fid, lines))
        att.activators[key] = fid
    return att.activators[key]


def acted_on(att: Attach, scene: str, names: tuple) -> set:
    """Script names (upper case) of the scene's objects a call to one of `names` acts on, its own or by name."""
    key = (scene, names)
    if key not in att.acted:
        library = att.run.library
        functions = {library.function_id(name) for name in names}
        found = set()
        for actor, program in library.scripts(scene)[0].items():
            work = list(program.body)
            while work:
                st = work.pop()
                work += getattr(st, 'body', [])
                if isinstance(st, CallStmt) and st.function in functions:
                    found.add(_target_name(st.target, actor, program.strings))
        att.acted[key] = found
    return att.acted[key]


def moved_objects(att: Attach, scene: str) -> set:
    """Script names of the scene's objects a script moves or turns (kept as STAT for an MSTT).

    See: docs/commentary/asset_convert_collision.md#script-moved-stat-mstt
    """
    return acted_on(att, scene, MOVERS)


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


def label_of(scripts, scene: str, actor: str):
    """The name a script's first ACTIVATE label gives its object ("Pull lever" names it "Lever"), None if none."""
    activate = scripts.run.library.function_id('ACTIVATE')
    call = next((c for c in scripts.run.library.calls(scene) if c.actor.upper() == actor and c.function == activate
                 and c.args and c.args[0] is not None), None)
    entry = call and scripts.rtx.get(tag_string(call.args[0]))
    if not entry:
        return None
    label = title_case(entry.text.strip())
    verb = next((v for v in LABEL_VERBS if label.lower().startswith(v.lower() + ' ')), None)
    if verb:
        return label[len(verb) + 1:]
    return label.split(' ', 1)[1] if ' ' in label else label


def sync_groups(att: Attach, scene: str, scripted: list) -> dict:
    """{attr_group: (barrier number, members)} of the scene's objects whose scripts SyncWithGroup."""
    members = Counter()
    for _, obj in scripted:
        program = att.run.library.scripts(scene)[0][obj.script.upper()]
        group = program.attributes[SYNC_ATTR] if len(program.attributes) > SYNC_ATTR else 0
        if group and 'SyncWithGroup' in att.s.outputs[(scene, obj.script.upper())].by_function:
            members[group] += 1
    first = att.counts['sync groups']
    att.counts['sync groups'] += len(members)
    return {g: (first + k, n) for k, (g, n) in enumerate(sorted(members.items()))}


# ----------------------------------------------------------------------------
# Properties
# ----------------------------------------------------------------------------

def _attach(att: Attach, scene: str, placed: tuple, groups: dict) -> None:
    """The object's script and properties as `Papyrus.*` keys on its carrier."""
    index, obj = placed
    actor = obj.script.upper()
    fid, kind = att.carriers[(scene, index)]
    output = att.s.outputs[(scene, actor)]
    program = att.run.library.scripts(scene)[0][actor]
    props = entry_props(att, scene, actor, output, program)
    props += speak_as_props(att, _speaking_place(att, scene, placed) if output.cyrus_lines else fid, output.cyrus_lines)
    if kind == 'actor' and output.global_locals:
        props.append(('Talks', 'bool', '1'))
    props += manners(att.run.table, actor, att.refs[fid]) if kind == 'actor' else []
    light = att.run.derived.get(f'{scene}:mpob-light:{index}:0'.lower())
    light = att.persistent(light) if light in att.refs else _script_light(att, scene, index, obj)
    props += [('MyLight', 'object', light)] if light else []
    group = program.attributes[SYNC_ATTR] if len(program.attributes) > SYNC_ATTR else 0
    if group in groups:
        props += [('SyncGroup', 'int', str(groups[group][0])), ('SyncMembers', 'int', str(groups[group][1]))]
    if program.locations:
        points = [obj.position] + [tuple(a + b for a, b in zip(obj.position, d)) for d in program.locations]
        values = [v for p in points for v in place_point(p, att.s.sites[scene])]
        props.append(('Locations', 'floats', ','.join(f'{v:.2f}' for v in values)))
    att.refs[fid].extend(papyrus_lines(output.script_name, props))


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


def entry_props(att: Attach, scene: str, actor: str, output, program) -> list:
    """[(name, type, value)] every carrier of a script has (shells too)."""
    props = [('RG', 'object', att.quest), ('EntryPoint', 'int', str(output.entry_block))]
    props += [('Interrupt', 'bool', '1')] if output.interrupt else []
    props += [('Performs', 'bool', '1')] if actor in PERFORMERS else []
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
        props.append(('UseMenu', 'object', att.menus.use_menu(output.use_items)))
    props += _menu_props(att, output.menus)
    props += _pick_props(att, actor, output.talk_menus)
    attrs = program.attributes
    init = [n for a in ATTR_INIT if a < len(attrs) and attrs[a] for n in (a, attrs[a])]
    props += [('AttrInit', 'ints', ','.join(map(str, init)))] if init else []
    props += [('Hangable', 'bool', '1')] if 'PlayerHanging' in output.by_function else []
    offset = att.s.sites[scene].offset
    props += [(name, 'float', str(v)) for name, v in (('OffX', offset[0]), ('OffY', offset[1])) if v]
    return props


def _menu_props(att: Attach, menus: list) -> list:
    """Menus and MenuStarts: every menu's pages one after another, and where each menu's first page is."""
    if not menus:
        return []
    pages, starts = [], []
    for tags in menus:
        starts.append(len(pages))
        pages += att.menus.menu(tags)
    return [('Menus', 'objects', ','.join(pages)), ('MenuStarts', 'ints', ','.join(map(str, starts)))]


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
    return att.persistent(att.carriers[(scene, carried[0])][0])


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
        at = place_point(markers[marker], site)
        att.places[key] = att.new_ref(f'place:{the_map}:{marker}', XMARKER_HEADING, site.cell_at(at),
                                      (at[0], at[1], at[2] + 8), (facing or 0) * math.tau / TURN)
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


def line_topic(att: Attach, index: int) -> dict:
    """The topic its speaker says RGLines entry `index` as (made once)."""
    if index not in att.line_topics:
        tag, speaker, _text = att.s.line_list[index]
        who = next(script for script, fid in att.s.people.made.items() if fid == speaker)
        topic = att.s.dialogue.topic(f'RGLine{sanitize(tag_string(tag))}{tag & 0xFFFF:04X}{sanitize(who)}', None, 'line')
        topic['infos'].append({'conditions': [(ctda(GET_IS_ID, int(speaker, 16)), '')], 'prompt': None,
                               'lines': [tag], 'script': '', 'choices': [], 'goodbye': False})
        topic['sites'] = set()
        att.line_topics[index] = topic
    return att.line_topics[index]


def speak_as_props(att: Attach, fid: str, lines) -> list:
    """SceneLines and Scenes: Cyrus's lines this carrier's script says, each through the talking activator the
    import makes at the carrier (in Cyrus's head, as Oblivion's announcer is), and the scene that speaks it.

    See: docs/commentary/tes5_import_dialogue.md#speaker-activator-construction
    """
    if not lines:
        return []
    ref = att.refs[fid]
    edid = next((ln[9:] for ln in ref if ln.startswith('EditorID=')), None)
    if edid is None:
        edid = f'RGSpeaker00{fid[2:]}'
        ref.append(f'EditorID={edid}')
    voice = f'RG{CYRUS}'
    scenes = []
    for index in sorted(lines):
        topic = line_topic(att, index)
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
    items = [s.people.items[i][0] if i in s.people.items else skyrim('XMarker') for i in range(max(s.items) + 1)]
    props = [('Flags', 'object', att.form_list('RGFlags', flags)), ('Items', 'object', att.form_list('RGItems', items)),
             ('KeptItems', 'objects', ','.join(items[i] for i in KEPT_ITEMS)),
             ('Lines', 'object', att.line_list), ('Shells', 'object', att.shell_list),
             ('Fireball', 'object', skyrim('TrapFirebolt01')), ('Breath', 'object', skyrim('VoiceFireBreath1')),
             ('Zap', 'object', skyrim('TrapSparks01')),
             ('MenuShow', 'objects', ','.join(att.menu_shows)),
             ('Mover', 'object', att.run.form_id(f'qust:{MOVEMENT_QUEST}')),
             ('Greeters', 'object', f'{GENERATED_PREFIX}{FORCE_GREET_QUEST}'),
             ('ClockBase', 'object', att.glob('RGClockBase'))]
    props += SoundWriter(att.run, att.form_list).properties(skyrim('XMarker'))
    pictures, att.counts['unreadable pictures'] = write_pictures(att.run, s.pictures, att.form_list, skyrim('XMarker'))
    props.append(('Pictures', 'object', pictures))
    props.append(('LogQuests', 'objects', ','.join(s.dialogue.log.form_ids())))
    att.run.out['QUST'].append((att.quest, [f'EditorID={SCRIPTS_QUEST}', 'FULL=Redguard Scripts', 'KeptItemAlias=Kept',
                                            f'DATA.Flags={START_GAME_ENABLED}', 'DATA.Priority=10']
                                + papyrus_lines(STATE_SCRIPT, props)))


def write_start(att: Attach) -> None:
    """RGStart (TMRgStart: ITEM.INI's start_item_list, player_total of each and at least one, the default weapon
    equipped) and the marker WORLD.INI starts Cyrus at, which TESGameSelect looks up by FormID.

    See: docs/commentary/tes4_export_redguard.md#new-game
    """
    ini = att.run.library.world_ini
    marker = _place(att, ini.start_world, ini.start_marker, 0)
    att.refs[marker].append(f'EditorID={START_MARKER}')
    start = [(i, max(1, int(att.s.items.get(i, {}).get('player_total') or 0))) for i in att.s.start_items]
    props = [('RG', 'object', att.quest), ('StartItems', 'ints', ','.join(str(i) for i, _ in start)),
             ('StartCounts', 'ints', ','.join(str(n) for _, n in start)), ('DefaultWeapon', 'int', str(att.s.default_weapon)),
             ('Clothes', 'object', att.form_list(START_CLOTHES, [skyrim(name) for name in CYRUS_WEARS]))]
    att.run.overhaul.lists[att.run.form_id(f'flst:{START_CLOTHES}')] = att.run.clothes[CYRUS]
    att.run.out['QUST'].append((att.run.form_id(f'qust:{START_QUEST}'), [f'EditorID={START_QUEST}', 'FULL=Redguard Start',
                                                                        'DATA.Flags=0', 'DATA.Priority=10']
                                + papyrus_lines('TMRgStart', props)))
