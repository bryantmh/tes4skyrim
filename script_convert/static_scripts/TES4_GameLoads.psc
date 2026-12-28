ScriptName TES4_GameLoads extends ReferenceAlias
{Counts the games loaded, on the player's alias of TES4GameLoads: GetGameLoaded and GetGameRestarted read the count.
See docs/commentary/script_convert.md#a-loaded-game}

GlobalVariable Property Loads Auto

Event OnPlayerLoadGame()
  Loads.Mod(1)
EndEvent
