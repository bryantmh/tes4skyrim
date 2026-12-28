ScriptName RGTreasurePile extends ObjectReference
{A heap of gold too big to carry off: Cyrus fills his purse from it once, and it lies there as scenery from then on.}

Form Property Gold Auto
Int Property Amount Auto
Form Property Emptied Auto

Auto State Full
  Event OnActivate(ObjectReference akActionRef)
    If akActionRef != Game.GetPlayer()
      Return
    EndIf
    GoToState("Empty")
    akActionRef.AddItem(Gold, Amount)
    ObjectReference heap = PlaceAtMe(Emptied, 1, True, True)
    heap.SetAngle(GetAngleX(), GetAngleY(), GetAngleZ())
    heap.Enable()
    Disable()
  EndEvent
EndState

State Empty
EndState
