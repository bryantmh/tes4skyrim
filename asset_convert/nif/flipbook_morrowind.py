"""Morrowind's `NiFltAnimationNode`: a node showing its children one after another, forever.

Skyrim has no such node. Its children become the frames of a plain NiNode, each under a node of its
own that a NiVisController entry of the object's looping Idle shows for its turn.
See: docs/commentary/asset_convert_nif.md#flipbook-nodes
"""

import math

from asset_convert.nif.morphs import add_vis_entry
from asset_convert.nif.nifcore import NifFormat

#: NiFltAnimationNode flag: the children play forward, then back (OpenMW `nif/node.hpp`, Flag_Swing).
_SWING_FLAG = 0x0040

#: NiAVObject flag: not drawn.
_HIDDEN_FLAG = 0x0001


def mark_flipbook(block, node) -> None:
    """Turn `node`, the NiNode standing in for NiFltAnimationNode `block`, into its frames: only the first is drawn at rest
    and collides. `play_flipbooks` runs them."""
    kids = [c for c in block.children if c is not None]
    frames = []
    for i, kid in enumerate(kids):
        frame = NifFormat.NiNode()
        frame.name = bytes(kid.name or b'') + b' Frame'
        frame.scale = 1.0
        frame.rotation.set_identity()
        frame.add_child(kid)
        if i:
            frame.flags |= _HIDDEN_FLAG
            frame._mw_frame_hidden = _HIDDEN_FLAG
            frame._mw_no_collision = True
        frames.append(frame)
    node.num_children = 0
    node.children.update_size()
    for frame in frames:
        node.add_child(frame)
    swing = bool(block.flags & _SWING_FLAG)
    if len(frames) > 1 and block.duration > 0:
        order = [*range(len(frames)), *(range(len(frames) - 2, 0, -1) if swing else ())]
        node._mw_flipbook = (frames, order, block.duration / (len(frames) * (2 if swing else 1)))


def flipbooks(root) -> list:
    """[(frames, order of their turns, seconds a turn)] of every flipbook under `root`."""
    return [b._mw_flipbook for b in root.tree() if getattr(b, '_mw_flipbook', None)]


def period(book) -> float:
    """Seconds one round of a flipbook takes."""
    _frames, order, turn = book
    return len(order) * turn


def play_flipbooks(seq, books) -> None:
    """Add each frame's show/hide track to sequence `seq`, for as long as it lasts."""
    for frames, order, turn in books:
        turns = [order[i % len(order)] for i in range(max(1, math.ceil(seq.stop_time / turn - 1e-6)))]
        for i, frame in enumerate(frames):
            shown = [k == i for k in turns]
            toggles = [n * turn for n in range(1, len(shown)) if shown[n] != shown[n - 1]]
            add_vis_entry(seq, frame, shown[0], toggles)
