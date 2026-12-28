"""Root states entered by single-play clips: interrupts, attacks, equips.

Split out of hkx_behavior.build_behavior_xml.  Everything here becomes a
state directly under the graph's root machine, entered by a wildcard on an
engine event and leaving on its clip's own end trigger.

Which weapon stance's attacks an actor may use is decided by its attack sets,
not here (`behavior_clips.attack_sets`).
See: docs/commentary/asset_convert_creature.md#attack-sets-gate-the-stance
"""

from asset_convert.havok.behavior_clips import (
    SINGLE_PLAY,
    SWIM_ATTACK_FIRST_ID,
    build_attack_events,
    clip_state_name,
    gesture_states,
    swim_attacks,
)
from asset_convert.havok.behavior_nodes import (
    F_GLOBAL,
    F_LOCAL,
    F_WILD,
    timed_triggers,
)


#: What an attack holds true while its clip plays. See: docs/commentary/asset_convert_creature.md#attack-pin
ATTACK_PINS = ('IsAttacking', 'bAllowRotation', 'bDisableHeadTrack', 'bAnimationDriven')


# ---------------------------------------------------------------------------
# The root-state accumulator
# ---------------------------------------------------------------------------

class RootStates:
    """Accumulates the root machine's states, wildcards and local entries.

    `next_id` is the next free state id; state 0 is always DefaultState, so
    ids start at 1.  `default_trans` holds the LOCAL transitions out of
    DefaultState (attacks), `wilds` the wildcard entries (everything else).
    """

    def __init__(self):
        """Start empty, with state 0 reserved for DefaultState."""
        self.states = []
        self.wilds = []
        self.default_trans = []
        self.next_id = 1

    def add(self, state, event=None, flags=F_WILD):
        """Append `state`, optionally entered by a wildcard on `event`."""
        self.states.append(state)
        if event is not None:
            self.wilds.append((event, self.next_id, flags))
        self.next_id += 1
        return self.next_id - 1

    def extend(self, states, wilds):
        """Append a builder's `(states, wildcards)` result."""
        self.states += states
        self.wilds += wilds
        self.next_id += len(states)


# ---------------------------------------------------------------------------
# Single-play interrupts
# ---------------------------------------------------------------------------

def add_interrupts(gb, root, clips, hit_times):
    """Recoil, stagger, death and the other SINGLE_PLAY interrupt states.

    A ragdoll-less creature's Death state deliberately keeps no enter/exit
    notify and no end trigger, exactly as vanilla builds a single-play state.
    See: docs/commentary/asset_convert_creature.md#ragdoll-less-creatures
    """
    eid = gb.eid
    for st, (_names, enter, stop_evt) in SINGLE_PLAY.items():
        if st not in clips['single']:
            continue
        end_evt = 'returnToDefault' if st != 'Death' else None
        clip = gb.clip(st, clips['single'][st], False,
                       gb.clip_triggers(hit_times.get(st, []), end_evt))
        if st != 'Death':
            clip = gb.holding(st, clip.ref, ['bAnimationDriven'])
        state = gb.state(root.next_id, f'{st}State', clip.ref,
                         exit_events=[stop_evt] if stop_evt else None)
        state_id = root.add(state, eid[enter],
                            F_WILD if st != 'Death' else F_GLOBAL)
        if st == 'Recoil':
            root.wilds.append((eid['recoilLargeStart'], state_id, F_WILD))


# ---------------------------------------------------------------------------
# Attacks
# ---------------------------------------------------------------------------

def _attack_generator(gb, st_name, kf, hit_times, attack_ml, end_evt):
    """One attack clip inside the IsAttacking modifier list; the wrapper's ref."""
    clip = gb.clip(st_name, kf, False, gb.clip_triggers(
        hit_times.get(st_name, []), end_evt))
    mg = gb.add('hkbModifierGenerator')
    mg.param('variableBindingSet', 'null')
    mg.param('userData', 1)
    mg.param('name', f'{st_name}_MG')
    mg.param('modifier', attack_ml.ref)
    mg.param('generator', clip.ref)
    return mg.ref


def swim_attack_states(gb, clips, hit_times, attack_ml):
    """An amphibian's swim attacks, as states of its swim sub-machine.

    Returns `(states, entries)`: one state per swim attack clip, and the
    local transition every swim gait state carries into it.  The clip's END
    fires `attackStop`, which leads back to the swim idle, as in vanilla's
    horker.  The state also sends `attackStop` on exit, as a land attack
    state does, so an attack cut short still clears.  Both are empty for a
    creature with no such clips, and nothing is built.
    See: docs/commentary/asset_convert_creature.md#swim-attacks
    """
    swim = set(swim_attacks(clips))
    states, entries = [], []
    for kf, evt in zip(clips['attacks'], build_attack_events(clips)):
        if kf not in swim:
            continue
        st_name = f'Attack_{clip_state_name(kf)}'
        state_id = SWIM_ATTACK_FIRST_ID + len(states)
        gen_ref = _attack_generator(gb, st_name, kf, hit_times, attack_ml,
                                    'attackStop')
        states.append(gb.state(
            state_id, f'{st_name}State', gen_ref,
            transitions=[(gb.eid['attackStop'], 0, F_LOCAL)],
            exit_events=['attackStop'], root=True))
        entries.append((gb.eid[evt], state_id, F_LOCAL, True))
    return states, entries


def attack_modifier_list(gb):
    """The IsActive modifier every attack state wraps its clip in.

    Built by the caller BEFORE any root state: packfile object order is the
    id contract, and this is where the inline code created it.

    While the state is active it drives IsAttacking=1 (the combat
    controller's in-progress flag), bAllowRotation=1 (target tracking during
    the swing), bDisableHeadTrack=1 and bAnimationDriven=1 (motion from the
    clip, not the commanded velocity).
    See: docs/commentary/asset_convert_creature.md#attack-pin
    """
    bind = gb.binding_set([(f'bIsActive{i}', v) for i, v in enumerate(ATTACK_PINS)])
    iso = gb.add('BSIsActiveModifier')
    iso.param('variableBindingSet', bind.ref)
    iso.param('userData', 2)
    iso.param('name', 'BSIsActiveModifier_IsAttacking')
    iso.param('enable', True)
    for i in range(5):
        iso.param(f'bIsActive{i}', False)
        iso.param(f'bInvertActive{i}', False)
    ml = gb.add('hkbModifierList')
    ml.param('variableBindingSet', 'null')
    ml.param('userData', 1)
    ml.param('name', 'AttackModifierList')
    ml.param('enable', True)
    ml.param_array('modifiers', [iso.ref])
    return ml


def add_attacks(gb, root, clips, hit_times, attack_ml):
    """One root state per land attack clip, entered from DefaultState by its own event.

    Every stance's attacks are siblings: the attack sets keep the engine from
    asking for one the held weapon has no use for.  `attack_ml` comes from
    `attack_modifier_list`, built before any root state so object ids stay stable.
    See: docs/commentary/asset_convert_creature.md#attack-sets-gate-the-stance
    """
    swim = set(swim_attacks(clips))
    for kf, evt in zip(clips['attacks'], build_attack_events(clips)):
        if kf in swim:
            continue
        st_name = f'Attack_{clip_state_name(kf)}'
        gen_ref = _attack_generator(gb, st_name, kf, hit_times, attack_ml,
                                    'returnToDefault')
        state_id = root.next_id
        root.add(gb.state(state_id, f'{st_name}State', gen_ref,
                          exit_events=['attackStop']))
        root.default_trans.append((gb.eid[evt], state_id, F_LOCAL))


# ---------------------------------------------------------------------------
# Equip and vocal idles
# ---------------------------------------------------------------------------

def add_equips(gb, root, clips, hit_times):
    """The equip and unequip states, one pair per weapon stance.

    The actor's draw, sheathe and force-equip idles enter them by event.  The
    stance and its reply, which moves the weapon, go out at the clip's Attach
    or Detach key, and again on exit: a cut-off clip still arms the actor, and
    a weapon whose model loaded late still reaches the hand.
    See: docs/commentary/asset_convert_creature.md#equip-clips
    """
    for stance, (eq, uneq) in sorted(clips.get('equip', {}).items()):
        for kind, kf, replies in (('equip', eq, ('combatStanceStart', 'weaponDraw')),
                                  ('unequip', uneq, ('combatStanceStop', 'weaponSheathe'))):
            if kf is None:
                continue
            st_name = f'{kind.capitalize()}_{stance}'
            moment = (hit_times.get(st_name) or [0.0])[0]
            triggers = timed_triggers(gb, [(moment, e) for e in replies], 'returnToDefault')
            clip = gb.holding(st_name, gb.clip(st_name, kf, False, triggers).ref, ['bAnimationDriven'])
            root.add(gb.state(root.next_id, f'{st_name}State', clip.ref,
                              transitions=[(gb.eid['returnToDefault'], 0,
                                            F_LOCAL)], exit_events=replies, root=True),
                     gb.eid[f'{kind}Start_{stance}'])


def add_gestures(gb, root, clips, hit_times):
    """One single-play state per gesture made while speaking.

    See: docs/commentary/asset_convert_creature.md#gestures
    """
    for name, kf in gesture_states(clips):
        clip = gb.clip(name, kf, False, gb.clip_triggers(hit_times.get(name, []), 'returnToDefault'))
        root.add(gb.state(root.next_id, f'{name}State', clip.ref, transitions=[(gb.eid['IdleStop'], 0, F_LOCAL)], root=True),
                 gb.eid[f'{name}Start'])


def add_vocal_idles(gb, root, clips, hit_times, vocal_states):
    """Single-play vocal idle states (CSDT Idle/Aware slots).

    See: docs/commentary/asset_convert_creature.md#idlestop-is-local
    """
    for st_name, evt, stem in (vocal_states or []):
        clip = gb.clip(st_name, clips['idle'], False, gb.clip_triggers(
            hit_times.get(st_name, []), 'returnToDefault'), anim=stem)
        root.add(gb.state(root.next_id, f'{st_name}State', clip.ref,
                          transitions=[(gb.eid['IdleStop'], 0, F_LOCAL)],
                          root=True),
                 gb.eid[evt])
