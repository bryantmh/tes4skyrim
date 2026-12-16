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
from pathlib import Path

from script_convert.context_setup import EXPORT_PAPYRUS

from .redguard_actors import CYRUS
from .redguard_doors import door_actors
from .redguard_papyrus import APPROXIMATE, NATIVE, Translator, def_info, load_library
from .redguard_script import function_names, sentence_case, tag_string
from .redguard_weapons import item_ini_list, load_item_ini
from .redguard_world import place_point

ENGINE = Path(__file__).with_name('redguard_engine')
#: ITEM.INI's list of the items Cyrus starts with, and the one he holds (his sabre).
START_LIST, DEFAULT_WEAPON = 'start_item_list', 'default_weapon_item'
#: Scripts acting on Cyrus rather than on their own object (as Redguard's player scripts did).
PLAYER_SCRIPTS = ('COMMON',)
#: Use scripts of items one drinks (Skyrim's own potion use shows the drinking).
DRINKS = ('IHEALTH', 'IIRONSK', 'ISTRENTH', 'IBLOOD', 'IMILK', 'IECTO', 'ISAP', 'IBOTWAT', 'IBOTALOE')
#: ITEM.INI types Skyrim holds by its own equip calls: a sword, the torch.
HELD_TYPES = ('1', '3')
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

    def hand_item(self, item: int) -> str:
        """What HandItem(n) is in Skyrim: an empty hand, a sword, the torch or a drink natively, else approximated."""
        fields = self.items.get(item)
        if item <= 0:
            return NATIVE
        if fields is None:
            return APPROXIMATE
        held = fields.get('type') in HELD_TYPES or fields.get('use_script', '').upper() in DRINKS
        return NATIVE if held else APPROXIMATE

    def item_text(self, item: int) -> str:
        """An item's description line, '' when it has none."""
        tag = self.items.get(item, {}).get('description', '')
        entry = self.rtx.get(tag) or next((e for t, e in self.rtx.items() if t.lower() == tag.lower()), None)
        return sentence_case(entry.text, self.dialogue.nouns) if entry and len(tag) == 4 else ''


class SceneContext:
    """What one scene's program asks of the run while it is translated (redguard_papyrus's context)."""

    def __init__(self, scripts: Scripts, scene: str, actor: str, speaker):
        """`speaker`: the NPC_ FormID saying the program's lines, None when not a person."""
        self.scripts, self.scene, self.actor, self.speaker = scripts, scene, actor, speaker
        self.acts_on_player = actor in PLAYER_SCRIPTS or actor in scripts.use_scripts

    def line(self, tag: int, cyrus: bool, other: str = '') -> tuple:
        """(index, text, seconds) of a line Cyrus, the object the call acts on (`other`) or the program's object says."""
        made = self.scripts.people.made
        speaker = made.get(other.upper()) if other else self.speaker
        return self.scripts.line(tag, made.get(CYRUS) if cyrus else speaker)

    def has_rtx(self, tag: int) -> bool:
        """The RTX has the tag."""
        return tag_string(tag) in self.scripts.rtx

    def shell(self, program: str) -> int:
        """OpenShell's program index."""
        return self.scripts.shell(self.scene, program)

    def item_text(self, item: int) -> str:
        """An item's description."""
        return self.scripts.item_text(item)

    def log_stage(self, tag: int) -> int:
        """Cyrus's log stage for an entry, shared with the dialogue."""
        return self.scripts.dialogue.log_stage(tag)

    def load_world_is_door(self, _map, marker, set_by_script: bool) -> bool:
        """A load door where the object stands does LoadWorld; not a person sending Cyrus to a map they chose, nor
        a cutscene (no approach test), nor NOT_DOORS."""
        person = self.actor in self.scripts.people.table['people']
        library = self.scripts.run.library
        objects = library.scene(self.scene).objects
        return not (set_by_script and person) and marker is not None and any(
            o.script.upper() == self.actor for o in objects) and self.actor in door_actors(library, self.scene)

    def place(self, point: tuple) -> tuple:
        """A scene position (Redguard units) in Skyrim."""
        return place_point(point, self.scripts.sites[self.scene])

    def hand_item(self, item: int) -> str:
        """HandItem's category."""
        return self.scripts.hand_item(item)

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
    for scene in order:
        for actor, program in sorted(run.library.scripts(scene)[0].items()):
            _translate(scripts, scene, actor, program)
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
    talks = actor in people.made and all(
        any(c.actor.upper() == actor and c.function == library.function_id(f) for c in calls)
        for f in ('menuAddItem', 'PlayerLineUp'))
    placed = [o for o in library.scene(scene).objects if o.script.upper() == actor]
    speaker = people.made.get(actor) if any(not o.model for o in placed) else None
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
