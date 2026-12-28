"""Redguard's bouncing objects: a falling Cyrus is thrown up again off one (attr_bounce_power).

Each becomes an activator whose reference carries RGBounce: its box, and the throw its attributes give.
See: docs/commentary/tes4_export_redguard.md#bouncing-objects
"""

from .redguard_footprint import box
from .redguard_movement import MOVEMENT_QUEST
from .redguard_script import papyrus_lines

BOUNCE_SCRIPT = 'RGBounce'
#: An actor's attributes attr_bounce_power and attr_bounce_speed.
POWER, SPEED = 98, 99
#: Cyrus's attr_jump_height, the lift a throw starts with.
LIFT = 70.0


def throw_of(program) -> tuple:
    """(height, distance on) of the throw off an object with this script; () when it does not bounce."""
    attributes = program.attributes if program else b''
    if len(attributes) <= SPEED or not attributes[POWER]:
        return ()
    ticks = LIFT * 16 / (256 - attributes[POWER])
    return ticks * LIFT / 2, ticks * (128 - attributes[SPEED]) / 3


def make_bouncer(run, scene: str, key: str, item) -> None:
    """Turn the reference `key` just placed for `item` into a bouncing activator, when its script's attributes say so."""
    throw = throw_of(run.library.scripts(scene)[0].get(item.script.upper()))
    fid, lines = run.out['REFR'][-1] if run.out['REFR'] else ('', [])
    if not throw or fid != run.derived.get(key.lower()):
        return
    stat = lines[0][5:]
    model = run.library.model(scene, item.model.split('.')[0].strip())
    lines[0] = f'NAME={_activator(run, stat)}'
    shape = ','.join(f'{v:.1f}' for v in box(model, item.rotation) + [throw[1]])
    lines += papyrus_lines(BOUNCE_SCRIPT, [('Mover', 'object', run.form_id(f'qust:{MOVEMENT_QUEST}')),
                                           ('Box', 'floats', shape), ('Height', 'float', f'{throw[0]:.1f}')])


def _activator(run, stat: str) -> str:
    """The ACTI with the model of `stat`, made once."""
    static = dict(run.out['STAT'])[stat]
    edid = next(f'EditorID=RGBounce{ln[11:]}' for ln in static if ln.startswith('EditorID='))
    known = [fid for fid, lines in run.out['ACTI'] if lines[0] == edid]
    if known:
        return known[0]
    fid = run.form_id(f'acti:bounce:{stat}')
    run.out['ACTI'].append((fid, [edid] + [ln for ln in static if ln.startswith('Model.MODL=')]))
    return fid
