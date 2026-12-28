"""Splice the player's rope clips into the humanoid master graphs, third and first person.

`0_master`'s root machine gains one state holding five: hanging (a blend over the rope's lean and the legs'
kick), climbing up and down, taking hold and letting go (blends over the lean). LegacyRuntime's redguard_rope.cpp sends the events
and writes the two variables each frame.
See: docs/commentary/tes4_export_redguard.md#rope-animation
"""

import os
import shutil
from concurrent.futures import ProcessPoolExecutor
from types import SimpleNamespace

from asset_convert import paths
from asset_convert.havok.behavior_nodes import F_GLOBAL
from asset_convert.havok.behavior_patch import patch_root
from asset_convert.havok.clip_retarget import Skeleton
from asset_convert.havok.gun_graph_falloutnv import GunGraphBuilder
from asset_convert.havok.gun_patch_falloutnv import VIEWS
from asset_convert.havok.hkx_anim import write_clip_hkx
from asset_convert.havok.hkx_xml import convert_hkx_to_amd64
from asset_convert.havok.humanoid_graph import (HumanoidGraph, load_vanilla,
                                                register_clips)
from asset_convert.havok.npc_anim_morrowind import SKYRIM_RIGS
from asset_convert.havok.npc_graph_morrowind import MASTER, ROOT_MACHINE
from asset_convert.havok.rope_clips_redguard import FIRST, KICKS, LEANS, THIRD, rope_clips
from core.worker_budget import worker_count

#: The root state, and the event that leaves it.
STATE_NAME, STOP_EVENT = 'RGRope_State', 'RGRopeStop'
#: Each inner state's event, clip family, whether that loops, and the seconds it is blended in over; and out of the rope.
STATES = (('RGRopeHang', 'hang', True, 0.25), ('RGRopeClimbUp', 'up', True, 0.25), ('RGRopeClimbDown', 'down', True, 0.25),
          ('RGRopeGrab', 'grab', False, 0.15), ('RGRopeRelease', 'release', False, 0.1))
STOP_BLEND = 0.3
#: REAL variables: the rope's angle ahead of the player (radians), one a family by its name, and the legs' kick (-1..1).
LEAN_VAR, KICK_VAR = 'fRGRopeLean{}', 'fRGRopeKick'
#: hkbBlenderGenerator flags of a parametric blend whose children stay in step.
PARAMETRIC = 17
CLIP_FOLDER = 'rgrope'


def clip_folder(out_meshes_dir: str, view: str) -> str:
    """The folder of a view's rope clips."""
    return os.path.join(out_meshes_dir, 'actors', 'character', *([view] if view else []), 'animations', CLIP_FOLDER)


def _write_clip(clip, bones: list, out_hkx: str) -> None:
    """Compile one clip to 64-bit hkx (runs in a worker process)."""
    write_clip_hkx(clip, bones, out_hkx)
    convert_hkx_to_amd64(out_hkx)


def write_clips(pool: ProcessPoolExecutor, out_meshes_dir: str, view: str, rig: str, layout) -> tuple:
    """Every rope clip on `rig`, hung as `layout`, under the view's animations: ({stem: clip entry}, the pool's compile jobs)."""
    skel = Skeleton.from_hkx_json(str(paths.REPO / 'asset_convert' / 'generated' / rig))
    bones = skel.bones()
    folder = clip_folder(out_meshes_dir, view)
    os.makedirs(folder, exist_ok=True)
    entries, jobs = {}, []
    for clip in rope_clips(skel, layout):
        jobs.append(pool.submit(_write_clip, clip, bones, os.path.join(folder, clip.name + '.hkx')))
        entries[clip.name] = {'stem': clip.name, 'anim': f'Animations\\{CLIP_FOLDER}\\{clip.name}.hkx',
                              'duration': float(clip.duration)}
    return entries, jobs


class RopeGraphBuilder(GunGraphBuilder):
    """The gun graph's builder with a blend over a named variable."""

    def variable_blend(self, name, kids, var):
        """A parametric blend of (generator ref, anchor) children over `var`."""
        return self._blender(name, kids, var, '0.000000', PARAMETRIC)


def _lean_var(family: str) -> str:
    """The lean variable of clip family `family` (one for the hang's kicks)."""
    return LEAN_VAR.format(family.rstrip('012').capitalize())


def _lean_blend(builder, family: str, loop: bool = True):
    """A blend of `family`'s clips over the rope's lean."""
    kids = [(builder.clip(f'RGRope_{family}_{i}', f'{family}_{i}', loop).ref, lean) for i, lean in enumerate(LEANS)]
    return builder.variable_blend(f'RGRope_{family}', kids, _lean_var(family))


def _hang(builder: RopeGraphBuilder):
    """Hanging: a blend over the kick of the lean blends made for each kick."""
    kids = [(_lean_blend(builder, f'hang{k}').ref, kick) for k, kick in enumerate(KICKS)]
    return builder.variable_blend('RGRope_hang', kids, KICK_VAR)


def _blend(builder: RopeGraphBuilder, name: str, seconds: float):
    """A transition effect of `seconds`."""
    return builder.blend_effect(name, seconds, 'SELF_TRANSITION_MODE_CONTINUE_IF_CYCLIC_BLEND_IF_ACYCLIC',
                                'FLAG_IGNORE_FROM_WORLD_FROM_MODEL')


def patch_master(graph: HumanoidGraph, entries: dict, patch_dir: str) -> list:
    """Add the rope machine as a new root state and write the patch; the clip generators created."""
    for event in [STOP_EVENT] + [row[0] for row in STATES]:
        graph.add_event(event)
    for var in (*(_lean_var(row[1]) for row in STATES), KICK_VAR):
        graph.add_variable(var, 0.0, 'REAL')
    builder = RopeGraphBuilder(graph.events, graph.variables, graph.next_id(),
                               SimpleNamespace(entries=entries, state_prefix='RGRope'))
    states = [builder.state_c(i, f'RGRope_{family}',
                              (_hang(builder) if family == 'hang' else _lean_blend(builder, family, loop)).ref)
              for i, (_event, family, loop, _seconds) in enumerate(STATES)]
    wild = builder.trans_c([(event, i, None, 0, F_GLOBAL, None, _blend(builder, f'RGRope_{family}Blend', seconds))
                            for i, (event, family, _loop, seconds) in enumerate(STATES)])
    leave = _blend(builder, 'RGRope_StopBlend', STOP_BLEND)
    machine = builder.state_machine('RGRope', states, wildcard_ref=wild)
    graph.splice(builder.render(machine))
    root = graph.find(ROOT_MACHINE, 'hkbStateMachine')
    state = graph.obj(graph.add_state(root, None, STATE_NAME, machine.ref))
    graph.add_transition(state, STOP_EVENT, 0, effect=leave.ref)
    graph.write(patch_dir)
    return builder.generators


def remove_rope_clips(out_meshes_dir: str) -> None:
    """Delete the clips an earlier build shipped (its patches go with every rebuild's reset)."""
    for view, *_rest in VIEWS:
        shutil.rmtree(clip_folder(out_meshes_dir, view), ignore_errors=True)


def build_rope_graphs(out_meshes_dir: str, work_dir: str, log=print) -> dict:
    """Write the rope clips and patch both views' master graphs; the fragment appends."""
    remove_rope_clips(out_meshes_dir)
    patch_dir, animdata = patch_root(out_meshes_dir), []
    with ProcessPoolExecutor(max_workers=worker_count()) as pool:
        for (view, prefix, characters, _section), rig, layout in zip(VIEWS, SKYRIM_RIGS, (THIRD, FIRST)):
            entries, jobs = write_clips(pool, out_meshes_dir, view, rig, layout)
            master = os.path.join(view, MASTER) if view else MASTER
            graph = load_vanilla(master, work_dir, prefix + '0_master')
            if graph is None:
                raise FileNotFoundError(f'vanilla {master} is not available')
            generators = patch_master(graph, entries, patch_dir)
            animdata += register_clips(entries, generators, patch_dir, work_dir, characters)
            for job in jobs:
                job.result()
    log(f'  Rope animation: {len(entries)} clips a view, registered in {len(animdata)} projects')
    return {'animdata_append': animdata}
