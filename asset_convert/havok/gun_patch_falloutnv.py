"""Splice the gun machines into the SSE humanoid graphs and register them.

Reads the vanilla behavior/character packfiles (skyrim_assets), patches
them (humanoid_graph) with the gun_graph_falloutnv machines and writes each
file's changes as a CreatureRuntime behavior patch (behavior_patch), once for
the third-person project and once for `_1stperson` over its own clip set.
Every other humanoid graph keyed on a hand type gets the crossbow slot
copied for type 13, so no selector or machine is ever short of an entry.

Also returns the fragment entries that bind the new clip generators in the
vanilla DefaultMale/DefaultFemale/FirstPerson animation cache projects
(animation_data `animdata_append` / `animsetdata_append`).
See: docs/commentary/asset_convert_falloutnv.md#gun-graph
"""

import os

from asset_convert.havok.animation_data import crc_triple_lines
from asset_convert.havok.behavior_patch import patch_root
from asset_convert.havok.gun_graph_falloutnv import (
    CROSSBOW_ATTACK, ENGINE_RELOAD, ENTRY_VAR, FIRE_EVENT, GUN_EVENTS, GUN_VARIABLES,
    JAM_REQUEST, LOOP_SPEED_VAR, RELOAD_ALLOWED, RELOAD_REQUEST, RELOAD_SPEED_VAR, RELOAD_STATE, VANILLA_TYPES_ONLY, ZOOM_BLEND_VAR, GunClips,
    GunGraphBuilder,
    attack_machine, class_selector, equip_gen, loco_machine, pose_stems, ready_machine,
    unequip_gen)
from asset_convert.havok.gun_pair_falloutnv import single_stem
from asset_convert.havok.gun_vocabulary_falloutnv import ATTACK_ACTIONS, GUN_CLASSES
from asset_convert.havok.gun_moves_falloutnv import (SPRINT_SELECTORS,
                                                     jump_replacements,
                                                     sprint_selector)
from asset_convert.havok.humanoid_graph import (LAST_VANILLA_TYPE,
                                                TARGET_DIR, THIRD_PERSON,
                                                HumanoidGraph, load_vanilla,
                                                param_text)
from asset_convert.havok.humanoid_graph import register_clips as register_animations

#: The five graphs that get real gun nodes.
PATCHED = ('0_master', '1hm_behavior', 'weapequip', '1hm_locomotion',
           'sprintbehavior')
#: Every other humanoid graph that may key a slot on a hand type.
CLONED = ('mt_behavior', 'bashbehavior', 'blockbehavior',
          'staggerbehavior', 'magicbehavior', 'horsebehavior',
          'shout_behavior', 'idlebehavior', 'bow_direction_behavior',
          'crossbow_direction_behavior', 'magicmountedbehavior',
          'shoutmounted_behavior', 'magic_readied_direction_behavior')
#: Per view: graph subfolder, work-dir stem prefix, (character hkx, project txt) pairs, manifest section.
VIEWS = (('', '', THIRD_PERSON, 'clips'),
         ('_1stperson', '1st_',
          (('_1stperson\\characters\\firstperson.hkx', 'FirstPerson.txt'),),
          'first_person'))
#: The 1hm_locomotion selector of the sneak walk per hand type.
SNEAK_LOCO_SLOT = 'SneakWeap_DirectionMSG'
#: Vanilla's look-node pitch twist (angle PitchOffset, the engine's 0.75 of the look pitch).
LOOK_TWIST = 'LookNodeRotateModifierFixed'
#: BOOL the DLL sets while the player holds a Fallout gun: New Vegas's hand follow replaces that twist.
HAND_FOLLOW_ON = 'bTES4GunHandFollow'
#: REAL, degrees: the arm pitch New Vegas's hand follow gives, set by the DLL each frame.
HAND_PITCH = 'fTES4GunHandPitch'
#: The swap events the vanilla CrossBow set file lists (animationsetdata V3).
SET_SWAP_EVENTS = ('MagicWeap_ForceEquip', 'swimForceEquip', 'WeapEquip',
                   'WeapOutRightReplaceForceEquip')


# ---------------------------------------------------------------------------
# Per-file patches
# ---------------------------------------------------------------------------

def _prepare(g: HumanoidGraph, clips: GunClips) -> GunGraphBuilder:
    """Add the gun tables to a graph; a builder whose ids follow the file's."""
    for v in GUN_VARIABLES:
        g.add_variable(v)
    g.add_variable(ENTRY_VAR, RELOAD_STATE)
    g.add_variable(LOOP_SPEED_VAR, 1.0, 'REAL')
    g.add_variable(RELOAD_SPEED_VAR, 1.0, 'REAL')
    g.add_variable(ZOOM_BLEND_VAR, 0.0, 'REAL')
    parts = [e['part_event'] for e in clips.entries.values() if e.get('parts')]
    parts += [e for stem in clips.entries for e in clips.spin_parts(stem).values()]
    for e in (*GUN_EVENTS, *parts):
        if e not in g.events:
            g.add_event(e)
    return GunGraphBuilder(g.events, g.variables, g.next_id(), clips)


def _finish(g: HumanoidGraph, gb: GunGraphBuilder, top, replacements: dict,
            patch_dir: str, appends=()) -> list:
    """Splice `top` (None: nothing of the guns' own) and make `appends` (holder, ref, member), fill every
    hand-type slot, widen conditions, compile."""
    if top is None:
        replacements = {}
    else:
        g.splice(gb.render(top))
        for append in appends:
            g.add_generator(*append)
    g.extend_type_slots(gb.clips.hand_type, replacements)
    g.widen_type_conditions(LAST_VANILLA_TYPE, gb.clips.hand_type)
    g.write(patch_dir)
    return gb.generators


def _camera_on_upper(g: HumanoidGraph, gb: GunGraphBuilder, lower_bw, upper_bw) -> tuple:
    """(lower, upper) bone weights for the fire and reload clips: the vanilla
    pair, or in the first-person graph copies with the camera bone moved to
    the upper body, so the clips' camera kick reaches the view.
    See: docs/commentary/asset_convert_falloutnv.md#camera-kick
    """
    bone = gb.clips.camera_bone
    if bone is None:
        return lower_bw, upper_bw
    out = []
    for ref, weight in ((lower_bw, 0.0), (upper_bw, 1.0)):
        values = param_text(g.obj(ref), 'boneWeights').split()
        values += ['0.000000'] * (bone + 1 - len(values))
        values[bone] = f'{weight:.6f}'
        arr = gb.add('hkbBoneWeightArray')
        arr.param('variableBindingSet', 'null')
        arr.param_array('boneWeights', values)
        out.append(arr.ref)
    return tuple(out)


def _silent_weights(g: HumanoidGraph, gb: GunGraphBuilder, bw_ref) -> str:
    """An hkbBoneWeightArray of zeros covering vanilla `bw_ref`'s bones and the camera bone: a blend child
    that poses no bone."""
    count = len(param_text(g.obj(bw_ref), 'boneWeights').split())
    if gb.clips.camera_bone is not None:
        count = max(count, gb.clips.camera_bone + 1)
    arr = gb.add('hkbBoneWeightArray')
    arr.param('variableBindingSet', 'null')
    arr.param_array('boneWeights', ['0.000000'] * count)
    return arr.ref


def _look_twist(g: HumanoidGraph, gb: GunGraphBuilder, look, name, axis, angle_var):
    """A copy of vanilla's look twist about `axis`, its angle bound to `angle_var`."""
    t = gb.add('hkbTwistModifier')
    t.param('variableBindingSet', gb.binding_set([('enable', g.bound_variable(look, 'enable')),
                                                  ('twistAngle', angle_var)]).ref)
    t.param('userData', 1)
    t.param('name', name)
    t.param('enable', True)
    t.param('axisOfRotation', axis)
    t.param('twistAngle', '0.000000')
    for p in ('startBoneIndex', 'endBoneIndex', 'setAngleMethod', 'rotationAxisCoordinates', 'isAdditive'):
        t.param(p, param_text(look, p))
    return t


def _hand_follow(g: HumanoidGraph, gb: GunGraphBuilder, look) -> tuple:
    """New Vegas's first-person hand follow, beside vanilla's look twist: while HAND_FOLLOW_ON is set, one twist
    undoes vanilla's (its angle about the reversed axis) and one turns the look node by HAND_PITCH. The
    (list, ref, member) append that hooks it under vanilla's modifier list, made once spliced.
    See: docs/commentary/asset_convert_falloutnv.md#hand-follow
    """
    axis = param_text(look, 'axisOfRotation').strip('()').split()
    reverse = '(%s %s)' % (' '.join(f'{-float(v):.6f}' for v in axis[:3]), axis[3])
    undo = _look_twist(g, gb, look, 'TES4GunHandUndo', reverse, g.bound_variable(look, 'twistAngle'))
    follow = _look_twist(g, gb, look, 'TES4GunHandFollow', param_text(look, 'axisOfRotation'), HAND_PITCH)
    ml = gb.add('hkbModifierList')
    ml.param('variableBindingSet', gb.binding_set([('enable', HAND_FOLLOW_ON)]).ref)
    ml.param('userData', 1)
    ml.param('name', 'TES4GunHandFollow_ML')
    ml.param('enable', False)
    ml.param_array('modifiers', [undo.ref, follow.ref])
    holder = next(m for m in g.of_class('hkbModifierList') if g.ref(look) in g.ref_list(m, 'modifiers'))
    return holder, ml.ref, 'modifiers'


def patch_1hm(g: HumanoidGraph, clips: GunClips, patch_dir: str) -> list:
    """The readied slot and the attack state, entered on FalloutRuntime's
    TES4GunFire: the engine's own attack actions are swallowed for a gun
    holder, so nothing of the crossbow's attack path reaches the graph.
    See: docs/commentary/tes_runtime_guns.md#own-the-click
    """
    gb = _prepare(g, clips)
    blend = g.find('CrossBow_AttackUpperLowerBody3rdPBlend')
    lower_bw, upper_bw = [param_text(g.obj(c), 'boneWeights')
                          for c in g.ref_list(blend, 'children')]
    ready = class_selector(gb, 'TES4Gun_Ready_MSG',
                           lambda c: ready_machine(gb, c, lower_bw, upper_bw))
    fire_bw = _camera_on_upper(g, gb, lower_bw, upper_bw)
    gb.silent_weights = _silent_weights(g, gb, upper_bw)
    attack = class_selector(
        gb, 'TES4Gun_Attack_MSG',
        lambda c: attack_machine(gb, c, *fire_bw), per_hand=True)
    reload = class_selector(
        gb, 'TES4Gun_ReloadEntry_MSG',
        lambda c: attack_machine(gb, c, *fire_bw, True), per_hand=True)
    blends = attack_blends(gb, f'iRightHandType == {clips.hand_type}')
    g.splice(gb.render(ready))
    _gun_root_states(g, clips, attack.ref, reload.ref, blends)
    g.extend_type_slots(clips.hand_type,
                        {'1HM_Readied_BehaviorGraph': ready.ref})
    g.widen_type_conditions(LAST_VANILLA_TYPE, clips.hand_type)
    g.write(patch_dir)
    return gb.generators


def attack_blends(gb: GunGraphBuilder, gun: str) -> list:
    """(transition effect ref, condition, priority) of the attack's entry for every blend length FNV keys from the
    aim into an attack: the commonest for any gun (`gun`), each other one for the class and attack pairs keying it.
    See: docs/commentary/tes_runtime_guns.md#shot-pose
    """
    by_length = {}
    for cls in gb.clips.present_classes():
        aim = [s for s in pose_stems(gb.clips, cls) or () if s]
        for action in gb.clips.attacks_of(cls):
            effect = gb.crossfade(aim, [gb.clips.timing_stem(cls, action)])
            by_length.setdefault(effect.ref, []).append(
                f'((iGunClass == {GUN_CLASSES.index(cls)}) && (iGunAttack == {ATTACK_ACTIONS.index(action)}))')
    common = max(by_length, key=lambda ref: len(by_length[ref]))
    return [(ref, gun if ref == common else f'({gun}) && ({" || ".join(pairs)})', 1 if ref == common else 2)
            for ref, pairs in by_length.items()]


def _gun_root_states(g: HumanoidGraph, clips: GunClips, attack_ref: str, reload_ref: str, blends: list):
    """Two root states: the attack entered on TES4GunFire with `blends` (attack_blends), and the
    same machine started at Reload, entered on the reload request and on
    the engine's own reloadStart (ammo equipped) while the magazine is not
    full, or at Jam on a jammed trigger pull; both leave on TES4GunAttackEnd. The vanilla crossbow transitions
    on reloadStart and crossbowAttackStart are gated to the vanilla hand types,
    so a second gun hand type finds them gated already.
    See: docs/commentary/tes_runtime_guns.md#bash-and-reload-events
    """
    root = g.find('1HM_Behavior', 'hkbStateMachine')
    attack, reload = [int(param_text(g.obj(g.add_state(root, None, name, ref)), 'stateId'))
                      for name, ref in ((f'{clips.state_prefix}_AttackState', attack_ref),
                                        (f'{clips.state_prefix}_ReloadState', reload_ref))]
    for s in (attack, reload):
        g.add_transition(g.state_of(root, s), 'TES4GunAttackEnd', 0)
    gun = f'iRightHandType == {clips.hand_type}'
    for event in (ENGINE_RELOAD, CROSSBOW_ATTACK):
        g.gate_transitions(event, VANILLA_TYPES_ONLY)
    reload_cond = f'({gun}) && ({RELOAD_ALLOWED})'
    for entry in (0, 1, 2):
        for effect, cond, priority in blends:
            g.add_transition(g.state_of(root, entry), FIRE_EVENT, attack,
                             condition=cond, priority=priority, first=True, effect=effect)
        for event, to, cond in ((RELOAD_REQUEST, reload, reload_cond),
                                (ENGINE_RELOAD, reload, reload_cond),
                                (JAM_REQUEST, reload, gun)):
            g.add_transition(g.state_of(root, entry), event, to,
                             condition=cond, priority=1, first=True)


def patch_weapequip(g: HumanoidGraph, clips: GunClips, patch_dir: str) -> list:
    """Every equip selector keyed on the right hand gets the gun draw clip."""
    gb = _prepare(g, clips)
    equip = class_selector(gb, 'TES4Gun_Equip_MSG', lambda c: equip_gen(gb, c))
    names = [param_text(el, 'name') for el, kind in g.hand_type_slots()
             if kind == 'msg' and 'equip' in param_text(el, 'name').lower()
             and g.bound_variable(el, 'selectedGeneratorIndex') == 'iRightHandType']
    return _finish(g, gb, equip, {n: equip.ref for n in names}, patch_dir)


def patch_master(g: HumanoidGraph, clips: GunClips, patch_dir: str) -> list:
    """The sheathe slot and the six jump selectors of 0_master; everything
    else keyed on a type copies; in first person, New Vegas's hand follow."""
    look_twist = g.find(LOOK_TWIST, 'hkbTwistModifier') if clips.camera_bone is not None else None
    if look_twist is not None:
        g.add_variable(HAND_FOLLOW_ON, 0, 'BOOL')
        g.add_variable(HAND_PITCH, 0.0, 'REAL')
    gb = _prepare(g, clips)
    appends = [] if look_twist is None else [_hand_follow(g, gb, look_twist)]
    unequip = class_selector(gb, 'TES4Gun_Unequip_MSG',
                             lambda c: unequip_gen(gb, c))
    replacements = {'WeapUnequipTypeBehavior': unequip.ref}
    replacements.update(jump_replacements(g, gb))
    return _finish(g, gb, unequip, replacements, patch_dir, appends)


def patch_sprint(g: HumanoidGraph, clips: GunClips, patch_dir: str) -> list:
    """Both sprint side selectors play the class' run clip."""
    gb = _prepare(g, clips)
    sprint = sprint_selector(gb, g.vanilla_slot(SPRINT_SELECTORS[0]))
    return _finish(g, gb, sprint, {n: sprint and sprint.ref for n in SPRINT_SELECTORS},
                   patch_dir)


def patch_locomotion(g: HumanoidGraph, clips: GunClips, patch_dir: str) -> list:
    """The drawn-gun direction blend as the type-13 locomotion state and its
    sneak set as the type-13 sneak walk; a class without gaits keeps the
    vanilla slot.
    See: docs/commentary/asset_convert_falloutnv.md#sneak-layers
    """
    gb = _prepare(g, clips)
    out = {}
    for slot, prefix in (('Melee_Direction_Behavior', ''), (SNEAK_LOCO_SLOT, 'sneak')):
        gen = class_selector(gb, f'TES4Gun_{prefix}Loco_MSG', lambda c, p=prefix: loco_machine(gb, c, p),
                             g.vanilla_slot(slot))
        if gen is not None:
            out[slot] = gen
    return _finish(g, gb, next(iter(out.values()), None), {n: gen.ref for n, gen in out.items()},
                   patch_dir)


def clone_slots(g: HumanoidGraph, clips: GunClips, patch_dir: str) -> bool:
    """Copy the last vanilla type's slots for the clips' hand type; False when untouched."""
    if not g.hand_type_slots():
        return False
    g.extend_type_slots(clips.hand_type, {})
    g.widen_type_conditions(LAST_VANILLA_TYPE, clips.hand_type)
    g.write(patch_dir)
    return True


# ---------------------------------------------------------------------------
# Driver
# ---------------------------------------------------------------------------

_PATCHERS = {'0_master': patch_master, '1hm_behavior': patch_1hm,
             'weapequip': patch_weapequip, '1hm_locomotion': patch_locomotion,
             'sprintbehavior': patch_sprint}


def _behaviors_dir(view) -> str:
    """The view's behaviors folder under the humanoid project."""
    return f'{view[0]}\\behaviors' if view[0] else 'behaviors'


def vanilla_targets() -> list:
    """Every humanoid file (under meshes\\) the gun patch may change, in both views."""
    out = []
    for view in VIEWS:
        out += [f'{TARGET_DIR}{_behaviors_dir(view)}\\{s}.hkx' for s in PATCHED + CLONED]
        out += [TARGET_DIR + rel for rel, _project in view[2]]
    return out


def patch_behaviors(clips: GunClips, patch_dir: str, work_dir: str,
                    view=VIEWS[0], log=print) -> list:
    """Patch one view's humanoid graphs; the clip generators created."""
    prefix, rel_dir = view[1], _behaviors_dir(view)
    generators = []
    for stem in PATCHED:
        g = load_vanilla(f'{rel_dir}\\{stem}.hkx', work_dir, prefix + stem)
        if g is None:
            raise FileNotFoundError(f'vanilla {rel_dir}\\{stem}.hkx is not '
                                    'available')
        g.claim = clips.claim
        generators += _PATCHERS[stem](g, clips, patch_dir)
    cloned = 0
    for stem in CLONED:
        g = load_vanilla(f'{rel_dir}\\{stem}.hkx', work_dir, prefix + stem)
        if g is not None:
            g.claim = clips.claim
        if g is not None and clone_slots(g, clips, patch_dir):
            cloned += 1
    log(f'  Gun graph: patched {len(PATCHED)} {rel_dir} files '
        f'({len(generators)} clip generators), {cloned} cloned')
    return generators


def _engine_events(generators: list) -> list:
    """`generators` without the events only the graph and FalloutRuntime know, which the engine never looks up.

    See: docs/commentary/asset_convert_falloutnv.md#pair-lines
    """
    own = {g['name']: ('TES4Gun', single_stem(g['stem'])) for g in generators}
    return [{**g, 'events': [(t, e) for t, e in g['events'] if not e.startswith(own[g['name']])]}
            for g in generators]


def register_clips(clips: GunClips, generators: list, patch_dir: str,
                   work_dir: str, view=VIEWS[0]) -> dict:
    """Patch the view's character files to register the clips; the fragment appends."""
    animdata = register_animations(clips.entries, _engine_events(generators), patch_dir,
                                   work_dir, view[2], clips.claim)
    animsetdata = []
    for _rel, project in view[2]:
        stem = os.path.splitext(project)[0]
        animsetdata.append({'entry': f'{stem}Data\\{project}',
                            'set_file': clips.set_file,
                            'block': _set_block(clips, generators), 'claim': clips.claim})
    return {'animdata_append': animdata, 'animsetdata_append': animsetdata}


def _set_block(clips: GunClips, generators: list) -> list:
    """The V3 set file: the clips' hand type, the fire clips as the attack data."""
    fires = [g['name'] for g in generators if 'attack' in g['stem']]
    lines = ['V3', str(len(SET_SWAP_EVENTS)), *SET_SWAP_EVENTS, '3',
             'iLeftHandType', str(clips.hand_type), str(clips.hand_type),
             'iRightHandType', str(clips.hand_type), str(clips.hand_type),
             'iWantMountedWeaponAnims', '0', '0',
             '1', FIRE_EVENT, '0', str(len(fires)), *fires]
    lines += crc_triple_lines(clips.anim_dir, (e['file'] for e in clips.entries.values()))
    return lines


def build_gun_graphs(manifest: dict, out_meshes_dir: str, work_dir: str,
                     log=print) -> dict:
    """Patch both humanoid projects for the manifest's guns; fragment appends.

    Returns {} when the manifest has no clips.
    See: docs/commentary/asset_convert_falloutnv.md#first-person-rig
    """
    appends = {'animdata_append': [], 'animsetdata_append': []}
    patch_dir = patch_root(out_meshes_dir)
    for view in VIEWS:
        section = manifest if view[3] == 'clips' else manifest.get(view[3])
        if not section or not section.get('clips'):
            continue
        clips = GunClips(section)
        if not clips.present_classes():
            continue
        generators = patch_behaviors(clips, patch_dir, work_dir, view, log)
        got = register_clips(clips, generators, patch_dir, work_dir, view)
        for k in appends:
            appends[k] += got[k]
        log(f'  Gun graph: {len(generators)} {view[0] or "3rd-person"} clips '
            f'registered in {len(got["animdata_append"])} projects')
    return appends if appends['animdata_append'] else {}
