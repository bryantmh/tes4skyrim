"""The clips of a FO3/FNV gun creature's aim stance: the authored `<class>aim` pose laid over its idle.

See: docs/commentary/asset_convert_falloutnv.md#creature-aim-stance
"""

from copy import deepcopy

from asset_convert.havok.behavior_clips import clip_state_name
from asset_convert.havok.clip_retarget import lay_over
from asset_convert.havok.hkx_anim import merged_tracks


def stance_pose(idle, aim):
    """The idle with the aim's pose on every bone where the aim outranks it, without the idle's events."""
    pose = deepcopy(idle)
    pose.text_keys = []
    lay_over(pose, aim)
    return pose


def _walk_weights(aims: list, walk, bones: list) -> list:
    """Per skeleton bone, 1 where every aim outranks the walk's own track, else 0: the walk keeps the legs."""
    names = [b.name for b in bones]
    sources = {b.source: b.name for b in bones if b.source}
    below = merged_tracks(walk, names, sources)
    above = [merged_tracks(aim, names, sources) for aim in aims]
    return [float(all(n in a and (n not in below or a[n].priority > below[n].priority) for a in above))
            for n in names]


def settle_aims(clips: dict, decoded: dict, bones: list) -> None:
    """Drop each aim that did not decode, and add to `clips` the weights of the bones the aims keep on the walk.

    See: docs/commentary/asset_convert_falloutnv.md#creature-aim-stance
    """
    clips['gun_aim'] = {cls: kf for cls, kf in clips.get('gun_aim', {}).items() if clip_state_name(kf) in decoded}
    aims = [decoded[clip_state_name(kf)][0] for kf in clips['gun_aim'].values()]
    walk = decoded.get(clip_state_name(clips['locomotion'].get('MoveForward') or ''))
    clips['gun_aim_bones'] = _walk_weights(aims, walk[0], bones) if aims and walk else []
