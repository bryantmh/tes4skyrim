"""FO3/FNV gun parts: the `##` node tracks of the actor clips become
NiControllerSequences inside the weapon mesh, one per clip stem and view
(a first-person clip's named with FIRST_PERSON_PART_SUFFIX).

See: docs/commentary/asset_convert_falloutnv.md#gun-parts
"""

import os
import re
from types import SimpleNamespace

from asset_convert.havok.gun_anim_falloutnv import classify_stem, key_times
from asset_convert.havok.gun_vocabulary_falloutnv import (FIRST_PERSON_PART_SUFFIX, PART_PREFIX, SPIN_ACTIONS,
                                                          spin_part_event)
from asset_convert.havok.kf_decode import BoneTrack, decode_kf
from asset_convert.havok.kf_writer import transform_interpolator
from asset_convert.nif.gun_part_states_falloutnv import add_states, clip_states, part_targets, source_parts
from asset_convert.nif.morphs import object_palette
from asset_convert.nif.sequences import CYCLE_CLAMP, CYCLE_LOOP, transform_manager
from asset_convert.nif.tread_falloutnv import tread_sequences
from asset_convert.sources import source_files
from asset_convert.nif.nifcore import NifFormat

_NODE_NAME_RE = re.compile(rb'##[A-Za-z0-9_:.]{1,40}')
#: (clip folder under characters, sequence name suffix): third person, then first person.
PART_VIEWS = (('_male', ''), ('_1stperson', FIRST_PERSON_PART_SUFFIX))
#: clip folder -> {part node: {clip stems animating it}}, built once per process.
_PART_INDEX = {}
#: kf path -> DecodedClip, per process.
_DECODED = {}


def clip_dir_for(src_path: str, folder: str = '_male') -> str:
    """The FNV clip folder (`_male`, `_1stperson`) beside a source mesh path, '' if none."""
    norm = src_path.replace('\\', '/')
    i = norm.lower().rfind('/meshes/')
    if i < 0:
        return ''
    d = os.path.join(norm[:i], 'meshes', 'characters', folder)
    return d if source_files.is_dir(d) else ''


def _part_index(clip_dir: str) -> dict:
    """{part node: {stems}} over every gun clip in the folder (a raw name
    scan; the clips are decoded only for the meshes that hold the node)."""
    if clip_dir in _PART_INDEX:
        return _PART_INDEX[clip_dir]
    index = {}
    for name in source_files.listdir(clip_dir):
        stem, ext = os.path.splitext(name)
        c = classify_stem(stem.lower()) if ext.lower() == '.kf' else None
        if c is None or c['prefix'].startswith('pa'):
            continue
        names = set(_NODE_NAME_RE.findall(source_files.read_bytes(os.path.join(clip_dir, name))))
        stem = stem.lower()
        for n in names:
            index.setdefault(n.decode('latin-1'), set()).add(stem)
    _PART_INDEX[clip_dir] = index
    return index


def _decoded(kf: str):
    """The decoded first sequence of a kf (cached), None when it has none."""
    if kf not in _DECODED:
        clips = decode_kf(kf)
        _DECODED[kf] = clips[0] if clips else None
    return _DECODED[kf]


def _part_nodes(root) -> dict:
    """{name: NiNode} for the mesh's `##` nodes."""
    return {b.name.decode('latin-1'): b for b in root.tree()
            if isinstance(b, NifFormat.NiNode)
            and b.name.startswith(PART_PREFIX.encode())}


def part_sequence(stem: str, clip, tracks: list, root, manager, controller, cycle=CYCLE_CLAMP):
    """One NiControllerSequence named `stem` over the given part tracks."""
    seq = NifFormat.NiControllerSequence()
    seq.name = stem.encode('latin-1')
    seq.start_time = 0.0
    seq.stop_time = float(clip.duration)
    seq.cycle_type = cycle
    seq.frequency = 1.0
    seq.weight = 1.0
    seq.manager = manager
    seq.accum_root_name = root.name
    tk = NifFormat.NiTextKeyExtraData()
    tk.num_text_keys = 2
    tk.text_keys.update_size()
    tk.text_keys[0].time, tk.text_keys[0].value = 0.0, b'start'
    tk.text_keys[1].time, tk.text_keys[1].value = float(clip.duration), b'end'
    seq.text_keys = tk
    seq.num_controlled_blocks = len(tracks)
    seq.controlled_blocks.update_size()
    for i, tr in enumerate(tracks):
        cb = seq.controlled_blocks[i]
        cb.node_name = tr.bone.encode('latin-1')
        cb.controller_type = b'NiTransformController'
        cb.priority = 0
        cb.controller = controller
        cb.interpolator = transform_interpolator(tr, clip.times)
    return seq


def _manager(root, nodes: dict, targets: dict):
    """(manager, controller) on the root moving the part nodes, the shapes the states drive in its palette."""
    shapes = [block for name, (block, _, _) in targets.items() if name not in nodes]
    palette = object_palette([root] + list(nodes.values()) + shapes)
    return transform_manager(root, palette, list(nodes.values()))


def _clip_span(clip, tracks: list, start: float, stop: float) -> tuple:
    """(clip, tracks) of the clip's frames from `start` to `stop` seconds, rebased to start at 0: a sequence
    plays from 0, holding its first key until a later start time."""
    keep = (clip.times >= start - 1e-4) & (clip.times <= stop + 1e-4)
    times = clip.times[keep] - clip.times[keep][0]

    def cut(a):
        """The kept rows of one channel."""
        return None if a is None else a[keep]

    return (SimpleNamespace(duration=float(times[-1]), times=times),
            [BoneTrack(bone=t.bone, translations=cut(t.translations), rotations=cut(t.rotations),
                       scales=cut(t.scales)) for t in tracks])


def _spin_phases(stem: str, suffix: str, clip, tracks: list, states: list) -> list:
    """A spin clip's held loop (`Fire` to `Loop` key, cycled) and stop (its first, resting frame, clamped)
    sequences, named as the spin machine's part events; [] for any other clip.
    See: docs/commentary/asset_convert_falloutnv.md#spin-release
    """
    keys = key_times(clip, {'fire', 'loop'})
    if classify_stem(stem)['action'] not in SPIN_ACTIONS or len(keys) < 2:
        return []
    event = stem + suffix
    held = _clip_span(clip, tracks, keys['fire'], keys['loop'])
    rest = _clip_span(clip, tracks, 0.0, float(clip.times[1]))
    return [(spin_part_event(event, '_loop'), *held, CYCLE_LOOP, [s.cut(keys['fire'], keys['loop']) for s in states]),
            (spin_part_event(event, '_stop'), *_first_frame(*rest), CYCLE_CLAMP,
             [s.cut(0.0, float(clip.times[1])).held() for s in states])]


def _first_frame(clip, tracks: list) -> tuple:
    """(clip, tracks) holding the first frame's pose over the span's length."""
    def held(a):
        """Every row set to the first."""
        return None if a is None else a[:1].repeat(len(a), axis=0)
    return clip, [BoneTrack(bone=t.bone, translations=held(t.translations), rotations=held(t.rotations),
                            scales=held(t.scales)) for t in tracks]


def _view_sequences(clip_dir: str, suffix: str, nodes: dict, parts: dict) -> list:
    """[(sequence name, clip, tracks, cycle, states)] for one view's clips that animate the mesh's parts."""
    index = _part_index(clip_dir)
    names, out = {*nodes, *(name for name, (kinds, _) in parts.items() if kinds)}, []
    for stem in sorted(set().union(*(index.get(n, set()) for n in names))):
        kf = os.path.join(clip_dir, stem + '.kf')
        clip = _decoded(kf)
        tracks = [t for t in (clip.tracks if clip else []) if t.bone in nodes]
        states = [s for s in (clip_states(kf, clip.times) if clip else []) if s.kind in parts.get(s.node, ((),))[0]]
        if tracks or states:
            out.append((stem + suffix, clip, tracks, CYCLE_CLAMP, states))
            out += _spin_phases(stem, suffix, clip, tracks, states)
    return out + [(*tread, []) for tread in tread_sequences(clip_dir, suffix, nodes)]


def add_gun_part_sequences(data, src_path: str) -> list:
    """Give a FNV weapon mesh one sequence per actor clip and view that animates its `##` nodes, named as the
    actor clip's part event (the stem, plus the first-person suffix). Returns the names added.

    The two views move a carried part differently (the Fat Man's round 55 units apart), and each view's
    weapon model plays its own. See: docs/commentary/asset_convert_falloutnv.md#gun-parts
    """
    if '/weapons/' not in src_path.replace('\\', '/').lower():
        return []
    added = []
    for root in data.roots:
        nodes = _part_nodes(root) if isinstance(root, NifFormat.NiNode) else {}
        parts = source_parts(src_path) if nodes else {}
        seqs = [s for folder, suffix in PART_VIEWS if nodes and (d := clip_dir_for(src_path, folder))
                for s in _view_sequences(d, suffix, nodes, parts)]
        if not seqs:
            continue
        targets = part_targets(root, parts, [state for *_, states in seqs for state in states])
        mgr, ctrl = _manager(root, nodes, targets)
        for name, clip, tracks, cycle, states in seqs:
            seq = part_sequence(name, clip, tracks, root, mgr, ctrl, cycle)
            add_states(seq, states, targets)
            mgr.num_controller_sequences += 1
            mgr.controller_sequences.update_size()
            mgr.controller_sequences[-1] = seq
            added.append(name)
    return added
