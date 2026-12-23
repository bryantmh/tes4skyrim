ScriptName TMRgBought extends ObjectReference
{A ware whose purchase told Redguard something: J'ffer's book on Elven artifacts starts the talk of the Flask. The
sale's flags and log entries, set when Cyrus takes it from the shop's stock.}

GlobalVariable[] Property Flags Auto
Int[] Property Values Auto
Quest Property LogQuest Auto
Int[] Property LogStages Auto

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
    LogQuest.SetStage(LogStages[i])
    i += 1
  EndWhile
EndEvent
