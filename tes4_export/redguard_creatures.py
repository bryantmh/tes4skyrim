"""What Redguard's creatures add to an actor: what a stand-in wears, how it behaves, and the bodies of the dead.

redguard_actors.json's `creatures` may carry `outfit` (a Skyrim outfit worn outright), `wear` (a mesh of ours, with what
else), `still` (stays where it stands), `grounded` (never flies, and is put back where it was placed), `answers` (used
like an object), `recorded` (its lines are the recordings) and `corpse` (stays where its script hides it). `corpses` are objects that are a dead creature, `bodies` those a kill shows.
See: docs/commentary/tes4_export_redguard.md#dead-creatures
"""
from dataclasses import replace

from .record_types.common import escape_value
from .redguard_scene import to_skyrim_dir
from .redguard_world import PERSISTENT, ref_lines

#: ACHR record flag, the same in both games: the actor starts dead.
STARTS_DEAD = 0x200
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
    """What a creature kind's NPC_ keeps of its own: standing still, and Skyrim's outfit or a mesh of ours to wear."""
    lines = ['StandsStill=1'] if kind.get('still') else []
    lines += [f'SkyrimOutfit={kind["outfit"]}'] if 'outfit' in kind else []
    wear = kind.get('wear')
    if wear:
        lines += [f'Wear.Model={escape_value(wear["model"])}', f'Wear.Race={wear["race"]}', f'Wear.Slots={wear["slots"]}',
                  f'Wear.With={",".join(wear.get("with", []))}']
    return lines


def without_bodies(table: dict, item):
    """A scene object as it is drawn: one that is a dead creature draws nothing, an actor's corpse lying there."""
    dead = item.script.upper() in table['corpses'] or item.script.upper() in table['bodies']
    return replace(item, model='') if dead else item


def place_corpses(run, scene: str, site, creature) -> None:
    """The scene's dead creatures as actors that start dead; `creature(kind)` gives a kind's NPC_ FormID.

    Each lies where its model did, whose origin stands well above the floor.
    """
    for index, item in enumerate(run.library.scene(scene).objects):
        kind = run.table['corpses'].get(item.script.upper())
        if kind is None:
            continue
        points = [to_skyrim_dir(v) for v in run.library.model(scene, item.model.split('.')[0].upper()).vertices]
        low, high = ([pick(p[k] for p in points) for k in range(3)] for pick in (min, max))
        x, y, z = item.position
        base = creature(next(k for k in run.table['creatures'] if k['prefix'] == kind))
        lines = ref_lines(base, site, (x + (low[0] + high[0]) / 2, y - low[2] - DROP, z + (low[1] + high[1]) / 2),
                          item.rotation)
        run.out['ACHR'].append((run.form_id(f'{scene}:mpob-actor:{index}'),
                                [ln for ln in lines if not ln.startswith(('RotX=', 'RotY='))]
                                + ['RotX=0.0', 'RotY=0.0', f'RecordFlags={PERSISTENT | STARTS_DEAD}']))
