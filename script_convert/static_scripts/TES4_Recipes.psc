ScriptName TES4_Recipes Hidden
{FNV ShowRecipeMenu: opens Skyrim's crafting menu on a category's persistent bench, wherever it stands.}

Function ShowRecipeMenu(ObjectReference akBench) Global
  If akBench
    akBench.Activate(Game.GetPlayer())
  EndIf
EndFunction
