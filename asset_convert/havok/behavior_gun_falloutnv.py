"""A FO3/FNV gun creature's GunFireState: TES4GunFire draws the held gun's class, attackRelease shoots it.

See: docs/commentary/asset_convert_falloutnv.md#creature-guns
"""
from asset_convert.havok.behavior_actions import modifier_generator
from asset_convert.havok.behavior_clips import clip_state_name, gun_state_name
from asset_convert.havok.behavior_nodes import F_LOCAL, F_WILD, timed_triggers, weighted_switch
from asset_convert.havok.gun_vocabulary_falloutnv import (ATTACK_END_EVENT, DRAW_EVENTS, FIRE_EVENT, GUN_CLASS_VAR,
                                                         GUN_HAND_TYPE, SINGLE_CLASSES, RELEASE_EVENT, RELEASED_EVENT, SHOT_EVENT,
                                                         SHOT_EXIT_EVENTS, STANCE_VAR, aim_state, aim_stem)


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
    return gb.manual_selector(name, [make(gb, cls if cls in guns else first, guns.get(cls, guns[first]), hit_times)
                                     for cls in SINGLE_CLASSES], GUN_CLASS_VAR)


def _aim_clip(gb, cls, kf, _hit_times):
    """One class's aim stance, looping."""
    return gb.clip(aim_state(cls), kf, True, anim=aim_stem(cls)).ref


def aim_selector(gb, clips):
    """The held gun class's aim stance."""
    return _class_selector(gb, 'GunAim MSG', clips['gun_aim'], {}, _aim_clip)


def gun_stance(gb, clips, plain, aiming):
    """`plain` without a gun in combat, else `aiming` with the aim kept on the bones it outranks the walk on.

    See: docs/commentary/asset_convert_falloutnv.md#creature-aim-stance
    """
    if any(clips['gun_aim_bones']):
        weights = gb.add('hkbBoneWeightArray')
        weights.param('variableBindingSet', 'null')
        weights.param_array('boneWeights', [f'{w:.6f}' for w in clips['gun_aim_bones']])
        aiming = weighted_switch(gb, 'GunAim_BoneSwitch', aiming.ref, aim_selector(gb, clips).ref, weights.ref)
    return gb.manual_selector('GunStance MSG', [plain.ref, aiming.ref], STANCE_VAR)


def stance_modifier(gb, clips):
    """The modifier that keeps STANCE_VAR true to the hand type and the combat stance; None without an aim."""
    if not clips.get('gun_aim'):
        return None
    held = f'(iRightHandType == {GUN_HAND_TYPE}) &amp;&amp; (iCombatStance == 1)'
    eem = gb.add('hkbEvaluateExpressionModifier')
    eem.param('variableBindingSet', 'null')
    eem.param('userData', 2)
    eem.param('name', 'GunStance_EEM')
    eem.param('enable', True)
    eem.param('expressions', gb.expression_array([(f'{STANCE_VAR} = cond(({held}), 1, 0)',
                                                   'EVENT_MODE_SEND_ONCE')]).ref)
    return eem


def build_gun(gb, clips, hit_times, attack_ml, state_id):
    """GunFireState and its TES4GunFire wildcard, or ([], []) for a creature without shot clips.

    The press draws and holds at bowDrawn; attackRelease shoots, as the Falmer bow chain does, so the attack
    state walks the engine's bow handshake and UseWeapon counts each shot.
    See: docs/commentary/asset_convert_falloutnv.md#creature-shot-attack-state
    """
    guns = clips.get('gun') or {}
    if not guns:
        return [], []
    states = [gb.state(0, 'Gun_DrawnState', _class_selector(gb, 'GunDrawn MSG', guns, hit_times, _held_clip).ref,
                       enter_events=list(DRAW_EVENTS)),
              gb.state(1, 'Gun_ShotState', _class_selector(gb, 'GunFire MSG', guns, hit_times, _shot_clip).ref,
                       enter_events=[RELEASED_EVENT])]
    wild = gb.trans_array([(gb.eid[RELEASE_EVENT], 1, F_WILD)])
    sm = gb.state_machine('GunFire_Behavior', states, start_id=0, wildcard_ref=wild.ref)
    mg = modifier_generator(gb, 'GunFire_MG', attack_ml.ref, sm.ref)
    state = gb.state(state_id, 'GunFireState', mg.ref, transitions=[(gb.eid['returnToDefault'], 0, F_LOCAL)],
                     exit_events=list(SHOT_EXIT_EVENTS), root=True)
    return [state], [(gb.eid[FIRE_EVENT], state_id, F_WILD)]
