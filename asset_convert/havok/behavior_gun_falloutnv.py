"""A FO3/FNV gun creature's GunFireState: TES4GunFire draws the held gun's class, attackRelease shoots it.

See: docs/commentary/asset_convert_falloutnv.md#creature-guns
"""
from asset_convert.havok.behavior_actions import modifier_generator, timed_triggers
from asset_convert.havok.behavior_clips import clip_state_name, gun_state_name
from asset_convert.havok.behavior_nodes import F_LOCAL, F_WILD
from asset_convert.havok.gun_vocabulary_falloutnv import (ATTACK_END_EVENT, DRAW_EVENTS, FIRE_EVENT, GUN_CLASS_VAR,
                                                         GUN_CLASSES, RELEASE_EVENT, RELEASED_EVENT, SHOT_EVENT,
                                                         SHOT_EXIT_EVENTS)


def _shot_clip(gb, cls, kf, hit_times):
    """One class's shot clip: `arrowRelease` at each hit key; at its end returnToDefault and the attack end that
    lets the runtime take the AI's next press.

    See: docs/commentary/asset_convert_falloutnv.md#creature-guns
    """
    state = gun_state_name(cls)
    triggers = timed_triggers(gb, [(t, SHOT_EVENT) for t in hit_times.get(state) or [0.0]], 'returnToDefault',
                              ATTACK_END_EVENT)
    return gb.clip(state, kf, False, triggers, anim=clip_state_name(kf)).ref


def _held_clip(gb, cls, kf, _hit_times):
    """One class's drawn pose: its shot clip held on its first frame."""
    return gb.clip(f'{gun_state_name(cls)}Drawn', kf, False, rate=0.0, anim=clip_state_name(kf)).ref


def _class_selector(gb, name, guns, hit_times, make):
    """A selector on iGunClass over `make`'s clip per class; a class without a clip plays the first one."""
    first = next(iter(guns))
    msg = gb.add('hkbManualSelectorGenerator')
    msg.param('variableBindingSet', gb.binding_set([('selectedGeneratorIndex', GUN_CLASS_VAR)]).ref)
    msg.param('userData', 0)
    msg.param('name', name)
    msg.param_array('generators', [make(gb, cls if cls in guns else first, guns.get(cls, guns[first]), hit_times)
                                   for cls in GUN_CLASSES])
    msg.param('selectedGeneratorIndex', 0)
    msg.param('currentGeneratorIndex', 0)
    return msg.ref


def build_gun(gb, clips, hit_times, attack_ml, state_id):
    """GunFireState and its TES4GunFire wildcard, or ([], []) for a creature without shot clips.

    The press draws and holds at bowDrawn; attackRelease shoots, as the Falmer bow chain does, so the attack
    state walks the engine's bow handshake and UseWeapon counts each shot.
    See: docs/commentary/asset_convert_falloutnv.md#creature-shot-attack-state
    """
    guns = clips.get('gun') or {}
    if not guns:
        return [], []
    states = [gb.state(0, 'Gun_DrawnState', _class_selector(gb, 'GunDrawn MSG', guns, hit_times, _held_clip),
                       enter_events=list(DRAW_EVENTS)),
              gb.state(1, 'Gun_ShotState', _class_selector(gb, 'GunFire MSG', guns, hit_times, _shot_clip),
                       enter_events=[RELEASED_EVENT])]
    wild = gb.trans_array([(gb.eid[RELEASE_EVENT], 1, F_WILD)])
    sm = gb.state_machine('GunFire_Behavior', states, start_id=0, wildcard_ref=wild.ref)
    mg = modifier_generator(gb, 'GunFire_MG', attack_ml.ref, sm.ref)
    state = gb.state(state_id, 'GunFireState', mg.ref, transitions=[(gb.eid['returnToDefault'], 0, F_LOCAL)],
                     exit_events=list(SHOT_EXIT_EVENTS), root=True)
    return [state], [(gb.eid[FIRE_EVENT], state_id, F_WILD)]
