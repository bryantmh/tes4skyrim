"""Find a plugin's ambient NPC-to-NPC conversations.

Three kinds, all started by a HELLO line with a blank Link From:

* **rumor** -- one per pairing variable: a line sets it, the reply reads it.
  The greeting leads to the setter's topic directly, or through a question.
* **unpaired** -- per (entry topic, quest): the entry lines that set nothing.
* **family** -- per quest: starters that lead nowhere a rumor starts.  A
  family whose lines advance a quest is left to the NPCConv driver.

Each conversation is a builder: `build(steps)` walks it with that many topics
allowed past its forced opening, so a scene too large can be rebuilt shorter.
A starter that outranks the rumor greetings but never leads to one keeps its
speaker out of rumors, as Oblivion's pick would.

See: docs/commentary/tes5_import_ambient_conversations.md#what-is-converted
"""

import re
from collections import Counter, defaultdict, namedtuple

from .lines import NEXT_TARGET, ctda_fields
from .walk import Walk

#: TES4 GetIsID, and the CTDA flag that runs a condition on the listener.
FUNC_GET_IS_ID, CTDA_RUN_ON_TARGET = 72, 0x02

Conversation = namedtuple('Conversation', 'key edid name build steps')

#: Topics reachable past the forced opening: rumor, unpaired line, starter family.
RUMOR_STEPS, UNPAIRED_STEPS, FAMILY_STEPS = 2, 1, 6


def _edid_part(text: str) -> str:
    """An EditorID-safe fragment."""
    return re.sub(r'\W', '', text or '')


class Discovery:
    """The conversations of one plugin, and the starters that keep speakers out of rumors."""

    def __init__(self, walker, driver_heads: set):
        """Scan the graph; `driver_heads` are HELLO lines the NPCConv driver replays."""
        self.w = walker
        self.g = walker.graph
        self.driver_heads = driver_heads
        self.starters = self.w.pool(self.w.hello, None, {})
        self.entries = set()
        self.conversations = []
        self.rumor_greeting_priority = None
        self._hop_pools = None
        self._rumors()
        self._unpaired()
        self._families()
        self.conversations.sort(key=lambda c: c.key)

    def _add(self, key: str, name: str, build, steps: int) -> None:
        """Record one conversation with a unique EditorID."""
        edid = 'TES4AC' + _edid_part(name)
        taken = {c.edid for c in self.conversations}
        n = 1
        while edid in taken:
            n += 1
            edid = f'TES4AC{_edid_part(name)}{n}'
        self.conversations.append(Conversation(key, edid, name, build, steps))

    def _greeting(self, entry: int) -> tuple:
        """Starters whose Link To reaches `entry` and hand the turn to the other speaker."""
        return tuple(s for s in self.starters
                     if entry in s.link_to and s.next_speaker == NEXT_TARGET)

    def _opening(self, greet: tuple, spine: list):
        """A builder: the greeting, then forced (speaker, topic, lines) nodes, the last free."""
        def build(steps: int) -> Walk:
            """Walk this opening with `steps` topics allowed after it."""
            walk = Walk(self.w, steps)
            speaker, topic, lines = spine[-1]
            succ = walk.spine_parts(speaker, topic, lines)
            for speaker, topic, lines in reversed(spine[:-1]):
                succ = walk.spine(speaker, topic, lines, succ)
            walk.root = walk.spine(0, self.w.hello, greet, succ) if greet else succ
            return walk
        return build

    def _pairings(self) -> dict:
        """{(var, value): (setters, reply topics)} for every variable set and read."""
        setters, replies = defaultdict(list), defaultdict(set)
        for line in self.g.lines.values():
            for q, v, n in line.sets:
                if n:
                    setters[((q, v), n)].append(line)
            for var, t, comp in self.g.reads(line):
                if t >> 5 == 0 and comp:
                    replies[(var, int(comp))].add(line.topic)
        return {k: (setters[k], replies[k]) for k in setters if k in replies}

    def _rumors(self) -> None:
        """One conversation per pairing variable, setter topic and route in."""
        for (var, value), (setters, replies) in sorted(self._pairings().items()):
            ok = {s.fid for s in setters
                  if set(s.link_to) & replies and self.w.usable(s, {})}
            for topic in sorted({s.topic for s in setters if s.fid in ok}):
                self._rumor(var, value, topic, ok)

    def _hops(self) -> dict:
        """{entry topic: question lines there that set and read nothing and pass the turn}."""
        if self._hop_pools is None:
            self._hop_pools = {
                entry: self.w.pool(entry, self.w.hello, {}, keep=lambda h: (
                    h.next_speaker == NEXT_TARGET and not h.sets and not self.g.reads(h)))
                for entry in sorted({e for s in self.starters for e in s.link_to})}
        return self._hop_pools

    def _rumor(self, var: tuple, value: int, topic: int, ok: set) -> None:
        """The direct route to one setter topic, else each question route to it."""
        greet = self._greeting(topic)
        if greet:
            self._rumor_route(var, value, topic, ok, greet, None, ())
            return
        for entry, pool in self._hops().items():
            hops = tuple(h for h in pool if topic in h.link_to)
            greet = self._greeting(entry)
            if hops and greet:
                self._rumor_route(var, value, topic, ok, greet, entry, hops)

    def _rumor_route(self, var, value, topic, ok, greet, entry, hops) -> None:
        """Greeting -> [question] -> setter -> reply -> in-between -> goodbye."""
        setters = self.w.pool(topic, entry or self.w.hello, {}, keep=lambda s: s.fid in ok)
        if not setters:
            return
        spine = [(1, entry, hops), (0, topic, setters)] if entry else [(1, topic, setters)]
        self.entries.add(entry or topic)
        low = min(s.priority for s in greet)
        if self.rumor_greeting_priority is None or low < self.rumor_greeting_priority:
            self.rumor_greeting_priority = low
        quest = self.g.quest_edid.get(self._quest_of(var[0]), '')
        route = f'|{self.g.topic_edid.get(entry, "")}' if entry else ''
        self._add(f'R|{quest}|{var[1]}|{value}|{self.g.topic_edid.get(topic, "")}{route}',
                  f'{quest}{var[1]}{value if value != 1 else ""}',
                  self._opening(greet, spine), RUMOR_STEPS)

    def _quest_of(self, low24: int) -> int:
        """The raw quest FormID with these low 24 bits."""
        return next((q for q in self.g.quest_edid if q & 0xFFFFFF == low24), 0)

    def _unpaired(self) -> None:
        """One conversation per entry topic and quest of the lines that set nothing."""
        for entry in sorted(self.entries):
            greet = self._greeting(entry)
            lines = self.w.pool(entry, self.w.hello, {}, keep=lambda ln: (
                not ln.sets and not self.g.reads(ln)
                and not set(ln.link_to) & self.entries))
            by_quest = defaultdict(list)
            for line in lines:
                by_quest[line.quest].append(line)
            for quest, members in sorted(by_quest.items()):
                if not greet:
                    continue
                qedid = self.g.quest_edid.get(quest, '')
                name = self.g.topic_edid.get(entry, '')
                self._add(f'U|{name}|{qedid}', f'{qedid}{name}',
                          self._opening(greet, [(1, entry, tuple(members))]), UNPAIRED_STEPS)

    def _advances_quest(self, starter) -> bool:
        """Whether any line the starter's own quest can reach from it is not clean."""
        seen, frontier = set(), list(starter.link_to)
        while frontier:
            topic = frontier.pop()
            if topic in seen:
                continue
            seen.add(topic)
            for line in self.g.topics.get(topic, ()):
                if line.quest != starter.quest:
                    continue
                if not line.clean:
                    return True
                frontier.extend(line.link_to)
        return False

    def family_starter(self, line) -> bool:
        """A starter that continues, or greets with no speaker pinned: its own talk."""
        if set(line.link_to) & self.entries or line.link_from:
            return False
        return bool(line.link_to) or not _pins_speaker(line)

    def small_talk(self) -> dict:
        """{family key: its share of the greeting pick}, for families whose quest also greets toward rumors.

        See: docs/commentary/tes5_import_ambient_conversations.md#small-talk
        """
        rumors = Counter(ln.quest for ln in self.starters if set(ln.link_to) & self.entries)
        talk = Counter(ln.quest for ln in self.starters if self.family_starter(ln))
        return {f'F|{self.g.quest_edid.get(quest, "")}': talk[quest] / (talk[quest] + rumors[quest])
                for quest in rumors if talk[quest]}

    def _families(self) -> None:
        """One conversation per quest of starters that lead to no rumor."""
        by_quest = defaultdict(list)
        for line in self.starters:
            if (self.family_starter(line) and line.fid not in self.driver_heads
                    and not self._advances_quest(line)):
                by_quest[line.quest].append(line)
        for quest, members in sorted(by_quest.items()):
            qedid = self.g.quest_edid.get(quest, '')
            self._add(f'F|{qedid}', f'{qedid}Talk',
                      self._opening((), [(0, self.w.hello, tuple(members))]), FAMILY_STEPS)

    def blockers(self, groups) -> list:
        """The `groups` of each recorded family starter that outranks every rumor greeting and shares no quest with one."""
        floor = self.rumor_greeting_priority
        if floor is None:
            return []
        out, mixed = [], self.small_talk()
        for line in self.g.topics.get(self.w.hello, ()):
            if (line.priority <= floor or not self.family_starter(line)
                    or f'F|{self.g.quest_edid.get(line.quest, "")}' in mixed):
                continue
            if self.w.voices.get(line.fid & 0xFFFFFF) and self.w.translator.groups(line, {}) is not None:
                out.append(groups(line))
        return out


def _pins_speaker(line) -> bool:
    """Whether a line names its speaker: GetIsID(npc) == 1 on the subject."""
    for raw in line.conds:
        t, comp, func, _p1, _p2 = ctda_fields(raw)
        if func == FUNC_GET_IS_ID and not t & CTDA_RUN_ON_TARGET and t >> 5 == 0 and comp:
            return True
    return False
