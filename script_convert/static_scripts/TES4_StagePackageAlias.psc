ScriptName TES4_StagePackageAlias extends ReferenceAlias Hidden
{A converted alias carrying an actor's AI packages. Oblivion re-checked an
actor's packages on its own once a stage they were gated on was set; Skyrim
only does on EvaluatePackage. TES4Polyfill.StageSet sends the quest's event
after every converted SetStage, and each alias re-checks its own actor on its
own thread, so the caller never waits. On the package host, Source1..8 are the
quests whose stages gate this actor's packages; an actor gated on more sets
Every and hears every stage set. With none set it is the owning quest.
EscortRoot and LeadRoot are the converter's escort template roots: an actor that
reaches an unloaded cell on one keeps a dead procedure once the cell loads. When its
cell attaches it is held in EscortHold, which turns the root's walking branch off,
for one procedure re-check (fEvaluateProcedureTimer), so the escort starts fresh.
An actor leading the player who takes a door into an unattached cell waits there:
only then does OnUnload come without an OnCellDetach just before or after it. A
cell still in memory sends no OnUnload, so he is looked at while he leads. A cell
that attaches in that moment (a script brings the player after) cancels it.
FollowRoot is the converter's follow root: a follower that traveled to its leader
while unloaded keeps that dead travel once loaded, so it is reset when it loads.
Unloaded it stops before the last load door, so one that stands still is reset too.
Never on horseback: a reset rider gets off, and Skyrim faults when it mounts again.
A pick asked for in a fight (TES4Polyfill.PickAgain) is made again when the fight is over, and
one a Fallout package holds back while the player is in its cell, once they part. A
ResetAI (the sender is the actor) names the package it is to end: it comes after a fight or a talk
with the player, does not wait for them to part, and is given while the actor still runs that.
See docs/commentary/script_convert.md#setstage-re-evaluates-alias-packages
See docs/commentary/tes5_import_package.md#an-escort-restarts-when-its-cell-attaches
See docs/commentary/tes5_import_package.md#a-leader-waits-past-a-load-door
See docs/commentary/tes5_import_package.md#a-follower-is-reset-when-it-loads
See docs/commentary/tes5_import_package.md#a-pick-in-a-fight-is-made-after-it}

Quest Property Source1 Auto
Quest Property Source2 Auto
Quest Property Source3 Auto
Quest Property Source4 Auto
Quest Property Source5 Auto
Quest Property Source6 Auto
Quest Property Source7 Auto
Quest Property Source8 Auto
Quest Property Every Auto
Package Property EscortRoot Auto
Package Property LeadRoot Auto
Package Property FollowRoot Auto
Faction Property EscortHold Auto
Bool left
Bool alone
Bool waits
Bool picking
Bool resets
Package ends
Float wasX
Float wasY

Event OnCellDetach()
  left = True
  If FollowRoot
    RegisterForSingleUpdate(5.0)
  EndIf
EndEvent

Event OnLoad()
  FollowAfresh()
EndEvent

Function FollowAfresh()
  Actor who = GetActorReference()
  If FollowRoot && who && RootOf(who) == FollowRoot && !who.IsOnMount() && !who.IsInCombat() && !who.IsInDialogueWithPlayer()
    who.ResetAI()
  EndIf
EndFunction

Event OnUnload()
  WatchFollower()
  WaitIfAlone()
EndEvent

Function WatchFollower()
  Actor who = GetActorReference()
  If FollowRoot && who && !IsHere(who) && RootOf(who) == FollowRoot
    If who.X == wasX && who.Y == wasY
      FollowAfresh()
    EndIf
    wasX = who.X
    wasY = who.Y
    RegisterForSingleUpdate(5.0)
  EndIf
EndFunction

Bool Function IsHere(Actor akWho)
  Cell at = akWho.GetParentCell()
  Return at && at.IsAttached()
EndFunction

Event OnPackageStart(Package akNewPackage)
  ListenForPick()
  If LeadRoot && akNewPackage && akNewPackage.GetTemplate() == LeadRoot
    RegisterForSingleUpdate(0.25)
  EndIf
EndEvent

Event OnUpdate()
  Actor who = GetActorReference()
  If who && !left && !waits && RootOf(who) == LeadRoot
    If who.GetParentCell() && !IsHere(who)
      WaitIfAlone()
    EndIf
    RegisterForSingleUpdate(0.25)
  EndIf
  WatchFollower()
EndEvent

Function WaitIfAlone()
  alone = True
  Utility.Wait(0.1)
  Actor who = GetActorReference()
  If LeadRoot && who && RootOf(who) == LeadRoot && alone && !left && !waits
    waits = True
    who.SetRestrained(True)
    If IsHere(who)   ; attached before the hold: no event is left to end it
      waits = False
      who.SetRestrained(False)
    EndIf
  EndIf
EndFunction

Function WalkOn()
  If waits
    waits = False
    GetActorReference().SetRestrained(False)
  EndIf
EndFunction

Package Function RootOf(Actor akWho)
  Package current = akWho.GetCurrentPackage()
  If current
    Return current.GetTemplate()
  EndIf
  Return None
EndFunction

Event OnCellAttach()
  left = False
  alone = False
  WalkOn()
  FollowAfresh()
  Actor who = GetActorReference()
  If EscortHold && who
    Package root = RootOf(who)
    If root && (root == EscortRoot || root == LeadRoot)
      who.AddToFaction(EscortHold)
      Utility.Wait(Game.GetGameSettingFloat("fEvaluateProcedureTimer"))
      who.RemoveFromFaction(EscortHold)
      who.EvaluatePackage()
      If root == LeadRoot
        RegisterForSingleUpdate(0.25)
      EndIf
    EndIf
  EndIf
EndEvent

Function ListenForPick()
  Actor who = GetActorReference()
  If who
    RegisterForModEvent(TES4Polyfill.PickAfterFightName(who), "OnTES4PickAfterFight")
  EndIf
EndFunction

Event OnTES4PickAfterFight(String asEventName, String asArg, Float afArg, Form akHeld)
  If akHeld as Actor
    resets = True
    ends = Game.GetFormEx(asArg as Int) as Package
  EndIf
  If picking
    Return
  EndIf
  picking = True
  Actor who = GetActorReference()
  FormList near = None
  If asArg as Int
    near = Game.GetFormEx(asArg as Int) as FormList
  EndIf
  While who && !who.IsDead() && (who.IsInCombat() || (resets && who.IsInDialogueWithPlayer()) || (!resets && TES4Polyfill.KeptNear(who, near)))
    Utility.Wait(0.5)
    who = GetActorReference()
  EndWhile
  picking = False
  Bool full = resets
  resets = False
  If who && !who.IsDead() && full
    ResetFrom(who, ends)
  ElseIf who && !who.IsDead()
    TES4Polyfill.PickAgainUnlessNear(who, akHeld as FormList, near)
  EndIf
EndEvent

Function ResetFrom(Actor akWho, Package akEnds)
  Int given = 0
  While given < 3
    While akWho.IsInCombat() || akWho.IsInDialogueWithPlayer()
      Utility.Wait(0.5)
    EndWhile
    Utility.Wait(2.0)   ; a pick under way is made by then, and a greeting it starts is not cut
    If !akEnds || akWho.GetCurrentPackage() != akEnds
      Return
    EndIf
    If !akWho.IsInCombat() && !akWho.IsInDialogueWithPlayer()
      akWho.ResetAI()
      given += 1
    EndIf
  EndWhile
EndFunction

Event OnInit()
  ListenForPick()
  If Every
    RegisterForModEvent(TES4Polyfill.AnyStageEventName(), "OnTES4StageSet")
  ElseIf Source1 == None
    Listen(GetOwningQuest())
  Else
    Listen(Source1)
    Listen(Source2)
    Listen(Source3)
    Listen(Source4)
    Listen(Source5)
    Listen(Source6)
    Listen(Source7)
    Listen(Source8)
  EndIf
EndEvent

Function Listen(Quest akQuest)
  If akQuest
    RegisterForModEvent(TES4Polyfill.StageEventName(akQuest), "OnTES4StageSet")
  EndIf
EndFunction

Event OnTES4StageSet(String asEventName, String asArg, Float afArg, Form akSender)
  Actor who = GetActorReference()
  If who
    who.EvaluatePackage()
    If waits && RootOf(who) != LeadRoot
      WalkOn()
    EndIf
  EndIf
EndEvent
