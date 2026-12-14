"""FO3/FNV treads: a drawn weapon's chain (the Ripper's teeth) as a looping sequence of its own.

Fallout moves such nodes with a BSTreadTransfInterpolator in the class' drawn idle clip: each named node sits
at lerp(Transform 1, Transform 2, phase), the rotation slerped, the phase a 0..1 value the interpolator's float
keys advance and wrap. Skyrim has no tread interpolator, so each link becomes a two-key transform track over
one phase period, cycled, which is the same motion; FalloutRuntime starts it on the draw and rests it on the
sheathe.

See: docs/commentary/asset_convert_falloutnv.md#treads
"""

import os
from types import SimpleNamespace

import numpy as np

from asset_convert.havok.kf_decode import BoneTrack
from asset_convert.nif.sequences import CYCLE_CLAMP, CYCLE_LOOP
from asset_convert.nif.pyffi_monkey_patch import apply_patches
from asset_convert.sources import source_files
apply_patches()
from pyffi.formats.nif import NifFormat

#: The actor events a tread plays on: the draw runs it, the sheathe rests it (FalloutRuntime's parts.cpp).
TREAD_EVENTS = ('weaponDraw', 'weaponSheathe')
#: The drawn idle clip a tread is authored in: `<class>idle`, standing (no stance prefix).
DRAWN_IDLE_SUFFIX = 'idle.kf'
#: clip folder -> [(node, transform 1, transform 2)] and its phase period, read once per process.
_TREADS = {}


def _transform(t) -> tuple:
    """(translation xyz, rotation wxyz) of a NiQuatTransform."""
    return ((t.translation.x, t.translation.y, t.translation.z),
            (t.rotation.w, t.rotation.x, t.rotation.y, t.rotation.z))


def _period(float_data) -> float:
    """Seconds per tread phase cycle: the float keys' phase change over their time span."""
    keys = float_data.data.keys
    span, change = keys[-1].time - keys[0].time, keys[-1].value - keys[0].value
    return span / change if span > 0 and change > 0 else 0.0


def _read_treads(kf: str) -> tuple:
    """([(node, transform 1, transform 2)], period) of every tread in one clip; ([], 0.0) for none."""
    data = NifFormat.Data()
    with source_files.open_binary(kf) as f:
        data.read(f)
    links, period = [], 0.0
    for block in data.blocks:
        if isinstance(block, NifFormat.BSTreadTransfInterpolator) and block.data:
            period = period or _period(block.data)
            links += [(t.name.decode('latin-1'), _transform(t.transform_1), _transform(t.transform_2))
                      for t in block.tread_transforms]
    return links, period


def _folder_treads(clip_dir: str) -> tuple:
    """The treads of a clip folder's drawn idles (cached)."""
    if clip_dir not in _TREADS:
        links, period = [], 0.0
        for name in source_files.listdir(clip_dir):
            stem = name[:-len(DRAWN_IDLE_SUFFIX)]
            if not name.lower().endswith(DRAWN_IDLE_SUFFIX) or not stem.isalnum() or stem.startswith('sneak'):
                continue
            kf = os.path.join(clip_dir, name)
            if b'BSTreadTransfInterpolator' not in source_files.read_bytes(kf):
                continue
            found, p = _read_treads(kf)
            links, period = links + found, period or p
        _TREADS[clip_dir] = (links, period)
    return _TREADS[clip_dir]


def tread_sequences(clip_dir: str, suffix: str, nodes) -> list:
    """[(name, clip, tracks, cycle)] for the mesh's tread nodes in one view: the draw event's cycled
    run and the sheathe event's rest, each named with the view's `suffix`; [] when no tread names a node."""
    links, period = _folder_treads(clip_dir)
    links = [link for link in links if link[0] in nodes]
    if not links or period <= 0:
        return []
    clip = SimpleNamespace(duration=period, times=np.array([0.0, period]))

    def track(node, first, last):
        """A two-key track from `first` to `last` transforms."""
        return BoneTrack(bone=node, translations=np.array([first[0], last[0]]),
                         rotations=np.array([first[1], last[1]]))

    run = [track(node, t1, t2) for node, t1, t2 in links]
    rest = [track(node, t1, t1) for node, t1, _ in links]
    drawn, sheathed = TREAD_EVENTS
    return [(drawn + suffix, clip, run, CYCLE_LOOP), (sheathed + suffix, clip, rest, CYCLE_CLAMP)]
