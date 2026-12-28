"""The motions of the props whose scripts play Redguard's animation groups, read from the game's own frames."""
from functools import lru_cache
import json

import numpy as np

from asset_convert.nif.rigged import Motion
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
