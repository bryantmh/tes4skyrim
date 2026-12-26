"""Pipeline orchestration — convert all scripts, VMAD helpers, CLI.

Conversion is pure-Python CPU work, so batches run across a ProcessPoolExecutor:
the read-only CrossRefGraph and plan dicts reach each worker once through the
pool initializer, and each job is a (kind, records) chunk whose .psc files the
worker writes itself.
"""

import argparse
import json
import os
import re
import struct

from core.spawn_guard import init_once_pool
from core.worker_budget import worker_count

from asset_convert.game_paths import (current_namespace,
                                      set_namespace)
from script_convert.constants import (sanitize_name, papyrus_script_name,
                                     CARRIED_SIGNATURES, REMOTE_HOLD, REMOTE_RELEASE,
                                     SERVICE_MENU_CALL, UDF_WIDE_TYPES,
                                     is_generated_script_type, script_prefix)
from script_convert.conversation_sequence import (
    begin_tests,
    order_writes,
    sequence_gate,
    split_counter_step,
    split_stage_advances,
    split_turn_handoff,
    state_writes_before_setstage,
    stepped_gate,
)
from core.plugin_masters import masters_from_export_header
from output_layout import MUSIC_MANIFEST, ledger_file
from script_convert.cross_ref import CrossRefGraph
from tes5_import.dialogue.scripted_greetings import GreetingIndex
from script_convert.converter import ScriptConverter
from script_convert.context_setup import (
    build_xref, deploy_export_papyrus, deploy_static_scripts, load_bounds_cache,
    load_chain_records, load_records, prepare_output_dir, quest_edids_by_fid,
    service_menu_topics, topic_reveals, add_topic_call)
from script_convert.chargen_plan import chargen_menu_plan
from script_convert.ownership import departed_owners, owner_key, write_owned
from script_convert.message_menus import build_message_plan
from script_convert.movie_last import movie_last
from script_convert.evp_window import package_tests
from script_convert.poll_wake import watched_reads
from script_convert.commands_falloutnv import (quest_objective_indices,
                                               set_objective_mirrors,
                                               set_quest_objectives)
from script_convert.poll_interval import quest_script_delays
from script_convert.redress import armor_names, redress_runs
from script_convert.awaited_lines import awaited_lines
from script_convert.say_to_done import fragment_calls, say_to_done_hooks, say_to_done_topics
from script_convert.package_fragments import package_fragment_name, package_psc, scene_fragment_name, scene_psc
from tes5_import.packages.scripts_falloutnv import package_sections, package_texts
from script_convert.terminal_plan import item_count, reachable_menus
from script_convert.terminal_scripts import terminal_psc, terminal_script_name
from tes5_import.record_types.world_falloutnv import is_fallout_export
from tes5_import.actors.disposition import calm_aggression
from tes5_import.base.objectives_falloutnv import objective_mirrors
from script_convert.quest_fragments import (quest_fragment_psc,
                                            scripted_count, stage_fragments)
from script_convert.say_durations import info_seconds, scan_voice_durations
from script_convert.scro_refs import (compiled_slots, preload_scro_refs, resolve_scro_aliases,
                                      scro_list)
from script_convert.symbols import property_declarations, IMPLICIT_NAMES
from script_convert.tes5.blocks import Kind, classify
from tes5_import.base.text_reader import info_result_script
from tes5_import.dialogue.conversation_routes import (conversation_routes,
                                                      generate_route_psc,
                                                      reachable_topics,
                                                      route_script_name,
                                                      routed_starts)
from tes5_import.dialogue.conversations import (build_conversation_plan,
                                                generate_driver_psc)
from tes5_import.dialogue.say_topics import build_force_greet_slots
from tes5_import.dialogue.say_topics import build_force_flee_slots
from tes5_import.packages.touch_cast_calls import build_touch_cast_slots
from tes5_import.packages.use_weapon_calls import build_use_weapon_slots
from tes5_import.dialogue.unlocks import (SAID_ONCE_PREFIX, build_unlock_plan,
                                          said_once_global)
from tes5_import.dialogue.goodbye_fallback import GOODBYE_PREFIX, goodbye_says, property_type


# ---------------------------------------------------------------------------
# Process-pool plumbing
# ---------------------------------------------------------------------------

_WORKER_CTX: dict = {}


def _new_stats() -> dict:
    return {
        'written': [],
        'scpt_total': 0, 'scpt_ok': 0, 'scpt_err': 0,
        'info_total': 0, 'info_ok': 0, 'info_err': 0,
        'qust_total': 0, 'qust_ok': 0, 'qust_err': 0,
        'pack_ok': 0, 'pack_err': 0, 'term_ok': 0, 'term_err': 0,
        'todo_count': 0, 'errors': [],
        # script name (lower) -> OBSE user-function parameter types, in order.
        # Collected AS each script converts, so the cross-script cast pass is
        # a lookup rather than a second read of every generated .psc.
        'udf_sigs': {},
        'udf_callers': {},
    }


def _load_music_cues(output_dir) -> dict:
    """{source_rel -> MUSC EditorID} for this plugin's converted music.

    Reads the same music_tracks.json the importer builds MUSC from, and derives
    the EditorID through the SHARED helper, so a StreamMusic property can only
    ever name a record the importer actually wrote.
    """
    from pathlib import Path as _P
    from .constants import music_cue_editor_id, music_type_editor_id

    d = _P(output_dir).resolve()
    for _ in range(4):
        cand = ledger_file(d, MUSIC_MANIFEST)
        if cand.is_file():
            break
        d = d.parent
    else:
        return {}

    try:
        with open(cand, encoding='utf-8') as f:
            data = json.load(f)
        # Older builds wrapped the payload in a {'version','data'} envelope.
        data = data.get('data', data)
    except (AttributeError, ValueError, OSError):
        return {}

    plugin = data.get('plugin') or ''
    cues = {}
    for t in data.get('tracks') or []:
        rel = (t.get('source_rel') or '').lower()
        if not rel:
            continue
        cat = (t.get('category') or '').lower()
        # Special tracks get a per-cue MUSC (a script names one FILE); every
        # other category shares its folder's MUSC, which is what a bare
        # `StreamMusic dungeon` should resolve to.
        cues[rel] = (music_cue_editor_id(plugin, rel) if cat == 'special'
                     else music_type_editor_id(plugin, cat))
        if cat and cat != 'special':
            cues.setdefault('music/' + cat, music_type_editor_id(plugin, cat))
    return cues


def script_worker_init(xref, output_dir, info_reveals, service_topics,
                        stage_reveals, say_durations=None,
                        quest_script_vars=None,
                        quest_edid_by_fid=None, topic_reveals=None,
                        message_menus=None, mesh_bounds_cache=None,
                        chargen_menus=None, say_topics=None,
                        music_cues=None, namespace=None,
                        quest_delays=None, quest_objectives=None,
                        conversation_starts=None, force_greet_slots=None,
                        force_flee_slots=None, choice_tests=None, say_to_done=None,
                        begin_scripts=False, objective_mirrors=None, use_weapon_slots=None,
                        touch_cast_slots=None):
    """Seed one worker with the parent state that spawning does not carry.

    `namespace` is installed FIRST: the generated-script prefix derives from
    the active namespace, so any name built before it is wrong.

    `quest_objectives` seeds the FO3/FNV authored-QOBJ index; spawning does not
    carry the parent's module-level copy.
    See: docs/commentary/asset_convert_texture.md#per-game-asset-namespace
    See: docs/commentary/script_convert.md#fnv-unknown-objective-index
    """
    if namespace:
        set_namespace(namespace)
    # Windows spawns workers, so module-level caches loaded in the parent do
    # NOT carry over — each worker reloads the mesh-bounds cache or every
    # needs_havok_release() lookup answers 0 and no trap gets its release.
    if mesh_bounds_cache:
        from tes5_import.base.mesh_bounds import load_mesh_bounds
        load_mesh_bounds(mesh_bounds_cache, quiet=True)
    _WORKER_CTX.update(xref=xref, output_dir=output_dir,
                       info_reveals=info_reveals,
                       service_topics=service_topics,
                       stage_reveals=stage_reveals,
                       quest_script_vars=quest_script_vars or {},
                       quest_edid_by_fid=quest_edid_by_fid or {},
                       quest_delays=quest_delays or {},
                       choice_tests=choice_tests or {},
                       say_to_done=say_to_done or {},
                       begin_scripts=begin_scripts)
    if quest_objectives:
        set_quest_objectives(quest_objectives)
    set_objective_mirrors(objective_mirrors or {})
    # Class-level, so every ScriptConverter a worker builds sees the measured
    # voice-line lengths (per INFO for the Begin fragments, per topic for the
    # SayLine fallback).
    ScriptConverter.say_durations = say_durations or {}
    ScriptConverter.fallout_source = bool(begin_scripts)
    # Topics a script drives via Say/SayTo.  Windows SPAWNS workers, so this
    # must be passed in explicitly -- a set built in the parent while scanning
    # scripts does not survive into the child, and an empty set here would
    # make info_needs_fragment() drop the timing fragments that SayLine needs.
    ScriptConverter.say_topics = set(say_topics or ())
    ScriptConverter.topic_reveals = topic_reveals or {}
    ScriptConverter.conversation_starts = conversation_starts or {}
    ScriptConverter.force_greet_slots = force_greet_slots or {}
    ScriptConverter.force_flee_slots = force_flee_slots or {}
    ScriptConverter.use_weapon_slots = use_weapon_slots or {}
    ScriptConverter.touch_cast_slots = touch_cast_slots or {}
    # script EditorID -> button-MessageBox MESG plan; the importer writes the
    # records this makes the converter reference (message_menus.py).
    ScriptConverter.message_menus = message_menus or {}
    # ShowBirthsignMenu/ShowClassMenu → modal Message pages + per-choice
    # spell grants (message_menus.build_chargen_menus; importer authors the
    # MESG records at fixed FormIDs).
    ScriptConverter.chargen_menus = chargen_menus or {}
    # StreamMusic "<path>" -> the MUSC EditorID the importer authored for that
    # exact file.  Windows SPAWNS workers, so this has to ride initargs like
    # say_topics above; a dict built only in the parent leaves every worker with
    # an empty map and every StreamMusic falls back to the inert marker.
    ScriptConverter.set_music_cues(music_cues or {})


def _script_worker_run(job):
    """Convert one (kind, records) batch in a worker; its stats and the files it wrote."""
    kind, records = job
    ctx = _WORKER_CTX
    stats = _new_stats()
    out, xref = ctx['output_dir'], ctx['xref']
    batches = {
        'scpt': lambda: _scpt_batch(records, out, xref, stats),
        'info': lambda: _info_batch(records, out, xref, stats, ctx['info_reveals'], ctx['service_topics']),
        'qust': lambda: _qust_batch(records, out, xref, stats, ctx['stage_reveals']),
        'pack': lambda: _pack_batch(records, out, xref, stats),
        'term': lambda: _term_batch(records, out, xref, stats),
    }
    batches[kind]()
    stats['written'] = _drain_written()
    return stats


def _merge_stats(into: dict, part: dict):
    for k, v in part.items():
        if isinstance(v, list):
            into[k].extend(v)
        elif isinstance(v, dict):
            into[k].update(v)
        else:
            into[k] += v


def _chunk(records: list, size: int):
    return [records[i:i + size] for i in range(0, len(records), size)]


# ===========================================================================
# High-level conversion functions
# ===========================================================================

def _index_lines(by_type: dict, xref, export_dir: str):
    """Give `xref` what a scripted Say reads (greeting speakers, awaited lines) and the calm Aggression."""
    if not is_fallout_export(by_type):
        xref.calm_aggression = calm_aggression(load_chain_records(export_dir, 'GMST'))
    xref.greetings = GreetingIndex(by_type)
    xref.awaited_lines = awaited_lines(by_type)


def build_script_context(export_dir: str, output_dir: str) -> dict:
    """Everything a script-conversion worker needs, built ONCE per plugin.

    Returns {'initargs': tuple for script_worker_init, 'scpt_work': [...],
    'info_work': [...], 'qust_work': [...], 'stats': dict}.  Shared by
    convert_all_scripts and tools/script/convert_scripts_subset.py, so a
    subset build is the SAME conversion as the full one.
    See: docs/commentary/script_convert.md#script-output-dir
    """
    owner = owner_key(export_dir)
    shared = prepare_output_dir(output_dir, owner,
                                departed_owners(output_dir, export_dir))
    bounds_cache = load_bounds_cache(export_dir)
    _WRITTEN.extend(deploy_static_scripts(export_dir, output_dir, shared)
                    + deploy_export_papyrus(export_dir, output_dir))
    xref = build_xref(export_dir)
    by_type = load_records(export_dir, ('DIAL', 'INFO', 'QUST', 'SCPT', 'NPC_',
                                        'MESG', 'PACK', 'TERM', 'GLOB'))
    _index_lines(by_type, xref, export_dir)
    _index_script_reads(export_dir, xref)
    unlock_plan = build_unlock_plan(by_type)
    print(f'    AddTopic unlocks: {len(unlock_plan["gated"])} gated topics, '
          f'{len(unlock_plan["info_reveals"])} revealer INFOs')
    stats = _new_stats()
    stats['scpt_total'] = len(by_type['SCPT'])
    scpt_work = [r for r in by_type['SCPT'] if r.get('SCTX', '').strip()]
    info_work = [r for r in by_type['INFO'] if r.get('FormID')]
    qust_work = [r for r in by_type['QUST'] if r.get('EditorID', '')]
    pack_work = [r for r in by_type.get('PACK', ()) if package_sections(r)]
    term_work = terminal_work(export_dir)
    print(f'  Converting {len(scpt_work)} SCPT / {len(info_work)} INFO / '
          f'{len(qust_work)} QUST scripts...')
    say_durations = scan_voice_durations(export_dir)
    if say_durations:
        print(f'    voice durations: {len(say_durations)} lines/topics '
              f'measured (Say() timers)')
    say_topics = scan_say_topic_fids(by_type)
    ScriptConverter.say_topics = say_topics
    print(f'    script-driven topics: {len(say_topics)}')
    quest_script_vars = build_quest_script_vars(by_type)
    _write_conversation_driver(export_dir, output_dir, by_type,
                               quest_script_vars, say_durations)
    conversation_starts = _write_route_script(export_dir, output_dir, by_type)
    message_menus = build_message_plan(by_type['SCPT'], by_type['MESG'])
    if message_menus:
        print(f'    Button menus: {sum(len(v) for v in message_menus.values())} '
              f'MessageBox sites in {len(message_menus)} scripts')
    quest_edids = quest_edids_by_fid(by_type)
    initargs = (xref, output_dir, unlock_plan['info_reveals'],
                service_menu_topics(by_type),
                unlock_plan['stage_reveals'], say_durations,
                quest_script_vars, quest_edids,
                topic_reveals(by_type, unlock_plan), message_menus,
                bounds_cache, chargen_menu_plan(export_dir), say_topics,
                _load_music_cues(output_dir), current_namespace(),
                quest_script_delays(by_type),
                quest_objective_indices(by_type),
                conversation_starts,
                build_force_greet_slots(by_type),
                build_force_flee_slots(by_type),
                begin_tests(by_type, quest_script_vars, quest_edids,
                            set() if is_fallout_export(by_type) else say_topics),
                say_to_done_hooks(by_type, say_topics),
                is_fallout_export(by_type),
                objective_mirrors(by_type),
                build_use_weapon_slots(by_type),
                _touch_cast_slots(export_dir, by_type))
    stats['written'] = _drain_written()
    return {'initargs': initargs, 'scpt_work': scpt_work,
            'info_work': info_work, 'qust_work': qust_work, 'pack_work': pack_work, 'term_work': term_work, 'stats': stats,
            'owner': owner, 'shared': shared}


def _touch_cast_slots(export_dir: str, by_type: dict) -> dict:
    """The importer's touch-cast pool slots, from the same records it reads."""
    spells, creatures, people = (load_chain_records(export_dir, sig) for sig in ('SPEL', 'ACRE', 'ACHR'))
    calls = {**by_type, 'CREA': load_chain_records(export_dir, 'CREA')}
    return build_touch_cast_slots(calls, spells, people + creatures)


def _index_script_reads(export_dir: str, xref) -> None:
    """Give `xref` the variables each package tests and the variables each GameMode poll reads from other scripts."""
    scripts = load_chain_records(export_dir, 'SCPT')
    xref.package_tests = package_tests(load_chain_records(export_dir, 'PACK'), scripts, xref)
    xref.watched_reads = watched_reads(scripts, xref)


def _write_conversation_driver(export_dir: str, output_dir: str,
                               by_type: dict, quest_script_vars: dict,
                               say_durations: dict) -> None:
    """Generate the NPC-to-NPC conversation driver script of a masterless plugin.

    Built from the same plan the importer bound the driver quest's VMAD
    against; a dependent plugin's copy would collide with its master's name.
    """
    if masters_from_export_header(export_dir):
        return
    conv_by_type = dict(by_type)
    conv_by_type.update(load_records(export_dir, ('ACHR', 'ACRE')))
    stem = os.path.splitext(
        os.path.basename(os.path.normpath(export_dir)))[0]
    plan = build_conversation_plan(conv_by_type, script_vars=quest_script_vars,
                                   plugin_stem=stem)
    psc = generate_driver_psc(plan, say_durations)
    if psc:
        write_psc(output_dir, plan['script_name'], psc)
        print(f"    NPC conversations: {len(plan['chains'])} chains "
              f"-> {plan['script_name']}.psc "
              f"({len(plan['skipped'])} skipped)")


def _write_route_script(export_dir: str, output_dir: str, by_type: dict) -> dict:
    """Write the plugin's StartConversation routing script.

    Returns {started topic EditorID (lower): routing script name} for the
    call sites whose conversation continues past one line.
    See: docs/commentary/tes5_import_dialogue.md#script-started-conversation-chains
    """
    own_file = os.path.basename(os.path.normpath(export_dir))
    routes = conversation_routes(by_type, own_file,
                                 masters_from_export_header(export_dir))
    name = route_script_name(own_file)
    psc = generate_route_psc(name, routes)
    if not psc:
        return {}
    write_psc(output_dir, name, psc)
    starts = routed_starts(by_type, routes)
    print(f'    StartConversation walks: {len(starts)} topics, '
          f'{len(routes)} routed lines -> {name}.psc')
    return dict.fromkeys(starts, name)


def convert_all_scripts(export_dir: str, output_dir: str, workers: int = None) -> dict:
    """Convert all TES4 scripts from export directory to Papyrus .psc files.

    Args:
        export_dir: Path to export/Oblivion.esm (contains .txt files)
        output_dir: Path to write .psc files
        workers: Number of worker threads (default: cpu_count-1)

    Returns dict with conversion statistics.
    """
    if workers is None:
        workers = worker_count()

    ctx = build_script_context(export_dir, output_dir)
    initargs = ctx['initargs']
    stats = ctx['stats']
    scpt_work, info_work, qust_work = (ctx['scpt_work'], ctx['info_work'],
                                       ctx['qust_work'])
    jobs = ([('scpt', c) for c in _chunk(scpt_work, 48)]
            + [('info', c) for c in _chunk(info_work, 128)]
            + [('qust', c) for c in _chunk(qust_work, 8)]
            + [('pack', c) for c in _chunk(ctx['pack_work'], 48)]
            + [('term', c) for c in _chunk(ctx['term_work'], 32)])
    if workers <= 1 or len(jobs) <= 2:
        script_worker_init(*initargs)
        for job in jobs:
            _merge_stats(stats, _script_worker_run(job))
        _WORKER_CTX.clear()
    else:
        with init_once_pool(min(workers, len(jobs)), script_worker_init, initargs) as ex:
            for part in ex.map(_script_worker_run, jobs):
                _merge_stats(stats, part)

    _fix_udf_call_arg_types(output_dir, stats['udf_sigs'],
                            stats['udf_callers'])
    _record_ownership(output_dir, ctx, stats['written'])

    total = stats['scpt_ok'] + stats['info_ok'] + stats['qust_ok']
    errs = stats['scpt_err'] + stats['info_err'] + stats['qust_err'] + stats['pack_err'] + stats['term_err']
    print('\n  Script conversion complete:')
    print(f'    SCPT: {stats["scpt_ok"]}/{stats["scpt_total"]} converted')
    print(f'    INFO: {stats["info_ok"]}/{stats["info_total"]} fragments')
    print(f'    QUST: {stats["qust_ok"]}/{stats["qust_total"]} stage scripts')
    print(f'    PACK: {stats["pack_ok"]}/{len(ctx["pack_work"])} package fragments')
    print(f'    Terminals: {stats["term_ok"]}/{len(ctx["term_work"])} scripts')
    print(f'    Total: {total} converted, {errs} errors, {stats["todo_count"]} TODOs')
    if stats['errors']:
        # One line per DISTINCT failure, with a count and an example: 2,393
        # identical messages say no more than one does, and hiding them
        # entirely (as this did) turned a total conversion failure into a
        # number nobody could act on.
        buckets = {}
        for msg in stats['errors']:
            buckets.setdefault(msg.split(': ', 1)[-1], []).append(msg)
        for text, msgs in sorted(buckets.items(), key=lambda kv: -len(kv[1]))[:8]:
            print(f'      [{len(msgs):5d}] {text}   e.g. {msgs[0].split(":")[0]}')

    return stats


def _record_ownership(output_dir: str, ctx: dict, written: list) -> None:
    """Save this plugin's script list; report names it took over from a sibling.

    See: docs/commentary/script_convert.md#wipe-output-dir
    """
    write_owned(output_dir, ctx['owner'], written)
    taken = sorted(set(written) & ctx['shared'])
    if taken:
        print(f'    WARNING: {len(taken)} script(s) share a name with another '
              f'plugin in this folder; the last one converted wins: '
              f'{", ".join(taken[:5])}')


#: Script names `write_psc` wrote in THIS process since the last `_drain_written`.
_WRITTEN: list = []


def _drain_written() -> list:
    """The script names written in this process since the last call, clearing them."""
    names = list(_WRITTEN)
    _WRITTEN.clear()
    return names


def write_psc(output_dir: str, script_name: str, text: str) -> None:
    """Write one generated script, commenting out its dangling references.

    Morroblivion's scripts contain references the mod itself never defines --
    `fbmwMQHlaaluSuccess.hortvotes`, `fbmwMVRichTrader.follownow` -- pointing
    at records that exist in no plugin, master included.  Oblivion ignored the
    dangling name silently; Papyrus rejects the whole file, and a fragment
    that fails to compile takes its quest stage with it.

    This ran as a second sweep of the output tree, re-reading
    every `.psc` the converter had just written.  It needs nothing but the
    file's own lines, so it belongs at the write.
    """
    path = os.path.join(output_dir, script_name + '.psc')
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(_comment_dangling(text))
    _WRITTEN.append(script_name)


def _comment_dangling(text: str) -> str:
    """Comment out statements whose SUBJECT was never declared in `text`.

    Only a statement whose leading `Owner.` is neither a declared property, a
    local, a Papyrus built-in, nor a script this pipeline generated (a Global
    call such as `TES4_ArenaScript.TES4Start(...)`) is touched, so a legitimate
    call is never suppressed.  Mirrors ScriptConverter._dangling_cross_script_target, which
    handles the case where the owner DOES resolve but the variable does not.
    """
    lines = text.split('\n')
    known = set(IMPLICIT_NAMES)
    for line in lines:
        stripped = line.strip()
        if stripped.lower().startswith('scriptname'):
            continue
        if classify(line) is Kind.HEADER:
            sig = _SIG_PARAMS_RE.search(stripped)
            if sig:
                known.update(
                    bits[1].strip('=').lower()
                    for bits in (q.split() for q in sig.group(1).split(','))
                    if len(bits) >= 2)
            continue
        decl = _DECL_RE.match(stripped)
        if decl and not stripped.startswith(';'):
            known.add(decl.group(1).lower())

    for i, line in enumerate(lines):
        stripped = line.strip()
        if not stripped or stripped.startswith(';'):
            continue
        m = _MEMBER_STMT_RE.match(line)
        if (m and m.group(2).lower() not in known
                and not is_generated_script_type(m.group(2))):
            lines[i] = (f'{m.group(1)};{stripped}  ;NE: {m.group(2)} is not '
                        f'declared anywhere (dangling in the original mod)')
    return '\n'.join(lines)


def _fix_udf_call_arg_types(output_dir: str, sigs: dict, callers: dict) -> None:
    """Insert the casts a cross-script `X.TES4Call(...)` needs to compile.

    An OBSE user function's parameter type is inferred from how its OWN body
    uses the value, so a caller cannot know it until every script has
    converted.  Both inputs are collected AS each script converts: `sigs` is
    {script -> parameter types} and `callers` is {script -> (calls, types)}.

    Until this re-derived both by reading every generated `.psc` and
    regexing `Function TES4Call` headers and `X Property Y` declarations out of
    the output -- 40,586 files held to recover 36 signatures, then narrowed to
    the files containing a call.  It now rewrites the exact call TEXT the
    converter recorded, so the file is a string substitution rather than a
    parse of emitted Papyrus.
    """
    if not sigs or not callers or not os.path.isdir(output_dir):
        return
    fixed = 0
    for script_name, (calls, types) in sorted(callers.items()):
        edits = []
        for prop, args in calls:
            want = sigs.get(types.get(prop.lower(), '').lower())
            if not want or len(args) != len(want):
                continue
            cast = [f'({a} as {t})'
                    if _needs_cast(types.get(a.lower(), ''), t, a) else a
                    for a, t in zip(args, want)]
            if list(cast) == list(args):
                continue
            edits.append((f'{prop}.TES4Call({", ".join(args)})',
                          f'{prop}.TES4Call({", ".join(cast)})'))
        if not edits:
            continue
        path = os.path.join(output_dir, script_name + '.psc')
        try:
            with open(path, encoding='utf-8') as fh:
                text = fh.read()
        except OSError:
            continue
        new_text = text
        for before, after in edits:
            new_text = new_text.replace(before, after)
        if new_text != text:
            try:
                with open(path, 'w', encoding='utf-8') as fh:
                    fh.write(new_text)
                fixed += 1
            except OSError:
                pass
    if fixed:
        print(f'    UDF call arg casts inserted in {fixed} script(s)')



def _needs_cast(have: str, want: str, arg: str) -> bool:
    """Papyrus converts freely UP, so only a DOWNCAST needs an explicit `as`."""
    return (bool(have) and have.lower() in UDF_WIDE_TYPES
            and want.lower() not in UDF_WIDE_TYPES and ' as ' not in arg)


# `Owner.member` at the head of a statement, which is the shape a dangling
# cross-script reference takes.  Anchored so it only sees the STATEMENT's
# subject, never an identifier deeper in an expression.
_MEMBER_STMT_RE = re.compile(r'^(\s*)([A-Za-z_]\w*)\.(\w+)')

# A declaration's name: `Int foo`, `Foo Property bar Auto`, `Actor[] baz`.
_DECL_RE = re.compile(r'^\s*(?:\w+(?:\[\])?)\s+(?:Property\s+)?(\w+)\b',
                      re.IGNORECASE)
# The parameter list of a Function/Event header.
_SIG_PARAMS_RE = re.compile(r'\((.*)\)')


def primed_converter(rec: dict, xref: CrossRefGraph, source: str) -> ScriptConverter:
    """A converter primed for one record's script as the script stage primes it.

    Preloads the record's SCRO refs, maps names `source` spells staler than the
    SCRO table onto it (resolve_scro_aliases), and sets the quest poll delay and
    whether the script sits on a book. Reads the state script_worker_init seeds.
    """
    formid = rec.get('FormID', '')
    conv = ScriptConverter(xref)
    preload_scro_refs(conv, rec, xref)
    conv.set_scro_aliases(resolve_scro_aliases(source, scro_list(rec), xref, compiled_slots(rec)))
    conv.sc.quest_delay = _WORKER_CTX.get('quest_delays', {}).get(
        formid.upper(), 0.0)
    attached = xref.attached_signatures(formid)
    conv.sc.on_book = attached == {'BOOK'}
    conv.sc.on_item = bool(attached & CARRIED_SIGNATURES)
    conv.sc.picked_up = bool(attached) and attached <= CARRIED_SIGNATURES - {'BOOK'}
    conv.sc.on_object = bool(attached - {'', 'NPC_', 'CREA'})
    return conv


def _scpt_batch(records: list, output_dir: str, xref: CrossRefGraph, stats: dict):
    """Convert a batch of SCPT records (runs in parent or worker process)."""
    for rec in records:
        formid = rec.get('FormID', '')
        edid = rec.get('EditorID', '')
        sctx = rec.get('SCTX', '')
        if not sctx or not sctx.strip():
            continue

        try:
            extends = xref.get_extends_class(formid)
            conv = primed_converter(rec, xref, sctx)
            name = sanitize_name(edid or f'Script_{formid}')
            papyrus = conv.convert_standalone(name, sctx, extends, edid)

            # The FILENAME must match the ScriptName the converter emitted, or
            # the compiler cannot find the script by name.
            script_name = papyrus_script_name(name)
            write_psc(output_dir, script_name, papyrus)
            if conv.sc.udf_signature is not None:
                stats['udf_sigs'][script_name.lower()] = conv.sc.udf_signature
            if conv.sc.udf_calls:
                # BOTH type sources: an external ref becomes a property, and a
                # script-local `ref` is promoted to one.  The old pass saw both
                # because it regexed `X Property Y` out of the OUTPUT.
                types = {k.lower(): v
                         for k, v in conv.get_property_refs().items()}
                types.update(conv.sc.var_types)
                stats['udf_callers'][script_name] = (conv.sc.udf_calls, types)
            stats['scpt_ok'] += 1
            stats['todo_count'] += papyrus.count(';TODO')
        except Exception as e:
            stats['scpt_err'] += 1
            stats['errors'].append(f'SCPT {edid} ({formid}): {e}')


# Fragment lines that open the Skyrim service menus (appended to scripted
# INFOs under the Barter/Training topics; script-less ones get the shared
# static scripts of the same content instead).


def build_quest_script_vars(by_type: dict) -> dict:
    """quest fid (low-24) -> {script-local var index: name}.

    A TES4 `GetQuestVariable` condition stores the variable's SLSD INDEX; the
    name lives only in the SCPT the quest runs. `_seq_counter_condition` needs
    the name to emit a Papyrus property reference.
    """
    script_vars = {}
    for rec in by_type.get('SCPT', []):
        try:
            sfid = int(rec.get('FormID', ''), 16) & 0x00FFFFFF
        except ValueError:
            continue
        table = {}
        i = 0
        while f'Variable[{i}].Index' in rec:
            try:
                idx = int(rec[f'Variable[{i}].Index'])
            except (TypeError, ValueError):
                i += 1
                continue
            name = rec.get(f'Variable[{i}].Name')
            if name:
                table[idx] = name
            i += 1
        if table:
            script_vars[sfid] = table

    out = {}
    for rec in by_type.get('QUST', []):
        try:
            qfid = int(rec.get('FormID', ''), 16) & 0x00FFFFFF
            scri = int(rec.get('SCRI', '') or '0', 16) & 0x00FFFFFF
        except ValueError:
            continue
        if scri in script_vars:
            out[qfid] = script_vars[scri]
    return out





def _info_begin_fragment(body_lines: list, seq_gate: str,
                         length: float, said_once: list = (), holds=None) -> list:
    """Fragment_1 (OnBegin): report the line, move `said_once`, then hand the turn over.

    With `holds` (CrossRefGraph.holds) the gate test and the handoff sit in the owner's hold.

    The handoff belongs here rather than in OnEnd because TES4's synchronous
    Say let the result script hand over in the frame the line STARTED. Only a
    body that steps the gate's own counter is a sequencer and gets one.
    See: docs/commentary/script_convert.md#turn-handoff
    """
    handoff = []
    if seq_gate and body_lines:
        counter_step, rest = split_counter_step(body_lines, seq_gate)
        if counter_step:
            gated_rest, _ = split_stage_advances(rest)
            handoff, _ = split_turn_handoff(counter_step, gated_rest)
    out = ['Function Fragment_1(ObjectReference akSpeakerRef)',
           f'  TES4Polyfill.LineBegan(akSpeakerRef, {length:g}, Self.GetFormID())',
           *said_once]
    if handoff:
        owner = seq_gate.partition('.')[0]
        held = holds is not None and holds(owner)
        out += [f'  {owner}.{REMOTE_HOLD}()'] if held else []
        out.append(f"  If {seq_gate}  ; still this line's turn")
        out.extend('  ' + b for b in handoff)
        out.append('  EndIf')
        out += [f'  {owner}.{REMOTE_RELEASE}()'] if held else []
    return out + ['EndFunction', '']


def _info_end_fragment(body_lines: list, seq_gate: str, reveals,
                       service_kind, length: float, done_calls=()) -> list:
    """Fragment_0 (OnEnd): unlocks, the TES4 result, LineEnded, then the speaker's SayToDone.

    A poll waiting on this speaker must see the result's state writes before
    it can issue the next line. The body is gated only when it owns the
    handoff; when the QUEST SCRIPT advances the counter instead, the value has
    already moved on and gating here would discard the whole body.
    See: docs/commentary/script_convert.md#sequenced-fragment-surgery
    See: docs/commentary/script_convert.md#saytodone
    """
    out = ['Function Fragment_0(ObjectReference akSpeakerRef)']
    out += [f'  {add_topic_call(ScriptConverter.topic_reveals, gname)}' for gname in reveals]
    body_lines = state_writes_before_setstage(body_lines)
    counter_step, rest_body = split_counter_step(body_lines, seq_gate)
    if seq_gate and body_lines and counter_step:
        gated_rest, stage_advances = split_stage_advances(rest_body)
        _, end_rest = split_turn_handoff(counter_step, gated_rest)
        if end_rest:
            out.append(f"  If {stepped_gate(seq_gate, counter_step)}"
                       f"  ; turn still ours (counter stepped in OnBegin)")
            out.extend('  ' + b for b in end_rest)
            out.append('  EndIf')
        out.extend(stage_advances)
    else:
        out.extend(body_lines)
    if service_kind:
        out.append(SERVICE_MENU_CALL[service_kind])
    out.append(f'  TES4Polyfill.LineEnded(akSpeakerRef, {length:g})')
    return out + list(done_calls) + ['EndFunction', '']


#: Seconds past a line's own length after which its OnEnd counts as lost; an unvoiced line has no length.
_END_GRACE = 3.0
_UNVOICED_WAIT = 12.0


#: OnBegin's opening when a line has several responses: a begin by the pending speaker is only his next response.
_NEXT_RESPONSE = ['  If TES4_pending > 0 && TES4_speaker == akSpeakerRef', '    Return', '  EndIf',
                  '  TES4_speaker = akSpeakerRef']


def _end_watch(begin: list, end: list, length: float, responses: int = 1) -> list:
    """The two fragments, with OnBegin running a non-empty OnEnd itself when the engine never does.

    A count of lines begun and not yet ended keeps one INFO's overlapping
    speakers apart; a line of several `responses` counts once. OnEnd waits (2 s
    at most) until OnBegin's own steps are done, as a cut line's OnEnd can run
    while they are under way.
    See: docs/commentary/script_convert.md#lost-line-ends
    """
    if len(end) <= 4:
        return begin + end
    wait = length + _END_GRACE if length > 0 else _UNVOICED_WAIT
    several = responses > 1
    begun = [begin[0], *(_NEXT_RESPONSE if several else ()), '  TES4_pending += 1', *begin[1:-2], '  TES4_stepped += 1',
             f'  Utility.Wait({wait:g})', '  If TES4_pending > 0',
             '    Fragment_0(akSpeakerRef)  ; its OnEnd never came', '  EndIf', *begin[-2:]]
    ended = [end[0], '  If TES4_pending <= 0', '    Return', '  EndIf', '  TES4_pending -= 1',
             '  Int TES4_waits = 0', '  While TES4_stepped <= 0 && TES4_waits < 40', '    Utility.Wait(0.05)',
             '    TES4_waits += 1', '  EndWhile', '  TES4_stepped -= 1', *end[1:]]
    held = ['ObjectReference TES4_speaker'] if several else []
    return ['Int TES4_pending', 'Int TES4_stepped', *held, ''] + begun + ended


def _info_batch(records: list, output_dir: str, xref: CrossRefGraph,
                stats: dict, info_reveals: dict = None,
                service_topics: dict = None):
    """Convert a batch of INFO records into `TES4_TIF__<fid>` fragment scripts.

    Fragment_1 (OnBegin) calls LineBegan and moves said-once globals;
    Fragment_0 (OnEnd) sets `info_reveals` unlock globals, runs the TES4 result,
    opens the `service_topics` menu, then calls LineEnded. An INFO whose
    fragment would do nothing gets none (info_needs_fragment, shared with the
    importer's VMAD writer). Must match the VMADs the importer writes.

    See: docs/commentary/script_convert.md#polled-conversations
    """
    info_reveals = info_reveals or {}
    service_topics = service_topics or {}
    for rec in records:
        formid = rec.get('FormID', '')
        if not formid:
            continue
        has_script = bool(info_result_script(rec).strip())
        needed = info_needs_fragment(rec, info_reveals, service_topics)
        stats['info_total'] += int(has_script or not needed)
        if not needed:
            stats['info_ok'] += 1
            continue
        try:
            script_name, papyrus = _info_fragment_psc(
                rec, xref, info_reveals.get(int(formid, 16) & 0xFFFFFF, []),
                service_topics.get(rec.get('ParentDIAL', ''), ''))
            write_psc(output_dir, script_name, papyrus)
            stats['info_ok'] += int(has_script)
            stats['todo_count'] += papyrus.count(';TODO')
        except Exception as e:
            stats['info_err'] += 1
            stats['errors'].append(f'INFO {formid}: {e}')


def _said_once_lines(fid24: int, reveals) -> list:
    """Begin-fragment lines moving the said-once globals among `reveals`.

    The INFO's own global goes 0 -> 1 (begun); the global of a line it
    answers goes 1 -> 2, which retires that line.
    """
    own = said_once_global(fid24)
    out = []
    for gname in reveals:
        if gname.startswith(SAID_ONCE_PREFIX):
            before, after = (0, 1) if gname == own else (1, 2)
            out += [f'  If {gname}.GetValue() == {before}',
                    f'    {gname}.SetValue({after})', '  EndIf']
    return out


def _first_say_only(lines: list) -> list:
    """`lines` run only on the line's first speaking (empty stays empty).

    See: docs/commentary/tes5_import_dialogue.md#said-once-retires-at-the-chain-end
    """
    if not lines:
        return []
    return ['  If TES4_firstSay', *('  ' + b for b in lines), '  EndIf']


def _info_parts(rec: dict, result_script: str) -> tuple:
    """(Begin, End) sources of an INFO: FO3/FNV's Begin runs as the line starts; TES4's all runs at its end.

    See: docs/commentary/script_convert.md#fallout-begin-scripts
    """
    if not _WORKER_CTX.get('begin_scripts'):
        return '', result_script
    return rec.get('ResultScript') or '', rec.get('ResultScriptEnd') or ''


def _convert_info_part(conv: ScriptConverter, source: str) -> list:
    """One result-script part as TopicInfo fragment lines, a movie moved last ([] for none)."""
    return movie_last(conv.convert_fragment(source, 'TopicInfo')) if source.strip() else []


def _info_fragment_psc(rec: dict, xref: CrossRefGraph, reveals: list,
                       service_kind: str) -> tuple:
    """(script name, Papyrus source) of one INFO's TES4_TIF__<fid> fragment.

    Property declarations merge case-variant keys, most specific type wins,
    as the QUST-stage and standalone emitters do.
    """
    formid = rec['FormID']
    result_script = info_result_script(rec)
    body_lines, begun, prop_refs, conv = [], [], {}, None
    if result_script.strip():
        conv = primed_converter(rec, xref, result_script)
        begun, body_lines = (_convert_info_part(conv, part) for part in _info_parts(rec, result_script))
        prop_refs = dict(conv.sc.property_refs)
        begun = redress_runs(begun, armor_names(prop_refs))
        body_lines = redress_runs(body_lines, armor_names(prop_refs))
    length = info_seconds(ScriptConverter.say_durations, formid)
    seq_gate = sequence_gate(rec, _WORKER_CTX.get('quest_script_vars') or {},
                             _WORKER_CTX.get('quest_edid_by_fid') or {})
    tested = (_WORKER_CTX.get('choice_tests') or {}).get(int(formid, 16) & 0xFFFFFF, ())
    early, body_lines = order_writes(begun, body_lines, tested, rec, _WORKER_CTX.get('quest_script_vars') or {},
                                     _WORKER_CTX.get('quest_edid_by_fid') or {})
    own = said_once_global(int(formid, 16) & 0xFFFFFF)
    once = own in reveals and not seq_gate and bool(early or body_lines)
    if once:
        early, body_lines = _first_say_only(early), _first_say_only(body_lines)
    script_name = f'{script_prefix("_TIF__")}{formid}'
    out = [f'ScriptName {script_name} extends TopicInfo Hidden', '']
    out += ['Bool TES4_firstSay', ''] if once else []
    declared = {gname.lower() for gname in reveals}
    out += [f'{property_type(gname)} Property {gname} Auto' for gname in reveals]
    if prop_refs:
        out += property_declarations(prop_refs, declared)
    if declared:
        out.append('')
    begin = _info_begin_fragment(
        body_lines, seq_gate, length,
        ([f'  TES4_firstSay = {own}.GetValue() == 0'] if once else [])
        + _said_once_lines(int(formid, 16) & 0xFFFFFF, reveals) + early, xref.holds)
    end = _info_end_fragment(
        body_lines, seq_gate,
        [g for g in reveals if not g.startswith((SAID_ONCE_PREFIX, GOODBYE_PREFIX))],
        service_kind, length,
        fragment_calls((_WORKER_CTX.get('say_to_done') or {}).get((rec.get('ParentDIAL') or '').upper(), ()))
        + goodbye_says(reveals))
    out += _end_watch(begin, end, length, int(rec.get('ResponseCount') or 1))
    if conv is not None:
        out.extend(conv.get_cell_family_helpers())
    return script_name, '\n'.join(out)


def _pack_batch(records: list, output_dir: str, xref: CrossRefGraph, stats: dict):
    """Write the fragment script of every FO3/FNV package with a section to run, and a conversation's scene script.

    See: docs/commentary/script_convert.md#package-fragments
    """
    for rec in records:
        try:
            write_psc(output_dir, package_fragment_name(rec['FormID']), package_psc(rec, xref))
            if rec.get('PKDD.Type') == 'Conversation':
                write_psc(output_dir, scene_fragment_name(rec['FormID']), scene_psc(rec, xref))
            stats['pack_ok'] += 1
        except Exception as e:
            stats['pack_err'] += 1
            stats['errors'].append(f'PACK {rec.get("FormID")}: {e}')


def terminal_work(export_dir: str) -> list:
    """Each FO3/FNV terminal with menu items, as its reachable menus (terminal_plan.reachable_menus)."""
    terms = {r['FormID'].upper(): r for r in load_records(export_dir, ('TERM',)).get('TERM', ())}
    return [reachable_menus(r, terms) for r in terms.values() if item_count(r)]


def _term_batch(work: list, output_dir: str, xref: CrossRefGraph, stats: dict):
    """Write the TM_ script of every terminal with menu items.

    See: docs/commentary/script_convert.md#terminals
    """
    for menus in work:
        try:
            write_psc(output_dir, terminal_script_name(menus[0]['FormID']), terminal_psc(menus, xref))
            stats['term_ok'] += 1
        except Exception as e:
            stats['term_err'] += 1
            stats['errors'].append(f'TERM {menus[0].get("FormID")}: {e}')


def _qust_batch(records: list, output_dir: str, xref: CrossRefGraph,
                stats: dict, stage_reveals: dict = None):
    """Write one `_QF_` script per QUST that has stage fragments.

    stage_reveals ({(quest_edid_lower, stage): [unlock global names]}) marks
    stages whose TES4 result scripts contained `AddTopic X`.
    See: docs/commentary/script_convert.md#quest-fragments
    """
    stage_reveals = stage_reveals or {}
    for rec in records:
        edid = rec.get('EditorID', '')
        fragments = stage_fragments(rec) if edid else []
        if not fragments:
            continue
        scripted = scripted_count(fragments)
        stats['qust_total'] += scripted
        try:
            script_name, papyrus = quest_fragment_psc(
                rec, edid, xref, fragments, stage_reveals)
            write_psc(output_dir, script_name, papyrus)
            stats['qust_ok'] += scripted
            stats['todo_count'] += papyrus.count(';TODO')
        except Exception as e:
            stats['qust_err'] += scripted
            stats['errors'].append(f'QUST {edid}: {e}')


# ===========================================================================
# VMAD binary helpers (for tes5_import integration)
# ===========================================================================

def build_vmad_quest_fragments(quest_edid: str, stage_fragments: list[tuple[int, int]],
                               property_values: dict = None,
                               attached_script: tuple = None,
                               alias_scripts: list = None,
                               quest_fid: int = 0) -> bytes:
    """Build VMAD binary for a QUST record with stage script fragments and/or
    an attached quest script.

    Args:
        quest_edid: Quest EditorID
        stage_fragments: list of (stage_index, log_index) tuples; may be empty
            when only an attached script is present (vanilla then writes the
            fragments section with count=0 and an EMPTY file name — e.g.
            MS12PostQuest / WIThief01 in Skyrim.esm).
        property_values: optional dict {property_name: formid} for the QF
            fragment script's properties
        attached_script: optional (script_name, {prop: formid}) for the
            converted TES4 quest script (SCRI) to attach alongside
        alias_scripts: optional [(alias_id, [(script_name, {prop: formid})])]
            binding scripts to this quest's reference aliases (how vanilla
            hosts player-side logic — JailQuestPlayerScript on JailQuest's
            alias 15, TutorialPlayerScript on TutorialEnchanting's alias 5).
        quest_fid: this quest's own output FormID.  The alias entry's
            ScriptPropertyObject names the QUEST, not the alias target —
            verified against Skyrim.esm, where every alias group's formID is
            the owning QUST's.

    Returns VMAD binary data.
    """
    script_name = papyrus_script_name(quest_edid, script_prefix('_QF_'))
    buf = bytearray()

    # VMAD header
    buf += struct.pack('<HH', 5, 2)  # version=5, objectFormat=2

    scripts = []
    if stage_fragments:
        scripts.append((script_name, property_values or {}))
    if attached_script:
        scripts.append(attached_script)

    buf += struct.pack('<H', len(scripts))
    for sname, props in scripts:
        buf += _pack_wstring(sname)
        buf += struct.pack('<B', 0)   # flags=0
        buf += struct.pack('<H', len(props))
        for pname, fid in props.items():
            buf += _pack_wstring(pname)
            buf += struct.pack('<BB', 1, 1)       # type=Object, status=Edited
            buf += struct.pack('<HhI', 0, -1, fid) # unused=0, alias=-1, FormID

    # Script fragments (quest type, wbScriptFragmentsQuest):
    #   S8  Extra bind data version = 2
    #   U16 FragmentCount
    #   LenString(U16) FileName
    buf += struct.pack('<b', 2)                  # Extra bind data version = 2
    buf += struct.pack('<H', len(stage_fragments))  # FragmentCount
    buf += _pack_wstring(script_name if stage_fragments else '')  # FileName
    for stage_idx, log_idx in stage_fragments:
        frag_name = f'Fragment_Stage_{stage_idx:04d}_Item_{log_idx}'
        buf += struct.pack('<H', stage_idx)   # Quest Stage (U16)
        buf += struct.pack('<h', 0)           # Unknown (S16)
        buf += struct.pack('<i', log_idx)     # Quest Stage Index = log entry index (S32)
        buf += struct.pack('<b', 1)           # Unknown (S8) — vanilla always 1
        buf += _pack_wstring(script_name)
        buf += _pack_wstring(frag_name)

    # Alias-script array (wbVMADFragmentedQUST: Version, ObjectFormat, Scripts,
    # ScriptFragmentsQuest, **Aliases**) — an S16 count followed by that many
    # alias-script entries.  A QUST VMAD is malformed without it, and the engine
    # parses VMAD strictly: running off the end of the buffer where it expects
    # this count aborts the record's whole script/alias binding, so EVERY quest
    # alias fills as NONE *and* every QF script property comes back None.  That
    # is the real reason converted quests showed a journal objective but never a
    # marker.  Verified against Skyrim.esm: vanilla QUST VMADs end with exactly
    # these two bytes (e.g. DBSideContract03's 643-byte VMAD parses to 643/643
    # only once the trailing count is read).
    #
    # Each entry (xEdit wbArrayS('Aliases', ...), byte layout confirmed by
    # parsing JailQuest / TutorialEnchanting / MQSkyHavenSparring out of
    # Skyrim.esm):
    #   ScriptPropertyObject  U16 unused, S16 aliasID, U32 formID (the QUEST's)
    #   S16 Version, S16 ObjectFormat
    #   S16 script count, then that many ordinary script entries
    alias_scripts = alias_scripts or []
    buf += struct.pack('<h', len(alias_scripts))
    for alias_id, scripts in alias_scripts:
        buf += struct.pack('<HhI', 0, alias_id, quest_fid)
        buf += struct.pack('<hh', 5, 2)          # version=5, objectFormat=2
        buf += struct.pack('<h', len(scripts))
        for sname, props in scripts:
            buf += _pack_wstring(sname)
            buf += struct.pack('<B', 0)          # flags=0
            buf += struct.pack('<H', len(props))
            for pname, fid in props.items():
                buf += _pack_wstring(pname)
                buf += struct.pack('<BB', 1, 1)  # type=Object, status=Edited
                buf += struct.pack('<HhI', 0, -1, fid)

    return bytes(buf)


#: `[ref.]Say[To] [target][,] <TopicEDID>`: SayTo puts the target first, and TES4 allows a comma after it.
_TES4_SAY_RE = re.compile(
    r'\b(?:\w+\s*\.\s*)?say(to)?\s+(\w+)(?:\s*,\s*(\w+)|\s+(\w+))?', re.IGNORECASE)


def scan_say_topic_fids(by_type: dict) -> set:
    """DIAL FormIDs (upper hex, as INFO.ParentDIAL stores them) whose topic a
    script drives via Say/SayTo, a StartConversation walk reaches, or the export
    marks `ScriptSaid=1` (a source whose scripts are not TES4 text: Redguard's lines).

    Keyed by FORMID, not EditorID: an INFO record carries only
    `ParentDIAL=000000AA`, so the emitter would otherwise have to resolve a
    name it does not have.  Resolving here also means the lookup in
    info_needs_fragment() is a plain set membership test.
    """
    names = scan_say_topics(by_type)
    walked = reachable_topics(by_type)
    out = set()
    for rec in by_type.get('DIAL', []):
        edid = (rec.get('EditorID') or '').strip().lower()
        fid = (rec.get('FormID') or '').strip().upper()
        if fid and ((edid and edid in names) or int(fid, 16) in walked or rec.get('ScriptSaid') == '1'):
            out.add(fid)
    return out


def _said_topics(line: str, dial_edids: set) -> set:
    """The topic EditorIDs (lowercase) one script line's Say / SayTo calls name, quoted or not; SayTo names the target first."""
    out = set()
    for m in _TES4_SAY_RE.finditer(line.replace('"', '')):
        first, second = m.group(2), m.group(3) or m.group(4)
        cand = next((c for c in ((second, first) if m.group(1) else (first,)) if c and c.lower() in dial_edids), '')
        if cand:
            out.add(cand.lower())
    return out


def scan_say_topics(by_type: dict) -> set:
    """Topic EditorIDs (lowercase) that a TES4 script drives via Say/SayTo.

    Computed once, before the worker pool starts: the fragment emitter and
    the VMAD writer run in different processes.  A candidate must name a real
    DIAL, which drops the prose the regex also matches (Oblivion.esm: 98 raw
    candidates -> 31 topics).  Every script field the export uses is read on
    every record (SCTX, ResultScript, ResultScriptEnd, ScriptText).
    """
    dial_edids = {(r.get('EditorID') or '').strip().lower()
                  for r in by_type.get('DIAL', [])}
    dial_edids.discard('')
    if not dial_edids:
        return set()

    texts = [rec.get(field) or '' for kind in ('SCPT', 'INFO', 'QUST') for rec in by_type.get(kind, [])
             for field in ('SCTX', 'ResultScript', 'ResultScriptEnd', 'ScriptText')]
    topics = set()
    for text in texts + package_texts(by_type):
        for raw in text.splitlines():
            topics |= _said_topics(raw.split(';', 1)[0], dial_edids)
    return topics | say_to_done_topics(by_type.get('SCPT', []), dial_edids)


def info_needs_fragment(rec: dict, info_reveals: dict = None,
                        service_topics: dict = None) -> bool:
    """Does this INFO need a Papyrus fragment script at all?

    🛑 THE SINGLE SOURCE OF TRUTH: the fragment emitter (`_info_batch`) and the
    VMAD writer (`tes5_import.dialogue.converter`) must agree exactly, so both
    call this.  True when the INFO has a TES4 result script, reveals AddTopic
    unlock globals, opens a service menu, or sits on a script-driven topic
    whose SayLine needs the Begin/End hooks.

    See: docs/commentary/script_convert.md#info-fragment-stutter
    """
    from script_convert.converter import ScriptConverter
    info_reveals = info_reveals or {}
    service_topics = service_topics or {}

    result_script = info_result_script(rec).strip()
    if result_script:
        code = [ln for ln in result_script.splitlines()
                if ln.strip() and not ln.strip().startswith(';')]
        if code:
            return True

    try:
        fid24 = int(rec.get('FormID') or '0', 16) & 0xFFFFFF
    except (TypeError, ValueError):
        fid24 = 0
    if fid24 and fid24 in info_reveals:
        return True

    parent = (rec.get('ParentDIAL') or '').strip()
    if parent and parent in service_topics:
        return True

    # Script-driven topic: SayLine reads the line's start and length from the
    # Begin/End fragments, so these must keep theirs.
    return bool(parent) and parent.upper() in ScriptConverter.say_topics


def build_vmad_info_fragment(info_formid: str, property_values: dict = None,
                             script_name: str = None) -> bytes:
    """Build VMAD binary for an INFO record's fragment script.

    Every INFO carries BOTH fragments (flags 0x03): `Fragment_1` (OnBegin) and
    `Fragment_0` (OnEnd) — the line hooks TES4Polyfill.SayLine relies on, see
    _info_batch.  A flag bit with no matching function in the .pex makes the
    engine bind a missing function, so the emitter and this builder must never
    disagree: both are unconditional.

    Args:
        info_formid: INFO FormID string (e.g. "00012345")
        property_values: optional dict {property_name: formid} for script properties
        script_name: override the per-INFO TES4_TIF__ name with a shared static
            fragment script (e.g. TES4_ShowBarterMenu for the service-menu
            fallback INFO); the static scripts define both fragments too.

    Returns VMAD binary data.
    """
    script_name = script_name or f'{script_prefix("_TIF__")}{info_formid}'
    buf = bytearray()

    # VMAD header
    buf += struct.pack('<HH', 5, 2)   # version=5, objectFormat=2

    # Attached scripts: 1 script with properties
    buf += struct.pack('<H', 1)       # 1 attached script
    buf += _pack_wstring(script_name)
    buf += struct.pack('<B', 0)       # flags=0
    # Properties
    if property_values:
        buf += struct.pack('<H', len(property_values))
        for pname, fid in property_values.items():
            buf += _pack_wstring(pname)
            buf += struct.pack('<BB', 1, 1)       # type=Object, status=Edited
            buf += struct.pack('<HhI', 0, -1, fid) # unused=0, alias=-1, FormID
    else:
        buf += struct.pack('<H', 0)   # propertyCount=0

    # Script fragments for INFO (wbScriptFragmentsInfo):
    #   S8  Extra bind data version = 2
    #   U8  Flags: bit0=OnBegin, bit1=OnEnd (no other bits defined for INFO)
    #   LenString(U16) FileName
    #   For each set bit in Flags, one fragment: S8 Unknown + LenString ScriptName + LenString FragmentName
    # Fragment count is implicit (popcount of Flags bits 0-1).
    #
    # 🛑 THE ENTRIES ARE POSITIONAL, NOT NAME-BOUND.  The engine walks the set
    # flag bits in order (bit0 OnBegin, then bit1 OnEnd) and binds the Nth
    # entry to the Nth set bit; the FragmentName string is arbitrary.  Verified
    # against a real Skyrim.esm: of the 250 INFOs carrying BOTH, some name them
    # ('Fragment_0','Fragment_1') and others ('Fragment_1','Fragment_0') or
    # ('Fragment_1','Fragment_2') — the order of the ENTRIES is what decides,
    # so the Begin entry must be written FIRST.  Writing them the other way
    # round runs the End body when the line starts and vice versa.
    buf += struct.pack('<b', 2)        # Extra bind data version = 2
    buf += struct.pack('<B', 0x03)     # bit0=OnBegin, bit1=OnEnd
    buf += _pack_wstring(script_name)  # FileName

    # OnBegin entry FIRST (bit0) — reports the line's start and length.
    buf += struct.pack('<B', 1)
    buf += _pack_wstring(script_name)
    buf += _pack_wstring('Fragment_1')

    # OnEnd entry (bit1) — the result script, then the line-over hook.
    buf += struct.pack('<B', 1)        # Unknown (always 1 in vanilla Skyrim.esm)
    buf += _pack_wstring(script_name)  # ScriptName
    buf += _pack_wstring('Fragment_0') # FragmentName

    return bytes(buf)


def build_vmad_package_fragment(script_name: str, value_props: dict = None, object_props: dict = None,
                                on_begin: str = '', on_end: str = 'Fragment_0', on_change: str = '') -> bytes:
    """VMAD attaching `script_name` to a PACK: functions `on_begin` / `on_end` / `on_change` ('' for none).

    xEdit wbVMADFragmentedPACK: the script block, then bind version 2, flags
    (bit0 OnBegin, bit1 OnEnd, bit2 OnChange), FileName, and one entry per set flag bit in that order.
    """
    fragments = [name for name in (on_begin, on_end, on_change) if name]
    flags = (0x01 if on_begin else 0) | (0x02 if on_end else 0) | (0x04 if on_change else 0)
    buf = build_vmad_object_script(script_name, object_props, value_props)
    buf += struct.pack('<bB', 2, flags) + _pack_wstring(script_name)
    for name in fragments:
        buf += struct.pack('<B', 1) + _pack_wstring(script_name) + _pack_wstring(name)
    return buf


def build_vmad_scene_fragment(script_name: str, object_props: dict = None, on_begin: str = 'Fragment_0',
                              on_end: str = 'Fragment_1') -> bytes:
    """VMAD attaching `script_name` to a SCEN: its OnBegin and OnEnd functions, no phase fragments.

    xEdit wbVMADFragmentedSCEN: the script block, then bind version 2, flags (bit0 OnBegin, bit1 OnEnd),
    FileName, one entry per set flag in that order, and a u16 count of phase fragments.
    """
    fragments = [name for name in (on_begin, on_end) if name]
    flags = (0x01 if on_begin else 0) | (0x02 if on_end else 0)
    buf = build_vmad_object_script(script_name, object_props)
    buf += struct.pack('<bB', 2, flags) + _pack_wstring(script_name)
    for name in fragments:
        buf += struct.pack('<B', 1) + _pack_wstring(script_name) + _pack_wstring(name)
    return buf + struct.pack('<H', 0)


#: VMAD property type codes (objectFormat 2): Object, String, Int32, Float, Bool.
_VMAD_PROP_OBJECT, _VMAD_PROP_STRING, _VMAD_PROP_INT, _VMAD_PROP_FLOAT, _VMAD_PROP_BOOL = 1, 2, 3, 4, 5
#: VMAD array type codes: Object, String, Int32 and Float arrays.
_VMAD_PROP_OBJECT_ARRAY, _VMAD_PROP_STRING_ARRAY, _VMAD_PROP_INT_ARRAY, _VMAD_PROP_FLOAT_ARRAY = 11, 12, 13, 14


def build_vmad_object_script(script_name: str,
                             object_props: dict = None,
                             value_props: dict = None) -> bytes:
    """Object VMAD: one script, `object_props` and typed `value_props`."""
    return struct.pack('<HHH', 5, 2, 1) + _script_entry(script_name, object_props, value_props)


def append_vmad_object_script(existing: bytes, script_name: str,
                              object_props: dict = None,
                              value_props: dict = None) -> bytes:
    """Add one more attached script to an already-built object VMAD.

    A record's VMAD is a script list, and each attached script gets its own
    event handlers; the entries after the count are a flat sequence, so the
    count is bumped and the new entry appended without reparsing the first.
    `existing` may be empty, in which case this is build_vmad_object_script.
    """
    if not existing:
        return build_vmad_object_script(script_name, object_props, value_props)
    version, obj_format, count = struct.unpack_from('<HHH', existing, 0)
    return (struct.pack('<HHH', version, obj_format, count + 1) + existing[6:]
            + _script_entry(script_name, object_props, value_props))


def build_vmad_quest_script(script_name: str, value_props: dict) -> bytes:
    """Quest VMAD: one attached script with typed `value_props`, no fragments, no alias scripts."""
    return (struct.pack('<HHH', 5, 2, 1) + _script_entry(script_name, None, value_props)
            + struct.pack('<bH', 2, 0) + _pack_wstring('') + struct.pack('<h', 0))


def _script_entry(script_name: str, object_props: dict = None,
                  value_props: dict = None) -> bytes:
    """One attached script: its name, flags 0, then its properties (status Edited)."""
    object_props = object_props or {}
    value_props = value_props or {}
    out = _pack_wstring(script_name) + struct.pack('<BH', 0, len(object_props) + len(value_props))
    for pname, fid in object_props.items():
        out += _pack_wstring(pname) + struct.pack('<BBHhI', _VMAD_PROP_OBJECT, 1, 0, -1, fid)
    for pname, (kind, value) in value_props.items():
        out += _pack_wstring(pname) + _property_value(kind, value)
    return out


def _property_value(kind: str, value) -> bytes:
    """A literal property's type byte, status and payload."""
    if kind == 'float':
        return struct.pack('<BBf', _VMAD_PROP_FLOAT, 1, float(value))
    if kind == 'bool':
        return struct.pack('<BBB', _VMAD_PROP_BOOL, 1, 1 if value else 0)
    if kind == 'string':
        return struct.pack('<BB', _VMAD_PROP_STRING, 1) + _pack_wstring(value)
    if kind == 'object':
        return struct.pack('<BBHhI', _VMAD_PROP_OBJECT, 1, 0, -1, value)
    if kind == 'objects':
        return (struct.pack('<BBI', _VMAD_PROP_OBJECT_ARRAY, 1, len(value))
                + b''.join(struct.pack('<HhI', 0, -1, fid) for fid in value))
    if kind == 'ints':
        return struct.pack(f'<BBI{len(value)}i', _VMAD_PROP_INT_ARRAY, 1, len(value), *value)
    if kind == 'floats':
        return struct.pack(f'<BBI{len(value)}f', _VMAD_PROP_FLOAT_ARRAY, 1, len(value), *value)
    if kind == 'strings':
        return struct.pack('<BBI', _VMAD_PROP_STRING_ARRAY, 1, len(value)) + b''.join(map(_pack_wstring, value))
    return struct.pack('<BBi', _VMAD_PROP_INT, 1, int(value))


def _pack_wstring(s: str) -> bytes:
    """Pack a VMAD wstring: U16 length + UTF-8 bytes."""
    encoded = s.encode('utf-8')
    return struct.pack('<H', len(encoded)) + encoded


# ===========================================================================
# CLI
# ===========================================================================

def main():
    parser = argparse.ArgumentParser(description='Convert TES4 scripts to Papyrus')
    parser.add_argument('export_dir', help='Path to export directory (e.g. export/Oblivion.esm)')
    parser.add_argument('-o', '--output', default=None,
                        help='Output dir for .psc files (default: output/oblivion.esm/scripts/source)')
    parser.add_argument('--workers', type=int, default=None, help='Worker threads')
    args = parser.parse_args()

    output_dir = args.output
    if output_dir is None:
        output_dir = os.path.join('output', 'oblivion.esm', 'scripts', 'source')

    convert_all_scripts(args.export_dir, output_dir, args.workers)


if __name__ == '__main__':
    main()
