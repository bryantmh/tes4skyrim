"""What Redguard's Cyrus could do and Skyrim's player can't, built for TMRgMove: ropes to swing on.

Ported from TamrielMerge's RgEngine.cs (RopeMesh), permission granted. A rope or chain with nothing hanging from it
(MPRP, a hanging stack of its link model) is an activator (TMRgRope) the player takes hold of and swings on; one
carrying something only hangs. The opening scene (START) gets none. Ledges are not climbed.
See: docs/commentary/tes4_export_redguard.md#movement
"""

from collections import defaultdict
from dataclasses import replace

from .redguard_model import Model
from .redguard_script import papyrus_lines
from .redguard_world import place_point

MOVEMENT_QUEST, MOVE_SCRIPT, ROPE_SCRIPT = 'RGMovement', 'TMRgMove', 'TMRgRope'
OPENING_SCENE = 'START'
#: Links a rope keeps at most; a link's least height.
MAX_LINKS, MIN_LINK = 200, 4.0
#: Links drawn as one shape: the runtime shows only the shapes at the hands in first person.
LINKS_A_SHAPE = 2
#: TES4 QUST DATA.Flags: start game enabled.
START_GAME_ENABLED = 0x01


# ----------------------------------------------------------------------------
# Ropes
# ----------------------------------------------------------------------------

def rope_model(link: Model, links: int) -> tuple:
    """(Model, length): the link model stacked `links` times down from the top (Redguard's y is down)."""
    y0, y1 = min(v[1] for v in link.vertices), max(v[1] for v in link.vertices)
    h = max(MIN_LINK, y1 - y0)
    count = min(links, MAX_LINKS)
    model = Model(link.version, piece=len(link.faces) * LINKS_A_SHAPE)
    for i in range(count):
        start = len(model.vertices)
        model.vertices += [(v[0], v[1] + i * h - y0, v[2]) for v in link.vertices]
        model.faces += [replace(f, vertices=[x + start for x in f.vertices], uv=list(f.uv)) for f in link.faces]
    return model, count * h


# ----------------------------------------------------------------------------
# Records
# ----------------------------------------------------------------------------

def export_movement(run, sites: dict, scripts_quest: str) -> dict:
    """The RGMovement quest and every place's ropes; the counts."""
    quest = run.form_id(f'qust:{MOVEMENT_QUEST}')
    props = [('RG', 'object', scripts_quest)]
    run.out['QUST'].append((quest, [f'EditorID={MOVEMENT_QUEST}', 'FULL=Redguard Movement',
                                    f'DATA.Flags={START_GAME_ENABLED}', 'DATA.Priority=10'] + papyrus_lines(MOVE_SCRIPT, props)))
    counts = defaultdict(int)
    for scene in sorted(sites):
        if scene != OPENING_SCENE:
            _place_ropes(run, scene, sites[scene], quest, counts)
    print(f'[Redguard.esm] Movement: {dict(counts)}')
    return counts


def _place_ropes(run, scene: str, site, quest: str, counts) -> None:
    """A scene's ropes and chains, each a stack of its link model from its top; one with nothing hanging from it is an
    activator to take hold of."""
    palette = run.library.scene_palette(scene)
    for index, rope in enumerate(run.library.scene(scene).ropes):
        link = run.library.model(scene, rope.link) if rope.links > 0 else None
        if link is None or not link.vertices:
            continue
        model, length = rope_model(link, rope.links)
        base = run.add_static(model, palette, f'rope_{rope.link.lower()}_{rope.links}', collide=False)
        if not rope.hang:
            mesh = next(ln for ln in dict(run.out['STAT'])[base] if ln.startswith('Model.MODL='))
            base = run.form_id(f'acti:rope:{scene}:{index}')
            name = 'Chain' if rope.link.upper().startswith('CHAIN') else 'Rope'
            props = [('Mover', 'object', quest), ('RopeLength', 'float', f'{length:.1f}')]
            run.out['ACTI'].append((base, [f'EditorID=RGRope{scene.title()}{index}', f'FULL={name}', mesh]
                                    + papyrus_lines(ROPE_SCRIPT, props)))
            counts['ropes to hold'] += 1
        run.out['REFR'].append((run.form_id(f'{scene}:mprp:{index}'), _at(base, site, place_point(rope.top, site), 0.0)))
        counts['ropes'] += 1


def _at(base: str, site, point: tuple, angle: float) -> list:
    """A reference to `base` at a Skyrim point, turned `angle` about Z."""
    return [f'NAME={base}', f'ParentCELL={site.cell_at(point)}', f'PosX={point[0]}', f'PosY={point[1]}',
            f'PosZ={point[2]}', 'RotX=0.0', 'RotY=0.0', f'RotZ={angle}']

