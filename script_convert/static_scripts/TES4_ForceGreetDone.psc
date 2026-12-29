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
Bool greeted = False
Bool activating = False

; The conversation this package opened is over, though its actor still runs it.
Bool Function IsSpent()
  Return spent
EndFunction

; Whether the line its actor begins now is this package's greeting: the first one.
; See docs/commentary/tes5_import_dialogue.md#a-greeting-that-ends-the-talk-holds-the-scripts
Bool Function TakesLine()
  Bool first = !greeted && !spent
  greeted = True
  Return first
EndFunction

; Take the package back from akActor, if it is still theirs.
Function EmptySlot(Actor akActor)
  ReferenceAlias owner = GetOwningQuest().GetAlias(Slot) as ReferenceAlias
  If owner && owner.GetReference() == akActor
    owner.Clear()
  EndIf
EndFunction

Function Fragment_0(Actor akActor)
  EmptySlot(akActor)
  If akActor && !akActor.IsInDialogueWithPlayer() && TakesLine()
    TES4Polyfill.GreetingEndedOnLine(akActor)
  EndIf
EndFunction

; OnEnd of a slot whose speaker's greeting leads on by itself: they have come to the player, and the talk opens as
; the player's own activation opens it.  Default processing only: StartConversation runs no OnActivate block.
; See docs/commentary/tes5_import_dialogue.md#a-scripted-greeting-that-leads-on
Function Fragment_Activate(Actor akActor)
  If activating
    Return   ; the slot is held until the talk is open, so the package ends again meanwhile
  EndIf
  If !akActor || akActor.IsInCombat() || akActor.IsInDialogueWithPlayer() || TES4Polyfill.PlayerIsInDialogue()
    EmptySlot(akActor)
    Return
  EndIf
  activating = True
  akActor.Activate(Game.GetPlayer(), True)
  Int waits = 0
  While waits < 10 && !akActor.IsInDialogueWithPlayer()
    Utility.Wait(0.1)
    waits += 1
  EndWhile
  EmptySlot(akActor)
  activating = False
  If !akActor.IsInDialogueWithPlayer() && TakesLine()
    TES4Polyfill.GreetingEndedOnLine(akActor)
  EndIf
EndFunction

Function Fragment_Hold(Actor akActor)
  spent = False
  greeted = False
  TES4Polyfill.HoldExitUntilAnswered(akActor)
  Bool begun = False
  While !spent && (GetOwningQuest().GetAlias(Slot) as ReferenceAlias).GetReference() == akActor
    Utility.Wait(1.0)
    Bool talks = akActor.IsInDialogueWithPlayer()
    spent = begun && !talks
    begun = begun || talks
  EndWhile
EndFunction
