"""Assemble a whole `.psc` file from one parsed TES4 script.

`convert_standalone` was 991 lines and ~12 unnamed sequential phases sharing 34
mutable fields, with 136 `out.append` calls interleaved through them.  Nothing
said where one phase ended and the next began, so a change to the poll loop
could silently depend on state the block loop happened to leave behind.

Each phase is a named function here, and the ORDER is stated once in `build`.
A phase reads the `ScriptContext` and returns lines; it never reaches into a
later phase's state.
"""

import re
from dataclasses import replace

from script_convert.blocks import (BLOCK_MAP, BLOCK_TYPE_GUARDS,
                                   block_filter_guard, body_guard)
from script_convert.constants import (
    CONV_WALK_VAR, HALTED_VAR, LAST_ACTIVATOR_VAR, MENU_ID_NAMES, UDF_CALLER_PARAM, UDF_RESULT_VAR,
    POLL_BLOCKS, REF_SPECIFICITY, SLEEP_STATE_READS, TYPE_MAP,
    is_generated_script_type,
    safe_property_name, papyrus_script_name
)
from script_convert.command_rows import (
    COMMAND_ROWS, ACTOR_ONLY_FUNCTIONS, OBJREF_SHARED_FUNCTIONS
)
from script_convert import symbols as _symbols
from script_convert.conversation_sequence import hold_runs
from script_convert.player_revival import VIEW_NOTE, VIEW_VAR
from script_convert.poll_motion import GLIDE_GOALS, POLL_GLIDE, load_glides, relative_sets, scale_frame_fades
from script_convert.spin_stops import spin_stops
from script_convert.away_polls import pass_while_away
from script_convert.timer_chain import count_once
from script_convert.timer_limits import limit_timer_steps
from script_convert.effect_target import act_on_event_target
from script_convert.game_loads_falloutnv import load_helpers
from script_convert.held_receivers import call_on_copies
from script_convert.line_first import greeting_before_fight
from script_convert.movie_last import movie_last
from script_convert.remote_adds import pass_start, pass_waits, remote_adders
from script_convert.redress import armor_names, redress_runs
from script_convert.resolve import is_placed_object
from script_convert.held_package import end_holds
from script_convert.release_order import arrive_with_player, greet_after_stage, release_into_package
from script_convert.evp_window import pick_before_flip
from script_convert.poll_wake import wake_parts, wake_readers
from script_convert.stand_aside import aside_function, aside_waits
from script_convert.trigger_events import clocked, restart_on_entry, trigger_events
from script_convert.package_done import move_off_package, original_of_copy, package_done_events, repeats
from script_convert.poll_interval import counts_effect_frames, deleted_stop, rearm_interval
from script_convert.say_to_done import block_header as say_to_done_header
from script_convert.emit import script as _script
from script_convert.emit.expr import SWEEP_SITES, SWEEP_SLOTS
from script_convert.tes4 import nodes as N
from script_convert.unequip_guard import unequip_guard
from script_convert.unset_refs import aim_unset_at_self
from tes5_import.base.owned_records import DIALOGUE_OPEN_GLOBAL


# ---------------------------------------------------------------------------
# Assembly order
# ---------------------------------------------------------------------------

def build(conv, name: str, source: str, extends: str, editor_id: str) -> str:
    """Convert one standalone SCPT record to a full `.psc` file.

    The body converts before the declarations: resolving a name registers its
    property. Each run of writes into a holding script sits inside its hold, and
    an actor released and then given a script package gets both in one call.
    See: docs/commentary/script_convert.md#remote-write-runs
    """
    tree = _prepare(conv, name, source, extends, editor_id)
    extends = conv._script_extends
    body = udf(conv, tree, extends)
    body += poll(conv, tree, extends)
    body += events(conv, tree, extends, skip_poll=True)
    body += sleep_listener(conv, tree, extends)
    body += menu_blocks(conv, tree, extends)
    body += trap_hit(conv, tree, extends)
    body += door_relock(conv, tree, extends)
    body = lifecycle(conv, tree, extends, body)
    body = block_activation(conv, tree, extends, body)
    body = unequip_guard(conv, fall_damage(conv, extends, body))
    body += helpers(conv) + load_helpers(conv.sc, extends)
    body += chargen_latch(conv)
    body += stage_latches(conv)
    body += quest_restart(conv, tree, extends, name) + aside_function(conv)
    body = halt_guards(conv, body)
    body = greeting_before_fight('\n'.join(body).split('\n'))
    body = movie_last(greet_after_stage(release_into_package(arrive_with_player(body))))
    body = redress_runs(body, armor_names(conv.sc.property_refs))
    if conv.xref:
        body = wake_readers(pick_before_flip(hold_runs(body, conv.xref.holds), conv.xref, conv.sc.edid),
                            conv, extends)
        body = end_holds(conv, body)
    body = pass_while_away(body, extends) + remote_adders(conv, tree, editor_id)

    out = list(header(conv, name, extends, editor_id))
    out += properties(conv, tree)
    out += call_on_copies(act_on_event_target(body), variable_properties(conv, tree))
    return '\n'.join(out)


# ---------------------------------------------------------------------------
# Loading: symbols and facts
# ---------------------------------------------------------------------------

def _prepare(conv, name: str, source: str, extends: str, editor_id: str):
    """Parse the script and load the context: symbols, then facts.

    A script calling Actor-only functions on a bare Self becomes an Actor script, unless a record it sits on is a
    known non-actor (`sc.on_object`), which Papyrus would then refuse to bind.
    See: docs/commentary/script_convert.md#extends-inference
    """
    conv.sc.edid = editor_id or name
    conv.sc.can_halt = True
    if extends == 'ObjectReference' and not conv.sc.on_object:
        extends = conv._infer_extends(source, extends)
    conv._script_extends = extends

    conv._parse_source(source)
    tree = conv._tree
    _load_symbols(conv, tree, editor_id)
    _load_facts(conv, tree)
    _promote_actor_locals(conv, tree)
    _promote_assigned_actors(conv, tree)
    _preresolve_owners(conv, tree)
    return tree


def _preresolve_owners(conv, tree) -> None:
    """Type every cross-script OWNER before any statement converts.

    `set target to DAHermaeusMora.target` is the FIRST line of its body, so
    the property that names the other script was not typed yet when the
    assignment asked what the member's type was -- the answer came back empty
    and the ObjectReference-into-Actor downcast was skipped.  Resolving the
    owners up front makes the answer independent of statement order.
    """
    for body in ([tree.preamble, tree.body]
                 + [b.body for b in tree.blocks] if tree else []):
        for expr in N.walk_exprs_in(body):
            owner = getattr(expr, 'owner', None)
            name = getattr(owner, 'name', '')
            if name and conv.xref and conv.xref.is_quest_ref(name):
                conv._convert_ref(name, conv._script_extends)


def _promote_actor_locals(conv, tree) -> None:
    """Retype a `ref` local the body calls an ACTOR-only method on.

    TES4 is untyped, so `ref target` holds whatever the script puts in it; the
    Papyrus declaration has to commit, and calling `EvaluatePackage` on the
    variable means it is an Actor.  This runs BEFORE emission because the
    assignment that fills the variable is converted first, and the downcast it
    needs (`GetLinkedRef() as Actor`) depends on the answer.
    """
    sc = conv.sc
    for body in ([tree.preamble, tree.body]
                 + [b.body for b in tree.blocks] if tree else []):
        for expr in N.walk_exprs_in(body):
            # BOTH shapes name a subject: `target.GetDead` parses as a Member
            # (owner + name) and `target.SetActorValue x` as a Call with a
            # receiver.  Checking only the receiver missed every zero-argument
            # member form, which is how most actor tests are written.
            owner = getattr(expr, 'receiver', None) or getattr(
                expr, 'owner', None)
            name = getattr(owner, 'name', '')
            if not name:
                continue
            called = (expr.called or '') if expr.called else ''
            # A call promotes when it RESOLVES ITS SUBJECT AS AN ACTOR --
            # either the name is actor-only, or its row says so (`subj` ACTOR
            # or AV, which is what makes `myActivator.GetIsReference` an
            # actor).  Promoting on ANY known command over-fires:
            # `gate01.playgroup` is a command on a DOOR, and declaring
            # `Actor Property gate01` then cannot hold the door it is assigned.
            row = COMMAND_ROWS.get(called)
            actorish = (called in ACTOR_ONLY_FUNCTIONS
                        or (row is not None and row.subj in ('ACTOR', 'AV')))
            if not actorish or called in OBJREF_SHARED_FUNCTIONS:
                continue
            low = name.lower()
            if sc.var_types.get(low) == 'ObjectReference' and low not in sc.object_refs:
                sc.var_types[low] = 'Actor'
                sc.var_types[safe_property_name(name).lower()] = 'Actor'


def _load_symbols(conv, tree, editor_id: str) -> None:
    """Declared variables: their names, their types and their renames."""
    sc = conv.sc
    edid_low = (editor_id or '').lower()
    for var in (tree.variables if tree else ()):
        vname, vtype = var.name, var.vtype
        safe = safe_property_name(vname)
        # BOTH spellings: the body still writes the variable the TES4 way, and
        # a name that collides with a TES4 command (DiveRockScript's `short
        # message`) is only recognised as a variable -- rather than compiled as
        # that command -- if the ORIGINAL spelling is in this set.
        sc.local_vars.add(vname.lower())
        sc.local_vars.add(safe.lower())

        ptype = TYPE_MAP.get(vtype.lower(), 'Int')
        # A `ref` the export proved is used as an integer is an Int here: TES4
        # let a script store either in the same slot.
        # BOTH spellings: the graph keys on the AUTHORED name while the
        # declaration carries the Papyrus-safe one, and a renamed variable
        # (`ref faction` -> `myFaction`) matched neither table under one alone.
        keys = {(edid_low, safe.lower()), (edid_low, vname.lower())}
        if ptype == 'ObjectReference' and edid_low and conv.xref:
            if keys & conv.xref.ref_as_int:
                ptype = 'Int'
            elif keys & conv.xref.ref_as_base_form:
                # ANOTHER script assigns a base record into this `ref`, which
                # the local pass cannot see -- it reads only this body.  Form
                # is the permissive handle both sides accept; a unanimous
                # narrower type still upgrades it in `_narrow_ref_types`.
                ptype = 'Form'
        sc.var_types[safe.lower()] = ptype
        sc.var_types[vname.lower()] = ptype
        # A DECLARED variable outranks anything the SCRO preload guessed for
        # the same name.  `_preload_scro_refs` runs first and types a name off
        # the record it binds, so DABoethiaCageOpenScript01's `Short
        # Salutation` -- which shares its name with the topic the script says
        # -- arrived here already typed `Topic`, and `Salutation = 1` then
        # compared a Topic against an Int.
        if safe in sc.property_refs and sc.property_refs[safe] != ptype:
            sc.property_refs[safe] = ptype

        # Compare CASE-SENSITIVELY: the `temp` -> `Temp` rename (which dodges
        # the compiler's ::temp* scratch-register namespace) differs only in
        # case, and a case-insensitive test skipped it -- leaving the
        # declaration renamed but every reference pointing at the old name.
        if safe != vname:
            sc.var_renames[vname.lower()] = safe

    _narrow_ref_types(conv, tree)


def _narrow_ref_types(conv, tree) -> None:
    """Retype each `ref` from what the body DOES with it.

    TES4's one `ref` type covers placed references, base records and integer
    flags, so the declaration says nothing: `ref weapon` assigned from
    `GetEquippedObject` is a Weapon, and Papyrus refuses the implicit
    conversion in both directions.  `symbols.resolve_ref_types` answers this
    from the tree BEFORE emission, so each declaration is written once and
    nothing downstream repairs it.
    """
    sc = conv.sc
    refs = {low for low, t in sc.var_types.items()
            if t in ('ObjectReference', 'Form')}
    if not refs or tree is None:
        return
    stmts = [st for block in tree.blocks for st in N.walk_stmts(block.body)]
    usage = _symbols.scan_var_usage(stmts, refs, conv.type_of)
    iterators = _symbols.foreach_iterators(stmts)
    sc.ref_sources = {k: v for k, v in _symbols.assignment_sources(usage).items()
                      if k not in iterators}
    sc.object_refs = {k for k, use in usage.items()
                      if any(is_placed_object(conv.xref, n) for n in use.identity_refs)}
    narrowed = _symbols.resolve_ref_types(
        stmts, refs, conv.type_of, conv._base_record_type, usage)
    for low, ptype in narrowed.items():
        if ptype == 'Actor' and low in sc.object_refs:
            continue
        for spelling in (low, safe_property_name(low).lower()):
            sc.var_types[spelling] = ptype
        safe = safe_property_name(low)
        if safe in sc.property_refs:
            sc.property_refs[safe] = ptype
    aim_unset_at_self(conv, tree, usage, iterators)


def _load_facts(conv, tree) -> None:
    """Feature flags, derived from the TREE rather than from the source text.

    A regex over the source matched inside comments and string literals: the
    old `\\btimer\\b` scan fired on `; count down timer` while missing the real
    `convTimer`, so 122 scripts polled at the wrong interval.
    """
    sc = conv.sc
    bodies = [tree.preamble, tree.body] + [b.body for b in tree.blocks] \
        if tree else []
    exprs = [e for b in bodies for e in N.walk_exprs_in(b)]
    called = {e.called for e in exprs if e.called}
    # A DECLARATION counts too: `Float Timer` means the script has a timer
    # even before any statement reads it.
    declared = {v.name.lower() for v in tree.variables} if tree else set()
    names = called | declared
    btypes = {b.btype.lower() for b in tree.blocks} if tree else set()

    sc.suppressed_fall_damage = 'resetfalldamagetimer' in called
    _load_time_facts(sc, tree, called, btypes)
    sc.uses_timer = 'timer' in names
    sc.uses_say = bool(called & {'say', 'sayto'})
    sc.starts_talk = 'startconversation' in called
    sc.shows_box = 'messagebox' in called
    sc.uses_say_timer = any(
        isinstance(st, N.Assign)
        and any(e.called in ('say', 'sayto')
                for e in N.walk_expr(st.value) if e.called)
        for b in bodies for st in N.walk_stmts(b))
    # The hour-boundary guard: `GameHour >= 23.98`.
    sc.uses_hour_window = any(
        isinstance(e, N.BinOp) and e.op in ('>=', '<=')
        and e.left.called == 'gamehour'
        and isinstance(e.right, N.Literal) and '.' in e.right.text
        for e in exprs)

    blocks = tree.blocks if tree else []
    # A bare `begin MenuMode` merges into the GameMode poll, so it needs the
    # OnUpdate loop even when the script has no GameMode block of its own.
    sc.has_gamemode = any(
        b.btype.lower() == 'gamemode'
        or (b.btype.lower() == 'menumode' and not str(b.filter or '').strip()
            and not _reads_sleep_state(b.body))
        for b in blocks)
    sc.has_menumode = any(b.btype.lower() == 'menumode' for b in blocks)
    sc.has_scripteffectupdate = any(
        b.btype.lower() == 'scripteffectupdate' for b in blocks)


def _load_time_facts(sc, tree, called: set, btypes: set) -> None:
    """Does the poll measure real elapsed time, and does it move references?

    A poll that moves glides each step over the MEASURED gap between passes,
    so it measures one too.  The elapsed variable is typed so a TES4 `short`
    timer decremented by it gets its `as Int` cast.
    """
    sc.uses_getsecondspassed = 'getsecondspassed' in called
    sc.deletes_refs = 'markfordelete' in called
    polls = [b for b in (tree.blocks if tree else ())
             if b.btype.lower() in POLL_BLOCKS]
    sc.moves_in_poll = any(e.called in ('setpos', 'setangle', 'rotate')
                           for b in polls for e in N.walk_exprs_in(b.body))
    sc.counts_effect_frames = counts_effect_frames(polls)
    sc.relative_sets = relative_sets(polls) if sc.moves_in_poll else {}
    sc.spin_stops = spin_stops(polls) if sc.moves_in_poll else {}
    floats = {v.name.lower() for v in (tree.variables if tree else ()) if v.vtype.lower() == 'float'}
    fades = scale_frame_fades(polls, floats) + limit_timer_steps(polls)
    sc.gsp_realtime = sc.moves_in_poll or fades > 0 or bool(
        (called & {'getsecondspassed', 'scripteffectelapsedseconds'})
        and (btypes & {'gamemode', 'scripteffectupdate'}))
    if sc.gsp_realtime:
        sc.var_types['tes4_secondspassed'] = 'Float'
        sc.var_types['tes4_lasttick'] = 'Float'


def _reads_sleep_state(body) -> bool:
    """Does this block body test the player's sleep state?"""
    return any(e.called in SLEEP_STATE_READS for e in N.walk_exprs_in(body) if e.called)


# ---------------------------------------------------------------------------
# Declarations
# ---------------------------------------------------------------------------

def header(conv, name: str, extends: str, editor_id: str) -> list:
    """The ScriptName line and the conversion docstring.

    Value-typed TES4 script variables must be readable by the engine's
    condition system: GetVMScriptVariable/GetVMQuestVariable (629/630) look up
    the mangled `::<name>_var` backing variable, which exists in the .pex only
    when BOTH the script and the auto-property carry the Conditional flag.
    Without it every converted GetScriptVariable/GetQuestVariable condition
    silently fails ("Unable to find variable ::X_var on any VM scripts").
    """
    conditional = any(t in ('Int', 'Float', 'Bool')
                      for t in conv.sc.var_types.values())
    flag = ' Conditional' if conditional else ''
    return [f'ScriptName {papyrus_script_name(name)} extends {extends}{flag}',
            f'{{Converted from TES4: {editor_id or name}}}',
            '']


def _udf_param_names(tree) -> set:
    """Lowercased names an OBSE `begin Function{a, b}` takes as parameters."""
    params = set()
    for block in (tree.blocks if tree else ()):
        if block.btype.lower() == 'function':
            for name in _udf_params(block.filter):
                params.add(name.lower())
                params.add(safe_property_name(name).lower())
    return params


def variable_properties(conv, tree) -> list:
    """(property, Papyrus type) of every TES4 variable, as its script declares it.

    A UDF's parameters are not properties: the parameter would shadow the
    property while callers write neither.  Of the two type tables the MORE
    SPECIFIC wins -- `_resolve_self_ref` upgrades the property, the pre-pass
    the variable, and either can be the one that knows.
    """
    params = _udf_param_names(tree)
    out, seen = [], set()
    for var in (tree.variables if tree else ()):
        safe = safe_property_name(var.name)
        low = safe.lower()
        if low in seen or low in params:
            continue
        seen.add(low)
        out.append((safe, _specific(conv.sc.property_refs.get(safe),
                                    conv.sc.var_types.get(low, 'Int'))))
    return out


def properties(conv, tree) -> list:
    """The script's variables, then every external record the body named, as auto-properties.

    The external ones -- a quest, a faction, a sound -- are discovered WHILE
    the body converts rather than from the declarations; missing them left the
    emitted name undefined and failed the whole script to compile.
    """
    kept = variable_properties(conv, tree)
    out = [_declare(name, ptype) for name, ptype in kept]
    seen = {name.lower() for name, _t in kept} | _udf_param_names(tree)
    for prop, ptype in sorted(conv.sc.property_refs.items()):
        low = prop.lower()
        if low in seen or not prop.isidentifier():
            continue
        seen.add(low)
        out.append(_declare(prop, ptype))
    if out:
        out.append('')
    return out


def _repeats_stages(conv, script: str) -> bool:
    """Whether a quest on Papyrus script `script` allows repeated stages."""
    return any(conv.xref.get_quest_script_type(quest) == script for quest in conv.xref.repeat_stage_quests)


def quest_restart(conv, tree, extends: str, name: str) -> list:
    """`TES4Start(quest)` and `TES4SetStage(quest, stage)`, keeping TES4 variables.

    TES4 kept the variables of a stopped quest. A done stage starts no quest
    unless stages may repeat. A slow poll passes first after the starting stage.
    See: docs/commentary/script_convert.md#stopquest-converts-stop-run-bit
    See: docs/commentary/script_convert.md#setstage-start-keeps-variables
    See: docs/commentary/script_convert.md#setstage-re-evaluates-alias-packages
    See: docs/commentary/script_convert.md#the-first-pass-sees-the-starting-stage
    """
    if extends != 'Quest':
        return []
    slow = conv.sc.has_gamemode and conv.sc.quest_delay <= 0
    kept = variable_properties(conv, tree)
    script = papyrus_script_name(name)
    out = ['', f'Function TES4Start({script} akQuest) Global']
    out += [f'  {ptype} v{i} = akQuest.{prop}' for i, (prop, ptype) in enumerate(kept)]
    out.append('  akQuest.Start()')
    out += [line for i, (prop, ptype) in enumerate(kept) for line in _restore_if_reset(prop, ptype, i)]
    out += ['EndFunction', '',
            f'Bool Function TES4SetStage({script} akQuest, Int aiStage) Global']
    out += ['  Bool TES4_started = !akQuest.IsRunning()', '  If TES4_started'] if slow else ['  If !akQuest.IsRunning()']
    out += [] if _repeats_stages(conv, script) else ['    If akQuest.GetStageDone(aiStage)',
                                                     '      Return False',
                                                     '    EndIf']
    settling = _settling(conv, script)
    first_pass = ['  If TES4_started', '    akQuest.RegisterForSingleUpdate(0.5)', '  EndIf'] if slow else []
    out += ['    TES4Start(akQuest)', '  EndIf'] + settling[:-1] + first_pass + settling[-1:]
    return out + ['EndFunction'] + (_settle_pair(conv.sc.gsp_realtime) if conv.xref.fragment_stages_of(script) else [])


#: The value Start() resets a variable of each Papyrus type to; an object type resets to None.
_RESET_VALUES = {'Int': '0', 'Float': '0.0', 'Bool': 'False', 'String': '""'}


def _restore_if_reset(prop: str, ptype: str, index: int) -> list:
    """TES4Start's write-back of copy `v<index>`, only while `prop` still holds its reset value.

    See: docs/commentary/script_convert.md#setstage-start-keeps-variables
    """
    reset = _RESET_VALUES.get(ptype, 'None')
    return [f'  If akQuest.{prop} == {reset}', f'    akQuest.{prop} = v{index}', '  EndIf']


def _settle_pair(clocked: bool) -> list:
    """A quest script's record of the stage fragment it has asked for and not yet seen finish.

    With `clocked` (the poll counts real seconds), the fragment's end restarts the count: TES4 ran
    a stage's result inside the frame, so a timer the fragment sets loses none of its time.
    See: docs/commentary/script_convert.md#a-stage-fragment-runs-before-its-poll
    """
    restart = ['    TES4_LastTick = Utility.GetCurrentRealTime()'] if clocked else []
    return (['', 'Int TES4_settling = -1', 'Float TES4_settlingAt', '',
             'Function TES4StagePending(Int aiStage)', '  TES4_settling = aiStage',
             '  TES4_settlingAt = Utility.GetCurrentRealTime()', 'EndFunction', '',
             'Function TES4StageRan(Int aiStage)', '  If TES4_settling == aiStage', '    TES4_settling = -1']
            + restart + ['  EndIf', 'EndFunction'])


def _settling(conv, script: str) -> list:
    """TES4SetStage's SetStage, noting a stage whose fragment its own poll must wait for.

    See: docs/commentary/script_convert.md#a-stage-fragment-runs-before-its-poll
    """
    stages = conv.xref.fragment_stages_of(script)
    set_stage = ['  Bool TES4_done = akQuest.SetStage(aiStage)', '  TES4Polyfill.StageSet(akQuest)', '  Return TES4_done']
    if not stages:
        return set_stage
    test = ' || '.join(f'aiStage == {stage}' for stage in stages)
    return ([f'  If {test}', '    akQuest.TES4StagePending(aiStage)', '  EndIf'] + set_stage[:2]
            + ['  If !TES4_done', '    akQuest.TES4StageRan(aiStage)', '  EndIf', set_stage[2]])


def _declare(name: str, ptype: str) -> str:
    """One auto-property declaration.

    Value types carry `Conditional` so the engine's condition system can read
    the backing `::<name>_var` (GetVMScriptVariable 629/630); without it every
    converted GetScriptVariable condition silently fails.

    A Float is INITIALISED.  Papyrus defaults an uninitialised Float property
    to None rather than 0.0, so arithmetic on one before its first write reads
    as a type error -- TES4 started every declared variable at 0.
    """
    flag = ' Conditional' if ptype in ('Int', 'Float', 'Bool') else ''
    init = ' = 0.0' if ptype == 'Float' else ''
    return f'{ptype} Property {name}{init} Auto{flag}'


# ---------------------------------------------------------------------------
# Blocks
# ---------------------------------------------------------------------------

def udf(conv, tree, extends: str) -> list:
    """The `TES4Call` function an OBSE `begin Function{a, b}` script exposes.

    OBSE's user-defined function is a whole SCRIPT whose Function block is its
    body; callers reach it as `Call <ScriptName> args`, which converts to
    `<prop>.TES4Call(args)` on a property typed as that script.  Without this
    the callee declares no such function and every call site fails to compile
    (378 Nehrim failures, `GlobalScriptItemRequiredToUse` among them).

    The body converts BEFORE the parameters are typed: a TES4 `ref` is an
    untyped handle and the declaration alone is too weak to pick a Papyrus
    type.  `GlobalScriptAddSpellIfNotOwned` takes a `ref` every caller fills
    with a Spell; typing it ObjectReference rejects all its call sites, so the
    usage-driven inference runs first and its answer is read here.
    """
    block = next((b for b in (tree.blocks if tree else ())
                  if b.btype.lower() == 'function'), None)
    if block is None:
        return []
    params = _udf_params(block.filter)
    conv.sc.udf_params = {p.lower() for p in params}
    conv.sc.in_udf = True
    _script.emit_body(conv, block.body, extends, 1)
    # Record each parameter's final type BEFORE rendering the body's casts:
    # the widening to `Form` happens here, and a `type_of` that still answered
    # ObjectReference skipped the downcast the wider handle needs.
    types = [_param_type(conv, p) for p in params]
    for name, ptype in zip(params, types):
        for spelling in (name.lower(), safe_property_name(name).lower()):
            conv.sc.var_types[spelling] = ptype
    lines = [_SELF_RE.sub(UDF_CALLER_PARAM, line)
             for line in _script.emit_body(conv, block.body, extends, 1)]
    conv.sc.in_udf = False
    sig = ', '.join([f'ObjectReference {UDF_CALLER_PARAM}']
                    + ['%s %s' % (ptype, safe_property_name(name))
                       for name, ptype in zip(params, types)])
    conv.sc.udf_signature = ['ObjectReference'] + types
    if not conv.sc.udf_returns:
        return ['Function TES4Call(%s)' % sig] + lines + ['EndFunction', '']
    return _returning_udf(conv.sc.udf_return_type, sig, lines)


#: `Self` as a whole word, which in a user function's body is its calling reference.
_SELF_RE = re.compile(r'\bSelf\b')


def _returning_udf(rtype: str, sig: str, lines: list) -> list:
    """`TES4Call` returning the `SetFunctionValue` result, at its end and every `return`.

    See: docs/commentary/script_convert.md#set-function-value
    """
    init = {'Int': '0', 'Float': '0.0', 'String': '""', 'Bool': 'False'}.get(rtype, 'None')
    tail = [] if lines and lines[-1].strip().startswith('Return') \
        else [f'  Return {UDF_RESULT_VAR}']
    return ([f'{rtype} Function TES4Call({sig})', f'  {rtype} {UDF_RESULT_VAR} = {init}']
            + lines + tail + ['EndFunction', ''])


def _param_type(conv, name: str) -> str:
    """The Papyrus type for one UDF parameter.

    Only a `ref` is ambiguous enough for usage to override the declaration --
    Int and Float came from an explicit TES4 type and mean what they say.  A
    `ref` with no usage evidence becomes `Form`, the permissive handle, so a
    caller passing any record still compiles.  `Form` counts as ambiguous too:
    it is what the cross-script `ref_as_base_form` pre-declaration leaves
    behind, and returning it unchanged typed `mwGetFactionWitnessesFunc`'s
    parameter Form while the body passed it to IsInFaction.
    """
    safe = safe_property_name(name)
    declared = conv.sc.var_types.get(name.lower(), 'Int')
    if declared not in ('ObjectReference', 'Form'):
        return declared
    return (conv.sc.var_types.get(safe.lower())
            if conv.sc.var_types.get(safe.lower()) not in
            (None, 'ObjectReference', 'Form')
            else conv.sc.property_refs.get(safe)
            or conv.sc.property_refs.get(safe.lower()) or 'Form')


def _udf_params(block_filter: str) -> list:
    """Parameter names from an OBSE `begin Function{a, b}` header.

    OBSE accepts either separator and Nehrim uses both -- `Function{ ItemType,
    ItemAmount }` and `Function{ refRuneSpell levelRequired}`.  Splitting on
    the comma alone read the second as ONE parameter, so the emitted signature
    took 1 argument where every caller passed 2 (170 arity failures).
    """
    text = (block_filter or '').strip().strip('{}').replace(',', ' ')
    return text.split()


def _block_body(conv, tree, block, extends: str, event: str) -> list:
    """One block's statements, emitted inside `event`, whose parameters name what a bare `GetActionRef` means."""
    conv._current_event = event
    goals = load_glides(conv.sc, block, extends)
    body = _script.emit_body(conv, _picked_up_once(conv, tree, block), extends, 1)
    conv._current_event = conv.sc.glide_secs = ''
    return goals + body if body else body


def events(conv, tree, extends: str, skip_poll: bool = False) -> list:
    """One Papyrus event per TES4 block, duplicates merged.

    Papyrus forbids two events of the same name, but TES4 allows several blocks
    of one type guarded on different parameters (two OnContainerChanged blocks
    with different filters), so same-typed blocks merge into one event whose
    body is the guarded arms in source order.
    """
    merged, order, done_guards = {}, [], []
    for block in (tree.blocks if tree else ()):
        header = say_to_done_header(block) or BLOCK_MAP.get(block.btype.lower())
        if header is None or (skip_poll and header[0] == 'Event OnUpdate()'):
            continue
        if block.btype.lower() == 'menumode':
            # Every MenuMode fate is handled elsewhere: the poll absorbs the
            # bare bookkeeping bodies, `sleep_listener` takes the sleep idiom,
            # and a menu-ID block has no convertible trigger at all.
            continue
        consumes = (block.btype.lower() == 'onactivate'
                    and _consumes_activation(conv, tree))
        body = _block_body(conv, tree, block, extends, header[0])
        if not body and not consumes:
            continue
        body = move_off_package(block, _guarded(conv, block, clocked(body)), extends)
        if consumes:
            body = door_preamble(conv, extends, _names_npc_user(body)) + body + user_rethinks(extends)
        if block.btype.lower() == 'onactivate':
            body = gate_capture(conv, tree, extends) + body
        done_guards += [g for g in [repeats(conv, block)] if g]
        if header not in merged:
            merged[header] = []
            order.append(header)
        merged[header] += body

    out = (_carried_read(conv, tree, extends, merged, order)
           + _record_last_activator(conv, merged, order)
           + _track_holder(conv, tree, merged, order))
    trigger, entry = BLOCK_MAP['ontrigger'], BLOCK_MAP['ontriggerenter']
    restart_on_entry(merged.get(trigger, []), merged.get(entry, []))
    for header in order:
        opener, closer = header
        if header == trigger:
            out += trigger_events(opener, closer, merged[header], entry in merged)
        elif header == BLOCK_MAP['onpackagedone']:
            out += package_done_events(header, merged[header], done_guards, extends, original_of_copy(conv, tree))
        else:
            out += [opener] + merged[header] + [closer, '']
    return out


def _record_last_activator(conv, merged: dict, order: list) -> list:
    """Declare the last-activator variable and record it first thing in OnActivate.

    Only when another event read it (`sc.uses_last_activator`).
    See: docs/commentary/script_convert.md#last-activator
    """
    if not conv.sc.uses_last_activator:
        return []
    header = BLOCK_MAP['onactivate']
    if header not in merged:
        merged[header] = []
        order.append(header)
    merged[header][:0] = [f'  {LAST_ACTIVATOR_VAR} = akActionRef']
    return [f'ObjectReference {LAST_ACTIVATOR_VAR}', '']


#: Container holding a carried object, None while it lies in the world.
_HOLDER_VAR = 'TES4_Holder'

#: Skyrim's "this book was opened" event, wherever the book is.
_ON_READ = ('Event OnRead()', 'EndEvent')

#: Set by OnActivate, consumed by the OnRead that activation's own book-open raises.
_READ_BY_ACTIVATE_VAR = 'TES4_ReadByActivate'

#: Events that reach a carried object, each with the lines recording its holder.
_HOLDER_EVENTS = (
    (BLOCK_MAP['onadd'], (f'  {_HOLDER_VAR} = akNewContainer',)),
    (BLOCK_MAP['onequip'], (f'  {_HOLDER_VAR} = akActor',)),
)


def is_self_activate(stmt) -> bool:
    """Is this statement a bare `Activate` -- the object activating itself?"""
    return (isinstance(stmt, N.ExprStmt) and stmt.expr.called == 'activate'
            and stmt.expr.receiver is None)


def _without_self_activate(stmts: list) -> list:
    """`stmts` with every bare `Activate` removed, nested bodies included."""
    out = []
    for st in stmts:
        if is_self_activate(st):
            continue
        if isinstance(st, N.If):
            st = replace(st, body=_without_self_activate(st.body),
                         elifs=[(c, _without_self_activate(b), ln)
                                for c, b, ln in st.elifs],
                         orelse=_without_self_activate(st.orelse))
        elif isinstance(st, N.While):
            st = replace(st, body=_without_self_activate(st.body))
        out.append(st)
    return out


def _picked_up_once(conv, tree, block) -> list:
    """The block's body, less the `Activate` that would pick an item up again or switch a radio back.

    See: docs/commentary/script_convert.md#an-item-is-picked-up-once
    """
    if block.btype.lower() != 'onactivate' or not conv.sc.picked_up or _consumes_activation(conv, tree):
        return block.body
    return _without_self_activate(block.body)


def _carried_read(conv, tree, extends: str, merged: dict, order: list) -> list:
    """Run a book's reading OnActivate from OnRead when no world activation opened it.

    A book OnActivate with a bare `Activate` means "the player read this" but
    misses an inventory read or perk take; OnRead sees every read.  A flag
    skips the read OnActivate's own book-open raises.  The opening `Activate`
    is dropped; a polling script then waits out the menu and runs one poll
    pass, as TES4 GameMode ran on the first frame after it.
    """
    blocks = [b for b in (tree.blocks if tree else ())
              if b.btype.lower() == 'onactivate'
              and any(is_self_activate(st) for st in N.walk_stmts(b.body))]
    if not conv.sc.on_book or not blocks:
        return []
    body = []
    conv._current_event = _ON_READ[0]
    for block in blocks:
        body += _guarded(conv, block, _script.emit_body(
            conv, _without_self_activate(block.body), extends, 1))
    conv._current_event = ''
    merged[BLOCK_MAP['onactivate']][:0] = [
        f'  {_READ_BY_ACTIVATE_VAR} = akActionRef == Game.GetPlayer()']
    held, after = [], []
    if _carried(conv):
        held = [f'    {_HOLDER_VAR} = Game.GetPlayer()']
        after = ['    Utility.Wait(0.001)', '    OnUpdate()']
    merged[_ON_READ] = ([f'  If {_READ_BY_ACTIVATE_VAR}',
                         f'    {_READ_BY_ACTIVATE_VAR} = False', '  Else']
                        + held
                        + ['    ObjectReference akActionRef = Game.GetPlayer()']
                        + [f'  {line}' for line in body] + after + ['  EndIf'])
    order.append(_ON_READ)
    return [f'Bool {_READ_BY_ACTIVATE_VAR}', '']


def _track_holder(conv, tree, merged: dict, order: list) -> list:
    """Declare the holder variable; every `_HOLDER_EVENTS` event records it and re-arms the poll.

    TES4 ran a carried item's GameMode block from the holder's inventory, so a
    body that finishes only after pickup (read, then take) still runs, and a
    poll that died while carried restarts on the next equip (a read: see
    `_carried_read`).  A bare MenuMode block then runs in-event while the menu
    stays open (`_menu_pass_loop`).

    See: docs/commentary/script_convert.md#carried-items-and-read-books
    """
    if not _carried(conv):
        return []
    arm = _arm(conv, conv._get_update_interval(), True)
    passes = [f'  {_MENU_PASSES}()'] if _menu_passes(conv, tree) else []
    passes += [f'  {_CARRIED_PASSES}()'] if _carried_passes(conv) else []
    for header, holder in _HOLDER_EVENTS:
        if header not in merged:
            merged[header] = []
            order.append(header)
        merged[header][:0] = list(holder) + arm
        merged[header] += passes
    return [f'ObjectReference {_HOLDER_VAR}', '']


def helpers(conv) -> list:
    """The synthesised helpers this script's own conversions asked for."""
    out = []
    out += conv.get_cell_family_helpers()
    out += conv._emit_button_helpers()
    out += notify_helper(conv)
    return out


#: Seconds a Skyrim notification stays up: hudmenu.swf's MessageText clip is 80 frames at 24 fps.
NOTIFICATION_SECONDS = 80 / 24


def notify_helper(conv) -> list:
    """TES4_Notify: a `Message` re-sent while its text is still on screen is dropped.

    TES4 `Message` rewrites the one HUD line; Skyrim queues every notification.

    See: docs/commentary/script_convert.md#message-rewrites-one-line
    """
    if not conv.sc.uses_notify:
        return []
    return [
        '',
        'String TES4_NoteText',
        'Float TES4_NoteAt',
        '',
        'Function TES4_Notify(String asText)',
        '  Float TES4_since = Utility.GetCurrentRealTime() - TES4_NoteAt',
        f'  If asText != TES4_NoteText || TES4_since >= {NOTIFICATION_SECONDS:.2f} || TES4_since < 0.0',
        '    TES4_NoteText = asText',
        '    TES4_NoteAt = Utility.GetCurrentRealTime()',
        '    Debug.Notification(asText)',
        '  EndIf',
        'EndFunction',
    ]


#: The insurance arm's interval.  Long ON PURPOSE -- see `poll`.
_INSURANCE_SECS = '5.0'


def poll(conv, tree, extends: str) -> list:
    """The OnUpdate loop that replaces TES4's per-frame `begin GameMode`.

    Emitted whenever the script DECLARES a poll block, empty or not: an empty
    `begin ScriptEffectUpdate` still declares one, and 19 scripts have one
    (GhostEffectScript's is empty by design -- the work is in
    ScriptEffectStart, and the update block exists to keep the effect alive).
    Gating on a non-empty body dropped the whole event for them.
    """
    sc = conv.sc
    if not (sc.has_gamemode or sc.has_scripteffectupdate):
        return []

    interval = conv._get_update_interval()
    conv._current_event = 'Event OnUpdate()'
    load_gated = extends in ('ObjectReference', 'Actor')

    out = _clock_state(sc, interval)
    out.append('Event OnUpdate()')
    out += deleted_stop(sc, load_gated) + _arm(conv, _INSURANCE_SECS, load_gated)

    passes = _menu_passes(conv, tree) or _carried_passes(conv)
    rearm = rearm_interval(sc, extends)
    sc.poll_return_prefix = _return_arm(conv, rearm, load_gated, passes)
    body = _poll_body(conv, tree, extends, interval, load_gated)
    sc.poll_return_prefix = ''
    sc.glide_secs = ''
    if sc.sweep_movers:
        out = ['Float[] TES4_Sweeps', 'Int TES4_SweepPass = 0', *out]
    out = _walk_guard(sc, out)
    out, body, done = _pass_guard(out, body, passes, _pass_waits(conv, tree, extends),
                                  _arm(conv, rearm, load_gated, '    '))
    woke, again, wake = wake_parts(conv)
    out += pass_start(conv, tree, sc.edid) + woke
    arm = done + _arm(conv, rearm, load_gated) + again
    if not passes:
        return out + body + ([] if _ends_in_return(body) else arm) + ['EndEvent', ''] + wake
    noted = [f'  {_LAST_PASS} = Utility.GetCurrentRealTime()'] if _carried_passes(conv) else []
    return (out + [f'  {_POLL_PASS}()'] + noted + arm
            + ['EndEvent', '', f'Function {_POLL_PASS}()'] + body + ['EndFunction', '']
            + _pass_loops(conv, tree, interval) + wake)


#: When the pass now running started (real seconds), 0 between passes.
_PASS_VAR = 'TES4_PassAt'

#: Seconds after which a pass still marked running is taken for one an error aborted.
_PASS_STALE_SECS = '60.0'


def _pass_waits(conv, tree, extends: str) -> list:
    """What a poll pass waits out besides its own last pass: a run of writes into it, its stage fragment.

    See: docs/commentary/script_convert.md#a-stage-fragment-runs-before-its-poll
    """
    edid = conv.sc.edid
    waits = pass_waits(conv, tree, edid) + aside_waits(conv)
    if extends == 'Quest' and conv.xref.fragment_stages_of(papyrus_script_name(edid)):
        waits.append('(TES4_settling >= 0 && TES4_passNow - TES4_settlingAt < 1.0)')
    return waits


def _pass_guard(head: list, body: list, passes: bool, waits: list, rearm: list) -> tuple:
    """(head, body, end) of a poll whose insurance pass waits out a pass still running.

    A pass parked in a latent call or behind a busy script let the insurance
    arm start more passes on top of it; each one queued behind the same call.
    It also skips while any of `waits` holds (another script's run of writes
    into it, its own stage fragment), so it never reads half of one; such a
    skip runs `rearm` (the poll's own interval), as nothing else re-arms it.
    See: docs/commentary/script_convert.md#poll-pile-up
    """
    clear = f'{_PASS_VAR} = 0.0'
    running = f'{_PASS_VAR} > 0.0 && TES4_passNow >= {_PASS_VAR} && TES4_passNow - {_PASS_VAR} < {_PASS_STALE_SECS}'
    wait = [f'  If {" || ".join(waits)}'] + rearm + ['    Return', '  EndIf'] if waits else []
    head = [f'Float {_PASS_VAR} = 0.0'] + head + ['  Float TES4_passNow = Utility.GetCurrentRealTime()'] + wait + [
        f'  If {running}', '    Return', '  EndIf', f'  {_PASS_VAR} = TES4_passNow']
    if not passes:
        body = [_before_returns(line, [clear]) for line in body]
    return head, body, [f'  {clear}']


def _before_returns(text: str, stmts: list) -> str:
    """`text` with `stmts` before each bare `Return` line, at that line's indent."""
    lines = []
    for line in text.split('\n'):
        if line.partition(';')[0].strip() == 'Return':
            indent = line[:len(line) - len(line.lstrip())]
            lines += [indent + s for s in stmts]
        lines.append(line)
    return '\n'.join(lines)


def _ends_in_return(body: list) -> bool:
    """True when the body ends in a top-level bare `Return`; nothing after runs."""
    code = [line.partition(';')[0].rstrip() for line in '\n'.join(body).split('\n')]
    code = [line for line in code if line.strip()]
    return bool(code) and code[-1] == '  Return'


def _walk_guard(sc, head: list) -> list:
    """`head` (declarations through the insurance arm) plus the walk-overlap guard when due.

    A StartConversation walk in the poll waits out the whole conversation, so
    an insurance pass skips while its deadline is live.
    See: docs/commentary/tes5_import_dialogue.md#script-started-conversation-chains
    """
    if not sc.uses_conv_walk:
        return head
    return ([f'Float {CONV_WALK_VAR} = 0.0'] + head
            + [f'  If TES4Polyfill.WalkPending({CONV_WALK_VAR})', '    Return', '  EndIf'])


def _return_arm(conv, interval: str, load_gated: bool, passes: bool) -> str:
    """A poll `return`'s re-arm; none when the pass is a function (OnUpdate re-arms)."""
    if passes:
        return ''
    return '\n'.join(_arm(conv, interval, load_gated, indent='')) + '\n'


def _poll_body(conv, tree, extends: str, interval: str, load_gated: bool) -> list:
    """One poll pass: the quest and dialogue gates, the prologues, every polled block, then the stage latches."""
    sc = conv.sc
    out = _stopped_quest_skip(sc) if extends == 'Quest' else []
    out += _dialogue_gate(conv, extends, load_gated)
    out += _elapsed_prologue(conv, interval)
    out += _glide_prologue(sc)

    blocks = []
    for block in (tree.blocks if tree else ()):
        btype = block.btype.lower()
        if btype in POLL_BLOCKS or (btype == 'menumode'
                                     and _menumode_kind(block) == 'poll'):
            blocks += _script.emit_body(conv, block.body, extends, 1)
    return out + _sweep_memo(sc) + _latched(sc, count_once(blocks))


def _sweep_memo(sc) -> list:
    """Allocate TES4_Sweeps once and count this pass when the pass emitted a swept GetDistance test.

    See: docs/commentary/script_convert.md#a-moving-ref-is-tested-along-its-path
    """
    if not sc.sweep_movers:
        return []
    floats = SWEEP_SLOTS * SWEEP_SITES
    return [f'  If !TES4_Sweeps || TES4_Sweeps.Length < {floats}', f'    TES4_Sweeps = new Float[{floats}]', '  EndIf',
            '  TES4_SweepPass += 1']


def _latched(sc, blocks: list) -> list:
    """`blocks`, then each stage-arrival latch and a reviver's note of the player's view, which also runs before every TES4 `return` in them.

    The latch records the stage a pass ENDED on, so the guards above compare
    against the previous pass; a pass that left by an early `return` still
    saw the stage, or its `GetStage()==N && timer <= 0` guard never fires.
    """
    latches = [f'{var} = {var[len("TES4_LastStage_"):]}.GetStage()'
               for _, var in sorted(sc.stage_latches.items())] + [VIEW_NOTE] * sc.revives_player
    if not latches:
        return blocks
    return [_before_returns(line, latches) for line in blocks] + ['  ' + s for s in latches]


#: The poll body as a function, for a script whose MenuMode must run in-event; see `_menu_passes`.
_POLL_PASS = 'TES4_PollPass'

#: Runs the poll body while a menu is open; a newer run ends an older one.
_MENU_PASSES = 'TES4_MenuPasses'


def _menu_passes(conv, tree) -> bool:
    """Must a carried item's bare MenuMode block run from its own events?"""
    return _carried(conv) and any(
        b.btype.lower() == 'menumode' and _menumode_kind(b) == 'poll'
        for b in (tree.blocks if tree else ()))


def _menu_pass_loop(interval: str) -> list:
    """TES4_MenuPasses: a poll pass every `interval` seconds while any menu is open.

    A script on an item in a container has no native object, so it cannot
    register for updates; TES4 ran MenuMode on those menu frames anyway.

    See: docs/commentary/script_convert.md#carried-menumode-runs-in-event
    """
    return ['Int TES4_MenuPassRun', '',
            f'Function {_MENU_PASSES}()',
            '  TES4_MenuPassRun += 1',
            '  Int TES4_mine = TES4_MenuPassRun',
            '  While TES4_mine == TES4_MenuPassRun && Utility.IsInMenuMode()',
            f'    {_POLL_PASS}()',
            f'    Utility.WaitMenuMode({interval})',
            '  EndWhile',
            'EndFunction', '']


#: Runs the poll body while the item sits in a loaded holder's inventory; a newer run ends an older one.
_CARRIED_PASSES = 'TES4_CarriedPasses'

#: Real time OnUpdate last finished a pass; the carried loop idles while it is recent.
_LAST_PASS = 'TES4_LastPass'


def _carried_passes(conv) -> bool:
    """Must an inventory item's GameMode poll run from its own holder events?"""
    return _carried(conv) and conv.sc.on_item


def _pass_loops(conv, tree, interval: str) -> list:
    """The loops that run `TES4_PollPass` without an update registration."""
    loops = _menu_pass_loop(interval) if _menu_passes(conv, tree) else []
    return loops + (_carried_pass_loop(interval) if _carried_passes(conv) else [])


def _carried_pass_loop(interval: str) -> list:
    """TES4_CarriedPasses: a poll pass every `interval` seconds while the PLAYER carries the item.

    An item that never lay in the world has no native object in an inventory, so
    its update registration fails; TES4 ran its GameMode there every frame.
    `Utility.Wait` stands still in menus, as GameMode did; the loop idles while
    OnUpdate passes run (an item that has a native object).

    See: docs/commentary/script_convert.md#carried-gamemode-runs-in-event
    """
    return ['Int TES4_CarryRun', f'Float {_LAST_PASS} = 0.0', '',
            f'Function {_CARRIED_PASSES}()',
            '  TES4_CarryRun += 1',
            '  Int TES4_mine = TES4_CarryRun',
            f'  While TES4_mine == TES4_CarryRun && {_HOLDER_VAR} && {_HOLDER_VAR} == Game.GetPlayer()',
            f'    If Utility.GetCurrentRealTime() - {_LAST_PASS} > 2 * {interval} && '
            f'TES4Polyfill.SafeGameModeGate({_HOLDER_VAR})',
            f'      {_POLL_PASS}()',
            '    EndIf',
            f'    Utility.Wait({interval})',
            '  EndWhile',
            'EndFunction', '']


def _carried(conv) -> bool:
    """Can this script's object be picked up while its GameMode poll runs?"""
    return conv._script_extends == 'ObjectReference' and conv.sc.has_gamemode


def _gate(conv) -> str:
    """The poll gate: the reference is live, or a carried one's holder is."""
    if not _carried(conv):
        return conv._GAMEMODE_GATE
    return (f'{conv._GAMEMODE_GATE} || '
            f'TES4Polyfill.SafeGameModeGate({_HOLDER_VAR})')


def _arm(conv, secs: str, load_gated: bool, indent: str = '  ') -> list:
    """Re-arm the poll, gated on the script's reference being live."""
    if not load_gated:
        return [f'{indent}RegisterForSingleUpdate({secs})']
    return [f'{indent}If ({_gate(conv)})',
            f'{indent}  RegisterForSingleUpdate({secs})',
            f'{indent}EndIf']


def _dialogue_gate(conv, extends: str, load_gated: bool) -> list:
    """Skip this pass while the player is in a dialogue menu.

    TES4 GameMode never ran while a menu was open.  Scripts that SPEAK or
    start a conversation carry the gate, and so do those that raise a MessageBox (unless MenuMode
    work shares the poll); a poll that does none of these cannot cut a conversation.  The
    runtime's DIALOGUE_OPEN_GLOBAL covers a dialogue whose lines carry no fragment.

    See: docs/commentary/script_convert.md#the-dialogue-poll-gate
    """
    sc = conv.sc
    boxes = sc.shows_box and not sc.has_menumode
    if extends not in ('Actor', 'Quest', 'ObjectReference') or not (sc.uses_say or sc.starts_talk or boxes):
        return []
    held = _symbols.owned_global(conv, DIALOGUE_OPEN_GLOBAL)
    test = f'TES4Polyfill.PlayerIsInDialogue() || ({held} && {held}.GetValue() > 0)'
    if extends == 'Actor':
        test = 'IsInDialogueWithPlayer() || ' + test
    return ([f'  If {test}  '
             '; TES4 GameMode did not run while a menu was open']
            + _arm(conv, '0.5', load_gated, indent='    ')
            + _menu_clock_hold(sc) + ['    Return', '  EndIf'])


def _glide_prologue(sc) -> list:
    """The glide goals of a moving poll's pass, each glide lasting the gap to the next.

    See: docs/commentary/morrowind_runtime.md#move-and-rotate-are-rates
    """
    if not sc.moves_in_poll:
        return []
    sc.glide_secs = POLL_GLIDE
    return list(GLIDE_GOALS)


def _clock_state(sc, interval: str) -> list:
    """TES4_SecondsPassed's backing state: plain script variables."""
    if not sc.gsp_realtime:
        return []
    return [f'Float TES4_SecondsPassed = {interval}', 'Float TES4_LastTick = 0.0', 'Float TES4_LastGameTick = 0.0',
            '']


def _stopped_quest_skip(sc) -> list:
    """A stopped quest's pass skips the body; the poll keeps ticking so it resumes once the quest starts."""
    return ['  If (!IsRunning())'] + _clock_restart(sc, '    ') + ['    Return', '  EndIf']


def _menu_clock_hold(sc) -> list:
    """A dialogue-skipped pass holds the clock where TES4 would have stood still.

    See: docs/commentary/script_convert.md#a-slow-pass-keeps-its-time
    """
    if not sc.gsp_realtime:
        return []
    return ['    If TES4Polyfill.DialogueStopsClock()', '      TES4_LastTick = Utility.GetCurrentRealTime()', '    EndIf']


def _clock_restart(sc, indent: str) -> list:
    """The line that marks a gap TES4 never counted: the next pass counts one tick interval."""
    return [f'{indent}TES4_LastTick = 0.0'] if sc.gsp_realtime else []


def _elapsed_prologue(conv, interval: str) -> list:
    """The time this pass took, for getSecondsPassed: every read this pass sees it, like TES4's per-frame value.

    A late pass counts in full. Gaps TES4 never counted are marked where they happen (`_clock_restart`:
    first pass, a menu or stopped-quest skip, a poll re-armed on load); of a pass over 1 s late,
    TES4Polyfill.WorldSeconds keeps only what game time also saw (not a save-load or a paused menu).
    See: docs/commentary/script_convert.md#a-slow-pass-keeps-its-time
    """
    if not conv.sc.gsp_realtime:
        return []
    return ['  Float TES4_Now = Utility.GetCurrentRealTime()',
            '  Float TES4_GameNow = Utility.GetCurrentGameTime()',
            '  TES4_SecondsPassed = TES4_Now - TES4_LastTick',
            '  If TES4_LastTick <= 0.0 || TES4_SecondsPassed < 0.0',
            f'    TES4_SecondsPassed = {interval}',
            '  ElseIf TES4_SecondsPassed > 1.0',
            '    TES4_SecondsPassed = TES4Polyfill.WorldSeconds(TES4_SecondsPassed, '
            f'TES4_GameNow - TES4_LastGameTick, {interval})',
            '  EndIf',
            '  TES4_LastTick = TES4_Now',
            '  TES4_LastGameTick = TES4_GameNow']


def lifecycle(conv, tree, extends: str, body: list) -> list:
    """`body` plus the events that START the poll loop, the sleep listener and the menu listeners.

    All arm identically from one `start`.  An object or actor arms on
    OnCellAttach, OnAttachedToCell and OnLoad (its own OnLoad block's event when it has one)
    unconditionally and on OnInit behind the poll gate; nothing unregisters on
    OnCellDetach.  A script with only menu blocks still needs this, since
    `OnMenuClose` is inert until registered for.

    See: docs/commentary/script_convert.md#poll-lifecycle
    """
    sc = conv.sc
    sleeps = any(b.btype.lower() == 'menumode' and _menumode_kind(b) == 'sleep'
                 for b in (tree.blocks if tree else ()))
    menus = sorted({menu_name(b) for b in (tree.blocks if tree else ())
                    if b.btype.lower() == 'menumode'
                    and _menumode_kind(b) == 'menu' and menu_name(b)})
    if not (sc.has_gamemode or sc.has_scripteffectupdate or sleeps or menus):
        return body
    interval = conv._get_update_interval()
    declared = {b.btype.lower() for b in (tree.blocks if tree else ())}
    start = (_clock_restart(sc, '  ') + [f'  RegisterForSingleUpdate({interval})']
             if (sc.has_gamemode or sc.has_scripteffectupdate) else [])
    if sleeps:
        start.append('  RegisterForSleep()')
    start += ['  RegisterForMenu("%s")' % m for m in menus]

    if extends not in ('ObjectReference', 'Actor'):
        return body if 'oninit' in declared else body + ['Event OnInit()'] + start + ['EndEvent', '']

    out = [line for event in ('OnCellAttach', 'OnAttachedToCell')
           for line in (f'Event {event}()', *start, 'EndEvent', '')]
    if sleeps:
        out += ['Event OnCellDetach()', '  UnregisterForSleep()', 'EndEvent', '']
    own = next((i for i, line in enumerate(body) if line.strip() == 'Event OnLoad()'), None)
    body = body + ['Event OnLoad()'] + start + ['EndEvent', ''] if own is None else (
        body[:own + 1] + start + body[own + 1:])
    if 'oninit' not in declared:
        out += (['Event OnInit()', f'  If ({_gate(conv)})']
                + [f'  {line}' for line in start]
                + ['  EndIf', 'EndEvent', ''])
    return body + out


# ---------------------------------------------------------------------------
# Synthesised events
# ---------------------------------------------------------------------------

def trap_hit(conv, tree, extends: str) -> list:
    """The contact-damage event TES4's ENGINE used to raise.

    When a Havok body on layer 14 (OL_TRAP) struck an actor, Oblivion read this
    script's own `fTrapDamage` variables and dealt the hit itself.  Skyrim
    raises OnTrapHitStart instead and leaves the damage to the script, exactly
    as vanilla TrapHitBase.psc does -- so a script that DECLARES those
    variables gets the event synthesised for it.
    """
    if extends not in ('ObjectReference', 'Actor'):
        return []
    damage = _declared(tree, 'ftrapdamage')
    if not damage:
        return []
    levelled = _declared(tree, 'flevelleddamage')
    pushback = _declared(tree, 'ftrappushback') or '0.0'
    total = damage + (f' + {levelled} * victim.GetLevel()' if levelled else '')
    return [
        'Event OnTrapHitStart(ObjectReference akTarget, float afXVel, '
        'float afYVel, float afZVel, float afXPos, float afYPos, '
        'float afZPos, int aeMaterial, bool abInitialHit, int aeMotionType)',
        "  ; TES4's engine read this script's fTrapDamage variables when an "
        'OL_TRAP',
        '  ; body struck an actor.  Skyrim raises OnTrapHitStart instead and '
        'the',
        '  ; script deals the hit itself, like vanilla TrapHitBase.psc.',
        '  Actor victim = akTarget as Actor',
        '  If victim == None',
        '    Return',
        '  EndIf',
        f'  Float totalDamage = {total}',
        '  If totalDamage <= 0.0',
        '    Return   ; not armed yet - TES4 variables start at 0',
        '  EndIf',
        f'  akTarget.ProcessTrapHit(Self, totalDamage, {pushback}, '
        'afXVel, afYVel, afZVel, afXPos, afYPos, afZPos, aeMaterial, 0.0)',
        'EndEvent',
        '']


def _declared(tree, name_low: str):
    """The Papyrus-safe name of a variable this script declares, or None."""
    for var in (tree.variables if tree else ()):
        if var.name.lower() == name_low:
            return safe_property_name(var.name)
    return None


def door_relock(conv, tree, extends: str) -> list:
    """Restore the authored lock lifted for an AI door passage.

    Companion to the door preamble in `events`: TES4 has no OnClose event, so
    this can never collide with an authored block.
    """
    if extends != 'ObjectReference' or not _consumes_activation(conv, tree):
        return []
    if not any(b.btype.lower() == 'onactivate'
               for b in (tree.blocks if tree else ())):
        return []
    return ['Int TES4_pendingRelock = 0',
            '',
            'Event OnClose(ObjectReference akActionRef)',
            '  ; Restore the authored lock lifted for an AI door passage '
            '(see OnActivate).',
            '  If TES4_pendingRelock > 0',
            '    Lock(true)',
            '    SetLockLevel(TES4_pendingRelock)',
            '    TES4_pendingRelock = 0',
            '  EndIf',
            'EndEvent',
            '']


def _consumes_activation(conv, tree) -> bool:
    """Does this script's OnActivate REPLACE default activation?"""
    blocks = [(b.btype.lower(), b.filter, b.body)
              for b in (tree.blocks if tree else ())]
    return conv._onactivate_consumes(blocks)


def gate_capture(conv, tree, extends: str) -> list:
    """Remember the Oblivion gate the player just entered, before it is lost.

    A gate is a script that clears `MQ00.nearOblivionGate`, or one on a door
    flagged Oblivion Gate whose OnActivate passes the activation on. The
    capture goes AHEAD of the body, which discards the gate's identity.
    See: docs/commentary/script_convert.md#oblivion-gate-capture
    """
    if extends not in ('ObjectReference', 'Actor') \
            or not (_is_gate_entry(tree) or _gate_door_lets_in(conv, tree)):
        return []
    return ['  If akActionRef == Game.GetPlayer()',
            '    TES4Polyfill.EnterOblivionGate(Self)',
            '  EndIf']


def _gate_door_lets_in(conv, tree) -> bool:
    """Does this script sit on a door flagged Oblivion Gate and call `Activate` in its OnActivate?"""
    if not conv.xref or not conv.xref.is_gate_script(conv.sc.edid):
        return False
    return any('activate' in {e.called for e in N.walk_exprs_in(block.body)}
               for block in (tree.blocks if tree else ()) if block.btype.lower() == 'onactivate')


def _is_gate_entry(tree) -> bool:
    """Does an OnActivate clear `MQ00.nearOblivionGate` behind a player test?"""
    for block in (tree.blocks if tree else ()):
        if block.btype.lower() != 'onactivate':
            continue
        if 'isactionref' not in {e.called for e in N.walk_exprs_in(block.body)}:
            continue
        for st in N.walk_stmts(block.body):
            target = getattr(st, 'target', None)
            if (isinstance(st, N.Assign) and isinstance(target, N.Member)
                    and target.name.lower() == 'nearobliviongate'
                    and isinstance(st.value, N.Literal)
                    and st.value.text.strip() == '0'):
                return True
    return False


#: Uses of the activator that tell nothing about an NPC user: the player test and the default activation.
_PLAYER_ONLY_USE = re.compile(r'akActionRef [!=]= Game\.GetPlayer\(\)|Activate\(akActionRef, true\)')


def _names_npc_user(body: list) -> bool:
    """Whether an OnActivate body reads its activator for more than the player test."""
    return any('akActionRef' in _PLAYER_ONLY_USE.sub('', line.partition(';')[0]) for line in body)


def door_preamble(conv, extends: str, npc_runs: bool = False) -> list:
    """An NPC walking through a scripted door gets the default open, lock lifted; `npc_runs` runs the block.

    See: docs/commentary/script_convert.md#door-scripts-that-name-an-npc-user
    """
    if extends != 'ObjectReference':
        return []
    uses = _symbols.owned_formlist(conv, _symbols.SCRIPTED_USES)
    listed = [f'  If {uses}.HasForm(Self)',
              '    ; A script activated this door to run this block (TES4 `Activate ref 1`).',
              f'    {uses}.RemoveAddedForm(Self)']
    if npc_runs:
        return listed + ['  EndIf']
    return listed + [
            '  ElseIf (GetBaseObject() as Door) && (akActionRef as Actor) && '
            'akActionRef != Game.GetPlayer()',
            '    ; TES4 parity: AI door-use ignores this script and the lock; '
            'the authored lock is restored when the door next closes.',
            '    If GetOpenState() >= 3',
            '      TES4_pendingRelock = GetLockLevel()',
            '      If IsLocked()',
            '        Lock(false)',
            '      EndIf',
            '      Activate(akActionRef, true)',
            '    EndIf',
            '    Return',
            '  EndIf']


def user_rethinks(extends: str) -> list:
    """An NPC that has used a scripted object picks its package again.

    Oblivion's UseItemAt ends on the activation; Skyrim's Activate procedure
    does not end on an object whose script takes the activation, so the user
    stood on the finished package.
    See: docs/commentary/script_convert.md#an-npc-that-used-a-scripted-object-re-evaluates
    """
    if extends != 'ObjectReference':
        return []
    return ['  If (akActionRef as Actor) && akActionRef != Game.GetPlayer()',
            '    (akActionRef as Actor).EvaluatePackage()',
            '  EndIf']


def fall_damage(conv, extends: str, body: list) -> list:
    """Restore the fall-damage threshold a ResetFallDamageTimer raised.

    The OBSE call raises a GLOBAL GMST, so leaving it set disables fall damage
    permanently.  The restore joins the teardown event the script ALREADY has;
    only a script with none gets a synthesized one.
    """
    if not conv.sc.suppressed_fall_damage:
        return body
    return conv._append_fall_damage_restore(body, extends)


def block_activation(conv, tree, extends: str, body: list) -> list:
    """Block default activation for a script whose OnActivate CONSUMES it.

    TES4's contract: the PRESENCE of an OnActivate block REPLACES the default
    activation.  Papyrus runs both unless the script says otherwise, so a door
    with a consuming OnActivate would open AND run its script.

    Vanilla defaultBlockActivation.psc applies the call from OnLoad ("block
    activation upon loading"), so it rides an existing OnLoad when the
    lifecycle phase emitted one -- inserted before any gating If, since
    blocking must be unconditional -- and otherwise gets an OnLoad of its own.
    """
    if extends not in ('ObjectReference', 'Actor'):
        return body
    if not _consumes_activation(conv, tree):
        return body
    for i, line in enumerate(body):
        if line.strip() == 'Event OnLoad()':
            return body[:i + 1] + ['  BlockActivation(true)'] + body[i + 1:]
    return body + ['Event OnLoad()', '  BlockActivation(true)', 'EndEvent', '']



def halt_guards(conv, body: list) -> list:
    """Declare the halted flag and make every event return at once while it is set.

    See: docs/commentary/script_convert.md#missing-operand-halts
    """
    if not conv.sc.halts:
        return body
    out = [f'Bool {HALTED_VAR}', '']
    for line in body:
        out.append(line)
        if line.startswith('Event '):
            out += [f'  If {HALTED_VAR}', '    Return', '  EndIf']
    return out


def _guarded(conv, block, body: list) -> list:
    """Wrap a block body in the condition its TES4 FILTER stood for.

    `begin OnEquip player` fires ONLY when the player equips the item;
    `begin OnPackageDone SomePkg` only when that package ends.  Papyrus events
    carry no filter, so the restriction becomes an `If` around the body --
    without it an item's "you cannot equip this" message fired for every NPC
    the moment they loaded in.
    """
    btype = block.btype.lower()
    guard = block_filter_guard(conv, btype, block.filter or '')
    state = body_guard(conv, btype) or BLOCK_TYPE_GUARDS.get(btype)
    if state and guard is not None:
        guard = f'{state} && {guard}' if guard else state

    if guard is None:
        # The filter EXISTS but cannot be expressed, and running the body for
        # every event would be wrong -- keep it visible but inert.
        return (['  ; TES4 block filter could not be converted; '
                 'body preserved but NOT executed:']
                + [f'  ;{line.strip()}' for line in body])
    if not guard:
        return body
    return ([f'  If {guard}']
            + [f'  {line}' for line in body]
            + ['  EndIf'])


# ---------------------------------------------------------------------------
# MenuMode
# ---------------------------------------------------------------------------

def _menumode_kind(block) -> str:
    """Which of the three MenuMode fates this block takes.

    `begin MenuMode <id>` fires ONLY while that specific menu is open (1014 =
    lockpicking, 1030 = class, 1002 = inventory).  Skyrim has no per-menu
    equivalent -- Utility.IsInMenuMode() is only "some menu is open" -- so
    there is nothing to convert the trigger to.  Merging those into the
    GameMode poll ran them on the first tick as if every menu were open at
    once: MQ01Script's 1014 and 1030 blocks `setstage MQ01 70`/`84`
    unconditionally, so the tutorial blew through its whole stage machine on a
    new game and hit stage 100's `stopquest MQ01`.

    A BARE block reading isPCSleeping is the SLEEP idiom: in Oblivion the only
    frames where isPCSleeping is 1 are sleep-menu frames, so those bodies are
    self-gated and exist purely to observe sleep (Rufio's murder, vampirism
    onset, MG04's inn ambush).  Skyrim's native equivalent is
    RegisterForSleep().

    A bare block that does NOT read it is time-and-inventory bookkeeping that
    Oblivion ran on the frames GameMode did not -- wait/sleep and inventory
    frames.  Censused over the corpus, not one bare block is a menu-specific
    trigger, and dropping them silently deletes logic: MelisandeScript's body
    holds the ONLY `set MS40.cureready to 1` in the plugin.  Merging them into
    the poll reproduces the union of frames rather than half of it; they are
    all idempotent state machines guarded by their own doonce variables.
    """
    if str(block.filter or '').strip():
        return 'menu'
    return 'sleep' if _reads_sleep_state(block.body) else 'poll'


def sleep_listener(conv, tree, extends: str) -> list:
    """Sleep-idiom MenuMode bodies, as real Papyrus sleep listeners.

    Oblivion ran the body every menu frame while the player slept; the two
    Skyrim-observable moments are the start and stop events, so the body runs
    once in each (several bodies need two passes: MG04 records GameHour on the
    first and arms its trigger on the second).  isPCSleeping reads inside the
    body compile to the TES4_PCSleeping flag, which is 1 for BOTH passes --
    matching Oblivion, where every frame that executed the body had it set.
    """
    blocks = [b for b in (tree.blocks if tree else ())
              if b.btype.lower() == 'menumode' and _menumode_kind(b) == 'sleep']
    if not blocks:
        return []

    conv._current_event = 'Function TES4_MenuModeSleepBody()'
    conv.sc.in_sleep_menumode = True
    body = []
    for block in blocks:
        body += _script.emit_body(conv, block.body, extends, 1)
    conv.sc.in_sleep_menumode = False
    conv._current_event = ''

    out = ['Int TES4_PCSleeping = 0', '', 'Function TES4_MenuModeSleepBody()']
    if extends == 'Quest':
        out += ['  If (!IsRunning())', '    Return', '  EndIf']
    out += body + ['EndFunction', '']
    out += ['Event OnSleepStart(float afSleepStartTime, '
            'float afDesiredSleepEndTime)',
            '  TES4_PCSleeping = 1',
            '  TES4_MenuModeSleepBody()',
            'EndEvent',
            '',
            'Event OnSleepStop(bool abInterrupted)',
            '  TES4_MenuModeSleepBody()',
            '  TES4_PCSleeping = 0',
            'EndEvent',
            '']
    return out


def menu_name(block) -> str:
    """The Skyrim menu whose close runs this block, or '' when the id is
    unmapped.

    See: docs/commentary/script_convert.md#menumode-with-a-menu-id
    """
    return MENU_ID_NAMES.get(str(block.filter or '').strip(), '')


def menu_blocks(conv, tree, extends: str) -> list:
    """Menu-ID MenuMode bodies.

    A MAPPED id becomes a real OnMenuClose listener: TES4 ran the body every
    frame that menu was up, and the observable Skyrim moment is the close, so
    the body runs once there. An UNMAPPED id keeps the comment treatment --
    converted so a hand-port only supplies the hook, but never executed.
    """
    out = []
    for block in (tree.blocks if tree else ()):
        if block.btype.lower() != 'menumode' or _menumode_kind(block) != 'menu':
            continue
        label = ('MenuMode %s' % (block.filter or '')).strip()
        body = _script.emit_body(conv, block.body, extends, 1)
        menu = menu_name(block)
        if not menu:
            out.append('; --- TES4 `begin %s` - no Skyrim equivalent; '
                       'body preserved but NOT executed ---' % label)
            out += [';  %s' % ln.strip() for ln in body if ln.strip()]
            out.append('')
            continue
        out.append('; --- TES4 `begin %s` - runs when %s closes ---'
                   % (label, menu))
        out.append('Event OnMenuClose(String TES4_MenuName)')
        if extends == 'Quest':
            out += ['  If (!IsRunning())', '    Return', '  EndIf']
        out += ['  If TES4_MenuName != "%s"' % menu, '    Return', '  EndIf']
        out += body + ['EndEvent', '']
    return out


def stage_latches(conv) -> list:
    """Declare the stage-arrival latches `stage_latch.guard_stage_timer` reads.

    Initialised to -1 so the FIRST pass at a stage never satisfies
    `latch == N`: the guard then waits one pass, which is what lets that
    stage's fragment charge the timer before the poll tests it.
    """
    if not conv.sc.stage_latches and not conv.sc.revives_player:
        return []
    out = [''] + [f'Bool {VIEW_VAR} = False'] * conv.sc.revives_player
    for _, var in sorted(conv.sc.stage_latches.items()):
        quest = var[len('TES4_LastStage_'):]
        out.append('Int %s = -1  ; stage of %s on the previous poll pass'
                   % (var, quest))
    return out


def chargen_latch(conv) -> list:
    """Declare the re-entrancy latch the modal chargen menus read.

    Papyrus parks only the thread that called Show(), so the poll's next tick
    re-enters the same body while the menu is still open.  Without the latch
    every queued tick re-showed the menu ("I had to click through it multiple
    times").
    """
    if not conv.sc.uses_chargen_menus:
        return []
    return ['', 'Bool TES4_ChargenMenuBusy = False']



def _specific(a: str, b: str) -> str:
    """The more specific of two candidate types for one variable.

    A generated script type outranks everything: it is what cross-script
    variable reads through the property need.
    See: docs/commentary/script_convert.md#generated-script-types
    """
    if not a:
        return b
    if not b or a == b:
        return a
    if a in REF_SPECIFICITY and b in REF_SPECIFICITY:
        return max(a, b, key=REF_SPECIFICITY.index)
    if is_generated_script_type(a):
        return a
    return b if is_generated_script_type(b) else a


def _promote_assigned_actors(conv, tree) -> None:
    """Retype a `ref` local FILLED by an Actor-returning native.

    TES4 declares `ref combatTarget` and then writes `GetCombatTarget` into
    it; the Papyrus native returns an Actor, so the variable is one even when
    the script never calls an actor-only method through it (CGEmperorScript
    only compares it and passes it on).  Without this the declaration stayed
    ObjectReference and the pass-on needed a cast HEAD does not emit.
    """
    from script_convert.converter import _call_return_type
    sc = conv.sc
    for body in ([tree.preamble, tree.body]
                 + [b.body for b in tree.blocks] if tree else []):
        for st in N.walk_stmts(body):
            if not isinstance(st, N.Assign):
                continue
            name = getattr(st.target, 'name', '')
            called = getattr(st.value, 'called', '') or ''
            if not name or not called:
                continue
            if _call_return_type(called) != 'Actor':
                continue
            low = name.lower()
            if sc.var_types.get(low) == 'ObjectReference' and low not in sc.object_refs:
                sc.var_types[low] = 'Actor'
                sc.var_types[safe_property_name(name).lower()] = 'Actor'
