"""Redguard's additions to the humanoid graphs: the player's rope, and what its people are seen to do.

Each person of act_clips.json gains a root state of `0_master` with one state a clip, entered by the event
RGAct<Person><Clip> and left by RGActStop. A clip named with `then` goes on into that one. What a person holds is
Skyrim's animated object, called for as the graph's own idles call for theirs.
See: docs/commentary/tes4_export_redguard.md#act-clips
"""

import json
import os
import shutil
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from types import SimpleNamespace

from asset_convert.havok.act_clips_redguard import act_clip, leg_length
from asset_convert.havok.act_skin_redguard import Skin
from asset_convert.havok.behavior_nodes import F_GLOBAL
from asset_convert.havok.behavior_patch import patch_root
from asset_convert.havok.gun_graph_falloutnv import GunGraphBuilder
from asset_convert.havok.gun_patch_falloutnv import VIEWS
from asset_convert.havok.humanoid_graph import HumanoidGraph, load_vanilla, register_clips
from asset_convert.havok.npc_anim_morrowind import SKYRIM_RIGS
from asset_convert.havok.npc_graph_morrowind import MASTER
from asset_convert.havok.rope_clips_redguard import FIRST, THIRD, rope_clips
from asset_convert.havok.rope_graph_redguard import CLIP_FOLDER, add_root_machine, blend, clip_folder, patch_master, rig_skeleton, write_clips
from asset_convert.sources.source_view import GENERATED
from core.worker_budget import worker_count
from tes4_export.redguard_act_clips import STOP_EVENT, WRITTEN

ACT_FOLDER = 'rgacts'
#: Seconds one clip is blended into the next, and out of the acts.
ACT_BLEND, LEAVE_BLEND = 0.25, 0.4
#: How the vanilla graph shows an animated object: these events, carrying its EditorID.
SHOW_PROP = ('AnimObjLoad', 'AnimObjDraw')


def act_event(person: str, clip: str) -> str:
    """The event that starts a person's clip."""
    return f'RGAct{person.title()}{clip.title()}'


def _acts(export_dir: str) -> dict:
    """The export's act_clips.json."""
    return json.loads((Path(export_dir) / GENERATED / WRITTEN).read_text(encoding='utf-8'))


def _act_clips(skel, acts: dict) -> list:
    """Every person's clips on `skel`."""
    skins = {female: Skin(skel, female) for female in {held['female'] for held in acts['people'].values()}}
    return [act_clip(skins[held['female']], skel, f'{person}_{name}'.lower(), spec, acts['fps'], leg_length(held['clips']), held)
            for person, held in acts['people'].items() for name, spec in held['clips'].items()]


def _add_person(graph: HumanoidGraph, entries: dict, person: str, held: dict) -> list:
    """Add one person's machine to the master graph; its clip generators."""
    for name in held['clips']:
        graph.add_event(act_event(person, name))
    label = f'RGAct{person.title()}'
    builder = GunGraphBuilder(graph.events, graph.variables, graph.next_id(), SimpleNamespace(entries=entries, state_prefix=label))
    states = []
    for i, (name, spec) in enumerate(held['clips'].items()):
        after = [(0.0, act_event(person, spec['then']), True)] if 'then' in spec else ()
        clip = builder.clip(f'{label}_{name}', f'{person}_{name}'.lower(), bool(spec.get('loop')), triggers=after)
        prop = builder.events_array(SHOW_PROP, list(held['props'])).ref if held['props'] else 'null'
        states.append(builder.state_c(i, f'{label}_{name}State', clip.ref, enter_ref=prop))
    into = blend(builder, f'{label}_Blend', ACT_BLEND)
    wild = builder.trans_c([(act_event(person, name), i, None, 0, F_GLOBAL) for i, name in enumerate(held['clips'])], effect=into)
    leave = blend(builder, f'{label}_StopBlend', LEAVE_BLEND)
    add_root_machine(graph, builder, builder.state_machine(label, states, wildcard_ref=wild), f'{label}_Root', (STOP_EVENT, leave))
    return builder.generators


def _add_acts(graph: HumanoidGraph, entries: dict, acts: dict) -> list:
    """Add every person's machine; the clip generators."""
    graph.add_event(STOP_EVENT)
    return [made for person, held in acts['people'].items() for made in _add_person(graph, entries, person, held)]


def build_person_graphs(export_dir: str, out_meshes_dir: str, work_dir: str, log=print) -> dict:
    """Write the clips anew and patch both views' master graphs; the fragment appends."""
    patch_dir, animdata, acts = patch_root(out_meshes_dir), [], _acts(export_dir)
    with ProcessPoolExecutor(max_workers=worker_count()) as pool:
        for (view, prefix, characters, _section), rig, layout in zip(VIEWS, SKYRIM_RIGS, (THIRD, FIRST)):
            skel = rig_skeleton(rig)
            for folder in (CLIP_FOLDER, ACT_FOLDER):
                shutil.rmtree(clip_folder(out_meshes_dir, view, folder), ignore_errors=True)
            graph = load_vanilla(os.path.join(view, MASTER) if view else MASTER, work_dir, prefix + '0_master')
            if graph is None:
                raise FileNotFoundError(f'vanilla {view} {MASTER} is not available')
            ropes, jobs = write_clips(pool, rope_clips(skel, layout), skel, clip_folder(out_meshes_dir, view))
            entries, generators = dict(ropes), patch_master(graph, ropes)
            if not view:
                people, more = write_clips(pool, _act_clips(skel, acts), skel, clip_folder(out_meshes_dir, view, ACT_FOLDER))
                entries, jobs = entries | people, jobs + more
                generators += _add_acts(graph, people, acts)
            graph.write(patch_dir)
            animdata += register_clips(entries, generators, patch_dir, work_dir, characters)
            for job in jobs:
                job.result()
    log(f'  Rope animation: {len(ropes)} clips a view; people at what they do: {len(people)} clips; in {len(animdata)} projects')
    return {'animdata_append': animdata}
