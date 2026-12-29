"""How Avik plays his pipe, Saban rises with her staff, Lakene squats at work and Erasmo rides: Redguard's frames of them.

redguard_act_clips.json names, for each, the vertices round every joint, the props drawn in one piece with them and the
frames of each clip; `within` gives the joints Redguard never drew, hidden in the first prop (Erasmo's legs), as places in its
rest pose. Written for the asset stage (`_generated/act_clips.json`): every frame's joints and the props' places over the
floor. Each prop becomes a mesh and an animated object (ANIO) of its own.
See: docs/commentary/tes4_export_redguard.md#act-clips
"""

import json
from dataclasses import replace
from pathlib import Path

import numpy as np

from .record_types.common import escape_value
from .redguard_actors import animation_frames, animation_models
from .redguard_groups import FRAME_RATE
from .redguard_nif import animated_object, model_nif
from .redguard_scene import to_skyrim_dir

TABLE = json.loads(Path(__file__).with_name('redguard_act_clips.json').read_text(encoding='utf-8'))
#: The file the asset stage reads, below the generated assets.
WRITTEN = 'act_clips.json'
#: What carries a prop, unless its `bone` says otherwise: AnimObjectA and B go with the body, not a hand.
HAND_BONE = 'AnimObjectR'
#: The event that puts a prop away: the one that ends the acts.
STOP_EVENT = 'RGActStop'


def export_act_clips(run) -> None:
    """Write every clip's frames, and each prop's mesh and record."""
    out = {'fps': FRAME_RATE, 'people': {}}
    for person, spec in TABLE.items():
        frames = [np.array([to_skyrim_dir(v) for v in pose]) for pose in animation_frames(run.library, spec['scene'], person)]
        props = [_prop(run, person, spec['scene'], prop) for prop in spec.get('props', ())]
        out['people'][person] = {
            'props': {prop['name']: prop.get('bone', HAND_BONE) for prop in spec.get('props', ())}, 'female': bool(spec.get('female')), 'rides': 'within' in spec,
            'solid': [[_rounded(point) for point in points] for _, points in props],
            'clips': {name: {**clip, 'frames': _clip(frames, spec, props, clip['frames'])} for name, clip in spec['clips'].items()}}
    (run.meshes.parent / WRITTEN).write_text(json.dumps(out), encoding='utf-8')


def _listed(runs: list) -> list:
    """The frame numbers of [first, last] runs, either way."""
    return [n for a, b in runs for n in (range(a, b + 1) if a <= b else range(a, b - 1, -1))]


def _clip(frames: list, spec: dict, props: list, runs: list) -> list:
    """Each frame of a clip: {'joints': {name: place}, 'props': [(place, rotation)]}, up from the floor the person is on."""
    numbers = _listed(runs)
    floor = np.array((0.0, 0.0, np.median([frames[n][:, 2].min() for n in numbers])))
    out = []
    for n in numbers:
        shown = {'joints': {name: _rounded(frames[n][spots].mean(0) - floor) for name, spots in spec['joints'].items()}}
        moved = [_moved(points, frames[n][prop['vertices'][0]:prop['vertices'][1] + 1])
                 for prop, (_, points) in zip(spec.get('props', ()), props)]
        for name, place in spec.get('within', {}).items():
            shown['joints'][name] = _rounded(moved[0][0] + moved[0][1] @ (place - props[0][0]) - floor)
        shown['props'] = [(_rounded(place - floor), [_rounded(row) for row in turn]) for place, turn in moved]
        out.append(shown)
    return out


def _rounded(values) -> list:
    """The numbers to four places."""
    return [round(float(v), 4) for v in values]


def _moved(was: np.ndarray, now: np.ndarray) -> tuple:
    """(the middle, the rotation) by which the points `was`, round their middle, best lie at `now`."""
    middle = now.mean(0)
    u, _, vt = np.linalg.svd((now - middle).T @ was)
    return middle, u @ np.diag((1.0, 1.0, np.linalg.det(u @ vt))) @ vt


def _prop(run, person: str, scene: str, prop: dict) -> tuple:
    """Write the prop's mesh and its record; (its middle on the person, its points round that).

    `sill` names the person's own points that a face of the prop runs to; `widened` those moved ahead, to make room for
    Skyrim's larger body."""
    name, (first, last) = prop['name'], prop['vertices']
    model = run.library.model(scene, animation_models(
        run.library.files.read(f'maps/{scene}.RGM'), run.library.scene(scene).sections, person)[0])
    points, parts = np.array(model.vertices), {*range(first, last + 1), *prop.get('sill', ())}
    middle = points[first:last + 1].mean(0)
    round_middle = np.array([to_skyrim_dir(v) for v in points[first:last + 1] - middle])
    points[prop.get('widened', {}).get('vertices', []), 2] += prop.get('widened', {}).get('ahead', 0.0)
    alone = replace(model, vertices=[tuple(p) for p in points - middle], frames=[],
                    faces=[face for face in model.faces if parts.issuperset(face.vertices)])
    rel = run.write_mesh(f'props\\{name.lower()}.nif', model_nif(alone, run.library.scene_palette(scene), run.textures, False, animated_object(prop.get('bone', HAND_BONE))))
    run.out['ANIO'].append((run.form_id(f'anio:{name}'), [
        f'EditorID={name}', f'Model.MODL={escape_value(rel)}', f'BNAM={STOP_EVENT}']))
    return np.array(to_skyrim_dir(middle)), round_middle
