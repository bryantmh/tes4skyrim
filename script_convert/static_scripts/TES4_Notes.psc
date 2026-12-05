ScriptName TES4_Notes Hidden
{FO3/FNV AddNote and holotape playback. See docs/commentary/tes5_import_notes_falloutnv.md}

; AddNote: the book, only the first time; a note the player dropped stays gone.
Function Add(Book akNote, GlobalVariable akTaken) Global
  If !akNote || !akTaken || akTaken.GetValue() != 0
    Return
  EndIf
  akTaken.SetValue(1)
  Game.GetPlayer().AddItem(akNote)
EndFunction

; A holotape: its speaker stands at the player in the holotape alias and says the scene's line.
Function Play(Scene akScene, Int aiAlias, Form akSpeaker) Global
  If !akScene || !akSpeaker
    Return
  EndIf
  ReferenceAlias tape = akScene.GetOwningQuest().GetAlias(aiAlias) as ReferenceAlias
  If !tape
    Return
  EndIf
  If akScene.IsPlaying()
    akScene.Stop()
  EndIf
  ObjectReference previous = tape.GetReference()
  tape.ForceRefTo(Game.GetPlayer().PlaceAtMe(akSpeaker))
  If previous
    previous.Delete()
  EndIf
  akScene.ForceStart()
EndFunction
