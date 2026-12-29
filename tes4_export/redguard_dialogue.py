"""Redguard's conversations as TES4 dialogue, with Redguard's own recordings as the voice files.

Ported from TamrielMerge's RgDialogue.cs (Conversation, AddPath, the globals and Cyrus's log), permission granted.
A conversation starts at the first PlayerLineUp whose code reaches a menu. Its menus' items are topics named by their
text: the main menu's listed whenever their conditions pass (DIAL DATA.Flags top-level), other menus' offered as
choices. Every route (redguard_routes) is a response on its topic: Cyrus's first line its prompt, the speaker's
lines its responses, a later line of Cyrus's a one-choice child topic; it ends in the next menu's topics as choices
or a goodbye. Conditions are globals, one per Redguard flag and actor variable; a response's result script sets
them, gives items, attacks and writes Cyrus's log (redguard_quests). An opening the speaker
starts is their GREETING.
See: docs/commentary/tes4_export_redguard.md#dialogue
"""

import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from core.worker_budget import worker_count

from .record_types.common import escape_value
from .record_types.morrowind_bark_conditions import RUN_ON_PLAYER, ctda
from .redguard_greetings import add_greetings, only_greeters, openers
from .redguard_merchants import wares
from .redguard_items import form_number
from .redguard_media import MOVIE_FILE
from .redguard_player_voice import write_player_voice
from .redguard_quests import QuestLog
from .redguard_rig import gesture_state, gestures
from .redguard_routes import EQ, MAX_ROUTES, Cursor, Talk, flag_jumps, follow, menu_items, talk_from
from .redguard_script import function_names, sentence_case, tag_string

#: TES4 condition functions and flags.
GET_ITEM_COUNT, GET_IS_ID, GET_GLOBAL_VALUE, GET_HEALTH_PERCENTAGE = 47, 72, 74, 430
OR_FLAG, RUN_ON_TARGET = 0x01, 0x02
#: TES4 CTDA operators by Redguard comparison (=, !=, <, >, <=, >=).
OPERATORS = (0x00, 0x20, 0x80, 0x40, 0xA0, 0x60)
#: TES4 INFO DATA.Flags: goodbye, and said once. DIAL DATA.Flags: top-level (listed whenever its conditions pass).
GOODBYE, SAY_ONCE, TOP_LEVEL = 0x01, 0x04, 0x02
#: TES4 QUST DATA.Flags: start game enabled.
START_GAME_ENABLED = 0x01
DIALOGUE_QUEST = 'RGDialogue'
#: The one DIAL every topic of a kind shares, by EditorID.
SHARED = {'greeting': 'GREETING', 'barter': 'Barter'}
#: Oblivion's engine-fixed Barter topic, and its DIAL DATA.Type (Service).
BARTER, SERVICE = '0000010F', 5


# ----------------------------------------------------------------------------
# The run's dialogue state
# ----------------------------------------------------------------------------

def place_name(the_map: int, marker: int) -> str:
    """The EditorID of the marker LoadWorld(map, marker) leads to."""
    return f'RGPlace{the_map}_{marker}'


def sanitize(text: str) -> str:
    """Letters and digits only, for an EditorID."""
    return re.sub(r'[^A-Za-z0-9]', '', text)


def pick_global(actor: str, menu: int) -> str:
    """The EditorID of the global a conversation menu's topics set to the item picked (-1 none).

    See: docs/commentary/tes4_export_redguard.md#speaker-starts
    """
    return f'RGPick{sanitize(actor)}{menu}'


class Dialogue:
    """The run's conversations: topics, globals, Cyrus's log and the voice lines to write."""

    def __init__(self, run, people):
        """Read the tables; `people` is redguard_actors.People after every person is made."""
        library = run.library
        self.run, self.people = run, people
        self.names, self.flag_defs = function_names(library.soup_def()), library.flags()
        self.rtx = library.rtx_entries()
        self.nouns = people.nouns
        self.log = QuestLog(run, self.rtx, self.nouns)
        self.quest = run.form_id(f'qust:{DIALOGUE_QUEST}')
        self.gestures = gestures(run)
        self.globals, self.edids = {}, set()
        #: Pick global -> the item of its menu that ends the conversation (the player leaving the dialogue).
        self.leaves = {}
        self.topics, self.voices, self.unhandled = [], [], Counter()
        self.items = people.items
        #: People with more ways through a topic than are kept.
        self.cut = []
        #: (INFO FormID, tag) of each response Cyrus's own line is the prompt of.
        self.picked = []
        #: (person, flag, value) of each talk a flag puts in place of the person's usual one.
        self.other_talks = []
        #: {NPC_ FormID: {tag: text}} of what Cyrus says to a person who only has a greeting for him.
        self.openers = {}
        #: {actor: {ITEM.INI index: Ware}} of each shop.
        self.shops = {}
        #: (map, marker, facing) every route's LoadWorld leads to; attach places their markers.
        self.places = set()

    def text(self, tag: int):
        """An RTX line in sentence case, None when the RTX has none."""
        entry = self.rtx.get(tag_string(tag))
        return sentence_case(entry.text, self.nouns) if entry else None

    def topic(self, edid: str, name, kind: str) -> dict:
        """A new topic ('top', 'choice', 'greeting' or 'barter'), its EditorID unique."""
        base, n = edid, 2
        while edid.upper() in self.edids:
            edid, n = f'{base}{n}', n + 1
        self.edids.add(edid.upper())
        topic = {'edid': edid, 'name': name, 'kind': kind, 'infos': []}
        self.topics.append(topic)
        return topic

    def global_for(self, key: str, actor_locals: list) -> str:
        """The GLOB EditorID standing for a flag ('F<i>') or an actor variable ('L:<actor>:<i>')."""
        if key not in self.globals:
            if key.startswith('F'):
                index = int(key[1:])
                name, initial = self.flag_defs[index] if index < len(self.flag_defs) else (key, 0)
                self.globals[key] = (f'RGFlag{sanitize(name)}', initial)
            else:
                _, actor, index = key.split(':')
                initial = actor_locals[int(index)] if int(index) < len(actor_locals) else 0
                self.globals[key] = (f'RGVar{sanitize(actor)}{index}', initial)
        return self.globals[key][0]

    def log_entry(self, tag: int):
        """(quest index, stage) of an AddLog entry, None when it has no text."""
        return self.log.entry(tag_string(tag))


def export_dialogue(run, people, scenes) -> Dialogue:
    """Every conversation of `scenes`, for `write_dialogue` to write after the scripts are made."""
    dialogue = Dialogue(run, people)
    add = run.library.function_id('menuAddItem')
    made = 0
    for scene in scenes:
        programs, calls = run.library.scripts(scene)
        for actor in sorted({c.actor.upper() for c in calls if c.function == add}):
            if actor in people.made and actor in programs:
                conversation = Conversation(dialogue, scene, programs[actor])
                made += conversation.build()
                dialogue.cut += [actor] if conversation.talk.cut else []
        for actor in sorted(only_greeters(run.library, scene) & people.made.keys()):
            add_greetings(Conversation(dialogue, scene, programs[actor]), again=True)
            said = openers(run.library, programs[actor])
            dialogue.openers[people.made[actor]] = {tag_string(tag): dialogue.text(tag) for tag in said}
            made += 1
    print(f'[Redguard.esm] Dialogue: {made} actors, {len(dialogue.topics)} topics, '
          f'{sum(len(t["infos"]) for t in dialogue.topics)} responses; '
          f'assumed: {dict(dialogue.unhandled.most_common(8))}')
    print(f'[Redguard.esm] Talks a flag puts in place of the usual: {dialogue.other_talks}')
    if dialogue.cut:
        print(f'[Redguard.esm] WARNING: ways through a topic left out (over {MAX_ROUTES}): {dialogue.cut}')
    return dialogue


def write_dialogue(dialogue: Dialogue, her, remarks: dict, out_dir) -> None:
    """The dialogue's records into `run.out` with `her` lines (HerLines), its voice files, and Cyrus's lines
    and `remarks` in `out_dir`."""
    write_records(dialogue)
    lead_barter(dialogue.run)
    write_voices(dialogue)
    cyrus = write_player_voice(dialogue.run.library, voice_root(dialogue.run), out_dir, her.write(dialogue.picked),
                               {**remarks, 'openers': dialogue.openers})
    print(f'[Redguard.esm] Dialogue written: {len(dialogue.voices)} voiced lines, {cyrus} responses to a line Cyrus says')


# ----------------------------------------------------------------------------
# One actor's conversation
# ----------------------------------------------------------------------------

class Conversation:
    """One actor's conversation: its menus as topic groups, followed from where the talk starts."""

    def __init__(self, dialogue: Dialogue, scene: str, program):
        """Prepare `program` (an actor's Program in `scene`) for following."""
        self.d, self.actor = dialogue, program.actor.upper()
        spot = next((o.position for o in dialogue.run.library.scene(scene).objects if o.script.upper() == self.actor),
                    None)
        self.talk = Talk(dialogue.names, self.actor, program, frozenset(dialogue.items),
                         position=spot and (spot[0], spot[2]), unhandled=dialogue.unhandled)
        self.locals = program.locals
        self.speaker = ctda(GET_IS_ID, int(dialogue.people.made[self.actor], 16))
        self.menus, self.pending, self.link_later, self.main = {}, [], [], -1
        #: The conditions a whole talk is under: the flag that chooses it from the person's others.
        self.under = []
        #: The address of the usual talk's start.
        self.begins = 0
        #: The menus of a shop's wares, whose topics stand beside the main menu's.
        self.wares = set()

    def build(self) -> bool:
        """Make the conversation's topics; False when none is found."""
        openings = self._openings()
        if self.main < 0:
            return False
        opened = self._talk(openings)
        add_greetings(self)
        self._fill()
        self._other_talks(self.menus[self.main] + opened)
        for info, menu in self.link_later:
            info['choices'] += [t['edid'] for t in self.menus.get(menu, [])]
        return True

    def _talk(self, openings: list) -> list:
        """Start the talk whose main menu is `self.main` with its openings; the topics these are on."""
        self.menu_topics(self.main)
        opened = {}
        for route in sorted(openings, key=lambda r: -len(r.conditions)):
            first = next((e for e in route.events if e[0] in ('npc', 'player')), None)
            if first:
                self.add_path(opened.get(first) or opened.setdefault(first, self._opening(first)), route, self.main)
        return list(opened.values())

    def _fill(self) -> None:
        """The topics of every menu named so far, and of those they name."""
        while self.pending:
            self._menu(self.pending.pop(0))

    def _other_talks(self, usual: list) -> None:
        """The talks a flag puts in place of the usual one, whose topics `usual` then ask for the flag's other values.

        See: docs/commentary/tes4_export_redguard.md#other-talks
        """
        for atom, to in flag_jumps(self.talk.program.body, max(self.talk.starts, default=self.begins)):
            at = self.talk.index.at.get(talk_from(self.talk, to))
            found = follow(self.talk, Cursor(at), {atom.key: atom.value}, []) if at else []
            menus = Counter(r.events[-1][1] for r in found if r.events[-1][0] == 'menu')
            if not menus or set(menus) & set(self.menus):
                continue
            for topic in usual:
                for info in topic['infos']:
                    info['conditions'].append(self.condition(atom.negated(), 0))
            self.main, self.under = menus.most_common(1)[0][0], [[atom]]
            for route in found:
                route.conditions = self.under + route.conditions
            self._talk(found)
            self._fill()
            self.d.other_talks.append((self.actor, atom.key, atom.value))

    def _opening(self, first: tuple) -> dict:
        """The topic an opening goes on: the speaker's greeting when they speak first, else a main-menu topic
        Cyrus's first line names."""
        if first[0] == 'npc':
            return self.d.topic(f'RG{sanitize(self.actor)}Hello', None, 'greeting')
        topic = self.d.topic(f'RG{sanitize(self.actor)}Open{sanitize(tag_string(first[1]))}',
                             self.d.text(first[1]) or '...', 'top')
        self.menus[self.main].append(topic)
        return topic

    def _openings(self) -> list:
        """The routes from the first talk start that reaches a menu, and that menu as the main one."""
        at = self.talk.index.at
        openings = []
        for entry in sorted(self.talk.starts):
            found = follow(self.talk, Cursor(at[entry]), {}, [])
            menus = Counter(r.events[-1][1] for r in found if r.events[-1][0] == 'menu')
            openings = openings or found
            if menus:
                self.main, self.begins = menus.most_common(1)[0][0], entry
                return found
        if self.talk.index.menus:
            self.main = self.begins = min(self.talk.index.menus)
            return [r for r in openings if r.events[-1][0] == 'menu']
        return openings

    def menu_topics(self, menu: int) -> list:
        """A menu's topic list, queueing the menu to be filled the first time it is named."""
        if menu not in self.menus:
            self.menus[menu] = []
            self.pending.append(menu)
        return self.menus[menu]

    def _menu(self, menu: int) -> None:
        """A topic per item of `menu`, a response per route its selection takes."""
        kind = 'top' if menu == self.main or menu in self.wares else 'choice'
        merchant = menu == self.main and 'services' in self.d.people.table['people'].get(self.actor, {}).get('merchant', {})
        for item in menu_items(self.talk, menu):
            stock = wares(self.talk, menu, item) if merchant else {}
            if stock:
                self.d.shops[self.actor] = stock
                routes = self._routes(item, menu)
                self._barter(item, routes)
                self._ask_of_wares(routes)
                continue
            topic = self.d.topic(f'RG{sanitize(self.actor)}{sanitize(tag_string(item.tag))}',
                                 self.d.text(item.tag) or tag_string(item.tag), kind)
            pick = pick_global(self.actor, menu)
            self.d.globals[('pick', pick)] = (pick, -1)
            routes = self._routes(item, menu)
            if menu in self.wares:
                routes = [r for r in routes if any(e[0] == 'player' for e in r.events)]
            if any(r.events[-1][0] == 'bye' for r in routes):
                self.d.leaves.setdefault(pick, item.index)
            for route in sorted(routes, key=lambda r: -len(r.conditions)):
                self.add_path(topic, route, menu, f'set {pick} to {item.index}')
            if topic['infos']:
                self.menus[menu].append(topic)
            else:
                self.d.topics.remove(topic)

    def _routes(self, item, menu: int) -> list:
        """Every route choosing `item` of `menu` takes."""
        known = {item.selection_key: item.index}
        known.update({c[0].key: c[0].value for c in item.conditions if len(c) == 1 and c[0].cmp == EQ})
        return follow(self.talk, item.after.clone(), known, item.conditions + (self.under if menu == self.main or menu in self.wares else []), menu)

    def _barter(self, item, routes: list) -> None:
        """The shop's item as lines of the Barter topic, whose end opens Skyrim's barter menu: Cyrus's line and the
        answer, once each, whatever Cyrus already owns.

        See: docs/commentary/tes4_export_redguard.md#merchants
        """
        topic = self.d.topic(f'RG{sanitize(self.actor)}{sanitize(tag_string(item.tag))}', None, 'barter')
        said = {}
        for route in routes:
            player, lines, effects = route_segments(route.events)[0]
            said.setdefault((player, tuple(lines)), (effects, []))[1].append(route.conditions)
        for (player, lines), (effects, met) in said.items():
            shared = [c for c in met[0] if all(c in other for other in met)
                      and not any(a.key.startswith('FN:HaveItem:') for a in c)]
            topic['infos'].append({'conditions': self.conditions(shared), 'prompt': self.d.text(player), 'player': player, 'lines': list(lines),
                                   'script': self.result_script(effects), 'choices': [], 'goodbye': False})

    def _ask_of_wares(self, routes: list) -> None:
        """What Cyrus asks of a shop's wares: what he says after the first answer, and the menu of the wares, as topics.

        See: docs/commentary/tes4_export_redguard.md#ware-talk
        """
        self.wares |= {r.events[-1][1] for r in routes if r.events[-1][0] == 'menu'} - {self.main}
        for menu in sorted(self.wares):
            self.menu_topics(menu)
        for route in routes:
            for player, lines, effects in route_segments(route.events)[1:]:
                topic = self.d.topic(f'RG{sanitize(self.actor)}Ask{sanitize(tag_string(player))}', self.d.text(player), 'top')
                topic['infos'].append({'conditions': self.conditions(route.conditions), 'prompt': self.d.text(player), 'player': player,
                                       'lines': lines, 'script': self.result_script(effects), 'choices': [], 'goodbye': False, 'once': True})

    def add_path(self, topic: dict, route, menu: int, pick: str = '') -> None:
        """A route as responses: the first on `topic`, each later line of Cyrus's in a child topic it offers.
        `pick`: the first response's result script records the menu item chosen first."""
        segments = route_segments(route.events)
        owner = topic
        for s, (player, lines, effects) in enumerate(segments):
            info = {'conditions': self.conditions(route.conditions) if s == 0 else [(self.speaker, '')], 'player': player,
                    'prompt': self.d.text(player) if player is not None else None, 'lines': lines,
                    'script': '\r\n'.join(filter(None, (pick if s == 0 else '', self.result_script(effects)))),
                    'choices': [], 'goodbye': False, 'once': menu in self.wares}
            owner['infos'].append(info)
            if s < len(segments) - 1:
                nxt = segments[s + 1][0]
                child = self.d.topic(f'RG{sanitize(self.actor)}Line{sanitize(tag_string(nxt))}',
                                     self.d.text(nxt) or '...', 'choice')
                info['choices'].append(child['edid'])
                owner = child
                continue
            end = route.events[-1]
            if end[0] == 'menu' and end[1] != self.main and end[1] not in self.wares:
                self.menu_topics(end[1])
                self.link_later.append((info, end[1]))
            info['goodbye'] = end[0] == 'bye'

    def conditions(self, clauses: list) -> list:
        """[(CTDA hex, run-on)]: the speaker, then each clause (its atoms or-ed)."""
        out, seen = [(self.speaker, '')], set()
        for clause in clauses:
            if tuple(clause) in seen:
                continue
            seen.add(tuple(clause))
            for i, atom in enumerate(clause):
                out.append(self.condition(atom, OR_FLAG if i < len(clause) - 1 else 0))
        return out

    def condition(self, atom, flags: int) -> tuple:
        """One atom as (CTDA hex, run-on): a global, the player's item count or health."""
        op = OPERATORS[atom.cmp]
        if atom.key.startswith('FN:HaveItem:'):
            item = self.d.items[int(atom.key.split(':')[2])][0]
            return ctda(GET_ITEM_COUNT, form_number(item), atom.value, op, 0, flags | RUN_ON_TARGET), RUN_ON_PLAYER
        if atom.key == 'FN:health:Player':
            return ctda(GET_HEALTH_PERCENTAGE, 0, atom.value / 100, op, 0, flags | RUN_ON_TARGET), RUN_ON_PLAYER
        edid = self.d.global_for(atom.key, self.locals)
        return ctda(GET_GLOBAL_VALUE, int(self.d.run.form_id(f'glob:{edid}'), 16), atom.value, op, 0, flags), ''

    def result_script(self, effects: list) -> str:
        """The TES4 result script doing a response's effects (the last value set per global)."""
        sets = {e[1]: e[2] for e in effects if e[0] == 'set'}
        lines = [f'set {self.d.global_for(k, self.locals)} to {v}' for k, v in sets.items()]
        for e in effects:
            if e[0] == 'give' and e[1] in self.d.items:
                verb = 'AddItem' if e[2] > 0 else 'RemoveItem'
                lines.append(f'player.{verb} {self.d.items[e[1]][1]} {abs(e[2])}')
            elif e[0] == 'log' and self.d.log_entry(e[1]):
                lines.append(self.d.log.set_stage(self.d.log_entry(e[1])))
        for e in effects:
            if e[0] == 'load':
                self.d.places.add(e[1:])
                lines.append(f'player.MoveTo {place_name(e[1], e[2])}')
        if any(e[0] == 'attack' for e in effects):
            lines.append('StartCombat player')
        lines += [f'PlayBink "{MOVIE_FILE.format(e[1])}" 1' for e in effects if e[0] == 'movie']
        return '\r\n'.join(lines)


def route_segments(events: list) -> list:
    """[(Cyrus's line tag or None, the speaker's line tags, effects)]: a new segment at each line of Cyrus's after
    the speaker has answered."""
    segments = []
    for event in events:
        kind = event[0]
        if kind == 'player':
            if segments and not segments[-1][1] and segments[-1][0] is None:
                segments[-1][0] = event[1]
            else:
                segments.append([event[1], [], []])
            continue
        if kind not in ('npc', 'log', 'set', 'give', 'attack', 'load', 'movie'):
            continue
        if not segments:
            segments.append([None, [], []])
        if kind == 'npc':
            segments[-1][1].append(event[1])
        else:
            segments[-1][2].append(event)
    return segments or [[None, [], []]]


# ----------------------------------------------------------------------------
# Records and voice files
# ----------------------------------------------------------------------------

def lead_barter(run) -> None:
    """Put this export's Barter lines, in order, before those Oblivion's own topic already has.

    See: docs/commentary/tes4_export_redguard.md#merchants
    """
    before = '00000000'
    for fid, lines in run.out['INFO']:
        if f'ParentDIAL={BARTER}' in lines:
            lines.append(f'Skyrim.PrevInfo={before}')
            before = fid


def write_records(d: Dialogue) -> None:
    """DIAL and INFO per topic, a GLOB per global, the dialogue quest and Cyrus's log."""
    run, topics = d.run, [t for t in d.topics if t['kind'] not in SHARED]
    shared = [t for kind in SHARED for t in d.topics if t['kind'] == kind]
    fids = {t['edid']: run.form_id(f'dial:{t["edid"]}') for t in topics}
    for edid in dict.fromkeys(SHARED[t['kind']] for t in shared):
        kind, fids[edid] = (SERVICE, BARTER) if edid == SHARED['barter'] else (0, run.form_id(f'dial:{edid}'))
        run.taken.add(fids[edid])
        run.out['DIAL'].append((fids[edid], _dial_lines(d, edid, edid, 0, kind=kind)))
    for t in topics:
        flags = TOP_LEVEL if t['kind'] == 'top' else 0
        said = ['ScriptSaid=1'] if t['kind'] == 'line' else []
        run.out['DIAL'].append((fids[t['edid']], _dial_lines(d, t['edid'], t['name'], flags, t.get('sites', ())) + said))
    for t in topics + shared:
        parent = fids[SHARED.get(t['kind'], t['edid'])]
        for n, info in enumerate(t['infos']):
            fid = run.form_id(f'info:{t["edid"]}:{n}')
            run.out['INFO'].append((fid, _info_lines(d, parent, info, fids)))
            if info.get('player') is not None:
                d.picked.append((fid, info['player']))
            d.voices += [(fid, i + 1, tag, t['edid'], info) for i, tag in enumerate(info['lines'])
                         if tag_string(tag) in d.rtx and d.rtx[tag_string(tag)].audio_len]
    for edid, initial in sorted(d.globals.values()):
        run.out['GLOB'].append((run.form_id(f'glob:{edid}'), [f'EditorID={edid}', 'FNAM.Type=l',
                                                               f'FLTV.Value={float(initial)}']))
    _quests(d)


def _dial_lines(d: Dialogue, edid: str, name: str, flags: int, sites=(), kind: int = 0) -> list:
    """A topic's DIAL keys: in the dialogue quest, of DATA.Type `kind`; `sites` its speak-as call sites.

    See: docs/commentary/tes5_import_dialogue.md#speaker-activator-construction
    """
    return [f'EditorID={edid}', 'QuestCount=1', f'Quest[0]={d.quest}', f'FULL={escape_value(name or "")}',
            f'DATA.Type={kind}', f'DATA.Flags={flags}'] + [f'SpeakAs[{k}]={site}' for k, site in enumerate(sorted(sites))]


def _info_lines(d: Dialogue, parent: str, info: dict, fids: dict) -> list:
    """A response's INFO keys."""
    lines = [f'ParentDIAL={parent}', 'DATA.DialogType=0', 'DATA.NextSpeaker=0',
             f'DATA.Flags={(GOODBYE if info["goodbye"] else 0) | (SAY_ONCE if info.get("once") else 0) | info.get("random", 0)}', f'QSTI.Quest={d.quest}']
    if info['prompt']:
        lines.append(f'RNAM={escape_value(info["prompt"])}')
    said = [d.text(tag) or '' for tag in info['lines']] or ['']
    lines.append(f'ResponseCount={len(said)}')
    for i, text in enumerate(said):
        lines += [f'Response[{i}].EmotionType=0', f'Response[{i}].EmotionValue=50',
                  f'Response[{i}].ResponseNumber={i + 1}', f'Response[{i}].ResponseText={escape_value(text)}',
                  f'Response[{i}].ActorNotes='] + ([] if text else [f'Response[{i}].Silent=1'])
    lines += [f'Response[{i}].Gesture={gesture_state(d.gestures[tag])}' for i, tag in enumerate(info['lines']) if tag in d.gestures]
    lines.append(f'ConditionCount={len(info["conditions"])}')
    for i, (raw, run_on) in enumerate(info['conditions']):
        lines.append(f'Condition[{i}].Raw={raw}')
        if run_on:
            lines.append(f'Condition[{i}].RunOn={run_on}')
    lines += ['SaidAgain=1'] if info.get('again') else []
    choices = [fids[c] for c in dict.fromkeys(info['choices']) if c in fids]
    lines += [f'ChoiceCount={len(choices)}'] + [f'Choice[{i}]={c}' for i, c in enumerate(choices)]
    if info['script']:
        lines.append(f'ResultScript={escape_value(info["script"])}')
    return lines


def _quests(d: Dialogue) -> None:
    """The dialogue quest (running from the start) and the quests of Cyrus's log."""
    d.run.out['QUST'].append((d.quest, [f'EditorID={DIALOGUE_QUEST}', 'FULL=Redguard Dialogue',
                                        f'DATA.Flags={START_GAME_ENABLED}', 'DATA.Priority=40']))
    d.log.write()


def voice_root(run) -> Path:
    """The folder of the plugin's voice files."""
    return run.meshes.parent / 'sound' / 'voice' / 'Redguard.esm'


def voice_folder(run, race: str, female: bool) -> Path:
    """Where the voice files of a race and sex go."""
    return voice_root(run) / race.title() / ('f' if female else 'm')


def write_voices(d: Dialogue) -> None:
    """Each recorded response line as `sound/voice/Redguard.esm/<race>/<m|f>/<quest>_<topic>_<INFO>_<n>.wav` for
    its speaker's race and sex.

    See: docs/commentary/tes4_export_redguard.md#creature-voices
    """
    speakers = {f.upper(): s for s, f in d.people.made.items()}
    d.run.library.rtx_entries()

    def write(line: tuple) -> None:
        """One line's file."""
        fid, n, tag, topic, info = line
        raw = bytes.fromhex(info['conditions'][0][0])
        folder = voice_folder(d.run, *d.people.voice_of(speakers[f'{int.from_bytes(raw[12:16], "little"):08X}']))
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f'{DIALOGUE_QUEST}_{topic}_{fid}_{n}.wav').write_bytes(d.run.library.recording(tag_string(tag)))
    with ThreadPoolExecutor(worker_count()) as pool:
        list(pool.map(write, d.voices))
