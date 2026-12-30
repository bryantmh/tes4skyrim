"""Redguard's people as NPC_ records placed where their scenes stand them.

An actor (MPOB kind 1, no model) is its script; its RAHD record names its body
model (the first of its RAAN animation models) and RAAT its attributes. Named
people (redguard_actors.json `people`) become one NPC each, placed once in
their home scene; guards, thugs and pirates (`kinds`) one NPC per script, so
faces vary. Faces, outfits and races are stand-ins picked per person; skin and
hair colors are measured from the head of the Redguard body.
See: docs/commentary/tes4_export_redguard.md#people
"""

import struct
from dataclasses import dataclass, replace
from functools import partial
from statistics import median

from .record_types.common import escape_value
from .record_types.morrowind_actors import RACE_FORMIDS
from .redguard_containers import leveled
from .redguard_creatures import own_lines, place_corpses, wear_lines
from .redguard_crime import TOWN_GUARDS, guard_lines
from .redguard_fighters import combat_sections, fighter_level, stat_lines
from .redguard_scene import to_skyrim_dir
from .redguard_remains import Remains, carried
from .redguard_soup import ACTOR_PREFIX, ACTOR_SIZE, tests_own
from .redguard_groups import idle_frames
from .redguard_items import export_items
from .redguard_script import proper_nouns
from .redguard_rig import RIGGED, rig_id, write_rig
from .redguard_weapons import export_weapons, load_item_ini
from .redguard_world import ref_lines
from .redguard_wardrobe import export_wardrobe

#: MPOB kind of an actor or scripted prop.
ACTOR_KIND = 1
#: Cyrus, the player: his recorded lines are a voice NPC's (never placed), said through a talking activator.
CYRUS = 'CYRUS'
#: TES5 combat reaction Friend: members never fight one another, and none helps another (they help allies only).
FRIEND = 3
#: RAHD offsets: the actor's first animation model in RAAN, and its name.
RAAN_OFFSET, NAME_AT = 41, 4
#: RAAN entry: a 4-byte frame count and a kind byte before the model path.
RAAN_PATH = 5
#: Bytes of attributes per actor in RAAT.
ATTR_BYTES = 256
#: Bytes per actor in RAEX, and where its first taunt is.
EXTRA_BYTES, TAUNT_AT = 30, 16
#: The voice folder of those who stand on another game's actor: the import files it by that actor's voice type.
CREATURE_VOICE = ('creature', False)
#: TES4 ACBS flags: female, essential, and never offering Oblivion's Rumors topic.
FEMALE, ESSENTIAL, NO_RUMORS = 0x1, 0x2, 0x2000
#: Share of the body's height, from the top, that is its head.
HEAD_SHARE = 0.14
#: Share of the head, from the top, read as hair.
HAIR_SHARE = 0.3
#: Share of the head, from the top, down to which the face is read as skin (below it, beards and chins).
BROW_TO_NOSE = 0.6
#: Share of the head's depth, from the front (+Y: Redguard bodies face it), read as the face.
FRONT_SHARE = 0.35
#: Skill range an attack or defense skill (Redguard 50..127) maps onto: Skyrim's 15..50.
SKILL_LOW, SKILL_HIGH, RG_SKILL_LOW, RG_SKILL_HIGH = 15, 50, 50, 127
#: Level of a person Redguard gives no health (never fights).
CIVILIAN_LEVEL = 5
#: The AI keys of everyone but a town guard.
CIVIL_AI = ['AIDT.Aggression=0', 'AIDT.Confidence=50', 'AIDT.Responsibility=50']
#: TES4 FACT DATA.Flags: hidden, evil (a crime against its members is none).
HIDDEN, EVIL = 1, 2


@dataclass
class Actor:
    """One actor of a scene: its body model and its attribute bytes."""
    body: str
    attrs: bytes
    #: The first of its COMBAT.INI taunts (attr_num_taunts counts them).
    first_taunt: int = 0


def attribute_names(soup_def: str) -> list:
    """SOUP386.DEF's attr_* names in index order (aliases, `a = b`, take no index)."""
    names, started = [], False
    for line in soup_def.splitlines():
        word = line.split(';')[0].strip()
        started = started or word.startswith('attr_active')
        if started and not word.startswith('attr_'):
            break
        if started and '=' not in word:
            names.append(word)
    return names


def scene_actors(rgm: bytes, sections: dict) -> dict:
    """{script (upper): Actor} from a scene's RAHD, RAAN, RAAT and RAEX."""
    if 'RAHD' not in sections or 'RAAN' not in sections:
        return {}
    rahd, (raan, raan_len) = sections['RAHD'][0], sections['RAAN']
    (raat, raat_len), (raex, raex_len) = sections.get('RAAT', (0, 0)), sections.get('RAEX', (0, 0))
    out = {}
    for i in range(struct.unpack_from('<i', rgm, rahd)[0]):
        r = rahd + ACTOR_PREFIX + i * ACTOR_SIZE
        name = rgm[r + NAME_AT:r + NAME_AT + 9].split(b'\0')[0].decode('latin1').strip().upper()
        at = struct.unpack_from('<i', rgm, r + RAAN_OFFSET)[0]
        path = rgm[raan + at + RAAN_PATH:raan + min(at + 64, raan_len)].split(b'\0')[0].decode('latin1')
        body = path.replace('\\', '/').rsplit('/', 1)[-1].split('.')[0].upper() if 0 <= at < raan_len else ''
        attrs = rgm[raat + i * ATTR_BYTES:raat + (i + 1) * ATTR_BYTES] if (i + 1) * ATTR_BYTES <= raat_len else b''
        extra = raex + i * EXTRA_BYTES + TAUNT_AT if (i + 1) * EXTRA_BYTES <= raex_len else None
        out.setdefault(name, Actor(body, attrs, struct.unpack_from('<h', rgm, extra)[0] if extra else 0))
    return out


def animation_models(rgm: bytes, sections: dict, script: str) -> list:
    """The names of every model file the actor `script` is drawn from, in the order its frames are numbered."""
    rahd, (raan, raan_len) = sections['RAHD'][0], sections['RAAN']
    records = [rahd + ACTOR_PREFIX + i * ACTOR_SIZE for i in range(struct.unpack_from('<i', rgm, rahd)[0])]
    starts = [struct.unpack_from('<i', rgm, r + RAAN_OFFSET)[0] for r in records]
    names = [rgm[r + NAME_AT:r + NAME_AT + 9].split(b'\0')[0].decode('latin1').strip().upper() for r in records]
    start = starts[names.index(script)]
    end = min((s for s in starts if s > start), default=raan_len)
    out, at = [], raan + start
    while at < raan + end:
        path = rgm[at + RAAN_PATH:rgm.index(b'\0', at + RAAN_PATH)]
        out.append(path.decode('latin1').replace('\\', '/').rsplit('/', 1)[-1].split('.')[0].upper())
        at += RAAN_PATH + len(path) + 1
    return out


def animation_frames(library, scene: str, script: str) -> list:
    """Every frame's vertices (Redguard's axes) as the actor's groups number them, over all its model files."""
    models = [library.model(scene, name) for name in
              animation_models(library.files.read(f'maps/{scene}.RGM'), library.scene(scene).sections, script)]
    return [pose for model in models if model for pose in (model.vertices, *model.frames)]


def idle_pose(library, scene: str, script: str, model):
    """`model`, the body of the scene's actor `script`, in the first frame of the group that actor idles in."""
    shown, poses = idle_frames(library, scene, script)[:1], animation_frames(library, scene, script)
    if not shown or shown[0] >= len(poses) or len(poses[shown[0]]) != len(model.vertices):
        return model
    return replace(model, vertices=poses[shown[0]])


def _lowest(library, scene: str, script: str) -> float:
    """How far over the actor's origin its lowest point is in the pose it idles in: it may kneel, or hang in the air.

    See: docs/commentary/tes4_export_redguard.md#on-its-feet
    """
    poses = animation_frames(library, scene, script)
    shown = idle_frames(library, scene, script)[:1]
    pose = poses[shown[0]] if shown and shown[0] < len(poses) else poses[0] if poses else ()
    return min((to_skyrim_dir(v)[2] for v in pose), default=0.0)


class People:
    """The run's people: attribute indexes, the table, each scene's actors, and what is already made."""

    def __init__(self, run, weapons: dict):
        """`weapons` is {ITEM.INI index: WEAP FormID}."""
        self.run, self.weapons = run, weapons
        self.table = run.table
        self.attr = {n: i for i, n in enumerate(attribute_names(
            run.library.files.read('soup386/soup386.def').decode('latin1')))}
        self.attacks = combat_sections(run.library.files.read('combat.ini').decode('latin1'), 'attack')
        self.made, self.colors, self.voices = {}, {}, {}
        self.items, self.nouns = {}, set()
        #: The people whose script, or a double's, tests its own death (Vandar's yields after it), in any scene.
        self.mortal = set()
        #: {person or creature: the program that has Cyrus search the body}, from the first scene that has one.
        self.searched = {}
        #: {scene: {script: Actor}}, and each script's Actor in the first scene that lists it.
        self.scenes, self.own = {}, {}

    def value(self, actor: Actor, name: str) -> int:
        """An attribute's starting value (0 when the actor has none)."""
        index = self.attr[name]
        return actor.attrs[index] if index < len(actor.attrs) else 0

    def remains(self, script: str) -> list:
        """[(FormID, count)] the body of `script` holds for the search its script had."""
        program = self.searched.get(script)
        return carried(self.run, Remains(self.run.library), program, self.items, f'RGRemains{script}') if program else []

    def voice_of(self, script: str) -> tuple:
        """(race, whether a woman's) of a script's recordings: a creature has no race of ours."""
        return self.voices.get(script) or CREATURE_VOICE

    def entry_for(self, script: str):
        """(table entry, kind or None) for an actor's script, or None when the table does not place it.

        See: docs/commentary/tes4_export_redguard.md#doubles
        """
        person = self.table['people'].get(self.table['doubles'].get(script, script))
        if person is not None:
            return person, None
        kind = next((k for k in self.table['kinds'] + self.table['creatures'] if script.startswith(k['prefix'])), None)
        return (kind, kind) if kind else None


def head_colors(library, scene: str, body: str) -> tuple:
    """(skin, hair) median (r, g, b) of a body's head: the face's front from hairline to nose, the top and back."""
    model = library.model(scene, body)
    if model is None or not model.vertices:
        return None, None
    pts = [to_skyrim_dir(v) for v in model.vertices]
    top = max(p[2] for p in pts)
    band = (top - min(p[2] for p in pts)) * HEAD_SHARE
    head = [f for f in model.faces if f.vertices and min(pts[i][2] for i in f.vertices) >= top - band]
    ys = [pts[i][1] for f in head for i in f.vertices]
    if not head:
        return None, None
    front = max(ys) - (max(ys) - min(ys)) * FRONT_SHARE
    skin, hair = [], []
    for face in head:
        y, z = (sum(pts[i][k] for i in face.vertices) / len(face.vertices) for k in (1, 2))
        color = _face_color(library, library.scene_palette(scene), face)
        if color and (z > top - band * HAIR_SHARE or y < front):
            hair.append(color)
        elif color and z > top - band * BROW_TO_NOSE:
            skin.append(color)
    return _median(skin), _median(hair)


def _face_color(library, palette: str, face):
    """A face's flat color, or its image's mean opaque color through the palette."""
    if face.solid:
        return tuple(library.palette(palette)[face.color])
    found = library.image_rgba(face.bank, face.image, palette)
    if found is None:
        return None
    raw = found[2]
    pixels = [raw[i:i + 3] for i in range(0, len(raw), 4) if raw[i + 3]]
    return tuple(sum(p[c] for p in pixels) // len(pixels) for c in range(3)) if pixels else None


def _median(colors: list):
    """Each channel's median of (r, g, b) colors, or None."""
    return tuple(int(median(c[k] for c in colors)) for k in range(3)) if colors else None


def _pick(options: list, script: str) -> str:
    """One of a kind's options, the same for a script every run."""
    return options[sum(map(ord, script)) % len(options)] if options else ''


def skill_rank(value: int) -> int:
    """A Redguard attack or defense skill on Skyrim's NPC skill range."""
    share = (min(max(value, RG_SKILL_LOW), RG_SKILL_HIGH) - RG_SKILL_LOW) / (RG_SKILL_HIGH - RG_SKILL_LOW)
    return round(SKILL_LOW + share * (SKILL_HIGH - SKILL_LOW))


def is_female(people: People, data: dict, actor: Actor) -> bool:
    """Whether the table or the actor's attr_woman makes the person a woman."""
    return data.get('female', False) or bool(people.value(actor, 'attr_woman'))


def npc_lines(people: People, script: str, scene: str, entry: tuple, actor: Actor) -> list:
    """An NPC's keys: name, race, sex, stats, weapon, outfit and face."""
    data, kind = entry
    female = is_female(people, data, actor)
    flags = (FEMALE if female else 0) | (ESSENTIAL if kind is None and data.get('essential', True) and script not in people.mortal else 0)
    level = fighter_level(people, script)
    lines = [f'EditorID=RG{script}', f'FULL={escape_value(data["name"])}',
             f'RNAM.Race={RACE_FORMIDS[data["race"]]:08X}', f'ACBS.Flags={flags | NO_RUMORS}',
             'StandsStill=1']
    lines += stat_lines(level) if level else [
        f'ACBS.Level={CIVILIAN_LEVEL}', f'DATA.Blade={skill_rank(people.value(actor, "attr_attack_skill"))}',
        f'DATA.Block={skill_rank(people.value(actor, "attr_defense_skill"))}']
    outfit = data.get('outfit') or _pick(data.get('outfits', []), script)
    lines += [f'SkyrimOutfit={outfit}'] if outfit else []
    lines += wear_lines(data)
    lines += [f'Rig={rig_id(people.run)}'] if script in RIGGED else []
    lines += [f'Height={data["height"]}'] if 'height' in data else []
    lines += guard_lines(people.run) if script in TOWN_GUARDS else CIVIL_AI
    lines += faction_lines(people.run, kind is not None and script not in TOWN_GUARDS)
    weapon = people.weapons.get(people.value(actor, 'attr_weapon'))
    lines += item_lines([(weapon, 1)] * bool(weapon) + people.remains(script))
    return lines + face_lines(people, script, scene, data, actor)


def item_lines(held: list) -> list:
    """The inventory keys of an actor holding the [(FormID, count)] of `held`."""
    return [f'ItemCount={len(held)}'] * bool(held) + [
        line for i, (fid, n) in enumerate(held) for line in (f'Item[{i}].FormID={fid}', f'Item[{i}].Count={n}')]


def face_lines(people: People, script: str, scene: str, data: dict, actor: Actor) -> list:
    """The `Face*` keys: hair and beard picks, skin and hair color (the table's, else measured off the head), sliders."""
    key = (scene, actor.body)
    if key not in people.colors:
        people.colors[key] = head_colors(people.run.library, scene, actor.body)
    skin, hair = people.colors[key]
    hair_pick = data['hair'] if 'hair' in data else _pick(data.get('hairs', []), script)
    beard = data.get('beard', _pick(data.get('beards', []), script))
    lines = [f'FaceHair={hair_pick}', f'FaceBeard={beard}']
    for name, color in (('FaceSkin', data.get('skin', skin)), ('FaceHairColor', data.get('hair_color', hair))):
        if color:
            lines.append(f'{name}={",".join(map(str, color))}')
    return lines + [f'FaceMorph.{k}={v}' for k, v in data.get('morph', {}).items()]


def listed(table: dict, script: str) -> bool:
    """Whether the people table places `script` as an actor: a person, a person's double, or a kind or creature."""
    return (script in table['people'] or script in table['doubles']
            or any(script.startswith(k['prefix']) for k in table['kinds'] + table['creatures']))


def person_doubles(table: dict, actors: list) -> dict:
    """{script: person} of actors playing a person under another script (START's SBRENNAN is BRENNAN).

    `actors` holds each scene's `scene_actors`. A double's script contains the person's own and it wears the
    person's body (RAAN), as every such actor does.
    See: docs/commentary/tes4_export_redguard.md#doubles
    """
    bodies = {}
    for scene in actors:
        for script, actor in scene.items():
            if script in table['people'] and actor.body:
                bodies.setdefault(script, actor.body)
    return {script: person for scene in actors for script, actor in scene.items() for person in table['people']
            if script not in table['people'] and person in script and bodies.get(person) == actor.body}


def place_people(run, scene: str, site, people: People) -> None:
    """Every person and generic actor `scene` stands, as NPC_ records (made once) and ACHR references."""
    library = run.library
    actors = people.scenes[scene]
    for index, item in enumerate(library.scene(scene).objects):
        script = item.script.upper()
        entry = people.entry_for(script) if item.kind == ACTOR_KIND and not item.model else None
        if entry is None or script not in actors:
            continue
        key = people.table['doubles'].get(script, script)
        if key not in people.made and 'template' in entry[0]:
            people.made[key] = _creature(run, entry[0], _carried_over(run, entry[0]) + people.remains(key) if 'carries' in entry[0] else ())
        elif key not in people.made:
            own = people.own.get(key, actors[script])
            people.made[key] = run.form_id(f'npc_:{key}')
            people.voices[key] = (entry[0]['race'], is_female(people, entry[0], own))
            run.out['NPC_'].append((people.made[key], npc_lines(people, key, scene, entry, own)))
            _dress(run, people.made[key], key, entry[1])
        people.made[script], people.voices[script] = people.made[key], people.voices.get(key)
        _place_actor(run, site, (scene, index), people.made[script], item)


def _dress(run, fid: str, script: str, kind) -> None:
    """Note what the overhaul's plugin puts on the actor `fid`: its script's garments, else its kind's."""
    clothes = run.clothes.get(script) or run.clothes.get(kind['prefix'] if kind else '')
    if clothes:
        run.overhaul.outfits[fid] = clothes


def _carried_over(run, kind: dict) -> list:
    """[(FormID, count)] a kind's template holds (`carries`), which a list of its own would replace.

    Skyrim's weapon lists (`one_of`: one of them each) and its other `skyrim` items, and Oblivion's by EditorID.
    See: docs/commentary/tes4_export_redguard.md#remains
    """
    own = kind['carries']
    arms = [(f'Skyrim:{fid}', 1) for fid in own.get('one_of', ())]
    return ([(leveled(run, f'RGArms{kind["prefix"]}', 0, 0, arms), 1)] * bool(arms)
            + [(f'Skyrim:{fid}', 1) for fid in own.get('skyrim', ())]
            + [(run.oblivion[edid], 1) for edid in own.get('oblivion', ()) if run.oblivion])


def _creature(run, kind: dict, held=()) -> str:
    """A creature kind's NPC_ (made once), standing on Oblivion's creature or leveled list, else on a Skyrim.esm actor.

    A stand-in takes the kind's name; Oblivion's variants keep their own unless the kind is `named`. `held`: the
    [(FormID, count)] it has in place of its template's inventory.

    See: docs/commentary/tes4_export_redguard.md#creatures
    """
    key = f'npc_:kind:{kind["prefix"]}'
    if key.lower() not in run.derived:
        borrowed = run.oblivion and 'oblivion' in kind
        lines = [f'EditorID=RG{kind["prefix"].replace("_", "")}Kind',
                 *([] if borrowed and not kind.get('named') else [f'FULL={escape_value(kind["name"])}']),
                 f'Template={run.oblivion[kind["oblivion"]] if borrowed else "Skyrim:" + kind["template"]}'] + ([] if kind['hostile'] else ['TemplatePeaceful=1'])
        run.out['NPC_'].append((run.form_id(key), lines + own_lines(kind) + item_lines(held) + faction_lines(run, kind['hostile'])))
        _dress(run, run.form_id(key), kind['prefix'], None)
    return run.form_id(key)


def faction_lines(run, hostile: bool) -> list:
    """The `Faction*` keys of a Redguard actor's one faction (both made once): the people's, or, for those who hunt
    Cyrus, one no crime counts against. All are friends.

    See: docs/commentary/tes4_export_redguard.md#one-faction
    """
    keys = ('fact:actors', 'fact:enemies')
    if keys[0] not in run.derived:
        fids = [run.form_id(key) for key in keys]
        friends = [f'Relation[{i}].{k}' for i, fid in enumerate(fids)
                   for k in (f'Faction={fid}', 'Disposition=100', f'Reaction={FRIEND}')]
        for fid, edid, flags in zip(fids, ('RGActors', 'RGEnemies'), (HIDDEN, HIDDEN | EVIL)):
            run.out['FACT'].append((fid, [f'EditorID={edid}', 'RelationCount=2', *friends, f'DATA.Flags={flags}']))
    return ['FactionCount=1', f'Faction[0].FormID={run.form_id(keys[hostile])}', 'Faction[0].Rank=0']


def _place_actor(run, site, where: tuple, base: str, item) -> None:
    """An ACHR on its feet or knees (Redguard places an actor by its body's origin), turned only about Z."""
    scene, index = where
    x, y, z = item.position
    lines = ref_lines(base, site, (x, y - _lowest(run.library, scene, item.script.upper()), z), item.rotation)
    run.out['ACHR'].append((run.form_id(f'{scene}:mpob-actor:{index}'), [ln for ln in lines if not ln.startswith(('RotX=', 'RotY='))]
                            + ['RotX=0.0', 'RotY=0.0']))


def write_preset(run, face: dict) -> None:
    """Cyrus's face as one more of the race menu's Redguard presets.

    See: docs/commentary/tes4_export_redguard.md#new-character
    """
    run.out['XPRE'].append((run.form_id(f'npc_:{CYRUS}:preset'), [
        f'EditorID=RG{CYRUS}Preset', 'FULL=Cyrus', f'Copied={face["copied"]}', f'Race={face["race"]}', f'Parts={",".join(face["parts"])}', f'HairColor={face["hair_color"]}', f'Skin={face["skin"]}',
        f'Morphs={",".join(map(str, face["morphs"]))}']))


def export_people(run, sites: dict) -> People:
    """Weapons, then every scene's people in WORLD.INI order (a person stands in every scene that lists them)."""
    items = load_item_ini(run.library.files.read('item.ini').decode('latin1'))
    weapons = export_weapons(run, items)
    people = People(run, weapons)
    run.clothes = export_wardrobe(run.overhaul)
    people.nouns = proper_nouns((e.text for e in run.library.rtx_entries().values()),
                                [p['name'] for p in people.table['people'].values()])
    people.items = export_items(run, items, weapons, people.nouns)
    people.made[CYRUS] = run.form_id(f'npc_:{CYRUS}')
    people.voices[CYRUS] = ('redguard', False)
    run.out['NPC_'].append((people.made[CYRUS], [f'EditorID=RG{CYRUS}', 'FULL=Cyrus',
                                                 f'RNAM.Race={RACE_FORMIDS["redguard"]:08X}', 'ACBS.Flags=0']))
    write_preset(run, people.table['preset'])
    order = sorted(sites, key=lambda s: min(m.map_id for m in run.library.world_ini.maps.values() if m.scene == s))
    dead = run.library.function_id('isDead')
    people.mortal = {people.table['doubles'].get(name, name) for scene in order for name, program in run.library.scripts(scene)[0].items()
                     if tests_own(program.body, dead)}
    remains = Remains(run.library)
    for scene in order:
        for name, program in run.library.scripts(scene)[0].items():
            if remains.search(program.body):
                people.searched.setdefault(people.table['doubles'].get(name, name), program)
    people.scenes = {scene: scene_actors(run.library.files.read(f'maps/{scene}.RGM'), run.library.scene(scene).sections)
                     for scene in order}
    for actors in people.scenes.values():
        people.own = actors | people.own
    for scene in order:
        place_people(run, scene, sites[scene], people)
        place_corpses(run, scene, sites[scene], partial(_creature, run))
    write_rig(run)
    return people
