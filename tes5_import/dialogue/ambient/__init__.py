"""Oblivion's ambient NPC-to-NPC conversations as Story Manager quests and scenes.

`snapshot` reads the conversation graph before the regular dialogue pass,
which strips Link To entries into the NPC-to-NPC topics it drops and reparents
the NPCConv driver's heads.  `build_ambient_conversations` then discovers every
conversation of a masterless plugin, compiles each into a scene, writes the
records, and returns the holder quest for the `.seq` plus the voice copies the
sound stage makes.

See: docs/commentary/tes5_import_ambient_conversations.md#what-is-converted
"""

import re

from ...base.equivalents import VTYP_EDID_BY_FID
from ...base.text_reader import get_formid_index_offset
from ...record_types.crime import border_realm_faction
from ..conversations import build_conversation_plan
from .discover import Discovery
from .lines import Graph
from .logic import any_of, build_atom, negate
from .people import People
from .records import VANILLA_LAST_CHILD, Packer, story_manager
from .scene import FUNC_RANDOM, Compiler
from .translate import Translator
from .voices import recorded_voices
from .walk import WalkTooBig, Walker


def _compile(conv, compiler, people) -> 'tuple | None':
    """(walk, phases, opening) at the most steps whose scene fits, else None."""
    for steps in range(conv.steps, -1, -1):
        try:
            walk = conv.build(steps)
        except WalkTooBig:
            continue
        opening = compiler.event(walk)
        phases = compiler.compile(walk, {s: _openers(people, opening, s) for s in (0, 1)})
        if phases is not None:
            return walk, phases, opening
    return None


def _openers(people, opening, speaker: int) -> int:
    """The NPCs that can be `speaker` past the opening's checks, as a mask."""
    mask = people.restrict(people.all, [c for sp, c in opening.clauses if sp == speaker])
    for gates in opening.splits:
        if gates[0].clauses and gates[0].clauses[0][0] == speaker:
            reach = 0
            for gate in gates:
                reach |= people.restrict(people.all, [c for _s, c in gate.clauses])
            mask &= reach
    return mask


def _blocking(discovery, compiler, people) -> list:
    """[(speaker 0, clause)]: the initiator says none of the starters that outrank rumors, each negated exactly.

    A starter with no conditions, or one past the CNF limit, is left out and counted.
    """
    clauses, skipped = [], 0
    for groups in discovery.blockers(lambda line: compiler.groups(line, {})):
        negated = [[frozenset({negate(a)}) for a in group] for group in groups]
        cnf = any_of(negated, lambda c: people.falsifiers(c, people.all)) if groups else None
        if cnf is None:
            skipped += 1
            continue
        clauses += cnf
    if skipped:
        print(f'  Ambient conversations: {skipped} rumor-blocking starters not expressible')
    return [(0, c) for c in dict.fromkeys(clauses)]


def snapshot(by_type: dict, script_vars: dict, plugin_stem: str) -> tuple:
    """(conversation graph, HELLO heads the NPCConv driver replays), read untouched."""
    plan = build_conversation_plan(by_type, script_vars=script_vars, plugin_stem=plugin_stem)
    return Graph(by_type, script_vars), {c['head_fid'] for c in plan['chains']}


def build_ambient_conversations(snap: tuple, by_type: dict, writer, npc_to_vtyp: dict,
                                voice_map: dict, plugin_stem: str) -> tuple:
    """Write every ambient conversation; returns ({holder quest}, voice copies).

    `snap` is `snapshot`'s result.  Voice copies map a source INFO's low 24
    bits to (voice prefix, low 24 bits of its shared copy).
    """
    graph, driver_heads = snap
    vtyp_by_edid = {e: f for f, e in VTYP_EDID_BY_FID.items()}
    voices = recorded_voices(voice_map, vtyp_by_edid)
    people = People(by_type, npc_to_vtyp, set(VTYP_EDID_BY_FID))
    all_voices = frozenset(npc.vtyp for npc in people.npcs)
    if not graph.topic('HELLO') or not all_voices:
        return set(), {}
    translator = Translator(graph, get_formid_index_offset(), border_realm_faction())
    walker = Walker(graph, translator, voices, all_voices)
    discovery = Discovery(walker, driver_heads)
    compiler = Compiler(walker, people, all_voices)
    packer = Packer(writer, compiler, graph)
    mixed = discovery.small_talk()
    written = {'F': [], 'R': [], 'U': [], 'S': []}
    small_talk = []
    stem = re.sub(r'\W', '', plugin_stem)
    for conv in discovery.conversations:
        built = _compile(conv, compiler, people)
        if built is not None:
            entry = packer.conversation(conv, *built), built[2].splits
            written['S' if conv.key in mixed else conv.key[0]].append(entry)
            if conv.key in mixed:
                roll = build_atom(FUNC_RANDOM, value=round(mixed[conv.key] * 100), op=4)
                small_talk.append((f'TES4AmbConv{conv.edid[len("TES4AC"):]}{stem}', [entry], [(0, frozenset({roll}))]))
    holder = packer.write_shared()
    story_manager(writer, f'TES4AmbConv{stem}', VANILLA_LAST_CHILD, [
        (f'TES4AmbConvFamilies{stem}', written['F'], []), *small_talk,
        (f'TES4AmbConvRumors{stem}', written['R'] + written['U'],
         _blocking(discovery, compiler, people)),
        (f'TES4AmbConvSmallTalk{stem}', written['S'], [])], all_voices)
    print(f"  Ambient conversations: {len(written['R'])} rumor, {len(written['U'])} "
          f"unpaired, {len(written['F']) + len(written['S'])} family of {len(discovery.conversations)}; "
          f"{len(packer.voice_copies)} shared lines; "
          f"{compiler.stats['open_existence']} heads without an existence check")
    return {holder}, packer.voice_copies


def write_voice_copies(path, copies: dict) -> None:
    """Write the ledger file `path`: source INFO -> prefix and FormID of its shared copy; no copies, no file."""
    if not copies:
        path.unlink(missing_ok=True)
        return
    path.write_text('# SourceInfo(low24,hex)=prefix<tab>CopyInfo(low24,hex)\n' + ''.join(
        f'{fid:06X}={prefix}\t{copy:06X}\n' for fid, (prefix, copy) in sorted(copies.items())), encoding='utf-8')
    print(f'  Wrote {path} ({len(copies)} shared voice lines)')
