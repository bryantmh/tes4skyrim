ScriptName TES4_ForceGreetDone extends Package Hidden
{Shared OnEnd fragment of the TES4ForceGreets packages: once the forced
greeting has run, empty the alias (Slot) that handed the actor this package,
so it returns to its own schedule. The retire pattern of vanilla's
PF_WITavernServerGreetPlayer. Its OnBegin fragment holds the conversation's
exit until a line's choices are answered (TES4Polyfill.HoldExitUntilAnswered),
then marks the greeting spent once its conversation is over.
See docs/commentary/tes5_import_dialogue.md#a-spent-greeting-gives-way}

Int Property Slot Auto
Bool spent = False

; The conversation this package opened is over, though its actor still runs it.
Bool Function IsSpent()
  Return spent
EndFunction

Function Fragment_0(Actor akActor)
  ReferenceAlias owner = GetOwningQuest().GetAlias(Slot) as ReferenceAlias
  If owner && owner.GetReference() == akActor
    owner.Clear()
  EndIf
EndFunction

Function Fragment_Hold(Actor akActor)
  spent = False
  TES4Polyfill.HoldExitUntilAnswered(akActor)
  Bool begun = False
  While !spent && (GetOwningQuest().GetAlias(Slot) as ReferenceAlias).GetReference() == akActor
    Utility.Wait(1.0)
    Bool talks = akActor.IsInDialogueWithPlayer()
    spent = begun && !talks
    begun = begun || talks
  EndWhile
EndFunction
