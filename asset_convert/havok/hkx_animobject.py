"""Behaviour graphs for animated OBJECTS (activators/doors), not actors.

Why this exists
---------------
Oblivion animates a door/secret wall entirely inside the NIF: a
`NiControllerManager` holds named `NiControllerSequence`s ('Forward',
'Backward', 'Open', ...) and the script says `playgroup forward 1`.

Skyrim does NOT drive in-NIF sequences from script.  `ObjectReference` exposes
two different animation paths (verified in the SSE executable's Papyrus native
function table):

    PlayAnimation / PlayAnimationAndWait  -> behaviour-graph animation
    PlayGamebryoAnimation                 -> in-NIF NiControllerSequence

and `PlayAnimation` needs an *animation graph manager*, which only exists when
the NIF carries a `BSBehaviorGraphExtraData` (BGED) pointing at an hkx project.
Without one the call is accepted, returns immediately and does nothing — the
exe's own diagnostic string is "No reference selected or it has no animation
graph manager."  That is why CharacterGen's secret wall never physically
opened: the quest ran, the switch fired, PlayAnimation("Forward") logged no
Papyrus error, and the wall stayed shut.

The bridge between the two worlds is `BGSGamebryoSequenceGenerator` — a
Bethesda behaviour-graph node whose only job is to play a NIF sequence by name
(the exe describes its parameter literally as "Gamebryo Sequence name").

Vanilla template
----------------
`NocturnalsSecretDoor01` (Clutter\\BlackPool\\BlackPoolSecretDoor) is the
reference: its NIF has sequences AnimIdle01 / AnimPlay01 / AnimIdle02 and its
graph contains `GamebryoSequenceGenerator00/01/02` wrapped in a
`hkbStateMachine`, reached through a BGED that points at a *project* file
(`hkbProjectData` -> `Characters\\Character01.hkx` -> `Behaviors\\
Behavior00.hkx`).  So one animated object needs a small four-file tree:

    <model>.hkx                     project      (this is what BGED names)
    Characters\\Character01.hkx      character
    CharacterAssets\\Skeleton.hkx    1-bone skeleton
    Behaviors\\Behavior00.hkx        the state machine + Gamebryo generators

Each NIF sequence becomes one state; the state's name is also the event that
selects it, so `PlayAnimation("Forward")` sends `Forward` and the state machine
transitions to the generator bound to the 'Forward' NiControllerSequence.
"""

import os
import struct

from asset_convert.havok.behavior_nodes import BINDING_TMPL, VARIABLE_INFO_TMPL
from asset_convert.havok.hkx_xml import HkxPackfile, compile_hkx, convert_hkx_to_amd64
from asset_convert.nif.sequences import END_POSE_SUFFIX

# The one-bone reference pose as vanilla SingleBoneSkeleton.hkx stores it:
# three 16-byte hkVector4 slots — translation, rotation, scale.  The rotation
# lanes are (1,0,0,0): Havok's BINARY quaternion is w-first, which is not the
# xyzw order the packfile XML uses.
_POSE_TRANS = (0.0, 0.0, 0.0, 0.0)
_POSE_QUAT = (1.0, 0.0, 0.0, 0.0)
_POSE_SCALE = (1.0, 1.0, 1.0, 1.0)
_POSE_BYTES = struct.pack('<12f', *(_POSE_TRANS + _POSE_QUAT + _POSE_SCALE))
# What hkxcmd actually emits for the identity pose: same, but the rotation slot
# is all zeros (no valid rotation -> nothing renders).
_POSE_BROKEN = struct.pack('<12f', *(_POSE_TRANS + (0.0, 0.0, 0.0, 0.0)
                                     + _POSE_SCALE))


def fix_identity_quat(hkx_path: str) -> bool:
    """Rewrite the skeleton's zero reference-pose quaternion to identity.

    hkxcmd compiles `(0 0 0)(0 0 0 1)(1 1 1)` — the exact text every shipped
    creature skeleton uses — into a reference pose whose ROTATION SLOT IS ALL
    ZEROS.  A zero quaternion is not a rotation, so the engine had no valid
    bind pose for the single bone and the whole object rendered nothing while
    the graph itself loaded fine (prisonSecretWall01, 2026-07-26).

    Patch the compiled WIN32 packfile in place, before the AMD64 step.  Matches
    on the full 48-byte pose block so it cannot hit unrelated data, and is a
    no-op if a future hkxcmd ever writes the quaternion correctly.
    """
    with open(hkx_path, 'rb') as f:
        data = f.read()
    if _POSE_BYTES in data:
        return False                      # already correct
    idx = data.find(_POSE_BROKEN)
    if idx < 0:
        return False                      # unrecognised layout; leave alone
    if data.find(_POSE_BROKEN, idx + 1) >= 0:
        return False                      # ambiguous; refuse to guess
    with open(hkx_path, 'wb') as f:
        f.write(data[:idx] + _POSE_BYTES + data[idx + len(_POSE_BYTES):])
    return True

# Wildcard transition: any state may be interrupted by any event.  Doors are
# re-activated mid-swing constantly, so a blocked transition reads in-game as
# "the door ignored me".  Vanilla's per-state arrays use plain
# FLAG_DISABLE_CONDITION (they are already reached from one specific state);
# ours live on the state machine's `wildcardTransitions`, which is what makes
# them global, so DISABLE_CONDITION is the only flag needed.
_TRANSITION_FLAGS = 'FLAG_DISABLE_CONDITION'

# hkbStateMachineTimeInterval, "no interval restriction" — vanilla writes this
# same all -1 / 0.0 struct for every transition in the template.
_INTERVAL = (
    '\t\t<hkobject>\n'
    '\t\t\t<hkparam name="enterEventId">-1</hkparam>\n'
    '\t\t\t<hkparam name="exitEventId">-1</hkparam>\n'
    '\t\t\t<hkparam name="enterTime">0.000000</hkparam>\n'
    '\t\t\t<hkparam name="exitTime">0.000000</hkparam>\n'
    '\t\t</hkobject>')

_BLEND_DURATION = 0.0   # objects snap between sequences; no cross-fade

# Vanilla's name for a self-playing ambient sequence.  The state machine starts
# on it instead of the do-nothing Rest state (see behavior_xml).
_AUTOPLAY_SEQUENCE = 'AutoPlay'
_AUTOLOOP_SEQUENCE = 'AutoLoop'   # where the real ambient motion lives

#: BGED of vanilla's shared self-playing graph (all 63 AutoPlay meshes); relative to meshes\, no SoundPlay event.
VANILLA_AUTOPLAY_BGED = 'GenericBehaviors\\Autoplay.hkx'

#: Sequences an object plays from load, most preferred first; SpecialIdle is Oblivion's rest group when no Idle exists.
_LOAD_SEQUENCES = (_AUTOLOOP_SEQUENCE, _AUTOPLAY_SEQUENCE, 'SpecialIdle')


def _start_state_id(sequences: list, rest_id: int) -> int:
    """Start state: the first `_LOAD_SEQUENCES` name present, else `rest_id`."""
    return next((sequences.index(s) for s in _LOAD_SEQUENCES if s in sequences),
                rest_id)

# Vanilla's fixed dummy bone name for single-bone animated objects
# (clutter\beehive\characterassets\SingleBoneSkeleton.hkx uses exactly this).
# The rig is a placeholder — the real motion lives in the NIF's
# NiControllerSequences — so the bone must NOT be named after anything in the
# NIF.  Naming it after the model made the engine bind the graph's identity
# bind pose onto the object and place it far from its authored position.
DUMMY_BONE = 'x_SingleBone'

#: Graph event a `SoundPlay.<SNDR>` NIF text key raises; every vanilla sounded object graph declares it.
SOUND_EVENT = 'SoundPlay'


def skeleton_xml(root_bone: str) -> str:
    """One-bone skeleton — an animated object has no rig of its own.

    The transforms live in the NIF sequences; Havok only needs a skeleton to
    exist so the character/behaviour pair is well-formed.
    """
    # Emission order matches vanilla SingleBoneSkeleton.hkx: resource
    # container, skeleton, animation container, root.
    pf = HkxPackfile(first_id=8)
    res = pf.add('hkMemoryResourceContainer')
    skel = pf.add('hkaSkeleton')
    anim = pf.add('hkaAnimationContainer')
    top = pf.add('hkRootLevelContainer')

    skel.param('name', root_bone)
    skel.param_array('parentIndices', [-1])
    skel.param_structs('bones', [[('name', root_bone), ('lockTranslation', 'false')]])
    # referencePose is emitted ONCE, here, before referenceFloats (same order as
    # hkx_skeleton.py).  Emitting an empty one first and appending the real one
    # later makes hkxcmd keep the EMPTY array: the skeleton then has 1 bone and
    # 0 poses, and binding a sequence indexes past the end -> null deref ->
    # CTD at `movdqu xmm2,[rax]` with rax=0 on cell load (prisonCellGate01,
    # 2026-07-26).  One entry per bone is mandatory.
    #
    # Text form is the same 3+4+3 `(t)(q xyzw)(s)` every shipped creature
    # skeleton uses (hkx_skeleton.build_skeleton_xml).  NOTE: hkxcmd writes the
    # quaternion lanes as ZERO for this identity value; a zero quaternion has no
    # valid rotation and the object renders nothing.  `fix_identity_quat` below
    # patches the compiled bytes to vanilla's (1,0,0,0).
    skel.param_raw('referencePose',
                   '(0.000000 0.000000 0.000000)'
                   '(0.000000 0.000000 0.000000 1.000000)'
                   '(1.000000 1.000000 1.000000)', numelements=1)
    skel.param_array('referenceFloats', [])
    skel.param_raw('floatSlots', '', numelements=0)
    skel.param_raw('localFrames', '', numelements=0)

    # Order per vanilla SingleBoneSkeleton.hkx: skeletons FIRST, and there is
    # no `attachmentNames` member on this class.
    anim.param_raw('skeletons', skel.ref, numelements=1)
    anim.param_array('animations', [])
    anim.param_array('bindings', [])
    anim.param_array('attachments', [])
    anim.param_array('skins', [])

    # Vanilla's resource container name is EMPTY (the namedVariant is what is
    # called "Resource Data").
    res.param('name', '')
    res.param_array('resourceHandles', [])
    res.param_array('children', [])

    top.param_structs('namedVariants', [
        [('name', 'Merged Animation Container'),
         ('className', 'hkaAnimationContainer'), ('variant', anim.ref)],
        [('name', 'Resource Data'),
         ('className', 'hkMemoryResourceContainer'), ('variant', res.ref)],
    ])
    return pf.render(top)


def _project_xml(character_file: str) -> str:
    """The file BGED points at: just a pointer to the character file."""
    pf = HkxPackfile(first_id=9)
    sd = pf.add('hkbProjectStringData')
    pd = pf.add('hkbProjectData')
    top = pf.add('hkRootLevelContainer')

    sd.param_array('animationFilenames', [])
    sd.param_array('behaviorFilenames', [])
    sd.param_strings('characterFilenames', [character_file])
    sd.param_array('eventNames', [])
    sd.param('animationPath', '')
    sd.param('behaviorPath', '')
    sd.param('characterPath', '')
    sd.param('fullPathToSource', '')

    pd.param('worldUpWS', '(0.000000 0.000000 1.000000 0.000000)')
    pd.param('stringData', sd.ref)
    pd.param('defaultEventMode', 'EVENT_MODE_IGNORE_FROM_GENERATOR')

    top.param_structs('namedVariants', [
        [('name', 'hkbProjectData'), ('className', 'hkbProjectData'),
         ('variant', pd.ref)]])
    return pf.render(top)


def _character_xml(name: str, behavior_file: str, skeleton_file: str) -> str:
    pf = HkxPackfile(first_id=27)
    mirror = pf.add('hkbMirroredSkeletonInfo')
    strings = pf.add('hkbCharacterStringData')
    values = pf.add('hkbVariableValueSet')
    cdata = pf.add('hkbCharacterData')
    top = pf.add('hkRootLevelContainer')

    mirror.param('mirrorAxis', '(1.000000 0.000000 0.000000 0.000000)')
    # Vanilla single-bone objects ship an EMPTY bonePairMap — there is no pair
    # to mirror on a 1-bone rig.
    mirror.param_array('bonePairMap', [])

    strings.param_array('deformableSkinNames', [])
    strings.param_array('rigidSkinNames', [])
    strings.param_array('animationNames', [])
    strings.param_array('animationFilenames', [])
    strings.param_array('characterPropertyNames', [])
    strings.param_array('retargetingSkeletonMapperFilenames', [])
    strings.param_array('lodNames', [])
    strings.param_array('mirroredSyncPointSubstringsA', [])
    strings.param_array('mirroredSyncPointSubstringsB', [])
    strings.param('name', name)
    strings.param('rigName', skeleton_file)
    strings.param('ragdollName', '')
    strings.param('behaviorFilename', behavior_file)

    values.param_array('wordVariableValues', [])
    values.param_array('quadVariableValues', [])
    values.param_array('variantVariableValues', [])

    # Field set/ORDER/values are those of vanilla `clutter\beehive\characters\
    # Character00.hkx` — the single-bone animated-object character.  This class
    # has NO `variableInitialValues` and NO `aiControlDriverInfo`: the value set
    # hangs off `characterPropertyValues`, the IK infos are NULL POINTERS (not
    # arrays), stringData/mirroredSkeletonInfo come AFTER them, and `scale` is
    # mandatory.  Getting this wrong made hkxcmd silently drop the
    # hkbVariableValueSet (visible as a missing class in the packfile's
    # __classnames__ table), and the object rendered nothing in-game.
    cdata.param_structs('characterControllerInfo', [
        [('capsuleHeight', '1.700000'), ('capsuleRadius', '0.400000'),
         ('collisionFilterInfo', 1), ('characterControllerCinfo', 'null')]])
    cdata.param('modelUpMS', '(0.000000 0.000000 1.000000 0.000000)')
    cdata.param('modelForwardMS', '(1.000000 0.000000 0.000000 0.000000)')
    cdata.param('modelRightMS', '(-0.000000 -1.000000 -0.000000 0.000000)')
    cdata.param_array('characterPropertyInfos', [])
    cdata.param_array('numBonesPerLod', [])
    cdata.param('characterPropertyValues', values.ref)
    cdata.param('footIkDriverInfo', 'null')
    cdata.param('handIkDriverInfo', 'null')
    cdata.param('stringData', strings.ref)
    cdata.param('mirroredSkeletonInfo', mirror.ref)
    cdata.param('scale', '1.000000')

    top.param_structs('namedVariants', [
        [('name', 'hkbCharacterData'), ('className', 'hkbCharacterData'),
         ('variant', cdata.ref)]])
    return pf.render(top)


#: Graph bool true while a sequence's state is active; a converted `IsAnimPlaying <group>` reads it.
PLAYING_VARIABLE = 'TES4IsAnimPlaying{}'

#: Event the engine raises from a sequence's `end` text key; vanilla Autoplay.hkx leaves AutoplayState on it.
END_EVENT = 'End'


def _transition_effect(pf):
    """The zero-length blend every transition uses, field for field vanilla's BlendingTransitionEffectGB."""
    fx = pf.add('hkbBlendingTransitionEffect')
    fx.param('variableBindingSet', 'null')
    fx.param('userData', 0)
    fx.param('name', 'BlendingTransitionEffectGB')
    fx.param('selfTransitionMode', 'SELF_TRANSITION_MODE_CONTINUE_IF_CYCLIC_BLEND_IF_ACYCLIC')
    fx.param('eventMode', 'EVENT_MODE_DEFAULT')
    fx.param('duration', f'{_BLEND_DURATION:.6f}')
    fx.param('toGeneratorStartTimeFraction', '0.000000')
    fx.param('flags', 0)
    fx.param('endMode', 'END_MODE_NONE')
    fx.param('blendCurve', 'BLEND_CURVE_SMOOTH')
    return fx


def _transition_array(pf, fx, rows) -> str:
    """An hkbStateMachineTransitionInfoArray of (event id, to state id) rows; its ref, or 'null' when empty."""
    if not rows:
        return 'null'
    arr = pf.add('hkbStateMachineTransitionInfoArray')
    arr.param_raw('transitions', '\n'.join(
        '<hkobject>\n'
        f'\t<hkparam name="triggerInterval">\n{_INTERVAL}\n\t</hkparam>\n'
        f'\t<hkparam name="initiateInterval">\n{_INTERVAL}\n\t</hkparam>\n'
        f'\t<hkparam name="transition">{fx.ref}</hkparam>\n'
        '\t<hkparam name="condition">null</hkparam>\n'
        f'\t<hkparam name="eventId">{ev}</hkparam>\n'
        f'\t<hkparam name="toStateId">{to}</hkparam>\n'
        '\t<hkparam name="fromNestedStateId">0</hkparam>\n'
        '\t<hkparam name="toNestedStateId">0</hkparam>\n'
        '\t<hkparam name="priority">0</hkparam>\n'
        f'\t<hkparam name="flags">{_TRANSITION_FLAGS}</hkparam>\n'
        '</hkobject>'
        for ev, to in rows), numelements=len(rows))
    return arr.ref


def _state_rows(sequences: list, exclude=None) -> list:
    """(event, state) rows reaching every sequence but `exclude`; a lone sequence keeps its self-transition.

    See: docs/commentary/asset_convert_animation.md#animated-object-behaviour-graphs
    """
    rows = [(j, j) for j in range(len(sequences)) if j != exclude]
    return rows or ([(exclude, exclude)] if exclude is not None else [])


def _sequence_generator(pf, name: str, sequence: str):
    """A BGSGamebryoSequenceGenerator playing `sequence` ('' = the authored rest pose); vanilla's three params only."""
    gen = pf.add('BGSGamebryoSequenceGenerator')
    gen.param('variableBindingSet', 'null')
    gen.param('userData', 0)
    gen.param('name', name)
    gen.param('pSequence', sequence)
    gen.param('eBlendModeFunction', 'BMF_NONE')
    gen.param('fPercent', '1.000000')
    return gen


def _playing_generator(pf, index: int, gen):
    """`gen` under a BSIsActiveModifier holding graph variable `index` true while it plays (vanilla bInJumpState)."""
    binds = pf.add('hkbVariableBindingSet')
    binds.param_raw('bindings', BINDING_TMPL.format(member='bIsActive0', var_index=index), numelements=1)
    binds.param('indexOfBindingToEnable', -1)
    iso = pf.add('BSIsActiveModifier')
    iso.param('variableBindingSet', binds.ref)
    iso.param('userData', 1)
    iso.param('name', f'IsActiveModifier{index:02d}')
    iso.param('enable', 'true')
    for i in range(5):
        iso.param(f'bIsActive{i}', 'false')
        iso.param(f'bInvertActive{i}', 'false')
    mg = pf.add('hkbModifierGenerator')
    mg.param('variableBindingSet', 'null')
    mg.param('userData', 1)
    mg.param('name', f'PlayingGenerator{index:02d}')
    mg.param('modifier', iso.ref)
    mg.param('generator', gen.ref)
    return mg


def _state(pf, name: str, state_id: int, generator_ref: str, transitions: str):
    """An hkbStateMachineStateInfo with its own transition array."""
    st = pf.add('hkbStateMachineStateInfo')
    st.param('variableBindingSet', 'null')
    st.param_array('listeners', [])
    st.param('enterNotifyEvents', 'null')
    st.param('exitNotifyEvents', 'null')
    st.param('transitions', transitions)
    st.param('generator', generator_ref)
    st.param('name', name)
    st.param('stateId', state_id)
    st.param('probability', '1.000000')
    st.param('enable', 'true')
    return st


def _states(pf, fx, sequences: list, end_event: int, clamped) -> list:
    """One state per sequence (event i -> state i, flagging its playing variable), then the Rest start state.

    A sequence in `clamped` leaves on `end_event` for its end pose's state (Rest when it has none), so its
    variable drops when it has played.
    See: docs/commentary/asset_convert_animation.md#animated-object-behaviour-graphs
    """
    states = []
    rest_id = len(sequences)
    for i, seq in enumerate(sequences):
        gen = _playing_generator(pf, i, _sequence_generator(pf, f'GamebryoSequenceGenerator{i:02d}', seq))
        pose = seq + END_POSE_SUFFIX
        after = sequences.index(pose) if pose in sequences else rest_id
        ends = seq in clamped and not seq.endswith(END_POSE_SUFFIX)
        rows = _state_rows(sequences, i) + ([(end_event, after)] if ends else [])
        states.append(_state(pf, seq, i, gen.ref, _transition_array(pf, fx, rows)))
    rest = _sequence_generator(pf, 'GamebryoSequenceGeneratorRest', '')
    states.append(_state(pf, 'Rest', rest_id, rest.ref,
                         _transition_array(pf, fx, _state_rows(sequences))))
    return states


def _state_machine(pf, graph_name: str, sequences: list, states: list, wildcard: str):
    """The object's one state machine, starting on its load sequence or Rest; looping is each sequence's own.

    See: docs/commentary/asset_convert_animation.md#animated-object-behaviour-graphs
    """
    sm = pf.add('hkbStateMachine')
    sm.param('variableBindingSet', 'null')
    sm.param('userData', 0)
    sm.param('name', f'{graph_name}SM')
    sm.param_raw('eventToSendWhenStateOrTransitionChanges', (
        '<hkobject>\n\t<hkparam name="id">-1</hkparam>\n'
        '\t<hkparam name="payload">null</hkparam>\n</hkobject>'))
    sm.param('startStateChooser', 'null')
    sm.param('startStateId', _start_state_id(sequences, len(sequences)))
    for field in ('returnToPreviousStateEventId', 'randomTransitionEventId',
                  'transitionToNextHigherStateEventId', 'transitionToNextLowerStateEventId', 'syncVariableIndex'):
        sm.param(field, -1)
    sm.param('wrapAroundStateId', 'false')
    sm.param('maxSimultaneousTransitions', 32)
    sm.param('startStateMode', 'START_STATE_MODE_DEFAULT')
    sm.param('selfTransitionMode', 'SELF_TRANSITION_MODE_NO_TRANSITION')
    sm.params.append(('states', ' '.join(s.ref for s in states), f'array:{len(states)}'))
    sm.param('wildcardTransitions', wildcard)
    return sm


def _graph_data(pf, events: list, variables: list):
    """hkbBehaviorGraphData: the event names and the BOOL `variables`, all starting false."""
    strings = pf.add('hkbBehaviorGraphStringData')
    strings.param_strings('eventNames', events)
    strings.param_array('attributeNames', [])
    strings.param_strings('variableNames', variables)
    strings.param_array('characterPropertyNames', [])
    values = pf.add('hkbVariableValueSet')
    values.param_structs('wordVariableValues', [[('value', 0)] for _ in variables])
    values.param_array('quadVariableValues', [])
    values.param_array('variantVariableValues', [])
    gdata = pf.add('hkbBehaviorGraphData')
    gdata.param_array('attributeDefaults', [])
    gdata.param_raw('variableInfos', '\n'.join(VARIABLE_INFO_TMPL.format(vtype='BOOL') for _ in variables),
                    numelements=len(variables))
    gdata.param_structs('characterPropertyInfos', [])
    gdata.param_structs('eventInfos', [[('flags', 0)] for _ in events])
    gdata.param_array('wordMinVariableValues', [])
    gdata.param_array('wordMaxVariableValues', [])
    gdata.param('variableInitialValues', values.ref)
    gdata.param('stringData', strings.ref)
    return gdata


def behavior_xml(graph_name: str, sequences: list, clamped=frozenset()) -> str:
    """State machine with one BGSGamebryoSequenceGenerator per NIF sequence.

    Each sequence name is an event, so PlayAnimation("<seq>") selects it, and a bool
    `TES4IsAnimPlaying<seq>` true while its state is active; a sequence in `clamped`
    ends its state at its `end` key (END_EVENT). SOUND_EVENT carries the NIF's sound keys.
    See: docs/commentary/asset_convert_animation.md#animated-object-behaviour-graphs
    """
    pf = HkxPackfile(first_id=100)
    clamped = frozenset(clamped) & set(sequences) if END_EVENT not in sequences else frozenset()
    events = list(sequences) + [SOUND_EVENT] + ([END_EVENT] if clamped else [])
    fx = _transition_effect(pf)
    states = _states(pf, fx, sequences, len(events) - 1, clamped)
    wildcard = _transition_array(pf, fx, [(i, i) for i in range(len(sequences))])
    sm = _state_machine(pf, graph_name, sequences, states, wildcard)
    gdata = _graph_data(pf, events, [PLAYING_VARIABLE.format(seq) for seq in sequences])
    graph = pf.add('hkbBehaviorGraph')
    graph.param('variableBindingSet', 'null')
    graph.param('userData', 0)
    graph.param('name', graph_name)
    graph.param('variableMode', 'VARIABLE_MODE_DISCARD_WHEN_INACTIVE')
    graph.param('rootGenerator', sm.ref)
    graph.param('data', gdata.ref)
    top = pf.add('hkRootLevelContainer')
    top.param_structs('namedVariants', [
        [('name', graph_name), ('className', 'hkbBehaviorGraph'), ('variant', graph.ref)]])
    return pf.render(top)


def generate_animobject_project(out_root: str, model_rel: str,
                                sequences: list, clamped=frozenset()) -> str:
    """Write the 4-file hkx tree for one animated object.

    out_root:  output meshes root (…/output/<plugin>/meshes)
    model_rel: NIF path relative to that root, e.g.
               'tes4/dungeons/chargen/prisonsecretwall01.nif'
    sequences: NiControllerSequence names in the converted NIF.
    clamped:   the names among them that play once (CycleType CLAMP).

    Returns the BGED value (data-relative path of the project hkx, backslashed)
    or '' when there is nothing to animate.
    """
    if not sequences:
        return ''

    # Ambient meshes use VANILLA'S OWN shared AutoPlay graph instead of a
    # generated per-mesh project.
    #
    # All 63 self-playing vanilla meshes (atronach skins, dragon-priest mist,
    # steam vents, the camera-attach weather effects) store
    # 'GenericBehaviors\\Autoplay.hkx' in their BGED; none ships a project of
    # its own.  Its four files are present in vanilla SSE, so pointing at it
    # ships nothing extra.
    #
    # Vanilla proves this graph drives SKINNED bone animation off a
    # single-bone rig, which is what an arena spectator needs:
    # effects\\trailerfx\\tfxdsflight.nif is non-actor, skinned over 17
    # bones, animates 13 NiTransformControllers, and runs on this graph.
    #
    # Read out of the live engine on a converted arena spectator
    # (2026-08-18): the graph binds, AutoplayState plays 'AutoPlay' to its
    # end, hands off to AutoLoopState, and 'AutoLoop' runs from there.
    #
    # Scoped to meshes whose sequences are ONLY ambient.  Anything a script
    # drives by name (Forward/Backward/SpecialIdle) keeps its generated
    # project: the shared graph has no state for those events, so
    # PlayAnimation() would have nothing to transition to.
    if all(seq in (_AUTOPLAY_SEQUENCE, _AUTOLOOP_SEQUENCE) for seq in sequences):
        return VANILLA_AUTOPLAY_BGED

    rel_dir = os.path.dirname(model_rel).replace('\\', '/')
    stem = os.path.splitext(os.path.basename(model_rel))[0]
    # Sibling folder per model, so two animated NIFs in one directory never
    # collide on Characters\Character01.hkx.
    proj_dir = os.path.join(out_root, *rel_dir.split('/'), stem + '_behavior')

    char_rel = os.path.join('Characters', 'Character01.hkx')
    behv_rel = os.path.join('Behaviors', 'Behavior00.hkx')
    skel_rel = os.path.join('CharacterAssets', 'Skeleton.hkx')

    targets = [
        # The bone is a placeholder, NOT a node in the NIF — always the vanilla
        # dummy name (see DUMMY_BONE).
        (os.path.join(proj_dir, skel_rel), skeleton_xml(DUMMY_BONE), True),
        (os.path.join(proj_dir, behv_rel), behavior_xml(stem, sequences, clamped), False),
        (os.path.join(proj_dir, char_rel),
         _character_xml(stem, behv_rel, skel_rel), False),
        (os.path.join(proj_dir, stem + '.hkx'), _project_xml(char_rel), False),
    ]
    for path, xml, is_skeleton in targets:
        xml_path = path + '.xml'
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(xml_path, 'w', encoding='ascii', errors='replace',
                  newline='\n') as f:
            f.write(xml)
        compile_hkx(xml_path, path)
        os.remove(xml_path)
        if is_skeleton:
            # hkxcmd writes a ZERO reference-pose quaternion; must be repaired
            # while the file is still WIN32 (the AMD64 output is not readable
            # back by hkxcmd, and the pose offset shifts once converted).
            fix_identity_quat(path)
        # SSE only loads 64-bit packfiles; must be the last step per hkx_xml.
        convert_hkx_to_amd64(path)

    # BGED is relative to meshes\, NOT data\ — the engine prepends "Meshes\%s"
    # itself.  A leading 'meshes\' here resolves to Meshes\meshes\... , the
    # project is never found, the object gets no animation graph and IS NEVER
    # RENDERED — while NifSkope, which never loads the hkx, shows it animating
    # perfectly.  Vanilla agrees: NocturnalsSecretDoor01 stores
    # 'Clutter\BlackPool\BlackPoolSecretDoor\NocturnalsSecretDoor01.hkx', and
    # our own working bow rig stores 'Weapons\Bow\BowProject.hkx'.
    bged = '/'.join([rel_dir, stem + '_behavior', stem + '.hkx'])
    return bged.replace('/', '\\')
