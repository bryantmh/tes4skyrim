"""FO3/FNV command handlers whose behaviour depends on the RECEIVER's record.

A row in `FALLOUT_COMMAND_ROWS` renders one template for every call site. A
handler belongs here only where FO3/FNV spell one command against two different
receiver types, which a single template cannot express.

Exported as a plain table rather than through `commands.command`, so this module
imports nothing from `commands` and the two cannot form a cycle.

See: docs/commentary/script_convert.md#getfactionrelation-has-two-receivers
"""

from script_convert.constants import TALKING_LISTS_PROPERTY, USE_WEAPON_QUEST, safe_property_name, typed_already
from script_convert.message_menus import authored_site
from tes5_import.actors.karma_falloutnv import KARMA_GLOBAL
from tes5_import.actors.perk_stars import STARS
from tes5_import.actors.radiation_falloutnv import EXPOSURE_GLOBAL
from tes5_import.base.owned_records import CHARGEN_REQUEST_GLOBAL, IN_CHARGEN_GLOBAL, IN_REGION
from tes5_import.dialogue.say_topics import PLAYER_TOKENS
from tes5_import.base.conditions_falloutnv import has_note_global
from tes5_import.packages.use_weapon_calls import use_weapon_key
from tes5_import.record_types.common import prefix_path


def faction_relation(ctx, call):
    """`<x>.GetFactionRelation <actor>` -- reaction toward another actor.

    Declines (returns None) for an ACTOR receiver so the row renders the real
    `Actor.GetFactionReaction`; only the FACTION receiver is handled here,
    because Papyrus has no faction-toward-actor read at all.
    """
    ref = call.ref or ''
    fid = ctx.xref.edid_to_formid.get(ref.lower(), '') if ctx.xref else ''
    if not fid or ctx.xref.record_type.get(fid, '') != 'FACT':
        return None
    return ctx.note(f'NE: {ref}.GetFactionRelation - Papyrus has no '
                    f'faction-toward-actor reaction (read as 0)')


def default_activation(ctx, target: str, activator: str) -> str:
    """An `Activate` that skips the OnActivate block; a talking activator's own also says its parting greeting.

    See: docs/commentary/tes5_import_dialogue.md#talker-goodbye-greetings
    """
    line = f'{target}Activate({activator}, true)'
    owners = ctx.xref.script_owner_actors(ctx.sc.edid or '') if ctx.xref and not target else ()
    if any(ctx.xref.record_type.get(fid) == 'TACT' for fid in owners):
        line += f'\n    TES4_TalkerGreets.Greet(Self, {activator})'
    return line


#: FO3/FNV command -> Quest native it becomes, the quest argument as receiver.
_QUEST_NATIVES = {
    'setobjectivedisplayed': 'SetObjectiveDisplayed',
    'setobjectivecompleted': 'SetObjectiveCompleted',
    'setobjectivefailed': 'SetObjectiveFailed',
    'getobjectivedisplayed': 'IsObjectiveDisplayed',
    'getobjectivecompleted': 'IsObjectiveCompleted',
    'getobjectivefailed': 'IsObjectiveFailed',
    'setquestdelay': 'RegisterForSingleUpdate',
}


#: Quest EditorID (lower) -> frozenset of authored QOBJ indices, per process.
_QUEST_OBJECTIVES: dict = {}

#: (quest EditorID lower, objective index) -> {state: mirror global}, per process (objectives_falloutnv).
_OBJECTIVE_MIRRORS: dict = {}

#: Objective writer -> the mirrored state it sets.
_MIRRORED_STATE = {'setobjectivedisplayed': 'Shown', 'setobjectivecompleted': 'Done'}


def set_objective_mirrors(mirrors: dict) -> None:
    """Install the objective mirror globals in this process."""
    _OBJECTIVE_MIRRORS.clear()
    _OBJECTIVE_MIRRORS.update(mirrors)


def _mirror_write(ctx, call, quest_edid: str, parts: list) -> str:
    """The `<global>.SetValue(n)` line mirroring an objective write a condition tests, or ''.

    See: docs/commentary/tes5_import_conditions.md#fallout-objective-conditions
    """
    index = parts[1].strip()
    state = _MIRRORED_STATE.get(call.name)
    name = _OBJECTIVE_MIRRORS.get((quest_edid.lower(), int(index)), {}).get(state) if index.isdigit() else None
    if not name:
        return ''
    ctx.sc.property_refs[name] = 'GlobalVariable'
    return f'\n{name}.SetValue({call.arg(2) if len(parts) > 2 else 1})'


def set_quest_objectives(index: dict) -> None:
    """Install the authored-objective index in this process."""
    _QUEST_OBJECTIVES.clear()
    _QUEST_OBJECTIVES.update(index)


def quest_objective_indices(by_type: dict) -> dict:
    """Quest EditorID (lower) -> frozenset of authored QOBJ indices.

    Only quests that author an Objective[] block appear; a quest absent from
    this map is never second-guessed.
    See: docs/commentary/script_convert.md#fnv-unknown-objective-index
    """
    out = {}
    for rec in by_type.get('QUST', []):
        edid = (rec.get('EditorID') or '').lower()
        count = rec.get('ObjectiveCount')
        if not edid or count is None:
            continue
        idx = set()
        for i in range(int(count or 0)):
            raw = rec.get(f'Objective[{i}].Index')
            if raw is not None:
                try:
                    idx.add(int(raw))
                except (TypeError, ValueError):
                    pass
        if idx:
            out[edid] = frozenset(idx)
    return out


def _unauthored_objective(quest_edid: str, index_src: str) -> bool:
    """True when this quest authors objectives but not THIS index.

    FO3/FNV scripts call objective indices their own quest never defines
    (nVPrimmDeputyConv polls 31 of an authored 10).  Fallout ignored the call;
    Skyrim logs "unknown quest objective N" on every one, and these sit in
    GameMode polls.  Unknown quest or non-literal index -> never suppressed.
    """
    authored = _QUEST_OBJECTIVES.get(quest_edid.lower())
    if not authored:
        return False
    src = (index_src or '').strip()
    return src.isdigit() and int(src) not in authored


def _start_for_objective(ctx, call, prop: str, parts: list) -> str:
    """The lines starting a quest whose objective is about to be shown, or '' for any other call.

    See: docs/commentary/script_convert.md#showing-an-objective-starts-its-quest
    """
    shown = call.name == 'setobjectivedisplayed' and (len(parts) < 3 or parts[2].strip() != '0')
    if not shown:
        return ''
    script = ctx.xref.get_quest_script_type(parts[0].strip()) if ctx.xref else 'Quest'
    start = f'{prop}.Start()' if script == 'Quest' else f'{script}.TES4Start({prop} as {script})'
    return f'If !{prop}.IsRunning() && !{prop}.IsCompleted()\n  {start}\nEndIf\n'


def quest_native(ctx, call):
    """`<cmd> <quest> <args...>` -- Papyrus makes the quest the receiver.

    The quest property keeps a type it already has (a TES4_<script> class
    answers these natives and its variable reads need that type).
    See: docs/commentary/script_convert.md#fnv-objective-commands
    """
    parts = ctx.arg_srcs()
    if len(parts) < 2:
        return None
    quest_edid = parts[0].strip()
    native = _QUEST_NATIVES[call.name]
    if (native != 'RegisterForSingleUpdate'
            and _unauthored_objective(quest_edid, parts[1])):
        return ctx.note(f'{call.name} {quest_edid} {parts[1].strip()} - '
                        f'{quest_edid} authors no such objective')
    prop = safe_property_name(quest_edid)
    if not typed_already(ctx.sc.property_refs, prop):
        ctx.sc.property_refs[prop] = 'Quest'
    args = ', '.join(call.arg(i) for i in range(1, len(parts)))
    return (_start_for_objective(ctx, call, prop, parts) + f'{prop}.{native}({args})'
            + _mirror_write(ctx, call, quest_edid, parts))


def show_message(ctx, call):
    """`ShowMessage <MESG> ...` -- a buttoned MESG is a menu: Show() parks
    this thread and the pick feeds the script's GetButtonPressed poll.

    Declines (None) so the row renders a plain Show() unless the MESG is one
    of this script's planned button sites (message_menus.button_messages).
    A prompt to press the VATS key is never shown: converted games have no VATS.
    See: docs/commentary/script_convert.md#fnv-showmessage-menus
    """
    shown = call.source(0).strip() if len(call) else ''
    if ctx.xref and shown.lower() in ctx.xref.vats_messages:
        return ctx.note(f'NE: ShowMessage {shown} - there is no VATS to open')
    name = authored_site(ctx.message_menus, ctx.sc.edid, shown)
    if not name:
        return None
    mesg = safe_property_name(name)
    ctx.sc.property_refs[mesg] = 'Message'
    ctx.sc.uses_msg_buttons = True
    return f'TES4_MsgButton = TES4_ShowMsg({mesg})'


def set_talking_activator_actor(ctx, call):
    """`[talker.]SetTalkingActivatorActor [actor]` -- the talker speaks as the actor, or as itself with no actor.

    Papyrus cannot set Skyrim's talking actor, so the polyfill moves the
    talker's base into the actor's talking-as list, which that actor's lines ask.
    See: docs/commentary/tes5_import_dialogue.md#fallout-talking-activators
    """
    talker = ctx._resolve_objref_ref(call.ref, call.extends)
    actor = ctx._cast(ctx.arg_expr(0, call.extends), 'Actor') if len(call) else 'None'
    ctx.sc.property_refs[TALKING_LISTS_PROPERTY] = 'FormList'
    return f'TES4Polyfill.SetTalkingActivatorActor({talker}, {actor}, {TALKING_LISTS_PROPERTY})'


def reward_karma(ctx, call):
    """`RewardKarma <n>` -- the player's karma moves by n; MorrowindRuntime clamps it and shows the notice.

    See: docs/commentary/tes_runtime_karma.md#scripts
    """
    if not len(call):
        return None
    ctx.sc.property_refs[KARMA_GLOBAL] = 'GlobalVariable'
    return f'{KARMA_GLOBAL}.Mod({call.arg(0)})'


def set_in_chargen(ctx, call):
    """`SetInCharGen <0|1>` -- kept in a global that `GetInCharGen` reads; Oblivion, which has no read, declines.

    See: docs/commentary/tes5_import_dialogue.md#in-chargen
    """
    if not ctx.fallout_source or not len(call):
        return None
    ctx.sc.property_refs[IN_CHARGEN_GLOBAL] = 'GlobalVariable'
    return f'{IN_CHARGEN_GLOBAL}.SetValue({call.arg(0)})'


def attribute_screen(ctx, call):
    """Fallout's SPECIAL screen (`SetSPECIALPoints` and kin) as the shared attribute screen.

    See: docs/plans/character_sheet.md#special
    """
    ctx.sc.property_refs[CHARGEN_REQUEST_GLOBAL] = 'GlobalVariable'
    return f'TES4_Chargen.AskAttributes({CHARGEN_REQUEST_GLOBAL})'


def _ask_once(ctx, kind: int) -> str:
    """The shared class (1) or birthsign (2) menu, for a character with none, waited for."""
    ctx.sc.property_refs[CHARGEN_REQUEST_GLOBAL] = 'GlobalVariable'
    return f'TES4_Chargen.AskOnce({CHARGEN_REQUEST_GLOBAL}, {kind})'


def tag_skills(ctx, call):
    """Fallout's tag-skill menu (`SetTagSkills`) as the shared class menu.

    See: docs/plans/character_sheet.md#redesign
    """
    return _ask_once(ctx, 1)


def trait_menu(ctx, call):
    """New Vegas's trait menu as the shared birthsign menu.

    See: docs/plans/character_sheet.md#redesign
    """
    return _ask_once(ctx, 2)


def race_menu(ctx, call):
    """`ShowRaceMenu`, then the birthsign menu in a game with no trait menu; None: the row's own.

    See: docs/plans/character_sheet.md#redesign
    """
    if not (ctx.chargen_menus or {}).get(SIGN_AFTER_RACE):
        return None
    return 'Game.ShowRaceMenu()\n  ' + _ask_once(ctx, 2)


#: The chargen plan's flag for `race_menu`.
SIGN_AFTER_RACE = 'sign_after_race'


def sign_after_race(by_type: dict) -> dict:
    """`{SIGN_AFTER_RACE: True}` when the plugin's own scripts pick tag skills and never open the trait menu."""
    text = '\n'.join(value for sig in ('SCPT', 'QUST', 'INFO') for rec in by_type.get(sig, ())
                     for key, value in rec.items() if key == 'SCTX' or 'ResultScript' in key).lower()
    return {SIGN_AFTER_RACE: True} if 'settagskills' in text and 'showtraitmenu' not in text else {}


#: Fallout's commands that open its SPECIAL screen, long and short names.
_ATTRIBUTE_SCREENS = ('setspecialpoints', 'showlovetestermenuparams', 'showspecialbookmenuparams', 'ssbmp')


def show_recipe_menu(ctx, call):
    """`ShowRecipeMenu <category>` -- Skyrim's crafting menu on that category's bench.

    See: docs/commentary/tes5_import_recipes_falloutnv.md#benches
    """
    if not len(call):
        return None
    bench = safe_property_name(f'TES4BenchRef{call.source(0).strip()}')
    ctx.sc.property_refs[bench] = 'ObjectReference'
    return f'TES4_Recipes.ShowRecipeMenu({bench})'


def _authored_name(ctx, name: str) -> str:
    """`name` as its record spells it: names of converter-made records are bound letter case and all."""
    fid = ctx.xref.edid_to_formid.get(name.lower(), '') if ctx.xref else ''
    return ctx.xref.formid_to_edid.get(fid, name) if fid else name


def _note_properties(ctx, call) -> 'tuple | None':
    """(book property, flag property) of the note a call names, typed on this script; None without one."""
    if not len(call):
        return None
    edid = _authored_name(ctx, call.source(0).strip())
    book, flag = safe_property_name(edid), safe_property_name(has_note_global(edid))
    if not typed_already(ctx.sc.property_refs, book):
        ctx.sc.property_refs[book] = 'Book'
    ctx.sc.property_refs[flag] = 'GlobalVariable'
    return book, flag


def add_note(ctx, call):
    """`AddNote <note>` -- the player gets the note's book unless they have had it before.

    See: docs/commentary/tes5_import_notes_falloutnv.md#design
    """
    note = _note_properties(ctx, call)
    return f'TES4_Notes.Add({note[0]}, {note[1]})' if note else None


def get_has_note(ctx, call):
    """`GetHasNote <note>` -- 1 once the player has had the note, dropped or not.

    See: docs/commentary/tes5_import_notes_falloutnv.md#design
    """
    note = _note_properties(ctx, call)
    return f'({note[1]}.GetValue() as Int)' if note else None


def get_radiation_level(ctx, call):
    """`[player.]GetRadiationLevel` -- the player's exposure, rads per second; None for another actor's.

    See: docs/commentary/tes_runtime_radiation.md#scripts-and-conditions
    """
    if call.ref and call.ref.lower() not in PLAYER_TOKENS:
        return None
    ctx.sc.property_refs[EXPOSURE_GLOBAL] = 'GlobalVariable'
    return f'{EXPOSURE_GLOBAL}.GetValue()'


#: New Vegas's reputation commands -> the call on TES4_Reputation, by type or mode and value.
_REPUTATION_CALLS = {'addreputation': 'Add({}, {})', 'removereputation': 'Remove({}, {})',
                     'addreputationexact': 'Change({}, {})', 'removereputationexact': 'Change({}, -({}))',
                     'setreputation': 'Set({}, {})', 'getreputation': 'Get({})',
                     'getreputationthreshold': 'Threshold({})'}


def reputation(ctx, call):
    """`<command> <reputation> <type or mode> [<value>]` -- the call on that reputation's TES4_Reputation quest.

    See: docs/commentary/tes5_import_reputation_falloutnv.md#design
    """
    form = _REPUTATION_CALLS[call.name]
    values = form.count('{}')
    if len(call) <= values:
        return None
    quest = safe_property_name(f'TES4{_authored_name(ctx, call.source(0).strip())}')
    ctx.sc.property_refs[quest] = 'TES4_Reputation'
    return f'{quest}.' + form.format(*(call.arg(i + 1) for i in range(values)))


def in_region(ctx, call):
    """`IsPlayerInRegion <region>` -- the global the player's TES4RegionWatch ability keeps for it.

    See: docs/commentary/tes5_import_conditions.md#fallout-region-scripts
    """
    if not len(call):
        return None
    inside = safe_property_name(IN_REGION + _authored_name(ctx, call.source(0).strip().strip('"')))
    ctx.sc.property_refs[inside] = 'GlobalVariable'
    return f'{inside}.GetValueInt()'


def _masters_station(ctx, ref: str) -> str:
    """The global that says whether the station `ref` names is on the air, when a master owns it, whose TES4Radio quest is
    not the one this plugin's scripts reach; else ''."""
    fid = ctx.xref.edid_to_formid.get((ref or '').lower(), '') if ctx.xref else ''
    if not fid or int(fid[:2], 16) >= ctx.xref.master_count:
        return ''
    station = ctx.xref.formid_to_edid.get(ctx.xref.record_base.get(fid.upper(), ''), '')
    return f'TES4RadioOn{station}' if station else ''


def radio(ctx, call):
    """`[<station>.]SetBroadcastState <0|1>`, `[<station>.]GetBroadcastState`, `PipBoyRadio tune <station>|0|1`, `PipBoyRadioOff`
    -- the call on TES4Radio, the radio's quest; `StartRadioConversation <topic>` -- LegacyRuntime starts the station there.

    See: docs/commentary/tes5_import_radio_falloutnv.md#commands
    """
    sets = {'setbroadcaststate': call.arg(0) if len(call) else '', 'startradioconversation': '1'}.get(call.name)
    if sets == '':
        return None
    if call.name == 'startradioconversation' and call.source(0).strip().lower() not in ('', 'radiohello'):
        station, topic = ctx._resolve_self_ref(call.ref, call.extends), call.source(0).strip().strip('"')
        return f'{station}.SendModEvent("LegacyRuntimeRadioStart", "{topic}")'
    on_air = _masters_station(ctx, call.ref)
    if on_air:
        ctx.sc.property_refs[on_air] = 'GlobalVariable'
        return f'{on_air}.SetValue({sets})' if sets else f'{on_air}.GetValueInt()'
    ctx.sc.property_refs['TES4Radio'] = 'TES4_Radio'
    if sets:
        return f'TES4Radio.Broadcast({ctx._resolve_self_ref(call.ref, call.extends)}, ({sets}) != 0)'
    if call.name == 'getbroadcaststate':
        return f'TES4Radio.Broadcasting({ctx._resolve_self_ref(call.ref, call.extends)})'
    if len(call) > 1 and call.source(0).strip().lower() == 'tune':
        return f'TES4Radio.Tune({call.arg(1)})'
    return 'TES4Radio.TurnOn()' if len(call) and call.source(0).strip() == '1' else 'TES4Radio.TurnOff()'


def use_weapon(ctx, call):
    """UseWeapon <weapon> <source> <target> ...: fill a slot of the call shape's UseWeapon pool.

    See: docs/commentary/script_convert.md#useweapon-is-a-package
    """
    slot = ctx.use_weapon_slots.get(use_weapon_key(call.ref or '', ctx.arg_srcs()))
    if not slot or len(call) < 3:
        return ctx.note(f'NE: {call.raw_name} - no UseWeapon pool for this call')
    shooter = ctx._resolve_self_ref(call.ref, call.extends, actor_func=True)
    if shooter == 'Self' and call.extends != 'Actor':
        shooter = '(Self as Actor)'
    ctx.sc.property_refs[USE_WEAPON_QUEST] = 'Quest'
    return (f'TES4Polyfill.UseWeapon({USE_WEAPON_QUEST}, {slot[0]}, {slot[1]}, {shooter}, '
            f'{call.arg(0)}, {call.arg(1)}, {call.arg(2)})')


def swap_texture(ctx, call):
    """`SwapTexture <ref> <shape> <texture>` -- LegacyRuntime puts the texture on that shape of the ref's 3D.

    See: docs/commentary/tes_runtime_guns.md#on-fire
    """
    if len(call) < 3:
        return None
    shape, path = (call.source(i).strip().strip('"') for i in (1, 2))
    texture = f'Textures/{prefix_path(path)}.dds'.replace('\\', '/')
    return f'{call.arg(0)}.SendModEvent("LegacyRuntimeSwapTexture", "{shape}|{texture}")'


#: The perks (lowercase EditorIDs) of the trees, which every FO3/FNV plugin that authors one converts.
_TREE_PERKS = frozenset(key.lower() for star in STARS for key in (star.key, star.woman[0]) if key)


def has_perk(ctx, call):
    """`<actor>.HasPerk <perk>`: declines for a perk of the trees, which the row renders; any other is never held."""
    name = call.source(0).strip().lower() if len(call) else ''
    if name in _TREE_PERKS and (not ctx.xref or name in ctx.xref.edid_to_formid):
        return None
    return ctx.note(f'NE: HasPerk {call.source(0) if len(call) else ""} - on no perk tree (read as 0)')


def show_barter_menu(ctx, call):
    """`ShowBarterMenu [<discount>]`: Skyrim's menu at the shared prices, no discount.

    See: docs/commentary/script_convert.md#show-barter-menu
    """
    return f'{ctx._resolve_self_ref(call.ref, call.extends, actor_func=True)}.ShowBarterMenu()'


#: TES4 command name -> handler, merged into `commands.REGISTRY`.
FALLOUT_HANDLERS = {'getfactionrelation': faction_relation,
                    'addnote': add_note,
                    'gethasnote': get_has_note,
                    'getradiationlevel': get_radiation_level,
                    'hasperk': has_perk,
                    'isplayerinregion': in_region,
                    'rewardkarma': reward_karma,
                    'setinchargen': set_in_chargen,
                    'settagskills': tag_skills,
                    'showbartermenu': show_barter_menu,
                    'showracemenu': race_menu,
                    'showtraitmenu': trait_menu,
                    'showrecipemenu': show_recipe_menu,
                    'showmessage': show_message,
                    'settalkingactivatoractor': set_talking_activator_actor,
                    'swaptexture': swap_texture,
                    'useweapon': use_weapon,
                    **{name: quest_native for name in _QUEST_NATIVES},
                    **{name: reputation for name in _REPUTATION_CALLS},
                    **{name: radio for name in ('setbroadcaststate', 'getbroadcaststate', 'startradioconversation', 'pipboyradio',
                                                'pipboyradiooff')},
                    **{name: attribute_screen for name in _ATTRIBUTE_SCREENS}}
