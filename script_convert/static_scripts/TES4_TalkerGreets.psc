ScriptName TES4_TalkerGreets extends ObjectReference
{A FO3/FNV talking activator whose greeting ends the talk: Skyrim stays silent there, so a scene says the line.
See docs/commentary/tes5_import_dialogue.md#talker-goodbye-greetings}

Scene Property Parting Auto

; An activator whose own script blocks activation speaks when that script activates it (Greet).
Event OnActivate(ObjectReference akActionRef)
  If !IsActivationBlocked()
    Greet(Self, akActionRef)
  EndIf
EndEvent

; After the engine's own activation: the parting line, when no Dialogue Menu opened.
Function Greet(ObjectReference akTalker, ObjectReference akActivator) Global
  TES4_TalkerGreets talker = akTalker as TES4_TalkerGreets
  If talker && akActivator == Game.GetPlayer()
    talker.Part()
  EndIf
EndFunction

Function Part()
  Utility.Wait(0.25)
  If !Parting || Parting.IsPlaying() || UI.IsMenuOpen("Dialogue Menu")
    Return
  EndIf
  ReferenceAlias speaker = Parting.GetOwningQuest().GetAliasByName("TES4Talker") as ReferenceAlias
  If speaker
    speaker.ForceRefTo(Self)
    Parting.ForceStart()
  EndIf
EndFunction
