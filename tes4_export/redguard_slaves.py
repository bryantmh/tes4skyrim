"""Redguard's master and slave objects: a slave goes and turns with the object that carries its number.

See: docs/commentary/tes4_export_redguard.md#slaves
"""

import math

from .record_types.common import escape_value
from .redguard_actors import scene_actors

#: SOUP386.DEF's attributes: the number an object leads, and the one it goes with.
MASTER_ATTR, SLAVE_ATTR = 25, 26
#: Redguard's angles: 2048 to a turn.
TURN = 2048


def slave_pairs(library, scene: str) -> list:
    """(slave, master) object indexes of a scene: each slave with the nearest object that leads its number."""
    held = scene_actors(library.files.read(f'maps/{scene}.RGM'), library.scene(scene).sections)
    objects = library.scene(scene).objects
    leads, follows = [], []
    for index, obj in enumerate(objects):
        attrs = held[obj.script.upper()].attrs if obj.script.upper() in held else ()
        if len(attrs) <= SLAVE_ATTR:
            continue
        leads += [(attrs[MASTER_ATTR], index)] if attrs[MASTER_ATTR] else []
        follows += [(attrs[SLAVE_ATTR], index)] if attrs[SLAVE_ATTR] else []
    pairs = []
    for number, slave in follows:
        near = [(math.dist(objects[slave].position, objects[i].position), i) for n, i in leads if n == number]
        pairs += [(slave, min(near)[1])] if near else []
    return pairs


def slave_scripts(library, scene: str) -> set:
    """The script names (upper case) of a scene's slaves."""
    objects = library.scene(scene).objects
    return {objects[slave].script.upper() for slave, _master in slave_pairs(library, scene)}


def _place_numbers(lines: list, obj) -> str:
    """Where a reference is placed, in Skyrim's units, and its Redguard angles in degrees."""
    placed = dict(line.split('=', 1) for line in lines if '=' in line)
    return ' '.join([placed[k] for k in ('PosX', 'PosY', 'PosZ')] + [f'{a * 360 / TURN:.4f}' for a in obj.angles])


def slave_properties(att) -> list:
    """TMRgState's Slaves, Masters (one reference each) and SlavePlaces (both places, as LegacyRuntime reads them)."""
    library = att.run.library
    slaves, masters, places = [], [], []
    for scene in sorted(att.s.sites):
        objects = library.scene(scene).objects
        for pair in slave_pairs(library, scene):
            refs = [att.carriers.get((scene, i), (att.run.derived.get(f'{scene}:mpob:{i}'.lower()),))[0] for i in pair]
            if any(ref not in att.refs for ref in refs):
                att.counts['slaves without a reference'] += 1
                continue
            slave, master = (att.persistent(ref) for ref in refs)
            slaves.append(slave)
            masters.append(master)
            at = [_place_numbers(att.refs[ref], objects[i]) for ref, i in zip(refs, pair)]
            places.append(f'{at[1]} 0 {at[0]}')
            lines = att.refs[slave]
            if lines[0][5:] in att.stats and 'ScriptMoved=1' not in lines:
                lines.append('ScriptMoved=1')
    att.counts['slaves'] = len(slaves)
    return [('Slaves', 'object', att.form_list('RGSlaves', slaves)),
            ('Masters', 'object', att.form_list('RGMasters', masters)), ('SlavePlaces', 'strings', escape_value('|'.join(places)))]
