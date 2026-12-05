ScriptName TES4_Note extends ObjectReference
{A FO3/FNV note: the player having it sets its flag; reading a holotape plays it.}

Book Property Note Auto
GlobalVariable Property Taken Auto
Scene Property Recording Auto
Form Property Speaker Auto
Int Property RecordingAlias Auto
Sound Property Clip Auto

; The player has it now, however it came; a second copy of a note already held goes.
Event OnContainerChanged(ObjectReference akNewContainer, ObjectReference akOldContainer)
  Actor player = Game.GetPlayer()
  If akNewContainer != player
    Return
  EndIf
  Taken.SetValue(1)
  Int extra = player.GetItemCount(Note) - 1
  If extra > 0
    player.RemoveItem(Note, extra, True)
  EndIf
EndEvent

Event OnRead()
  If Recording
    TES4_Notes.Play(Recording, RecordingAlias, Speaker)
  ElseIf Clip
    Clip.Play(Game.GetPlayer())
  EndIf
EndEvent
