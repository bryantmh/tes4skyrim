ScriptName RGStoryChest extends ObjectReference
{A chest that opens only while a flag of Redguard's is 1 (Rollo's, once he has left), and holds the item the story has
reached when Cyrus first opens it.}

GlobalVariable Property Opens Auto
GlobalVariable Property Told Auto
Form Property Before Auto
Form Property After Auto

Bool filled = False

Event OnLoad()
  BlockActivation(True)
EndEvent

Event OnActivate(ObjectReference akActionRef)
  If Opens.GetValueInt() != 1
    Return
  EndIf
  If !filled
    filled = True
    If Told.GetValueInt() == 0
      AddItem(Before, 1, True)
    Else
      AddItem(After, 1, True)
    EndIf
  EndIf
  Activate(akActionRef, True)
EndEvent
