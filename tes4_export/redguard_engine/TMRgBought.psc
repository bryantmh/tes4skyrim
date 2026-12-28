ScriptName TMRgBought extends ObjectReference
{An item that tells Redguard something when Cyrus gets it, from a shop's stock (J'ffer's book on Elven artifacts
starts the talk of the Flask) or from where it lies: its flags and log entries, set then.}

GlobalVariable[] Property Flags Auto
Int[] Property Values Auto
Quest[] Property LogQuests Auto
Int[] Property LogStages Auto
{Each entry's quest and stage.}

Event OnContainerChanged(ObjectReference akNewContainer, ObjectReference akOldContainer)
  If akNewContainer != Game.GetPlayer()
    Return
  EndIf
  Int i = 0
  While i < Flags.Length
    Flags[i].SetValueInt(Values[i])
    i += 1
  EndWhile
  i = 0
  While i < LogStages.Length
    LogQuests[i].SetStage(LogStages[i])
    i += 1
  EndWhile
EndEvent
