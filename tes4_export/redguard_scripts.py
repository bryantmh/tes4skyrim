"""Redguard's object scripts as Papyrus: every scene's SOUP programs translated (redguard_papyrus) on the engine.

Ported from TamrielMerge's RgScripts.cs, permission granted. Each scene's programs are translated in WORLD.INI's
scene order, the island first; programs whose translation is the same for the same object are one script, named
`TMRg<scene>_<actor>` after the first scene that has it. The sources, with the engine (redguard_engine: TMRgSoup and
the scripts it runs on), go to the export's `papyrus` folder, which the scripts stage ships as written. What a script
needs resolved is resolved here (the context): its lines, the shells it opens, Cyrus's log, the places it sends Cyrus,
its items and pictures.
See: docs/commentary/tes4_export_redguard.md#scripts
"""

import shutil
from collections import Counter
from functools import cached_property
from pathlib import Path

from script_convert.context_setup import EXPORT_PAPYRUS

from .redguard_actors import CYRUS
from .redguard_acts import held, shown
from .redguard_ambience import sounding
from .redguard_casts import cast_of
from .redguard_chests import REPLACED
from .redguard_clutter import TAKEN
from .redguard_creatures import speaks
from .redguard_doors import PEOPLE, door_actors
from .redguard_events import ENGINE
from .redguard_groups import PERFORMING, clips, held_by, push_name, pushed
from .redguard_greetings import is_greeting, only_greeters
from .redguard_items import description_tags
from .redguard_lighting import TORCH_SCRIPT
from .redguard_papyrus import Translator, def_info, load_library
from .redguard_remains import Remains
from .redguard_routes import talk_starts
from .redguard_script import function_names, sentence_case, tag_string
from .redguard_weapons import item_ini_list, load_item_ini
from .redguard_world import place_point

#: ITEM.INI's list of the items Cyrus starts with, and the one he holds (his sabre).
START_LIST, DEFAULT_WEAPON = 'start_item_list', 'default_weapon_item'
#: Scripts acting on Cyrus rather than on their own object (as Redguard's player scripts did).
PLAYER_SCRIPTS = ('COMMON',)
NO_USE = 'INOUSE'
#: A line without a recording is shown this long per character, at least MIN_SHOWN seconds; a recorded one a moment more.
CHARS_PER_SECOND, MIN_SHOWN, AFTER_LINE = 14.0, 1.5, 0.3


# ----------------------------------------------------------------------------
# The run's scripts
# ----------------------------------------------------------------------------

class Scripts:
    """Every scene's translated programs and what their translation asked for (lines, shells, pictures)."""

    def __init__(self, run, people, dialogue, sites: dict):
        """`people` (redguard_actors.People), `dialogue` (redguard_dialogue.Dialogue) and every scene's Site."""
        self.run, self.people, self.dialogue, self.sites = run, people, dialogue, sites
        soup = run.library.soup_def()
        tasks, refs = def_info(soup)
        self.names = function_names(soup)
        self.translator = Translator(self.names, tasks, refs,
                                     load_library((ENGINE / 'TMRgSoup.psc').read_text(encoding='utf-8')))
        item_ini = run.library.files.read('item.ini').decode('latin1')
        self.items = load_item_ini(item_ini)
        self.start_items = item_ini_list(item_ini, START_LIST)
        self.default_weapon = (item_ini_list(item_ini, DEFAULT_WEAPON) or [0])[0]
        self.use_scripts = {f.get('use_script', '').upper() for f in self.items.values()} - {'', NO_USE}
        self.rtx = run.library.rtx_entries()
        self.lines, self.line_list = {}, []
        self.shells, self.pictures = [], []
        self.outputs, self.by_source = {}, {}

    def line(self, tag: int, speaker) -> tuple:
        """(RGLines index, text, seconds) of a line: the speaker's topic, else its recording; index -1 when silent."""
        key = (tag, speaker)
        if key not in self.lines:
            entry = self.rtx.get(tag_string(tag))
            text = self.dialogue.text(tag) or ''
            recorded = bool(entry and entry.audio_len and entry.rate)
            if not entry or not (speaker or recorded):
                seconds = max(MIN_SHOWN, len(text) / CHARS_PER_SECOND)
                self.lines[key] = (-1, text, seconds)
            else:
                seconds = (entry.audio_len / (entry.rate * max(1, entry.bits // 8)) if recorded
                           else max(MIN_SHOWN, len(text) / CHARS_PER_SECOND))
                self.line_list.append((tag, speaker, text))
                self.lines[key] = (len(self.line_list) - 1, text, seconds + AFTER_LINE)
        return self.lines[key]

    def shell(self, scene: str, program: str) -> int:
        """OpenShell's program in a scene as its RGShells index (one per scene and program); -1 when absent."""
        key = (scene, program.upper())
        if key in self.shells:
            return self.shells.index(key)
        if program.upper() not in self.run.library.scripts(scene)[0]:
            return -1
        self.shells.append(key)
        return len(self.shells) - 1

    def picture(self, file: str) -> int:
        """A screen picture's RGPictures index; -1 when the install has no such file."""
        rel = file.replace('\\', '/').strip().lower()
        if rel not in self.pictures:
            if not self.run.library.files.exists(rel):
                return -1
            self.pictures.append(rel)
        return self.pictures.index(rel)

    def item_text(self, item: int) -> str:
        """The first line of what an item's close-up says, '' when it has none."""
        tags = description_tags(self.rtx, item, self.items.get(item, {}))
        return sentence_case(self.rtx[tags[0]].text, self.dialogue.nouns) if tags else ''


class SceneContext:
    """What one scene's program asks of the run while it is translated (redguard_papyrus's context)."""

    def __init__(self, scripts: Scripts, scene: str, actor: str, speaker):
        """`speaker`: the NPC_ FormID saying the program's lines, None when not a person."""
        self.scripts, self.scene, self.actor, self.speaker = scripts, scene, actor, speaker
        self.acts_on_player = actor in PLAYER_SCRIPTS or actor in scripts.use_scripts

    def line(self, tag: int, cyrus: bool, other: str = '') -> tuple:
        """(index, text, seconds) of a line Cyrus, the object the call acts on (`other`) or the program's object says."""
        made = self.scripts.people.made
        speaker = self.speaker
        if other:
            speaker = made.get(other.upper()) if speaks(self.scripts.run.table, other.upper()) else None
        return self.scripts.line(tag, made.get(CYRUS) if cyrus else speaker)

    def greeting(self, tag: int) -> bool:
        """The line is a greeting of the program's person, said by the talk instead."""
        return is_greeting(self.actor, tag)

    def has_rtx(self, tag: int) -> bool:
        """The RTX has the tag."""
        return tag_string(tag) in self.scripts.rtx

    def shell(self, program: str) -> int:
        """OpenShell's program index."""
        return self.scripts.shell(self.scene, program)

    def cast(self, group, other: str = ''):
        """The spell cast with a pushed `group` (redguard_casts.cast_of) by the program's object, or by `other`."""
        return cast_of(other or self.actor, group)

    def person(self, other: str = '') -> bool:
        """Whether the program's object, or `other`, is a person or creature."""
        return (other or self.actor).upper() in self.scripts.people.made

    def pushed(self, group, times):
        """(name, seconds) of the animation clip a prop drawn with its groups plays, None for any other object."""
        if self.actor not in PERFORMING or None in (group, times):
            return None
        name = push_name(group, times)
        return name, clips(self.scripts.run.library, self.scene, self.actor)[name].seconds

    @cached_property
    def groups(self) -> dict:
        """The animation groups of the program's object."""
        return held_by(self.scripts.run.library, self.scene, self.actor)

    def held(self, group):
        """redguard_acts.held of the program's object."""
        return held(self.actor, group)

    def shown(self, group):
        """redguard_acts.shown of the program's object."""
        return shown(self.actor, group)

    def acted(self, group, times) -> float:
        """How long a person's or creature's pushed `group` takes in Redguard; 0 for a thing, or a group it has not."""
        if not self.person() or None in (group, times) or group not in self.groups:
            return 0.0
        return pushed(self.groups[group], times).seconds

    def item_text(self, item: int) -> str:
        """An item's description."""
        return self.scripts.item_text(item)

    def log_entry(self, tag: int):
        """(quest index, stage) of an entry of Cyrus's log, None when it has no text."""
        return self.scripts.dialogue.log_entry(tag)

    def log_mark(self, function: str):
        """The (quest index, stage) this script's call of `function` reaches without a log entry, else None."""
        return self.scripts.dialogue.log.script_mark(self.scene, self.actor, function)

    def load_world_is_door(self, _map, marker, set_by_script: bool) -> bool:
        """A load door where the object stands does LoadWorld; not a person sending Cyrus to a map they chose, nor
        a cutscene (no approach test), nor NOT_DOORS."""
        library = self.scripts.run.library
        objects = library.scene(self.scene).objects
        return not (set_by_script and self.actor in PEOPLE) and marker is not None and any(
            o.script.upper() == self.actor for o in objects) and self.actor in door_actors(library, self.scene)

    def flag_start(self, index: int) -> int:
        """The value one of Redguard's flags starts with."""
        return self.scripts.dialogue.flag_defs[index][1]

    def opens_door(self) -> bool:
        """The program's own load door opens only when it says so."""
        return (self.scene, self.actor) in self.scripts.run.load_doors

    def place(self, point: tuple) -> tuple:
        """A scene position (Redguard units) in Skyrim."""
        return place_point(point, self.scripts.sites[self.scene])

    def picture(self, file: str) -> int:
        """A screen picture's index."""
        return self.scripts.picture(file)


# ----------------------------------------------------------------------------
# Translating and writing
# ----------------------------------------------------------------------------

def export_scripts(run, people, dialogue, sites: dict) -> Scripts:
    """Translate every scene's programs; the sources are written by `write_sources`."""
    scripts = Scripts(run, people, dialogue, sites)
    order = sorted(sites, key=lambda s: (s != 'ISLAND', s))
    remains = Remains(run.library)
    for scene in order:
        unscripted = REPLACED | TAKEN.keys() | {TORCH_SCRIPT} | only_greeters(run.library, scene)
        for actor, program in sorted(run.library.scripts(scene)[0].items()):
            if (actor.upper() not in unscripted
                    and not sounding(run.library, scene, actor)):
                _translate(scripts, scene, actor, remains.without(program))
    counts = Counter()
    for output in scripts.by_source.values():
        counts.update(output.counts)
    print(f'[Redguard.esm] Scripts: {len(scripts.outputs)} programs in {len(order)} scenes as '
          f'{len(scripts.by_source)} Papyrus scripts, {sum(counts.values())} statements {dict(counts)}; '
          f'{len(scripts.line_list)} lines, {len(scripts.shells)} shells, {len(scripts.pictures)} pictures')
    return scripts


def _translate(scripts: Scripts, scene: str, actor: str, program) -> None:
    """One program's translation, shared with an earlier scene's when it comes out the same."""
    library, people = scripts.run.library, scripts.people
    calls = library.calls(scene)
    talks = actor in people.made and any(c.actor.upper() == actor and c.function == library.function_id('menuAddItem')
                                         for c in calls) and bool(talk_starts(
        program.body, library.function_id('PlayerLineUp'), library.function_id('menuNew')))
    placed = [o for o in library.scene(scene).objects if o.script.upper() == actor]
    alive = any(not o.model for o in placed) and speaks(scripts.run.table, actor)
    speaker = people.made.get(actor) if alive else None
    name = f'TMRg{_sanitize(scene)}_{_sanitize(actor)}'
    context = SceneContext(scripts, scene, actor, speaker)
    global_locals = range(len(program.locals)) if talks else ()
    output = scripts.translator.translate(name, f'Redguard {scene} {actor}: its SOUP script, converted.', program,
                                          context, talks, global_locals)
    output.use_items = scripts.translator.use_items_of(program.body)
    body = output.source.split('\n', 1)[1].split('\n', 1)[1]
    key = (actor, talks, speaker, bool(placed), body)
    scripts.outputs[(scene, actor)] = scripts.by_source.setdefault(key, output)


def _sanitize(text: str) -> str:
    """Letters, digits and underscores only."""
    return ''.join(ch for ch in text if ch.isalnum() or ch == '_')


def write_sources(scripts: Scripts, out_dir: str) -> int:
    """The engine and every translated script into `<out_dir>/papyrus`; how many scripts were written."""
    folder = Path(out_dir) / EXPORT_PAPYRUS
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    for engine in ENGINE.glob('*.psc'):
        shutil.copy2(engine, folder / engine.name)
    for output in scripts.by_source.values():
        (folder / f'{output.script_name}.psc').write_text(output.source, encoding='utf-8')
    return len(scripts.by_source)
