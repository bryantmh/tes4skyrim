"""Splice the Morrowind NPC animation clips into the SSE humanoid master graph.

`0_master` gains one root state holding a state machine with a looping clip
per converted group, the shape vanilla's `Cart_State` has: each clip is
entered from anywhere by its own global wildcard event and the state leaves
on the engine's `IdleStop` or on `TES3AnimStop`. The clips are then
registered in the DefaultMale/DefaultFemale character files and animation
cache projects.
See: docs/commentary/asset_convert_animation.md#morrowind-npc-animation-files
"""

import os
import shutil
from types import SimpleNamespace

from asset_convert.havok.behavior_nodes import F_GLOBAL
from asset_convert.havok.behavior_patch import patch_root
from asset_convert.havok.gun_graph_falloutnv import GunGraphBuilder
from asset_convert.havok.humanoid_graph import (TARGET_DIR, THIRD_PERSON,
                                                HumanoidGraph, load_vanilla,
                                                register_clips)
from asset_convert.havok.npc_anim_morrowind import anim_layout

#: The graph every humanoid's root machine lives in, and that machine's name.
MASTER = 'behaviors\\0_master.hkx'
ROOT_MACHINE = 'Master_Behavior'

#: The root state the clips live in, and the machine inside it.
STATE_NAME = 'TES3Anim_State'
MACHINE_NAME = 'TES3Anim'

#: What leaves the state: the engine's own idle stop, and MorrowindRuntime's.
ENGINE_STOP = 'IdleStop'
STOP_EVENT = 'TES3AnimStop'


def patch_master(graph: HumanoidGraph, clips: list, patch_dir: str) -> list:
    """Add the clip machine as a new root state and write the patch; the clip generators created."""
    for name in [STOP_EVENT] + [c['event'] for c in clips]:
        graph.add_event(name)
    entries = SimpleNamespace(entries={c['stem']: c for c in clips})
    builder = GunGraphBuilder(graph.events, graph.variables, graph.next_id(),
                              entries)
    states = [builder.state_c(i, c['stem'],
                              builder.clip(c['stem'], c['stem'], True).ref)
              for i, c in enumerate(clips)]
    wild = builder.trans_c([(c['event'], i, None, 0, F_GLOBAL)
                            for i, c in enumerate(clips)])
    machine = builder.state_machine(MACHINE_NAME, states, wildcard_ref=wild)
    graph.splice(builder.render(machine))
    root = graph.find(ROOT_MACHINE, 'hkbStateMachine')
    state = graph.obj(graph.add_state(root, None, STATE_NAME, machine.ref))
    for event in (ENGINE_STOP, STOP_EVENT):
        graph.add_transition(state, event, 0)
    graph.write(patch_dir)
    return builder.generators


def build_npc_graphs(manifest: dict, out_meshes_dir: str, work_dir: str,
                     log=print) -> dict:
    """Patch the humanoid master graph for the manifest's clips; the fragment appends.

    Returns {} when the manifest has no clips.
    """
    clips = manifest.get('clips') or []
    if not clips:
        return {}
    patch_dir = patch_root(out_meshes_dir)
    graph = load_vanilla(MASTER, work_dir, '0_master')
    if graph is None:
        raise FileNotFoundError(f'vanilla {MASTER} is not available')
    generators = patch_master(graph, clips, patch_dir)
    animdata = register_clips({c['stem']: c for c in clips}, generators,
                              patch_dir, work_dir)
    log(f'  NPC animation graph: {len(generators)} clips in {MASTER}, '
        f'registered in {len(animdata)} projects')
    return {'animdata_append': animdata}


def vanilla_targets() -> list:
    """Every humanoid file (under meshes\\) the NPC animation patch may change."""
    return [TARGET_DIR + rel for rel in [MASTER] + [rel for rel, _project in THIRD_PERSON]]


def remove_npc_graphs(out_meshes_dir: str, log=print) -> None:
    """Delete the clips an earlier build shipped (its patches go with every rebuild's reset).

    The runtime table stays: the import stage writes it (npc_anim_table).
    """
    clips = anim_layout(out_meshes_dir)['dir']
    if os.path.isdir(clips):
        shutil.rmtree(clips)
        log('  Removed the stale NPC animation clips (conversion is off)')
