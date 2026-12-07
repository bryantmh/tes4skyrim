"""A FO3/FNV gun creature's GunFireState: TES4GunFire plays the shot clip of the held gun's class.

See: docs/commentary/asset_convert_falloutnv.md#creature-guns
"""
from asset_convert.havok.behavior_actions import modifier_generator, timed_triggers
from asset_convert.havok.behavior_clips import clip_state_name, gun_state_name
from asset_convert.havok.behavior_nodes import F_LOCAL, F_WILD
from asset_convert.havok.gun_vocabulary_falloutnv import (ATTACK_END_EVENT, FIRE_EVENT, GUN_CLASS_VAR, GUN_CLASSES,
                                                         SHOT_ENTER_EVENTS, SHOT_EVENT, SHOT_EXIT_EVENTS)


def _shot_clip(gb, cls, kf, hit_times):
    """One class's shot clip: `arrowRelease` at each hit key; at its end returnToDefault and the attack end that
    lets the runtime take the AI's next press.

    See: docs/commentary/asset_convert_falloutnv.md#creature-guns
    """
    state = gun_state_name(cls)
    triggers = timed_triggers(gb, [(t, SHOT_EVENT) for t in hit_times.get(state) or [0.0]], 'returnToDefault',
                              ATTACK_END_EVENT)
    return gb.clip(state, kf, False, triggers, anim=clip_state_name(kf)).ref


def build_gun(gb, clips, hit_times, attack_ml, state_id):
    """GunFireState and its TES4GunFire wildcard, or ([], []) for a creature without shot clips.

    A class the creature has no clip for plays its first shot clip. Entering and leaving it walks the engine's
    bow handshake, so the attack state reports each shot (UseWeapon counts them).
    See: docs/commentary/asset_convert_falloutnv.md#creature-shot-attack-state
    """
    guns = clips.get('gun') or {}
    if not guns:
        return [], []
    first = next(iter(guns))
    msg = gb.add('hkbManualSelectorGenerator')
    msg.param('variableBindingSet', gb.binding_set([('selectedGeneratorIndex', GUN_CLASS_VAR)]).ref)
    msg.param('userData', 0)
    msg.param('name', 'GunFire MSG')
    msg.param_array('generators', [_shot_clip(gb, cls if cls in guns else first, guns.get(cls, guns[first]),
                                              hit_times) for cls in GUN_CLASSES])
    msg.param('selectedGeneratorIndex', 0)
    msg.param('currentGeneratorIndex', 0)
    mg = modifier_generator(gb, 'GunFire_MG', attack_ml.ref, msg.ref)
    state = gb.state(state_id, 'GunFireState', mg.ref,
                     transitions=[(gb.eid['returnToDefault'], 0, F_LOCAL)],
                     enter_events=list(SHOT_ENTER_EVENTS), exit_events=list(SHOT_EXIT_EVENTS), root=True)
    return [state], [(gb.eid[FIRE_EVENT], state_id, F_WILD)]
