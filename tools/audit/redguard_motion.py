"""Which Redguard props move by their model's frames in the source, and whether the converted models move too.

A prop is a scripted object the exporter draws as its body model (people and creatures are actors, and move as such). For
each body with frames it lists the clips its scripts play (idle groups loop, pushed groups play once), how far its points
travel in them, and whether the 1998 model (output/Redguard.esm) and the remodel (output/Redguard Visual Overhaul) hold
animation. A clip whose points stay put is no motion.

Usage:
    python tools/audit/redguard_motion.py [--all]     (--all: list bodies whose clips move nothing as well)

See: docs/commentary/tes4_export_redguard.md#waving
"""
import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import numpy as np

from asset_convert.sources import output_files
from output_layout import DATA_ROOT
from tes4_export.export_redguard import body_model, body_models
from tes4_export.redguard_creatures import without_bodies
from tes4_export.redguard_groups import clips
from tes4_export.redguard_library import RedguardLibrary
from tes4_export.redguard_media import open_redguard
from tes4_export.redguard_weapons import load_table

#: Farther than this, in units, a point has moved.
STILL = 0.5
MODS = {'1998': 'Redguard.esm', 'remaster': 'Redguard Visual Overhaul'}
#: What a NIF that moves by itself or by its script holds.
MOVES = (b'NiControllerManager', b'NiTransformController', b'NiVisController')


def travel(model, shown: tuple) -> float:
    """How far any point of `model` goes between the frames `shown` (1 is the first after the rest pose)."""
    held = [model.frames[i - 1] if i else model.vertices for i in shown if i <= len(model.frames)]
    if not held:
        return 0.0
    poses = np.array(held, float)
    return float(np.linalg.norm(poses.max(0) - poses.min(0), axis=1).max())


def played(library, scene: str, script: str, model) -> dict:
    """{clip name: (frames, travel)} of what `script` plays; a reading that fails is named as such."""
    try:
        found = clips(library, scene, script)
    except (KeyError, IndexError) as err:
        return {'unread %r' % err: ((), 0.0)}
    return {name: (clip.frames, travel(model, clip.frames)) for name, clip in found.items()}


def props(library) -> dict:
    """{body: {(scene, script): clips}} of every drawn prop whose body has frames."""
    run, out = SimpleNamespace(library=library, table=load_table()), defaultdict(dict)
    for scene in sorted({entry.scene for entry in library.world_ini.maps.values()}):
        bodies = body_models(run, scene)
        for item in library.scene(scene).objects:
            name = without_bodies(run.table, body_model(item, bodies)).model.split('.')[0].upper()
            model = library.model(scene, name) if name else None
            key = (scene, item.script.upper())
            if model and model.frames and key not in out[name]:
                out[name][key] = played(library, scene, item.script.upper(), model)
    return out


def moving(mod: str) -> dict:
    """{model name: whether its NIF holds animation} of the converted meshes of `mod`."""
    out = {}
    for rel, source in output_files.files_under(DATA_ROOT / 'output' / mod / 'meshes/redguard', '.nif').items():
        name, data = rel.rpartition(chr(92))[2][:-4].upper(), output_files.read_source(source)
        out[name] = out.get(name, False) or any(kind in data for kind in MOVES)
    return out


def main() -> None:
    """Command-line entry point."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--all', action='store_true', help='list bodies whose clips move nothing as well')
    args = parser.parse_args()
    config = json.loads(Path('conversion_config.json').read_text('utf-8'))
    found = props(RedguardLibrary(open_redguard(config['redguardSource'])))
    held = {label: moving(mod) for label, mod in MODS.items()}
    for name, uses in sorted(found.items()):
        far = max((reach for one in uses.values() for _, reach in one.values()), default=0.0)
        if far <= STILL and not args.all:
            continue
        state = '  '.join('%s %s' % (label, {True: 'moves', False: 'STILL', None: 'none'}[has.get(name)]) for label, has in held.items())
        print('%-10s %-32s travel %.0f' % (name, state, far))
        for (scene, script), one in sorted(uses.items()):
            print('    %s %s: %s' % (scene, script, '; '.join('%s %s (%.0f)' % (clip, list(shown)[:14], reach)
                                                          for clip, (shown, reach) in one.items())))


if __name__ == '__main__':
    main()
