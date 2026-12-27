"""Oblivion's NPC-to-NPC walk, unrolled into a graph of decision nodes.

At a node one speaker picks among topics; each topic's lines are split into
parts by what happens after them (who speaks next, the Link To topics, the
Goodbye flag, the variables set), and every part leads to its own node.  A
node whose options all fail falls back to GOODBYE, and a goodbye that links
to GOODBYE hands back to the other speaker once.  Nodes with the same pools
and state are shared, so one goodbye tail serves every path that reaches it.

See: docs/commentary/tes5_import_ambient_conversations.md#the-walk
"""

from collections import namedtuple

from .lines import FLAG_GOODBYE, FLAG_RANDOM, NEXT_EITHER, NEXT_SELF

Node = namedtuple('Node', 'speaker options spine state')
Option = namedtuple('Option', 'topic parts fallback')
Part = namedtuple('Part', 'lines weights next')

#: Most decision nodes a walk may hold; every node costs at least one scene phase.
MAX_NODES = 62


class WalkTooBig(Exception):
    """A walk grew past what one scene can hold."""


class Walker:
    """Pools of usable lines, shared by every conversation of a plugin.

    `voices` maps a source INFO's low 24 bits to the VTYP FormIDs that hold a
    recording of it; `all_voices` is every voice type a conversation can hold.
    """

    def __init__(self, graph, translator, voices: dict, all_voices: frozenset):
        """Bind the graph, the condition translator and the recording census."""
        self.graph = graph
        self.translator = translator
        self.voices = voices
        self.all_voices = all_voices
        self.any = graph.topic('ANY')
        self.goodbye = graph.topic('GOODBYE')
        self.hello = graph.topic('HELLO')
        self._pools = {}

    def usable(self, line, state: dict) -> bool:
        """Clean, recorded, and translatable under `state`."""
        return (line.clean and bool(self.voices.get(line.fid & 0xFFFFFF))
                and self.translator.groups(line, state) is not None)

    def follows(self, line, prev) -> bool:
        """Whether Link From allows the line after `prev`; None means a conversation start."""
        if prev is None:
            return not line.link_from
        return bool({prev, self.any} & set(line.link_from))

    def pool(self, topic: int, prev, state: dict, keep=None) -> tuple:
        """The lines of a topic a speaker could say next, cut after a line that always wins."""
        if keep is not None:
            return self._pool(topic, prev, state, keep)
        key = (topic, prev, _state_key(state))
        if key not in self._pools:
            self._pools[key] = self._pool(topic, prev, state, None)
        return self._pools[key]

    def _pool(self, topic: int, prev, state: dict, keep) -> tuple:
        """`pool` without the cache."""
        out = []
        for line in self.graph.topics.get(topic, ()):
            if not self.follows(line, prev) or (keep and not keep(line)):
                continue
            if not self.usable(line, state):
                continue
            out.append(line)
            if self._always_wins(line, state):
                break
        return tuple(out)

    def _always_wins(self, line, state: dict) -> bool:
        """A non-random line with no conditions, recorded for every voice."""
        return (not line.flags & FLAG_RANDOM
                and not self.translator.groups(line, state)
                and self.voices.get(line.fid & 0xFFFFFF, frozenset()) >= self.all_voices)


def _state_key(state: dict) -> tuple:
    """A hashable, ordered view of a variable state."""
    return tuple(sorted(state.items()))


class Walk:
    """The nodes of one conversation; `root` names the opening node.

    `steps` bounds how many topics past the forced opening the walk may still
    reach before only GOODBYE is left.
    """

    def __init__(self, walker: Walker, steps: int):
        """Start an empty walk."""
        self.w = walker
        self.steps = steps
        self.nodes = []
        self._memo = {}
        self._free = {}
        self.root = None

    def add(self, speaker: int, options: list, spine: bool, state: dict) -> int:
        """Append a node, reusing an identical one; returns its index.

        Raises WalkTooBig past MAX_NODES: no scene could hold that many.
        """
        key = (speaker, spine, _state_key(state),
               tuple((o.topic, o.fallback, tuple((tuple(ln.fid for ln in p.lines),
                                                  p.weights, p.next) for p in o.parts))
                     for o in options))
        if key not in self._memo:
            if len(self.nodes) >= MAX_NODES:
                raise WalkTooBig()
            self._memo[key] = len(self.nodes)
            self.nodes.append(Node(speaker, tuple(options), spine, dict(state)))
        return self._memo[key]

    def parts(self, speaker: int, lines: tuple, topic: int, state: dict,
              steps: int) -> tuple:
        """A pool split by where each line leads: one part per next node."""
        by_next = {}
        for line in lines:
            after = dict(state)
            after.update(((q, v), n) for q, v, n in line.sets)
            for nxt, weight in self._next_speakers(line, speaker):
                ends = line.flags & FLAG_GOODBYE
                succ = None if ends else self._after(nxt, line.link_to, topic, after, steps)
                members = by_next.setdefault(succ, {})
                held = members.get(line.fid, (line, 0.0))
                members[line.fid] = (line, held[1] + weight)
        return tuple(Part(tuple(ln for ln, _w in m.values()),
                          tuple(w for _ln, w in m.values()), succ)
                     for succ, m in by_next.items())

    @staticmethod
    def _next_speakers(line, speaker: int) -> list:
        """[(next speaker, weight)]: Target, Self, or Either as an even split."""
        other = 1 - speaker
        if line.next_speaker == NEXT_SELF:
            return [(speaker, 1.0)]
        if line.next_speaker == NEXT_EITHER:
            return [(other, 0.5), (speaker, 0.5)]
        return [(other, 1.0)]

    def _after(self, speaker: int, link_to: tuple, topic: int, state: dict,
               steps: int) -> 'int | None':
        """The node after a part, or None when the conversation ends there."""
        if topic == self.w.goodbye:
            if self.w.goodbye in link_to:
                return self.handback(speaker, state)
            return None
        return self.free(speaker, link_to, topic, state, steps)

    def free(self, speaker: int, topics: tuple, prev: int, state: dict,
             steps: int) -> 'int | None':
        """A node where `speaker` picks among `topics` at random, else says goodbye."""
        key = (speaker, topics, prev, _state_key(state), steps)
        if key not in self._free:
            self._free[key] = self._free_node(speaker, topics, prev, state, steps)
        return self._free[key]

    def _free_node(self, speaker: int, topics: tuple, prev: int, state: dict,
                   steps: int) -> 'int | None':
        """`free` without the memo."""
        options = []
        for topic in dict.fromkeys(topics):
            if topic == self.w.goodbye or steps <= 0:
                continue
            pool = self.w.pool(topic, prev, state)
            if pool:
                options.append(Option(topic, self.parts(speaker, pool, topic, state,
                                                        steps - 1), False))
        farewell = self.w.pool(self.w.goodbye, prev, state)
        if farewell:
            fallback = self.w.goodbye not in topics or steps <= 0
            options.append(Option(self.w.goodbye, self.parts(
                speaker, farewell, self.w.goodbye, state, 0), fallback))
        if not options:
            return None
        return self.add(speaker, options, False, state)

    def handback(self, speaker: int, state: dict) -> 'int | None':
        """The other speaker's return goodbye after a goodbye that hands back."""
        pool = self.w.pool(self.w.goodbye, self.w.goodbye, state)
        if not pool:
            return None
        part = Part(pool, tuple(1.0 for _ in pool), None)
        return self.add(speaker, [Option(self.w.goodbye, (part,), False)], False, state)

    def spine(self, speaker: int, topic: int, lines: tuple, succ) -> int:
        """A forced node: one part whose successor the conversation chooses."""
        part = Part(lines, tuple(1.0 for _ in lines), succ)
        return self.add(speaker, [Option(topic, (part,), False)], True, {})

    def spine_parts(self, speaker: int, topic: int, lines: tuple) -> int:
        """A forced node whose lines then lead on by their own effects."""
        return self.add(speaker, [Option(topic, self.parts(speaker, lines, topic, {},
                                                           self.steps), False)], True, {})
