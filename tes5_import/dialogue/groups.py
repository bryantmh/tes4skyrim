"""Assemble the DIAL/INFO/DLBR/DLVW hierarchy from converted records.

The record-level conversion lives in `converter.py`; this module decides
topic OWNERSHIP and walks the topic/INFO tree.  Calls run one way only --
nothing here is called from `converter.py`.

See: docs/commentary/tes5_import_dialogue.md#branches-views-topic-ownership
"""

import re
import struct
from collections import Counter, defaultdict
from ..base.text_reader import get_formid_index_offset, info_result_script
from .quest import (bark_choice_gate_bytes, compute_quest_priorities,
                    has_quest_state_condition)
from .own_stage import quest_ids, revealer_gates
from ..base.vanilla_quests import engine_quest_edid
from ..base.writer import pack_group
from .arrest import force_greet_topic
from .template_voices import TEMPLATE_VOICES
from .voice_gate import bind_recordings, info_voice_types
from ..base.equivalents import (CUSTOM_VTYP_EDIDS, VOICE_TYPE_MAP,
                                VTYP_EDID_BY_FID)
from ..record_types.world_falloutnv import is_fallout_export
from ..record_types.repair_service import repair_gate
from ..record_types.common import (get_formid, get_int, get_str,
                                   pack_record, pack_string_subrecord,
                                   pack_subrecord)
from ..base.conditions_falloutnv import authors_voice_type
from ..base.conditions import (
    FUNC_GET_GLOBAL_VALUE,
    FUNC_GET_IN_FACTION,
    FUNC_GET_IS_ID,
    FUNC_GET_IS_VOICE_TYPE,
    FUNC_GET_OFFERS_SERVICES_NOW,
    FUNC_GET_QUEST_RUNNING,
    build_ctda,
    build_or_chain,
    convert_ctda,
    convert_ctda_list_with_strings,
    get_speak_as_topics,
    has_any_conditions,
    has_audience_condition,
    read_func_param_fids,
    read_getisid_fids,
    shared_state_conditions,
)

from .scripted_greetings import greeting_gate
from .converter import (DIAL_TYPE_CONVERSATION, SERVICE_MENU_SCRIPTS,
    CONV_KEEP_EDIDS,
    is_npc_to_npc_conversation, make_conversation_quest,
    make_generic_quest, register_conversation_chains,
    SCENE_TOPIC, choice_fids, classify_topic, collect_tclt_target_fids, set_unemitted_topics,
    convert_DIAL, convert_INFO, make_dlbr, make_dlvw, no_rumors_gate, service_menu_entry,
    service_menu_kind,
    should_skip_dial, voice_file_prefix,
    GREET_TOPIC_BY_QUEST, EMPTY_DIAL_FIDS, lip_texts, startable_quests)
from .conversation_routes import reachable_topics
from .goodbye_fallback import goodbye_topics
from .say_topics import (FORCE_GREET_SLOTS, SAY_TOPIC_DISPOSITIONS,
                         build_say_topic_dispositions)
from .radio_lines_falloutnv import RADIO_QUEST, is_station_line, note_radio_line, radio_quest, radio_state
from .speak_as import SCENE_QUEST_EDID, scene_quest_fid, speaker_subrecords
from .conversation_scenes_falloutnv import (build_conversation_scenes, capture_line, conversation_held,
                                            copied_by_scene, held_live_topic, scene_held)
from .follow_ups_falloutnv import (FOLLOW_UP_TOPICS, build_follow_up_topics, capture_follow_up, lead_topic,
                                   plan_follow_ups)

#: Source topic -> IsInDialogueWithPlayer its lines need: a GREETING opens a conversation, a HELLO never does.
IN_DIALOGUE = {'GREETING': 1.0, 'HELLO': 0.0}


def _scan_startable_quests(by_type: dict) -> set:
    """Fill `startable_quests`; return start-game-enabled quest FormIDs.

    Startable = start-game-enabled, or named by a StartQuest/SetStage in the
    plugin.  Stays EMPTY with no SCPT records: empty means "unknown".

    See: docs/commentary/tes5_import_dialogue.md#branches-views-topic-ownership
    """
    sge_quest_fids = {get_formid(r, 'FormID') for r in by_type.get('QUST', [])
                      if (get_int(r, 'DATA.Flags') & 0x01)
                      and get_formid(r, 'FormID')}
    startable = set(sge_quest_fids)
    start_re = re.compile(r'\b(?:startquest|setstage)\s+"?([A-Za-z_]\w*)"?',
                          re.IGNORECASE)
    qfid_by_edid = {get_str(r, 'EditorID', '').lower(): get_formid(r, 'FormID')
                    for r in by_type.get('QUST', []) if get_str(r, 'EditorID')}

    def harvest(text):
        """Add every quest a StartQuest/SetStage in `text` names."""
        for m in start_re.finditer(text or ''):
            f = qfid_by_edid.get(m.group(1).lower())
            if f:
                startable.add(f)

    for r in by_type.get('SCPT', []):
        harvest(r.get('SCTX', ''))
    for r in by_type.get('QUST', []):
        for k, v in r.items():
            if k.endswith('ResultScript'):
                harvest(v if isinstance(v, str) else '')
    for r in by_type.get('INFO', []):
        harvest(info_result_script(r))

    startable_quests.clear()
    if by_type.get('SCPT'):
        startable_quests.update(startable)
    return sge_quest_fids


def _quest_lookup_tables(by_type, dials, fid_to_edid, generic_quest_fid,
                         offset, script_vars):
    """Quest tables: (EDID by FormID, FormID by EDID, quest-level CTDAs).

    The EDID map drives voice filenames and falls back to `fid_to_edid`, which
    is keyed by RAW source FormID, so the index byte is un-shifted first.
    CTDAs are keyed by RAW quest FormID.

    See: docs/commentary/tes5_import_dialogue.md#voice-files-lip-sync-audio
    """
    quest_edid_by_fid = {get_formid(r, 'FormID'): get_str(r, 'EditorID', '')
                         for r in by_type.get('QUST', [])
                         if get_formid(r, 'FormID')}
    if fid_to_edid:
        for rec in dials:
            qfid = get_formid(rec, 'Quest[0]')
            if not qfid or quest_edid_by_fid.get(qfid):
                continue
            raw = (((((qfid >> 24) & 0xFF) - offset) & 0xFF) << 24) \
                | (qfid & 0x00FFFFFF)
            edid = fid_to_edid.get(raw) or fid_to_edid.get(qfid)
            if edid:
                quest_edid_by_fid[qfid] = edid
    quest_edid_by_fid[generic_quest_fid] = 'TES4DialogueGeneric'
    if scene_quest_fid():
        quest_edid_by_fid[scene_quest_fid()] = SCENE_QUEST_EDID
    if radio_state['quest']:
        quest_edid_by_fid[radio_state['quest']] = RADIO_QUEST
    quest_fid_by_edid = {e.lower(): f
                         for f, e in quest_edid_by_fid.items() if e}

    quest_dialog_ctdas = {}
    for qr in by_type.get('QUST', []):
        qfid = get_formid(qr, 'FormID')
        if not qfid:
            continue
        pairs = convert_ctda_list_with_strings(qr, script_vars, offset)
        if pairs:
            quest_dialog_ctdas[qfid] = b''.join(
                pack_subrecord('CTDA', c)
                + (pack_string_subrecord('CIS2', s) if s else b'')
                for c, s in pairs)
    return quest_edid_by_fid, quest_fid_by_edid, quest_dialog_ctdas


def _is_script_topic(dial_rec, dial_fid) -> bool:
    """A script-driven Conversation topic, kept off the menu (not CONV_KEEP_EDIDS)."""
    return (get_int(dial_rec, 'DATA.Type') == DIAL_TYPE_CONVERSATION
            and get_str(dial_rec, 'EditorID', '') not in CONV_KEEP_EDIDS
            and (dial_fid & 0xFFFFFF) in SAY_TOPIC_DISPOSITIONS)


def _said_off_menu(dial_rec, dial_fid, unlock_plan) -> bool:
    """A topic only scripts speak: a script Conversation topic, or a said topic nothing reveals to the player.

    See: docs/commentary/tes5_import_dialogue.md#a-said-topic-keeps-its-speaker
    """
    fid24 = dial_fid & 0xFFFFFF
    return _is_script_topic(dial_rec, dial_fid) or (
        fid24 in SAY_TOPIC_DISPOSITIONS and fid24 in unlock_plan.get('unreachable', ()))


def _branch_is_linked(dial_rec, dial_fid, tclt_targets, bark_choice_targets,
                      unlock_plan) -> bool:
    """True when this topic's DLBR must be a Normal (non-top-level) branch.

    A TCLT target or a StartConversation force-greet topic never explicitly
    AddTopic'd stays off the menu; a TCLT target reached from a bark/greeting
    choice does not.  Script-driven Conversation topics and topics nothing
    ever adds are forced Normal.

    See: docs/commentary/tes5_import_dialogue.md#branches-views-topic-ownership
    """
    fid24 = dial_fid & 0xFFFFFF
    never_added = (fid24 not in unlock_plan['gated']
                   and fid24 not in unlock_plan.get('listed', ()))
    forced = get_str(dial_rec, 'EditorID', '').lower() in FORCE_GREET_SLOTS
    return ((never_added and (forced or (dial_fid in tclt_targets
                                         and dial_fid not in bark_choice_targets)))
            or _is_script_topic(dial_rec, dial_fid)
            or fid24 in unlock_plan.get('unreachable', ()))


def _topic_branch(dial_rec, writer, owner_qfid, tclt_targets,
                  bark_choice_targets, unlock_plan, stats) -> tuple:
    """(DLBR FormID, DLBR bytes) for a conversation topic; top-level unless linked."""
    dial_fid = get_formid(dial_rec, 'FormID')
    edid = get_str(dial_rec, 'EditorID', '')
    is_linked = _branch_is_linked(dial_rec, dial_fid, tclt_targets,
                                  bark_choice_targets, unlock_plan)
    if _is_script_topic(dial_rec, dial_fid):
        stats['script_topic_unlisted'] += 1
    dlbr_fid = writer.derive_formid('DLBR', dial_fid)
    dlbr_edid = f'TES4_{edid}_Branch' if edid else f'TES4_DLBR_{dlbr_fid:08X}'
    stats['branches'] += 1
    return dlbr_fid, make_dlbr(dlbr_fid, dlbr_edid, owner_qfid, dial_fid,
                               top_level=not is_linked)


def _menu_topic_fids(dials, info_by_dial, tclt_targets, bark_choice_targets,
                     unlock_plan) -> set:
    """FormIDs of the conversation topics that get a top-level branch.

    A bark's choice into one of these is dropped: see
    docs/commentary/tes5_import_dialogue.md#info-tclt-choice-filter
    """
    out = set()
    for d in dials:
        fid = get_formid(d, 'FormID')
        if should_skip_dial(d) or fid in EMPTY_DIAL_FIDS or not info_by_dial.get(fid):
            continue
        is_bark = classify_topic(get_str(d, 'EditorID', ''), get_int(d, 'DATA.Type'))[3]
        if not is_bark and not _branch_is_linked(
                d, fid, tclt_targets, bark_choice_targets, unlock_plan):
            out.add(fid)
    return out


def _bark_dial_fids(dials) -> set:
    """Remapped FormIDs of every bark DIAL (greeting, combat, detection).

    A bark INFO's choice pointing INTO this set is dropped -- the bark pass
    splits or merges that target -- while one pointing outside it is kept, so
    greeting-to-response routing survives.

    See: docs/commentary/tes5_import_dialogue.md#branches-views-topic-ownership
    """
    out = set()
    for d in dials:
        if should_skip_dial(d) or service_menu_kind(d):
            continue
        _c, _s, _snam, is_bark = classify_topic(
            get_str(d, 'EditorID', ''), get_int(d, 'DATA.Type'))
        if is_bark:
            out.add(get_formid(d, 'FormID'))
    return out


def register_unemitted_topics(by_type: dict, master_index) -> int:
    """Fill the say map, then the run's never-emitted topics (set_unemitted_topics); the count.

    Runs before a dependent plugin's nested INFOs convert, so their choices see the skip decision too.
    """
    if master_index is not None:
        _ensure_say_topics(by_type)
        _fill_say_dispositions(by_type)
    return set_unemitted_topics(by_type, master_index)


def _fill_say_dispositions(by_type: dict) -> None:
    """Fill SAY_TOPIC_DISPOSITIONS; must run before the first should_skip_dial.

    is_npc_to_npc_conversation reads it to spare script-spoken Type-1 topics,
    including those a StartConversation walk reaches through Choice links.
    Engine bark topics keep their non-identity RunOn=Target conditions.
    See: docs/commentary/tes5_import_dialogue.md#engine-fired-say-topics
    """
    engine_fired = frozenset(
        get_formid(d, 'FormID') & 0xFFFFFF for d in by_type.get('DIAL', [])
        if classify_topic(get_str(d, 'EditorID', ''), get_int(d, 'DATA.Type'))[3])
    SAY_TOPIC_DISPOSITIONS.clear()
    SAY_TOPIC_DISPOSITIONS.update(build_say_topic_dispositions(by_type, engine_fired))
    for fid in reachable_topics(by_type):
        SAY_TOPIC_DISPOSITIONS.setdefault(fid & 0xFFFFFF, ('drop', None))
    kinds = Counter(v[0] for v in SAY_TOPIC_DISPOSITIONS.values())
    print(f"    say-driven topics: {len(SAY_TOPIC_DISPOSITIONS)} "
          f"({kinds['ref']} retargeted to a unique ref, {kinds['drop']} drop "
          f"target-conditions, {kinds['target']} engine-fired drop identity only, "
          f"{kinds['keep']} package-spoken keep them)")


def _conversation_choices(info_rec: dict, bark_dial_fids) -> list:
    """The topics `info_rec` offers as choices, leaving out bark topics."""
    return [fid for fid in choice_fids(info_rec) if fid and fid not in bark_dial_fids]


def _scan_bark_choice_links(dials, infos, offset, script_vars, quests):
    """Bark topics and the conversation topics their choices reveal.

    Returns (bark_dial_fids, bark_choice_targets, bark_choice_gate).  A target
    is promoted to a top-level branch only when EVERY revealer supplies a real
    timing gate, and never when a normal conversation line also offers it --
    an inherited gate would dead-end that path.  The gate map holds one CTDA
    list per revealer; any live revealer suffices.

    See: docs/commentary/tes5_import_dialogue.md#branches-views-topic-ownership
    See: docs/commentary/tes5_import_dialogue.md#fallout-greeting-choices
    """
    bark_dial_fids = _bark_dial_fids(dials)

    bark_choice_targets = set()
    bark_choice_gate = defaultdict(list)
    revealers = defaultdict(list)
    conv_choice_targets = set()
    for info_rec in infos:
        is_bark_info = get_formid(info_rec, 'ParentDIAL') in bark_dial_fids
        targets_here = _conversation_choices(info_rec, bark_dial_fids)
        if not targets_here:
            continue
        if not is_bark_info:
            conv_choice_targets.update(targets_here)
            continue
        gates = revealer_gates(info_rec, offset, script_vars, quests)
        for cfid in targets_here:
            bark_choice_gate[cfid] += gates
            revealers[cfid].append(info_rec)
    for cfid, recs in revealers.items():
        if len(recs) == 1:
            bark_choice_gate[cfid] = revealer_gates(recs[0], offset, script_vars, quests, place=True)

    for cfid, gates in bark_choice_gate.items():
        if cfid in conv_choice_targets:
            continue
        if gates and all(len(g) > 0 for g in gates):
            bark_choice_targets.add(cfid)
    for cfid in list(bark_choice_gate):
        if cfid not in bark_choice_targets:
            del bark_choice_gate[cfid]
    return bark_dial_fids, bark_choice_targets, bark_choice_gate


def _quest_npc_sets(dials, info_by_dial) -> dict:
    """Per-quest NPC FormID sets, for fallback identity gating.

    Each line counts toward its own QSTI quest, so a shared topic such as
    GREETING credits every quest it serves.  Service-menu topics are excluded:
    their per-merchant GetIsIDs would widen the identity gate on every other
    topic the quest owns.

    See: docs/commentary/tes5_import_dialogue.md#voice-types-conditions
    """
    quest_npc_fids = defaultdict(set)
    for d in dials:
        if should_skip_dial(d) or service_menu_kind(d):
            continue
        topic_qfid = get_formid(d, 'Quest[0]')
        for info_rec in info_by_dial.get(get_formid(d, 'FormID'), []):
            qfid = get_formid(info_rec, 'QSTI.Quest') or topic_qfid
            if qfid:
                quest_npc_fids[qfid] |= read_getisid_fids(info_rec,
                                                          positive_only=True)
    return quest_npc_fids


def _emit_conversation_topics(dials, topic_args, bark_dials, conv_synth_fids,
                              view_branches, view_topics, stats):
    """Convert every non-bark topic; return (DIAL content, DLBR content).

    Bark topics are appended to `bark_dials` for the global pass instead --
    Skyrim honors one bark topic per subtype per quest, so they must be
    grouped across ALL bark DIALs.  `view_branches`, `view_topics`,
    `conv_synth_fids` and `stats` are filled in place.

    See: docs/commentary/tes5_import_dialogue.md#branches-views-topic-ownership
    """
    all_dial_content = b''
    all_dlbr = b''
    for dial_rec in dials:
        if (should_skip_dial(dial_rec)
                or get_formid(dial_rec, 'FormID') in EMPTY_DIAL_FIDS):
            stats['skipped'] += 1
            continue
        edid = get_str(dial_rec, 'EditorID', '')
        if not service_menu_kind(dial_rec):
            _c, _s, _snam, is_bark = classify_topic(
                edid, get_int(dial_rec, 'DATA.Type'))
            if is_bark:
                bark_dials.append(dial_rec)
                continue
        try:
            (content, dlbr_bytes, owner_qfid, dial_fid,
             dlbr_fid) = _build_one_topic(dial_rec, *topic_args)
            if not content:
                stats['skipped'] += 1
                continue
            if dial_rec.get('_synth_conv') is not None:
                conv_synth_fids[int(dial_rec['_synth_conv'])] = dial_fid
            all_dial_content += content
            if dlbr_bytes:
                all_dlbr += dlbr_bytes
                view_branches[owner_qfid].append(dlbr_fid)
            view_topics[owner_qfid].append(dial_fid)
            stats['topics'] += 1
        except Exception as e:
            print(f"  ERROR topic {get_str(dial_rec, 'EditorID', '?')}: {e}")
    return all_dial_content, all_dlbr


def run_vtyp_edids() -> dict:
    """This run's {VTYP FormID: EditorID}, with the recorded-voice index bound to it.

    Read from what the writer RECORDED; the CUSTOM_VTYP_EDIDS table is only the
    fallback for a run that wrote no VTYPs (an override plugin).
    See: docs/commentary/tes5_import_dialogue.md#voice-files-lip-sync-audio
    """
    vtyp_edid_by_fid = dict(VTYP_EDID_BY_FID)
    if not vtyp_edid_by_fid:
        for vt_edid, key in CUSTOM_VTYP_EDIDS.items():
            if VOICE_TYPE_MAP.get(key):
                vtyp_edid_by_fid[VOICE_TYPE_MAP[key]] = vt_edid
    bind_recordings(vtyp_edid_by_fid)
    return vtyp_edid_by_fid


def build_dialog_groups(by_type: dict, writer, npc_to_vtyp: dict,
                        fid_to_edid: dict = None, xref=None,
                        well_known_props: dict = None,
                        voice_map: dict = None,
                        unlock_plan: dict = None,
                        unlock_globals: dict = None,
                        script_vars: dict = None,
                        master_index=None,
                        plugin_stem: str = '') -> set:
    """Build the DIAL/INFO/DLBR/DLVW hierarchy with original-quest ownership.

    Returns the set of quest FormIDs that must go in the .seq file (the
    synthetic generic dialogue quest; real SGE quests are added by the QUST
    pass in import_main).

    voice_map, when given, is filled with {info_fid_low24: voice filename
    prefix} so the audio pipeline can name extracted voice files the way the
    Skyrim engine will look them up (owning quest EDID + topic EDID).
    """
    _ensure_say_topics(by_type)
    lip_texts.clear()
    dials = by_type.get('DIAL', [])
    infos = by_type.get('INFO', [])
    if not dials:
        return set()

    offset = get_formid_index_offset()

    # --- Synthetic generic dialogue quest (owns orphan conversation topics) ---
    generic_quest_fid = make_generic_quest(writer, 'TES4DialogueGeneric',
                                            'TES4 Generic Dialogue',
                                            master_index=master_index)
    # A quest REUSED from a master is already started by the master's .seq;
    # re-listing it here would start the master's quest from this plugin.
    generic_is_ours = not (master_index is not None
                           and generic_quest_fid in master_index)
    # Per-source-DIAL synthetic quests for the quest-less INFOs of bark topics.
    # Skyrim honors only one bark topic per subtype per quest, so GREETING and
    # HELLO (both HELO) cannot both dump their quest-less lines into one shared
    # generic quest — each bark DIAL with orphan lines gets its own quest.
    # Populated on demand by _build_bark_topics_per_quest; drained into SGE.
    bark_generic_quests = {}   # source DIAL EditorID -> synthetic quest FID

    _fill_say_dispositions(by_type)
    conv_plan, conv_synth_fids = _conversation_chains(by_type, writer, dials, infos, offset,
                                                      master_index, script_vars, plugin_stem)

    sge_quest_fids = _scan_startable_quests(by_type)

    quest_edid_by_fid, quest_fid_by_edid, quest_dialog_ctdas = \
        _quest_lookup_tables(by_type, dials, fid_to_edid, generic_quest_fid,
                             offset, script_vars)

    vtyp_edid_by_fid = run_vtyp_edids()

    # TES4 quest priorities: Oblivion picks the first passing INFO in QUEST
    # PRIORITY order (highest first), NOT file order. Our flattened topics are
    # evaluated by Skyrim in physical INFO order, so the arbitration must be
    # baked in by sorting each topic's children by their own quest's priority
    # (stable — file order preserved within a quest). Without this, e.g.
    # Azzan's low-priority(11) first-meeting intro outranks the priority-60
    # Fighters Guild ad greeting that reveals the join topics.
    quest_priority = compute_quest_priorities(by_type)

    info_by_dial = _infos_by_topic(dials, infos)
    tclt_targets = collect_tclt_target_fids(by_type)
    bark_dial_fids, bark_choice_targets, bark_choice_gate = \
        _scan_bark_choice_links(dials, [] if is_fallout_export(by_type) else infos, offset, script_vars,
                                quest_ids(by_type.get('QUST', [])))
    unlock_plan = unlock_plan or {'gated': {}, 'info_reveals': {},
                                  'stage_reveals': {}}
    unlock_globals = unlock_globals or {}

    quest_npc_fids = _quest_npc_sets(dials, info_by_dial)

    print(f"  Dialogue: {len(dials)} topics, {len(infos)} infos, "
          f"{len(npc_to_vtyp)} NPC->VTYP, {len(unlock_plan['gated'])} "
          f"AddTopic-gated topics, {len(unlock_plan['info_reveals'])} "
          f"revealer INFOs")

    stats = defaultdict(int)
    view_branches = defaultdict(list)
    view_topics = defaultdict(list)
    bark_dials = []

    topic_args = (info_by_dial, writer, offset, generic_quest_fid,
                  tclt_targets, bark_choice_targets, bark_choice_gate,
                  unlock_plan, unlock_globals, npc_to_vtyp,
                  quest_npc_fids, sge_quest_fids, quest_edid_by_fid,
                  quest_priority, voice_map,
                  fid_to_edid, xref, well_known_props,
                  quest_dialog_ctdas, vtyp_edid_by_fid, stats, script_vars,
                  quest_fid_by_edid)
    all_dial_content, all_dlbr = _emit_conversation_topics(
        dials, topic_args, bark_dials, conv_synth_fids,
        view_branches, view_topics, stats)

    # --- Global bark pass: one topic per (owning quest, subtype) ---
    bark_ctx = dict(
        npc_to_vtyp=npc_to_vtyp, sge_quest_fids=sge_quest_fids,
        offset=offset, unlock_plan=unlock_plan,
        unlock_globals=unlock_globals, fid_to_edid=fid_to_edid,
        well_known_props=well_known_props, xref=xref, voice_map=voice_map,
        quest_edid_by_fid=quest_edid_by_fid, quest_priority=quest_priority,
        quest_fid_by_edid=quest_fid_by_edid,
        quest_dialog_ctdas=quest_dialog_ctdas, vtyp_edid_by_fid=vtyp_edid_by_fid,
        bark_dial_fids=bark_dial_fids, stats=stats, script_vars=script_vars,
        menu_topic_fids=_menu_topic_fids(dials, info_by_dial, tclt_targets,
                                         bark_choice_targets, unlock_plan))
    bark_content, bark_sge = _build_bark_pass(
        bark_dials, info_by_dial, writer,
        bark_generic_quests, bark_ctx)
    content, branches, bark_sge = _follow_ups_and_driver(writer, bark_ctx, bark_sge, conv_plan,
                                                         conv_synth_fids, offset, plugin_stem)
    _write_dialogue_groups(writer, all_dial_content + bark_content + content, all_dlbr + branches,
                           view_branches, view_topics, stats)
    return ({generic_quest_fid} if generic_is_ours else set()) | bark_sge


def _ensure_say_topics(by_type: dict) -> None:
    """Fill ScriptConverter.say_topics from the export when the script stage has not.

    `--import-only` never runs the script stage, and an empty set would make
    info_needs_fragment() drop the Begin/End fragments SayLine depends on; both
    stages derive it from the same export with the same function, so they agree.
    """
    from script_convert.converter import ScriptConverter
    from script_convert.pipeline import scan_say_topic_fids
    if not ScriptConverter.say_topics:
        ScriptConverter.say_topics = scan_say_topic_fids(by_type)


def _conversation_chains(by_type, writer, dials, infos, offset, master_index, script_vars,
                         plugin_stem) -> tuple:
    """(conversation plan, synthesized topic ids): register the quest-advancing NPC conversations, plan follow-ups.

    Engine-scheduled conversations are replayed by a generated driver quest;
    registration reparents each chain's head onto a hidden topic and spares its
    member topics from the drop. Masterless plugins only: a dependent plugin's
    chains live against its master's records.
    """
    conv_plan = None
    if master_index is None:
        from .conversations import build_conversation_plan
        conv_plan = build_conversation_plan(by_type, script_vars=script_vars, plugin_stem=plugin_stem)
        if conv_plan['chains']:
            register_conversation_chains(conv_plan, dials, infos, offset)
    skipped_fids = {get_formid(d, 'FormID') for d in dials if should_skip_dial(d)}
    _strip_dead_tclt(infos, skipped_fids)
    print(f"    follow-up topics: {plan_follow_ups(by_type, writer, skipped_fids)}")
    n_conv = sum(1 for d in dials if is_npc_to_npc_conversation(d))
    n_chains = len(conv_plan['chains']) if conv_plan else 0
    print(f"    NPC-to-NPC conversation topics dropped: {n_conv}; "
          f"quest-advancing chains restored: {n_chains}")
    return conv_plan, {}


def _infos_by_topic(dials: list, infos: list) -> dict:
    """{DIAL FormID: its INFOs}, and EMPTY_DIAL_FIDS refilled with the topics that have none.

    A zero-INFO topic is never emitted nor linked to (Oblivion can never show
    it; in Skyrim it is an orphan the CK flags); service-menu topics are exempt,
    they synthesize a fallback INFO.
    """
    info_by_dial = defaultdict(list)
    for rec in infos:
        info_by_dial[get_formid(rec, 'ParentDIAL')].append(rec)
    EMPTY_DIAL_FIDS.clear()
    EMPTY_DIAL_FIDS.update(get_formid(d, 'FormID') for d in dials
                           if not info_by_dial.get(get_formid(d, 'FormID')) and not service_menu_kind(d))
    return info_by_dial


def _follow_ups_and_driver(writer, bark_ctx: dict, bark_sge: set, conv_plan, conv_synth_fids,
                           offset: int, plugin_stem: str) -> tuple:
    """(DIAL bytes, DLBR bytes, start-enabled quests): the follow-up topics, then the NPC-conversation driver quest."""
    content, branches = build_follow_up_topics(writer)
    content += build_conversation_scenes(writer)
    branches += b''.join(bark_ctx.get('blocking_branches', ()))
    if conv_plan and conv_plan['chains']:
        bark_sge = bark_sge | {make_conversation_quest(writer, conv_plan, conv_synth_fids,
                                                       bark_ctx.get('bark_topic_fids', {}), offset, plugin_stem)}
    return content, branches, bark_sge


def _write_dialogue_groups(writer, all_dial_content: bytes, all_dlbr: bytes, view_branches: dict,
                           view_topics: dict, stats: dict) -> None:
    """One DLVW per owning quest, then the DIAL / DLBR / DLVW groups, then the counts line."""
    all_dlvw = b''
    for qfid, branches in view_branches.items():
        dlvw_fid = writer.derive_formid('DLVW', qfid)
        all_dlvw += make_dlvw(dlvw_fid, f'TES4View_{qfid:08X}', qfid, branches, view_topics.get(qfid, []))
        stats['views'] += 1
    for sig, group in (('DIAL', all_dial_content), ('DLBR', all_dlbr), ('DLVW', all_dlvw)):
        if group:
            writer.add_raw_group(sig, group)
    print(f"    topics={stats['topics']} bark-topics={stats['bark_topics']} "
          f"infos={stats['infos']} "
          f"branches={stats['branches']} views={stats['views']} "
          f"skipped={stats['skipped']} voice-gated={stats['voice_gated']} "
          f"id-gated={stats['id_gated']} unlock-gated={stats['unlock_gated']} "
          f"revealers={stats['revealers']} quest-gated={stats['quest_gated']} "
          f"quest-cond-gated={stats['quest_cond_gated']}")


def read_getisid_fids_for_topic(child_infos: list) -> set:
    """Union of GetIsID NPC FormIDs across a topic's child INFOs."""
    npcs = set()
    for info_rec in child_infos:
        npcs |= read_getisid_fids(info_rec, positive_only=True)
    return npcs


def _strip_dead_tclt(infos: list, skipped_fids: set):
    """Remove TCLT choices that point at skipped topics."""
    if not skipped_fids:
        return
    for rec in infos:
        cc = get_int(rec, 'ChoiceCount')
        if cc > 0:
            kept = [rec.get(f'Choice[{i}]', '0') for i, f in enumerate(choice_fids(rec))
                    if f not in skipped_fids]
            for i in range(cc):
                rec.pop(f'Choice[{i}]', None)
            rec['ChoiceCount'] = str(len(kept))
            for i, raw in enumerate(kept):
                rec[f'Choice[{i}]'] = raw
        elif choice_fids(rec)[0] in skipped_fids:
            rec.pop('TCLT.Choice', None)


def _topic_voice_types(child_infos: list, npc_to_vtyp: dict, offset: int) -> set:
    """Voice types of all NPCs named (via GetIsID) anywhere in a topic."""
    vtyps = set()
    for info_rec in child_infos:
        for npc_fid in read_getisid_fids(info_rec, offset=offset, positive_only=True):
            vt = npc_to_vtyp.get(npc_fid)
            if vt:
                vtyps.add(vt)
    return vtyps


def service_gate(service_kind: str) -> bytes:
    """The CTDAs gating a Barter/Training/Repair menu topic, or b''.

    Two ANDed conditions: WHO offers the service (merchant marker faction for
    barter, trainer faction for training) and whether they offer it right now.

    See: docs/commentary/tes5_import_dialogue.md#branches-views-topic-ownership
    """
    from ..record_types.actor_common import (get_merchant_faction_fid,
                                             get_trainer_faction_fid)
    if service_kind == 'repair':
        return repair_gate()
    gate_fid = (get_merchant_faction_fid() if service_kind == 'barter'
                else get_trainer_faction_fid())
    if not gate_fid:
        return b''
    return (pack_subrecord('CTDA', build_ctda(
        FUNC_GET_IN_FACTION, param1=gate_fid))
        + pack_subrecord('CTDA', build_ctda(FUNC_GET_OFFERS_SERVICES_NOW)))


def _info_gate_bytes(info_rec, owner_qfid, ctx):
    """One INFO's (quest-running, quest-level, bark-choice) gate bytes.

    Oblivion gates an INFO on its own QSTI quest and on the QUST's own CTDAs;
    Skyrim has neither gate, so both ride on the INFO.  A speak-as line drops
    the actor-only conditions, and an inherited greeting gate is skipped when
    the INFO already states its own quest timing.

    See: docs/commentary/tes5_import_dialogue.md#voice-types-conditions
    """
    quest_gate_bytes = b''
    info_qfid = (get_formid(info_rec, 'QSTI.Quest')
                 or ctx['orig_quest_fid'])
    if (info_qfid and info_qfid not in ctx['sge_quest_fids']
            and info_qfid != owner_qfid):
        quest_gate_bytes = pack_subrecord('CTDA', build_ctda(
            FUNC_GET_QUEST_RUNNING, param1=info_qfid))

    quest_cond_bytes = ctx['quest_dialog_ctdas'].get(info_qfid, b'')
    if quest_cond_bytes and _is_speak_as(info_rec):
        quest_cond_bytes = _drop_non_actor_speaker_ctdas(quest_cond_bytes)
    if quest_cond_bytes:
        ctx['stats']['quest_cond_gated'] += 1

    bc_gate = ctx.get('bark_choice_gate_bytes', b'')
    if bc_gate and has_quest_state_condition(info_rec):
        bc_gate = b''
    if bc_gate:
        ctx['stats']['bark_choice_gated'] = \
            ctx['stats'].get('bark_choice_gated', 0) + 1
    return quest_gate_bytes, quest_cond_bytes, bc_gate


def record_voice_entry(info_rec, owner_qfid, ctx) -> None:
    """Record one INFO's voice-file prefix and response transcripts.

    The prefix is built from the OWNING quest's EditorID; an NPC-specific line
    also names the voice-type folders its speakers resolve to, because
    Oblivion filed some recordings under the wrong race directory.

    See: docs/commentary/tes5_import_dialogue.md#voice-files-lip-sync-audio
    """
    info_fid = get_formid(info_rec, 'FormID')
    prefix = voice_file_prefix(
        engine_quest_edid(ctx['quest_edid_by_fid'].get(owner_qfid, '')), ctx['edid'])
    for ri in range(get_int(info_rec, 'ResponseCount')):
        rtext = get_str(info_rec, f'Response[{ri}].ResponseText')
        rnum = (get_int(info_rec, f'Response[{ri}].ResponseNumber')
                or (ri + 1))
        if rtext and not is_station_line(info_rec):
            lip_texts[(info_fid & 0xFFFFFF, rnum)] = rtext
    own_npcs = read_getisid_fids(info_rec, offset=ctx['offset'],
                                 positive_only=True)
    vt_edids = sorted({
        ctx['vtyp_edid_by_fid'].get(ctx['npc_to_vtyp'][n], '')
        for n in own_npcs if n in ctx['npc_to_vtyp']}.union(*(TEMPLATE_VOICES.get(n, ()) for n in own_npcs)) - {''})
    if vt_edids:
        prefix = prefix + '\t' + ','.join(vt_edids)
    ctx['voice_map'][info_fid & 0xFFFFFF] = note_radio_line(info_rec, prefix)


def _topic_shape(edid: str, dtype: int, dial_fid: int) -> tuple:
    """(category, subtype, snam, is_bark, is_scene) of one topic.

    A topic only speak-as sites speak is delivered by a scene, so it takes the
    Scene shape every vanilla scene topic has, and no branch.
    See: docs/commentary/tes5_import_dialogue.md#speaker-activator-construction
    """
    category, subtype, snam, is_bark = classify_topic(edid, dtype)
    if (dial_fid & 0xFFFFFF) in get_speak_as_topics():
        return (*SCENE_TOPIC, is_bark, True)
    return category, subtype, snam, is_bark, False


def _topic_owner(dial_rec, generic_quest_fid: int, is_scene: bool, child_infos=()) -> tuple:
    """(TES4 quest, owning quest) of a topic.

    A single-quest topic keeps its quest -- the one all its lines name when the
    topic lists another -- so Skyrim evaluates its INFOs only while that quest
    runs (Oblivion's QSTI gating). A shared topic, or one under a quest nothing
    can start, goes to the always-running generic quest, each INFO gated on its
    own quest. A scene topic belongs to its scenes' quest.
    See: docs/commentary/tes5_import_dialogue.md#speaker-activator-construction
    """
    orig = get_formid(dial_rec, 'Quest[0]')
    named = {get_formid(info, 'QSTI.Quest') for info in child_infos} - {0}
    if len(named) == 1 and orig not in named and get_int(dial_rec, 'QuestCount') <= 1:
        orig = next(iter(named))
    if radio_quest(get_formid(dial_rec, 'FormID')):
        return orig, radio_quest(get_formid(dial_rec, 'FormID'))
    if is_scene and scene_quest_fid():
        return orig, scene_quest_fid()
    if (orig and get_int(dial_rec, 'QuestCount') <= 1
            and (not startable_quests or orig in startable_quests)):
        return orig, orig
    return orig, generic_quest_fid


def _topic_audience(child_infos, conversation: bool, service_kind,
                    orig_quest_fid: int, offset: int, quest_npc_fids: dict,
                    npc_to_vtyp: dict, said: bool = False) -> dict:
    """The NPCs and voice types a conversation topic's generic lines reach.

    A service topic inherits neither: its lines serve every vendor or trainer,
    and the service-faction gate is its filter. A topic a script says (`said`)
    does not inherit its quest's NPCs: the script names who speaks it.
    See: docs/commentary/tes5_import_dialogue.md#a-said-topic-keeps-its-speaker
    """
    npcs = set()
    if conversation:
        npcs = read_getisid_fids_for_topic(child_infos)
        for info_rec in child_infos:
            npcs |= read_getisid_fids(info_rec, offset=offset)
        if not npcs and orig_quest_fid and not said:
            npcs = quest_npc_fids.get(orig_quest_fid, set())
    vtyps = (set() if service_kind
             else _topic_voice_types(child_infos, npc_to_vtyp, offset))
    return dict(topic_npc_fids=npcs, topic_vtyps=vtyps)


def _unlock_gate(dial_fid: int, unlock_plan: dict, unlock_globals: dict) -> bytes:
    """`GetGlobalValue(TES4Unlock_<topic>) == 1` for an AddTopic-gated topic.

    AddTopic is Oblivion's central visibility mechanic; revealer fragments set
    the global.
    """
    gname = unlock_plan['gated'].get(dial_fid & 0xFFFFFF)
    gfid = unlock_globals.get(gname) if gname else None
    if not gfid:
        return b''
    return pack_subrecord('CTDA', build_ctda(FUNC_GET_GLOBAL_VALUE, param1=gfid))


def _shared_state_gate(child_infos, offset: int) -> bytes:
    """The world-state gate every other line of a topic shares.

    A conditionless line inherits it: Oblivion scoped the loose line through
    the topic's AddTopic gate, and Skyrim has no such scoping, so the line
    would keep the topic alive forever (see shared_state_conditions).
    """
    parts = []
    for raw_hex in shared_state_conditions(child_infos):
        try:
            ctda = convert_ctda(bytes.fromhex(raw_hex), offset)
        except (ValueError, struct.error):
            continue
        if ctda is not None:
            parts.append(pack_subrecord('CTDA', ctda))
    return b''.join(parts)


def _chargen_fallback_box(writer):
    """The chargen fail-open fallback id slots, shared across the import run.

    Fixed slots in the reserved gap (base+0x60..0x7F), so adding one can never
    shift an allocated id.
    """
    if not hasattr(writer, 'chargen_fallback_box'):
        base = getattr(writer, 'chargen_fid_base', 0)
        writer.chargen_fallback_box = ([base + 0x60, base + 0x80] if base
                                       else None)
    return writer.chargen_fallback_box


def _build_one_topic(dial_rec, info_by_dial, writer, offset,
                     generic_quest_fid, tclt_targets, bark_choice_targets,
                     bark_choice_gate,
                     unlock_plan,
                     unlock_globals, npc_to_vtyp,
                     quest_npc_fids, sge_quest_fids, quest_edid_by_fid,
                     quest_priority, voice_map,
                     fid_to_edid, xref, well_known_props,
                     quest_dialog_ctdas, vtyp_edid_by_fid, stats,
                     script_vars=None, quest_fid_by_edid=None):
    """Convert one DIAL topic and its child INFOs. Returns
    (dial_group_bytes, dlbr_bytes, owner_quest_fid, dial_fid, dlbr_fid)."""
    dial_fid = get_formid(dial_rec, 'FormID')
    edid = get_str(dial_rec, 'EditorID', '')
    service_kind, service_prompt = service_menu_entry(dial_rec)
    service_gate_bytes = b''
    if service_kind:
        service_gate_bytes = service_gate(service_kind)
        if not service_gate_bytes:
            return b'', b'', 0, 0, 0
        dial_rec['FULL'] = service_prompt

    child_infos = sorted(
        info_by_dial.get(dial_fid, []),
        key=lambda r: -quest_priority.get(get_formid(r, 'QSTI.Quest'), 0))
    category, subtype, snam, is_bark, is_scene = _topic_shape(
        edid, get_int(dial_rec, 'DATA.Type'), dial_fid)
    orig_quest_fid, owner_qfid = _topic_owner(dial_rec, generic_quest_fid, is_scene, child_infos)

    dlbr_fid, dlbr_bytes = 0, b''
    if not is_bark and not is_scene and child_infos:
        dlbr_fid, dlbr_bytes = _topic_branch(
            dial_rec, writer, owner_qfid, tclt_targets, bark_choice_targets,
            unlock_plan, stats)

    conversation = not is_bark and not service_kind
    info_ctx = dict(
        chargen_fallback_fids=_chargen_fallback_box(writer),
        is_bark=is_bark, npc_to_vtyp=npc_to_vtyp,
        topic_gate_bytes=service_gate_bytes + no_rumors_gate(dial_rec),
        unlock_gate_bytes=_unlock_gate(dial_fid, unlock_plan, unlock_globals),
        shared_state_bytes=(_shared_state_gate(child_infos, offset)
                            if conversation and not radio_quest(dial_fid) else b''),
        bark_choice_gate_bytes=bark_choice_gate_bytes(
            bark_choice_gate.get(dial_fid, [])),
        service_kind=service_kind,
        orig_quest_fid=orig_quest_fid, sge_quest_fids=sge_quest_fids,
        offset=offset, unlock_plan=unlock_plan,
        unlock_globals=unlock_globals, fid_to_edid=fid_to_edid,
        well_known_props=well_known_props, xref=xref, voice_map=voice_map,
        quest_edid_by_fid=quest_edid_by_fid, edid=edid,
        quest_fid_by_edid=quest_fid_by_edid,
        quest_dialog_ctdas=quest_dialog_ctdas, vtyp_edid_by_fid=vtyp_edid_by_fid,
        stats=stats, script_vars=script_vars,
        **_topic_audience(child_infos, conversation, service_kind,
                          orig_quest_fid, offset, quest_npc_fids,
                          npc_to_vtyp, _said_off_menu(dial_rec, dial_fid, unlock_plan)))

    # Bark topics are handled by the global bark pass (grouped by quest+subtype
    # across ALL bark DIALs), never here — see _build_bark_pass.
    assert not is_bark, "bark topics must go through _build_bark_pass"

    # --- Conversation topic: single topic under its owning quest ---
    topic_children, child_count = _convert_topic_infos(
        child_infos, owner_qfid, info_ctx)

    # Guaranteed catch-all so every vendor/trainer offers the topic even when
    # no original line's conditions pass (most barter lines are GetIsID-gated
    # to specific merchants). Text-only, placed last so real lines win.
    if service_kind and service_gate_bytes:
        topic_children += _build_service_fallback_info(
            writer, service_kind, service_gate_bytes)
        child_count += 1
        stats['infos'] += 1

    content = conversation_held(writer, dial_rec, (dial_fid, edid), owner_qfid, (category, subtype, snam),
                                dlbr_fid, child_infos, topic_children)
    if content is None:
        content = convert_DIAL(
            dial_rec, info_count=child_count, dlbr_fid=dlbr_fid,
            quest_fid=owner_qfid, category=category, subtype=subtype, snam=snam)
        if topic_children:
            content += pack_group(7, struct.pack('<I', dial_fid), topic_children)
    return content, dlbr_bytes, owner_qfid, dial_fid, dlbr_fid


def _reveal_props(info_rec, ctx):
    """{property name: GLOB or Goodbye DIAL FormID} of the INFO's fragment (VMAD properties), or None."""
    reveal_names = ctx['unlock_plan']['info_reveals'].get(
        get_formid(info_rec, 'FormID') & 0xFFFFFF)
    if not reveal_names:
        return None
    known = {**ctx['unlock_globals'], **ctx.get('goodbye_topics', {})}
    reveal_props = {n: known[n] for n in reveal_names if n in known}
    if reveal_props:
        ctx['stats']['revealers'] += 1
    return reveal_props or None


def _convert_info(info_rec, owner_qfid, ctx) -> bytes:
    """One child INFO converted with its injected gates; kept for the follow-ups and scenes that copy it."""
    quest_gate_bytes, quest_cond_bytes, bc_gate = _info_gate_bytes(info_rec, owner_qfid, ctx)
    injected = _build_injected_ctdas(
        info_rec, ctx['is_bark'], ctx['npc_to_vtyp'], ctx['topic_vtyps'], ctx['topic_npc_fids'],
        ctx['topic_gate_bytes'] + quest_gate_bytes + quest_cond_bytes + bc_gate,
        ctx['unlock_gate_bytes'], ctx['offset'], ctx['stats'],
        sibling_factions=ctx.get('sibling_factions'), sibling_npcs=ctx.get('sibling_npcs'),
        shared_state_bytes=ctx.get('shared_state_bytes', b''))
    talked = ctx.get('greeting_infos', {}).get(get_formid(info_rec, 'FormID'))
    if talked is not None:
        injected += greeting_gate(info_rec, ctx, talked)
    info_bytes = convert_INFO(
        info_rec, injected_ctdas=injected, fid_to_edid=ctx['fid_to_edid'],
        well_known_props=ctx['well_known_props'], xref=ctx['xref'],
        reveal_props=_reveal_props(info_rec, ctx), service_menu=ctx['service_kind'],
        bark_dial_fids=ctx.get('bark_dial_fids') if ctx['is_bark'] else None,
        menu_topic_fids=ctx.get('menu_topic_fids', ()), script_vars=ctx.get('script_vars'),
        speaker=speaker_subrecords(info_rec, ctx['offset']),
        follow_up=FOLLOW_UP_TOPICS.get(get_formid(info_rec, 'FormID'), 0))
    capture_follow_up(get_formid(info_rec, 'FormID'), owner_qfid, info_bytes)
    capture_line(get_formid(info_rec, 'FormID'), info_bytes)
    return info_bytes


def _convert_topic_infos(child_infos, owner_qfid, ctx):
    """Convert a list of child INFOs for a topic owned by owner_qfid.

    Returns (topic_children_bytes, child_count). owner_qfid is the REMAPPED
    owning quest of the topic these INFOs belong to; a per-INFO GetQuestRunning
    gate is injected only when an INFO's own quest differs from the owner (this
    never happens for the per-quest bark split, which passes matching owners)."""
    topic_children = b''
    child_count = 0
    # Chargen-choice fail-open bookkeeping — see _strip_chargen_choice_gate.
    chargen_gated = 0
    first_gated_bytes = None
    for info_rec in child_infos:
        try:
            info_bytes = _convert_info(info_rec, owner_qfid, ctx)
            topic_children += info_bytes
            child_count += 1
            ctx['stats']['infos'] += 1
            if _has_chargen_choice_cond(info_rec):
                chargen_gated += 1
                if first_gated_bytes is None:
                    first_gated_bytes = info_bytes
            if ctx['voice_map'] is not None:
                record_voice_entry(info_rec, owner_qfid, ctx)
        except Exception as e:
            print(f"  ERROR info under {ctx['edid'] or '?'}: {e}")

    # An ALL-gated chargen-choice topic gets an ungated fail-open fallback
    # appended LAST (engine walks INFOs in order, so the fallback only
    # speaks when no gated line passes) — see _strip_chargen_choice_gate.
    fid_box = ctx.get('chargen_fallback_fids')
    if (fid_box and first_gated_bytes is not None
            and chargen_gated == child_count and child_count > 0
            and fid_box[0] < fid_box[1]):
        from ..base.conditions import CHARGEN_CHOICE
        glob_fids = {g for g, _m in CHARGEN_CHOICE.values()}
        fallback = _strip_chargen_choice_gate(
            first_gated_bytes, fid_box[0], glob_fids)
        if fallback:
            fid_box[0] += 1
            topic_children += fallback
            child_count += 1
            ctx['stats']['infos'] += 1
            ctx['stats']['chargen_fallbacks'] = \
                ctx['stats'].get('chargen_fallbacks', 0) + 1
    return topic_children, child_count


def _ctdas_scope_audience(ctda_bytes: bytes) -> bool:
    """True if these packed CTDAs already restrict WHO a line reaches.

    A quest whose own conditions name a faction or an actor (GetInFaction /
    GetIsID) has already scoped its dialogue's audience, so its conditionless
    lines must not be further narrowed by a sibling's conditions.
    """
    if not ctda_bytes:
        return False
    pos = 0
    while pos + 6 <= len(ctda_bytes):
        size = struct.unpack_from('<H', ctda_bytes, pos + 4)[0]
        body = ctda_bytes[pos + 6:pos + 6 + size]
        if len(body) >= 10:
            func = struct.unpack_from('<H', body, 8)[0]
            if func in (FUNC_GET_IN_FACTION, FUNC_GET_IS_ID):
                return True
        pos += 6 + size
    return False


def _bark_owner_quest(info_rec, snam, writer, bark_generic_quests, ctx,
                      sge_extra):
    """The quest a bark INFO belongs to, making the synthetic one on demand.

    🛑 The synthetic quest's EditorID is registered in `quest_edid_by_fid`:
    the voice-file prefix is built from it, and without the entry every
    Morrowind bark filed as `_hello_<fid>` instead of `tes4generichelo_...`,
    naming a path the engine never asks for. Oblivion never hit this because
    its barks carry a real QSTI.
    See: docs/commentary/tes5_import_dialogue.md#voice-files-lip-sync-audio
    """
    raw_q = get_formid(info_rec, 'QSTI.Quest')
    if raw_q:
        return raw_q
    qkey = f'TES4Generic{snam.decode("latin1")}'
    if qkey not in bark_generic_quests:
        qfid = make_generic_quest(writer, qkey,
                                  f'TES4 Generic {snam.decode("latin1")}')
        bark_generic_quests[qkey] = qfid
        ctx['quest_edid_by_fid'][qfid] = qkey
        sge_extra.add(qfid)
    return bark_generic_quests[qkey]


def _group_bark_infos(bark_dials, info_by_dial, writer, bark_generic_quests,
                      ctx):
    """`(groups, order, sge_extra)` keyed by (owning quest, subtype).

    GREETING and HELLO are both HELO, so INFOs of either owned by one quest
    share a single topic -- which is why the regroup is global rather than
    per-DIAL. INFOs sort by quest priority, highest first, matching the
    conversation-topic sort so Skyrim's physical order is Oblivion's, and the
    first source DIAL seen for a key donates its record and, if free, its id.
    """
    groups, order, sge_extra = {}, [], set()
    for dial_rec in bark_dials:
        dial_fid = get_formid(dial_rec, 'FormID')
        edid = get_str(dial_rec, 'EditorID', '')
        category, subtype, snam, _is_bark = classify_topic(
            edid, get_int(dial_rec, 'DATA.Type'))
        child_infos = sorted(
            info_by_dial.get(dial_fid, []),
            key=lambda r: -ctx['quest_priority'].get(
                get_formid(r, 'QSTI.Quest'), 0))
        for info_rec in child_infos:
            owner_qfid = _bark_owner_quest(info_rec, snam, writer,
                                           bark_generic_quests, ctx, sge_extra)
            key = (owner_qfid, subtype)
            if key not in groups:
                groups[key] = {'infos': [], 'src': dial_rec, 'cat': category,
                               'snam': snam, 'edid': edid, 'src_fid': dial_fid}
                order.append(key)
            groups[key]['infos'].append(info_rec)
            if edid.upper() in IN_DIALOGUE:
                ctx.setdefault('greeting_infos', {})[get_formid(info_rec, 'FormID')] = IN_DIALOGUE[edid.upper()]
    return groups, order, sge_extra


def _build_bark_pass(bark_dials, info_by_dial, writer,
                     bark_generic_quests, ctx):
    """Emit bark topics grouped by (owning quest, subtype) across ALL bark DIALs.

    Skyrim honors only ONE topic per bark subtype per owning quest (verified:
    every vanilla HELO topic has a distinct owner; no quest owns two). GREETING
    and HELLO are BOTH the HELO subtype, so an INFO from either that is owned by
    the same quest Q must share a single HELO topic under Q — not two. This pass
    regroups every bark INFO by (remapped quest, subtype code) globally and emits
    exactly one topic per group, mirroring vanilla's one-bark-per-quest layout.

    Quest-less INFOs of a given subtype go to a synthetic per-subtype
    always-running generic quest (one HELO generic quest, one IDLE generic
    quest, ...), so those don't collide either. Quest ownership provides the
    "only while my quest runs" gate natively, so no GetQuestRunning is injected.

    Returns (dial_group_bytes, sge_quest_fids) — the synthetic generic quests
    are StartGameEnabled and must be added to the .seq file to run from a new
    game."""
    groups, order, sge_extra = _group_bark_infos(
        bark_dials, info_by_dial, writer, bark_generic_quests, ctx)
    claimed = set()
    ids = {key: _bark_topic_ids(writer, key, groups[key], claimed, ctx) for key in order}
    said = {key: (held_live_topic(writer, key) if copied_by_scene(groups[key]['infos']) else ids[key][0])
            for key in order}
    ctx['goodbye_topics'] = goodbye_topics(groups, said)
    content = b''.join(_emit_bark_group(writer, key, groups[key], ids[key], ctx) for key in order)
    return content, sge_extra


def _bark_topic_ids(writer, key, g, claimed: set, ctx) -> tuple:
    """(DIAL FormID, EditorID) for one bark group; registers it for its readers.

    See: docs/commentary/tes5_import_dialogue.md#bark-topic-ids
    """
    owner_qfid, subtype = key
    src_fid = g['src_fid']
    if src_fid not in claimed and (src_fid >> 24) == writer.own_index:
        dial_fid = src_fid
        claimed.add(src_fid)
    else:
        dial_fid = writer.derive_formid('BARK_DIAL', key)
    edid = (f"{g['edid']}_{owner_qfid:08X}" if g['edid']
            else f"TES4Bark_{subtype}_{owner_qfid:08X}")
    if (g['edid'] or '').upper() == 'GREETING':
        GREET_TOPIC_BY_QUEST.setdefault(owner_qfid, dial_fid)
    ctx.setdefault('bark_topic_fids', {})[key] = dial_fid
    return dial_fid, edid


def _bark_group_ctx(ctx, g, edid: str) -> dict:
    """The INFO context one bark group converts under.

    See: docs/commentary/tes5_import_dialogue.md#bark-group-context
    """
    group_ctx = dict(ctx, is_bark=True, topic_npc_fids=set(),
                     topic_gate_bytes=b'', unlock_gate_bytes=b'',
                     bark_choice_gate_bytes=b'', service_kind='', edid=edid,
                     orig_quest_fid=None, sibling_factions=set(),
                     sibling_npcs=set())
    group_ctx['topic_vtyps'] = _topic_voice_types(
        g['infos'], ctx['npc_to_vtyp'], ctx['offset'])
    raw_q = get_formid(g['infos'][0], 'QSTI.Quest')
    if not _ctdas_scope_audience(ctx['quest_dialog_ctdas'].get(raw_q, b'')):
        for ir in g['infos']:
            group_ctx['sibling_factions'] |= read_func_param_fids(
                ir, FUNC_GET_IN_FACTION, ctx['offset'])
            group_ctx['sibling_npcs'] |= read_getisid_fids(
                ir, offset=ctx['offset'], positive_only=True)
    return group_ctx


def _emit_bark_group(writer, key, g, ids: tuple, ctx) -> bytes:
    """One bark group's DIAL and INFOs (`ids` = its DIAL FormID and EditorID), plus a GREETING's arrest force-greet.

    PNAM stays at the vanilla 50.0. A group a conversation scene copies from
    keeps its originals in a Shared Info topic and is said from copies.
    See: docs/commentary/tes5_import_dialogue.md#fallout-conversation-scenes
    See: docs/commentary/tes5_import_dialogue.md#bark-pnam-stays-default
    See: docs/commentary/tes5_import_dialogue.md#arrest-force-greet
    """
    owner_qfid, subtype = key
    dial_fid, edid = ids
    children, count = _convert_topic_infos(
        g['infos'], owner_qfid, _bark_group_ctx(ctx, g, edid))
    if not count:
        return b''
    held = None if (g['edid'] or '').upper() == 'GREETING' else scene_held(writer, key, g, (dial_fid, edid), children)
    if held:
        content, ctx['bark_topic_fids'][key] = held
    else:
        content = convert_DIAL(
            g['src'], info_count=count, dlbr_fid=0, quest_fid=owner_qfid,
            category=g['cat'], subtype=subtype, snam=g['snam'],
            edid_override=edid, formid_override=dial_fid)
        content += pack_group(7, struct.pack('<I', dial_fid), children)
    ctx['stats']['bark_topics'] = ctx['stats'].get('bark_topics', 0) + 1
    if (g['edid'] or '').upper() == 'GREETING':
        content += force_greet_topic(
            writer, g['src'], owner_qfid,
            [(get_formid(r, 'FormID'), r) for r in g['infos']], children)
        lead, lead_branch = lead_topic(writer, owner_qfid, edid, g['infos'], children, ctx['offset'])
        content += lead
        ctx.setdefault('blocking_branches', []).append(lead_branch)
    return content


# Response text for the synthetic catch-all service INFOs (silent subtitle —
# no Oblivion audio exists for them, like the fallback greetings).
SERVICE_FALLBACK_TEXT = {
    'barter': 'Take a look.',
    'training': "Let's begin.",
    'repair': 'Let me see it.',
}


def _has_chargen_choice_cond(info_rec: dict) -> bool:
    """True when this INFO carries a raw TES4 chargen-identity condition
    (GetIsPlayerBirthsign 224 / GetPCIsClass 129) that convert_ctda rewrites
    to a GetGlobalValue read of the menu-choice global."""
    from ..base.conditions import CHARGEN_CHOICE
    if not CHARGEN_CHOICE:
        return False
    i = 0
    while True:
        raw = info_rec.get(f'Condition[{i}].Raw')
        if raw is None:
            return False
        i += 1
        try:
            b = bytes.fromhex(raw)
        except ValueError:
            continue
        if len(b) >= 12 and \
                struct.unpack_from('<H', b, 8)[0] in CHARGEN_CHOICE:
            return True


def _strip_chargen_choice_gate(record_bytes: bytes, new_fid: int,
                               glob_fids: set) -> bytes:
    """A copy of a converted INFO with its choice-global CTDA removed and a
    new FormID — the fail-open FALLBACK for an all-gated chargen topic.

    The Emperor's post-birthsign topic is 13 INFOs, EVERY one gated
    GetGlobalValue(<choice>) == index+1.  Skyrim HIDES a topic whose INFOs
    all fail, so any miss in the choice chain (the menu never shown, a
    Show() display failure, an old save) left the player with no way to
    continue the conversation — the stage-45 handoff lives in these INFOs'
    fragments, and the quest soft-locked.  TES4 could not fail this way: its
    engine resolved GetIsPlayerBirthsign natively and the player always has
    a birthsign.  Appending an ungated copy of the FIRST line restores that
    always-continues contract: the engine walks INFOs in order, so a valid
    choice still selects its matching gated line, and the fallback only
    speaks when nothing else can.  It keeps the source INFO's VMAD, so the
    original's End fragment (SetStage etc.) runs identically.
    """
    sig, data_size, flags, _fid, vcs, ver, unk = struct.unpack_from(
        '<4sIIIIHH', record_bytes, 0)
    if sig != b'INFO' or flags & 0x40000:        # never compressed here
        return b''
    payload = record_bytes[24:24 + data_size]
    out = bytearray()
    off = 0
    while off + 6 <= len(payload):
        ssig = payload[off:off + 4]
        (ssize,) = struct.unpack_from('<H', payload, off + 4)
        chunk = payload[off:off + 6 + ssize]
        off += 6 + ssize
        if ssig == b'CTDA' and ssize == 32:
            func = struct.unpack_from('<H', chunk, 6 + 8)[0]
            p1 = struct.unpack_from('<I', chunk, 6 + 12)[0]
            if func == 74 and p1 in glob_fids:
                continue
        out += chunk
    return struct.pack('<4sIIIIHH', b'INFO', len(out), flags, new_fid,
                       vcs, ver, unk) + bytes(out)


def _build_service_fallback_info(writer, service_kind: str,
                                 service_gate_bytes: bytes) -> bytes:
    """A minimal always-passing (for service NPCs) INFO that opens the menu."""
    from script_convert.pipeline import build_vmad_info_fragment
    info_fid = writer.derive_formid('SERVICE_INFO', service_kind)
    s = pack_subrecord('VMAD', build_vmad_info_fragment(
        '', script_name=SERVICE_MENU_SCRIPTS[service_kind]))
    s += pack_subrecord('ENAM', struct.pack('<HH', 0, 0))
    s += pack_subrecord('CNAM', struct.pack('<B', 0))
    s += pack_subrecord('TRDT', struct.pack('<IiI B3x I B3x', 0, 50, 0, 1, 0, 1))
    s += pack_string_subrecord('NAM1', SERVICE_FALLBACK_TEXT[service_kind])
    s += pack_string_subrecord('NAM2', '')
    s += pack_string_subrecord('NAM3', '')
    s += service_gate_bytes
    return pack_record('INFO', info_fid, 0, s)


def _is_speak_as(info_rec: dict) -> bool:
    """True when this INFO belongs to a speak-as topic."""
    from ..base.conditions import is_speak_as_record
    return is_speak_as_record(info_rec)


def _drop_non_actor_speaker_ctdas(cond_bytes: bytes) -> bytes:
    """Remove subject-run actor-identity CTDAs from a packed condition block.

    Used only on QUST-level conditions inherited by a speak-as INFO, whose
    speaker is a non-actor reference (see _NON_ACTOR_SPEAKER_DROP).  Walks the
    packed CTDA/CIS2 subrecords, drops the offending conditions with any CIS2
    that trails them, and clears a dangling OR flag on whatever ends up last --
    the same OR repair convert_ctda_list does.
    """
    from ..base.conditions import NON_ACTOR_SPEAKER_DROP, CTDA_OR, CTDA_RUN_ON_TARGET
    from ..record_types.common import pack_subrecord
    kept, pos = [], 0
    while pos + 6 <= len(cond_bytes):
        sig = cond_bytes[pos:pos + 4]
        size = struct.unpack_from('<H', cond_bytes, pos + 4)[0]
        data = cond_bytes[pos + 6:pos + 6 + size]
        pos += 6 + size
        if sig == b'CTDA' and len(data) >= 32:
            type_byte = data[0]
            func = struct.unpack_from('<H', data, 8)[0]
            run_on = struct.unpack_from('<I', data, 20)[0]
            if (func in NON_ACTOR_SPEAKER_DROP and run_on == 0
                    and not (type_byte & CTDA_RUN_ON_TARGET)):
                # Skip a CIS2/CIS1 that belongs to this condition.
                if (pos + 6 <= len(cond_bytes)
                        and cond_bytes[pos:pos + 4] in (b'CIS1', b'CIS2')):
                    nsz = struct.unpack_from('<H', cond_bytes, pos + 4)[0]
                    pos += 6 + nsz
                continue
        kept.append((sig, data))
    if not kept:
        return b''
    # Repair: a trailing OR flag with nothing after it is invalid.
    for idx in range(len(kept) - 1, -1, -1):
        if kept[idx][0] == b'CTDA':
            sig, data = kept[idx]
            if data[0] & CTDA_OR:
                kept[idx] = (sig, bytes([data[0] & ~CTDA_OR]) + data[1:])
            break
    # `sig` is a 4-byte slice off the packed buffer; pack_subrecord takes str.
    return b''.join(pack_subrecord(sig.decode('ascii'), data)
                    for sig, data in kept)


def _build_injected_ctdas(info_rec, is_bark, npc_to_vtyp, topic_vtyps,
                          topic_npc_fids, quest_gate_bytes, unlock_gate_bytes,
                          offset, stats, sibling_factions=None,
                          sibling_npcs=None, shared_state_bytes=b''):
    """Build the Skyrim-required gates for one INFO, ordered for OR-chain safety.

    Order (outermost AND first): [quest-running gate] [AddTopic unlock gate]
    [voice-type OR-chain] [identity OR-chain]. Each OR-chain is internally
    isolated. Single-quest topics get no quest gate — quest ownership
    provides it natively. A speak-as line, whose speaker is no actor, gets none
    of the gates on who speaks.
    See: docs/commentary/tes5_import_dialogue.md#speak-as-lines-get-no-speaker-gate
    """
    speak_as = _is_speak_as(info_rec)
    vtyps = (set() if authors_voice_type(info_rec)
             else info_voice_types(info_rec, npc_to_vtyp, topic_vtyps, offset))
    voice_bytes = b''
    if vtyps:
        voice_bytes = build_or_chain(FUNC_GET_IS_VOICE_TYPE, sorted(vtyps))
        stats['voice_gated'] += 1

    # Identity gate: a conversation INFO that never says WHO it is for would
    # otherwise show on every NPC (Oblivion relied on AddTopic for that). Only
    # inject when the INFO states no audience of its own — a line already gated
    # on a cell/faction/class/race HAS an audience, and bolting a sibling-derived
    # GetIsID OR-chain onto it narrows it to a handful of NPCs (AnvilTopic is
    # GetInCell(Anvil)-gated; injecting GetIsID stripped it from most of Anvil).
    id_bytes = b''
    if (not is_bark and topic_npc_fids and not speak_as
            and not has_audience_condition(info_rec)):
        id_bytes = build_or_chain(FUNC_GET_IS_ID, sorted(topic_npc_fids))
        stats['id_gated'] += 1

    # Sibling gate for a CONDITIONLESS bark line. Oblivion leaves some bark
    # INFOs with no conditions at all, relying on the quest's own CTDAs to scope
    # them (NQDBeggars = GetInFaction(Beggars)). Where the quest supplies no such
    # scope, an unconditional line would greet EVERY NPC (MS45's "I think we
    # should get out of here, quick!"). Its siblings under the same quest+topic
    # DO carry the intended audience (GetInFaction(HackdirtBrethren) /
    # GetIsID), so a conditionless line inherits their OR-chain rather than
    # going universal. Only fires when the INFO has zero conditions of its own.
    sib_bytes = b''
    if is_bark and not speak_as and not has_any_conditions(info_rec):
        if sibling_factions:
            sib_bytes = build_or_chain(FUNC_GET_IN_FACTION,
                                       sorted(sibling_factions))
            stats['sibling_gated'] += 1
        elif sibling_npcs:
            sib_bytes = build_or_chain(FUNC_GET_IS_ID, sorted(sibling_npcs))
            stats['sibling_gated'] += 1

    # Inherited topic state gate for a CONDITIONLESS conversation line (see
    # shared_state_conditions). Only when the line states nothing of its own —
    # a line with conditions already knows when it applies.
    state_bytes = b''
    if (not is_bark and shared_state_bytes
            and not has_any_conditions(info_rec)):
        state_bytes = shared_state_bytes
        stats['shared_state_gated'] = stats.get('shared_state_gated', 0) + 1

    if unlock_gate_bytes:
        stats['unlock_gated'] += 1
    if quest_gate_bytes:
        stats['quest_gated'] += 1

    from ..record_types.actor_common import origin_gate
    origin_bytes = b'' if speak_as else origin_gate(info_rec)
    if origin_bytes:
        stats['origin_gated'] = stats.get('origin_gated', 0) + 1

    return (origin_bytes + quest_gate_bytes + unlock_gate_bytes + state_bytes
            + voice_bytes + id_bytes + sib_bytes)
