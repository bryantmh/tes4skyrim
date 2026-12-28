"""FO3/FNV creature animation naming, mapped onto the TES4 clip names.

FO3/FNV prefix every movement-type clip with `mt` and keep the gaits in a
`locomotion/` subfolder, where Oblivion writes bare names flat in the creature
folder. Aliasing the FO3/FNV spellings to the TES4 ones lets `classify_clips`
keep a single vocabulary.

See: docs/commentary/asset_convert_creature.md#fo3fnv-creature-clip-naming
"""

import os

from asset_convert.havok.gun_vocabulary_falloutnv import GUN_CLASSES, SINGLE_CLASSES
from asset_convert.sources import source_files

#: Subfolders FO3/FNV keep gait clips in; Oblivion keeps them flat.
LOCOMOTION_DIRS = ('locomotion',)

#: The subfolder of a CREA's KFFZ special animations (the protectron's gun attacks).
SPECIAL_DIR = 'specialanims'

#: The gun classes whose attack clip fires a round: GUN_CLASSES before the thrown and mine ones.
SHOT_CLASSES = GUN_CLASSES[:5]

#: The melee weapon classes: a clip of these is a swing.
_MELEE_CLASSES = ('h2h', '1hm', '2hm')

#: FO3/FNV movement-type prefix, stripped to recover the TES4 basename.
_MT_PREFIX = 'mt'

#: Prefixes that may precede `mt`; the swim set is spelled `swimmtforward`.
_KEPT_PREFIXES = ('swim',)

#: FO3/FNV spellings with no `mt` counterpart, including vanilla's own typos.
_ALIASES = {
    'mtfoward': 'forward',
    'mtfastfoward': 'fastforward',
}


def _tes4_name(stem: str) -> str:
    """The TES4 clip basename an FO3/FNV stem corresponds to, or the stem.

    Strips the `mt` movement-type prefix, keeping any leading `swim` so a swim
    clip still reads as one.
    """
    kept = ''
    for pre in _KEPT_PREFIXES:
        if stem.startswith(pre):
            kept, stem = pre, stem[len(pre):]
            break
    if stem in _ALIASES:
        return kept + _ALIASES[stem]
    if stem.startswith(_MT_PREFIX) and len(stem) > len(_MT_PREFIX):
        return kept + stem[len(_MT_PREFIX):]
    return kept + stem


def alias_clips(creature_dir: str, kfs: dict) -> dict:
    """Add TES4-named entries for the FO3/FNV clips of one creature folder.

    Scans the `locomotion/` subfolder and re-keys every `mt`-prefixed clip to
    its TES4 basename. Existing keys always win, so an Oblivion folder that
    already ships the bare name is left untouched. Returns `kfs`.
    """
    found = dict(kfs)
    for sub in LOCOMOTION_DIRS:
        d = os.path.join(creature_dir, sub)
        if not source_files.is_dir(d):
            continue
        for fn in source_files.listdir(d):
            if fn.lower().endswith('.kf'):
                stem = os.path.splitext(fn)[0].lower()
                found.setdefault(stem, os.path.join(d, fn))
    for stem, path in found.items():
        kfs.setdefault(_tes4_name(stem), path)
    return kfs


def _all_stems(creature_dir: str, kfs: dict) -> dict:
    """{stem: path} of every clip in the folder (`kfs`) and its `specialanims/`."""
    found = dict(kfs)
    special = os.path.join(creature_dir, SPECIAL_DIR)
    if source_files.is_dir(special):
        for fn in source_files.listdir(special):
            if fn.lower().endswith('.kf'):
                found.setdefault(os.path.splitext(fn)[0].lower(), os.path.join(special, fn))
    return found


def add_special_melee(creature_dir: str, kfs: dict) -> None:
    """Add the melee attack clips a rig keeps only in `specialanims/` (Mister Handy's buzzsaw) to `kfs`.

    See: docs/commentary/asset_convert_falloutnv.md#creature-guns
    """
    for stem, path in _all_stems(creature_dir, {}).items():
        if any(stem.startswith(cls + 'attack') for cls in _MELEE_CLASSES):
            kfs.setdefault(stem, path)


def claim_gun_clips(creature_dir: str, kfs: dict, used: set) -> tuple:
    """({class: shot kf}, (equip kf, unequip kf) or None, {class: aim kf}) of its guns; marks them all used.

    FO3/FNV play the attack set of the equipped weapon's animation type: a `1hp` or `2hl` attack is a shot, not a
    melee swing. Each class keeps its `attackright` (else its first); the draw is the first shot class's
    `<class>equip`, which the graph plays for the gun hand type.
    See: docs/commentary/asset_convert_falloutnv.md#creature-guns
    """
    stems = _all_stems(creature_dir, kfs)
    shots, equip = {}, None
    for cls in SHOT_CLASSES:
        mine = sorted(s for s in stems if s.startswith(cls + 'attack'))
        used.update(mine)
        if mine:
            best = cls + 'attackright'
            shots[cls] = stems[best if best in stems else mine[0]]
        if mine and equip is None and cls + 'equip' in stems:
            equip = (stems[cls + 'equip'], stems.get(cls + 'unequip'))
            used.update((cls + 'equip', cls + 'unequip'))
    aims = {cls: stems[cls + 'aim'] for cls in SINGLE_CLASSES if shots and cls + 'aim' in stems}
    used.update(cls + 'aim' for cls in aims)
    return shots, equip, aims
