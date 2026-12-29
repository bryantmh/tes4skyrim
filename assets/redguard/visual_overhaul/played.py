"""The motions of the props whose scripts play Redguard's animation groups, read from the game's own frames."""
from functools import lru_cache
import json

import numpy as np

from asset_convert.nif.rigged import Motion, Rig
from overhaul_build import ROOT
from tes4_export.redguard_groups import FRAME_RATE, clips
from tes4_export.redguard_library import RedguardLibrary
from tes4_export.redguard_media import open_redguard
from tes4_export.redguard_scene import to_skyrim_dir


@lru_cache(None)
def library():
    """The Redguard install the converter reads."""
    config = json.loads((ROOT / "conversion_config.json").read_text("utf-8"))
    return RedguardLibrary(open_redguard(config["redguardSource"]))


@lru_cache(None)
def frames(scene, body):
    """(frames, points, 3) of a model with its rest pose first, in Skyrim's axes."""
    model = library().model(scene, body)
    return np.array([[to_skyrim_dir(v) for v in pose] for pose in [model.vertices, *model.frames]])


def motions(scene, script, pose):
    """{clip: Motion} of a script's clips; `pose(frame numbers)` gives the (turns, moves) of the rig in those frames."""
    out = {}
    for name, clip in clips(library(), scene, script).items():
        shown = list(clip.frames) + ([clip.frames[0]] if clip.loops else [])
        turns, moves = pose(np.array(shown))
        out[name] = Motion(turns, np.arange(len(shown)) / FRAME_RATE, clip.loops, moves)
    return out


def pulled(scene, script, pivots, weigh, ways):
    """The Rig of a prop whose clips only shift its bones: `ways` {bone: its (frames, 3) places, the rest pose first}."""
    def pose(shown):
        """The bones' turns (none) and their shifts from the rest pose."""
        still = np.tile((1.0, 0, 0, 0), (len(shown), 1))
        return dict.fromkeys(ways, still), {bone: way[shown] - way[0] for bone, way in ways.items()}

    return Rig(pivots, dict.fromkeys(pivots, ""), weigh, clips=motions(scene, script, pose))


def nearest_shares(points, corners):
    """((points, 3) shares of the corners, triangle index) of the place nearest each point on any of the (n, 3, 3) `corners`."""
    a, b, c = corners[:, 0], corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]
    off = points[:, None] - a[None]
    bb, bc, cc = (b * b).sum(1), (b * c).sum(1), (c * c).sum(1)
    pb, pc, size = (off * b).sum(2), (off * c).sum(2), np.maximum(bb * cc - bc * bc, 1e-9)
    second, third = (cc * pb - bc * pc) / size, (bb * pc - bc * pb) / size
    held = np.clip(np.stack([1 - second - third, second, third], -1), 0, None)
    held /= held.sum(-1, keepdims=True)
    away = np.linalg.norm(np.einsum("ptk,tkx->ptx", held, corners) - points[:, None], axis=2)
    near = away.argmin(1)
    return held[np.arange(len(points)), near], near


def fitted(first, then):
    """((frames, 3, 3) turns, (frames, 3) shifts) carrying the points `first` onto each frame of `then`, rigidly."""
    middle, middles = first.mean(0), then.mean(1)
    u, _, v = np.linalg.svd(np.einsum("ni,fnj->fij", first - middle, then - middles[:, None]))
    flip = np.ones((len(then), 3))
    flip[:, 2] = np.sign(np.linalg.det(u) * np.linalg.det(v))
    turn = np.einsum("fji,fj,fkj->fik", v, flip, u)
    return turn, middles - turn @ middle


def as_quaternions(turns):
    """(frames, 4) w, x, y, z of (frames, 3, 3) turns."""
    out = np.empty((len(turns), 4))
    for i, m in enumerate(turns):
        four = np.array([1 + m[0, 0] + m[1, 1] + m[2, 2], 1 + m[0, 0] - m[1, 1] - m[2, 2],
                         1 - m[0, 0] + m[1, 1] - m[2, 2], 1 - m[0, 0] - m[1, 1] + m[2, 2]])
        rows = np.array([[four[0], m[2, 1] - m[1, 2], m[0, 2] - m[2, 0], m[1, 0] - m[0, 1]],
                         [m[2, 1] - m[1, 2], four[1], m[1, 0] + m[0, 1], m[0, 2] + m[2, 0]],
                         [m[0, 2] - m[2, 0], m[1, 0] + m[0, 1], four[2], m[2, 1] + m[1, 2]],
                         [m[1, 0] - m[0, 1], m[0, 2] + m[2, 0], m[2, 1] + m[1, 2], four[3]]])
        best = rows[four.argmax()]
        out[i] = best / np.linalg.norm(best)
    return out
