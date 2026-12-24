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
See docs/commentary/script_convert.md#setstage-re-evaluates-alias-packages
See docs/commentary/tes5_import_package.md#an-escort-restarts-when-its-cell-attaches
See docs/commentary/tes5_import_package.md#a-leader-waits-past-a-load-door}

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
Faction Property EscortHold Auto
Bool left
Bool alone
Bool waits

Event OnCellDetach()
  left = True
EndEvent

Event OnUnload()
  WaitIfAlone()
EndEvent

Event OnPackageStart(Package akNewPackage)
  If LeadRoot && akNewPackage && akNewPackage.GetTemplate() == LeadRoot
    RegisterForSingleUpdate(0.25)
  EndIf
EndEvent

Event OnUpdate()
  Actor who = GetActorReference()
  If who && !left && !waits && RootOf(who) == LeadRoot
    Cell at = who.GetParentCell()
    If at && !at.IsAttached()
      WaitIfAlone()
    EndIf
    RegisterForSingleUpdate(0.25)
  EndIf
EndEvent

Function WaitIfAlone()
  alone = True
  Utility.Wait(0.1)
  Actor who = GetActorReference()
  If LeadRoot && who && RootOf(who) == LeadRoot && alone && !left && !waits
    waits = True
    who.SetRestrained(True)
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

Event OnInit()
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
