ScriptName TES4_Recipes Hidden
{FNV ShowRecipeMenu: opens Skyrim's crafting menu on a category's bench.}

Function ShowRecipeMenu(Furniture akBench) Global
  Actor player = Game.GetPlayer()
  If !akBench || player.GetSitState() != 0
    Return
  EndIf
  ObjectReference bench = player.PlaceAtMe(akBench)
  bench.Activate(player)
  ; the bench goes once the player has sat down and stood up again
  Int waited = 0
  While player.GetSitState() == 0 && waited < 20
    Utility.Wait(0.5)
    waited += 1
  EndWhile
  While player.GetSitState() != 0
    Utility.Wait(1.0)
  EndWhile
  bench.Disable()
  bench.Delete()
EndFunction
