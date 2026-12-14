"""
Hybrid mode's creatures: Morroblivion's own rigs, and Skyrim's skeleton creature for Morrowind's skeleton.

A CREA on a vanilla mesh the creature table pairs takes that Morroblivion
creature's model and parts when Morroblivion ships its skeleton and animations
itself; one that only reuses an Oblivion creature keeps Morrowind's. Only the
plugin whose own tree ships the vanilla mesh lists the folder for its creature
stage; a dependent inherits that project by folder name.

See: docs/commentary/tes4_export_morrowind.md#hybrid-creatures
"""

import os
from collections import Counter
from functools import lru_cache

from asset_convert.havok.behavior_clips import classify_clips
from asset_convert.havok.hkx_anim import decode_clip
from asset_convert.havok.hkx_behavior import detect_dissolve
from asset_convert.havok.hkx_ragdoll import plan_ragdoll_tree, read_rig
from asset_convert.havok.kf_decode import DEFAULT_FPS
from asset_convert.sources import source_files
from tes5_import.actors.vanilla_creature_swap import VANILLA_SWAP

from .morroblivion import MORROBLIVION_PREFIX, archive_path
from .record_types.common import escape_value
from .tes3_reader import get_string, get_subrecord

#: Vanilla creature mesh -> the vanilla Skyrim creature (a `vanilla_creature_swap.BY_FOLDER` key) it becomes.
SKYRIM_CREATURES = {'r' + chr(92) + 'skeleton.nif': 'skeleton'}

#: Vanilla variants Morroblivion dresses exactly like their base creature (same model, parts, scale, items).
SAME_AS_BASE = frozenset('r' + chr(92) + name for name in (
    'guar_withpack.nif', 'durzog_collar.nif', 'horker_larger.nif', 'spherearcher.nif',
    'draugrlord.nif', 'liche_king.nif'))

#: The export line naming the vanilla mesh a creature this plugin ships is split from.
OWN_MODEL = 'MorrowindModel='

#: The lines a Morroblivion creature's model replaces.
_MODEL_LINES = ('Model.MODL=', 'NIFZCount=', 'NIFZ[', OWN_MODEL)


def swap_creatures(out: dict, records, ctx, hybrid) -> Counter:
    """Give each paired CREA in `out` Morroblivion's own creature or Skyrim's; counts by kind.

    `records` are the plugin's TES3 records; `hybrid` its `HybridModels`,
    whose `creature_dirs` collects {folder: (owner plugin, parts)} to convert.
    """
    counts = Counter()
    by_id = {ctx.resolve(r.record_id, 'CREA'): r for r in records
             if r.type == 'CREA' and not r.deleted}
    for form_id, lines in out.get('CREA', ()):
        sub = get_subrecord(by_id[form_id], 'MODL') if form_id in by_id else None
        kind = _swap(lines, archive_path(get_string(sub)), hybrid)
        if kind:
            counts[kind] += 1
    return counts


def _swap(lines: list, path: str, hybrid) -> str:
    """Swap one creature's model in place: 'skyrim', 'morroblivion', or '' when it keeps Morrowind's."""
    if not path or hybrid.keeps_own(path):
        return ''
    owned = any(line.startswith(OWN_MODEL) for line in lines)
    if path in SKYRIM_CREATURES:
        lines[:] = [line for line in lines if not line.startswith(OWN_MODEL)]
        lines.append(f'{VANILLA_SWAP}={SKYRIM_CREATURES[path]}')
        return 'skyrim'
    found = morroblivion_rig(hybrid, path)
    if found is None:
        return ''
    model, parts, owner = found
    lines[:] = [line for line in lines if not line.startswith(_MODEL_LINES)]
    lines += [f'Model.MODL={escape_value(model)}', f'NIFZCount={len(parts)}']
    lines += [f'NIFZ[{i}]={escape_value(p)}' for i, p in enumerate(parts)]
    if owned:
        folder = os.path.dirname(model.replace('/', chr(92)))
        hybrid.creature_dirs.setdefault(folder, (owner, set()))[1].update(parts)
    return 'morroblivion'


def morroblivion_rig(hybrid, path: str):
    """(model, parts, owner plugin) of the creature Morroblivion rigged itself for vanilla `path`, else None.

    Its skeleton and `.kf` animations must sit in a Morroblivion tree: one
    on an Oblivion skeleton only reuses Oblivion's creature. A variant
    Morroblivion does not tell apart, or a record naming no body parts,
    keeps Morrowind's look.
    """
    found = None if path in SAME_AS_BASE else hybrid.models.creature(path)
    hit = hybrid.owner_of('meshes', found[0]) if found and found[1] else None
    if hit is None or not hit[0].lower().startswith(MORROBLIVION_PREFIX):
        return None
    if not any(n.lower().endswith('.kf') for n in source_files.listdir(hit[1].parent)):
        return None
    return (found[0], found[1], hit[0]) if keeps_its_corpse(str(hit[1])) else None


@lru_cache(maxsize=None)
def keeps_its_corpse(skeleton: str) -> bool:
    """Whether a rig authors its own ragdoll, or dissolves on death and needs none.

    A rig with neither would need a ragdoll synthesized, which Morrowind's
    own converted creature already has, so that one stays.
    """
    if plan_ragdoll_tree(read_rig(skeleton)) is not None:
        return True
    death = classify_clips(os.path.dirname(skeleton))['single'].get('Death')
    return bool(death) and detect_dissolve({'death': decode_clip(death, DEFAULT_FPS)})['dissolves']
