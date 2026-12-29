ScriptName TES4_KeptPackage extends Package Hidden
{Fragments of a keep copy: while the copy runs, its actor holds this copy's rank in the Kept faction.
Skyrim empties an actor's current package when the actor unloads, so the copy's own
GetIsCurrentPackage gate fails there; the rank tells the next pick which package was running.
See docs/commentary/tes5_import_package.md#a-kept-package-survives-an-unload}

Faction Property Kept Auto
Int Property Rank Auto

Function Fragment_Begin(Actor akActor)
  akActor.SetFactionRank(Kept, Rank)
EndFunction

Function Fragment_Left(Actor akActor)
  Package running = akActor.GetCurrentPackage()
  If running && running != Self && akActor.GetFactionRank(Kept) == Rank
    akActor.RemoveFromFaction(Kept)
  EndIf
EndFunction
