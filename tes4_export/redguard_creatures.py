"""What Redguard's creatures add to an actor: what a stand-in wears, how it behaves, and the bodies of the dead.

redguard_actors.json's `creatures` may carry `outfit` (a Skyrim outfit worn outright), `wear` (a mesh of ours, those
`also` worn, and with what else), `still` (stays where it stands), `grounded` (never flies, and is put back where it was placed), `answers` (used
like an object), `recorded` (its lines are the recordings) and `corpse` (stays where its script hides it). `corpses` are
the scripts of objects that are a dead creature or person, `corpse_models` their models, `pinned` the scripts of those
hung on something, `pierces` the models that run through them, `bodies` those a kill shows.
See: docs/commentary/tes4_export_redguard.md#dead-creatures
"""
from dataclasses import replace

from .record_types.common import escape_value
from .redguard_poses import corpse_pose
from .redguard_scene import skyrim_matrix, to_skyrim_dir, transform
from .redguard_script import papyrus_lines
from .redguard_world import PERSISTENT, ref_lines

#: ACHR record flag, the same in both games: the actor starts dead.
STARTS_DEAD = 0x200
#: Reference flag: the body is not let fall when it loads, so it keeps its pose.
UNSETTLED = 0x20000000
#: Skyrim's rigidBodyDummy: unseen, with a body that corpses are pinned to.
PIN_BOARD = 'Skyrim:0D19BA'
#: {bone: its node in Skyrim's skeleton} of the places a body is pinned at.
PINS = {'COM': 'NPC COM [COM ]', 'Spine2': 'NPC Spine2 [Spn2]', 'Head': 'NPC Head [Head]', 'LHand': 'NPC L Hand [LHnd]',
        'RHand': 'NPC R Hand [RHnd]', 'LFoot': 'NPC L Foot [Lft ]', 'RFoot': 'NPC R Foot [Rft ]'}
#: How far above the floor a corpse is let fall.
DROP = 6.0
#: {table key: script property} of what a creature's script must know of the actor it runs on.
MANNERS = {'answers': 'Answers', 'corpse': 'Unseen'}


def creature_kind(table: dict, script: str):
    """The creature entry an actor's script is placed by, None for anyone else."""
    return next((kind for kind in table['creatures'] if script.startswith(kind['prefix'])), None)


def manners(table: dict, script: str, placed: list) -> list:
    """[(name, type, value)] the script of a creature gets for how its actor behaves."""
    kind = creature_kind(table, script) or {}
    at = dict(line.split('=', 1) for line in placed if line.startswith('Pos'))
    roost = [('Roost', 'floats', ','.join(at[f'Pos{a}'] for a in 'XYZ'))] if kind.get('grounded') else []
    return roost + [(name, 'bool', '1') for key, name in MANNERS.items() if kind.get(key)]


def speaks(table: dict, script: str) -> bool:
    """Whether a placed actor says its lines itself; a `recorded` creature's are played as its recordings."""
    return not (creature_kind(table, script) or {}).get('recorded')


def own_lines(kind: dict) -> list:
    """What a creature kind's NPC_ keeps of its own: standing still, and what it wears."""
    lines = ['StandsStill=1'] if kind.get('still') else []
    lines += [f'SkyrimOutfit={kind["outfit"]}'] if 'outfit' in kind else []
    return lines + wear_lines(kind)


def wear_lines(entry: dict) -> list:
    """The keys of the mesh of ours a creature kind or a person wears, if the table names one, and of those `also` worn."""
    wear = entry.get('wear')
    if not wear:
        return []
    meshes = [wear, *wear.get('also', ())]
    return [f'WearCount={len(meshes)}', f'Wear.Race={wear["race"]}', f'Wear.With={",".join(wear.get("with", []))}',
            *(line for i, mesh in enumerate(meshes) for line in (f'Wear[{i}].Model={escape_value(mesh["model"])}', f'Wear[{i}].Slots={mesh["slots"]}'))]


def corpse_kind(table: dict, item):
    """The creature a scene object or static is the dead body of, by its script or its model; None for anything else."""
    model = item.model.split('.')[0].upper()
    return table['corpses'].get(item.script.upper()) or table['corpse_models'].get(model)


def without_bodies(table: dict, item):
    """A scene object as it is drawn: one that is a dead creature draws nothing, an actor's corpse lying there."""
    dead = corpse_kind(table, item) or item.script.upper() in table['bodies']
    return replace(item, model='') if dead else item


def corpse_lines(base: str, site, item, model, body: str) -> list:
    """The ACHR keys of the dead creature `item` was: a person in the pose of its model, any other where the model lay.

    A model's origin may stand well above the floor.
    """
    x, y, z = item.position
    pose = corpse_pose(model, item.rotation, body)
    if pose:
        rows, places = pose
        east, north, up = places['COM']
        lines = ref_lines(base, site, (x + east, y - up, z + north))
        return lines + ['Ragdoll=' + ';'.join(','.join(f'{v:.5g}' for v in row) for row in rows),
                        f'RecordFlags={PERSISTENT | STARTS_DEAD | UNSETTLED}']
    points = [to_skyrim_dir(transform(v, item.rotation)) for v in model.vertices]
    low, high = ([pick(p[k] for p in points) for k in range(3)] for pick in (min, max))
    lines = ref_lines(base, site, (x + (low[0] + high[0]) / 2, y - low[2] - DROP, z + (low[1] + high[1]) / 2), item.rotation)
    return [ln for ln in lines if not ln.startswith(('RotX=', 'RotY='))] + ['RotX=0.0', 'RotY=0.0', f'RecordFlags={PERSISTENT | STARTS_DEAD}']


def pinned_lines(run, key: str, site, item, body: str, model) -> list:
    """The keys that pin a body to an unseen board, placed as reference `key`: the object itself, which its script moves."""
    board = run.form_id(key)
    run.out['REFR'].append((board, [*ref_lines(PIN_BOARD, site, item.position, item.rotation), f'RecordFlags={PERSISTENT}']))
    _, places = corpse_pose(model, item.rotation, body)
    axes = skyrim_matrix(item.rotation)
    on_board = [sum(a * b for a, b in zip(places[bone], axis)) for bone in PINS for axis in axes]
    return papyrus_lines('RGPinnedBody', [('Board', 'object', board), ('Nodes', 'strings', '|'.join(PINS.values())),
                                          ('Places', 'floats', ','.join(f'{v:.3f}' for v in on_board))])


def place_corpses(run, scene: str, site, creature) -> None:
    """The scene's dead creatures and people as actors that start dead; `creature(kind)` gives a kind's NPC_ FormID."""
    data = run.library.scene(scene)
    for group, placed in (('mpso', data.statics), ('mpob', data.objects)):
        for index, item in enumerate(placed):
            kind = corpse_kind(run.table, item)
            if kind is None:
                continue
            body = item.model.split('.')[0].upper()
            base = creature(next(k for k in run.table['creatures'] if k['prefix'] == kind))
            model, pinned = run.library.model(scene, body), item.script.upper() in run.table['pinned']
            lines = corpse_lines(base, site, item, model, body)
            lines += pinned_lines(run, f'{scene}:{group}:{index}', site, item, body, model) if pinned else []
            run.out['ACHR'].append((run.form_id(f'{scene}:{group}-{"body" if pinned else "actor"}:{index}'), lines))
