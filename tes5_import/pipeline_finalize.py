"""Phase 5 and the run's output: dialogue groups, side files, the write.

Split out of `import_main` (see pipeline.py).  Terminal by construction --
it reads the `ImportState` the earlier phases filled and produces nothing
they consume.

`_write_lava_mesh` runs BEFORE `writer.write()` so `--import-only` alone
still yields a working result.

See: docs/reference/tes5_import_architecture.md#4-invariants
"""

"""
TES5 Import Orchestrator — Reads TES4 exports and writes TES5 ESM/ESP files.

Handles:
- Reading per-type export files from a directory
- Converting each record using tes5_import converters
- Building proper group hierarchies (CELL/WRLD/DIAL)
- FormID remapping (load order adjustment)
- Writing the final binary file

Usage:
    python -m tes5_import export/Oblivion.esm -o output/Oblivion.esm

Navmesh gathering, scheduling and caching live in `navmesh/pool.py`, which the
cache tag hashes directly -- so any edit there republishes the shared navmesh
cache.  See `tools/navmesh/navmesh_cache_hook.py --check`.
"""

import os
import struct
import sys
import time
import zlib
from pathlib import Path

from .base.tes5_reader import subrecords, zstr
from .base.object_scripts import write_udf_host_quests
from .base.writer import RECORD_HEADER_SIZE
from .overrides.manifest import write_manifest
from output_layout import LIPTEXT_SUFFIX, RADIOSONGS_SUFFIX, VOICECOPIES_SUFFIX, VOICEMAP_SUFFIX, plugin_ledger_file
from .overrides.nested import (build_nested_overrides)
from .dialogue.ambient import build_ambient_conversations, snapshot, write_voice_copies
from .dialogue.arrest import morrowind_arrest_topic
from .dialogue.persuasion_topic import persuasion_topic
from .dialogue.groups import build_dialog_groups, record_voice_entry, register_unemitted_topics, run_vtyp_edids
from .dialogue.converter import GREET_TOPIC_BY_QUEST, collect_tclt_target_fids
from .dialogue.radio_lines_falloutnv import RADIO_SONGS
from .dialogue.scripted_greetings import patch_scripted_greetings
from .dialogue.voice_gate import load_recordings
from .packages.held_list import write_held_list
from .packages.keep_current import add_keep_copies
from .packages.rest_travel import add_rest_travel
from .actors.creature_body_parts import (build_creature_body_parts, creature_body_part_sources,
                                         patch_creature_bptd)
from .record_types.bodypart_falloutnv import write_body_part_aliases
from .record_types.crime import border_realm_faction
from .record_types.terminal_falloutnv import build_terminals
from .record_types.world_falloutnv import is_fallout_source
from .runtime_sidecars import sweep_stale_sidecars
from .base.owned_records import (
    WELL_KNOWN_PROPERTIES,
)
from .base.text_reader import (
    get_formid,
    get_formid_index_offset,
    get_str,
    group_records_by_type,
    set_formid_index_offset,
)

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))




def _line_reveals(st):
    """A function giving the unlock globals an exported line's fragment moves, {name: FormID} or None."""
    def reveals(rec: dict):
        """Those of `rec`."""
        names = st.unlock_plan['info_reveals'].get(get_formid(rec, 'FormID') & 0xFFFFFF, ())
        return {name: st.unlock_globals[name] for name in names if name in st.unlock_globals} or None

    return reveals


def _build_dialogue(st, voice_map: dict) -> set:
    """Phase 5: emit the DIAL/INFO hierarchy.  Returns its SGE quest fids.

    A master's dialogue is overridden, never re-derived; a plugin's own topics run the real pipeline.
    `build_dialog_groups` silently no-ops on an empty list, so the signatures it reads beyond DIAL/INFO
    come from the full record set, as do the choices of a Fallout plugin's lines in its masters' topics.

    See: docs/commentary/tes5_import_pipeline.md#phase-5-dialogue-overrides
    See: docs/commentary/tes5_import_dialogue.md#fallout-top-level-topics
    """
    unemitted = register_unemitted_topics(st.by_type, st.ctx.master_index if st.ctx else None)
    print(f"  Topics never emitted, dropped as choices: {unemitted}")
    if not st.ctx:
        return build_dialog_groups(
            st.by_type, st.writer, st.npc_to_vtyp, fid_to_edid=st.fid_to_edid,
            xref=st.xref, well_known_props=WELL_KNOWN_PROPERTIES,
            voice_map=voice_map, unlock_plan=st.unlock_plan,
            unlock_globals=st.unlock_globals, script_vars=st._script_vars,
            plugin_stem=_plugin_stem(st))

    st.ctx.bind_replies(st.xref, WELL_KNOWN_PROPERTIES, _line_reveals(st) if is_fallout_source() else None)
    unattached_dial = build_nested_overrides(st.by_type, ('DIAL', 'INFO'),
                                             st.ctx, st.writer, 'DIAL/INFO')
    if not unattached_dial:
        return set()

    own = group_records_by_type([rec for _sig, rec in unattached_dial])
    own.fallout = st.by_type.fallout
    for sig in ('QUST', 'SCPT', 'ACHR', 'ACRE', 'REFR',
                'NPC_', 'CREA', 'RACE', 'FACT'):
        if not own.get(sig):
            own[sig] = st.by_type.get(sig, [])
    print(f"  Building this plugin's OWN dialogue "
          f"({len(own.get('DIAL', []))} DIAL, "
          f"{len(own.get('INFO', []))} INFO)")
    return build_dialog_groups(
        own, st.writer, st.npc_to_vtyp, fid_to_edid=st.fid_to_edid,
        xref=st.xref, well_known_props=WELL_KNOWN_PROPERTIES,
        voice_map=voice_map, unlock_plan=st.unlock_plan,
        unlock_globals=st.unlock_globals, script_vars=st._script_vars,
        master_index=st.ctx.master_index, quest_dialog_ctdas=st.ctx.gates.after,
        choice_targets=collect_tclt_target_fids(st.by_type) if is_fallout_source() else None)


def _build_all_dialogue(st, voice_map: dict):
    """Phase 5: every topic of the plugin; returns the ambient snapshot, None for a Fallout plugin or one with masters.

    The ambient graph is read before the topic pass changes the INFOs.
    See: docs/commentary/tes5_import_ambient_conversations.md#known-limits
    """
    ambient = None if st.ctx or is_fallout_source() else snapshot(st.by_type, st._script_vars, _plugin_stem(st))
    master_index = st.ctx.master_index if st.ctx else None
    st.sge_quest_fids |= (_build_dialogue(st, voice_map)
                          | morrowind_arrest_topic(st.by_type, st.writer, master_index)
                          | persuasion_topic(st.writer, master_index))
    return ambient


def _build_ambient(st, ambient, voice_map: dict) -> None:
    """Phase 5c: the ambient conversations and the list of voice copies the sound stage makes.

    Runs after every other FormID is derived, so its many new ids can only ever move each other.
    See: docs/commentary/tes5_import_ambient_conversations.md#records
    """
    quests, copies = (build_ambient_conversations(ambient, st.by_type, st.writer, st.npc_to_vtyp, voice_map,
                                                  _plugin_stem(st)) if ambient else (set(), {}))
    st.sge_quest_fids |= quests
    write_voice_copies(_ledger_path(st.output_path, VOICECOPIES_SUFFIX), copies)


def _plugin_stem(st) -> str:
    """The output plugin's name without its extension."""
    return os.path.splitext(os.path.basename(st.output_path))[0]


def _record_reply_voices(st, voice_map: dict) -> None:
    """The voice names and transcripts of the plugin's replies in its masters' topics, named by those topics.

    See: docs/commentary/tes5_import_override.md#new-records-in-master-groups
    """
    def tags(formid: int) -> dict:
        """A master record's subrecords by tag."""
        return dict(subrecords(st.ctx.master_index.record(formid)[RECORD_HEADER_SIZE:]))

    shared = {'npc_to_vtyp': st.npc_to_vtyp, 'vtyp_edid_by_fid': run_vtyp_edids(), 'voice_map': voice_map,
              'offset': get_formid_index_offset()}
    for reply, topic in st.ctx.replies:
        dial = tags(topic)
        quest = int.from_bytes(dial[b'QNAM'], 'little')
        record_voice_entry(reply, quest, {**shared, 'edid': zstr(dial[b'EDID']),
                                          'quest_edid_by_fid': {quest: zstr(tags(quest)[b'EDID'])}})


def _patch_sounds(st, export_dir: str = '') -> None:
    """Point every sound slot at an SNDR, not the TES4 SOUN id Phase 1 wrote.

    See: docs/commentary/tes5_import_pipeline.md#sound-slot-patching
    """
    from .record_types.creature import patch_actor_sounds
    n_snd = patch_actor_sounds(st.writer)
    if n_snd:
        print(f"  Actor sound entries bound/flattened: {n_snd} actors")
    _own_souns = {get_formid(r, 'FormID') & 0x00FFFFFF
                  for r in st.by_type.get('SOUN', [])}
    master_index = getattr(st.ctx, 'master_index', None) if st.ctx else None

    from .record_types.items import patch_sound_descriptor_slots
    from .record_types.sound import master_sound_descriptor
    bound = []
    for _sig, _label in (('ACTI', 'activators'), ('CONT', 'containers'),
                         ('DOOR', 'doors'), ('LIGH', 'lights')):
        _n = patch_sound_descriptor_slots(
            st.writer, _sig, _own_souns,
            lambda soun: master_sound_descriptor(master_index, soun))
        if _n:
            bound.append(f"{_n} {_label}")
    if bound:
        print(f"  Sound descriptors bound: {', '.join(bound)}")
    from .record_types.weather import patch_weather_sounds
    n_wsnd = patch_weather_sounds(st.writer, _own_souns)
    if n_wsnd:
        print(f"  Weather sound descriptors bound: {n_wsnd} weathers")
    _stage_sound_table(st, export_dir)


def _stage_sound_table(st, export_dir: str) -> None:
    """Stage the runtime's sound table, for a TES3 source only.

    Here rather than in the sidecar pass: the SNDR ids only exist once Phase 3
    has run, and this is where every other sound slot is bound.

    Measured on TR_Mainland: of the 99 sound ids its scripts name, 2 are its
    own and 97 belong to masters, so a table of only this plugin's SOUNs is
    empty of what the scripts actually ask for.
    See: docs/commentary/tes5_import_sound.md#the-runtime-sound-table
    """
    from .dialogue.morrowind_sidecar import stage_sound_table
    from .record_types.sound import get_sndr_for_soun
    plugin = os.path.basename(st.output_path)
    own = {(rec.get('EditorID') or '').strip():
           get_sndr_for_soun(get_formid(rec, 'FormID'))
           for rec in st.by_type.get('SOUN', [])}
    named = stage_sound_table(export_dir, st.output_path, plugin, own)
    if named:
        print(f"  Runtime sound table: {named} sound(s)")


def _patch_late_bindings(st, export_dir: str) -> None:
    """Bind everything that could only be resolved once all records existed.

    ForceGreet topics, the player-alias quest, actor and weather sounds, the
    sound-descriptor slots, the creature voice/footstep/body-part chains, and
    the terminals' message pages and scripts.
    Each patches already-written bytes rather than reordering a phase.

    See: docs/commentary/tes5_import_pipeline.md#patch-pass-runs-last
    """
    from .dialogue.player_quests import carry_realm_flag, make_player_script_quest
    carry_realm_flag(st.writer, border_realm_faction())
    make_player_script_quest(
        st.writer, master_index=(st.ctx.master_index if st.ctx else None))
    n_udf = write_udf_host_quests(st.writer)
    if n_udf:
        print(f"  OBSE function scripts hosted on quests: {n_udf}")
    from .packages.converter import patch_forcegreet_topics
    n_fg = patch_forcegreet_topics(st.writer)
    if n_fg:
        print(f"  ForceGreet packages bound to a greeting topic: {n_fg}")
    n_sg, unbound = patch_scripted_greetings(st.writer, GREET_TOPIC_BY_QUEST)
    if n_sg or unbound:
        print(f"  Scripted greetings bound to their quest's greeting: {n_sg} ({unbound} quests had no greeting topic)")
    _patch_sounds(st, export_dir)
    _patch_creature_chains(st, export_dir)
    n_term = build_terminals(st.by_type, st.writer, st.xref, st._script_vars, st.output_path, export_dir,
                             getattr(st.ctx, 'master_index', None) if st.ctx else None)
    if n_term:
        print(f"  Terminals: {n_term} menu terminal(s) bound to their scripts")


def _patch_creature_chains(st, export_dir: str) -> None:
    """Allocate and bind the creature voice, footstep and body-part records.

    Allocated LAST so no other generated FormID moves, then patched into the
    already-written actors, ARMAs and races.

    See: docs/commentary/tes5_import_pipeline.md#patch-pass-runs-last
    """
    from .actors.creature_races import (build_creature_voice_types,
                                        patch_creature_voices)
    n_cv = build_creature_voice_types(st.writer)
    if n_cv:
        n_cvp = patch_creature_voices(st.writer)
        print(f"  Creature voice types: {n_cv} generated, "
              f"{n_cvp} records bound")
    from .actors.creature_footsteps import (build_creature_footsteps,
                                     patch_creature_footsteps)
    from .actors.creature_races import get_creature_arma_folders
    from .record_types.sound import get_sndr_for_soun
    _crea_slots = _creature_sound_slots(export_dir)
    _soun_fid = {get_str(r, 'EditorID'): get_formid(r, 'FormID')
                 for r in st.by_type.get('SOUN', []) if get_str(r, 'EditorID')}
    n_fs = build_creature_footsteps(
        st.writer, _crea_slots,
        lambda edid: get_sndr_for_soun(_soun_fid.get(edid, 0)))
    if n_fs:
        n_fsp = patch_creature_footsteps(st.writer, get_creature_arma_folders())
        print(f"  Creature footstep sets: {n_fs} generated, "
              f"{n_fsp} ARMAs bound")
    n_bp = build_creature_body_parts(st.writer)
    if n_bp:
        n_bpp = patch_creature_bptd(st.writer)
        n_alias = write_body_part_aliases(st.output_path, creature_body_part_sources(), st.writer.masters)
        print(f"  Creature body part data: {n_bp} generated, "
              f"{n_bpp} races bound, {n_alias} with authored limbs")


def _finalize_adoption(writer) -> None:
    """Ship adopted master records carrying this plugin's text; add the renamed copies.

    See: docs/commentary/tes5_import_override.md#generated-records-reuse-the-masters
    """
    kept, added = writer.adoption.finalize(writer)
    print(f"  Generated records shared with the masters: "
          f"{len(writer.adoption.adopted)} adopted, {kept} with new text, "
          f"{added} renamed copies")


def _finalize_records(st) -> None:
    """Report the overrides, ship adopted records, then allocate the keep copies and rest travel, last but for the ambient ids.

    See: docs/commentary/tes5_import_package.md#an-actor-keeps-its-package
    """
    if st.ctx:
        st.ctx.report()
        _finalize_adoption(st.writer)
        if st.ctx.rebind:
            print(f"  Edited master scripts: {st.ctx.rebind.add_top_records(st.writer)} master records overridden for them")
    if getattr(st, 'pack_ctx', None) is not None:
        keeps = add_keep_copies(st.writer, st.by_type, st.pack_ctx)
        add_rest_travel(st.writer, st.by_type, st.ctx, keeps)
        write_held_list(st.writer, getattr(st.ctx, 'master_index', None), is_fallout_source())


def run_finalize_phases(st, export_dir: str, phase_done, is_esm: bool) -> tuple:
    """Phase 5 onward: dialogue, side files, and the write.

    Returns (converted, errors).  Terminal: nothing it binds
    is read by an earlier phase.
    """
    voice_map = {}
    load_recordings(export_dir, os.path.basename(st.output_path))
    ambient = _build_all_dialogue(st, voice_map)

    _patch_late_bindings(st, export_dir)
    if st.ctx:
        _record_reply_voices(st, voice_map)
    _finalize_records(st)
    _build_ambient(st, ambient, voice_map)

    _write_voice_map(st.output_path, voice_map)
    from .dialogue.converter import get_lip_texts
    _write_lip_text(st.output_path, get_lip_texts())
    phase_done('DIAL/INFO groups')

    t3 = time.time()
    print(f"\nConverted {st.converted} records ({st.errors} errors) in {t3-st.t2:.2f}s")

    if getattr(st.writer, '_lava_stat_emitted', False):
        _write_lava_mesh(st.plugin_out_dir, st.by_type)

    os.makedirs(os.path.dirname(st.output_path) or '.', exist_ok=True)
    st.writer.write(st.output_path)
    phase_done('write output file')

    mpath = write_manifest(st.output_path, os.path.basename(st.output_path),
                           st.writer.manifest())
    print(f"  Wrote {mpath} ({len(st.writer.manifest())} source records)")

    ds = st.writer.derive_stats()
    if ds['derived']:
        pct = 100.0 * ds['collisions'] / ds['derived']
        print(f"  Derived FormIDs: {ds['derived']:,} hashed from source, "
              f"{ds['collisions']} collisions ({pct:.3f}%), "
              f"max {ds['max_probe']} rehash")

    file_size = os.path.getsize(st.output_path)
    print(f"Wrote {st.output_path} ({file_size:,} bytes)")

    _write_seq_file(st.output_path, st.sge_quest_fids | _own_sge_quests(st.writer))
    _drop_plugin_ini(st.output_path)
    stale = sweep_stale_sidecars(st.output_path)
    if stale:
        print(f"  Removed {stale} stale runtime sidecar file(s)")

    set_formid_index_offset(0)

    return st.converted, st.errors


def _ledger_path(output_path: str, suffix: str):
    """The ESM's ledger file `<esm><suffix>`, its folder made; an older build's voice copy list goes."""
    Path(output_path + '.voicecopies.txt').unlink(missing_ok=True)
    path = plugin_ledger_file(output_path, suffix)
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _write_voice_map(output_path: str, voice_map: dict):
    """Write the INFO FormID -> voice filename prefix map to the ESM's ledger.

    The audio pipeline (organize_voice_files) uses it to name extracted voice
    files the way the Skyrim engine resolves them at runtime: the prefix is
    built from the CONVERTED records' owning-quest + topic EditorIDs, so the
    Oblivion filename prefix cannot be trusted.
    """
    _write_radio_songs(output_path)
    if not voice_map:
        return
    map_path = _ledger_path(output_path, VOICEMAP_SUFFIX)
    with open(map_path, 'w', encoding='utf-8') as f:
        f.write('# InfoFormID(low24,hex)=prefix[\\tVTYP1,VTYP2] '
                '(questEDID_topicEDID; optional tab-separated target voice-type '
                'folders for NPC-specific lines whose speaker VTYP differs from '
                'the Oblivion source race folder)\n')
        for fid in sorted(voice_map):
            f.write(f'{fid:06X}={voice_map[fid]}\n')
    print(f"  Wrote {map_path} ({len(voice_map)} voice filename prefixes)")


def _write_radio_songs(output_path: str) -> None:
    """Write `<voice file>=<song under sound/>` of every radio song to the ESM's ledger, for the audio stage.

    See: docs/commentary/tes5_import_radio_falloutnv.md#songs
    """
    path = _ledger_path(output_path, RADIOSONGS_SUFFIX)
    if not RADIO_SONGS:
        path.unlink(missing_ok=True)
        return
    path.write_text(''.join(f'{name}={song}\n' for name, song in sorted(RADIO_SONGS.items())), encoding='utf-8')
    print(f"  Wrote {path} ({len(RADIO_SONGS)} radio songs)")


def _write_lip_text(output_path: str, lip_texts: dict):
    """Write the {(info_fid24, resp_num): spoken text} map to the ESM's ledger.

    The audio pipeline pairs each voice WAV with its transcript and runs the
    Creation Kit's LipGenerator to produce the .lip sync track, packing both
    into a .fuz (SSE only reads lip data from .fuz containers).

    Format: one line per response — `<fid24 hex6>_<resp_num>=<text>` with
    backslash escapes for \\ \n \r \t (same scheme as the text export).
    """
    if not lip_texts:
        return
    map_path = _ledger_path(output_path, LIPTEXT_SUFFIX)
    with open(map_path, 'w', encoding='utf-8') as f:
        f.write('# InfoFormID(low24,hex)_ResponseNumber=spoken text '
                '(for .lip generation; escapes: \\\\ \\n \\r \\t)\n')
        for (fid, num) in sorted(lip_texts):
            text = (lip_texts[(fid, num)]
                    .replace('\\', '\\\\').replace('\n', '\\n')
                    .replace('\r', '\\r').replace('\t', '\\t'))
            f.write(f'{fid:06X}_{num}={text}\n')
    print(f"  Wrote {map_path} ({len(lip_texts)} response transcripts)")


def _own_sge_quests(writer) -> set:
    """FormIDs of every QUST this file defines whose written DNAM is Start Game Enabled.

    A start-game quest missing from the .seq gets no dialogue loaded in a new
    game, so its scene topics stay empty until a save is loaded.

    See: docs/commentary/tes5_import_dialogue.md#speak-as-quest-in-the-seq
    """
    out = set()
    for raw in writer._top_groups.get('QUST') or []:
        flags, fid = struct.unpack_from('<II', raw, 8)
        if fid >> 24 != writer.own_index:
            continue
        body = raw[24:]
        if flags & 0x40000:
            body = zlib.decompress(body[4:])
        dnam = next((v for k, v in subrecords(body) if k == b'DNAM'), b'')
        if dnam and dnam[0] & 0x01:
            out.add(fid)
    return out


def _write_seq_file(output_path: str, sge_quest_fids: set):
    """Write a .seq file listing all StartGameEnabled quest FormIDs.

    The Skyrim engine reads this file on game start to initialize SGE quests.
    Without it, quests with the StartGameEnabled flag don't actually start,
    which means dialogue quests never run and no dialog appears.

    Format: raw binary array of uint32 FormIDs (little-endian), no header.
    Path:   <Data>/seq/<PluginName>.seq  (next to the ESM in Data folder)
    """
    if not sge_quest_fids:
        print("  No StartGameEnabled quests — skipping .seq generation")
        return

    output_dir = os.path.dirname(output_path)
    plugin_name = os.path.basename(output_path)
    seq_dir = os.path.join(output_dir, 'seq')
    os.makedirs(seq_dir, exist_ok=True)

    seq_path = os.path.join(seq_dir, os.path.splitext(plugin_name)[0] + '.seq')
    sorted_fids = sorted(sge_quest_fids)
    with open(seq_path, 'wb') as f:
        for fid in sorted_fids:
            f.write(struct.pack('<I', fid))

    print(f"  Wrote {seq_path} ({len(sorted_fids)} SGE quests, "
          f"{len(sorted_fids) * 4} bytes)")


def _drop_plugin_ini(output_path: str) -> None:
    """Delete the `<plugin>.ini` an older build wrote beside the plugin; no build writes one now."""
    ini_path = os.path.splitext(output_path)[0] + '.ini'
    if os.path.isfile(ini_path):
        os.remove(ini_path)
        print(f"  Removed {ini_path} (DEPRECATED: plugins ship no INI)")


def _write_lava_mesh(plugin_out_dir: str, by_type: dict) -> None:
    """Generate the emissive lava plane the placed lava REFRs point at.


    The texture comes from the AUTHORED WATR: Oblivion's lava records name
    their surface image in TNAM (OblivionLavaTest01 names
    ``Water\\OblivionLava06.dds``), and the asset stage deploys it under
    ``textures\\tes4\\``.  Records that name no texture fall back to the one a
    sibling lava record does name, so a stub record cannot leave the plane
    untextured.
    """
    from .actors.lava_placement import (lava_mesh_rel, collect_lava_water_fids,
                                 scroll_for)
    from .record_types.common import prefix_path

    lava_fids = collect_lava_water_fids(by_type)
    if not lava_fids:
        return

    texture = ''
    for rec in by_type.get('WATR', []):
        if get_formid(rec, 'FormID') not in lava_fids:
            continue
        tex = get_str(rec, 'TNAM.Texture', '').strip()
        if tex:
            texture = prefix_path(tex)
            break
    if not texture:
        print('    Lava surface: no authored texture on any lava WATR '
              '- surface not generated')
        return

    scroll_x, scroll_y = scroll_for(by_type, lava_fids)

    try:
        from asset_convert.lava_surface import write_lava_nif
    except Exception as exc:
        print(f'    Lava surface: generator unavailable ({exc})')
        return

    dst = os.path.join(plugin_out_dir, 'meshes',
                       *lava_mesh_rel().split('\\'))
    if write_lava_nif(dst, 'textures\\' + texture,
                      scroll_x=scroll_x, scroll_y=scroll_y):
        print(f'    Lava surface mesh: {dst} (texture {texture}, '
              f'scroll {scroll_x:g}/{scroll_y:g})')


def _creature_sound_slots(export_dir: str) -> dict:
    """{folder: {csdt_type: SOUN EditorID}} for the footstep chain.

    Reuses the creature pipeline's resolver so the records and the generated
    assets agree on which sound belongs to which slot (it handles CSCR
    inheritance — 817 of Oblivion's 909 CREA records inherit their sound set
    rather than defining one). Import must not hard-depend on asset_convert,
    so a missing/unimportable pipeline is simply "no footsteps".
    """
    try:
        from asset_convert.havok.creature_sounds import sound_slots_by_folder
    except ImportError:
        return {}
    try:
        return sound_slots_by_folder(export_dir) or {}
    except OSError:
        return {}
