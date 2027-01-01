"""Command handlers: the TES4 commands a `COMMAND_ROWS` row cannot express.

A row in `constants.COMMAND_ROWS` covers every command whose conversion is
"resolve a receiver, convert a few arguments, register a property type, emit
one template".  What is left is real logic -- a command that branches on an
argument's VALUE, emits several lines, consults the cross-reference graph or
synthesises a helper.  Each of those is one `@command` handler here.

A handler is `(ctx, call) -> str`, registered by the TES4 command names it
converts.  Returning `None` means "not mine after all"; dispatch falls through
to the row table exactly as if no handler existed.

`Call` carries the invocation.  `_emit_function` took five positional
parameters and rebuilt the same derived values at the top of nearly every
branch -- the lowercased name, the first argument's source, the authored
argument text -- so those are properties of the CALL and live on it.
"""

from script_convert import resolve_name as _resolve_name
from script_convert.constants import (
    ANIM_GROUP_EVENTS, ATTRIBUTE_STUB_VALUE, AV_ARGUMENT_NAMES, CASTABLE, CONV_WALK_VAR,
    FORCE_FLEE_QUEST, FORCE_GREET_QUEST, PLACED_REF_SIGS, PRIMARY_STATS, TES4_ASSAULT_BOUNTY, TOUCH_CAST_QUEST,
    SPLIT_SKILLS, TES4_MISC_STAT_NAMES, TES4_MURDER_BOUNTY,
    TES4_STEAL_BOUNTY, is_generated_script_type,
    record_type_to_papyrus, safe_property_name, papyrus_script_name
)
from script_convert.command_rows import (
    ACTOR, COMMAND_ROWS, GMST_TO_ACTOR_VALUE, ACTOR_VALUE_FUNCTIONS,
    ACTOR_VALUE_READ_FUNCTIONS, SELF_EMITTER, Cmd, param_types
)
from script_convert.context_setup import add_topic_call
from script_convert.symbols import RESTRAINED, SCRIPTED_USES, owned_formlist
from script_convert.emit.commands import emit_row
from script_convert.commands_falloutnv import FALLOUT_HANDLERS, default_activation
from script_convert.game_loads_falloutnv import LOAD_HANDLERS
from script_convert.commands_nvse import NVSE_HANDLERS
from script_convert.player_revival import REVIVAL_HANDLERS
from script_convert.message_menus import PAGE_OPTIONS, parse_button_box, resolve_pipe_box
from script_convert.poll_motion import rate_scale
from script_convert.spin_stops import move_key
from script_convert.say_to_done import waits_on
from script_convert.say_greeting import say_greeting
from script_convert.emit import expr as _expr
from script_convert.constants import ACTOR_SIGS, LAST_ACTIVATOR_VAR, SEQUENCE_OBJECT_SIGS, typed_already
from script_convert.constants_falloutnv import (FALLOUT_COMMAND_ALIASES, FALLOUT_UNMAPPED_ACTOR_VALUES,
                                                TIMES_ADDICTED)
from tes5_import.base.constants import mgef_family_keyword_name, mgef_visuals_name
from tes5_import.dialogue.say_topics import PLAYER_TOKENS
from tes5_import.actors.confidence import (
    FACTION_EDID as CONFIDENCE_FACTION, FLEE_SPELL_EDID as CONFIDENCE_FLEE_SPELL,
    MARGIN_FACTION_EDID as FLEE_MARGIN_FACTION, SCALE_EDID as FLEE_HEALTH_SCALE)
from tes5_import.dialogue.say_topics import flee_key
from tes5_import.packages.touch_cast_calls import touch_cast_key
from tes5_import.actors.disposition import (AGGRESSION_FACTION, DISPOSITION_FACTION,
                                            HOSTILE_FACTION)
from script_convert.stat_access import (actor_subject, attribute_call, custom_skill_call, karma_call, kept_skill_call,
                                        push_force, radiation_call, special_call)
from script_convert.misc_stats import is_script_kept, misc_stat_global
from tes5_import.base.owned_records import CHARGEN_REQUEST_GLOBAL

#: TES4 command name (lowercase) -> handler `(ctx, call) -> str | None`.
REGISTRY: dict = {**FALLOUT_HANDLERS, **NVSE_HANDLERS, **LOAD_HANDLERS, **REVIVAL_HANDLERS}


def command(*names: str):
    """Register a handler for one or more TES4 command names."""
    def bind(fn):
        for name in names:
            REGISTRY[name] = fn
        return fn
    return bind


def dispatch(ctx, call) -> str:
    """Run the handler for `call`, or return None if there is none.

    A handler may also return None to DECLINE -- `getfirstref` converts only
    the actor walk -- and dispatch then falls through to the row table exactly
    as if no handler existed.
    """
    handler = REGISTRY.get(call.name)
    return handler(ctx, call) if handler is not None else None



class Call:
    """A command invocation: name, receiver, parsed arguments."""

    __slots__ = ('name', 'raw_name', 'ref', 'args', 'extends', '_conv')

    def __init__(self, conv, ref, func_name: str, extends: str, args=()):
        #: The command name, LOWERCASE -- what handlers and rows key on.
        self.name = func_name.lower()
        #: The name as the author spelled it, for `;NE:`/`;TODO:` markers.
        self.raw_name = func_name
        #: The receiver as authored (`Foo` in `Foo.GetDead`), or None.
        self.ref = ref
        #: The parsed argument NODES -- the single source of the arguments.
        self.args = tuple(args)
        self.extends = extends
        self._conv = conv

    def __len__(self) -> int:
        return len(self.args)

    @property
    def src(self) -> str:
        """The whole argument list as the author wrote it."""
        return ', '.join(self._conv.arg_sources())

    def arg(self, n: int, default: str = '') -> str:
        """Argument `n` converted to Papyrus, cast to the parameter's type.

        The cast lives here rather than in the row renderer because a handler
        builds its own call text and would otherwise miss it: `IsInFaction`
        takes a Faction while an OBSE user function's `ref` parameter is
        declared `Form`, which Papyrus will not convert down implicitly.
        """
        text = self._conv.arg_expr(n, self.extends, default)
        want = param_types(self.name).get(n)
        got = self._conv.type_of(text)
        if want and (got in CASTABLE.get(want, ()) or want == 'Actor' and is_generated_script_type(got)):
            return self._conv._cast(text, want)
        return text

    def source(self, n: int, default: str = '') -> str:
        """Argument `n` as AUTHORED source text."""
        return self._conv.arg_src(n, default)

    def written(self) -> str:
        """The call as the author wrote it, receiver included."""
        head = f'{self.ref}.{self.raw_name}' if self.ref else self.raw_name
        return f'{head} {self.src}'.strip()


# ---------------------------------------------------------------------------
# Quests, stages and globals
# ---------------------------------------------------------------------------

@command('setstage', 'getstage', 'getstagedone')
def stage(ctx, call) -> str:
    """SetStage / GetStage / GetStageDone.

    TES4 spells the quest as the first argument and the stage as the second;
    Papyrus makes the quest the receiver. SetStage on a quest with a script is
    its `TES4SetStage`, which keeps the variables a start resets; without
    one, `TES4Polyfill.SetStage`. Both re-check the alias packages.
    See: docs/commentary/script_convert.md#quest-property-never-downgrades
    See: docs/commentary/script_convert.md#setstage-start-keeps-variables
    See: docs/commentary/script_convert.md#setstage-re-evaluates-alias-packages
    """
    parts = ctx.arg_srcs()
    quest_src = parts[0].strip() if parts else (call.ref or '')
    if not quest_src:
        return None
    prop = safe_property_name(quest_src)
    if not typed_already(ctx.sc.property_refs, prop):
        ctx.sc.property_refs[prop] = 'Quest'
    if call.name == 'setstage':
        stage_no = call.arg(1, "0") if len(parts) > 1 else 0
        script = ctx.xref.get_quest_script_type(quest_src) if ctx.xref else 'Quest'
        if script != 'Quest':
            return f'{script}.TES4SetStage({prop} as {script}, {stage_no})'
        return f'TES4Polyfill.SetStage({prop}, {stage_no})'
    # GetStageDone asks whether a specific stage has run; GetStage reads the
    # current stage number, and TES4 writes it with no stage operand.
    if len(parts) > 1:
        return f'{prop}.GetStageDone({call.arg(1, "0")})'
    return f'{prop}.GetStage()'


@command('startquest', 'stopquest', 'getquestrunning', 'completequest',
         'isquestcompleted', 'getquestcompleted', 'getqc', 'getqr')
def quest_state(ctx, call) -> str:
    """Quest lifecycle.

    StopQuest is `Stop()` -- a run-bit global was tried and REVERTED.  StartQuest
    on a quest with a script is its `TES4Start`, which keeps the variables
    Skyrim's Start() would reset.
    See: docs/commentary/script_convert.md#quest-property-never-downgrades
    """
    parts = ctx.arg_srcs()
    quest_src = parts[0].strip() if parts else (call.ref or '')
    if not quest_src:
        return None
    # This names the property directly rather than going through
    # `_convert_ref`, so it needs its own stale-name recovery: Oblivion's SE02
    # stage 15 reads `startQuest SE02FIN`, a name no record carries, while the
    # stage's SCRO binds the real quest SE02Conv.  Unrecovered it declared a
    # property bound to NOTHING, and the first use of an unbound property
    # ABORTS the fragment -- so the Shivering Isles post-quest dialogue quest
    # was never started.
    quest_src = ctx._scro_alias_for(quest_src) or quest_src
    prop = safe_property_name(quest_src)
    if not typed_already(ctx.sc.property_refs, prop):
        ctx.sc.property_refs[prop] = 'Quest'
    script = ctx.xref.get_quest_script_type(quest_src) if ctx.xref else 'Quest'
    if call.name == 'startquest' and script != 'Quest':
        return f'{script}.TES4Start({prop} as {script})'
    papyrus = {'startquest': 'Start', 'stopquest': 'Stop',
               'getquestrunning': 'IsRunning', 'getqr': 'IsRunning',
               'completequest': 'CompleteQuest',
               'isquestcompleted': 'IsCompleted', 'getquestcompleted': 'IsCompleted',
               'getqc': 'IsCompleted'}[call.name]
    return f'{prop}.{papyrus}()'


@command('resetinterior')
def reset_interior(ctx, call) -> str:
    """ResetInterior -- reset the cell and send home the references moved into it.

    The importer lists those references per cell (`TES4Movers_<cell>`).
    See: docs/commentary/script_convert.md#resetinterior-sends-moved-refs-home
    """
    parts = ctx.arg_srcs()
    cell_src = parts[0].strip() if parts else ''
    if not cell_src:
        return None
    cell = safe_property_name(cell_src)
    movers = safe_property_name(f'TES4Movers_{cell_src.lower()}')
    if not typed_already(ctx.sc.property_refs, cell):
        ctx.sc.property_refs[cell] = 'Cell'
    ctx.sc.property_refs[movers] = 'FormList'
    return f'TES4Polyfill.ResetInterior({cell}, {movers})'


def _held_as(ctx, name: str, kind: str, text: str = '') -> str:
    """`text` (default `name`) as a `kind`: cast when it is the script's own Form variable, else a property of that type."""
    if ctx.sc.var_types.get(name.lower()) == 'Form':
        return f'({text or name} as {kind})'
    ctx.sc.property_refs[name] = kind
    return text or name


@command('getglobalvalue', 'setglobalvalue')
def global_value(ctx, call) -> str:
    """OBSE GetGlobalValue / SetGlobalValue -- reach a global by NAME.

    Papyrus reaches a global through a GlobalVariable property, which the
    normal named-form path already builds.  Left unmapped the operand stayed a
    bare name and broke the enclosing expression ("unexpected name
    fbmwbmclawcost"), taking the werewolf script family down with it.
    """
    gname = call.source(0).strip()
    if not gname:
        return None
    safe = _held_as(ctx, safe_property_name(gname), 'GlobalVariable')
    if call.name == 'getglobalvalue':
        return ctx._global_read(safe) if safe in ctx.sc.property_refs else f'{safe}.GetValue()'
    return f'{safe}.SetValue({call.arg(1) if len(call) > 1 else 0})'


@command('getfirstref')
def get_first_ref(ctx, call) -> str:
    """GetFirstRef <formtype> -- open OBSE's walk over loaded references.

    Only the ACTOR walk (TES4 form type 69) converts: FindRandomActorFromRef is
    the one primitive of this shape.  A walk over any other form type
    neutralises to None, so the `While (<ref> != None)` the Label emits simply
    never runs -- inert, not wrong.
    """
    if call.source(0).strip() == '69':
        return 'Game.FindRandomActorFromRef(Game.GetPlayer(), 4096.0)'
    return ctx.note(f'{call.raw_name} over form type '
                    f'{call.source(0).strip() or "?"} - Papyrus iterates '
                    f'actors only', value='None')


@command('getpcmiscstat', 'modpcmiscstat')
def pc_misc_stat(ctx, call) -> str:
    """Get/ModPCMiscStat <index> [amount] -- Skyrim names the stat instead of numbering it;
    one Oblivion's engine kept is our TES4MiscStat<NN> global (plus Skyrim's on a read).

    See: docs/commentary/script_convert.md#pc-misc-stat-names
    See: docs/commentary/morrowind_runtime.md#statistics-tab
    """
    src = call.source(0).strip()
    if src.strip('"').lower() == 'times addicted':
        ctx.sc.property_refs[TIMES_ADDICTED] = 'GlobalVariable'
        return f'{TIMES_ADDICTED}.GetValueInt()'
    idx = int(src) if src.isdigit() else -1
    name = TES4_MISC_STAT_NAMES[idx] if 0 <= idx < len(TES4_MISC_STAT_NAMES) else ''
    if not is_script_kept(idx):
        if not name:
            return ctx.note(f'{call.raw_name} {src} - Skyrim tracks no such stat')
        if call.name == 'modpcmiscstat':
            return f'Game.IncrementStat("{name}", {call.arg(1, "1")})'
        return f'Game.QueryStat("{name}")'
    held = misc_stat_global(idx)
    ctx.sc.property_refs[held] = 'GlobalVariable'
    if call.name == 'modpcmiscstat':
        return f'{held}.Mod({call.arg(1, "1")})'
    return f'(Game.QueryStat("{name}") + {held}.GetValueInt())' if name else f'{held}.GetValueInt()'


@command('call')
def udf_call(ctx, call) -> str:
    """OBSE `[ref.]Call <ScriptName> arg...` -- `<prop>.TES4Call(<calling ref>, args)`.

    The property is typed as the callee script and keyed on its CANONICAL
    EditorID, so two spellings of one script never declare two properties.
    The calling reference is the function's `Self`; a quest script has none.
    A variable in the name's place holds the one function the form lists do.
    See: docs/commentary/script_convert.md#udf-calling-reference
    """
    target = call.source(0).strip().rstrip(',')
    if not target:
        return None
    if target.lower() in ctx.sc.local_vars:
        target = ctx.xref.listed_function if ctx.xref else ''
        if not target:
            return ctx.note(f'{call.written()} - calls whichever function its variable holds')
    fid = ctx.xref.edid_to_formid.get(target.lower(), '') if ctx.xref else ''
    canon = ctx.xref.formid_to_edid.get(fid, target) if fid else target
    prop = safe_property_name(canon)
    ctx.sc.property_refs[prop] = papyrus_script_name(canon)
    caller = ctx._resolve_objref_ref(call.ref, call.extends)
    if caller == 'Self' and call.extends == 'Quest' and not ctx.sc.in_udf:
        caller = 'None'
    args = [caller] + [call.arg(i) for i in range(1, len(call))]
    ctx.sc.udf_calls.append((prop, tuple(args)))
    return f'{prop}.TES4Call({", ".join(args)})'


# ---------------------------------------------------------------------------
# Dialogue and topics
# ---------------------------------------------------------------------------

def _awaits(ctx, topic: str) -> bool:
    """True when the script being converted waits for its line of `topic`: SayToDone, or a stage the line sets."""
    lines = getattr(ctx.xref, 'awaited_lines', None) or {}
    return (waits_on(ctx._tree.blocks if ctx._tree else (), topic)
            or topic.lower() in lines.get((ctx.sc.edid or '').lower(), ()))


@command('say', 'sayto', 'saycustom')
def say(ctx, call) -> str:
    """Say / SayTo -- speak a topic.  SayTo names the TARGET first, the topic second.

    Say is on ObjectReference, so its receiver is never promoted to Actor. A
    poll's Say of a line its script waits on (_awaits) asks until the line
    begins (SayUntilBegun). A speak-as site (`Say <topic> <flag> <NPC>
    <flag>`) speaks through the importer's voiced TACT and its one-action
    scene. GREETING says the speaker's quest's greeting (say_greeting).
    See: docs/commentary/tes5_import_dialogue.md#speaker-activator-construction
    """
    parts = ctx.arg_srcs()
    n = 1 if (call.name == 'sayto' and len(parts) >= 2) else 0
    name = parts[n].strip().split()[0] if len(parts) > n else ''
    topic = 'None'
    if name:
        topic = safe_property_name(name)
        ctx._mark_topic_property(name)

    ref = ctx._resolve_objref_ref(call.ref, call.extends)
    emitter = call.ref or (SELF_EMITTER if call.extends == 'ObjectReference' else '')
    scene = ctx._say_speak_as(emitter, parts, call.name)
    greeting = '' if scene or name.lower() != 'greeting' else say_greeting(ctx, call, ref)
    if greeting:
        return greeting
    if not scene:
        if name and ctx._say_may_block() and _awaits(ctx, name):
            return f'TES4Polyfill.SayUntilBegun({ref}, {topic})'
        return f'{ref}.Say({topic})'
    if name and ctx.sc.var_types.get(name.lower()):
        topic = 'None'
    wait = ', True' if ctx._say_may_block() else ''
    return f'TES4Polyfill.SpeakAs({topic}, {scene}{wait})'


@command('startconversation')
def start_conversation(ctx, call) -> str:
    """StartConversation -- the topic INFO is the payload, not just the target.

    Discarding it as `Say(None)` silenced every scripted NPC-NPC conversation
    (DANocturnal's Bejeen/Nocturnal talk, MQ12's Jauffre/Martin council, MS10's
    Llevana scene) and lost their SetStage results.  Per UESP the Topic
    argument is explicitly optional, and omitting it opens the conversation on
    the GREETING -- a real resolvable topic rather than "nothing to say";
    dropping those silenced 64 call sites, all the standard walk-up beat.
    """
    parts = ctx.arg_srcs()
    talker = _talker_opens(ctx, call, parts)
    if talker:
        return talker
    ref = ctx._resolve_self_ref(call.ref, call.extends, actor_func=True)
    greet = _force_greet(ctx, ref, parts)
    if greet:
        return greet
    if len(parts) >= 2 and parts[1].strip():
        topic = parts[1].strip().split()[0]
        ctx._mark_topic_property(topic)
        route = ctx.conversation_starts.get(topic.lower())
        if route:
            return _walk(ctx, call, route)
        return f'{ref}.Say({call.arg(1)})'
    ctx.sc.property_refs['GREETING'] = 'Topic'
    return f'{ref}.Say(GREETING)'


def _talker_opens(ctx, call, parts: list) -> str:
    """`<talking activator>.StartConversation Player`: the player activates it, which opens its dialogue.

    '' for an actor, an unknown receiver or another listener.
    See: docs/commentary/script_convert.md#a-talking-activator-starts-a-conversation
    """
    sig = ctx.xref.get_base_signature(call.ref) if call.ref and ctx.xref else ''
    if sig != 'TACT' or not parts or parts[0].strip().lower() not in PLAYER_TOKENS:
        return ''
    return f'{ctx._resolve_objref_ref(call.ref, call.extends)}.Activate(Game.GetPlayer())'


def _walk(ctx, call, route: str) -> str:
    """The plugin's StartConversation walk; in a poll, bracketed by the overlap deadline.

    The walk waits out the whole conversation, so the poll's insurance pass
    must not re-run the call meanwhile.
    See: docs/commentary/tes5_import_dialogue.md#script-started-conversation-chains
    """
    listener = ctx._cast(ctx.arg_expr(0, call.extends), 'Actor')
    run = f'{route}.Run({_actor_arg(ctx, call)}, {listener}, {call.arg(1)})'
    if ctx._current_event != 'Event OnUpdate()':
        return run
    ctx.sc.uses_conv_walk = True
    return '\n  '.join((f'{CONV_WALK_VAR} = TES4Polyfill.WalkDeadline()', run,
                        f'{CONV_WALK_VAR} = 0.0'))


def _force_greet(ctx, ref: str, parts: list) -> str:
    """`StartConversation Player [<topic>]`: fill an alias of the topic's force-greet pool.

    Papyrus cannot open dialogue, so the actor joins a ForceGreet package that
    walks over and opens the topic; '' when the target is not the player or
    the importer planned no pool for this topic. A poll's own request says so.
    See: docs/commentary/tes5_import_dialogue.md#a-polls-request-loses-to-the-talk
    """
    if not parts or parts[0].strip().lower() not in PLAYER_TOKENS:
        return ''
    named = len(parts) >= 2 and parts[1].strip()
    topic = parts[1].strip().split()[0].lower() if named else ''
    slot = ctx.force_greet_slots.get(topic)
    if not slot:
        return ''
    ctx.sc.property_refs[FORCE_GREET_QUEST] = 'Quest'
    greet = 'PolledGreet' if ctx._current_event == 'Event OnUpdate()' else 'ForceGreet'
    return (f'TES4Polyfill.{greet}({FORCE_GREET_QUEST}, {slot[0]}, '
            f'{slot[1]}, {ref})')


def _actor_arg(ctx, call) -> str:
    """The call's receiver as an Actor expression, for passing to TES4Polyfill."""
    ref = ctx._resolve_self_ref(call.ref, call.extends, actor_func=True)
    if ref != 'Self' or call.extends == 'Actor':
        return ref
    return '(Self as Actor)'


@command('forceflee', 'flee')
def force_flee(ctx, call) -> str:
    """ForceFlee [cell] [ref]: hand the actor its destination's Flee package.

    See: docs/commentary/script_convert.md#forceflee-is-a-package
    """
    slot = ctx.force_flee_slots.get(flee_key(ctx.arg_srcs()))
    if not slot:
        return ctx.note(f'NE: {call.raw_name} - no ForceFlee pool for this destination')
    ctx.sc.property_refs[FORCE_FLEE_QUEST] = 'Quest'
    return (f'TES4Polyfill.FillPoolSlot({FORCE_FLEE_QUEST}, {slot[0]}, '
            f'{slot[1]}, {_actor_arg(ctx, call)})')


@command('addtopic')
def add_topic(ctx, call) -> str:
    """AddTopic opens a GATED topic's unlock gate and hands MorrowindRuntime
    the topic's display name.

    Skyrim has no AddTopic, so visibility is re-expressed as one
    `TES4Unlock_<topic>` global per explicitly-added topic.  A script AddTopic
    is the THIRD reveal route after INFO and quest-stage fragments.

    See: docs/commentary/tes5_import_dialogue.md#addtopic-unlock-globals
    See: docs/commentary/morrowind_runtime.md#tes4-addtopic-teaches-tes3-topics
    """
    topic = call.source(0).strip().strip('"')
    line = add_topic_call(ctx.topic_reveals, topic)
    if not line:
        return ctx.note(f'{call.raw_name} (unknown topic)')
    gate = ctx.topic_reveals[topic.lower()][0]
    if gate:
        ctx.sc.property_refs.setdefault(gate, 'GlobalVariable')
    return line


# ---------------------------------------------------------------------------
# Animation
# ---------------------------------------------------------------------------

@command('playgroup')
def play_group(ctx, call) -> str:
    """PlayGroup -- the API depends on WHAT THE TARGET IS.

    Animated OBJECTS (activators/doors/statics with a NiControllerManager) keep
    their TES4 sequences, so `PlayGroup Forward 0` is
    `PlayAnimation("Forward")`.  Debug.SendAnimationEvent only works on
    behavior-graph ACTORS and silently does nothing on an activator, while
    PlayAnimation on an ACTOR corrupts its behavior graph
    (BShkbAnimationGraph/hkbRagdollDriver crash).

    Routing explicit-ref calls to SendAnimationEvent unconditionally was wrong:
    `CGPrisonSecretWallRef.playgroup forward 1` (CharacterGen's secret door,
    base ACTI prisonSecretWall01, whose NIF carries the Forward sequence)
    became SendAnimationEvent(..., "moveStart") and did nothing, so Renault
    threw the switch and the wall never moved -- while the SELF-call on the
    very next line converted correctly, making two identical TES4 statements
    behave differently.  Resolve the base record and treat only real actors as
    actors; an UNKNOWN target keeps the graph event, which is inert on an
    object but never corrupts an actor.
    """
    anim = call.source(0, 'Idle').rstrip(',').strip('"').strip("'") or 'Idle'
    if call.ref:
        sig = ctx.xref.get_base_signature(call.ref) if ctx.xref else ''
        sig = sig or _traced_signature(ctx, call.ref)
        is_actor = sig in ACTOR_SIGS if sig else True
    else:
        is_actor = call.extends in ('Actor', 'ActiveMagicEffect', 'TopicInfo')

    if is_actor:
        # SendAnimationEvent takes an ObjectReference, and TES4 aims PlayGroup
        # at doors and animated statics as often as at actors, so promoting the
        # property to Actor would leave the VM unable to bind a REFR.
        event = ANIM_GROUP_EVENTS.get(anim.lower(), anim)
        ref = ctx._resolve_objref_ref(call.ref, call.extends)
        return f'Debug.SendAnimationEvent({ref}, "{event}")'

    # NiControllerSequence names in Oblivion NIFs are capitalized.
    obj = (ctx._resolve_objref_ref(call.ref, call.extends) if call.ref
           else ctx._implicit_self(call.extends))
    play = f'TES4Polyfill.PlayGroup({obj}, "{anim.capitalize()}")'
    return (f'{play}\n  TES4Polyfill.ReleaseBreakaway({obj})'
            if _needs_havok_release(ctx, call) else play)


def _traced_signature(ctx, ref: str) -> str:
    """Animated-object signature a ref VARIABLE provably holds, or '' when unproven.

    Proof is its one assignment source (`getSelf`, `getParentRef`) resolving to
    a SEQUENCE_OBJECT_SIGS base; a variable declared Actor, or one another
    script assigns, proves nothing.  TRIPWIRE: a target promoted here skips
    `_needs_havok_release`, which resolves the receiver by EditorID -- a held
    prop reached through a variable would play its clip and never be released.
    See: docs/commentary/script_convert.md#playgroup-variable-target
    """
    source = ctx.sc.ref_sources.get(ref.lower(), '')
    if not source or not ctx.xref or ctx.type_of(ref) == 'Actor':
        return ''
    if ctx.xref.remotely_assigned(ctx.sc.edid, ref):
        return ''
    sig = (ctx.xref.script_self_signature(ctx.sc.edid) if source == 'getself'
           else ctx.xref.script_parent_signature(ctx.sc.edid))
    return sig if sig in SEQUENCE_OBJECT_SIGS else ''


def _needs_havok_release(ctx, call) -> bool:
    """Is this target a prop Havok holds rigid until the clip ends?

    Oblivion holds two families rigid until a script fires: break-apart props
    (mwallplankbreakaway01's planks) and whole constrained trap islands
    (ctrapswingmacelong01, ctrigtripwire01).  Both are keyframed bodies with
    real mass and Unyielding = 1 -- the clip only creaks the piece off its
    mounting and HAVOK does the visible part once it ends.  CTrapLogs01SCRIPT
    says so in its own header: "On activation havok will turn on and logs will
    roll".  Skyrim keyframed bodies never yield to gravity, so without a
    release the planks hang half-broken and the tripwire never snaps.

    Which objects get it is decided by the MESH, not by the animation group:
    'forward' is 491 of Oblivion's 850 playgroup calls and is overwhelmingly
    gates and portcullises that must follow their clip exactly, yet it is also
    the tripwire's break group.  The group name cannot separate them; the mesh
    can.  The release stays inert on anything not held, because every other
    animated object converts to a mass-0 keyframed body.
    """
    if not ctx.xref:
        return False
    if call.ref:
        return ctx.xref.needs_havok_release(call.ref)
    return ctx.xref.script_owner_needs_havok_release(ctx.sc.edid)


# ---------------------------------------------------------------------------
# Position and movement
# ---------------------------------------------------------------------------

@command('setpos', 'setangle')
def set_pos(ctx, call) -> str:
    """SetPos / SetAngle -- one axis, written through the three-axis native.

    The other two axes are read back.  The axis may be followed by a
    comma (`SetPos Z, PlacePosZ`).  Inside a poll body the step
    is a `GlideAxis` glide instead, since the native fades the 3D back in; a
    step taken from the object's own pose is a per-frame rate, which
    `SpinAxis` hands to TESRuntime as a rate per second.  A turn of the player
    to a fixed angle keeps the native: a glide holds the position too.

    See: docs/commentary/script_convert.md#the-player-turns-without-a-glide
    """
    axis = call.source(0, 'X').strip().strip(',').upper()
    if axis not in ('X', 'Y', 'Z'):
        axis = 'X'
    value = call.arg(1, '0')
    ref = ctx._resolve_objref_ref(call.ref, call.extends)
    rate = _step_rate(ctx, call.name, call.args, call.ref, call.extends) if ctx.sc.glide_secs else ''
    turns_player = call.name == 'setangle' and ref == 'Game.GetPlayer()' and not rate
    if ctx.sc.glide_secs and not turns_player:
        slot = 'XYZ'.index(axis) + (3 if call.name == 'setangle' else 0)
        glide = (f'TES4_GlideRefs, TES4_GlideGoals, {ctx.sc.glide_secs})')
        if rate:
            return _spin(ctx, call, f'{ref}, {slot}, {value}, {rate}, ', glide)
        return f'TES4Polyfill.GlideAxis({ref}, {slot}, {value}, {glide}'
    verb = 'Position' if call.name == 'setpos' else 'Angle'
    coords = [value if a == axis else f'{ref}.Get{verb}{a}()'
              for a in ('X', 'Y', 'Z')]
    return f'{ref}.Set{verb}({", ".join(coords)})'


@command('getangle')
def get_angle(ctx, call):
    """GetAngle in a poll that moves things: 0 to 360 as TES4 gives it; Skyrim's counts on past a full turn.

    Declines elsewhere and for the player, so the command row converts it.
    See: docs/commentary/script_convert.md#an-angle-stays-within-a-turn
    """
    axis = call.source(0, 'X').strip().strip(',').upper()
    ref = ctx._resolve_objref_ref(call.ref, call.extends)
    if not ctx.sc.glide_secs or axis not in ('X', 'Y', 'Z') or ref == 'Game.GetPlayer()':
        return None
    return f'TES4Polyfill.AxisOf({ref}, {3 + "XYZ".index(axis)})'


@command('rotate')
def rotate(ctx, call):
    """Rotate <axis> <degrees per second> inside a poll: a `SpinAxis` turn at that rate.

    Without TESRuntime the glide falls back to one pass's worth of turning.
    Declines outside a poll, so the command row notes it.

    See: docs/commentary/script_convert.md#gamemode-steps-are-rates
    """
    if not ctx.sc.glide_secs or len(call.args) < 2:
        return None
    axis = call.source(0, 'Z').strip().strip(',').upper()
    if axis not in ('X', 'Y', 'Z'):
        return None
    ref = ctx._resolve_objref_ref(call.ref, call.extends)
    rate = call.arg(1, '0')
    value = f'TES4Polyfill.AxisOf({ref}, {3 + "XYZ".index(axis)}) + ({rate}) * {ctx.sc.glide_secs}'
    return _spin(ctx, call, f'{ref}, {3 + "XYZ".index(axis)}, {value}, {rate}, ',
                 f'TES4_GlideRefs, TES4_GlideGoals, {ctx.sc.glide_secs})')


def _step_rate(ctx, name: str, args, ref, extends: str) -> str:
    """The rate per second of a Rotate, or of a SetPos/SetAngle stepping from its own axis read, else ''."""
    if len(args) < 2:
        return ''
    if name == 'rotate':
        return _expr.emit(ctx, args[1], extends)
    step = ctx.sc.relative_sets.get(move_key(name, args, ref))
    if not step:
        return ''
    sign = '-' if step[2] < 0 else ''
    return f'{sign}({_expr.emit(ctx, step[1], extends)}){rate_scale(step[1])}'


def _spin(ctx, call, moved: str, glide: str) -> str:
    """A SpinAxis, or the SpinFor that ends where one of the poll's own tests ends the move.

    See: docs/commentary/script_convert.md#a-spin-ends-at-its-limit
    """
    spin = f'TES4Polyfill.SpinAxis({moved}{glide}'
    lines = []
    for stop in ctx.sc.spin_stops.get(move_key(call.name, call.args, call.ref), ()):
        left = _spin_left(ctx, stop, call.extends)
        if not left:
            continue
        until = f'TES4Polyfill.SpinFor({moved}{left}, {glide}'
        if not (stop.others or lines):
            return until
        when = ' && '.join(f'({_expr.emit(ctx, other, call.extends)})' for other in stop.others) or 'True'
        lines += [f'{"ElseIf" if lines else "If"} {when}', f'  {until}']
    return '\n'.join([*lines, 'Else', f'  {spin}', 'EndIf']) if lines else spin


def _spin_left(ctx, stop, extends: str) -> str:
    """The SpinLeft call timing `stop`'s leading move to its limit, '' when that move is no spin."""
    lead = stop.lead
    target = getattr(lead.receiver, 'name', '')
    rate = _step_rate(ctx, lead.called, lead.args, target, extends)
    if not rate:
        return ''
    kind, axis, _name = move_key(lead.called, lead.args, target)[1]
    ref = ctx._resolve_objref_ref(target, extends)
    slot = 'XYZ'.index(axis) + (3 if kind == 'angle' else 0)
    limit = _expr.emit(ctx, stop.limit, extends)
    return f'TES4Polyfill.SpinLeft({ref}, {slot}, {rate}, {">" in stop.op}, {limit})'


@command('positionworld')
def position_world(ctx, call) -> str:
    """PositionWorld x, y, z, angleZ, worldspace -- teleport to absolute coords.

    Papyrus splits this into SetPosition + SetAngle (both on ObjectReference);
    there is no worldspace parameter, so that operand is dropped.  Emitted
    verbatim before, it was an undefined function and every mount-recall in
    TeleportRueckkehr failed to compile.
    """
    if len(call) < 3:
        return ctx.note(f'{call.written()} (could not parse)')
    ref = ctx._resolve_objref_ref(call.ref, call.extends)
    xyz = ', '.join(call.arg(i) for i in range(3))
    out = f'{ref}.SetPosition({xyz})'
    if len(call) >= 4:
        out += f'\n  {ref}.SetAngle(0.0, 0.0, {call.arg(3)})'
    return out


# ---------------------------------------------------------------------------
# Actors, factions and combat
# ---------------------------------------------------------------------------

@command('startcombat')
def start_combat(ctx, call) -> str:
    """StartCombat -- TES4's call FORCES the fight.

    Aggression, disposition and faction relations are all ignored (UESP
    Oblivion:StartCombat; CharacterGen stage 74 has the final assassin, base
    aggression 0 and a faction the Emperor's faction Friends at +50, cut the
    Emperor down purely on the strength of this call).  Skyrim's
    Actor.StartCombat is only a nudge the combat AI immediately re-evaluates:
    an Aggression-0 actor exits combat at once -- vanilla's own turn-hostile
    fragment (MS08) pairs SetEnemy with SetAV Aggression 1 for exactly this
    reason -- and a target the actor has no hostile reaction to is dropped as
    invalid.  TES4Polyfill.ForceCombat supplies both preconditions before the
    native.  A player-driven attack needs no forcing.
    """
    if not len(call):
        return None
    ref = ctx._resolve_self_ref(call.ref, call.extends, actor_func=True)
    target = _as_actor(ctx, call.arg(0))
    if (call.ref or '').lower() in ('player', 'playerref'):
        return f'{ref}.StartCombat({target})'
    if ref == 'Self' and call.extends == 'ObjectReference':
        # A bare StartCombat in a script NOT attached to an actor (Nehrim's
        # unused MQ33Sarantha02Script: `StartCombat, Player`).  ForceCombat's
        # parameter is Actor-typed and Papyrus will not pass an
        # ObjectReference there; on a non-actor the cast is None and the call
        # is a logged no-op -- what Oblivion did with it too.
        ref = '(Self as Actor)'
    return ctx._force_combat_call(ref, target)


@command('stopcombat')
def stop_combat(ctx, call) -> str:
    """StopCombat -- also takes back the hostility ForceCombat added.

    See: docs/commentary/script_convert.md#stopcombat-undoes-forcecombat
    """
    ref = ctx._resolve_self_ref(call.ref, call.extends, actor_func=True)
    if ref == 'Self' and call.extends == 'ObjectReference':
        ref = '(Self as Actor)'
    return ctx._end_combat_call(ref)


def _targets_player(call) -> bool:
    """True when the call's first argument names the player."""
    return bool(len(call)) and call.source(0).rstrip(',').strip().lower() in PLAYER_TOKENS


@command('getdisposition')
def get_disposition(ctx, call) -> str:
    """GetDisposition toward the player: the subject's TES4DispositionFaction rank.

    Declines any other target, which the row reads as 50.
    See: docs/commentary/tes5_import_actors.md#faction-player-disposition
    """
    if not _targets_player(call):
        return None
    ctx.sc.property_refs[DISPOSITION_FACTION] = 'Faction'
    ref = ctx._resolve_self_ref(call.ref, call.extends, actor_func=True)
    return f'TES4Polyfill.GetDisposition({actor_subject(ref, call.extends)}, {DISPOSITION_FACTION})'


def _disposition_factions(ctx) -> str:
    """Register the three disposition faction properties; return them as arguments."""
    names = (DISPOSITION_FACTION, AGGRESSION_FACTION, HOSTILE_FACTION)
    ctx.sc.property_refs.update(dict.fromkeys(names, 'Faction'))
    return ', '.join(names)


def _mod_player_disposition(ctx, call, ref: str) -> str:
    """TES4Polyfill.ModDisposition: the caller's rank moves, then the attack rule."""
    return (f'TES4Polyfill.ModDisposition({actor_subject(ref, call.extends)}, '
            f'({call.arg(1)}) as Int, {_disposition_factions(ctx)})')


@command('moddisposition')
def mod_disposition(ctx, call) -> str:
    """ModDisposition -- toward the player, the caller's TES4DispositionFaction rank.

    Between NPCs there is no rank to move, so only a full -100 drop,
    Oblivion's "make them hostile" idiom, survives, as combat.  DIRECTION
    MATTERS: `<actor>.ModDisposition <target> <value>` changes the CALLING
    actor's disposition toward the target, so the caller is the aggressor
    (Dark16Kiss: Ungolim turns on the player, never the reverse).
    See: docs/commentary/tes5_import_actors.md#faction-player-disposition
    """
    if _targets_player(call) and len(call) >= 2:
        return _mod_player_disposition(
            ctx, call, ctx._resolve_self_ref(call.ref, call.extends, actor_func=True))
    parts = ctx.arg_srcs()
    try:
        hostile = len(parts) >= 2 and int(parts[-1]) <= -100
    except ValueError:
        hostile = False
    if not hostile:
        return ctx.note('ModDisposition')
    target = _as_actor(ctx, call.arg(0))
    ref = ctx._resolve_self_ref(call.ref, call.extends, actor_func=True)
    if (call.ref or '').lower() in ('player', 'playerref'):
        return f'{ref}.StartCombat({target})'
    return ctx._force_combat_call(ref, target)


def _is_player(ref: str) -> bool:
    """Is this converted expression the player?"""
    return ref.lower() in ('player', 'playerref', 'game.getplayer()')


def _end_players_glide(ctx, ref: str) -> str:
    """The statement that ends a glide the poll gave the player, or '' for another actor or a still script."""
    return f'{ref}.StopTranslation()\n  ' if _is_player(ref) and ctx.sc.moves_in_poll else ''


def _hold_pushed_player(ctx, move: str, target: str) -> str:
    """`move`, repeated until the player this script pushed over has stayed at `target` for a second.

    See: docs/commentary/script_convert.md#a-pushed-player-is-placed-until-they-stay
    """
    if not ctx.sc.pushes_player:
        return move
    ctx.sc.held_moves += 1
    held, tries = (f'TES4_{name}{ctx.sc.held_moves}' for name in ('Held', 'Tries'))
    return '\n'.join([
        move, f'Int {held} = 0', f'Int {tries} = 0', f'While {held} < 5 && {tries} < 40',
        '  Utility.Wait(0.2)', f'  {held} += 1', f'  {tries} += 1',
        f'  If Game.GetPlayer().GetDistance({target}) > 64', f'    {move}', f'    {held} = 0', '  EndIf', 'EndWhile'])


@command('pushactoraway')
def push_actor_away(ctx, call) -> str:
    """PushActorAway -- the pushed target must be Actor-typed; a player the script glides is let go first.

    See: docs/commentary/script_convert.md#a-teleport-ends-the-glide
    """
    ref = ctx._resolve_objref_ref(call.ref, call.extends)
    target = _as_actor(ctx, call.arg(0)) if len(call) else 'Game.GetPlayer()'
    force = call.arg(1, '1.0')
    if not ctx.fallout_source:
        force = push_force(ctx, target, force)
    push = f'{ref}.PushActorAway({target}, {force})'
    ctx.sc.pushes_player = ctx.sc.pushes_player or _is_player(target)
    return _end_players_glide(ctx, target) + push


@command('setpcfactionmurder', 'setpcfactionattack', 'setpcfactionsteal')
def set_pc_faction_crime(ctx, call) -> str:
    """The WRITE side of TES4's three per-faction crime booleans.

    Skyrim has no equivalent, so they are reconstructed from the crime-gold
    split.  Writing the flag true means "make this crime stand": raise the
    bounty into the matching band -- murder must clear the threshold, assault
    and theft sit below it.  Census of Skyrim.esm: all 14 real crime factions
    use murder=1000, assault=40 in CRVA, and the importer writes those same
    amounts for every converted crime faction.
    """
    if not len(call):
        return f';NE: {call.raw_name} missing faction arg'
    faction = call.arg(0)
    ctx.sc.property_refs[call.source(0).strip()] = 'Faction'
    violent = call.name != 'setpcfactionsteal'
    setter = 'SetCrimeGoldViolent' if violent else 'SetCrimeGold'
    if call.source(1, '1') in ('0', '0.0'):
        return f'{faction}.{setter}(0)'
    amount = {'setpcfactionmurder': TES4_MURDER_BOUNTY,
              'setpcfactionattack': TES4_ASSAULT_BOUNTY}.get(
                  call.name, TES4_STEAL_BOUNTY)
    return f'{faction}.{setter}({amount})'


@command('setfactionrank')
def set_faction_rank(ctx, call) -> str:
    """SetFactionRank -- a NEGATIVE rank is REMOVAL, not a rank.

    A literal negative emits `RemoveFromFaction`; a non-negative literal goes
    through the polyfill's SetRank, which also moves a rank the base record
    lists. A VARIABLE rank routes through the polyfill, which branches on the
    sign at runtime.
    See: docs/commentary/script_convert.md#setfactionrank--1-is-removal
    See: docs/commentary/morrowind_runtime.md#a-base-listed-faction-rank
    """
    if len(call) < 2:
        return None
    ref = ctx._resolve_self_ref(call.ref, call.extends, actor_func=True)
    if ref == 'Self' and call.extends != 'Actor':
        ref = '(Self as Actor)'
    faction = call.arg(0)
    try:
        if float(call.source(1).strip()) < 0:
            return f'{ref}.RemoveFromFaction({faction})'
        return f'TES4Polyfill.SetRank({ref}, {faction}, {call.arg(1)})'
    except ValueError:
        return f'TES4Polyfill.SetFactionRank({ref}, {faction}, {call.arg(1)})'


def _as_actor(ctx, target: str) -> str:
    """Cast or register `target` so it is Actor-typed at the call site."""
    vtype = ctx.sc.var_types.get(target.lower(), '')
    ptype = ctx.sc.property_refs.get(target, '')
    if is_generated_script_type(ptype) \
            or 'ObjectReference' in (ptype, vtype):
        return f'({target} as Actor)'
    if not ptype and not vtype and target.isidentifier():
        ctx.sc.property_refs[target] = 'Actor'
    return target


# ---------------------------------------------------------------------------
# Magic
# ---------------------------------------------------------------------------

@command('pme', 'playmagiceffectvisuals', 'sme', 'stopmagiceffectvisuals')
def magic_effect_visuals(ctx, call) -> str:
    """pme / sme: play or stop a magic effect's model, which its Visual Effect record shows; never its shader.

    See: docs/commentary/script_convert.md#magic-effect-visuals
    """
    code = call.source(0)
    if not ctx.xref or code.strip('"').lower() not in ctx.xref.mgef_models:
        return ctx.note(f'{call.written()} (the effect has no model to show)')
    ref = ctx._resolve_objref_ref(call.ref, call.extends)
    visuals = mgef_visuals_name(code)
    ctx.sc.property_refs[visuals] = 'VisualEffect'
    if call.name in ('sme', 'stopmagiceffectvisuals'):
        return f'{visuals}.Stop({ref})'
    return f'{visuals}.Play({ref}, {call.arg(1, "-1.0")})'


def _is_mgef(xref, edid: str) -> bool:
    """True when an EditorID names a magic effect."""
    fid = xref.edid_to_formid.get(edid.lower(), '') if xref else ''
    return bool(fid) and xref.record_type.get(fid) == 'MGEF'


def _effect_family_test(ctx, call, effect_edid: str) -> str:
    """`<actor>.HasMagicEffectWithKeyword(<family>)`: true while any copy of the MGEF is on the actor.

    See: docs/commentary/tes5_import_magic.md#effect-families
    """
    kw = mgef_family_keyword_name(effect_edid)
    row = Cmd(f'{{ref}}.HasMagicEffectWithKeyword({kw})', ACTOR,
              self_type=(kw, 'Keyword'))
    return emit_row(ctx, row, call.ref, call.raw_name, call.src, call.extends)


@command('isspelltarget')
def is_spell_target(ctx, call) -> str:
    """IsSpellTarget X -- the family test of X's first effect that is an MGEF.

    Papyrus has no per-spell test; the effect the spell applies is the
    nearest one.
    """
    effects = ctx.xref.spell_effects.get(call.source(0, '').strip('"').lower(),
                                         ()) if ctx.xref else ()
    code = next((c for c, _ in effects if _is_mgef(ctx.xref, c)), '')
    if not code:
        return ctx.note(f'{call.written()} (spell has no convertible effect)',
                        value='False')
    return _effect_family_test(ctx, call, code)


@command('isplayable', 'isplayable2')
def is_playable(ctx, call) -> str:
    """OBSE IsPlayable [object]: the argument's playable flag, else the receiver's."""
    target = (call.arg(0) if len(call)
              else ctx._resolve_objref_ref(call.ref, call.extends))
    return f'TES4Polyfill.IsPlayable({target})'


@command('hasmagiceffect')
def has_magic_effect(ctx, call) -> str:
    """HasMagicEffect X -- the family test of MGEF X; declines for anything else."""
    edid = call.source(0, '').strip('"')
    if not _is_mgef(ctx.xref, edid):
        return None
    return _effect_family_test(ctx, call, edid)


@command('getiscurrentpackage')
def get_is_current_package(ctx, call) -> str:
    """GetIsCurrentPackage -- exact when the argument is a converted PACK."""
    arg = call.source(0, '')
    fid = ctx.xref.edid_to_formid.get(arg.lower(), '') if (ctx.xref and arg) \
        else ''
    if not fid or ctx.xref.record_type.get(fid, '') != 'PACK':
        return ctx.note(call.written())
    ref = ctx._resolve_self_ref(call.ref, call.extends, actor_func=True)
    if ref == 'Self' and call.extends != 'Actor':
        ref = '(Self as Actor)'
    safe = safe_property_name(arg)
    ctx.sc.property_refs[safe] = 'Package'
    return f'({ref}.GetCurrentPackage() == {safe})'


#: EditorIDs of the import's FormLists pairing each forced package with its armed faction.
_FORCED_LISTS = ('TES4ScriptPackageList', 'TES4ScriptPackageArmed')

#: EditorID of the import's quest whose slots carry a forced package to an actor no alias names.
_FORCED_POOL = 'TES4ScriptPackagePool'


def _forced_list_props(ctx) -> tuple:
    """Register the two forced-package FormLists as properties; their names."""
    for name in _FORCED_LISTS:
        ctx.sc.property_refs[name] = 'FormList'
    return _FORCED_LISTS


@command('addscriptpackage')
def add_script_package(ctx, call) -> str:
    """AddScriptPackage Pkg -- arms Pkg on the actor; declines when Pkg is no converted PACK.

    See: docs/commentary/tes5_import_package.md#package-hosts
    """
    arg = call.source(0, '').strip('"')
    fid = ctx.xref.edid_to_formid.get(arg.lower(), '') if (ctx.xref and arg) else ''
    if not fid or ctx.xref.record_type.get(fid, '') != 'PACK':
        return None
    safe = safe_property_name(arg)
    ctx.sc.property_refs[safe] = 'Package'
    ref = ctx._resolve_self_ref(call.ref, call.extends, actor_func=True)
    ctx.sc.property_refs[_FORCED_POOL] = 'Quest'
    return 'TES4Polyfill.AddScriptPackage(%s, %s, %s, %s, %s)' % ((ref, safe) + _forced_list_props(ctx)
                                                                    + (_FORCED_POOL,))


@command('removescriptpackage')
def remove_script_package(ctx, call) -> str:
    """RemoveScriptPackage -- disarms the actor's forced package."""
    ref = ctx._resolve_self_ref(call.ref, call.extends, actor_func=True)
    return 'TES4Polyfill.RemoveScriptPackage(%s, %s)' % (ref, _forced_list_props(ctx)[1])


# ---------------------------------------------------------------------------
# OBSE strings and music
# ---------------------------------------------------------------------------

@command('sv_construct')
def sv_construct(ctx, call) -> str:
    """sv_Construct -- the ONE OBSE string command with an exact equivalent.

    It builds a string_var from a literal, and Papyrus String IS that literal.
    Falling through to the inert ar_/sv_ catch-all left
    `quizQuestion = sv_Construct "..."` as an undefined identifier, which
    failed the whole script -- Morroblivion's fbmwChargenQuestScript (the class
    quiz) is the site, and the Chargen-and-Transport start menu imports it, so
    the Imperial City transport NPC went down with it.  sv_Destruct stays a
    no-op: Papyrus strings are garbage-collected.
    """
    arg = call.source(0)
    if not arg:
        return '""'
    # A bare quoted literal passes straight through; anything else is an
    # expression (a format string plus args) the caller already handles.
    if arg.startswith('"') and arg.endswith('"') and arg.count('"') == 2:
        return arg
    return call.arg(0)


@command('streammusic')
def stream_music(ctx, call) -> str:
    """StreamMusic by FILE PATH.

    Skyrim's music system is form-driven (MusicType.Add() on a MUSC record), so
    a path cannot be played directly -- but the importer authors one MUSC per
    Special cue, named deterministically from that same path, so the call
    resolves to a real record.  Measured: 38 StreamMusic calls in Nehrim.esm,
    35 by path and 3 by bare category; Oblivion.esm has none.  A path with no
    converted file behind it (8 of Nehrim's references are dead on disk) still
    gets the inert marker, because binding a property to a record that was
    never written would abort the whole function at runtime.
    """
    cue = ctx._music_cue_property(call.source(0, '').strip('"\''))
    if cue:
        return f'{cue}.Add()'
    return ctx.note(f'{call.raw_name} - no converted music for '
                    f'({call.src.strip()})')


# ---------------------------------------------------------------------------
# Messages
# ---------------------------------------------------------------------------

@command('message', 'messagebox')
def message(ctx, call) -> str:
    """Message / MessageBox.

    Vanilla TES4 uses the same printf convention as the OBSE variants --
    `Message "%.0f seconds to close Great Gate!", remainingSec` -- so a format
    string WITH arguments goes through the concatenation helper.  Quoting only
    the first literal printed the specifier verbatim to the player: MQ14's
    Great Gate countdown read "%.0f seconds to close Great Gate!", and so did
    the bounty, the Dawnfang kill count and the Bruma statue's year (86 call
    sites, 16 SCPT + 70 INFO).
    """
    if call.name == 'messagebox':
        shown = _button_box(ctx, call, parse_button_box(call.src or ''))
        if shown is not None:
            return shown
    papyrus = _message_function(ctx, call.name)
    sources = ctx.arg_sources()
    if not sources:
        return f'{papyrus}("")'
    # The MESSAGE is the first argument; any that follow are button labels,
    # which Papyrus has no equivalent for.  Read it from the NODE rather than
    # by scanning for a closing quote: a literal containing the separator
    # (`"LEVEL AUFSTEIGEN!"`) survives here and did not survive the scan.
    first = sources[0]
    if first.startswith('"') and ctx._OBSE_FMT_RE.search(first[1:-1]):
        return f'{papyrus}({ctx._format_message_args(sources, call.extends)})'
    return (f'{papyrus}({first})' if first.startswith('"')
            else f'{papyrus}({ctx._quote_msg(first)})')


def _message_function(ctx, name: str) -> str:
    """The Papyrus call a text-only Message / MessageBox becomes.

    A full script's `Message` goes through its TES4_Notify helper
    (assemble.notify_helper); a fragment has no helpers and calls Debug directly.
    """
    if name == 'messagebox':
        return 'Debug.MessageBox'
    if not ctx.sc.edid:
        return 'Debug.Notification'
    ctx.sc.uses_notify = True
    return 'TES4_Notify'


def _box_values(ctx, call) -> list:
    """The box's format values, as Show()'s Float arguments (at most 9).

    They are the unquoted arguments between the text and the first button;
    Show() fills the text's `%f` specifiers from them in order.

    See: docs/commentary/script_convert.md#messagebox-values-fill-show
    """
    values = []
    for i, src in enumerate(ctx.arg_sources()[1:], start=1):
        if src.startswith('"') or len(values) == 9:
            break
        values.append(f'({ctx.arg_expr(i, call.extends)}) as Float')
    return values


@command('messageboxex')
def message_box_ex(ctx, call) -> str:
    """MessageBoxEX `"text|button|..."` as a MESG's Show(), or None.

    See: docs/commentary/script_convert.md#messageboxex-buttons
    """
    line = getattr(call.args[0], 'line', 0) if call.args else 0
    parsed = resolve_pipe_box(call.src or '', ctx.sc.source, line)
    return _button_box(ctx, call, parsed, values='%z' not in call.source(0))


def _button_box(ctx, call, parsed, values=True) -> str:
    """A MessageBox WITH buttons, as an authored MESG's Show().

    Show() parks this thread on the box and returns the clicked index, which
    TES4_TakeMsgButton() then hands to the script's GetButtonPressed poll
    exactly once (see message_menus.py -- the importer writes the MESG records
    this property binds to).  Returns None when there is no planned MESG (a
    fragment context, or plan drift), so the text-only box is still shown.
    """
    if not parsed:
        return None
    mesg = ctx._mesg_for_box(*parsed)
    if not mesg:
        return None
    ctx.sc.property_refs[mesg] = 'Message'
    ctx.sc.uses_msg_buttons = True
    shown = [mesg] + (_box_values(ctx, call) if values else [])
    return f'TES4_MsgButton = TES4_ShowMsg({", ".join(shown)})'


@command('isactionref')
def is_action_ref(ctx, call) -> str:
    """IsActionRef -- was the acting reference this one?

    The operand is always a REFERENCE, never a script variable, so the `player`
    keyword wins even in a script that also declares a local called Player
    (StartCelleAufzugTriggerZone01Script does): `IsActionRef player` asks
    whether the ACTOR was the player, while its own `Player` short is a
    separate trigger flag.  Resolving through the ordinary name path let the
    local-variable guard suppress the keyword and emitted
    `akActionRef == player`, comparing an ObjectReference against an Int.
    """
    if not len(call):
        return f'{ctx._get_action_ref_param()} == None'
    src = call.source(0).strip()
    arg = ('Game.GetPlayer()' if src.lower() in ('player', 'playerref')
           else call.arg(0))
    return f'{ctx._get_action_ref_param()} == {arg}'


# ---------------------------------------------------------------------------
# Spells, factions and actor state
# ---------------------------------------------------------------------------

@command('cast')
def cast(ctx, call) -> str:
    """`<caster>.Cast <spell> <target>` -- Papyrus makes the SPELL the subject.

    Skyrim spells it `Spell.Cast(akSource, akTarget)`, so TES4's spell argument
    becomes the receiver and the authored receiver becomes the source.  Emitted
    positionally it was a bare `Cast(spell, target)` -- an undefined function,
    and the 103 sites naming it took their whole scripts down.
    """
    if not len(call):
        return None
    raw = call.source(0).strip().strip('"')
    spell = call.arg(0, 'None')
    # Only claim the Spell typing when the name is still free.  A variable that
    # already resolved to something wider -- a `ref` read out of another
    # script's variable table lands as `Form` -- keeps its declaration, and the
    # cast goes on the CALL instead.
    cur = (ctx.sc.property_refs.get(spell, '')
           or ctx.sc.var_types.get(spell.lower(), ''))
    if cur in ('', 'ObjectReference'):
        ctx.sc.property_refs[raw] = 'Spell'
    elif cur != 'Spell':
        spell = f'({spell} as Spell)'
    # Spell.Cast(ObjectReference akSource, ObjectReference akTarget) -- the
    # caster is an ObjectReference.  TES4 fires spells from invisible marker
    # refs (SEHaskillSummonMarker, MG05ShockMark1, SE05SpellMarker1-3), all
    # STATs; promoting the source to Actor left an unbindable `Actor Property`
    # and the spell was never cast.
    source = ctx._resolve_objref_ref(call.ref, call.extends)
    target = call.arg(1) if len(call) > 1 else source
    slot = ctx.touch_cast_slots.get(touch_cast_key(call.ref, raw, call.source(1))) if len(call) > 1 else None
    if slot and (call.ref or call.extends == 'Actor'):
        ctx.sc.property_refs[TOUCH_CAST_QUEST] = 'Quest'
        return (f'TES4Polyfill.CastTouch({TOUCH_CAST_QUEST}, {slot[0]}, {slot[1]}, '
                f'{_actor_arg(ctx, call)}, {spell}, {target})')
    return f'{spell}.Cast({source}, {target})'


@command('isinfaction')
def is_in_faction(ctx, call) -> str:
    """IsInFaction -- Papyrus declares it on Actor, so the subject is cast."""
    if not len(call):
        return None
    ctx.sc.property_refs[safe_property_name(call.source(0).strip())] = 'Faction'
    ref = ctx._resolve_self_ref(call.ref, call.extends, actor_func=True)
    if ref == 'Self' and call.extends != 'Actor':
        ref = '(Self as Actor)'
    return f'{ref}.IsInFaction({call.arg(0)})'


@command('getdeadcount')
def get_dead_count(ctx, call) -> str:
    """GetDeadCount -- Skyrim has the SAME function, on ActorBase.

    `ActorBase.GetDeadCount()` is documented as "the number of actors of this
    type that have been killed", so the operand is a base form and the call
    converts exactly.  This previously emitted a literal 0 on the belief that
    no equivalent existed, which silently disabled 152 quest gates across
    Nehrim -- 126 of them plain "is at least one dead" checks that became
    `0 == 1`.
    """
    if len(call):
        return f'{ctx._actor_base_property(call.source(0), call.extends)}' \
               f'.GetDeadCount()'
    if call.ref:
        return f'{ctx._actor_base_property(call.ref, call.extends)}' \
               f'.GetDeadCount()'
    # A bare 0, NOT a trailing `;TODO`: this is an operand and gets embedded
    # mid-expression (`getdeadcount X + 3`), where a `;` would comment out the
    # rest of the line.
    return '0'


@command('setfactionreaction', 'modfactionreaction',
         'setreaction', 'modreaction')
def faction_reaction(ctx, call) -> str:
    """Set/ModReaction -- TES4's per-faction disposition matrix.

    Skyrim replaced it with faction RELATIONS, which Papyrus reaches through
    the polyfill; the two factions and the amount are the payload.

    A non-literal amount cannot be bucketed at conversion time, so it is
    bucketed at RUNTIME on the same sign -- a scripted variable still lands
    on a real enum tier instead of a dead modifier.
    """
    if len(call) < 2:
        return ctx.note(f'{call.raw_name} needs two factions')
    for n in (0, 1):
        name = call.source(n).strip()
        if name:
            ctx.sc.property_refs[safe_property_name(name)] = 'Faction'
    f1, f2 = call.arg(0), call.arg(1)
    tiered = ctx._faction_reaction_call(
        f1, f2, call.source(2, '0'),
        is_mod=call.name.startswith('mod'), extends=call.extends)
    if tiered is not None:
        return tiered
    amount = call.arg(2)
    return (f'if ({amount}) < 0\n'
            f'  {f1}.SetEnemy({f2}, false, false)\n'
            f'else\n'
            f'  {f1}.SetAlly({f2}, true, true)\n'
            f'endif')


@command('getincell')
def get_in_cell(ctx, call) -> str:
    """`<ref>.GetInCell <cell>` -- is the reference in that cell?

    TES4 matched the operand as a PREFIX over cell EditorIDs: `GetInCell
    Chorrol` is true anywhere in Chorrol, across all 86 of its cells.  A single
    `GetParentCell() == X` therefore under-tests a family name, so a prefix
    that names more than one cell becomes a generated `TES4_IsIn<Name>()`
    helper (see `_register_cell_family`).

    Exteriors cannot be Cell properties -- a Papyrus `Cell` binds only to an
    interior, and all 43 of vanilla Skyrim's Cell properties name interiors --
    so the helper compares those by worldspace and grid instead.
    """
    name = call.source(0).strip().strip('"')
    if not name:
        return None
    ref = ctx._resolve_objref_ref(call.ref, call.extends)

    interiors, exteriors = ((ctx.xref.split_cell_family(name))
                            if ctx.xref else ([], []))
    if len(interiors) + len(exteriors) > 1:
        helper = ctx._register_cell_family(name, interiors, exteriors)
        return f'{helper}({ref})'

    # A single cell compares directly.
    prop = safe_property_name(interiors[0] if interiors else name)
    ctx.sc.property_refs[prop] = 'Cell'
    return f'({ref}.GetParentCell() == {prop})'


# ---------------------------------------------------------------------------
# Ownership, essentiality and activation
# ---------------------------------------------------------------------------

@command('setessential')
def set_essential(ctx, call) -> str:
    """SetEssential -- TES4 names a BASE id (`SetEssential <base> 1`).

    The property must be typed to match what VMAD BINDS it to (the SCRO
    FormID, which for a base EditorID is the base record).  An Actor-derived
    type on a base would be UNBINDABLE -- a base is not an Actor -- and abort
    the whole script's init, so the quest never finishes init and its aliases
    never fill.  That was the FGC01Rats bug: QuillWeave (an NPC_ base) typed
    as the Actor script.  A PLACED ref goes the other way and reaches the base
    through the reference.
    """
    parts = ctx.arg_srcs()
    if not parts:
        if not call.ref:
            return ctx.note(f'SetEssential {call.src} (could not parse)')
        ref = ctx._resolve_self_ref(call.ref, call.extends, actor_func=True)
        return (f'({ref} as Actor).GetActorBase()'
                f'.SetEssential({_flag(call.source(0))})')

    target = call.arg(0)
    value = _flag(parts[1] if len(parts) > 1 else '1')
    if _record_type(ctx, parts[0]) in PLACED_REF_SIGS:
        ctx.sc.property_refs[target] = 'Actor'
        return (f'({target} as Actor).GetActorBase().SetEssential({value})')
    # Base form (or unresolved): bind as ActorBase and call directly.  Forced
    # even over an attached-script type, since only ActorBase can bind there.
    ctx.sc.property_refs[target] = 'ActorBase'
    return f'{target}.SetEssential({value})'


@command('setownership')
def set_ownership(ctx, call) -> str:
    """SetOwnership -- Skyrim splits ownership into ACTOR and FACTION owners.

    Which one this is depends on what the argument names, so the comparison
    picks by record type; a bare call means the player.  An NPC_/CREA BASE
    is the owner itself (`_owner_is_base`); a placed actor's base is read.
    """
    ref = ctx._resolve_self_ref(call.ref, call.extends)
    if not len(call):
        return f'{ref}.SetActorOwner(Game.GetPlayer().GetActorBase())'
    arg = call.arg(0)
    if _is_faction(ctx, call, arg):
        return f'{ref}.SetFactionOwner({arg})'
    if _owner_is_base(ctx, call, arg):
        return f'{ref}.SetActorOwner({arg})'
    return f'{ref}.SetActorOwner({arg}.GetActorBase())'


@command('isowner')
def is_owner(ctx, call) -> str:
    """IsOwner -- the READ side of SetOwnership, split the same way.

    Written bare it asks "does the PLAYER own this reference"; with an
    argument it names the owner to test.
    """
    ref = ctx._resolve_objref_ref(call.ref, call.extends)
    if not len(call):
        return f'({ref}.GetActorOwner() == Game.GetPlayer().GetActorBase())'
    arg = call.arg(0)
    if _is_faction(ctx, call, arg):
        return f'({ref}.GetFactionOwner() == {arg})'
    if _owner_is_base(ctx, call, arg):
        return f'({ref}.GetActorOwner() == {arg})'
    return f'({ref}.GetActorOwner() == {arg}.GetActorBase())'


@command('activate')
def activate(ctx, call) -> str:
    """Activate -- who activates what.

    TES4's optional trailing 0/1 is the "run the activate BLOCK" flag, and
    Papyrus spells its inverse as `abDefaultProcessingOnly`.  A bare
    `X.Activate` means X activates ITSELF (quest and stage scripts opening
    secret walls, where there is no action ref at all). One handed to the
    object's last activator goes out only once there is one.
    See: docs/commentary/script_convert.md#last-activator
    """
    parts = [p for p in ctx.arg_srcs() if p.strip()]
    run_flag = '0'
    if parts and parts[-1].strip() in ('0', '1'):
        run_flag = parts[-1].strip()
        parts = parts[:-1]
    ref = ctx._convert_ref(call.ref, call.extends) if call.ref else ''
    if parts:
        activator = call.arg(0)
    elif ref:
        activator = ref
    elif call.extends == 'TopicInfo':
        activator = 'akSpeakerRef'
    else:
        # Which parameter names the activator depends on the EVENT: TES4's
        # GetActionRef is legal in every block, Papyrus scopes each event's
        # parameters, and naming `akActionRef` in an event that declares none
        # is an undefined identifier that fails the whole script.
        activator = ctx._get_action_ref_param()
    target = f'{ref}.' if ref else ''
    if run_flag == '1' and ref and parts:
        return f'TES4Polyfill.ActivateScripted({ref}, {activator}, {owned_formlist(ctx, SCRIPTED_USES)})'
    line = f'{target}Activate({activator})' if run_flag == '1' else default_activation(ctx, target, activator)
    if activator == LAST_ACTIVATOR_VAR:
        return f'If {activator}\n    {line}\n  EndIf'
    return line


def _flag(src: str) -> str:
    """TES4 spells a boolean `0`/`1`; Papyrus wants the keyword."""
    return 'true' if src.strip() in ('1', 'true') else 'false'


def _record_type(ctx, name: str) -> str:
    """The export's record signature for an EditorID, or ''."""
    if not ctx.xref or not name:
        return ''
    fid = ctx.xref.edid_to_formid.get(name.strip().lower(), '')
    return ctx.xref.record_type.get(fid, '') if fid else ''


def _base_form_type(rtype: str) -> str:
    """The Papyrus type a property bound to a BASE record of `rtype` can take."""
    if rtype in ('NPC_', 'CREA'):
        return 'ActorBase'
    ptype = record_type_to_papyrus(rtype)
    return 'Form' if ptype == 'ObjectReference' else ptype


def _owner_is_base(ctx, call, arg: str) -> bool:
    """Does the owner operand name an actor BASE? Its property is then typed `ActorBase`.

    Never the player: that name is passed as a reference everywhere else.
    See: docs/commentary/script_convert.md#owner-is-a-base
    """
    src = call.source(0).strip().strip('"')
    if src.lower() in PLAYER_TOKENS:
        return False
    if _base_form_type(_record_type(ctx, src)) != 'ActorBase':
        return False
    ctx.sc.property_refs[arg] = 'ActorBase'
    return True


def _is_faction(ctx, call, arg: str) -> bool:
    """Does this operand name a FACTION rather than an actor?"""
    src = call.source(0).strip()
    if _record_type(ctx, src) == 'FACT':
        return True
    refs = ctx.sc.property_refs
    return 'Faction' in (refs.get(arg, ''),
                         refs.get(safe_property_name(src), ''))


# ---------------------------------------------------------------------------
# Placement and movement
# ---------------------------------------------------------------------------

@command('moveto', 'movetomarker')
def move_to(ctx, call) -> str:
    """MoveTo -- relocate a reference onto another one.

    MoveTo is declared on ObjectReference, and TES4 moves scenery with it as
    readily as actors, so the SUBJECT must not be promoted to Actor: the VM
    refuses to bind an `Actor Property` on a STAT. A non-player subject goes
    through the polyfill, which holds a restrained actor again after the move.
    A player the script glides is let go first.
    See: docs/commentary/script_convert.md#a-teleport-ends-the-glide
    """
    parts = ctx.arg_srcs()
    target = call.arg(0, 'None') if parts else 'None'
    # The destination is a PLACED REFERENCE and nothing else in the script
    # necessarily declares it.  Without registering it the call emitted a bare
    # identifier no property backed, and the compiler rejected the whole
    # script -- Morroblivion's CATChargenAndTransport dies on
    # `Player.MoveTo CGPlayerStartMarker1` (a typo: the SCRO table binds only
    # CGPlayerStartMarker, so Oblivion silently no-opped it).  Register only a
    # plain identifier: an already-converted expression (Game.GetPlayer(), a
    # local, a literal) is not a property and must not be declared as one.
    if parts and parts[0].strip().isidentifier() and target == parts[0].strip():
        ctx.sc.property_refs.setdefault(parts[0].strip(), 'ObjectReference')
    ref = ctx._resolve_objref_ref(call.ref, call.extends)
    offsets = [call.arg(n) if p.strip().isidentifier() else p.strip() for n, p in enumerate(parts[1:4], 1)]
    if ref != 'Game.GetPlayer()':
        offsets += ['0'] * (3 - len(offsets))
        return f'TES4Polyfill.MoveTo({ref}, {target}, {", ".join(offsets)}, {owned_formlist(ctx, RESTRAINED)})'
    move = f'{ref}.MoveTo({", ".join([target, *offsets])})'
    return _end_players_glide(ctx, ref) + (move if offsets else _hold_pushed_player(ctx, move, target))


@command('placeatme')
def place_at_me(ctx, call) -> str:
    """PlaceAtMe -- spawn a base form at this reference.

    Declared on ObjectReference, so the subject is NOT promoted to Actor.  The
    argument is a BASE form, so its property is typed as one.
    See: docs/commentary/script_convert.md#property-type-merge
    """
    base = call.arg(0, 'None')
    rtype = _record_type(ctx, call.source(0))
    if rtype and rtype not in PLACED_REF_SIGS:
        ctx.sc.property_refs[base] = _base_form_type(rtype)
    count = call.source(1, '1')
    ref = ctx._resolve_self_ref(call.ref, call.extends, actor_func=False)
    if ref == 'Self':
        if call.extends == 'ActiveMagicEffect':
            ref = 'GetTargetActor()'
        elif call.extends == 'TopicInfo':
            ref = 'akSpeakerRef'
    return f'{ref}.PlaceAtMe({base}, {count})'


@command('scaonactor', 'sca', 'stopcombatalarmonactor')
def stop_combat_alarm_on(ctx, call) -> str:
    """`SCAOnActor Player` with no receiver acts on the actor it names (FO3 door scripts)."""
    if call.ref or not len(call):
        return None
    actor = call.arg(0)
    return f'{actor if ctx.type_of(actor) == "Actor" else f"({actor} as Actor)"}.StopCombatAlarm()'


@command('playsound3d')
def play_sound_3d(ctx, call) -> str:
    """A quest has no reference to play at, so a bare `PlaySound3D` there plays at the player (FO3 MS18)."""
    if call.ref or not len(call) or ctx._self_reference(call.extends) != 'Self' or call.extends != 'Quest':
        return None
    ctx.sc.property_refs[call.source(0).strip()] = 'Sound'
    return f'{call.arg(0)}.Play(Game.GetPlayer())'


@command('sin', 'cos', 'tan')
def trig(ctx, call) -> str:
    """FO3/FNV `tan x 1` is the arc function (arctangent), `tan x 0` the plain one; OBSE's take one argument."""
    if len(call) < 2:
        return None
    arc = 'a' if call.source(1).strip() == '1' else ''
    return f'Math.{arc}{call.name}({call.arg(0)})'


@command('dispel', 'dispelspell')
def dispel(ctx, call) -> str:
    """Dispel -- remove an active spell.

    An ENCHANTMENT or POTION operand (FO3's Stealth Boy) has no Skyrim Spell
    behind it to dispel, so it neutralises rather than binding a property
    that could never resolve.
    """
    if not len(call):
        return None
    raw = call.source(0).strip().strip('"')
    kind = _record_type(ctx, raw)
    if kind in ('ENCH', 'ALCH'):
        return ctx.note(f'Dispel {raw} names a {kind} record, which has no '
                        f'Skyrim Spell to dispel')
    arg = _held_as(ctx, raw, 'Spell', call.arg(0))
    ref = ctx._resolve_self_ref(call.ref, call.extends, actor_func=True)
    return f'{ref}.DispelSpell({arg})'


# ---------------------------------------------------------------------------
# Character-generation menus
# ---------------------------------------------------------------------------

@command('showclassmenu', 'showbirthsignmenu')
def chargen_menu(ctx, call) -> str:
    """ShowClassMenu / ShowBirthsignMenu -- MorrowindRuntime's menu, which sets the
    choice and grants the spells, else (Ask gives -1) the modal message pages, whose
    pick this grants. A busy latch stops a queued poll tick re-entering it: a POLLED
    body Returns on a latched-out pass, a ONE-SHOT site falls through. The dialogue
    partner is captured first and re-evaluates his packages after the menu.
    See: docs/commentary/script_convert.md#chargen-menu-reopens-the-dialogue
    See: docs/commentary/morrowind_runtime.md#chargen-menus
    """
    key = 'birthsign' if call.name == 'showbirthsignmenu' else 'class'
    plan = (ctx.chargen_menus or {}).get(key)
    if not plan:
        return ctx.note(call.raw_name)
    return _ask_menu(ctx, key, plan)


@command('setclass')
def set_class(ctx, call) -> str:
    """Player.SetClass (OBSE): the class menu, opened on that class; None leaves the row's note.

    See: docs/commentary/morrowind_runtime.md#a-script-names-the-class
    """
    plan = (ctx.chargen_menus or {}).get('class') or {}
    index = plan.get('edid_to_index', {}).get(call.source(0).strip().lower()) if len(call) else None
    if index is None or (call.ref or '').lower() not in PLAYER_TOKENS:
        return None
    return _ask_menu(ctx, 'class', plan, suggest=index)


def _ask_menu(ctx, key: str, plan: dict, suggest=None) -> str:
    """The `key` menu's ask-then-fallback sequence; `suggest` (a row) is written to the choice first."""
    ctx.sc.uses_chargen_menus = True
    ctx.sc.chargen_menu_seq += 1
    seq = ctx.sc.chargen_menu_seq
    var, retry, partner = (f'TES4_menuPick{seq}', f'TES4_menuRetry{seq}',
                           f'TES4_menuPartner{seq}')
    first = safe_property_name(plan['pages'][0][0])
    choice = safe_property_name(plan['choice_global'])
    for name, kind in ((first, 'Message'), (choice, 'GlobalVariable'),
                       (CHARGEN_REQUEST_GLOBAL, 'GlobalVariable')):
        ctx.sc.property_refs[name] = kind
    show = [f'{var} = {first}.Show()', f'Int {retry} = 0',
            f'While {var} < 0 && {retry} < 20', '  Utility.Wait(0.5)',
            f'  {var} = {first}.Show()', f'  {retry} += 1', 'EndWhile']
    show += _chargen_pages(ctx, plan['pages'], var)
    show += _chargen_spells(ctx, plan['actions'], var)
    show += [f'If {var} >= 0', f'  {choice}.SetValue({var} + 1)', 'EndIf']
    lines = [f'{choice}.SetValue({suggest + 1})'] if suggest is not None else []
    lines += [f'Actor {partner} = TES4Polyfill.DialogueSpeaker()'
              '  ; the modal closes the dialogue TES4 kept open',
              'TES4_ChargenMenuBusy = True',
              f'Int {var} = TES4_Chargen.Ask({CHARGEN_REQUEST_GLOBAL}, '
              f'{1 if key == "class" else 2}, {choice})',
              f'If {var} == -1'] + ['  ' + line for line in show] + ['EndIf']
    lines += ['TES4_ChargenMenuBusy = False',
              f'If {partner} != None',
              f'  {partner}.EvaluatePackage()'
              '  ; re-greet now: TES4 kept the dialogue open under its menu',
              'EndIf']
    return '\n  '.join(_chargen_site_wrap(ctx, lines))


def _chargen_pages(ctx, pages: list, var: str) -> list:
    """Chain the follow-on pages: slot PAGE_OPTIONS on a non-final page is
    "More ...", and the global choice index is PAGE_OPTIONS*page + button
    (message_menus._paged)."""
    lines = []
    for page, (medid, _title, _btns) in enumerate(pages[1:], start=1):
        safe = safe_property_name(medid)
        ctx.sc.property_refs[safe] = 'Message'
        lines += [f'If {var} == {PAGE_OPTIONS * page}',
                  f'  {var} = {PAGE_OPTIONS * page} + {safe}.Show()',
                  'EndIf']
    return lines


def _chargen_spells(ctx, actions: list, var: str) -> list:
    """Grant the chosen entry's spells: one arm per choice that has any."""
    lines = []
    keyword = 'If'
    for idx, spells in enumerate(actions):
        if not spells:
            continue
        lines.append(f'{keyword} {var} == {idx}')
        keyword = 'ElseIf'
        for spell in spells:
            safe = safe_property_name(spell)
            ctx.sc.property_refs[safe] = 'Spell'
            lines.append(f'  Game.GetPlayer().AddSpell({safe}, false)')
    return lines + ['EndIf'] if lines else lines


def _chargen_site_wrap(ctx, lines: list) -> list:
    """A polled body Returns while the menu is open; a one-shot site skips the
    menu on a race and keeps running so the authored tail is never dropped."""
    if ctx._current_event == 'Event OnUpdate()':
        return ['If TES4_ChargenMenuBusy',
                '  Return  ; menu already open - TES4 blocked the whole pass',
                'EndIf'] + lines
    return ['If !TES4_ChargenMenuBusy'] + [f'  {line}' for line in lines] + ['EndIf']

# ---------------------------------------------------------------------------
# Identity tests
# ---------------------------------------------------------------------------

@command('getisid')
def get_is_id(ctx, call) -> str:
    """GetIsID -- "is this reference's BASE record that one".

    The operand can be ANY base type (the SE38 oddities are MISC items, not
    actors).  Emitting `(ref as Actor).GetActorBase()` was wrong twice: on a
    non-actor script `Self as Actor` is a cast the CK rejects outright, and
    typing the operand ActorBase mis-binds every non-actor base.
    GetBaseObject() is declared on ObjectReference -- so it needs no cast, and
    still works for actors since Actor extends ObjectReference -- and returns a
    Form, which compares against every base type.
    """
    operand = call.source(0).strip().strip('"\'')
    # A raw FormID operand (`GetIsID 7`) is a FORM here, never a number.
    edid = ctx._form_operand_edid(operand)
    arg = (_resolve_name.resolve(ctx, edid, call.extends) if edid
           else call.arg(0, 'None'))
    operand = edid or operand
    if operand:
        ctx._bind_base_form_property(operand)
    ref = ctx._resolve_objref_ref(call.ref, call.extends)
    return f'{ref}.GetBaseObject() == {arg}'


def _chosen(ctx, key: str) -> str:
    """The chargen menu's choice global for `key`, registered as a property."""
    choice = safe_property_name(ctx.chargen_menus[key]['choice_global'])
    ctx.sc.property_refs[choice] = 'GlobalVariable'
    return f'{choice}.GetValueInt()'


def _player_class_test(ctx, operand: str) -> str:
    """The player's class, as the class menu's choice global holds it: the class's
    row, or no choice yet for the class the player record starts in; '' when
    the menu does not know the class.

    See: docs/commentary/morrowind_runtime.md#chargen-menus
    """
    plan = (ctx.chargen_menus or {}).get('class') or {}
    edid = operand.lower()
    index = plan.get('edid_to_index', {}).get(edid)
    starting = bool(edid) and edid == plan.get('start')
    if index is None and not starting:
        return ''
    chosen = _chosen(ctx, 'class')
    tests = ([f'{chosen} == {index + 1}'] if index is not None else []) + \
            ([f'{chosen} == 0'] if starting else [])
    return f"({' || '.join(tests)})"


@command('getplayerbirthsign')
def get_player_birthsign(ctx, call) -> str:
    """GetPlayerBirthsign (OBSE): the sign's choice global, 0 until chosen.

    See: docs/commentary/morrowind_runtime.md#chargen-menus
    """
    if 'birthsign' not in (ctx.chargen_menus or {}):
        return ctx.note(f'{call.raw_name} - no birthsign menu in this game')
    return _chosen(ctx, 'birthsign')


@command('getisclass', 'getpcisclass')
def get_is_class(ctx, call) -> str:
    """GetIsClass -- the CLAS operand is read off the ActorBase; the player's
    class is the class menu's choice (_player_class_test).

    Actor has no GetClass of its own, so the reference has to reach its base
    first.
    """
    arg = call.arg(0, 'None')
    on_player = call.name == 'getpcisclass' or (call.ref or '').lower() in PLAYER_TOKENS
    chosen = _player_class_test(ctx, call.source(0).strip()) if on_player and len(call) else ''
    if chosen:
        return chosen
    if len(call):
        ctx.sc.property_refs[call.source(0).strip()] = 'Class'
    if call.name == 'getpcisclass':
        return f'Game.GetPlayer().GetActorBase().GetClass() == {arg}'
    ref = ctx._resolve_self_ref(call.ref, call.extends, actor_func=True)
    return f'({ref} as Actor).GetActorBase().GetClass() == {arg}'


@command('getisref')
def get_is_ref(ctx, call) -> str:
    """GetIsRef -- reference identity, which is a plain comparison."""
    ref = ctx._resolve_self_ref(call.ref, call.extends, actor_func=True)
    return f'{ref} == {call.arg(0, "None")}'


# ---------------------------------------------------------------------------
# Actor values
# ---------------------------------------------------------------------------

#: The AV commands that WRITE an absolute value, so an enum trait must be
#: bucketed rather than passed through raw.
_AV_SET = frozenset({'setactorvalue', 'setav', 'forceactorvalue', 'forceav',
                     'setactorvalue2', 'setav2'})

#: Reads, for which Encumbrance means the CURRENT carried weight.
_AV_READ = frozenset({'getactorvalue', 'getav'})

#: AVs the engine refuses to Force/Mod/Damage/Restore from Papyrus; only SetActorValue writes them.
_AV_SET_ONLY = frozenset({'aggression', 'morality', 'mood', 'assistance'})


def _confidence(ctx, call) -> str:
    """Get/Set/Force/Mod Confidence as TES4's 0-100 value, through TES4Polyfill.

    See: docs/commentary/script_convert.md#confidence-through-the-polyfill
    """
    ref = _actor_arg(ctx, call)
    ctx.sc.property_refs[CONFIDENCE_FACTION] = 'Faction'
    current = f'TES4Polyfill.GetConfidence({ref}, {CONFIDENCE_FACTION})'
    if call.name in ACTOR_VALUE_READ_FUNCTIONS:
        return current
    ctx.sc.property_refs.update({FLEE_MARGIN_FACTION: 'Faction', CONFIDENCE_FLEE_SPELL: 'Spell',
                                 FLEE_HEALTH_SCALE: 'GlobalVariable'})
    value = call.arg(1)
    if _AV_PAPYRUS[call.name] == 'ModActorValue':
        value = f'{current} + ({value})'
    return (f'TES4Polyfill.SetConfidence({ref}, {value}, {CONFIDENCE_FACTION}, '
            f'{FLEE_MARGIN_FACTION}, {CONFIDENCE_FLEE_SPELL}, {FLEE_HEALTH_SCALE})')


#: Reads a split skill answers with the higher half; a BASE read feeds a write, so it stays One-Handed.
_SPLIT_READS = frozenset({'GetActorValue'})


def _attribute_access(ctx, call, raw: str) -> str:
    """A TES4 attribute: Speed through the walk formula, the player's others through
    their globals, another actor's through its stat faction; an attribute Skyrim
    keeps nowhere reads the stub and drops its writes.

    See: docs/commentary/script_convert.md#skyrim-has-no-attributes
    """
    modding = _AV_PAPYRUS.get(call.name) == 'ModActorValue'
    access = ((_speed_access(ctx, call) if raw.lower() == 'speed' else None)
              or attribute_call(ctx, call, raw, modding))
    if access:
        return access
    if call.name in ACTOR_VALUE_READ_FUNCTIONS:
        return ATTRIBUTE_STUB_VALUE
    return f';TES4 attribute {raw} has no Skyrim equivalent -- write dropped'


def _unmapped_actor_value(ctx, call, raw: str) -> str:
    """An FO3/FNV actor value Skyrim lacks: an inert read, or a dropped write.

    See: docs/commentary/script_convert.md#fallout-actor-value-names
    """
    if call.name in ACTOR_VALUE_READ_FUNCTIONS:
        return ctx.note(f'{call.raw_name} {raw} - Skyrim has no {raw} actor value')
    return f';Fallout actor value {raw} has no Skyrim equivalent -- write dropped'


def _set_aggression(ctx, call, subject: str, tier: str) -> str:
    """TES4Polyfill.SetAggression: the tier, the TES4 value, then the attack rule."""
    value = '5' if tier == '0' and call.source(1).strip(' ,').isdigit() and int(call.source(1).strip(' ,')) > 5 else call.arg(1)
    return (f'TES4Polyfill.SetAggression({subject}, {tier}, ({value}) as Int, '
            f'{_disposition_factions(ctx)})')


def _stat_access(ctx, call, raw: str) -> 'str | None':
    """An attribute or FO3/FNV SPECIAL, a FO3/FNV custom skill, or a FO3/FNV value Skyrim lacks; None otherwise."""
    modding = _AV_PAPYRUS.get(call.name) == 'ModActorValue'
    special = special_call(ctx, call, raw, modding)
    if special:
        return special
    if raw.lower() in PRIMARY_STATS:
        return _attribute_access(ctx, call, raw)
    papyrus = _AV_PAPYRUS.get(call.name) or getattr(COMMAND_ROWS.get(call.name), 'emit', '')
    custom = (custom_skill_call(ctx, call, raw, modding, call.name in _AV_PLAYER_ONLY)
              or karma_call(ctx, call, raw, modding, call.name in _AV_PLAYER_ONLY)
              or radiation_call(ctx, call, raw, papyrus))
    if custom:
        return custom
    if raw.lower() in FALLOUT_UNMAPPED_ACTOR_VALUES:
        return _unmapped_actor_value(ctx, call, raw)
    return None


@command(*sorted(ACTOR_VALUE_FUNCTIONS))
def actor_value(ctx, call) -> str:
    """Get/Set/Mod ActorValue with the AV name quoted; attributes and kept skills through
    stat_access, split skills read the higher.

    See: docs/commentary/script_convert.md#actor-value-reads
    """
    if not len(call):
        return None
    raw = call.source(0).rstrip(',').strip('"\'')
    special = _stat_access(ctx, call, raw)
    if special:
        return special
    av = AV_ARGUMENT_NAMES.get(raw.lower(), raw)
    if av.lower() == 'confidence' and call.name in _AV_PAPYRUS:
        return _confidence(ctx, call)
    if raw.lower() == 'encumbrance' and call.name in _AV_READ:
        av = 'InventoryWeight'
    args = [f'"{av}"']
    if len(call) > 1:
        scaled = (ctx._scale_enum_av(av, call.source(1))
                  if call.name in _AV_SET else None)
        args.append(scaled if scaled is not None else call.arg(1))
    papyrus = (_AV_PAPYRUS.get(call.name)
               or getattr(COMMAND_ROWS.get(call.name), 'emit', '')
               or 'GetActorValue')
    if papyrus == 'ForceActorValue' and av.lower() in _AV_SET_ONLY:
        papyrus = 'SetActorValue'
    if call.name in _AV_PLAYER_ONLY:
        return f'Game.GetPlayer().{papyrus}({", ".join(args)})'
    kept = kept_skill_call(ctx, call, raw, papyrus == 'ModActorValue', av)
    if kept:
        return kept
    ref = ctx._resolve_self_ref(call.ref, call.extends, actor_func=True)
    subject = actor_subject(ref, call.extends)
    if av.lower() == 'aggression' and papyrus == 'SetActorValue' and len(args) > 1:
        return _set_aggression(ctx, call, subject, args[1])
    split = SPLIT_SKILLS.get(raw.lower())
    if split and papyrus in _SPLIT_READS:
        return f'TES4Polyfill.HigherActorValue({subject}, "{split[0]}", "{split[1]}")'
    if av.lower() == 'health' and call.name in _AV_READ:
        return f'TES4Polyfill.HealthLeft({subject})'
    expr = f'{papyrus}({", ".join(args)})'
    return expr if subject == 'Self' else f'{subject}.{expr}'


def _speed_access(ctx, call):
    """A Speed read or write through the subject's TES4 walk formula, or None.

    Reads and writes share one baseline, so a saved-and-restored Speed round-trips;
    a Mod adds to the Speed read back. The player's movement baseline is
    ATTRIBUTE_STUB_VALUE.
    See: docs/commentary/script_convert.md#speed-write-becomes-speedmult
    """
    formula = ctx.walk_speed_formula(call.ref)
    reading = call.name in ACTOR_VALUE_READ_FUNCTIONS
    modding = _AV_PAPYRUS.get(call.name) == 'ModActorValue'
    if formula is None or not (reading or ((call.name in _AV_SET or modding) and len(call) > 1)):
        return None
    base, low, high = formula
    if (call.ref or '').lower() in PLAYER_TOKENS:
        base = ATTRIBUTE_STUB_VALUE
    ref = ctx._resolve_self_ref(call.ref, call.extends, actor_func=True)
    if ref == 'Self' and call.extends == 'ObjectReference':
        ref = '(Self as Actor)'
    current = f'TES4Polyfill.GetTES4Speed({ref}, {base}, {low}, {high})'
    if reading:
        return current
    value = f'{current} + ({call.arg(1)})' if modding else call.arg(1)
    return f'TES4Polyfill.SetTES4Speed({ref}, {value}, {base}, {low}, {high})'


#: AV commands naming the PLAYER by definition, whatever script calls them.
_AV_PLAYER_ONLY = frozenset({'modpcskill', 'advancepcskill'})


#: TES4 AV command -> its Papyrus native.
_AV_PAPYRUS = {
    'getactorvalue': 'GetActorValue', 'getav': 'GetActorValue',
    'getav2': 'GetActorValue',
    'setactorvalue': 'SetActorValue', 'setav': 'SetActorValue',
    'setactorvalue2': 'SetActorValue', 'setav2': 'SetActorValue',
    'modactorvalue': 'ModActorValue', 'modav': 'ModActorValue',
    'modactorvalue2': 'ModActorValue', 'modav2': 'ModActorValue',
    'forceactorvalue': 'ForceActorValue', 'forceav': 'ForceActorValue',
    'getbaseactorvalue': 'GetBaseActorValue', 'getbaseav': 'GetBaseActorValue',
    'modpcskill': 'ModActorValue', 'advancepcskill': 'ModActorValue',
}


# ---------------------------------------------------------------------------
# Game settings
# ---------------------------------------------------------------------------

@command('getgamesetting', 'getgs')
def get_game_setting(ctx, call) -> str:
    """GetGameSetting -- read a GMST.

    A setting this converter WRITES through an actor value must also be READ
    through it, or the save/restore pattern these scripts use ("remember the
    old value, set a new one, put it back") reads the untouched global and
    restores a number the write never changed.

    Otherwise the Int/Float/String variant follows TES4's own naming
    convention: `i` is an integer, `s` a string, everything else a float.
    """
    setting = call.source(0, 'fUnknown').strip().strip('"')
    av = GMST_TO_ACTOR_VALUE.get(setting.lower())
    if av:
        target = ctx._actor_target_for_gamesetting(call.extends)
        return f'{target}.GetActorValue("{av}")'
    if setting.startswith('i'):
        return f'Game.GetGameSettingInt("{setting}")'
    if setting.startswith('s'):
        return f'Game.GetGameSettingString("{setting}")'
    return f'Game.GetGameSettingFloat("{setting}")'


@command('setnumericgamesetting', 'setgamesetting',
         'setnumericgamesettingfloat')
def set_game_setting(ctx, call) -> str:
    """SetGameSetting (OBSE) -- write a GMST at runtime.

    SKSE's Game.SetGameSettingFloat is the literal counterpart, but it does NOT
    compile against the vanilla headers this pipeline builds with (verified:
    "undefined function SetGameSettingFloat", while the getter resolves), and
    requiring SKSE to build is not an option.  So the settings that have a
    per-actor ACTOR VALUE equivalent go through Actor.ModActorValue -- a
    vanilla native producing the same observable change on the player, scoped
    to the actor instead of the whole game, which is what these scripts want.
    Anything without an equivalent keeps a visible marker rather than a call
    that silently does nothing.
    """
    if len(call) < 2:
        return (f';TODO: {call.raw_name} {call.src}'
                f'  ;needs a setting name and value')
    setting = call.source(0).strip().strip('"')
    return ctx._gamesetting_write(setting, call.arg(1), call.extends)


# ---------------------------------------------------------------------------
# Player controls
# ---------------------------------------------------------------------------

@command('disableplayercontrols', 'enableplayercontrols')
def player_controls(ctx, call) -> str:
    """Toggle the player's controls, MIRRORING the state into a global.

    Skyrim has both writers as natives but NO getter, so TES4's
    GetPlayerControlsDisabled is read back from `TES4ControlsDisabled` (the
    importer authors the record).  Every writer is shadowed, not just those in
    a script that also reads: in MG18 -- the only reader in the plugin -- the
    writers live in two SEPARATE magic-effect scripts, so a same-script gate
    would shadow nothing at all.
    """
    disabling = call.name == 'disableplayercontrols'
    verb = 'Disable' if disabling else 'Enable'
    args = _fallout_control_args(call, disabling) if ctx.fallout_source else ''
    ctx.sc.property_refs['TES4ControlsDisabled'] = 'GlobalVariable'
    return (f'Game.{verb}PlayerControls({args})\n'
            f'TES4ControlsDisabled.SetValue({1 if disabling else 0})')


#: FO3 flag index feeding each Skyrim parameter, in Skyrim's order (movement .. activate).
_FALLOUT_CONTROL_SLOTS = (0, 2, 3, 4, 6, 1, 5)


def _fallout_control_args(call, disabling: bool) -> str:
    """FO3's seven control flags as Skyrim's arguments, FO3's defaults kept.

    See: docs/commentary/script_convert.md#fallout-player-control-flags
    """
    defaults = '1110000' if disabling else '1111111'
    texts = []
    for i in _FALLOUT_CONTROL_SLOTS:
        flag = call.source(i, defaults[i]).strip()
        texts.append({'0': 'false', '1': 'true'}.get(flag, f'({call.arg(i)}) as Bool'))
    return ', '.join(texts)

#: FO3/FNV spellings of shared handlers, bound once every handler is registered.
REGISTRY.update({alias: REGISTRY[name]
                 for alias, name in FALLOUT_COMMAND_ALIASES.items()})
