"""FO3/FNV script blocks, commands and actor values Oblivion never emits.

`BLOCK_MAP.get(...)` returning None makes `assemble` drop the block body
entirely, so a block type absent from the table is silent data loss. FO3/FNV
author eight Oblivion does not; five have a real Papyrus event, verified
against `references/SkyrimCKWiki_210522/skyrim/<Event>_-_ObjectReference.html`.

See: docs/commentary/script_convert.md#fo3fnv-script-blocks
See: docs/commentary/script_convert.md#fallout-actor-value-names
"""

_END = 'EndEvent'

#: FO3/FNV block type -> (Papyrus event header, terminator).
FALLOUT_BLOCK_MAP = {
    #: LegacyRuntime raises it on the held gun's script at each shot.
    'onfire':   ('Event OnTES4Fire()', _END),
    'onopen':   ('Event OnOpen(ObjectReference akActionRef)', _END),
    'onclose':  ('Event OnClose(ObjectReference akActionRef)', _END),
    'ongrab':   ('Event OnGrab()', _END),
    'onrelease': ('Event OnRelease()', _END),
    'ondestructionstagechange': (
        'Event OnDestructionStageChanged(int aiOldStage, int aiCurrentStage)',
        _END),
    'oncombatend': (
        'Event OnCombatStateChanged(Actor akTarget, int aeCombatState)', _END),
}

#: FO3/FNV blocks merged into OnCombatStateChanged, with their state guard.
FALLOUT_COMBAT_STATE_GUARDS = {'oncombatend': 'aeCombatState == 0'}

#: FO3/FNV block filters: block type -> (event parameter, Papyrus type).
FALLOUT_BLOCK_FILTER_PARAM = {
    'onopen':  ('akActionRef', 'ObjectReference'),
    'onclose': ('akActionRef', 'ObjectReference'),
}


#: The global counting the player's addictions: Fallout's own stat "Times Addicted".
TIMES_ADDICTED = 'TES4TimesAddicted'

#: FO3/FNV names only commands_falloutnv handles, so the parser reads them AS commands.
FALLOUT_HANDLED_COMMANDS = frozenset({
    'setobjectivedisplayed', 'setobjectivecompleted', 'setobjectivefailed',
    'setquestdelay', 'getradiationlevel',
    'addreputation', 'removereputation', 'addreputationexact', 'removereputationexact', 'setreputation',
    'getreputation', 'getreputationthreshold', 'setbroadcaststate', 'getbroadcaststate', 'pipboyradio',
    'startradioconversation',    'pipboyradiooff', 'setspecialpoints', 'showlovetestermenuparams', 'showspecialbookmenuparams', 'ssbmp',
})

#: S.P.E.C.I.A.L. stats TES4_ATTRIBUTES lacks: the stub where stat_access.special_call converts nothing.
FALLOUT_ATTRIBUTES = frozenset({'perception', 'charisma'})

#: FO3/FNV actor-value name -> Skyrim's, as conditions_falloutnv.FALLOUT_AV_TO_TES5 maps the index.
FALLOUT_ACTOR_VALUE_MAP = {
    'barter': 'Speechcraft', 'speech': 'Speechcraft', 'lockpick': 'Lockpicking',
    'repair': 'Smithing', 'medicine': 'Restoration', 'unarmed': 'OneHanded',
    'meleeweapons': 'OneHanded', 'guns': 'Marksman', 'smallguns': 'Marksman',
    'bigguns': 'Marksman', 'energyweapons': 'Marksman',
}

#: FO3/FNV actor-value names with no Skyrim value: a read is inert, a write dropped.
FALLOUT_UNMAPPED_ACTOR_VALUES = frozenset({
    'actionpoints', 'bloodymess', 'damagethreshold', 'dehydration', 'empresist',
    'energyresist', 'hunger', 'radiationrads', 'radresist',
    'sleepdeprevation', 'survival', 'turbo', 'xp',
})

#: FO3/FNV spellings of shared handlers: alias -> the handler's TES4 name.
FALLOUT_COMMAND_ALIASES = {'cios': 'cast', 'castimmediateonself': 'cast'}

#: GetQuestCompleted's row, shared by its long and short names.
_QUEST_COMPLETED = dict(emit='IsCompleted', subj='MAP', bare=True, flags='bare_bool cmp_bool')

#: DamageObject's row, shared by its long and short names.
_DAMAGE_OBJECT = dict(emit='{ref}.DamageObject({f0})', subj='OBJREF')

#: The rows of ApplyImageSpaceModifier and RemoveImageSpaceModifier, shared by their long and short names.
_APPLY_IMOD = dict(emit='{p0}.Apply({f1})', types={0: 'ImageSpaceModifier'}, defaults={1: '1.0'})
_REMOVE_IMOD = dict(emit='{p0}.Remove()', types={0: 'ImageSpaceModifier'})

#: FO3/FNV commands as COMMAND_ROWS specs (Cmd keyword arguments); 'MAP'/'ACTOR' name constants.MAP/ACTOR.
FALLOUT_COMMAND_ROWS = {
    'setenemy': dict(emit='{p0}.SetEnemy({p1}, {b2}, {b3})',
                     types={0: 'Faction', 1: 'Faction'}, defaults={2: '0', 3: '0'}),
    'setally': dict(emit='{p0}.SetAlly({p1}, {b2}, {b3})',
                    types={0: 'Faction', 1: 'Faction'}, defaults={2: '0', 3: '0'}),
    'getfactionrelation': dict(emit='{ref}.GetFactionReaction({a0})',
                               subj='ACTOR', flags='actor_only actor_arg'),
    'applyimagespacemodifier': _APPLY_IMOD, 'imod': _APPLY_IMOD,
    'removeimagespacemodifier': _REMOVE_IMOD, 'rimod': _REMOVE_IMOD,
    'showwarning': dict(emit='Debug.MessageBox({fmt})'),
    'showmessage': dict(emit='{p0}.Show({a1}, {a2})', types={0: 'Message'},
                        defaults={1: '0.0', 2: '0.0'}),
    'addtofaction': dict(emit='{ref}.SetFactionRank({p0}, {a1})', subj='ACTOR',
                         types={0: 'Faction'}, defaults={1: '0'},
                         flags='actor_only'),
    'removefromfaction': dict(emit='{ref}.RemoveFromFaction({p0})',
                              subj='ACTOR', types={0: 'Faction'},
                              flags='actor_only'),
    'gethealthpercentage': dict(
        emit='{ref}.GetActorValuePercentage("Health")', subj='ACTOR',
        flags='actor_only zero_arg'),
    'getdestructionstage': dict(emit='{ref}.GetCurrentDestructionStage()',
                                subj='OBJREF', flags='zero_arg'),
    'damageobject': _DAMAGE_OBJECT,
    #: DamageObject's short name (MQ11's party buses: `MQ11Partybus01.do 1000`).
    'do': _DAMAGE_OBJECT,
    'getcontainerinventorycount': dict(
        emit='0', note='{f} - GetNumItems is SKSE-only, not vanilla (read as 0)',
        flags='zero_arg'),
    'hasbeeneaten': dict(
        emit='0', note='{f} - Skyrim has no cannibalism flag (read as 0)',
        flags='bare_bool cmp_bool zero_arg'),
    #: ShowRepairMenu [skill]: LegacyRuntime's repair window; -1 is the seller's own Repair skill.
    'showrepairmenu': dict(emit='{ref}.SendModEvent("LegacyRuntimeRepair", "", {f0})', subj='OBJREF',
                           defaults={0: '-1.0'}),
    #: See: docs/commentary/script_convert.md#weapon-anim-type
    'getweaponanimtype': dict(emit='TES4_WeaponAnim.Get({ref})', subj='ACTOR', flags='actor_only zero_arg'),
    #: PlaceAtReticle <form> [count] [distance] [range]: 1 when LegacyRuntime finds a point under the crosshair.
    'placeatreticle': dict(emit='TES4_Reticle.Place({p0}, {f3})', types={0: 'Form'}, defaults={3: '50000.0'},
                           flags='bare_bool cmp_bool'),
    #: LegacyRuntime sets off the charges (C-4) the actor has placed.
    'detonateplacedexplosives': dict(emit='{ref}.SendModEvent("LegacyRuntimeDetonate")', subj='ACTOR', flags='zero_arg'),
    #: FNV's abbreviation for GetIgnoreFriendlyHits.
    'gifh': dict(emit='{ref}.IsIgnoringFriendlyHits()', subj='OBJREF',
                 flags='bare_bool cmp_bool zero_arg'),
    'getfurnituremarkerid': dict(
        emit='0', note='{f} - Skyrim has no furniture marker id (read as 0)',
        flags='zero_arg'),
    'gethitlocation': dict(
        emit='0', note='{f} - Skyrim has no hit location (read as 0)',
        flags='zero_arg'),
    'getmapmarkervisible': dict(emit='TES4Polyfill.GetMapMarkerVisible({ref})',
                                subj='OBJREF', flags='zero_arg'),
    'player.gethealthpercentage': dict(
        emit='Game.GetPlayer().GetActorValuePercentage("Health")',
        flags='zero_arg'),
    'ishardcore': dict(
        emit='0', note='{f} - Skyrim has no hardcore mode (read as 0)',
        flags='zero_arg'),
    'additemhealthpercent': dict(emit='TES4Polyfill.AddWornItem({ref}, {p0}, {a1}, {f2})', subj='OBJREF',
                                 types={0: 'Form', 1: 'Int'}, defaults={1: '1', 2: '1.0'}),
    #: LegacyRuntime keeps this global at the condition of the player's drawn weapon, 0-100.
    'getweaponhealthperc': dict(emit='TES4WeaponCondition.GetValue()',
                                self_type=('TES4WeaponCondition', 'GlobalVariable'), flags='zero_arg'),
    'setweaponhealthperc': dict(emit='{ref}.SendModEvent("LegacyRuntimeSetCondition", "", {f0})', subj='ACTOR'),
    'modweaponhealthperc': dict(emit='{ref}.SendModEvent("LegacyRuntimeModCondition", "", {f0})', subj='ACTOR'),
    'getactorfactionplayerenemy': dict(
        emit='0', note='{f} - no Papyrus faction-enemy read (read as 0)',
        flags='zero_arg'),
    'getanimaction': dict(
        emit='0', note='{f} - Skyrim has no anim-action read (read as 0)',
        flags='zero_arg'),
    'getignorecrime': dict(
        emit='0', note='{f} - Skyrim has no ignore-crime read (read as 0)',
        flags='zero_arg'),
    'isgoredisabled': dict(
        emit='0', note='{f} - Skyrim has no gore toggle (read as 0)',
        flags='zero_arg'),
    'iswin32': dict(
        emit='1', note='{f} - always the Windows build (read as 1)',
        flags='zero_arg'),
    'getxpfornextlevel': dict(
        emit='0', note='{f} - Skyrim has no XP curve read (read as 0)',
        flags='zero_arg'),
    'enablefasttravel': dict(emit='Game.EnableFastTravel({b0})', defaults={0: '1'}),
    'ispc1stperson': dict(emit='0', note='{f} - camera state is not a vanilla native (read as 0)',
                          flags='zero_arg'),
    'isps3': dict(emit='0', note='{f} - platform check (read as 0)', flags='zero_arg'),
    'resetai': dict(emit='TES4Polyfill.ResetAI({ref})', subj='ACTOR',
                    flags='actor_only zero_arg'),
    'hasloaded3d': dict(emit='{ref}.Is3DLoaded()', subj='OBJREF', flags='zero_arg cmp_bool'),
    'getownerlasttarget': dict(emit='None', note='{f} - magic-effect owner target is not exposed (read as None)',
                               flags='zero_arg'),
    'restoreav': dict(emit='RestoreActorValue', subj='MAP', flags='actor_only av'),
    'restoreactorvalue': dict(emit='RestoreActorValue', subj='MAP', flags='actor_only av'),
    'damageav': dict(emit='DamageActorValue', subj='MAP', flags='actor_only av'),
    'damageactorvalue': dict(emit='DamageActorValue', subj='MAP', flags='actor_only av'),
    'sendassaultalarm': dict(emit='{ref}.SendAssaultAlarm()', subj='ACTOR',
                             flags='actor_only zero_arg'),
    'getplayerteammate': dict(emit='{ref}.IsPlayerTeammate()', subj='ACTOR',
                              flags='actor_only zero_arg cmp_bool'),
    #: Rendered by commands.quest_state; the rows carry the Bool flags.
    'getquestcompleted': _QUEST_COMPLETED,
    'getqc': _QUEST_COMPLETED,
    'getqr': dict(emit='IsRunning', subj='MAP', bare=True, flags='bare_bool cmp_bool'),
    #: Script-extender reads, the first two by commands_nvse. See: docs/commentary/script_convert.md#nvse-functions
    'gethitattacker': dict(emit='None', flags='zero_arg'),
    'getgamedayspassed': dict(emit='0', flags='zero_arg'),
    'getkiller': dict(emit='{ref}.GetKiller()', subj='ACTOR', flags='actor_only zero_arg'),
    'getcombatdisabled': dict(emit='0', flags='zero_arg'),
    'togglecraftingmessages': dict(emit='0', flags='zero_arg'),
    'getcreaturetype': dict(emit='-1', note='{f} has no Papyrus equivalent (read as no type)', flags='zero_arg'),
    **{name: dict(emit='None', note='{f} has no Papyrus equivalent (read as None)', flags='zero_arg')
       for name in ('getprojectilerefimpactref', 'getprojectilerefsource', 'gethitprojectile', 'getashpilesource')},
    'getbaseform': dict(emit='({ref}).GetBaseObject()', subj='OBJREF', flags='zero_arg'),
    'getbaseobject': dict(emit='({ref}).GetBaseObject()', subj='OBJREF', flags='zero_arg'),
    'getparentworldspace': dict(emit='({ref}).GetWorldSpace()', subj='OBJREF', flags='zero_arg'),
    'isformvalid': dict(emit='({a0} != None)', flags='bare_bool cmp_bool'),
    **{name: dict(emit=f'Math.{native}({{c0}}, {{c1}})') for name, native in
       (('logicaland', 'LogicalAnd'), ('logicalor', 'LogicalOr'), ('logicalxor', 'LogicalXor'))},
    'logicalnot': dict(emit='Math.LogicalNot({c0})'),
    #: Rendered by commands_nvse.
    'gethitweapon': dict(emit='None', flags='zero_arg'),
    **{name: dict(emit='0') for name in ('listgetcount', 'listgetnthform', 'listgetformindex', 'listaddform')},
    #: The extender and memory patch TTW asks for, answered as present: what they do is converted.
    'getnvseversion': dict(emit='6', flags='zero_arg'),
    'getnvserevision': dict(emit='4', flags='zero_arg'),
    'getnvsebeta': dict(emit='0', flags='zero_arg'),
    'getislaa': dict(emit='2', flags='zero_arg'),
    **{name: dict(emit='0', note='{f} has no Papyrus equivalent (read as 0)', flags='zero_arg')
       for name in ('isequipped', 'getitemrefcurrenthealth', 'getcalculatedweapondamage', 'ismusicplaying',
                    'getplayerperks', 'ttw_getplugins')},
    #: A decided 0. See: docs/commentary/script_convert.md#casino-winnings
    'getcasinowinningslevel': dict(emit='0'),
    'getinchargen': dict(emit='TES4InCharGen.GetValue()', self_type=('TES4InCharGen', 'GlobalVariable'),
                         flags='zero_arg'),
    'isactorrefessential': dict(emit='{ref}.IsEssential()', subj='ACTOR',
                                flags='actor_only bare_bool cmp_bool zero_arg'),
    'rewardxp': dict(note='{f} {a} - Skyrim has no experience points'),
    'isplayerinregion': dict(emit='0', note='{f} {a} - Skyrim has no region query (read as 0)'),
    #: commands_falloutnv.has_perk declines the perks of the trees, which this renders.
    'hasperk': dict(emit='({ref}.HasPerk({a0}) as Int)', subj='ACTOR', types={0: 'Perk'}),
    #: Rendered by commands_falloutnv.quest_native; the rows carry the Bool flags.
    'getobjectivedisplayed': dict(emit='IsObjectiveDisplayed', subj='MAP', bare=True,
                                  flags='bare_bool cmp_bool'),
    'getobjectivecompleted': dict(emit='IsObjectiveCompleted', subj='MAP', bare=True,
                                  flags='bare_bool cmp_bool'),
    'getobjectivefailed': dict(emit='IsObjectiveFailed', subj='MAP', bare=True,
                               flags='bare_bool cmp_bool'),
}
