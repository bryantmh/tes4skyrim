ScriptName EnderalGameSelectTravel extends TESGameSelectTravel Conditional
{Threads of Prophecy in Enderal: travel, and what a character carries into
Enderal's prologue.

The prologue strips the player twice and sets the memory and learning points
to 1. A character who begins Enderal after another game would lose their items
and unspent points to it, so both are set aside here and handed back once the
prologue is over.

See docs/commentary/enderal.md#prologue}

; An empty, non-respawning chest base, and where it is placed.
Container Property StashChest Auto
ObjectReference Property HoldingCellMarker Auto
; Enderal's first quest after the prologue; stage 5 is the prologue's end.
Quest Property AfterPrologue Auto
Int Property AFTER_PROLOGUE_STAGE = 5 AutoReadOnly

ObjectReference stash
Int keptTalents
Int keptLearning

; Called just before Enderal's start. A fresh character has nothing to keep.
Function SetAsideForEnderal()
  EnderalGameSelectQuest chosen = Selector as EnderalGameSelectQuest
  If !chosen.SystemGiven || stash != None
    Return
  EndIf
  keptTalents = chosen.Points(0x0005BCFA).GetValueInt()
  keptLearning = chosen.Points(0x00031ACB).GetValueInt()
  stash = HoldingCellMarker.PlaceAtMe(StashChest, 1, true)
  Game.GetPlayer().RemoveAllItems(stash, true)
  RegisterForSingleUpdate(5.0)
EndFunction

Event OnUpdate()
  If stash == None
    Return
  EndIf
  If !PrologueOver()
    RegisterForSingleUpdate(5.0)
    Return
  EndIf
  Actor player = Game.GetPlayer()
  stash.RemoveAllItems(player, true)
  stash.Delete()
  stash = None
  EnderalGameSelectQuest chosen = Selector as EnderalGameSelectQuest
  chosen.Points(0x0005BCFA).Mod(keptTalents)
  chosen.Points(0x00031ACB).Mod(keptLearning)
  player.SetActorValue("dragonsouls", chosen.Points(0x0005BCFA).GetValueInt())
EndEvent

Bool Function PrologueOver()
  Return AfterPrologue.GetStage() >= AFTER_PROLOGUE_STAGE
EndFunction

; The prologue is a dream on rails: leaving it would strand its quests.
Bool Function CanTravel()
  If CurrentGame == Selector.GAME_SKYRIM && !PrologueOver()
    Debug.Notification("The threads will not answer now.")
    Return false
  EndIf
  Return parent.CanTravel()
EndFunction
