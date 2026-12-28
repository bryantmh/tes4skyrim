"""Compile a conversation's walk into scene phases: one dialogue action each.

Nodes run in dependency order.  Every part of a node gets head phases that
start only if the path reached the node, no earlier head of the node ran, the
speaker has a line in the part, and a random roll lands in the part's share.
Shares are Oblivion's pick odds -- a uniform pick among available topics,
then the in-topic pick with its Random runs -- computed per voice type and,
when lines test the hour, per hour band.  The last available part of a node
needs no roll.  Forced opening nodes are checked by the Story Manager instead.

See: docs/commentary/tes5_import_ambient_conversations.md#scene-compilation
"""

from collections import namedtuple
from functools import lru_cache

from .lines import FLAG_RANDOM, FLAG_RANDOM_END
from .logic import any_of, build_atom, compare, comparison, func_of, params_of

Phase = namedtuple('Phase', 'speaker topic clauses')

#: What the Story Manager checks: clauses that must all hold, and splits of which one gate each must hold.
Opening = namedtuple('Opening', 'clauses splits')

#: One exact check: its identity, from the source lines, and its (speaker, clause) pairs.
Gate = namedtuple('Gate', 'key clauses')

#: Most phases a scene may have; vanilla's largest has 62.
MAX_PHASES = 62

#: TES5 GetGlobalValue, GetRandomPercent, IsSceneActionComplete, GetIsVoiceType, GetIsID.
FUNC_GLOBAL, FUNC_RANDOM, FUNC_ACTION_DONE, FUNC_VOICE = 74, 77, 550, 426
FUNC_GET_IS_ID = 72

#: Skyrim.esm GameHour.
GAME_HOUR = 0x38

#: Shares are rounded to this step, so near-equal voice types share one head phase.
SHARE_STEP = 0.05

#: CTDA budget of an existence check on a scene phase, and on the Story Manager event.
PHASE_ATOMS, EVENT_ATOMS = 48, 300


def done(phase: int, value: int):
    """IsSceneActionComplete(scene, phase's action) == value; the scene fills param1."""
    return build_atom(FUNC_ACTION_DONE, 0, phase + 1, float(value), role='scene')


def voice_group(voices) -> frozenset:
    """GetIsVoiceType OR group over a set of VTYP FormIDs."""
    return _voice_group(frozenset(voices))


@lru_cache(maxsize=None)
def _voice_group(voices: frozenset) -> frozenset:
    """`voice_group`, built once for each set."""
    return frozenset(build_atom(FUNC_VOICE, v, role='self') for v in sorted(voices))


def _is_hour(atom) -> bool:
    """Whether an atom compares GameHour."""
    return (func_of(atom) == FUNC_GLOBAL and params_of(atom)[0] == GAME_HOUR
            and comparison(atom)[1] is not None)


def pick_odds(lines: list) -> dict:
    """{line fid: odds} of Oblivion's in-topic pick among already-valid lines."""
    if not lines:
        return {}
    first = lines[0]
    if not first.flags & FLAG_RANDOM:
        return {first.fid: 1.0}
    run = []
    for line in lines:
        if not line.flags & FLAG_RANDOM:
            break
        run.append(line)
        if line.flags & FLAG_RANDOM_END:
            break
    return {line.fid: 1.0 / len(run) for line in run}


class Compiler:
    """Compile conversations against one population and translator."""

    def __init__(self, walker, people, all_voices: frozenset):
        """Bind the line pools, the NPC population and the conversation voice types."""
        self.w = walker
        self.people = people
        self.all_voices = all_voices
        self.stats = {'open_existence': 0}
        self._cnf = {}
        self._groups = {}
        self._speakers = {}
        self._masks = {}
        self._node_heads = {}

    def groups(self, line, state: dict) -> tuple:
        """A line's OR groups including its recorded-voice gate."""
        key = self.w.translator.state_read(line, state)
        if key not in self._groups:
            groups = self.w.translator.groups(line, state) or ()
            voices = self.w.voices.get(line.fid & 0xFFFFFF, frozenset())
            self._groups[key] = groups if voices >= self.all_voices else groups + (voice_group(voices),)
        return self._groups[key]

    def existence(self, lines, state: dict, mask: int, budget: int = PHASE_ATOMS) -> list:
        """CNF that some line is valid for an NPC of `mask`, within `budget` CTDAs.

        Exact when it fits.  Otherwise world state is taken as satisfiable: no
        condition when every NPC of `mask` has a line, else the attribute-only
        CNF when it fits, else the NPCs with no line excluded by identity; past
        all of that nothing, counted in `stats`.
        """
        clauses = self._pruned(lines, state, mask, True, budget)
        if clauses is not None and sum(map(len, clauses)) <= budget:
            return clauses
        gaps = self._gaps(lines, state, mask)
        if not gaps:
            return []
        clauses = self._pruned(lines, state, mask, False, budget)
        if clauses is not None and sum(map(len, clauses)) <= budget:
            return clauses
        bases = sorted({npc.base for npc in self.people.members(gaps)})
        if len(bases) <= budget:
            return [frozenset({build_atom(FUNC_GET_IS_ID, b, value=0.0, role='self')})
                    for b in bases]
        self.stats['open_existence'] += 1
        return []

    def _gaps(self, lines, state: dict, mask: int) -> int:
        """NPCs of `mask` with no line of `lines` under any world state."""
        spoken = 0
        for line in lines:
            spoken |= self._speaks(line, state)
        return mask & ~spoken

    def _speaks(self, line, state: dict) -> int:
        """The NPCs a line can be valid for under some world state, as a mask."""
        key = self.w.translator.state_read(line, state)
        if key not in self._speakers:
            can = self.people.all
            for group in self.groups(line, state):
                reach = 0
                for atom in group:
                    truth = self.people.truth(atom)
                    reach |= self.people.all if truth is None else truth
                can &= reach
            self._speakers[key] = can
        return self._speakers[key]

    def _pruned(self, lines, state: dict, mask: int, exact: bool,
                budget: int) -> 'list | None':
        """The existence CNF computed once for everyone, then pruned to `mask`."""
        key = (tuple(self.w.translator.state_read(ln, state) for ln in lines), exact, budget)
        if key not in self._cnf:
            self._cnf[key] = self._any_of(lines, state, self.people.all, exact, budget)
        full = self._cnf[key]
        if full is None:
            if (key, mask) not in self._cnf:
                self._cnf[key, mask] = self._any_of(lines, state, mask, exact, budget)
            return self._cnf[key, mask]
        return [c for c in full if self.people.falsifiers(c, mask, exact)]

    def _any_of(self, lines, state: dict, mask: int, exact: bool,
                budget: int) -> 'list | None':
        """The existence CNF of `lines`, pruned against `mask`, None past `budget` clauses."""
        alts = [self.groups(line, state) for line in lines]
        return any_of(alts, lambda clause: self.people.falsifiers(clause, mask, exact),
                      budget)

    def event(self, walk) -> Opening:
        """What lets the forced opening be said: a node whose check does not fit one CNF becomes a split.

        See: docs/commentary/tes5_import_ambient_conversations.md#opening-check
        """
        clauses, splits = [], []
        for node in walk.nodes:
            if not node.spine:
                continue
            lines = [ln for o in node.options for p in o.parts for ln in p.lines]
            gates = self._gates(node, lines)
            if len(gates) == 1:
                clauses += gates[0].clauses
            else:
                splits.append(tuple(gates))
        return Opening(clauses, tuple(splits))

    def _gates(self, node, lines) -> list:
        """The exact checks of `lines`, halved until each fits EVENT_ATOMS; a line is valid when one of them holds."""
        cnf = self._pruned(lines, node.state, self.people.all, True, EVENT_ATOMS)
        if cnf is not None and (len(lines) == 1 or sum(map(len, cnf)) <= EVENT_ATOMS):
            key = f'{node.speaker}|{_state_key(node.state)}|{",".join(f"{ln.fid:08X}" for ln in lines)}'
            return [Gate(key, tuple((node.speaker, c) for c in cnf))]
        half = len(lines) // 2
        return self._gates(node, lines[:half]) + self._gates(node, lines[half:])

    def compile(self, walk, masks: dict) -> 'list | None':
        """The scene's phases in order, or None past MAX_PHASES."""
        phases, entry = [], {}
        for index in _order(walk):
            if index != walk.root and index not in entry:
                continue
            node = walk.nodes[index]
            heads = []
            for part, splits in self._heads_once(node, masks[node.speaker]):
                for clauses in splits:
                    pre = ([frozenset(done(i, 1) for i in entry[index])]
                           if index in entry else [])
                    pre += [frozenset({done(h, 0)}) for h in heads]
                    heads.append(len(phases))
                    phases.append(Phase(node.speaker, (node.speaker, _state_key(node.state),
                                                       tuple(ln.fid for ln in part.lines)),
                                        pre + clauses))
                    if part.next is not None:
                        entry.setdefault(part.next, []).append(heads[-1])
            if len(phases) > MAX_PHASES:
                return None
        return phases

    def _heads_once(self, node, mask: int) -> list:
        """`_heads`, computed once for every node of any conversation with the same lines, state and speakers."""
        parts = _parts(node)
        key = (node.spine, mask, _state_key(node.state), tuple(
            (o.topic, o.fallback, tuple((tuple(ln.fid for ln in p.lines), p.weights) for p in o.parts))
            for o in node.options))
        if key not in self._node_heads:
            at = {id(part): i for i, part in enumerate(parts)}
            self._node_heads[key] = [(at[id(part)], heads) for part, heads in self._heads(node, mask)]
        return [(parts[i], heads) for i, heads in self._node_heads[key]]

    def _heads(self, node, mask: int) -> list:
        """[(part, [clauses of each head phase])] for every part of a node, those most sure to have a line last."""
        fallback = {id(p) for o in node.options if o.fallback for p in o.parts}
        parts = sorted(_parts(node), key=lambda p: (id(p) in fallback, self._sure(p, node.state).bit_count()))
        forced = node.spine and len(parts) == 1
        shares = [{}] if forced else self._shares(node, parts, mask)
        out = []
        for part, share in zip(parts, shares):
            splits = [([], mask)] if forced else self._splits(share, mask)
            heads = []
            for clauses, group_mask in splits:
                if not forced:
                    clauses = clauses + self.existence(part.lines, node.state, group_mask)
                heads.append(clauses)
            if heads:
                out.append((part, heads))
        return out

    def _sure(self, part, state: dict) -> int:
        """The NPCs that have a line in the part under every world state and hour, as a mask."""
        sure = 0
        for line in part.lines:
            sure |= self._valid(line, state, None, True)
        return sure

    def _shares(self, node, parts: list, mask: int) -> list:
        """Per part, {(voice type, hour band): share}.

        A head is reached only by speakers who have its part, so a voice
        type's share averages the sequential shares of the NPCs that do.
        """
        sums = [dict() for _ in parts]
        weighed = [(next(o for o in node.options if any(part is p for p in o.parts)),
                    dict(zip((ln.fid for ln in part.lines), part.weights))) for part in parts]
        voices = self.people.voice_classes(mask)
        for band in self._hour_bands([ln for p in parts for ln in p.lines], node.state):
            hour = (band[0] + band[1]) / 2
            options = [(o, [(ln, self._valid(ln, node.state, hour), self._valid(ln, node.state, hour, True))
                            for ln in _option_lines(o)]) for o in node.options]
            tests = list({test for _o, lines in options for _ln, *masks in lines for test in masks})
            odds = {}
            for vtyp, speakers in voices.items():
                for cls in _classes(tests, speakers):
                    size = cls.bit_count()
                    met = tuple(bool(cls & test) for test in tests)
                    if met not in odds:
                        odds[met] = sequential(options, weighed, cls)
                    for i, share in odds[met]:
                        acc = sums[i].setdefault((vtyp, band), [0.0, 0])
                        acc[0] += share * size
                        acc[1] += size
        return [{k: _rounded(s / n) for k, (s, n) in part.items()} for part in sums]

    def _hour_bands(self, lines, state: dict) -> list:
        """[(from hour, to hour)] the lines' GameHour tests cut the day into."""
        cuts = {0.0, 24.0}
        for line in lines:
            for group in self.groups(line, state):
                cuts.update(min(24.0, max(0.0, comparison(a)[1]))
                            for a in group if _is_hour(a))
        edges = sorted(cuts)
        return [(a, b) for a, b in zip(edges, edges[1:]) if b > a]

    def _valid(self, line, state: dict, hour: 'float | None', sure: bool = False) -> int:
        """The NPCs a line can be valid for at one hour, as a mask; `sure`: those it is valid for in every world state."""
        key = (self.w.translator.state_read(line, state), hour, sure)
        if key not in self._masks:
            spoken = self.w.voices.get(line.fid & 0xFFFFFF, frozenset())
            mask = sum(1 << i for i, npc in enumerate(self.people.npcs) if npc.vtyp in spoken)
            for group in self.w.translator.groups(line, state) or ():
                reach = 0
                for atom in group:
                    reach |= self._reach(atom, hour, sure)
                mask &= reach
            self._masks[key] = mask
        return self._masks[key]

    def _reach(self, atom, hour: 'float | None', sure: bool) -> int:
        """The NPCs an atom is not certainly false for at one hour; `sure`: is certainly true for."""
        if hour is not None and _is_hour(atom):
            op, comp = comparison(atom)
            return self.people.all if compare(op, hour, comp) else 0
        truth = self.people.truth(atom)
        return (0 if sure else self.people.all) if truth is None else truth

    def _splits(self, share: dict, mask: int) -> list:
        """[(clauses, NPC mask)] per head phase: one per hour band and share value."""
        classes = self.people.voice_classes(mask)
        by_band = {}
        for (vtyp, band), s in share.items():
            by_band.setdefault(band, {})[vtyp] = s
        split_day = len(by_band) > 1
        out = []
        for lo, hi, table in _merge_bands(by_band):
            by_share = {}
            for vtyp, s in table.items():
                by_share.setdefault(s, set()).add(vtyp)
            for s, vtyps in sorted(by_share.items(), key=lambda kv: -kv[0]):
                clauses = _band_clauses(lo, hi) if split_day else []
                if vtyps != set(classes):
                    clauses.append(voice_group(vtyps))
                if s < 1:
                    clauses.append(frozenset({build_atom(FUNC_RANDOM, value=round(s * 100),
                                                         op=4)}))
                group = 0
                for v in vtyps:
                    group |= classes.get(v, 0)
                out.append((clauses, group or mask))
        return out


def _state_key(state: dict) -> tuple:
    """A hashable view of a variable state."""
    return tuple(sorted(state.items()))


def _rounded(share: float) -> float:
    """A share rounded to SHARE_STEP, never below one step."""
    return max(SHARE_STEP, round(round(share / SHARE_STEP) * SHARE_STEP, 2))


def _classes(tests: set, mask: int) -> list:
    """`mask` cut into groups of NPCs none of the masks `tests` tells apart."""
    classes = [mask]
    for test in tests:
        classes = [c for k in classes for c in (k & test, k & ~test) if c]
    return classes


def _pick(options: list, parts: list, npcs: int, without=frozenset()) -> list:
    """Probability of each part for the NPCs of one class.

    `options` are (option, [(line, mask of who can say it, mask of who always can)]), `parts` (its option,
    {line FormID: weight}); lines `without` are out when their condition can fail.
    """
    live = []
    for option, lines in options:
        valid = [ln for ln, can, sure in lines if can & npcs and (sure & npcs or ln.fid not in without)]
        if valid:
            live.append((option, pick_odds(valid)))
    chosen = [v for v in live if not v[0].fallback] or live
    probs = [0.0] * len(parts)
    for option, odds in chosen:
        for i, weights in enumerate(parts):
            if weights[0] is option:
                probs[i] += sum(p * weights[1].get(fid, 0.0) for fid, p in odds.items()) / len(chosen)
    return probs


def _parts(node) -> list:
    """A node's parts, those of its fallback topics last."""
    return [p for last in (False, True) for o in node.options if bool(o.fallback) == last for p in o.parts]


def _option_lines(option) -> list:
    """An option's lines in pool order, each once."""
    seen, out = set(), []
    for part in option.parts:
        for line in part.lines:
            if line.fid not in seen:
                seen.add(line.fid)
                out.append(line)
    return sorted(out, key=lambda ln: (-ln.priority, ln.order))


def _order(walk) -> list:
    """Node indices with every parent before its children, the root first."""
    seen, post = set(), []

    def visit(index):
        """Depth-first post-order."""
        if index is None or index in seen:
            return
        seen.add(index)
        for option in walk.nodes[index].options:
            for part in option.parts:
                visit(part.next)
        post.append(index)

    visit(walk.root)
    return post[::-1]


def sequential(options: list, parts: list, npcs: int) -> list:
    """[(part index, p_i / sum of p_j for j >= i)] for every part that can be picked once the ones before it were not.

    A part with no chance beside the earlier ones gets the chance it has when their world-dependent lines fail.
    See: docs/commentary/tes5_import_ambient_conversations.md#uncertain-lines
    """
    out, before = [], set()
    probs = _pick(options, parts, npcs)
    for i, (_option, weights) in enumerate(parts):
        odds = probs if probs[i] > 0 or not before else _pick(options, parts, npcs, before)
        if odds[i] > 0:
            out.append((i, min(1.0, odds[i] / sum(odds[i:]))))
        before |= weights.keys()
    return out


def _merge_bands(by_band: dict) -> list:
    """[(from hour, to hour, {vtyp: share})] with neighbouring equal bands merged."""
    out = []
    for band in sorted(by_band):
        table = by_band[band]
        if out and out[-1][2] == table and out[-1][1] == band[0]:
            out[-1] = (out[-1][0], band[1], table)
        else:
            out.append((band[0], band[1], table))
    return out


def _band_clauses(lo: float, hi: float) -> list:
    """GameHour >= lo and < hi, leaving out the day's own ends."""
    out = []
    if lo > 0:
        out.append(frozenset({build_atom(FUNC_GLOBAL, GAME_HOUR, value=lo, op=3)}))
    if hi < 24:
        out.append(frozenset({build_atom(FUNC_GLOBAL, GAME_HOUR, value=hi, op=4)}))
    return out
