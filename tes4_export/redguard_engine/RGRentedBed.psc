ScriptName RGRentedBed extends ObjectReference
{An inn's bed, rented by the day: once the day its rent ends has passed, it is the innkeeper's again.}

GlobalVariable Property Until Auto
{The game day the rent ends, 0 while nobody rents it; the innkeeper's talk sets it.}
ActorBase Property Keeper Auto

Event OnLoad()
  Check()
EndEvent

Event OnUpdateGameTime()
  Check()
EndEvent

Function Check()
  Float ends = Until.GetValue()
  If ends > 0.0 && Utility.GetCurrentGameTime() >= ends
    Until.SetValue(0.0)
    SetActorOwner(Keeper)
  EndIf
  If Is3DLoaded()
    RegisterForSingleUpdateGameTime(1.0)
  EndIf
EndFunction
