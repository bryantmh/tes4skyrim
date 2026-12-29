"""Per-script conversion state.

`ScriptConverter` carried ~34 mutable fields re-initialised by a `_reset()`
method the constructor also called.  That is a per-script object written as
mutable attributes on a long-lived one: nothing said which fields belonged to
the script and which to the run, and a field that failed to reset leaked into
the next script (a `True` left in `_suppressed_fall_damage` appended a
RestoreFallDamage to an unrelated script's teardown).

`ScriptContext` is that state, declared once.  A new script gets a NEW
instance, so there is no reset to forget.
"""

from dataclasses import dataclass, field


@dataclass
class ScriptContext:
    """Everything the converter knows about the ONE script it is converting."""

    #: EditorID of the script being converted.
    edid: str = ''

    #: Papyrus property name -> Papyrus type, the script's property table.
    property_refs: dict = field(default_factory=dict)
    #: Lowercased local variable names, for expression disambiguation.
    local_vars: set = field(default_factory=set)
    #: Lowercased variable name -> Papyrus type.
    var_types: dict = field(default_factory=dict)
    #: Original lowercased name -> Papyrus-safe name, where they differ.
    var_renames: dict = field(default_factory=dict)
    #: Lowercased `ref` variable -> the ONE traceable command it is assigned (symbols.assignment_sources).
    ref_sources: dict = field(default_factory=dict)
    #: Lowercased `ref` variables tested against a declared ObjectReference; never promoted to Actor.
    object_refs: set = field(default_factory=set)
    #: OBSE `array_var` declarations; a read of one is inert.
    obse_arrays: set = field(default_factory=set)
    #: Lowercased OBSE user-function parameter names.
    udf_params: set = field(default_factory=set)

    has_gamemode: bool = False
    has_menumode: bool = False
    has_scripteffectupdate: bool = False

    uses_getsecondspassed: bool = False
    gsp_realtime: bool = False
    uses_hour_window: bool = False
    uses_timer: bool = False
    uses_say: bool = False
    #: The script calls StartConversation, which no GameMode pass did while the player was talking.
    starts_talk: bool = False
    #: The script calls MessageBox, which a GameMode pass must not raise over an open dialogue.
    shows_box: bool = False
    #: A standalone script, which declares the halted flag; a fragment only returns.
    can_halt: bool = False
    #: A statement emitted the halt, so every event checks the halted flag.
    halts: bool = False
    uses_say_timer: bool = False
    #: An event without an action ref read the last activator; OnActivate records it.
    uses_last_activator: bool = False
    #: A poll block calls SetPos/SetAngle: TES4 per-frame motion.
    moves_in_poll: bool = False
    #: A statement so far pushed the player over, so a later MoveTo of the player must outlast the ragdoll.
    pushes_player: bool = False
    #: MoveTo calls written with that hold; numbers their loop variables.
    held_moves: int = 0
    deletes_refs: bool = False
    #: A ScriptEffectUpdate block counts its own passes (poll_interval.counts_effect_frames).
    counts_effect_frames: bool = False
    #: Poll SetPos/SetAngle calls stepping from their own axis read -> (axis, step, sign) (poll_motion.relative_sets).
    relative_sets: dict = field(default_factory=dict)
    #: Poll moves -> the tests that end them (spin_stops.spin_stops).
    spin_stops: dict = field(default_factory=dict)
    #: Authored quest-script delay in seconds (FO3/FNV DATA.Delay); 0 = none.
    quest_delay: float = 0.0
    #: Every record the script is attached to is a BOOK, so its OnActivate means "read".
    on_book: bool = False
    #: The script sits on an inventory item (constants.CARRIED_SIGNATURES), so its poll also runs while carried.
    on_item: bool = False
    #: The engine's activation does the whole job and must run once: a pick-up (no BOOK), or a Fallout radio's switch.
    picked_up: bool = False
    #: A record the script sits on is a known non-actor, so it binds only as an ObjectReference.
    on_object: bool = False

    #: Quest -> latch variable for stage timers; per script, so one script's latch never declares into the next.
    stage_latches: dict = field(default_factory=dict)
    #: The script revives the player, so its poll notes their view.
    revives_player: bool = False
    #: The arm a TES4 `return` must emit before `Return` inside a poll body.
    poll_return_prefix: str = ''
    #: Glide duration expression while a moving poll body is emitted; SetPos/SetAngle there glide over it.
    glide_secs: str = ''
    #: The moved ref's text of each swept GetDistance test in the moving poll; each owns SWEEP_SLOTS floats of TES4_Sweeps.
    sweep_movers: list = field(default_factory=list)
    #: GetInCell family helpers this script needs.
    cell_families: dict = field(default_factory=dict)
    #: The loaded-game tests this script makes, whose helper functions it needs.
    load_tests: set = field(default_factory=set)
    #: SCRO alias map, scoped to ONE fragment.
    scro_aliases: dict = field(default_factory=dict)

    #: In a sleep-idiom MenuMode body: `isPCSleeping` reads the script's sleep-frame flag, not the engine's state.
    in_sleep_menumode: bool = False

    refwalk_var: str = ''
    refwalk_labels: set = field(default_factory=set)
    block_depth: int = 0

    udf_returns: bool = False
    #: Set while a user function's body converts: its `Self` is the calling reference.
    in_udf: bool = False
    #: Papyrus type of the first `SetFunctionValue`, the UDF's return type.
    udf_return_type: str = 'Int'
    #: Parameter types of this script's OBSE user function in order; None when it declares no TES4Call.
    udf_signature: list = None
    #: Every `<prop>.TES4Call(...)` emitted as (property, args); casts apply once every callee has converted.
    udf_calls: list = field(default_factory=list)

    #: Cleared per script: a leaked True appends RestoreFallDamage to an unrelated script's teardown event.
    suppressed_fall_damage: bool = False

    #: Button-MessageBox MESG names already matched to a call site in this script.
    msgbox_used: set = field(default_factory=set)
    #: The button-MessageBox helpers are due.
    uses_msg_buttons: bool = False
    #: The script's source as parsed, so a MessageBoxEX resolves its `%z` strings the way the plan did.
    source: str = ''
    #: A `Message` converted to TES4_Notify, so the helper is due.
    uses_notify: bool = False
    #: A StartConversation walk runs inside the poll, so the poll's overlap guard is due.
    uses_conv_walk: bool = False

    #: Chargen-menu call sites converted here.
    chargen_menu_seq: int = 0
    #: The chargen re-entrancy latch declaration is due.
    uses_chargen_menus: bool = False
