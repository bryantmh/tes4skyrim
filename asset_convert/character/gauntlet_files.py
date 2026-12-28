"""
Skyrim's own two-handed gauntlet models split into a left and a right file, as the game loads them.

A worn model's two weight files must split into halves of the same size, since
the game blends them point by point; its body-morph file follows the vertices
each half keeps. Whatever cannot be split without guessing is refused, and the
item then stays a pair.

See: docs/commentary/asset_convert_armor.md#split-skyrim-gauntlets
"""

import os
import struct
from typing import NamedTuple

import numpy as np

from asset_convert.character.body_slots import hand_shapes, keep_hand, piece_ids
from asset_convert.character.ground_halves import pair_layout, write_ground_halves
from asset_convert.character.skyrim_overrides import SBP_33_HANDS, SBP_59_RIGHT_HAND
from asset_convert.character.wrap_mesh import NifFormat, block_name, read_nif
from asset_convert.collision.cms_builder import GAME_UNITS_PER_HAVOK
from asset_convert.nif.nifcore import NifError
from asset_convert.sources.source_view import read_source

#: What reading or rebuilding a broken or unusual model file raises; it is then left as it is.
UNREADABLE = (ArithmeticError, AttributeError, EOFError, LookupError, NifError, TypeError, ValueError, struct.error)
#: Extra data naming the body-morph file BodySlide wrote beside a model.
_MORPHS = b'BODYTRI'
#: What such a file starts with.
_MORPH_MAGIC = b'PIRT'
#: Bytes of one moved vertex in a morph file's position and UV sections, its index first.
_MOVED, _MOVED_UV = 8, 6


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------

class Job(NamedTuple):
    """One model to split: its loaded files by weight ('' for a model without weights) and where its halves go.

    `halves` are the (left, right) paths below the meshes folder `root`, weight and extension left out. `morphs` is
    the worn model's morph file or None; `worn` the worn model of a ground model, else None.
    """

    key: str
    sources: dict
    morphs: object
    halves: tuple
    root: str
    worn: object = None


def split_file(job: Job) -> tuple:
    """(the job's key, its result), None when it cannot be split.

    A worn model's result is its (left, right) lists of the shape numbers kept; a ground model's is (whether it split,
    its `pair_layout`).
    """
    try:
        return job.key, _split_ground(job) if job.worn else _split_worn(job)
    except UNREADABLE as exc:
        print(f'  {job.key}: could not be read ({exc!r:.80})')
        return job.key, None


def _split_ground(job: Job):
    """Split a ground model, or measure it whole when its hands cannot be told apart."""
    targets = [os.path.join(job.root, half + '.nif') for half in job.halves]
    ground = read_source(job.sources[''])
    done = write_ground_halves(ground, read_source(job.worn), targets, GAME_UNITS_PER_HAVOK)
    return done, pair_layout(ground, done and [read_source(target) for target in targets])


def _split_worn(job: Job):
    """Split a worn model's weight files, and its morph file with them; None unless their halves match in size."""
    sizes = kept = None
    for weight, source in sorted(job.sources.items()):
        raw = read_source(source)
        found = _half_sizes(read_nif(raw))
        if found is None or sizes not in (None, found):
            return None
        sizes = found
        kept = tuple(_write_half(job, weight, raw, right) for right in (False, True))
    return kept


def _half_sizes(data):
    """Per shape of `data`, the triangles and vertices of its left and right half; None when it cannot be split.

    Refused: a shape without skin, a piece reaching both hands, and a hand left empty.
    """
    shapes = hand_shapes(data)
    drawn = sum(isinstance(block, (NifFormat.NiTriShape, NifFormat.NiTriStrips))
                for root in data.roots for block in root.tree())
    halves = [[shape.tris[shape.parts == side] for side in (SBP_33_HANDS, SBP_59_RIGHT_HAND)] for shape in shapes]
    both = all(any(len(half[side]) for half in halves) for side in (0, 1))
    if drawn != len(shapes) or not both or not all(map(_pieces_whole, shapes)):
        return None
    return [[(len(tris), len(np.unique(tris))) for tris in half] for half in halves]


def _pieces_whole(shape) -> bool:
    """Whether every connected piece of a labeled shape lies on one hand."""
    piece = piece_ids(shape.arrays['verts'], shape.tris)[shape.tris[:, 0]]
    return all(len(np.unique(shape.parts[piece == p])) == 1 for p in np.unique(piece))


def _write_half(job: Job, weight: str, raw: bytes, right: bool) -> list:
    """Write one hand of one weight file, and of the morph file; the numbers of the shapes it keeps."""
    data, half = read_nif(raw), job.halves[right]
    side = SBP_59_RIGHT_HAND if right else SBP_33_HANDS
    shapes = hand_shapes(data)
    kept = [i for i, shape in enumerate(shapes) if (shape.parts == side).any()]
    rows = {block_name(shapes[i].shape): np.unique(shapes[i].tris[shapes[i].parts == side]) for i in kept}
    for extra in _morph_extras(data):
        extra.string_data = (half + '.tri' if job.morphs else '').encode('latin-1')
    _write(os.path.join(job.root, half + weight + '.nif'), keep_hand(data, shapes, right))
    if job.morphs:
        _write(os.path.join(job.root, half + '.tri'), half_morphs(read_source(job.morphs), rows))
    return kept


def _write(path: str, raw: bytes) -> None:
    """Write `raw` to `path`, making its folder."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as fh:
        fh.write(raw)


# ---------------------------------------------------------------------------
# Body morphs
# ---------------------------------------------------------------------------

def morph_path(source) -> str:
    """The meshes-relative morph file the model at `source` names, or ''."""
    raw = read_source(source)
    extras = _morph_extras(read_nif(raw)) if _MORPHS in raw else []
    return bytes(extras[0].string_data).decode('latin-1').strip('\0') if extras else ''


def _morph_extras(data) -> list:
    """The extra data blocks naming a morph file."""
    return [block for root in data.roots for block in root.tree()
            if isinstance(block, NifFormat.NiStringExtraData) and bytes(block.name).strip(b'\0') == _MORPHS]


def half_morphs(raw: bytes, rows: dict) -> bytes:
    """A morph file for one half: only the shapes in `rows` ({name: the vertices kept, in order}), renumbered to it.

    See: docs/commentary/asset_convert_armor.md#split-skyrim-gauntlets
    """
    if raw[:4] != _MORPH_MAGIC:
        raise ValueError('not a body-morph file')
    out, pos = [_MORPH_MAGIC], 4
    for stride in (_MOVED, _MOVED_UV):
        if pos < len(raw):
            section, pos = _half_section(raw, pos, rows, stride)
            out.append(section)
    return b''.join(out)


def _half_section(raw: bytes, pos: int, rows: dict, stride: int) -> tuple:
    """(one section of a morph file for the shapes in `rows`, the position after the section read)."""
    count, shapes = struct.unpack_from('<H', raw, pos)[0], []
    pos += 2
    for _ in range(count):
        start, name = pos, raw[pos + 1:pos + 1 + raw[pos]].decode('latin-1')
        pos += 3 + raw[pos]
        shape = [raw[start:pos]]
        for _ in range(struct.unpack_from('<H', raw, pos - 2)[0]):
            morph, pos = _half_morph(raw, pos, rows.get(name), stride)
            shape.append(morph)
        if name in rows:
            shapes.append(b''.join(shape))
    return struct.pack('<H', len(shapes)) + b''.join(shapes), pos


def _half_morph(raw: bytes, pos: int, kept, stride: int) -> tuple:
    """(one morph with its vertices renumbered to the `kept` ones, the position after it)."""
    head = pos + 1 + raw[pos] + 4
    count = struct.unpack_from('<H', raw, head)[0]
    end = head + 2 + count * stride
    if kept is None:
        return b'', end
    moved = np.frombuffer(raw, np.uint8, count * stride, head + 2).reshape(count, stride)
    index = moved[:, :2].copy().view('<u2').ravel()
    there = np.isin(index, kept)
    moved = moved[there].copy()
    moved[:, :2] = np.searchsorted(kept, index[there]).astype('<u2').view(np.uint8).reshape(-1, 2)
    return raw[pos:head] + struct.pack('<H', len(moved)) + moved.tobytes(), end
