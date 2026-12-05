ScriptName TES4_RecipeBundle extends ObjectReference
{The token a multi-output recipe creates: it swaps itself for the outputs.}

MiscObject Property Bundle Auto
Form[] Property Items Auto
Int[] Property Counts Auto

Event OnContainerChanged(ObjectReference akNewContainer, ObjectReference akOldContainer)
  If akNewContainer != Game.GetPlayer()
    Return
  EndIf
  akNewContainer.RemoveItem(Bundle, 1, True)
  Int i = 0
  While i < Items.Length
    akNewContainer.AddItem(Items[i], Counts[i])
    i += 1
  EndWhile
EndEvent
