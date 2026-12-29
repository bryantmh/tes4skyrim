"""The FO3/FNV gun state machines, as nodes for the SSE humanoid graphs.

A gun is hand type 13 (FalloutRuntime writes it for a WEAP carried in a gun
sidecar; the vanilla types stop at 12, the crossbow). Every machine here is
keyed on the graph variables the DLL sets beside it: `iGunClass` (index into
GUN_CLASSES), `iGunReload` (reload letter index), `iGunAttack` (index into
ATTACK_ACTIONS), `iGunClipSize` and `iGunAuto`. Firing goes through the
engine's own ranged-weapon events (arrowAttach, bowDrawn, BowRelease,
arrowRelease, attackStop), so the shot, the ammo and the projectile are the
engine's; FalloutRuntime counts the magazine into `iGunShots` (a shot adds one,
the reload clip's end resets it), so the graph only reads it.

Machines:
  ready(c)   idle/turn/locomotion while the gun is drawn (1HM_Readied slot)
  attack(c)  fire -> reload/done, upper body over the drawn locomotion
  loco(c)    direction blend of the class' walk/run clips (1HM_Locomotion)
  equip(c) / unequip(c)  the draw and sheathe clips (WeapEquip, 0_master)
See: docs/commentary/asset_convert_falloutnv.md#gun-graph
"""

import math

from asset_convert.havok.behavior_nodes import (F_LOCAL, F_WILD, GraphBuilder,
                                                TRIGGER_TMPL)
from asset_convert.game_paths import current_namespace
from asset_convert.havok.gun_vocabulary_falloutnv import (ATTACK_ACTIONS,
                                                          FIRE_EVENT,
                                                          GUN_HAND_TYPE,
                                                          SHOT_EVENT,
                                                          GUN_CLASSES,
                                                          GUN_SET_PRECEDENCE,
                                                          LOOP_ACTION, PAIR_BOTH, PAIR_LEFT, PAIR_RIGHT,
                                                          RELOAD_LETTERS,
                                                          SPIN_ACTIONS,
                                                          SPIN_PART_PHASES,
                                                          spin_part_event)

#: What keeps every gun hand type (13 and up) off a vanilla crossbow transition.
VANILLA_TYPES_ONLY = f'iRightHandType < {GUN_HAND_TYPE}'

#: INT variable: the Direction band (eighths clockwise from forward) the gait machine plays.
DIRECTION_BAND_VAR = 'iTES4GunDirBand'
#: Variables the DLL sets per equipped gun, plus the graph's own counters.
GUN_VARIABLES = ('iGunClass', 'iGunReload', 'iGunAttack', 'iGunClipSize',
                 'iGunAuto', 'iGunShots', 'iGunZoom', 'iGunJam', DIRECTION_BAND_VAR)
#: Keyboard movement steps Direction in eighths; one gait state per eighth.
DIRECTION_BANDS = 8
#: Raised as Direction enters band k.
DIRECTION_BAND_EVENTS = tuple(f'TES4GunDir{k}' for k in range(DIRECTION_BANDS))
#: FNV's fAnimationDefaultBlend (FalloutNV.exe 1.4.0.525, no ini or master overrides it).
DEFAULT_BLEND_SECONDS = 0.2
#: The zoom selector FalloutRuntime writes (0 hip, 1 iron sights) for the attack clips.
ZOOM_VAR = 'iGunZoom'
#: REAL variable: the zoom blend FalloutRuntime ramps (0 hip .. 1 iron); every aim pose crossfades on it.
ZOOM_BLEND_VAR = 'fGunZoom'
#: hkbBlenderGenerator flags: sync + parametric, what every vanilla parametric blend carries.
PARAMETRIC_BLEND = 17
#: REAL variable: the automatic loop clip's playbackSpeed, weaponSpeedMult x loop duration.
LOOP_SPEED_VAR = 'fGunLoopSpeed'
#: REAL variable: the reload clips' playbackSpeed, from the shooter's Agility.
RELOAD_SPEED_VAR = 'fGunReloadSpeed'
#: Events the gun clips raise for their own machines.
GUN_EVENTS = ('TES4GunFireEnd', 'TES4GunReloadStart', 'TES4GunReloadEnd',
              'TES4GunAttackEnd', 'TES4GunReloadRequest', 'reloadStart',
              'TES4GunJam', 'TES4GunJamEnd', 'TES4GunFire', 'TES4GunAttach', 'TES4GunEject', 'TES4GunSpinFire', 'TES4GunLoopEnd', 'TES4GunSpinPass',
              *DIRECTION_BAND_EVENTS)
#: A throw clip's Attach key: the next grenade is in hand, so FalloutRuntime shows the weapon again.
ATTACH_EVENT = 'TES4GunAttach'
#: An attack clip's Eject key, or its shot without one: the runtime throws the gun's shell casing.
EJECT_EVENT = 'TES4GunEject'
#: The event FalloutRuntime sends for the reload key.
RELOAD_REQUEST = 'TES4GunReloadRequest'
#: INT variable: the state the reload entry starts at, RELOAD_STATE unless a trigger pull jams.
ENTRY_VAR = 'iGunEntry'
#: The event FalloutRuntime sends for a trigger pull that jams.
JAM_REQUEST = 'TES4GunJam'
#: FalloutRuntime's roll for the reload under way. See: docs/commentary/tes_runtime_guns.md#jams
JAM_AFTER_RELOAD = 'iGunJam == 1'
#: A reload only while the magazine is not full.
RELOAD_ALLOWED = 'iGunShots > 0'
#: The engine's own ammo-equipped event, which vanilla routes to the crossbow reload.
ENGINE_RELOAD = 'reloadStart'
#: The engine's crossbow attack event; a gun's root never takes it (FalloutRuntime owns the click).
CROSSBOW_ATTACK = 'crossbowAttackStart'
#: The vanilla attack-window pair bounding a re-attack transition, and its flags.
ATTACK_WINDOW = ('AttackWinStart', 'AttackWinEnd')
F_WINDOW = 'FLAG_DISABLE_CONDITION|FLAG_USE_INITIATE_INTERVAL'
F_WINDOW_COND = 'FLAG_USE_INITIATE_INTERVAL'

#: BSiStateTaggingGenerator value/priority of the ranged drawn stance (bow).
RANGED_ISTATE, RANGED_PRIORITY = 8, 4

_TRANS_C_TMPL = '''<hkobject>
\t<hkparam name="triggerInterval">
\t\t<hkobject>
\t\t\t<hkparam name="enterEventId">-1</hkparam>
\t\t\t<hkparam name="exitEventId">-1</hkparam>
\t\t\t<hkparam name="enterTime">0.000000</hkparam>
\t\t\t<hkparam name="exitTime">0.000000</hkparam>
\t\t</hkobject>
\t</hkparam>
\t<hkparam name="initiateInterval">
\t\t<hkobject>
\t\t\t<hkparam name="enterEventId">{win_in}</hkparam>
\t\t\t<hkparam name="exitEventId">{win_out}</hkparam>
\t\t\t<hkparam name="enterTime">0.000000</hkparam>
\t\t\t<hkparam name="exitTime">0.000000</hkparam>
\t\t</hkobject>
\t</hkparam>
\t<hkparam name="transition">{effect}</hkparam>
\t<hkparam name="condition">{cond}</hkparam>
\t<hkparam name="eventId">{event_id}</hkparam>
\t<hkparam name="toStateId">{to_state}</hkparam>
\t<hkparam name="fromNestedStateId">0</hkparam>
\t<hkparam name="toNestedStateId">0</hkparam>
\t<hkparam name="priority">{priority}</hkparam>
\t<hkparam name="flags">{flags}</hkparam>
</hkobject>'''

_EXPR_ASSIGN_TMPL = ('<hkobject>\n'
                     '\t<hkparam name="expression">{expr}</hkparam>\n'
                     '\t<hkparam name="assignmentVariableIndex">{var}</hkparam>\n'
                     '\t<hkparam name="assignmentEventIndex">-1</hkparam>\n'
                     '\t<hkparam name="eventMode">EVENT_MODE_SEND_ONCE</hkparam>\n'
                     '</hkobject>')

# ---------------------------------------------------------------------------
# Clip lookup and the builder
# ---------------------------------------------------------------------------

def xesc(s: str) -> str:
    """Escape an expression for the packfile text."""
    return s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def clip_speed(entry: dict) -> float:
    """Root-motion speed of a locomotion clip in game units per second."""
    m = entry.get('motion') or {}
    tr = m.get('translations')
    if not tr or entry['duration'] <= 0:
        return 0.0
    x, y, z = tr[-1]
    return math.sqrt(x * x + y * y + z * z) / entry['duration']


class GunClips:
    """The gun manifest's clips, looked up by (prefix, class, action...)."""

    def __init__(self, manifest: dict):
        """Index the manifest's clips by stem and by classification."""
        self.entries = {c['stem']: c for c in manifest['clips']}
        self.anim_dir = manifest['anim_dir']
        self.classes = manifest['classes']
        self.camera_bone = manifest.get('camera_bone')
        self.hand_type = manifest.get('hand_type', GUN_HAND_TYPE)
        self.state_prefix = manifest.get('state_prefix', 'TES4Gun')
        self.set_file = manifest.get('set_file', 'TES4Guns.txt')
        self.claim = {'set': self.set_file,
                      'precedence': manifest.get('precedence',
                                                 GUN_SET_PRECEDENCE.get(current_namespace().lower(), 0))}
        self.by_key = {}
        for stem, c in self.classes.items():
            if stem in self.entries:
                self.by_key[self._key(c['prefix'], c['cls'], c['action'],
                                      c['letter'], c['start'], c['iron'],
                                      c['pitch'])] = stem

    @staticmethod
    def _key(prefix, cls, action, letter, start, iron, pitch):
        """The normalized lookup key of one classification."""
        return (prefix or '', cls, action, letter or '', bool(start),
                bool(iron), pitch or '')

    def find(self, cls, action, prefix='', letter=None, start=False,
             pitch=None, iron=False):
        """The stem of one clip, or None; a pair's left and both-hands classes borrow what they lack of its first."""
        own = self.by_key.get(self._key(prefix, cls, action, letter, start, iron, pitch))
        if own is None and cls in (PAIR_LEFT, PAIR_BOTH):
            return self.find(PAIR_RIGHT, action, prefix, letter, start, pitch, iron)
        return own

    def spin_parts(self, stem) -> dict:
        """{phase: part event} the spin clip `stem` raises after its wind-up's own ({} unless it moves gun
        parts and keys `Fire` and `Loop`); the weapon mesh holds a sequence of each name.
        See: docs/commentary/asset_convert_falloutnv.md#spin-attacks
        """
        entry, keys = self.entries[stem], self.entries[stem].get('keys', {})
        spin = self.classes.get(stem, {}).get('action') in SPIN_ACTIONS
        if not entry.get('parts') or not spin or not {'fire', 'loop'} <= keys.keys():
            return {}
        return {phase: spin_part_event(entry['part_event'], phase) for phase in SPIN_PART_PHASES}

    def present_classes(self) -> list:
        """The classes with an attack clip, in GUN_CLASSES order."""
        have = {c['cls'] for c in self.classes.values()}
        return [c for c in GUN_CLASSES if c in have and self.attacks_of(c)]

    def timing_stem(self, cls, action, iron=False, prefix=''):
        """The clip an attack's triggers are timed on: its level clip, else
        its down clip when both pitched clips exist (the pitch blend's
        midpoint is the level pose), else None."""
        level = self.find(cls, action, prefix, iron=iron)
        down = self.find(cls, action, prefix, pitch='down', iron=iron)
        up = self.find(cls, action, prefix, pitch='up', iron=iron)
        return level or (down if up else None)

    def attacks_of(self, cls) -> list:
        """The attack actions the class can play (level or both pitches)."""
        return [a for a in ATTACK_ACTIONS if self.timing_stem(cls, a)]

    def reloads_of(self, cls) -> list:
        """The reload letters the class has a clip for."""
        return [x for x in RELOAD_LETTERS if self.find(cls, 'reload', letter=x)]


class GunGraphBuilder(GraphBuilder):
    """GraphBuilder with the node kinds the humanoid graphs use.

    Every clip generator it creates is recorded in `generators` (name, stem,
    absolute trigger times) for the animationdata registration.
    """

    def __init__(self, events, variables, first_id, clips: GunClips):
        """Index the target file's event/variable names; ids from first_id."""
        super().__init__(events, [(n, 'INT32', 0) for n in variables],
                         first_id=first_id)
        self.clips = clips
        self.generators = []
        self._names = set()
        self._sync_fx = None
        self._crossfades = {}
        #: An all-zero hkbBoneWeightArray ref, set by the patch that knows the skeleton (timer_blend).
        self.silent_weights = None

    def _blend_effect(self):
        """The 0.3s blend, in the SSE enum spelling (HKX2E rejects the LE one)."""
        return self.blend_effect(
            'TES4GunBlend', 0.3,
            'SELF_TRANSITION_MODE_CONTINUE_IF_CYCLIC_BLEND_IF_ACYCLIC',
            'FLAG_IGNORE_FROM_WORLD_FROM_MODEL')

    def crossfade(self, from_stems, to_stems, sync=False):
        """FNV's crossfade between clip sets: the longest out-blend of `from_stems` and in-blend of `to_stems`,
        else fAnimationDefaultBlend; `sync` keeps the to-clips in step. One effect per length.

        See: docs/commentary/asset_convert_falloutnv.md#authored-blends
        """
        seconds = self.blend_seconds(from_stems, to_stems)
        key = (round(seconds, 4), sync)
        if key not in self._crossfades:
            self._crossfades[key] = self.blend_effect(
                f'TES4GunCrossfade{len(self._crossfades)}', seconds,
                'SELF_TRANSITION_MODE_CONTINUE_IF_CYCLIC_BLEND_IF_ACYCLIC',
                'FLAG_SYNC' if sync else 'FLAG_IGNORE_FROM_WORLD_FROM_MODEL')
        return self._crossfades[key]

    def blend_seconds(self, from_stems, to_stems) -> float:
        """The longest authored out-blend of `from_stems` and in-blend of `to_stems`, else the default."""
        times = [(self.clips.entries[s].get('blend') or {}).get(side)
                 for side, stems in (('out', from_stems), ('in', to_stems)) for s in stems]
        return max((t for t in times if t), default=DEFAULT_BLEND_SECONDS)

    def sync_effect(self):
        """Vanilla's DefaultSyncBlendTransition (`blendDefault` seconds, FLAG_SYNC), built once: the to-clip starts
        where the from-clip is, so a clip keeps playing across a stance switch."""
        if self._sync_fx is None:
            self._sync_fx = self.blend_effect('TES4GunSyncBlend', 0.0,
                                              'SELF_TRANSITION_MODE_CONTINUE_IF_CYCLIC_BLEND_IF_ACYCLIC', 'FLAG_SYNC')
            self._sync_fx.param('variableBindingSet', self.binding_set([('duration', 'blendDefault')]).ref)
        return self._sync_fx

    def unique(self, name: str) -> str:
        """A generator name no other clip in the project uses, under the clips' own prefix.

        The animation cache keys a project's clips by name, and two kinds of
        gun (New Vegas's, Morrowind's thrown) register clips in the same projects.
        See: docs/commentary/tes_runtime_guns.md#morrowind-thrown
        """
        if name.startswith('TES4Gun_'):
            name = f'{self.clips.state_prefix}_' + name[len('TES4Gun_'):]
        base, n = name, 1
        while name in self._names:
            n += 1
            name = f'{base}_{n}'
        self._names.add(name)
        return name

    def trig(self, items) -> str:
        """hkbClipTriggerArray from (time, event, relative_to_end) items."""
        if not items:
            return 'null'
        body = '\n'.join(TRIGGER_TMPL.format(
            time=t, event_id=self.eid[e], rel='true' if rel else 'false')
            for t, e, rel in items)
        ta = self.add('hkbClipTriggerArray')
        ta.param_raw('triggers', body, numelements=len(items))
        return ta.ref

    def clip(self, name, stem, looping, triggers_ref='null', rate=1.0,
             anim=None, triggers=(), speed_var=None, parts=True, crop=(0.0, 0.0)):
        """A clip generator playing manifest clip `stem`; `speed_var` binds
        its playbackSpeed to that graph variable. A clip that animates gun
        parts raises its `part_event` at frame 0, the weapon mesh's sequence,
        unless `parts` is off (a pose under a running clip that owns them);
        `crop` trims seconds off the clip's start and end.
        See: docs/commentary/asset_convert_falloutnv.md#gun-parts
        """
        entry = self.clips.entries[stem]
        name = self.unique(name)
        if parts and entry.get('parts'):
            triggers = [*triggers, (0.0, entry['part_event'], False)]
        if triggers:
            triggers_ref = self.trig(triggers)
        c = self.add('hkbClipGenerator')
        c.param('variableBindingSet',
                self.binding_set([('playbackSpeed', speed_var)]).ref
                if speed_var else 'null')
        c.param('userData', 0)
        c.param('name', name)
        c.param('animationName', entry['anim'])
        c.param('triggers', triggers_ref)
        c.param('cropStartAmountLocalTime', f'{crop[0]:.6f}')
        c.param('cropEndAmountLocalTime', f'{crop[1]:.6f}')
        c.param('startTime', '0.000000')
        c.param('playbackSpeed', f'{rate:.6f}')
        c.param('enforcedDuration', '0.000000')
        c.param('userControlledTimeFraction', '0.000000')
        c.param('animationBindingIndex', -1)
        c.param('mode', 'MODE_LOOPING' if looping else 'MODE_SINGLE_PLAY')
        c.param('flags', 0)
        dur = entry['duration']
        self.generators.append({
            'name': name, 'stem': stem, 'rate': rate,
            'events': [(max(0.0, dur - t) if rel else t, e)
                       for t, e, rel in triggers]})
        return c

    def msg(self, name, gens, var):
        """hkbManualSelectorGenerator bound to `var`."""
        bind = self.binding_set([('selectedGeneratorIndex', var)])
        m = self.add('hkbManualSelectorGenerator')
        m.param('variableBindingSet', bind.ref)
        m.param('userData', 0)
        m.param('name', name)
        m.param_array('generators', gens)
        m.param('selectedGeneratorIndex', 0)
        m.param('currentGeneratorIndex', 0)
        return m

    def bref(self, name, path):
        """hkbBehaviorReferenceGenerator to another behavior file."""
        b = self.add('hkbBehaviorReferenceGenerator')
        b.param('variableBindingSet', 'null')
        b.param('userData', 0)
        b.param('name', name)
        b.param('behaviorName', path)
        return b

    def istate(self, name, gen_ref, istate, prio):
        """BSiStateTaggingGenerator: the movement-type tag around `gen_ref`."""
        t = self.add('BSiStateTaggingGenerator')
        t.param('variableBindingSet', 'null')
        t.param('userData', 1)
        t.param('name', name)
        t.param('pDefaultGenerator', gen_ref)
        t.param('iStateToSetAs', istate)
        t.param('iPriority', prio)
        return t

    def eem_assign(self, name, items):
        """hkbEvaluateExpressionModifier assigning `expr` to `var` each frame."""
        arr = self.add('hkbExpressionDataArray')
        arr.param_raw('expressionsData', '\n'.join(
            _EXPR_ASSIGN_TMPL.format(expr=xesc(e), var=self.vidx[v])
            for e, v in items), numelements=len(items))
        eem = self.add('hkbEvaluateExpressionModifier')
        eem.param('variableBindingSet', 'null')
        eem.param('userData', 2)
        eem.param('name', name)
        eem.param('enable', True)
        eem.param('expressions', arr.ref)
        return eem

    def mod_gen(self, name, modifier_refs, gen_ref):
        """hkbModifierGenerator over a list of modifiers."""
        ml = self.add('hkbModifierList')
        ml.param('variableBindingSet', 'null')
        ml.param('userData', 1)
        ml.param('name', name + '_ML')
        ml.param('enable', True)
        ml.param_array('modifiers', modifier_refs)
        mg = self.add('hkbModifierGenerator')
        mg.param('variableBindingSet', 'null')
        mg.param('userData', 1)
        mg.param('name', name)
        mg.param('modifier', ml.ref)
        mg.param('generator', gen_ref)
        return mg

    def condition(self, expr):
        """An hkbExpressionCondition over `expr`; its ref."""
        c = self.add('hkbExpressionCondition')
        c.param('expression', xesc(expr))
        return c.ref

    def trans_c(self, items, instant=False, effect=None):
        """Transition array from (event, to_state, cond_expr, priority, flags
        [, window[, row effect]]); `window` names the (open, close) events of an initiate
        interval. `instant` drops the blend effect: one-frame switches; `effect` replaces it; a row's own
        effect overrides both.
        See: docs/commentary/asset_convert_falloutnv.md#fire-rate
        """
        rows = []
        for event, to, cond, prio, flags, *extra in items:
            win = extra[0] if extra else None
            own = extra[1] if len(extra) > 1 else None
            fx = own or (None if instant else effect or self.blend_fx)
            rows.append(_TRANS_C_TMPL.format(
                effect=fx.ref if fx else 'null',
                cond=self.condition(cond) if cond else 'null',
                event_id=self.eid[event], to_state=to, priority=prio,
                win_in=self.eid[win[0]] if win else -1,
                win_out=self.eid[win[1]] if win else -1,
                flags=flags or (F_LOCAL if not cond else '0')))
        arr = self.add('hkbStateMachineTransitionInfoArray')
        arr.param_raw('transitions', '\n'.join(rows), numelements=len(rows))
        return arr.ref

    def state_c(self, state_id, name, gen_ref, items=(), instant=False, effect=None, enter_ref='null'):
        """A stateInfo with conditioned transitions (see trans_c), raising the events of `enter_ref` as it is entered."""
        return self._state_info(state_id, name, gen_ref,
                                self.trans_c(items, instant, effect) if items
                                else 'null', enter_ref, 'null')

    def sm(self, name, states, start=0, bind_var=None):
        """A state machine, optionally with startStateId bound to a variable."""
        bind = (self.binding_set([('startStateId', bind_var)]).ref
                if bind_var else 'null')
        return self.state_machine(name, states, start_id=start,
                                  binding_ref=bind)

    def body_blend(self, name, lower_ref, upper_ref, lower_bw, upper_bw):
        """Lower/upper body blend with the vanilla bone-weight arrays."""
        return self.weighted_blend(name, [(lower_ref, lower_bw, 1.0), (upper_ref, upper_bw, 0.0)])

    def timer_blend(self, name, pose_ref, timer_ref):
        """`pose_ref` with `timer_ref` running under it: the timer's triggers fire, but it weighs on no bone.
        See: docs/commentary/asset_convert_falloutnv.md#spin-attacks
        """
        return self.weighted_blend(name, [(pose_ref, 'null', 1.0), (timer_ref, self.silent_weights, 0.0)])

    def weighted_blend(self, name, children):
        """A plain blender over (generator, bone weights ref, worldFromModel weight) children at weight 1."""
        refs = []
        for gen, bw, wfm in children:
            ch = self.add('hkbBlenderGeneratorChild')
            ch.param('variableBindingSet', 'null')
            ch.param('generator', gen)
            ch.param('boneWeights', bw)
            ch.param('weight', '1.000000')
            ch.param('worldFromModelWeight', f'{wfm:.6f}')
            refs.append(ch.ref)
        b = self.add('hkbBlenderGenerator')
        b.param('variableBindingSet', 'null')
        b.param('userData', 0)
        b.param('name', name)
        b.param('referencePoseWeightThreshold', '0.000000')
        b.param('blendParameter', '1.000000')
        b.param('minCyclicBlendParameter', '0.000000')
        b.param('maxCyclicBlendParameter', '1.000000')
        b.param('indexOfSyncMasterChild', -1)
        b.param('flags', 0)
        b.param('subtractLastChild', False)
        b.param_array('children', refs)
        return b

    def pitch_blend(self, name, stems, triggers=(), looping=True,
                    speed_var=None, parts=True, crop=(0.0, 0.0)):
        """Blend of (down, level, up) clips on the engine's AimPitchCurrent.

        A missing level clip leaves down/up whose midpoint is the level pose.
        """
        down, level, up = stems
        kids = []
        for stem, anchor in ((down, -1.2), (level, 0.0), (up, 1.2)):
            if stem:
                kids.append((lambda s=stem, a=anchor: self.clip(
                    f'{name}_{s}', s, looping, triggers=triggers,
                    speed_var=speed_var, parts=parts, crop=crop).ref, anchor))
        if len(kids) == 1:
            return self.clip(name, next(s for s in stems if s), looping,
                             triggers=triggers, speed_var=speed_var, parts=parts, crop=crop)
        return self._blender(name, kids, 'AimPitchCurrent', '0.000000', 17)


# ---------------------------------------------------------------------------
# Machines
# ---------------------------------------------------------------------------

def _first(clips: GunClips, cls, actions, prefix=''):
    """The first of `actions` the class has a clip for, or None."""
    for a in actions:
        s = clips.find(cls, a, prefix)
        if s:
            return s
    return None


def pose_stems(clips: GunClips, cls, sneak=False, iron=False):
    """(down, level, up) aim stems of a class; sneak falls back to standing,
    and None when the iron-sight set is asked for and absent."""
    for prefix in (('sneak', '') if sneak else ('',)):
        level = (clips.find(cls, 'aim', prefix, iron=iron)
                 or (None if iron else clips.find(cls, 'idle', prefix)))
        down = clips.find(cls, 'aim', prefix, pitch='down', iron=iron)
        up = clips.find(cls, 'aim', prefix, pitch='up', iron=iron)
        if level or (down and up):
            return down, level, up
    return None


def _stance(gb: GunGraphBuilder, cls, name, sneak_switch, triggers, iron, parts=True):
    """The aim pose (pitch blend) with the sneak variant when present."""
    hip = pose_stems(gb.clips, cls, iron=iron)
    stand = gb.pitch_blend(f'{name}_Stand', hip, triggers, parts=parts)
    sneak = pose_stems(gb.clips, cls, sneak=True, iron=iron)
    if not sneak_switch or sneak == hip:
        return stand
    crouch = gb.pitch_blend(f'{name}_Sneak', sneak, triggers, parts=parts)
    return sneak_switch_gen(gb, name, stand, crouch)


def sneak_switch_gen(gb: GunGraphBuilder, name, stand, crouch, sync=False):
    """`stand` or `crouch` on iIsInSneak at entry, switching on SneakStart/SneakStop; with `sync` (a clip that plays
    once: an attack, a reload, a draw) the switch keeps the clip's time, as vanilla's sneak switches do.
    See: docs/commentary/asset_convert_falloutnv.md#sneak-layers
    """
    fx = gb.sync_effect() if sync else None
    return gb.sm(f'{name}_SneakSwitch', [
        gb.state_c(0, f'{name}_Standing', stand.ref, [('SneakStart', 1, None, 0, None)], effect=fx),
        gb.state_c(1, f'{name}_Sneaking', crouch.ref, [('SneakStop', 0, None, 0, None)], effect=fx)],
        bind_var='iIsInSneak')


def pose_gen(gb: GunGraphBuilder, cls, name, sneak_switch=True,
             triggers=(), parts=True):
    """The drawn aim pose, selecting the class' iron-sight pose on the zoom
    variable when the class has one; `parts` off keeps its clips' part events out.
    See: docs/commentary/tes_runtime_guns.md#zoom
    """
    hip = _stance(gb, cls, name, sneak_switch, triggers, False, parts)
    if pose_stems(gb.clips, cls, iron=True) is None:
        return hip
    iron = _stance(gb, cls, f'{name}_IS', sneak_switch, triggers, True, parts)
    return gb._blender(f'{name}_ZoomBlend', [(hip.ref, 0.0), (iron.ref, 1.0)],
                       ZOOM_BLEND_VAR, '0.000000', PARAMETRIC_BLEND)


def moving_gen(gb: GunGraphBuilder, cls, lower_bw, upper_bw):
    """1HM_Locomotion while moving and, on the zoom variable, the class'
    iron-sight aim pose over its lower body (FNV overlays the pose). A class
    without gaits always wears its aim pose over the vanilla legs.
    See: docs/commentary/tes_runtime_guns.md#zoom
    See: docs/commentary/asset_convert_falloutnv.md#classes-without-gaits
    """
    loco = gb.bref(f'TES4Gun_{cls}_LocoBFR', 'Behaviors\\1HM_Locomotion.hkx')
    if not has_gait(gb.clips, cls):
        torso = pose_gen(gb, cls, f'TES4Gun_{cls}_MovingPose')
        return gb.body_blend(f'TES4Gun_{cls}_MovingBlend', loco.ref, torso.ref,
                             lower_bw, upper_bw)
    if pose_stems(gb.clips, cls, iron=True) is None:
        return loco
    legs = gb.bref(f'TES4Gun_{cls}_LocoISBFR', 'Behaviors\\1HM_Locomotion.hkx')
    torso = _stance(gb, cls, f'TES4Gun_{cls}_Moving_IS', True, (), True)
    iron = gb.body_blend(f'TES4Gun_{cls}_MovingISBlend', legs.ref, torso.ref,
                         lower_bw, upper_bw)
    return gb._blender(f'TES4Gun_{cls}_Moving_ZoomBlend', [(loco.ref, 0.0), (iron.ref, 1.0)],
                       ZOOM_BLEND_VAR, '0.000000', PARAMETRIC_BLEND)


def ready_machine(gb: GunGraphBuilder, cls, lower_bw, upper_bw):
    """Drawn gun: idle/turn while standing, 1HM_Locomotion while moving.

    A turn clip is a lower-body overlay (FNV plays it over the aim pose by
    priority), so it drives the lower body under the aim pose's upper body.
    See: docs/commentary/asset_convert_falloutnv.md#turn-clips-are-overlays
    """
    idle = pose_gen(gb, cls, f'TES4Gun_{cls}_Idle')
    turn = {}
    for side in ('right', 'left'):
        stem = gb.clips.find(cls, f'turn{side}')
        if not stem:
            turn[side] = idle.ref
            continue
        legs = gb.clip(f'TES4Gun_{cls}_Turn{side}', stem, True)
        crouch = gb.clips.find(cls, f'turn{side}', 'sneak')
        if crouch:
            legs = sneak_switch_gen(gb, f'TES4Gun_{cls}_Turn{side}', legs,
                                    gb.clip(f'TES4Gun_{cls}_SneakTurn{side}', crouch, True))
        torso = pose_gen(gb, cls, f'TES4Gun_{cls}_Turn{side}Pose')
        turn[side] = gb.body_blend(f'TES4Gun_{cls}_Turn{side}Blend', legs.ref,
                                   torso.ref, lower_bw, upper_bw).ref
    standing = gb.sm(f'TES4Gun_{cls}_IdleTurn', [
        gb.state_c(0, 'TurnRight', turn['right'],
                   [('turnLeft', 2, None, 0, None), ('turnStop', 1, None, 0, None)]),
        gb.state_c(1, 'Idle', idle.ref,
                   [('turnLeft', 2, None, 0, None), ('turnRight', 0, None, 0, None)]),
        gb.state_c(2, 'TurnLeft', turn['left'],
                   [('turnRight', 0, None, 0, None), ('turnStop', 1, None, 0, None)])],
        start=1, bind_var='iSyncTurnState')
    moving = moving_gen(gb, cls, lower_bw, upper_bw)
    aim = [s for s in pose_stems(gb.clips, cls) or () if s]
    gaits = _gait_stems(gb, cls)
    return gb.sm(f'TES4Gun_{cls}_Ready', [
        gb.state_c(0, 'Standing', standing.ref, [('moveStart', 1, None, 0, None)],
                   effect=gb.crossfade(aim, gaits)),
        gb.state_c(1, 'Moving', moving.ref, [('moveStop', 0, None, 0, None)],
                   effect=gb.crossfade(gaits, aim))],
        bind_var='iSyncIdleLocomotion')


def fire_triggers(entry: dict) -> list:
    """The shot trigger at the clip's fire frame (a throw's `Release` key;
    FalloutRuntime launches the round on it), a throw's `Attach` key (the
    next one in hand), a gun's `Eject` key (the shot without one), and the
    attack window opening at FNV's `a:` key.
    See: docs/commentary/tes_runtime_guns.md#the-shot
    See: docs/commentary/tes_runtime_guns.md#casings
    """
    keys = entry.get('keys', {})
    t = (entry.get('hits') or [keys.get('release', 0.02)])[0]
    nxt = keys.get('next', max(t, entry['duration'] - 0.034))
    attach = [(keys['attach'], ATTACH_EVENT, False)] if 'release' in keys and 'attach' in keys else []
    eject = [] if 'release' in keys else [(max(t, keys.get('eject', t)), EJECT_EVENT, False)]
    return attach + [(t, SHOT_EVENT, False), *eject,
            (nxt, ATTACK_WINDOW[0], False),
            (nxt, 'attackStop', False),
            (0.0, ATTACK_WINDOW[1], True),
            (0.0, 'TES4GunFireEnd', True)]


def _attack_blend(gb: GunGraphBuilder, cls, action, name, iron, prefix=''):
    """One attack's pitch blend at the gun's speed, every clip carrying the
    shot triggers; the loop attack plays at the class' loop speed.
    See: docs/commentary/asset_convert_falloutnv.md#automatic-fire-rate
    """
    trig = fire_triggers(gb.clips.entries[gb.clips.timing_stem(cls, action, iron, prefix)])
    stems = _pitched(gb, cls, action, iron, prefix)
    speed = LOOP_SPEED_VAR if action == LOOP_ACTION else 'weaponSpeedMult'
    return gb.pitch_blend(name, stems, trig, looping=False, speed_var=speed)


def _pitched(gb: GunGraphBuilder, cls, action, iron, prefix=''):
    """(down, level, up) stems of one attack."""
    return tuple(gb.clips.find(cls, action, prefix, pitch=p, iron=iron) for p in ('down', None, 'up'))


def _shot_timer(gb: GunGraphBuilder, name, loop_stem):
    """The held spin's shots: the class' loop clip looping at the gun's rate (LOOP_SPEED_VAR), one shot per pass;
    a mid-pass check swaps it for the same clip without the shot once SPIN_HELD fails, and back on a press.
    See: docs/commentary/asset_convert_falloutnv.md#spin-held-phase
    """
    check = (gb.clips.entries[loop_stem]['duration'] / 2, 'TES4GunLoopEnd', False)
    shoot = gb.clip(f'{name}_Shoot', loop_stem, True, triggers=[(0.02, SHOT_EVENT, False), check],
                    speed_var=LOOP_SPEED_VAR, parts=False)
    idle = gb.clip(f'{name}_ShotIdle', loop_stem, True, triggers=[check], speed_var=LOOP_SPEED_VAR, parts=False)
    return gb.sm(f'{name}_Shots', [
        gb.state_c(0, 'Shoot', shoot.ref, [('TES4GunLoopEnd', 1, f'!({SPIN_HELD})', 0, None)], True),
        gb.state_c(1, 'ShotIdle', idle.ref, [('TES4GunLoopEnd', 0, SPIN_HELD, 0, None)], True)])


def _spin_gen(gb: GunGraphBuilder, cls, action, name, iron, prefix=''):
    """A spin attack as Fallout plays it, or None without a `Loop` key or a loop clip: the spin-up to the
    `Fire` key, firing nothing; then, while SPIN_HELD, the spin clip's `Fire`-to-`Loop` stretch looping (body,
    camera, parts) over the shot timer; at `Fire` or at the end of a pass once not held, the stop. Spin clips
    play at authored speed.
    See: docs/commentary/asset_convert_falloutnv.md#spin-attacks
    """
    timing = gb.clips.timing_stem(cls, action, iron, prefix)
    entry = gb.clips.entries[timing]
    loop_stem = gb.clips.timing_stem(cls, LOOP_ACTION, iron, prefix)
    keys, dur = entry.get('keys', {}), entry['duration']
    if 'loop' not in keys or not loop_stem:
        return None
    fire, turn = keys.get('fire', 0.02), keys['loop']
    phases = gb.clips.spin_parts(timing)
    held = [(fire - 0.02, phases['_loop'], False)] if phases else []
    stems = _pitched(gb, cls, action, iron, prefix)
    up = gb.pitch_blend(f'{name}_Up', stems, [(fire - 0.01, 'TES4GunSpinFire', False), *held],
                        looping=False, crop=(0.0, dur - fire))
    spin = gb.pitch_blend(f'{name}_Loop', stems, [(turn - fire - 0.02, 'TES4GunSpinPass', False)],
                          looping=True, parts=False, crop=(fire, dur - turn))
    loop = gb.timer_blend(f'{name}_Held', spin.ref, _shot_timer(gb, name, loop_stem).ref)
    played = [s for s in stems if s]
    fx = gb.crossfade(played, ())
    stop = _spin_stop(gb, cls, name, gb.blend_seconds(played, ()), phases)
    return gb.sm(f'{name}_Spin', [
        gb.state_c(0, 'SpinUp', up.ref, [('TES4GunSpinFire', 1, SPIN_HELD, 1, None),
                                         ('TES4GunSpinFire', 2, None, 0, None, None, fx)], True),
        gb.state_c(1, 'Held', loop.ref, [('TES4GunSpinPass', 2, f'!({SPIN_HELD})', 0, None, None, fx)], True),
        gb.state_c(2, 'Stop', stop.ref)])


def _spin_stop(gb: GunGraphBuilder, cls, name, seconds, phases):
    """The spin's stop: the aim pose, entered on a `seconds` crossfade, raising the parts' rest (`_stop`), the
    next pull's window and, once the crossfade is done, TES4GunFireEnd.
    See: docs/commentary/asset_convert_falloutnv.md#spin-release
    """
    rest = [(0.0, phases['_stop'], False)] if phases else []
    return pose_gen(gb, cls, f'{name}_Stop', parts=False, triggers=[
        *rest, (0.01, ATTACK_WINDOW[0], False), (0.01, 'attackStop', False),
        (seconds, ATTACK_WINDOW[1], False), (seconds, 'TES4GunFireEnd', False)])


def _one_attack(gb: GunGraphBuilder, cls, action, name, iron, prefix=''):
    """A spin attack's machine when it has one, else the attack's pitch blend."""
    spin = _spin_gen(gb, cls, action, name, iron, prefix) if action in SPIN_ACTIONS else None
    return spin or _attack_blend(gb, cls, action, name, iron, prefix)


def _zoomed_attack(gb: GunGraphBuilder, cls, action, name, prefix):
    """One stance's attack, hip or (on the zoom variable) FNV's own
    iron-sight fire clip when it ships one.
    See: docs/commentary/tes_runtime_guns.md#zoom
    """
    hip = _one_attack(gb, cls, action, name, False, prefix)
    if not gb.clips.timing_stem(cls, action, iron=True, prefix=prefix):
        return hip
    iron = _one_attack(gb, cls, action, f'{name}_IS', True, prefix)
    return gb.msg(f'{name}_ZoomMSG', [hip.ref, iron.ref], ZOOM_VAR)


def _attack_gen(gb: GunGraphBuilder, cls, action, tag):
    """One attack: the class' sneak clip while sneaking, switched in step on a stance change.
    See: docs/commentary/asset_convert_falloutnv.md#sneak-layers
    """
    name = f'TES4Gun_{cls}_{action}{tag}'
    stand = _zoomed_attack(gb, cls, action, name, '')
    if not gb.clips.timing_stem(cls, action, prefix='sneak'):
        return stand
    crouch = _zoomed_attack(gb, cls, action, f'{name}Sneak', 'sneak')
    return sneak_switch_gen(gb, name, stand, crouch, sync=True)


def _fire_gen(gb: GunGraphBuilder, cls, letter):
    """The fire clip selector, under a per-frame loop-speed assignment when
    the class has a loop attack."""
    gen = fire_msg(gb, cls, letter)
    loop = gb.clips.timing_stem(cls, LOOP_ACTION)
    if not loop:
        return gen
    dur = gb.clips.entries[loop]['duration']
    eem = gb.eem_assign(f'TES4Gun_{cls}_LoopSpeed{letter}',
                        [(f'weaponSpeedMult * {dur:.5f}', LOOP_SPEED_VAR)])
    return gb.mod_gen(f'TES4Gun_{cls}_Fire{letter}', [eem.ref], gen.ref)


def fire_msg(gb: GunGraphBuilder, cls, tag):
    """One generator per ATTACK_ACTIONS index, selected by iGunAttack."""
    have = gb.clips.attacks_of(cls)
    default = _attack_gen(gb, cls, have[0], tag)
    gens = []
    for a in ATTACK_ACTIONS:
        gens.append(_attack_gen(gb, cls, a, tag).ref if a in have and a != have[0]
                    else default.ref)
    return gb.msg(f'TES4Gun_{cls}_Fire{tag}_MSG', gens, 'iGunAttack')


def _reload_chain(gb: GunGraphBuilder, cls, letter, prefix=''):
    """One reload: the `<letter>start` half chained into the main clip."""
    main = gb.clips.find(cls, 'reload', prefix, letter=letter)
    start = gb.clips.find(cls, 'reload', prefix, letter=letter, start=True)
    end = [(0.0, 'TES4GunReloadEnd', True)]
    main_clip = gb.clip(f'TES4Gun_{cls}_Reload{letter}{prefix}', main, False,
                        triggers=end, speed_var=RELOAD_SPEED_VAR)
    if not start:
        return main_clip
    start_clip = gb.clip(f'TES4Gun_{cls}_Reload{letter}Start{prefix}', start,
                         False, triggers=[(0.0, 'TES4GunReloadStart', True)], speed_var=RELOAD_SPEED_VAR)
    return gb.sm(f'TES4Gun_{cls}_Reload{letter}Chain{prefix}', [
        gb.state_c(0, 'Start', start_clip.ref,
                   [('TES4GunReloadStart', 1, None, 0, None)]),
        gb.state_c(1, 'Main', main_clip.ref)])


def _reload_gen(gb: GunGraphBuilder, cls, letter):
    """A reload with its sneak variant switched on iIsInSneak."""
    stand = _reload_chain(gb, cls, letter)
    if not gb.clips.find(cls, 'reload', 'sneak', letter=letter):
        return stand
    crouch = _reload_chain(gb, cls, letter, 'sneak')
    return sneak_switch_gen(gb, f'TES4Gun_{cls}_Reload{letter}', stand, crouch, sync=True)


def reload_msg(gb: GunGraphBuilder, cls):
    """One generator per RELOAD_LETTERS index, selected by iGunReload.

    None for a class with no reload clip at all: the 2hh handle weapons
    (minigun, flamer, gatling laser) are belt-fed and author none.
    """
    have = gb.clips.reloads_of(cls)
    if not have:
        return None
    default = _reload_gen(gb, cls, have[0])
    gens = [(_reload_gen(gb, cls, x).ref if x in have and x != have[0]
             else default.ref) for x in RELOAD_LETTERS]
    return gb.msg(f'TES4Gun_{cls}_Reload_MSG', gens, 'iGunReload')


def _jam_gen(gb: GunGraphBuilder, cls, letter):
    """One jam clip, with its sneak variant, raising TES4GunJamEnd at its end."""
    def play(prefix):
        """The clip of one stance."""
        return gb.clip(f'TES4Gun_{cls}_Jam{letter}{prefix}', gb.clips.find(cls, 'jam', prefix, letter=letter), False,
                       triggers=[(0.0, 'TES4GunJamEnd', True)])
    stand = play('')
    if not gb.clips.find(cls, 'jam', 'sneak', letter=letter):
        return stand
    return sneak_switch_gen(gb, f'TES4Gun_{cls}_Jam{letter}', stand, play('sneak'), sync=True)


def jam_msg(gb: GunGraphBuilder, cls):
    """One generator per RELOAD_LETTERS index: a gun jams with its reload letter's clip, and a letter without one
    does not jam (the aim pose, over at once). None for a class without jam clips.
    See: docs/commentary/tes_runtime_guns.md#jams
    """
    have = [x for x in RELOAD_LETTERS if gb.clips.find(cls, 'jam', letter=x)]
    if not have:
        return None
    none = pose_gen(gb, cls, f'TES4Gun_{cls}_NoJam', triggers=[(0.02, 'TES4GunJamEnd', False)])
    gens = [(_jam_gen(gb, cls, x) if x in have else none).ref for x in RELOAD_LETTERS]
    return gb.msg(f'TES4Gun_{cls}_Jam_MSG', gens, 'iGunReload')


#: Reload when the magazine the WEAP declares is spent (0 = unknown, never).
RELOAD_COND = '(iGunClipSize > 0) && (iGunShots >= iGunClipSize)'
#: While the trigger is held and the magazine lasts.
SPIN_HELD = f'(iGunAuto == 1) && !({RELOAD_COND})'


#: The fire machine's reload and jam states, the values of ENTRY_VAR.
RELOAD_STATE, JAM_STATE = 2, 4


def _after_shots(gb: GunGraphBuilder, reload_gen, jam) -> list:
    """The Reload state (a worn gun may jam when it ends) and the Jam state, each where the class has clips."""
    states = []
    if reload_gen is not None:
        out = [('TES4GunReloadEnd', 3, None, 0, None)]
        if jam is not None:
            out.insert(0, ('TES4GunReloadEnd', JAM_STATE, JAM_AFTER_RELOAD, 1, None))
        states.append(gb.state_c(RELOAD_STATE, 'Reload', reload_gen.ref, out, True))
    if jam is not None:
        states.append(gb.state_c(JAM_STATE, 'Jam', jam.ref, [('TES4GunJamEnd', 3, None, 0, None)], True))
    return states


def fire_machine(gb: GunGraphBuilder, cls, reload_entry=False):
    """Fire (A/B alternate for automatics) -> reload or done; `reload_entry`
    starts the machine at ENTRY_VAR's state, the reload or the jam (Done
    without both clips).

    `iGunShots` is FalloutRuntime's; the transitions are instant since the fire
    clips end at the aim pose.
    See: docs/commentary/asset_convert_falloutnv.md#fire-transitions-are-instant
    """
    fire_a = _fire_gen(gb, cls, 'A')
    fire_b = _fire_gen(gb, cls, 'B')
    done = pose_gen(gb, cls, f'TES4Gun_{cls}_Done',
                    triggers=[(0.02, 'attackStop', False),
                              (0.02, 'TES4GunAttackEnd', False)])
    reload_gen, jam = reload_msg(gb, cls), jam_msg(gb, cls)

    def fire_trans(other):
        """A fire state's exits: reload (at the clip end or on the re-attack
        window), the other fire state, done.
        See: docs/commentary/asset_convert_falloutnv.md#reload-on-the-window
        """
        out = [(FIRE_EVENT, other, None, 3, F_WINDOW, ATTACK_WINDOW),
               ('TES4GunFireEnd', other, 'iGunAuto == 1', 1, None),
               ('TES4GunFireEnd', 3, None, 0, None)]
        if jam is not None:
            out.insert(0, (JAM_REQUEST, JAM_STATE, None, 5, None))
        if reload_gen is not None:
            out[:0] = [(RELOAD_REQUEST, 2, RELOAD_ALLOWED, 5, None),
                       (ENGINE_RELOAD, 2, RELOAD_ALLOWED, 5, None),
                       (FIRE_EVENT, 2, RELOAD_COND, 4,
                        F_WINDOW_COND, ATTACK_WINDOW),
                       ('TES4GunFireEnd', 2, RELOAD_COND, 2, None)]
        return out
    states = [gb.state_c(0, 'FireA', fire_a.ref, fire_trans(1), True),
              gb.state_c(1, 'FireB', fire_b.ref, fire_trans(0), True)]
    states += _after_shots(gb, reload_gen, jam)
    again = [(FIRE_EVENT, 0, None, 0, None)]
    if reload_gen is not None:
        again.insert(0, (FIRE_EVENT, 2, RELOAD_COND, 4, None))
    if jam is not None:
        again.insert(0, (JAM_REQUEST, JAM_STATE, None, 5, None))
    states.append(gb.state_c(3, 'Done', done.ref, again))
    if not reload_entry:
        return gb.sm(f'TES4Gun_{cls}_FireBehavior', states)
    start = 3 if reload_gen is None else RELOAD_STATE
    return gb.sm(f'TES4Gun_{cls}_FireReloadBehavior', states, start=start,
                 bind_var=ENTRY_VAR if reload_gen is not None and jam is not None else None)


def attack_machine(gb: GunGraphBuilder, cls, lower_bw, upper_bw,
                   reload_entry=False):
    """The fire machine on the upper body over standing/moving lower body; the standing pose raises no part
    event, which would stop the fire or reload clip's own part sequence.
    See: docs/commentary/asset_convert_falloutnv.md#gun-part-views
    """
    stand = pose_gen(gb, cls, f'TES4Gun_{cls}_AttackStand', parts=False)
    loco = gb.bref(f'TES4Gun_{cls}_AttackLocoBFR',
                   'Behaviors\\1HM_Locomotion.hkx')
    lower = gb.sm(f'TES4Gun_{cls}_AttackLower', [
        gb.state_c(0, 'Standing', stand.ref, [('moveStart', 1, None, 0, None)]),
        gb.state_c(1, 'Moving', loco.ref, [('moveStop', 0, None, 0, None)])],
        bind_var='iSyncIdleLocomotion')
    return gb.body_blend(f'TES4Gun_{cls}_AttackBlend', lower.ref,
                         fire_machine(gb, cls, reload_entry).ref,
                         lower_bw, upper_bw)


def class_selector(gb: GunGraphBuilder, name, build, fallback=None, per_hand=False):
    """MSG over GUN_CLASSES (iGunClass); a class `build` returns None for
    plays `fallback`, and absent classes (or both None) reuse the first.
    None when no class builds one and there is no fallback. A pair's classes share one generator unless
    `per_hand` (its shots).
    See: docs/commentary/asset_convert_falloutnv.md#pair-lines
    """
    built = {}
    for c in gb.clips.present_classes():
        if c in (PAIR_LEFT, PAIR_BOTH) and PAIR_RIGHT in built and not per_hand:
            built[c] = built[PAIR_RIGHT]
            continue
        gen = build(c)
        ref = fallback if gen is None else gen.ref
        if ref is not None:
            built[c] = ref
    if not built:
        return None
    first = next(iter(built.values()))
    return gb.msg(name, [built.get(c, first) for c in GUN_CLASSES], 'iGunClass')


# ---------------------------------------------------------------------------
# Locomotion
# ---------------------------------------------------------------------------

_DIRS = (('forward', 0.0), ('right', 0.25), ('backward', 0.5), ('left', 0.75))


def _gait(gb: GunGraphBuilder, cls, direction, name, prefix=''):
    """Walk/run speed blend of one direction; None without any clip."""
    walk = gb.clips.find(cls, direction, prefix)
    run = gb.clips.find(cls, 'fast' + direction, prefix)
    plan = []
    for stem in (walk, run):
        if stem:
            spd = clip_speed(gb.clips.entries[stem])
            plan.append((f'{name}_{stem}', stem, 1.0, spd))
    if not plan:
        return None
    if len(plan) == 1 or plan[0][3] >= plan[1][3]:
        return gb.clip(name, plan[-1][1], True)
    return gb.parametric_blend(name, plan)


def has_gait(clips: GunClips, cls) -> bool:
    """True when the class has a walk or run clip in any direction."""
    return any(clips.find(cls, p + d) for d, _ in _DIRS for p in ('', 'fast'))


def _gait_stems(gb: GunGraphBuilder, cls, prefix='') -> list:
    """The class' walk and run clips in every direction."""
    found = (gb.clips.find(cls, p + d, prefix) for d, _ in _DIRS for p in ('', 'fast'))
    return [s for s in found if s]


def _band_blend(gb: GunGraphBuilder, cls, prefix, band):
    """Band `band`'s pose: the class' gaits blended at its direction, on clips of its own (a crossfade plays two
    bands at once)."""
    kids = []
    for d, anchor in _DIRS:
        g = _gait(gb, cls, d, f'TES4Gun_{cls}_{prefix}{d}', prefix)
        if g is not None:
            kids.append((g.ref, anchor))
    return gb._blender(f'TES4Gun_{cls}_{prefix}Band{band}', kids, None,
                       f'{band / DIRECTION_BANDS:.6f}', 49)


def _band_expressions() -> list:
    """The band of Direction (assigned) and each band's entered event, as (expression, eventMode) pairs."""
    edges = [(2 * k + 1) / (2 * DIRECTION_BANDS) for k in range(DIRECTION_BANDS)]
    band = ' + '.join(f'cond((Direction > {e:.4f}), 1, 0)' for e in edges[:-1])
    band += f' - cond((Direction > {edges[-1]:.4f}), {DIRECTION_BANDS - 1}, 0)'
    return [(xesc(f'{DIRECTION_BAND_VAR} = {band}'), 'EVENT_MODE_SEND_ONCE'),
            *((xesc(f'{event} if ({DIRECTION_BAND_VAR} == {k})'), 'EVENT_MODE_SEND_ON_FALSE_TO_TRUE')
              for k, event in enumerate(DIRECTION_BAND_EVENTS))]


def direction_machine(gb: GunGraphBuilder, cls, prefix=''):
    """The class' gaits as one state per Direction band, crossfading on a band change as FNV crossfades its
    movement groups (Direction itself steps; Skyrim's cyclic blend switches in one frame).

    See: docs/commentary/asset_convert_falloutnv.md#direction-crossfade
    """
    stems = _gait_stems(gb, cls, prefix)
    states = [gb.state_c(k, f'TES4Gun_{cls}_{prefix}Band{k}State', _band_blend(gb, cls, prefix, k).ref)
              for k in range(DIRECTION_BANDS)]
    wild = gb.trans_c([(event, k, None, 0, F_WILD) for k, event in enumerate(DIRECTION_BAND_EVENTS)],
                      effect=gb.crossfade(stems, stems, sync=True))
    sm = gb.state_machine(f'TES4Gun_{cls}_{prefix}Direction', states, wildcard_ref=wild,
                          sync_var=DIRECTION_BAND_VAR)
    eem = gb.add('hkbEvaluateExpressionModifier')
    eem.param('variableBindingSet', 'null')
    eem.param('userData', 2)
    eem.param('name', f'TES4Gun_{cls}_{prefix}DirectionBand_EEM')
    eem.param('enable', True)
    eem.param('expressions', gb.expression_array(_band_expressions()).ref)
    return gb.mod_gen(f'TES4Gun_{cls}_{prefix}DirectionBand', [eem.ref], sm.ref)


def loco_machine(gb: GunGraphBuilder, cls, prefix=''):
    """The class' walk/run clips by direction, tagged as ranged stance;
    None for a class without any (Fallout 3's third-person rifles). The
    `sneak` set goes untagged: vanilla's sneak slot sits under its own tag.
    See: docs/commentary/asset_convert_falloutnv.md#classes-without-gaits
    """
    if not _gait_stems(gb, cls, prefix):
        return None
    blend = direction_machine(gb, cls, prefix)
    if prefix:
        return blend
    return gb.istate(f'TES4Gun_{cls}_iStateGen', blend.ref, RANGED_ISTATE,
                     RANGED_PRIORITY)


# ---------------------------------------------------------------------------
# Equip and sheathe
# ---------------------------------------------------------------------------

def _draw_clip(gb: GunGraphBuilder, name, stem, key, share, events):
    """A draw or sheathe clip: events[0] at its start, events[1] at its `key` (else `share` of it), the last two
    at its end."""
    entry = gb.clips.entries[stem]
    at = entry.get('keys', {}).get(key, share * entry['duration'])
    trig = [(0.0, events[0], False), (at, events[1], False), (0.0, events[2], True), (0.0, events[3], True)]
    return gb.clip(name, stem, False, triggers=[t for t in trig if t[1] in gb.eid])


def _stance_draw(gb: GunGraphBuilder, cls, name, actions, key, share, events):
    """The class' draw or sheathe clip, its sneak clip while sneaking, switched in step on a stance change.
    See: docs/commentary/asset_convert_falloutnv.md#sneak-layers
    """
    stand = _draw_clip(gb, name, _first(gb.clips, cls, actions), key, share, events)
    crouch = _first(gb.clips, cls, actions, 'sneak')
    if not crouch:
        return stand
    return sneak_switch_gen(gb, name, stand, _draw_clip(gb, f'{name}Sneak', crouch, key, share, events),
                            sync=True)


def equip_gen(gb: GunGraphBuilder, cls):
    """The draw clip: weaponDraw at its Attach key, the equip-out pair at end."""
    return _stance_draw(gb, cls, f'TES4Gun_{cls}_Equip', ('equip',), 'attach', 0.4,
                        ('BeginWeaponDraw', 'weaponDraw', 'WeapEquip_Out', 'WeapEquip_OutMoving'))


def unequip_gen(gb: GunGraphBuilder, cls):
    """The sheathe clip (holster when there is no unequip)."""
    return _stance_draw(gb, cls, f'TES4Gun_{cls}_Unequip', ('unequip', 'holster'), 'detach', 0.5,
                        ('BeginWeaponSheathe', 'weaponSheathe', 'Unequip_Out', 'Unequip_OutMoving'))
